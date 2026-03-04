from PyQt6.QtCore import QUrl, QObject, pyqtSignal, QMetaObject, Q_ARG, Qt, pyqtSlot
from PyQt6.QtMultimedia import QMediaPlayer, QAudioOutput, QMediaDevices
from ..core.config import ConfigManager
import sys
import json
import os
import tempfile
import uuid
import requests
import threading
import time
from functools import lru_cache
import hashlib
import pathlib
from concurrent.futures import ThreadPoolExecutor

CACHE_DIR = pathlib.Path(os.path.join(tempfile.gettempdir(), "pet_tts_cache"))
CACHE_DIR.mkdir(parents=True, exist_ok=True)

def _cache_key(text: str, speaker: str, speed: float) -> str:
    return hashlib.md5(f"{text}|{speaker}|{speed}".encode("utf-8")).hexdigest()

@lru_cache(maxsize=50)  # Reduced from 512 to prevent excessive memory usage
def _get_cached_wav(key: str):
    path = CACHE_DIR / f"{key}.wav"
    if path.exists():
        return path.read_bytes()
    return None

def _save_cache(key: str, data: bytes):
    path = CACHE_DIR / f"{key}.wav"
    path.write_bytes(data)
    _get_cached_wav.cache_clear()  # Clear stale cache entries

class VoiceManager(QObject):
    voices_loaded = pyqtSignal(str) # Emits JSON string
    
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.config = ConfigManager()
        self._last_file_path = None
        self._gpt_sovits_warmup_started = False
        self._gpt_sovits_warmed = False
        
        # Audio Player
        self.player = QMediaPlayer()
        self.audio_output = QAudioOutput()
        self.player.setAudioOutput(self.audio_output)
        
        # Ensure we use default device initially
        self._update_audio_device()
        
        # Listen for device changes
        self.media_devices = QMediaDevices()
        self.media_devices.audioOutputsChanged.connect(self._on_audio_devices_changed)
        
        self.player.mediaStatusChanged.connect(self._on_media_status_changed)
        try:
            self.player.errorOccurred.connect(self._on_player_error)
            self.player.playbackStateChanged.connect(self._on_playback_state_changed)
        except Exception:
            pass
        
        self.playback_queue = []
        self.is_playing_sequence = False
        self._temp_files = []  # Track temp files for cleanup
        self._max_temp_files = 20  # Max temp files before cleanup
        
        # Default backend
        if not self.config.get("voice_backend"):
            self.config.set("voice_backend", "gpt_sovits")
        
        self._tts_executor = ThreadPoolExecutor(max_workers=4)
        self._maybe_start_gpt_sovits_warmup()

    def speak(self, content, category="dialogue", speaker=None):
        """
        Speak the given content using configured backend.
        content: str or list of dicts [{'text':..., 'speaker':..., 'audio':...}]
        category: 'notifications', 'dialogue', 'status', 'feedback'
        """
        if not self.config.get("voice_mode_enabled", False):
            return
            
        self._maybe_start_gpt_sovits_warmup()

        # Check category
        content_config = self.config.get("voice_content", {})
        if not content_config.get(category, True):
            return

        # Force GPT-SoVITS
        backend = "gpt_sovits"
        
        # Handle Sequence (List)
        if isinstance(content, list):
            self._speak_sequence(content)
            return

        # Handle Single String - 智能分段逻辑
        if isinstance(content, str) and len(content) > 50:  # 增加长度阈值
            import re
            segments = self._smart_split_text(content, speaker)
            
            if len(segments) > 1:
                print(f"智能分段：将长文本分成 {len(segments)} 段，保持语义连贯")
                self._speak_sequence(segments)
                return

        # Handle Single String
        self._speak_gpt_sovits(content, speaker)

    def _maybe_start_gpt_sovits_warmup(self):
        if self._gpt_sovits_warmup_started:
            return
        if not self.config.get("voice_mode_enabled", False):
            return
        backend = self.config.get("voice_backend", "gpt_sovits")
        if backend != "gpt_sovits":
            return

        self._gpt_sovits_warmup_started = True
        t = threading.Thread(target=self._gpt_sovits_warmup_thread, daemon=True)
        t.start()

    def _gpt_sovits_warmup_thread(self):
        try:
            requests.get(
                "http://127.0.0.1:9880/warmup",
                timeout=5,
                proxies={"http": None, "https": None},
            )
        except Exception:
            pass

        try:
            payload = {
                "text": "嗯。",
                "text_language": "zh",
                "speaker": self.config.get("gpt_sovits_speaker", "huohuo"),
                "speed": float(self.config.get("voice_rate", 1.0)),
            }
            requests.post(
                "http://127.0.0.1:9880/tts",
                json=payload,
                timeout=120,
                proxies={"http": None, "https": None},
            )
            self._gpt_sovits_warmed = True
        except Exception:
            pass

    def _smart_split_text(self, text, speaker):
        """智能文本分段，保持语义连贯性"""
        import re
        
        # 定义句末标点（用于完整句子分割）
        sentence_endings = "。！？.!?"
        # 定义次要标点（用于长句内的分割）
        minor_punctuation = "，、,;；："
        
        segments = []
        current_segment = ""
        
        # 首先按句子分割
        sentences = re.split(f'([{sentence_endings}])', text)
        
        for i, part in enumerate(sentences):
            if not part.strip():
                continue
                
            # 如果是标点符号
            if part in sentence_endings:
                current_segment += part
                # 当达到最小长度或遇到句末标点时，完成一个段落
                if len(current_segment.strip()) >= 20:
                    segments.append({"text": current_segment.strip(), "speaker": speaker})
                    current_segment = ""
            else:
                # 处理长句子（超过80字）
                if len(part) > 80:
                    # 在长句内部使用次要标点进行分割
                    sub_parts = re.split(f'([{minor_punctuation}])', part)
                    sub_segment = ""
                    
                    for sub_part in sub_parts:
                        if not sub_part.strip():
                            continue
                            
                        if sub_part in minor_punctuation:
                            sub_segment += sub_part
                            # 当子段落达到一定长度时分割
                            if len(sub_segment.strip()) >= 40:
                                if current_segment:
                                    segments.append({"text": current_segment + sub_segment.strip(), "speaker": speaker})
                                    current_segment = ""
                                else:
                                    segments.append({"text": sub_segment.strip(), "speaker": speaker})
                                sub_segment = ""
                        else:
                            sub_segment += sub_part
                            
                            # 如果子段落太长，强制分割
                            if len(sub_segment) > 60:
                                if current_segment:
                                    segments.append({"text": current_segment + sub_segment.strip(), "speaker": speaker})
                                    current_segment = ""
                                else:
                                    segments.append({"text": sub_segment.strip(), "speaker": speaker})
                                sub_segment = ""
                    
                    # 处理剩余的子段落
                    if sub_segment.strip():
                        current_segment += sub_segment
                else:
                    # 普通句子直接添加
                    current_segment += part
        
        # 处理剩余内容
        if current_segment.strip():
            segments.append({"text": current_segment.strip(), "speaker": speaker})
        
        # 如果分段后只有一个段落，返回原始文本以保持连贯性
        if len(segments) <= 1:
            return [{"text": text, "speaker": speaker}]
            
        return segments

    def _speak_sequence(self, segments):
        """优化序列播放，避免重复和混乱"""
        # 清空之前的队列，避免重复
        self.playback_queue.clear()
        
        for segment in segments:
            self.playback_queue.append(segment)
        
        if not self.is_playing_sequence:
            self.is_playing_sequence = True
            self._play_next()

    def _update_audio_device(self):
        """Force update to system default audio output device."""
        default_device = QMediaDevices.defaultAudioOutput()
        if not default_device.isNull():
            print(f"Updating Audio Output Device to: {default_device.description()}")
            self.audio_output.setDevice(default_device)
        else:
            print("Warning: No default audio output device found.")

    def _on_audio_devices_changed(self):
        """Handle audio device changes (e.g., headphones plugged in)."""
        print("Audio devices changed, updating output device...")
        self._update_audio_device()

    def _play_next(self):
        """Play next item in queue."""
        # Always update device before playing to catch changes (like plugging in headphones)
        self._update_audio_device()
        
        if not self.playback_queue:
            self.is_playing_sequence = False
            return

        self.is_playing_sequence = True
        segment = self.playback_queue.pop(0)
        
        text = segment.get("text", "")
        audio_data = segment.get("audio")
        speaker = segment.get("speaker", "default")
        audio_path = segment.get("audio_path")
        
        print(f"Playing segment: {text[:20]}... ({speaker})")
        
        if audio_path:
            try:
                self._last_file_path = audio_path
                # Explicitly verify file exists
                if not os.path.exists(audio_path):
                    print(f"Error: Audio file not found at {audio_path}")
                    self._play_next()
                    return
                    
                source = QUrl.fromLocalFile(audio_path)
                print(f"Setting media source: {source.toString()}")
                self.player.setSource(source)
                
                # Check media status immediately
                if self.player.mediaStatus() == QMediaPlayer.MediaStatus.InvalidMedia:
                    print("Error: Media invalid immediately after setting source")
                    self._play_next()
                    return
                    
                self.player.play()
            except Exception as e:
                print(f"Playback Error: {e}")
                self._play_next()
        elif audio_data:
            # Save bytes to temp file
            try:
                def _guess_ext(buf: bytes) -> str:
                    try:
                        if buf.startswith(b"RIFF") and buf[8:12] == b"WAVE":
                            return "wav"
                        if buf.startswith(b"ID3") or (len(buf) > 2 and buf[0] == 0xFF and (buf[1] & 0xE0) == 0xE0):
                            return "mp3"
                    except Exception:
                        pass
                    return "wav"
                ext = _guess_ext(audio_data)
                temp_path = os.path.join(tempfile.gettempdir(), f"pet_voice_{uuid.uuid4().hex}.{ext}")
                with open(temp_path, "wb") as f:
                    f.write(audio_data)
                self._temp_files.append(temp_path)  # Track for cleanup
                
                # Play
                source = QUrl.fromLocalFile(temp_path)
                print(f"Setting media source (bytes): {source.toString()}")
                self.player.setSource(source)
                self.player.play()
            except Exception as e:
                print(f"Playback Error: {e}")
                self._play_next() # Skip
        else:
            # Generate using GPT-SoVITS
            self._speak_gpt_sovits(text, speaker)

    def _on_media_status_changed(self, status):
        """Handle media finish to play next."""
        if status == QMediaPlayer.MediaStatus.EndOfMedia:
            # Clean up temp files that are no longer playing
            self._cleanup_old_temp_files()
            if self.is_playing_sequence:
                self._play_next()
            else:
                # If there are queued items (file paths) even for single speak, continue
                if self.playback_queue:
                    self._play_next()
                else:
                    # 所有语音播放完成，通知窗口隐藏气泡框
                    try:
                        QMetaObject.invokeMethod(self.window, "on_voice_finished", Qt.ConnectionType.QueuedConnection)
                    except Exception as e:
                        print(f"通知语音完成失败: {e}")
        elif status == QMediaPlayer.MediaStatus.InvalidMedia:
            if self._last_file_path:
                try:
                    QMetaObject.invokeMethod(self.window, "play_audio_file", Qt.ConnectionType.QueuedConnection, Q_ARG(str, self._last_file_path))
                except Exception as e:
                    print(f"Fallback to window player failed: {e}")

    def _speak_gpt_sovits(self, text, speaker_override=None):
        # Get settings
        speaker = speaker_override or self.config.get("gpt_sovits_speaker", "huohuo")
        speed = self.config.get("voice_rate", 1.0)
        volume = self.config.get("voice_volume", 1.0)
        
        self.audio_output.setVolume(volume)
        
        self._tts_executor.submit(self._run_gpt_sovits_thread, text, speaker, speed)

    def _run_gpt_sovits_thread(self, text, speaker, speed):
        try:
            start_tts = time.time()
            # Use root endpoint which is standard for api.py
            # If user uses api_v2.py, they might need to update this to /tts and use text_lang
            streaming = self.config.get("gpt_sovits_streaming", False)
            url = "http://127.0.0.1:9880/tts_stream" if streaming else "http://127.0.0.1:9880/tts"
            
            # Use the custom gpt_sovits_service.py API which handles mapping internally
            payload = {
                "text": text,
                "text_language": "zh",
                "speaker": speaker,
                "speed": speed
            }
            
            print(f"Requesting GPT-SoVITS: {payload}")
            key = _cache_key(text, speaker, speed)
            cached = _get_cached_wav(key)
            if cached:
                response_data = cached
            else:
                if streaming:
                    response = requests.post(
                        url,
                        json=payload,
                        timeout=60,
                        proxies={"http": None, "https": None},
                        stream=True
                    )
                    if response.status_code != 200:
                        print(f"GPT-SoVITS Error: {response.status_code} - {response.text}")
                        return
                    temp_path = os.path.join(tempfile.gettempdir(), f"pet_gpt_sovits_{uuid.uuid4().hex}.wav")
                    started = False
                    with open(temp_path, "wb") as f:
                        for chunk in response.iter_content(chunk_size=32768):
                            if not chunk:
                                continue
                            f.write(chunk)
                            if not started and f.tell() >= 65536:
                                started = True
                                QMetaObject.invokeMethod(self, "enqueue_file_path", Qt.ConnectionType.QueuedConnection, Q_ARG(str, temp_path))
                    if not started:
                        QMetaObject.invokeMethod(self, "enqueue_file_path", Qt.ConnectionType.QueuedConnection, Q_ARG(str, temp_path))
                    self._temp_files.append(temp_path)  # Track for cleanup
                    with open(temp_path, "rb") as f:
                        response_data = f.read()
                    _save_cache(key, response_data)
                    tts_time = time.time() - start_tts
                    print(f"[Timing] GPT-SoVITS TTS took: {tts_time:.4f}s")
                    return
                else:
                    response = requests.post(
                        url,
                        json=payload,
                        timeout=30,
                        proxies={"http": None, "https": None}
                    )
                    if response.status_code != 200:
                        print(f"GPT-SoVITS Error: {response.status_code} - {response.text}")
                        return
                    response_data = response.content
                    _save_cache(key, response_data)
            
            tts_time = time.time() - start_tts
            print(f"[Timing] GPT-SoVITS TTS took: {tts_time:.4f}s")
            
            temp_path = os.path.join(tempfile.gettempdir(), f"pet_gpt_sovits_{uuid.uuid4().hex}.wav")
            with open(temp_path, "wb") as f:
                f.write(response_data)
            self._temp_files.append(temp_path)  # Track for cleanup
            
            QMetaObject.invokeMethod(self, "enqueue_file_path", Qt.ConnectionType.QueuedConnection, Q_ARG(str, temp_path))
                
        except Exception as e:
            print(f"GPT-SoVITS Connection Error: {e}")
            # No fallback

    @pyqtSlot(str)
    def enqueue_file_path(self, file_path: str):
        try:
            # If currently playing, queue. Otherwise, play now.
            # QMediaPlayer.PlaybackState enum values differ by versions; compare name or int
            playing = getattr(self.player, "playbackState", None)
            playing_state = None
            if callable(playing):
                playing_state = self.player.playbackState()
            # 1 == PlayingState in PyQt6
            if playing_state == QMediaPlayer.PlaybackState.PlayingState:
                self.playback_queue.append({"audio_path": file_path})
                self.is_playing_sequence = True
            else:
                self._last_file_path = file_path
                self.player.setSource(QUrl.fromLocalFile(file_path))
                self.player.play()
        except Exception as e:
            print(f"Enqueue/Play file error: {e}")
            try:
                QMetaObject.invokeMethod(self.window, "play_audio_file", Qt.ConnectionType.QueuedConnection, Q_ARG(str, file_path))
            except Exception as e2:
                print(f"Window fallback play error: {e2}")

    def _on_player_error(self, err):
        error_msg = self.player.errorString()
        print(f"QMediaPlayer Error: {err} - {error_msg}")
        
        if self._last_file_path:
            print(f"Attempting fallback play for: {self._last_file_path}")
            try:
                # Use QSoundEffect as fallback? No, it only supports wav mostly.
                # Use afplay on macos
                if sys.platform == "darwin":
                    import subprocess
                    subprocess.Popen(["afplay", self._last_file_path])
                    # We can't track finish, so just skip
                    self._play_next()
                else:
                    QMetaObject.invokeMethod(self.window, "play_audio_file", Qt.ConnectionType.QueuedConnection, Q_ARG(str, self._last_file_path))
            except Exception as e:
                print(f"Fallback after error failed: {e}")
                self._play_next()
        else:
            self._play_next()

    def _on_playback_state_changed(self, state):
        # If stopped unexpectedly and queue has items, continue
        try:
            if state == QMediaPlayer.PlaybackState.StoppedState and self.playback_queue:
                self._play_next()
        except Exception:
            pass

    def stop(self):
        self.player.stop()
        self._cleanup_old_temp_files(force=True)

    def _cleanup_old_temp_files(self, force=False):
        """Remove old temp audio files to prevent disk/memory accumulation."""
        if not force and len(self._temp_files) < self._max_temp_files:
            return
        current_source = ""
        try:
            current_source = self.player.source().toLocalFile()
        except Exception:
            pass
        files_to_keep = []
        for f in self._temp_files:
            if f == current_source or f == self._last_file_path:
                files_to_keep.append(f)
                continue
            try:
                if os.path.exists(f):
                    os.unlink(f)
            except Exception:
                files_to_keep.append(f)  # Keep if we can't delete
        removed = len(self._temp_files) - len(files_to_keep)
        if removed > 0:
            print(f"[Memory] Cleaned up {removed} temp audio files")
        self._temp_files = files_to_keep

    def get_voices(self, callback=None):
        if callback:
            try:
                self.voices_loaded.disconnect()
            except:
                pass
            self.voices_loaded.connect(callback)
            
        threading.Thread(target=self._fetch_gpt_sovits_voices_thread).start()

    def _fetch_gpt_sovits_voices_thread(self):
        try:
            # Note: The standard GPT-SoVITS API might not support listing models via GET /
            # This is kept for compatibility if the user has a modified API or uses a wrapper.
            response = requests.get("http://127.0.0.1:9880/", timeout=5)
            if response.status_code == 200:
                data = response.json()
                models = data.get("models", [])
                formatted = []
                for m in models:
                    formatted.append({
                        "name": m,
                        "lang": "zh",
                        "uri": m, # Use model name as ID
                        "gender": "Unknown"
                    })
                result = json.dumps(formatted)
            else:
                result = "[]"
        except Exception as e:
            print(f"GPT-SoVITS Fetch Error: {e}")
            result = "[]"
            
        self.voices_loaded.emit(result)

    def show_guide_if_needed(self):
        if not self.config.get("voice_guide_shown", False):
            msg = "语音模式已开启！(Voice Mode Enabled!)\nCtrl+Shift+V to toggle.\nCheck Settings for options."
            if hasattr(self.window, 'show_bubble'):
                self.window.show_bubble(msg)
            self.speak(msg, "status")
            self.config.set("voice_guide_shown", True)
