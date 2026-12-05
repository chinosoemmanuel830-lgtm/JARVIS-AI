"""Connects Python to Ollama (local or cloud) using settings from .env."""
import os
from ollama import Client

from config import envfile

envfile.load_env()


def cloud_key_present():
    key = os.getenv("OLLAMA_API_KEY", "").strip()
    return bool(key) and not key.startswith("your-key")


def get_client_and_model(mode=None, model=None):
    """Return (client, model_name, mode).
    With no arguments, uses OLLAMA_MODE and the model names from .env."""
    mode = (mode or os.getenv("OLLAMA_MODE", "local")).strip().lower()

    if mode == "cloud":
        if not cloud_key_present():
            raise RuntimeError("OLLAMA_API_KEY is missing in your .env file.")
        client = Client(
            host=os.getenv("OLLAMA_CLOUD_HOST", "https://ollama.com"),
            headers={"Authorization": f"Bearer {os.getenv('OLLAMA_API_KEY').strip()}"},
        )
        model = (model or os.getenv("OLLAMA_CLOUD_MODEL", "")).strip()
    elif mode == "local":
        client = Client(host=os.getenv("OLLAMA_LOCAL_HOST", "http://localhost:11434"))
        model = (model or os.getenv("OLLAMA_LOCAL_MODEL", "")).strip()
    else:
        raise RuntimeError("OLLAMA_MODE must be 'local' or 'cloud'.")

    if not model or model.startswith("put-a-cloud"):
        hint = ""
        found = envfile.problems()
        if found:
            hint = " Your .env file has problems: " + " | ".join(found[:3])
        raise RuntimeError(f"No valid model name set for mode '{mode}' in .env.{hint} "
                           "Run:  python tests\\check_env.py")
    return client, model, mode


def _model_name(m):
    for key in ("model", "name"):
        try:
            value = m[key]
            if value:
                return value
        except Exception:
            pass
    return getattr(m, "model", None)


def list_local_models():
    """Return (list_of_names, error_text_or_None) for models installed locally."""
    try:
        client = Client(host=os.getenv("OLLAMA_LOCAL_HOST", "http://localhost:11434"))
        names = [_model_name(m) for m in client.list()["models"]]
        return [n for n in names if n], None
    except Exception:
        return [], "Cannot reach local Ollama. Open the Ollama app and try again."
