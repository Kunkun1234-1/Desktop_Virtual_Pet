import time
from PyQt6.QtCore import QObject, pyqtSignal, QThread, pyqtSlot

class AIWorker(QObject):
    """
    Worker to handle AI tasks in a background thread.
    """
    # Signals
    chat_finished = pyqtSignal(object, str) # response_list, emotion
    voice_finished = pyqtSignal(object, str) # response_list, emotion
    transcription_finished = pyqtSignal(str) # New signal for ASR result
    listening_finished = pyqtSignal() # New signal
    timer_signal = pyqtSignal(int, object) # duration, response_list (changed from str)
    error_occurred = pyqtSignal(str)
    
    _process_audio_signal = pyqtSignal(object) # Internal

    def __init__(self, ai_agent, screen_watcher=None):
        super().__init__()
        self.ai_agent = ai_agent
        self.screen_watcher = screen_watcher
        self._process_audio_signal.connect(self._internal_process_audio)

    @pyqtSlot(object)
    def _internal_process_audio(self, audio_data):
         try:
            start_total = time.time()
            
            # 1. Transcribe
            start_asr = time.time()
            user_text = self.ai_agent.transcribe(audio_data)
            asr_time = time.time() - start_asr
            print(f"[Timing] ASR took: {asr_time:.4f}s")
            
            if not user_text:
                return
                
            self.transcription_finished.emit(user_text)

            # 2. Chat (LLM)
            start_llm = time.time()
            response_list, emotion, timer_seconds = self.ai_agent.chat(user_text)
            llm_time = time.time() - start_llm
            print(f"[Timing] LLM took: {llm_time:.4f}s")
            
            # 3. Emit Result (Text only)
            # We rely on VoiceManager in PetWindow to handle TTS asynchronously.
            if timer_seconds:
                self.timer_signal.emit(timer_seconds, response_list)
            else:
                self.chat_finished.emit(response_list, emotion)
            
            total_time = time.time() - start_total
            print(f"[Timing] Total Worker Pipeline (ASR+LLM) took: {total_time:.4f}s")

         except Exception as e:
            self.error_occurred.emit(str(e))

    @pyqtSlot(str)
    def do_chat(self, text):
        """Handle text chat request. If screen awareness is enabled, auto-attach screenshot."""
        try:
            # Screen awareness: auto-attach latest frame
            if (self.screen_watcher
                    and self.screen_watcher.is_enabled()
                    and self.screen_watcher.get_latest_frame() is not None):
                frame = self.screen_watcher.get_latest_frame()
                print(f"👁️ Screen awareness: attaching screenshot to chat")
                response_list, _, emotion = self.ai_agent.analyze_image(frame, text)
                self.chat_finished.emit(response_list, emotion)
            else:
                response_list, emotion, timer_seconds = self.ai_agent.chat(text)
                if timer_seconds:
                    self.timer_signal.emit(timer_seconds, response_list)
                else:
                    self.chat_finished.emit(response_list, emotion)
        except Exception as e:
            self.error_occurred.emit(str(e))

    @pyqtSlot()
    def do_start_listening(self):
        def on_recording_done(audio_data):
            self.listening_finished.emit()
            if audio_data:
                self._process_audio_signal.emit(audio_data)
            # Else? Silent or cancelled.
        
        try:
            self.ai_agent.start_recording(callback=on_recording_done)
        except Exception as e:
            self.error_occurred.emit(str(e))

    @pyqtSlot()
    def do_stop_listening(self):
        try:
            self.ai_agent.stop_recording()
        except Exception as e:
            self.error_occurred.emit(str(e))

    @pyqtSlot(object, str)
    def do_analyze_image(self, pil_image, prompt):
        """Handle image analysis with comprehensive error handling."""
        print(f"🖼️ AI Worker: Starting image analysis with prompt: {prompt[:50]}...")
        try:
            response_list, _, emotion = self.ai_agent.analyze_image(pil_image, prompt)
            print(f"✅ AI Worker: Image analysis completed successfully")
            # Use chat_finished so Window handles it uniformly (Bubble + Voice)
            self.chat_finished.emit(response_list, emotion)
        except Exception as e:
            print(f"❌ AI Worker: Image analysis failed: {e}")
            import traceback
            traceback.print_exc()
            error_msg = str(e)
            if "timeout" in error_msg.lower():
                error_msg = "分析超时，请检查网络连接或稍后重试"
            elif "connection" in error_msg.lower():
                error_msg = "网络连接失败，请检查网络状态"
            elif "api" in error_msg.lower():
                error_msg = "AI服务暂时不可用，请稍后重试"
            else:
                error_msg = f"分析失败: {error_msg[:100]}"
            self.error_occurred.emit(error_msg)

    @pyqtSlot(str)
    def do_analyze_error(self, text):
        try:
            response_list, emotion, _ = self.ai_agent.analyze_error(text)
            self.chat_finished.emit(response_list, emotion)
        except Exception as e:
            self.error_occurred.emit(str(e))

    @pyqtSlot(str)
    def do_translate_text(self, text):
        try:
            response_list, emotion, _ = self.ai_agent.translate_text(text)
            self.chat_finished.emit(response_list, emotion)
        except Exception as e:
            self.error_occurred.emit(str(e))

    @pyqtSlot(str)
    def do_explain_grammar(self, text):
        try:
            response_list, emotion, _ = self.ai_agent.explain_grammar(text)
            self.chat_finished.emit(response_list, emotion)
        except Exception as e:
            self.error_occurred.emit(str(e))
