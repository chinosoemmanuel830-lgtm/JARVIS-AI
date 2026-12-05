"""Plays one sentence in every Piper voice you have downloaded, so you can pick one.
Run:  python tests\\try_voices.py"""
import glob
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from config import voice_settings as cfg

SENTENCE = "Good evening. I am Jarvis. All systems are online, and ready to assist you."

models = sorted(glob.glob(os.path.join(cfg.VOICES_DIR, "*.onnx")))
if not models:
    print("No voices found in the 'voices' folder. Download one first, for example:")
    print("  python -m piper.download_voices --download-dir voices en_GB-alba-medium")
    sys.exit(1)

for model in models:
    name = os.path.basename(model)[:-5]
    print(f"\nNow playing: {name}")
    subprocess.run(
        [sys.executable, "-m", "voice.speak_worker", "piper", str(cfg.SPEECH_RATE),
         str(cfg.SPEECH_VOLUME), "0", model],
        input=(SENTENCE + "\n").encode("utf-8"), cwd=ROOT)

print("\nTo use one, put its name in your .env file, for example:")
print("  PIPER_VOICE=" + os.path.basename(models[0])[:-5])
