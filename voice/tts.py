"""Text-to-speech. Speech runs in a separate process so it can be interrupted.
Use speak(text) for a whole text, or begin() / feed(line) / end() to speak while
the text is still being written."""
import os
import subprocess
import sys

from config import voice_settings as cfg
from voice.text_utils import clean_for_speech

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Speaker:
    def __init__(self):
        self._proc = None

    def begin(self):
        """Start the voice engine now (it loads while the AI is still thinking)."""
        self.stop()
        self._proc = subprocess.Popen(
            [sys.executable, "-m", "voice.speak_worker", cfg.active_engine(),
             str(cfg.SPEECH_RATE), str(cfg.SPEECH_VOLUME), str(cfg.VOICE_INDEX),
             cfg.piper_model_path()],
            stdin=subprocess.PIPE,
            cwd=PROJECT_ROOT,
        )

    def feed(self, text):
        """Give one more piece of text to speak. Safe to call after stop()."""
        p = self._proc
        if p is None or p.poll() is not None or p.stdin is None or p.stdin.closed:
            return
        text = clean_for_speech(text)
        if not text:
            return
        try:
            p.stdin.write(text.encode("utf-8") + b"\n")
            p.stdin.flush()
        except (OSError, ValueError):
            pass

    def end(self):
        """No more text is coming."""
        p = self._proc
        if p is not None and p.stdin is not None and not p.stdin.closed:
            try:
                p.stdin.close()
            except (OSError, ValueError):
                pass

    def speak(self, text):
        """Speak a complete text (returns immediately)."""
        self.begin()
        self.feed(text)
        self.end()

    def is_speaking(self):
        return self._proc is not None and self._proc.poll() is None

    def wait(self):
        if self._proc is not None:
            self._proc.wait()

    def stop(self):
        """Interrupt speech immediately."""
        p = self._proc
        if p is not None and p.poll() is None:
            p.terminate()
            try:
                p.wait(timeout=2)
            except subprocess.TimeoutExpired:
                p.kill()
        self._proc = None


def list_voices():
    import pyttsx3
    engine = pyttsx3.init()
    return [(i, v.name) for i, v in enumerate(engine.getProperty("voices"))]
