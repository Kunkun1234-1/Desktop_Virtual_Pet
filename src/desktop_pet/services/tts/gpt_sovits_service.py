import os
import sys
import json
import logging
import io
import wave
import soundfile as sf
import numpy as np
import torch
import platform
import time

from ...utils.path_utils import get_app_path

root = get_app_path()
repo_root = os.path.join(root, "third_party", "gpt_sovits_repo")
gpt_sovits_dir = os.path.join(repo_root, "GPT_SoVITS")
sys.path.append(repo_root)
sys.path.append(gpt_sovits_dir)
sys.path.append(os.path.join(gpt_sovits_dir, "eres2net")) # Fix for ERes2NetV2 import

# Initialize static_ffmpeg
try:
    import static_ffmpeg
    static_ffmpeg.add_paths()
    print("Static FFmpeg initialized.")
except ImportError:
    print("static-ffmpeg not found, assuming ffmpeg is in PATH.")

device_type = "cuda" if torch.cuda.is_available() else ("mps" if torch.backends.mps.is_available() else "cpu")
if device_type == "cuda":
    os.environ["CUDA_VISIBLE_DEVICES"] = "0"
os.environ["device"] = device_type
device = torch.device(device_type)

# Set Environment Variables for GPT-SoVITS
os.environ["cnhubert_base_path"] = os.path.join(gpt_sovits_dir, "pretrained_models/chinese-hubert-base")
os.environ["bert_path"] = os.path.join(gpt_sovits_dir, "pretrained_models/chinese-roberta-wwm-ext-large")
os.environ["is_half"] = "True" # Use FP16 if possible
os.environ["gpt_path"] = os.environ.get("GPT_SOVITS_GPT_PATH", "models/huohuo/Huohuo.ckpt")
os.environ["sovits_path"] = os.environ.get("GPT_SOVITS_SOVITS_PATH", os.path.join(gpt_sovits_dir, "pretrained_models/s2G488k.pth"))
os.environ["PYTORCH_ENABLE_MPS_FALLBACK"] = "1"

# Create weight.json if not exists
weight_json_path = os.path.join(root, "models", "weight.json")
if not os.path.exists(weight_json_path):
    os.makedirs(os.path.dirname(weight_json_path), exist_ok=True)
    with open(weight_json_path, "w") as f:
        json.dump({
            "GPT": {"v2": os.environ["gpt_path"]}, 
            "SoVITS": {"v2": os.environ["sovits_path"]}
        }, f)

print("Importing GPT-SoVITS modules... (This may take a moment to load models)")

# 2. Import GPT-SoVITS Inference Logic
# We import the functions we need. 
# Note: importing inference_webui will execute its top-level code and load the default models.
try:
    from GPT_SoVITS.inference_webui import (
        change_sovits_weights, 
        change_gpt_weights, 
        get_tts_wav,
        dict_language
    )
    print("GPT-SoVITS modules imported successfully.")
    import GPT_SoVITS.inference_webui as iw
except Exception as e:
    print(f"Error importing GPT-SoVITS: {e}")
    # We might fail here if dependencies are missing
    sys.exit(1)

FAST_INFER = os.environ.get("GPT_SOVITS_FAST_INFER", "0") == "1"
fast_tts = None
fast_tts_config = None
if FAST_INFER:
    from GPT_SoVITS.TTS_infer_pack.TTS import TTS, TTS_Config
    config_path = os.environ.get("GPT_SOVITS_TTS_CONFIG", os.path.join(gpt_sovits_dir, "configs", "tts_infer.yaml"))
    fast_tts_config = TTS_Config(config_path)
    fast_tts_config.device = device
    fast_tts_config.is_half = os.environ.get("is_half", "True").lower() == "true"
    fast_tts_config.t2s_weights_path = os.environ["gpt_path"]
    fast_tts_config.vits_weights_path = os.environ["sovits_path"]
    fast_tts_config.bert_base_path = os.environ.get("bert_path")
    fast_tts_config.cnhuhbert_base_path = os.environ.get("cnhubert_base_path")
    fast_tts = TTS(fast_tts_config)

# 3. Setup FastAPI
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import uvicorn
from fastapi.responses import Response, StreamingResponse

app = FastAPI(title="GPT-SoVITS Inference Service")

# Model Configs
MODELS = {
    "huohuo": {
        "gpt": os.environ["gpt_path"],
        "sovits": os.environ["sovits_path"], # Use base if no specific
        "ref_audio": "models/huohuo/参考音频/说话-…列车上的大家对我很好，我打算帮上忙之后再逃走。.wav",
        "prompt_text": "…列车上的大家对我很好，我打算帮上忙之后再逃走。",
        "prompt_lang": "zh"
    },
    "huohuo_scared": {
        "gpt": os.environ["gpt_path"],
        "sovits": os.environ["sovits_path"],
        "ref_audio": "models/huohuo/参考音频/害怕-…原来这不是假的吗？我、我的腿好像有点站不住了…….wav",
        "prompt_text": "…原来这不是假的吗？我、我的腿好像有点站不住了……",
        "prompt_lang": "zh"
    },
    "tail": {
        "gpt": "models/tail/Tail.ckpt",
        "sovits": os.environ["sovits_path"],
        "ref_audio": "models/tail/参考音频/说话-要是连这点事都办不好，趁早辞了职支个小摊卖点心吧。.wav",
        "prompt_text": "要是连这点事都办不好，趁早辞了职支个小摊卖点心吧。",
        "prompt_lang": "zh"
    }
}

class TTSRequest(BaseModel):
    text: str
    text_language: str = "zh"
    speaker: str = "huohuo"
    speed: float = 1.0
    ref_audio_path: str = None
    prompt_text: str = None
    prompt_lang: str = None

current_speaker = None

@app.get("/")
def read_root():
    return {"status": "running", "models": list(MODELS.keys())}

@app.get("/config")
def config_endpoint():
    return {
        "device": getattr(iw, "device", "unknown"),
        "is_half": getattr(iw, "is_half", False),
        "cuda_available": torch.cuda.is_available(),
        "mps_available": torch.backends.mps.is_available(),
        "env_PYTORCH_ENABLE_MPS_FALLBACK": os.environ.get("PYTORCH_ENABLE_MPS_FALLBACK"),
        "torch_version": torch.__version__,
        "python_version": platform.python_version(),
        "platform": platform.platform(),
    }

@app.get("/warmup")
def warmup_endpoint():
    dev = getattr(iw, "device", "cpu")
    start = time.time()
    try:
        x = torch.randn(100, 100, device=dev)
        _ = x @ x
        elapsed_ms = int((time.time() - start) * 1000)
        return {"device": dev, "elapsed_ms": elapsed_ms}
    except Exception as e:
        return {"device": dev, "error": str(e)}

@app.get("/tts")
async def tts_endpoint(text: str, text_language: str = "zh", speaker: str = "huohuo", speed: float = 1.0):
    return await generate_audio(text, text_language, speaker, speed)

@app.post("/tts")
async def tts_post_endpoint(request: TTSRequest):
    return await generate_audio(
        request.text, 
        request.text_language, 
        request.speaker, 
        request.speed,
        request.ref_audio_path,
        request.prompt_text,
        request.prompt_lang
    )

@app.post("/tts_stream")
async def tts_stream_endpoint(request: TTSRequest):
    return await generate_audio_stream(
        request.text,
        request.text_language,
        request.speaker,
        request.speed,
        request.ref_audio_path,
        request.prompt_text,
        request.prompt_lang
    )

async def generate_audio(text, text_language, speaker, speed=1.0, ref_audio=None, prompt_text=None, prompt_lang=None):
    global current_speaker
    if FAST_INFER:
        return await generate_audio_fast(text, text_language, speaker, speed, ref_audio, prompt_text, prompt_lang)
    
    # 1. Select Model
    if speaker not in MODELS:
        speaker = "huohuo"
    
    model_conf = MODELS[speaker]
    
    # 2. Switch Weights if needed
    if current_speaker != speaker:
        print(f"Switching to speaker: {speaker}")
        try:
            # Change GPT weights
            change_gpt_weights(model_conf["gpt"])
            # Change SoVITS weights (if different)
            # generator returned by change_sovits_weights needs to be consumed
            list(change_sovits_weights(model_conf["sovits"]))
            current_speaker = speaker
        except Exception as e:
            print(f"Error switching models: {e}")
            raise HTTPException(status_code=500, detail=f"Model switch failed: {e}")

    # 3. Prepare Reference
    # Priority: Request Param > Config > Default
    final_ref_audio = ref_audio or model_conf.get("ref_audio")
    final_prompt_text = prompt_text or model_conf.get("prompt_text", "")
    final_prompt_lang = prompt_lang or model_conf.get("prompt_lang", "zh")

    # Check if ref audio exists
    if not final_ref_audio or not os.path.exists(final_ref_audio):
        # Fallback: Use ref_free if possible, or error
        # For now, we try ref_free if no audio
        print("Warning: No reference audio found. Trying Zero-shot/Ref-free (might fail or be bad).")
        # To enable ref_free in get_tts_wav, prompt_text should be empty/None?
        # logic: if prompt_text is None or len(prompt_text) == 0: ref_free = True
        final_prompt_text = "" 
        final_ref_audio = None # logic needs ref_wav_path though?
        # get_tts_wav raises warning if ref_wav_path is empty unless ref_free logic handles it?
        # In get_tts_wav:
        # if ref_wav_path: pass else: gr.Warning(...)
        # So we MUST provide a path even if ref_free?
        # Actually if ref_free=True, it skips processing ref_wav_path?
        # line 793: if not ref_free: ... process ref_wav_path ...
        # So if ref_free is True, ref_wav_path can be None/Empty?
        # But line 770 checks ref_wav_path.
        pass

    # 4. Inference
    try:
        # get_tts_wav is a generator (yields sr, audio_data)
        # We need to collect the output.
        # Params: ref_wav_path, prompt_text, prompt_language, text, text_language, ...
        
        # Map languages
        # dict_language has "中文" -> "all_zh" etc.
        # We need to map our "zh" -> "中文" (key) or pass value directly?
        # The function uses `dict_language[prompt_language]` which implies input must be KEY (e.g. "中文").
        # We need to reverse lookup or use the keys.
        
        # Helper to get key from value
        def get_lang_key(code):
            for k, v in dict_language.items():
                if v == code or v == f"all_{code}":
                    return k
            return "中文" # Default
            
        p_lang_key = get_lang_key(final_prompt_lang)
        t_lang_key = get_lang_key(text_language)
        
        generator = get_tts_wav(
            ref_wav_path=final_ref_audio,
            prompt_text=final_prompt_text,
            prompt_language=p_lang_key,
            text=text,
            text_language=t_lang_key,
            how_to_cut=iw.i18n("按标点符号切"), 
            top_k=5,
            top_p=0.9,
            temperature=0.8,
            ref_free=(not final_ref_audio), # Enable ref_free if no audio
            speed=speed,
            if_freeze=False,
            inp_refs=None,
            sample_steps=12,
            if_sr=False,
            pause_second=0.3
        )
        chunks = []
        sr_out = None
        for item in generator:
            sr_item, audio_item = item
            if sr_out is None:
                sr_out = sr_item
            if isinstance(audio_item, np.ndarray):
                arr = np.asarray(audio_item, dtype=np.float32)
                chunks.append(arr)
        if not chunks:
            raise HTTPException(status_code=500, detail="No audio generated")
        audio_merged = np.concatenate(chunks)
        
        # Add 0.5s silence at the beginning to prevent audio cut-off (wake up bluetooth devices)
        silence_duration = 0.5 # seconds
        silence_samples = int(sr_out * silence_duration)
        silence_chunk = np.zeros(silence_samples, dtype=np.float32)
        audio_merged = np.concatenate([silence_chunk, audio_merged])
        
        # Convert int16 to float32 (-1.0 to 1.0) since get_tts_wav returns int16
        audio_merged = audio_merged.astype(np.float32) / 32768.0
        
        peak = float(np.max(np.abs(audio_merged)))
        # Only normalize if peaking (Limiter), do not boost noise
        if peak > 0.98:
            scale = 0.98 / peak
            audio_merged = audio_merged * scale
            
        audio_merged = np.clip(audio_merged, -0.98, 0.98).astype(np.float32)
        with io.BytesIO() as wav_buffer:
            sf.write(wav_buffer, audio_merged, sr_out, format='wav', subtype='PCM_16')
            return Response(content=wav_buffer.getvalue(), media_type="audio/wav")

    except Exception as e:
        print(f"Inference error: {e}")
        # traceback
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Inference failed: {e}")

async def generate_audio_fast(text, text_language, speaker, speed=1.0, ref_audio=None, prompt_text=None, prompt_lang=None):
    global current_speaker
    if fast_tts is None:
        raise HTTPException(status_code=500, detail="Fast inference not available")

    if speaker not in MODELS:
        speaker = "huohuo"
    model_conf = MODELS[speaker]

    if current_speaker != speaker:
        try:
            fast_tts.init_t2s_weights(model_conf["gpt"])
            fast_tts.init_vits_weights(model_conf["sovits"])
            current_speaker = speaker
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Model switch failed: {e}")

    final_ref_audio = ref_audio or model_conf.get("ref_audio")
    final_prompt_text = prompt_text or model_conf.get("prompt_text", "")
    final_prompt_lang = prompt_lang or model_conf.get("prompt_lang", "zh")

    if not final_ref_audio or not os.path.exists(final_ref_audio):
        raise HTTPException(status_code=400, detail="Reference audio not found")

    req = {
        "text": text,
        "text_lang": text_language,
        "ref_audio_path": final_ref_audio,
        "prompt_text": final_prompt_text,
        "prompt_lang": final_prompt_lang,
        "top_k": 5,
        "top_p": 0.9,
        "temperature": 0.8,
        "text_split_method": "cut5",
        "speed_factor": float(speed),
        "parallel_infer": True,
    }

    generator = fast_tts.run(req)
    chunks = []
    sr_out = None
    for sr_item, audio_item in generator:
        if sr_out is None:
            sr_out = sr_item
        arr = np.asarray(audio_item)
        if arr.dtype == np.int16:
            arr = arr.astype(np.float32) / 32768.0
        else:
            arr = arr.astype(np.float32)
        chunks.append(arr)
    if not chunks:
        raise HTTPException(status_code=500, detail="No audio generated")
    audio_merged = np.concatenate(chunks)

    silence_duration = 0.5
    silence_samples = int(sr_out * silence_duration)
    silence_chunk = np.zeros(silence_samples, dtype=np.float32)
    audio_merged = np.concatenate([silence_chunk, audio_merged])

    peak = float(np.max(np.abs(audio_merged)))
    if peak > 0.98:
        scale = 0.98 / peak
        audio_merged = audio_merged * scale
    audio_merged = np.clip(audio_merged, -0.98, 0.98).astype(np.float32)

    with io.BytesIO() as wav_buffer:
        sf.write(wav_buffer, audio_merged, sr_out, format="wav", subtype="PCM_16")
        return Response(content=wav_buffer.getvalue(), media_type="audio/wav")

async def generate_audio_stream(text, text_language, speaker, speed=1.0, ref_audio=None, prompt_text=None, prompt_lang=None):
    if FAST_INFER:
        return await generate_audio_stream_fast(text, text_language, speaker, speed, ref_audio, prompt_text, prompt_lang)

    global current_speaker

    if speaker not in MODELS:
        speaker = "huohuo"
    model_conf = MODELS[speaker]

    if current_speaker != speaker:
        try:
            change_gpt_weights(model_conf["gpt"])
            list(change_sovits_weights(model_conf["sovits"]))
            current_speaker = speaker
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Model switch failed: {e}")

    final_ref_audio = ref_audio or model_conf.get("ref_audio")
    final_prompt_text = prompt_text or model_conf.get("prompt_text", "")
    final_prompt_lang = prompt_lang or model_conf.get("prompt_lang", "zh")

    if not final_ref_audio or not os.path.exists(final_ref_audio):
        final_prompt_text = ""
        final_ref_audio = None

    def get_lang_key(code):
        for k, v in dict_language.items():
            if v == code or v == f"all_{code}":
                return k
        return "中文"

    p_lang_key = get_lang_key(final_prompt_lang)
    t_lang_key = get_lang_key(text_language)

    def wave_header(sample_rate: int):
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(b"")
        buf.seek(0)
        return buf.read()

    def to_pcm16(audio):
        arr = np.asarray(audio)
        if arr.dtype != np.int16:
            if arr.dtype != np.float32 and arr.dtype != np.float64:
                arr = arr.astype(np.float32)
            arr = np.clip(arr, -1.0, 1.0)
            arr = (arr * 32767.0).astype(np.int16)
        return arr.tobytes()

    def stream_generator():
        generator = get_tts_wav(
            ref_wav_path=final_ref_audio,
            prompt_text=final_prompt_text,
            prompt_language=p_lang_key,
            text=text,
            text_language=t_lang_key,
            how_to_cut=iw.i18n("按标点符号切"),
            top_k=5,
            top_p=0.9,
            temperature=0.8,
            ref_free=(not final_ref_audio),
            speed=speed,
            if_freeze=False,
            inp_refs=None,
            sample_steps=12,
            if_sr=False,
            pause_second=0.3
        )
        first = True
        for sr_item, audio_item in generator:
            if first:
                yield wave_header(sr_item)
                first = False
            yield to_pcm16(audio_item)

    return StreamingResponse(stream_generator(), media_type="audio/wav")

async def generate_audio_stream_fast(text, text_language, speaker, speed=1.0, ref_audio=None, prompt_text=None, prompt_lang=None):
    global current_speaker
    if fast_tts is None:
        raise HTTPException(status_code=500, detail="Fast inference not available")

    if speaker not in MODELS:
        speaker = "huohuo"
    model_conf = MODELS[speaker]

    if current_speaker != speaker:
        try:
            fast_tts.init_t2s_weights(model_conf["gpt"])
            fast_tts.init_vits_weights(model_conf["sovits"])
            current_speaker = speaker
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Model switch failed: {e}")

    final_ref_audio = ref_audio or model_conf.get("ref_audio")
    final_prompt_text = prompt_text or model_conf.get("prompt_text", "")
    final_prompt_lang = prompt_lang or model_conf.get("prompt_lang", "zh")

    if not final_ref_audio or not os.path.exists(final_ref_audio):
        raise HTTPException(status_code=400, detail="Reference audio not found")

    req = {
        "text": text,
        "text_lang": text_language,
        "ref_audio_path": final_ref_audio,
        "prompt_text": final_prompt_text,
        "prompt_lang": final_prompt_lang,
        "top_k": 5,
        "top_p": 0.9,
        "temperature": 0.8,
        "text_split_method": "cut5",
        "speed_factor": float(speed),
        "parallel_infer": True,
        "streaming_mode": 2,
    }

    def wave_header(sample_rate: int):
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(b"")
        buf.seek(0)
        return buf.read()

    def to_pcm16(audio):
        arr = np.asarray(audio)
        if arr.dtype != np.int16:
            if arr.dtype != np.float32 and arr.dtype != np.float64:
                arr = arr.astype(np.float32)
            arr = np.clip(arr, -1.0, 1.0)
            arr = (arr * 32767.0).astype(np.int16)
        return arr.tobytes()

    def stream_generator():
        generator = fast_tts.run(req)
        first = True
        for sr_item, audio_item in generator:
            if first:
                yield wave_header(sr_item)
                first = False
            yield to_pcm16(audio_item)

    return StreamingResponse(stream_generator(), media_type="audio/wav")

def start_server(host="127.0.0.1", port=9880):
    print(f"Starting GPT-SoVITS Service on {host}:{port}...")
    workers = int(os.environ.get("GPT_SOVITS_WORKERS", "1"))
    uvicorn.run(app, host=host, port=port, workers=workers)

if __name__ == "__main__":
    start_server()
