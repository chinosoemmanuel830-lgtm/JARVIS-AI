<<<<<<< HEAD
# JARVIS - Stage 1

## Setup (Windows PowerShell, inside this folder)
    python -m venv venv
    .\venv\Scripts\Activate.ps1
    pip install -r requirements.txt
    copy .env.example .env

Open `.env` and edit it:
- Local test: keep OLLAMA_MODE=local and set OLLAMA_LOCAL_MODEL to a name shown by `ollama list`.
- Cloud test: set OLLAMA_MODE=cloud, paste your key into OLLAMA_API_KEY, and set
  OLLAMA_CLOUD_MODEL to a model from https://ollama.com/search?c=cloud

## Run the test
    python tests\test_stage7.py

Never share or upload your `.env` file.
=======
# JARVIS-AI
>>>>>>> bc7954da01aa260f295a7b6824422246f72678bc
