"""Shows your .env file (secrets hidden), finds mistakes, and shows what JARVIS will use.
Run:  python tests\\check_env.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import envfile

envfile.load_env()
print("Your .env file (secret values hidden):\n")
for line in envfile.summary():
    print(line)

print("\nProblems found:")
found = envfile.problems()
print("  none" if not found else "\n".join("  - " + p for p in found))

print("\nWhat JARVIS will use:")
for name in ("OLLAMA_MODE", "OLLAMA_LOCAL_MODEL", "OLLAMA_CLOUD_MODEL", "OLLAMA_VISION_MODEL",
             "OLLAMA_THINK", "PIPER_VOICE", "VOICE_ENGINE"):
    print(f"  {name} = {os.getenv(name) or '(not set)'}")
print("  OLLAMA_API_KEY =", "set" if os.getenv("OLLAMA_API_KEY") else "(not set)")
mode = (os.getenv("OLLAMA_MODE") or "local").lower()
need = "OLLAMA_LOCAL_MODEL" if mode == "local" else "OLLAMA_CLOUD_MODEL"
if not os.getenv(need):
    print(f"\n=> {need} is empty. Add a line such as:  {need}=gemma4:e2b")
