"""Voice settings. Every value can be overridden in your .env file."""
import os
from config import envfile

envfile.load_env()


def _bool(name, default):
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


def _device(value):
    value = value.strip()
    if not value:
        return None            # use the Windows default microphone
    return int(value) if value.isdigit() else value


PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLE_RATE = 16000                       # what the speech model expects
WAKE_PHRASE = os.getenv("VOICE_WAKE_PHRASE", "jarvis").strip().lower()
WHISPER_MODEL = os.getenv("VOICE_WHISPER_MODEL", "base.en")   # or tiny.en (faster)
LANGUAGE = os.getenv("VOICE_LANGUAGE", "en")

# Microphone sensitivity: speech must be this many times louder than the
# background noise. Lower number = more sensitive. Try 2.0 to 5.0.
SENSITIVITY = float(os.getenv("VOICE_SENSITIVITY", "3.0"))
INPUT_DEVICE = _device(os.getenv("VOICE_INPUT_DEVICE", ""))
SILENCE_SECONDS = float(os.getenv("VOICE_SILENCE_SECONDS", "0.9"))  # pause that ends a sentence
MAX_RECORD_SECONDS = 20

# Voice output engine: "auto" (Piper if its voice file exists, else Windows),
# "piper", or "windows".
VOICE_ENGINE = os.getenv("VOICE_ENGINE", "auto").strip().lower()
PIPER_VOICE = os.getenv("PIPER_VOICE", "en_GB-alan-medium").strip()
VOICES_DIR = os.path.join(PROJECT_ROOT, "voices")


def piper_model_path():
    return os.path.join(VOICES_DIR, PIPER_VOICE + ".onnx")


def active_engine():
    """Which speech engine will really be used right now."""
    if VOICE_ENGINE == "windows":
        return "windows"
    if os.path.isfile(piper_model_path()) and os.path.isfile(piper_model_path() + ".json"):
        return "piper"
    return "windows"


SPEECH_RATE = int(os.getenv("VOICE_RATE", "175"))
SPEECH_VOLUME = float(os.getenv("VOICE_VOLUME", "1.0"))
VOICE_INDEX = int(os.getenv("VOICE_INDEX", "0"))

# Interrupting JARVIS by speaking. Use a headset, or speakers will trigger it.
ALLOW_INTERRUPT = _bool("VOICE_INTERRUPT", False)

# After the wake phrase, JARVIS keeps listening this long for follow-ups.
CONVERSATION_SECONDS = int(os.getenv("VOICE_CONVERSATION_SECONDS", "30"))
