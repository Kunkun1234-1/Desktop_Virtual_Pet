import speech_recognition as sr
import threading
import time
import os
import io
import base64
import asyncio
import tempfile
from dotenv import load_dotenv
from openai import OpenAI # Use OpenAI client for Gemini via compatible endpoint

from ..core.config import ConfigManager

# Load environment variables
load_dotenv()

import re
from datetime import datetime, timedelta

import requests
import json

class AIAgent:
    MAX_HISTORY_LENGTH = 20  # Keep last N messages to prevent memory leak
    MAX_IMAGE_SESSION_LENGTH = 6  # Keep last N image session messages

    def __init__(self, timer_manager=None):
        self.is_listening = False
        self.is_processing = False
        self.is_speaking = False
        self.history = [] # Store conversation history
        self.timer_manager = timer_manager
        self.config = ConfigManager()
        # Initialize Client (Gemini via OpenAI Compatible Endpoint)
        # Check GEMINI_* first, then OPENAI_*
        api_key = os.getenv("GEMINI_API_KEY") or os.getenv("OPENAI_API_KEY")
        base_url = os.getenv("GEMINI_BASE_URL") or os.getenv("OPENAI_BASE_URL")
        
        # Determine model based on config
        self._update_model_name()
        
        # TTS Configuration
        self.tts_type = "gpt_sovits"
        self.gpt_sovits_url = os.getenv("GPT_SOVITS_URL", "http://127.0.0.1:9880")
        self.gpt_sovits_ref_audio = os.getenv("GPT_SOVITS_REF_AUDIO", "")
        self.gpt_sovits_prompt_text = os.getenv("GPT_SOVITS_PROMPT_TEXT", "")
        self.gpt_sovits_prompt_lang = os.getenv("GPT_SOVITS_PROMPT_LANG", "zh")

        # System Prompt
        self.system_prompt = {
            "role": "system", 
            "content": (
                "You are a dual-personality desktop pet assistant composed of 'huohuo' (scared, soft) and 'tail' (angry, tsundere). "
                "You must output your response in strict JSON format. "
                "Format: {\"thought\": \"analysis\", \"response\": [{\"speaker\": \"huohuo|tail\", \"text\": \"content\", \"emotion\": \"emotion_tag\"}]} "
                "Supported emotions: happy, thinking, working, listening, idle. "
                "Example: {\"thought\": \"User said hi\", \"response\": [{\"speaker\": \"huohuo\", \"text\": \"H-Hello...\", \"emotion\": \"idle\"}, {\"speaker\": \"tail\", \"text\": \"What do you want?!\", \"emotion\": \"working\"}]}"
            )
        }
        self.history.append(self.system_prompt)
        
        # Initialize Speech Recognizer
        self.recognizer = sr.Recognizer()
        try:
            self.microphone = sr.Microphone()
        except AttributeError:
            print("Warning: PyAudio not found or no microphone. Voice input disabled.")
            self.microphone = None

        if api_key:
            try:
                self.client = OpenAI(
                    api_key=api_key,
                    base_url=base_url if base_url else "https://generativelanguage.googleapis.com/v1beta/openai/"
                )
                self.has_api = True
                print(f"AI Client initialized with base_url: {self.client.base_url}")
            except Exception as e:
                print(f"Failed to initialize AI Client: {e}")
                self.has_api = False
                self.client = None
        else:
            self.has_api = False
            self.client = None
            print("Warning: API Key not found. Using mock mode.")

    def _update_model_name(self):
        """Update model name based on config."""
        model_type = self.config.get("ai_model_type", "simple")
        if model_type == "complex":
            self.model_name = "gemini-3-pro-preview"
        else:
            self.model_name = "gemini-3-flash-preview"
            
        # Log the selection
        print(f"Using AI Model: {self.model_name} (Mode: {model_type})")

    def start_recording(self, callback):
        """Start recording in a separate thread."""
        if self.is_listening:
            return
            
        print("Start recording thread...")
        self.is_listening = True
        self._stop_event = threading.Event()
        self._recording_thread = threading.Thread(target=self._record_loop, args=(callback,))
        self._recording_thread.start()

    def stop_recording(self):
        """Signal recording to stop."""
        print("Signal stop recording...")
        if self.is_listening and hasattr(self, '_stop_event'):
            self._stop_event.set()
        
    def _record_loop(self, callback):
        if not self.microphone:
            print("No microphone.")
            self.is_listening = False
            callback(None)
            return

        frames = []
        start_time = time.time()
        max_duration = 10 # 10 seconds timeout as requested
        
        try:
            with self.microphone as source:
                # Quick adjustment or skip to ensure responsiveness
                # self.recognizer.adjust_for_ambient_noise(source, duration=0.5)
                
                chunk_size = source.CHUNK
                print("Recording started...")
                
                while not self._stop_event.is_set():
                    # Check timeout
                    if time.time() - start_time > max_duration:
                        print("Max duration reached.")
                        break
                        
                    try:
                        # Non-blocking read? PyAudio read is blocking.
                        # But we are in a thread, so it's fine.
                        # However, checking stop_event only happens after read returns.
                        # Chunk size is small (usually 1024 samples ~ 0.05s), so it's responsive enough.
                        buffer = source.stream.read(chunk_size)
                        if len(buffer) == 0: break
                        frames.append(buffer)
                    except Exception as e:
                        print(f"Read error: {e}")
                        break
                        
        except Exception as e:
            print(f"Recording error: {e}")
        finally:
            self.is_listening = False
            print(f"Recording finished. Captured {len(frames)} frames.")
            
            if not frames:
                callback(None)
                return
                
            # Convert frames to AudioData
            frame_data = b"".join(frames)
            audio_data = sr.AudioData(frame_data, self.microphone.SAMPLE_RATE, self.microphone.SAMPLE_WIDTH)
            
            callback(audio_data)

    def start_listening(self):
        # Legacy placeholder
        pass
        
    def stop_listening(self):
        # Legacy placeholder
        return None

    def chat(self, user_text, save_history=True):
        """
        Text-only interaction.
        Returns (response_data, emotion, timer_seconds)
        response_data is now a list of dicts: [{'speaker':..., 'text':..., 'emotion':...}]
        """
        self.is_processing = True
        self._update_model_name() # Ensure model is up to date
        print(f"Chatting: {user_text}")
        
        if not user_text:
            self.is_processing = False
            return [], "idle", None

        # Check for timer command first
        if self.timer_manager:
            seconds = self.timer_manager.parse_command(user_text)
            if seconds:
                response_text = f"好的，已设置{seconds//60}分钟的计时器。"
                self.is_processing = False
                # Wrap in standard format
                response_list = [{"speaker": "huohuo", "text": response_text, "emotion": "working"}]
                if self.config.get("voice_mode_enabled", False):
                    try:
                        audio = self._generate_speech_sync(response_text, "huohuo")
                        response_list[0]["audio"] = audio
                    except Exception:
                        pass
                return response_list, "working", seconds

        if self.has_api:
            try:
                # Use a temporary history if save_history is False
                current_history = list(self.history) if save_history else list(self.history) + [{"role": "user", "content": user_text}]
                
                if save_history:
                    self.history.append({"role": "user", "content": user_text})
                    self._trim_history()
                    current_history = self.history
                
                completion = self.client.chat.completions.create(
                    model=self.model_name,
                    messages=current_history,
                    response_format={"type": "json_object"} # Enforce JSON if supported
                )
                response_raw = completion.choices[0].message.content
                
                if save_history:
                    self.history.append({"role": "assistant", "content": response_raw})
                
                try:
                    data = json.loads(response_raw)
                    response_list = data.get("response", [])
                    # Fallback emotion from first item or idle
                    main_emotion = response_list[0].get("emotion", "idle") if response_list else "idle"
                    
                    if self.config.get("voice_mode_enabled", False):
                        for segment in response_list:
                            try:
                                seg_text = segment.get("text", "")
                                seg_speaker = segment.get("speaker", "huohuo")
                                segment["audio"] = self._generate_speech_sync(seg_text, seg_speaker)
                            except Exception:
                                pass
                    
                    self.is_processing = False
                    return response_list, main_emotion, None
                except json.JSONDecodeError:
                    print("JSON Parse Error, fallback to text")
                    text, emotion = self._parse_response(response_raw)
                    response_list = [{"speaker": "huohuo", "text": text, "emotion": emotion}]
                    if self.config.get("voice_mode_enabled", False):
                        try:
                            response_list[0]["audio"] = self._generate_speech_sync(text, "huohuo")
                        except Exception:
                            pass
                    return response_list, emotion, None
                
            except Exception as e:
                print(f"API Error: {e}. Falling back to mock.")
                response_list, emotion, _ = self._mock_chat(user_text)
                if self.config.get("voice_mode_enabled", False):
                    for segment in response_list:
                        try:
                            seg_text = segment.get("text", "")
                            seg_speaker = segment.get("speaker", "huohuo")
                            segment["audio"] = self._generate_speech_sync(seg_text, seg_speaker)
                        except Exception:
                            pass
                return response_list, emotion, None
        else:
            response_list, emotion, _ = self._mock_chat(user_text)
            if self.config.get("voice_mode_enabled", False):
                for segment in response_list:
                    try:
                        seg_text = segment.get("text", "")
                        seg_speaker = segment.get("speaker", "huohuo")
                        segment["audio"] = self._generate_speech_sync(seg_text, seg_speaker)
                    except Exception:
                        pass
            return response_list, emotion, None

    def analyze_error(self, error_text):
        """Analyze error log."""
        prompt = f"Please analyze this error log and provide a solution (keep it concise):\n\n{error_text[:2000]}" # Truncate
        return self.chat(prompt, save_history=False)

    def translate_text(self, text):
        """Translate English to Chinese."""
        prompt = f"Please translate the following English text to Chinese (keep the style of the persona):\n\n{text[:2000]}"
        return self.chat(prompt, save_history=False)

    def explain_grammar(self, text):
        """Explain grammar and vocabulary."""
        prompt = f"Please explain the grammar and key vocabulary of this English sentence (in Chinese):\n\n{text[:1000]}"
        return self.chat(prompt, save_history=False)


    def transcribe(self, audio_data):
        """Transcribe audio data to text."""
        if not audio_data:
            return ""
            
        if self.has_api:
            temp_wav = None
            try:
                if not hasattr(audio_data, "get_wav_data"):
                    raise TypeError("audio_data must provide get_wav_data")

                # 1. Save Audio
                with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as f:
                    f.write(audio_data.get_wav_data())
                    temp_wav = f.name
                
                print("Transcribing with Whisper (via API)...")
                
                # 2. ASR (Whisper) via API
                with open(temp_wav, "rb") as audio_file:
                    transcription = self.client.audio.transcriptions.create(
                        model="whisper-1", 
                        file=audio_file
                    )
                text = transcription.text
                print(f"Heard: {text}")
                
                os.unlink(temp_wav)
                return text
                
            except Exception as e:
                print(f"Transcription Error: {e}")
                if temp_wav and os.path.exists(temp_wav):
                    os.unlink(temp_wav)
                return ""
        else:
            return "Mock transcription"

    def generate_audio_for_response(self, response_list):
        """Generate audio for each segment in the response list."""
        print(f"Generating speech with {self.tts_type}...")
        for segment in response_list:
            speaker = segment.get("speaker", "huohuo")
            text = segment.get("text", "")
            audio = self._generate_speech_sync(text, speaker)
            segment["audio"] = audio
        return response_list

    def process_audio(self, audio_data):
        """Audio -> ASR (Whisper) -> LLM -> TTS."""
        self.is_processing = True
        print("Processing audio...")
        
        user_text = self.transcribe(audio_data)
        if not user_text:
            self.is_processing = False
            return "I didn't hear anything.", None, "idle"
            
        # LLM
        response_list, emotion, _ = self.chat(user_text)
        
        # TTS
        self.generate_audio_for_response(response_list)
        
        # Construct final response legacy format
        final_response = [{"speaker": "user", "text": user_text, "emotion": "listening"}] + response_list
        
        self.is_processing = False
        return final_response, None, emotion

    def _clean_json_markdown(self, text):
        """Remove markdown json code blocks."""
        text = text.strip()
        if text.startswith("```json"):
            text = text[7:]
        if text.startswith("```"):
            text = text[3:]
        if text.endswith("```"):
            text = text[:-3]
        return text.strip()

    def analyze_image(self, pil_image, user_text):
        """
        Analyze image with text prompt.
        Returns (response_list, audio_content, emotion)
        """
        self.is_processing = True
        print(f"🖼️ 开始图片分析，提示: {user_text[:50]}...")
        start_time = time.time()
        
        try:
            # Prepare or continue session messages
            img_str = None
            if pil_image is not None:
                print("📸 正在处理图片...")
                buffered = io.BytesIO()
                pil_image.save(buffered, format="PNG")
                img_str = base64.b64encode(buffered.getvalue()).decode("utf-8")
                print(f"✅ 图片已转换为base64，大小: {len(img_str)} 字符")
                
                self._image_session_messages = [
                    self.system_prompt,
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": user_text},
                            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{img_str}"}}
                        ]
                    }
                ]
            else:
                print("💬 无图片，纯文本分析")
                if not hasattr(self, "_image_session_messages") or not self._image_session_messages:
                    print("No active image session; starting fresh context without image.")
                    self._image_session_messages = [self.system_prompt]
                # Append follow-up user text
                self._image_session_messages.append({
                    "role": "user",
                    "content": [{"type": "text", "text": user_text}]
                })
            
            if self.has_api:
                print("🤖 正在调用AI API...")
                try:
                    messages = self._image_session_messages
                    
                    print(f"📤 发送请求到模型: {self.model_name}")
                    completion = self.client.chat.completions.create(
                        model=self.model_name,
                        messages=messages,
                        response_format={"type": "json_object"} # Try to enforce JSON
                    )
                    
                    response_raw = completion.choices[0].message.content
                    print(f"📥 收到AI回复，长度: {len(response_raw)} 字符")
                    
                    # Update session history
                    self._image_session_messages.append({"role": "assistant", "content": response_raw})
                    self._trim_image_session()
                    
                    response_list = []
                    emotion = "idle"
                    
                    # Try Parse JSON
                    try:
                        cleaned_json = self._clean_json_markdown(response_raw)
                        data = json.loads(cleaned_json)
                        response_list = data.get("response", [])
                        # Fallback emotion
                        emotion = response_list[0].get("emotion", "idle") if response_list else "idle"
                        print(f"✅ JSON解析成功，回复数量: {len(response_list)}")
                    except json.JSONDecodeError as e:
                        print(f"⚠️ JSON解析失败，使用文本回退: {e}")
                        text, emotion = self._parse_response(response_raw)
                        response_list = [{"speaker": "huohuo", "text": text, "emotion": emotion}]
                    
                    # TTS generation for list
                    if self.config.get("voice_mode_enabled", False):
                        print("🎤 正在生成语音...")
                        elapsed_time = time.time() - start_time
                        remaining_time = 30 - elapsed_time  # 总超时30秒，减去已用时间
                        
                        for segment in response_list:
                            try:
                                seg_text = segment.get("text", "")
                                seg_speaker = segment.get("speaker", "huohuo")
                                # 语音生成也设置超时
                                if remaining_time > 5:  # 至少留5秒给语音生成
                                    print(f"🎵 生成语音: {seg_text[:20]}...")
                                    segment["audio"] = self._generate_speech_sync(seg_text, seg_speaker)
                                else:
                                    print("⚠️ 跳过语音生成，时间不足")
                            except Exception as e:
                                print(f"⚠️ 语音生成失败: {e}")
                                pass
                    
                    self.is_processing = False
                    print("✅ 图片分析完成")
                    # Return list to match Worker expectation
                    return response_list, None, emotion
                    
                except Exception as e:
                    print(f"❌ AI API调用失败: {e}")
                    self.is_processing = False
                    # Return error as list
                    error_msg = f"分析失败: {str(e)}"
                    if "timeout" in str(e).lower():
                        error_msg = "分析超时，请检查网络连接或稍后重试"
                    elif "connection" in str(e).lower():
                        error_msg = "网络连接失败，请检查网络状态"
                    elif "api" in str(e).lower():
                        error_msg = "AI服务暂时不可用，请稍后重试"
                    return [{"speaker": "huohuo", "text": error_msg, "emotion": "dizzy"}], None, "dizzy"
            else:
                print("🔄 使用模拟模式")
                time.sleep(1)
                self.is_processing = False
                return [{"speaker": "huohuo", "text": f"Mock analysis of image: {user_text}", "emotion": "thinking"}], b"mock_audio", "thinking"
        except Exception as e:
            print(f"❌ 图片分析异常: {e}")
            self.is_processing = False
            return [{"speaker": "huohuo", "text": f"发生错误: {str(e)}", "emotion": "dizzy"}], None, "dizzy"

    def _generate_speech_sync(self, text, speaker="huohuo"):
        """Wrapper to call GPT-SoVITS."""
        return self._gpt_sovits_generate(text, speaker)

    def _gpt_sovits_generate(self, text, speaker="huohuo"):
        """Generate audio using GPT-SoVITS API."""
        if not self.gpt_sovits_url:
            print("Error: GPT_SOVITS_URL not set")
            return None
            
        try:
            # Construct API request
            # We now use the custom "speaker" parameter supported by our local service
            params = {
                "text": text,
                "text_language": "zh" if any("\u4e00" <= char <= "\u9fff" for char in text) else "en",
                "speaker": speaker
            }
            
            print(f"Calling GPT-SoVITS API: {self.gpt_sovits_url} with params: {params}")
            
            url = self.gpt_sovits_url
            
            # Bypass proxies for localhost to avoid Surge/VPN interference
            proxies = {
                "http": None,
                "https": None,
            }
            
            # Use POST or GET. api.py supports both for / (root).
            # VoiceManager uses POST. Let's use POST.
            response = requests.post(url, json=params, timeout=30, proxies=proxies)
            
            if response.status_code == 200:
                return response.content
            else:
                print(f"GPT-SoVITS API Error: {response.status_code} - {response.text}")
                return None
        except Exception as e:
            print(f"GPT-SoVITS Request Error: {e}")
            return None

    def _parse_response(self, text):
        """Extract emotion tag from text."""
        emotion = "idle"
        tags = ["[happy]", "[thinking]", "[working]", "[listening]", "[idle]"]
        
        for tag in tags:
            if tag in text:
                emotion = tag.strip("[]")
                text = text.replace(tag, "").strip()
                if emotion == "happy": emotion = "speaking"
                break
        
        if emotion not in ["idle", "working", "thinking", "listening"]:
            emotion = "speaking" 
            
        return text, emotion

    def _mock_chat(self, user_text):
        time.sleep(0.5)
        # Return list format for mock
        return [
            {"speaker": "huohuo", "text": f"Mock reply to: {user_text}", "emotion": "speaking"},
            {"speaker": "tail", "text": "Hmph! Boring.", "emotion": "idle"}
        ], "speaking", None

    def _mock_process(self):
        time.sleep(1)
        response_list, emotion, _ = self._mock_chat("Hello")
        # Add mock audio
        for item in response_list:
            item["audio"] = b"mock_audio"
        final_response = [{"speaker": "user", "text": "Hello", "emotion": "listening"}] + response_list
        return final_response, None, emotion

    def _trim_history(self):
        """Trim conversation history to prevent unbounded memory growth."""
        if len(self.history) > self.MAX_HISTORY_LENGTH + 1:  # +1 for system prompt
            # Keep system prompt + last N messages
            self.history = [self.system_prompt] + self.history[-(self.MAX_HISTORY_LENGTH):]
            print(f"[Memory] Trimmed history to {len(self.history)} messages")

    def _trim_image_session(self):
        """Trim image session messages to prevent base64 image accumulation."""
        if hasattr(self, '_image_session_messages') and len(self._image_session_messages) > self.MAX_IMAGE_SESSION_LENGTH + 1:
            # Keep system prompt + last N messages
            self._image_session_messages = [self.system_prompt] + self._image_session_messages[-(self.MAX_IMAGE_SESSION_LENGTH):]
            print(f"[Memory] Trimmed image session to {len(self._image_session_messages)} messages")

    def reset_conversation(self):
        self.history = [self.system_prompt]
        try:
            self._image_session_messages = []
        except Exception:
            pass
