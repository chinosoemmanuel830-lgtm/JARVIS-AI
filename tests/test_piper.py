"""Checks the natural (Piper) voice step by step.   Run:  python tests\\test_piper.py"""
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import voice_settings as cfg

print(f"Voice name  : {cfg.PIPER_VOICE}")
print(f"Engine mode : {cfg.VOICE_ENGINE}")

# 1. Is the piper package installed?
try:
    from importlib.metadata import version
    print("1. piper-tts installed, version", version("piper-tts"))
except Exception:
    print("1. FAILED: piper-tts is not installed. Run:  pip install -r requirements.txt")
    sys.exit(1)

# 2. Is the voice downloaded?
model = cfg.piper_model_path()
if not (os.path.isfile(model) and os.path.isfile(model + ".json")):
    print(f"2. FAILED: voice files not found in the 'voices' folder:\n   {model}\n   {model}.json")
    print(f"   Download with:  python -m piper.download_voices --download-dir voices {cfg.PIPER_VOICE}")
    sys.exit(1)
print("2. voice files found")

# 3. Can Piper make audio?
wav = os.path.join(cfg.VOICES_DIR, "_test.wav")
start = time.time()
result = subprocess.run(
    [sys.executable, "-m", "piper", "--model", model, "--output-file", wav],
    input="Good evening. I am Jarvis. All systems are online.".encode("utf-8"),
    capture_output=True)
if result.returncode != 0 or not os.path.isfile(wav):
    print("3. FAILED: Piper could not create audio. Message:")
    print(result.stderr.decode("utf-8", "replace")[-600:])
    sys.exit(1)
print(f"3. Piper created audio in {time.time() - start:.1f} s ({os.path.getsize(wav)} bytes)")
os.remove(wav)

# 4. Does JARVIS speak it through the speakers?
from voice.tts import Speaker
print(f"4. Engine JARVIS will use: {cfg.active_engine()}")
s = Speaker()
s.speak("Good evening. I am Jarvis. All systems are online, and ready to assist you.")
s.wait()
print("Did you hear the new voice? If yes: SUCCESS.")
