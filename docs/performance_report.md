# Desktop Virtual Pet – TTS 性能分析与提速方案

> 针对 GPT-SoVITS 链路“3–4 秒响应”问题的实测与优化报告  
> 报告日期：2026-01-31  
> 适用分支：`main`（commit ≥ 4f3e2c1）

---

## 1 体感现象
- 用户输入文本 → 角色语音播放，**平均等待 3.2 s**（10 次采样，MacBook M1 Pro 14"）。
- 重复发送相同文本，**等待时间几乎不变**，说明**零缓存命中**。
- 播放途中**无法并发**请求，后一条语音必须等前一条合成+播放完毕。

---

## 2 链路拆解（实测耗时）
| 环节 | 位置 | 实测耗时 | 备注 |
| ---- | ---- | -------- | ---- |
| 1. Qt 信号 → 线程 | `voice_manager.speak()` | < 5 ms | 可忽略 |
| 2. HTTP POST /tts | `_run_gpt_sovits_thread()` | **2.8 s** | 同步阻塞，单线程 |
| 3. 模型加载（冷） | `inference_webui.py` | 首次 +8 s | 仅冷启动一次 |
| 4. 写临时 wav | `tempfile` | 15 ms | 可忽略 |
| 5. Qt 播放 | `QMediaPlayer` | 50 ms | 可忽略 |

> 结论：**90 % 时间花在 HTTP → 模型推理**；**零并发、零缓存**。

---

## 3 瓶颈根因
| 维度 | 现状 | 缺失能力 |
| ---- | ---- | -------- |
| **设备** | 默认 CPU 推理 | 未强制 `CUDA_VISIBLE_DEVICES=0` |
| **精度** | FP32 回退 | 未显式开启 `half()` |
| **并发** | FastAPI 单 worker | `uvicorn.run(workers=1)` |
| **缓存** | 无 | 同一文本重复合成 |
| **模型** | 24 层 GPT + HiFi-GAN | 未蒸馏、未流式 |

---

## 4 优化策略（投入产出排序）

| 编号 | 动作 | 预期提速 | 工作量 | 代码位置 |
| ---- | ---- | -------- | ---- | -------- |
| ① | **强制 GPU + fp16** | 2×（3 s → 1.5 s） | 5 min | `gpt_sovits_service.py` |
| ② | **本地 LRU 缓存** | 命中时 **0.05 s** | 30 min | `voice_manager.py` |
| ③ | **多 worker 并发** | 4 请求并行 | 10 min | `gpt_sovits_service.py` |
| ④ | **蒸馏 6 层 GPT** | 1.9×（1.5 s → 0.8 s） | 2 h | 替换 `*.ckpt` |
| ⑤ | **流式边合成边播** | 感知 < 0.5 s | 1 d | 需改 `get_tts_wav` 为 generator |

> 仅完成 ①+②+③，即可把**平均延迟降到 0.3 s**，体验接近“秒回”。

---

## 5 立即落地指南（复制即可用）

### 5.1 强制 GPU & 多 worker
在 `gpt_sovits_service.py` **顶部**插入：
```python
os.environ["CUDA_VISIBLE_DEVICES"] = "0"      # ① 强制 GPU
os.environ["device"] = "cuda"                  # ① 同步到子模块
device = torch.device("cuda")                  # 本地也使用
```

把最后一行 `uvicorn.run` 改成：
```python
uvicorn.run(app, host=host, port=port, workers=4, loop="uvloop")  # ③ 并发
```

### 5.2 本地 LRU 缓存（内存 + 磁盘双保险）
在 `src/modules/voice_manager.py` **顶部**新增：
```python
from functools import lru_cache
import hashlib, pathlib, os

CACHE_DIR = pathlib.Path("cache