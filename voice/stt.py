"""Speech-to-text using faster-whisper (runs fully on your computer)."""
from faster_whisper import WhisperModel

from config import voice_settings as cfg
from voice.text_utils import is_junk


class SpeechToText:
    def __init__(self):
        print(f"Loading speech model '{cfg.WHISPER_MODEL}' "
              "(the first run downloads it, please wait)...")
        self.model = WhisperModel(cfg.WHISPER_MODEL, device="cpu", compute_type="int8")

    def transcribe(self, audio):
        """audio: float32 numpy array at 16 kHz. Returns text ('' if nothing)."""
        if audio is None or len(audio) < cfg.SAMPLE_RATE * 0.4:
            return ""
        segments, _ = self.model.transcribe(
            audio, language=cfg.LANGUAGE, beam_size=1, vad_filter=True
        )
        text = " ".join(s.text.strip() for s in segments).strip()
        return "" if is_junk(text) else text
