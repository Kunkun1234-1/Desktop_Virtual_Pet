from PyQt6.QtCore import QObject, pyqtSignal, QTimer
from PyQt6.QtWidgets import QApplication
import re

class ClipboardMonitor(QObject):
    # Signal emits (content, type)
    # type: "error", "english", or "other" (we might not emit "other" to reduce noise)
    content_detected = pyqtSignal(str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.clipboard = QApplication.clipboard()
        self.clipboard.dataChanged.connect(self._on_clipboard_change)
        self.last_content = ""
        self.enabled = True

    def set_enabled(self, enabled: bool):
        self.enabled = enabled

    def _on_clipboard_change(self):
        if not self.enabled:
            return

        try:
            # Get text from clipboard
            text = self.clipboard.text()
            if not text or text == self.last_content:
                return
            
            self.last_content = text
            self._analyze_content(text)
            
        except Exception as e:
            print(f"Clipboard Error: {e}")

    def _analyze_content(self, text: str):
        # 1. Check for Error/Exception
        # Keywords: Error, Exception, Traceback, Failed, 报错, 异常
        # Also look for stack trace patterns like "at ... (...)" or "File "...", line ..."
        error_pattern = r"(?i)(error|exception|traceback|failed|报错|异常|stack trace)"
        stack_trace_pattern = r"(File \".+\", line \d+|at .+ \(.*\))"
        
        if len(text) > 10000: # Ignore huge texts
            return

        if re.search(error_pattern, text) or re.search(stack_trace_pattern, text):
            # Additional check: It should look like a log or message, not just the word "error" in a sentence
            # But for now, let's be sensitive and let the user ignore if false positive
            self.content_detected.emit(text, "error")
            return

        # 2. Check for English Learning Content
        # Criteria:
        # - Mostly English characters
        # - Contains spaces (sentences)
        # - Not too short (min 3 words)
        # - Not code (avoid typical code symbols like { } ; detected in high frequency)
        
        # Clean text to remove newlines for checking
        clean_text = text.strip()
        words = clean_text.split()
        
        if len(words) < 3:
            return
            
        # Check if mostly ASCII
        if not all(ord(c) < 128 for c in clean_text if not c.isspace()):
            return # Contains non-ASCII (e.g. Chinese), likely not pure English learning material
            
        # Check for code characteristics
        code_indicators = ['{', '}', ';', 'def ', 'class ', 'import ', 'return ', 'var ', 'const ', 'function', '=>', 'exit code', 'std::', 'printf', 'cout']
        if any(indicator in clean_text for indicator in code_indicators):
            return # Likely code
            
        # If we reached here, it's likely English text
        self.content_detected.emit(text, "english")
