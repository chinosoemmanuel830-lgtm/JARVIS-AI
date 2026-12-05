"""Stage 1 test: confirms Python can talk to Ollama."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ai_brain.connection import get_client_and_model

try:
    client, model, mode = get_client_and_model()
    print(f"Mode: {mode} | Model: {model}")
    reply = client.chat(
        model=model,
        messages=[{"role": "user", "content": "Say hello in one short sentence."}],
    )
    print("Reply:", reply["message"]["content"])
    print("SUCCESS: Stage 1 connection works.")
except Exception as e:
    print("FAILED:", type(e).__name__, "-", e)
    print("Hints: local -> is the Ollama app running and does `ollama list` show your model?")
    print("       cloud -> check OLLAMA_API_KEY and OLLAMA_CLOUD_MODEL in .env")
