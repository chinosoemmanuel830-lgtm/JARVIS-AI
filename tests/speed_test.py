"""Measures how fast your AI is.   Run:  python tests\\speed_test.py
It sends the same short question twice: the first run may include model loading,
the second shows the normal speed."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ai_brain.brain import Jarvis, BrainError

PROMPT = "Explain in three short sentences how a battery works."


def one_run(j):
    messages = [{"role": "system", "content": "You are a concise assistant."},
                {"role": "user", "content": PROMPT}]
    start = time.perf_counter()
    first = None
    text = ""
    last = None
    for chunk in j.client.chat(model=j.model, messages=messages, stream=True, **j.extra):
        piece = chunk["message"]["content"]
        if piece and first is None:
            first = time.perf_counter() - start
        text += piece
        last = chunk
    total = time.perf_counter() - start
    first = first if first is not None else total
    tokens = getattr(last, "eval_count", None) or max(1, int(len(text) / 4))
    gen_time = max(total - first, 0.001)
    return {"first": first, "total": total, "tokens": tokens,
            "tps": tokens / gen_time,
            "load": (getattr(last, "load_duration", None) or 0) / 1e9}


def gpu_report(j):
    if j.mode != "local":
        return None
    try:
        for m in j.client.ps()["models"]:
            size, vram = m["size"], m["size_vram"]
            if vram == 0:
                return "CPU only (no GPU is being used)"
            return f"{round(vram / size * 100)}% of the model is on the GPU"
    except Exception:
        return None
    return None


try:
    jarvis = Jarvis()
except Exception as e:
    print("Setup problem:", e)
    sys.exit(1)

print(f"Mode: {jarvis.mode} | Model: {jarvis.model}")
print(f"Speed settings in use: {jarvis.extra or 'defaults'}\n")
try:
    runs = []
    for n in (1, 2):
        print(f"Run {n}: asking...", flush=True)
        r = one_run(jarvis)
        runs.append(r)
        print(f"  time to first word : {r['first']:.1f} s"
              + (f"  (model loading took {r['load']:.1f} s)" if r["load"] > 0.5 else ""))
        print(f"  total time         : {r['total']:.1f} s")
        print(f"  writing speed      : about {r['tps']:.0f} words-pieces (tokens) per second")
except BrainError as e:
    print("FAILED:", e)
    sys.exit(1)
except Exception as e:
    print("FAILED:", type(e).__name__, "-", e)
    sys.exit(1)

gpu = gpu_report(jarvis)
if gpu:
    print(f"\nProcessor: {gpu}")

r = runs[1]
print("\nWhat this means:")
if r["tps"] >= 20:
    print("  - Writing speed is good. Spoken replies should feel quick.")
elif r["tps"] >= 8:
    print("  - Writing speed is OK. Streaming speech will help a lot.")
else:
    print("  - Writing speed is slow. Try a smaller model, or switch to Cloud in the dashboard.")
if r["first"] > 4:
    print("  - A long wait before the first word. A 'thinking' (reasoning) model, a large model,")
    print("    or a slow CPU can cause this. Try OLLAMA_THINK=false, or a smaller model.")
if runs[0]["first"] > runs[1]["first"] + 3:
    print("  - The first run was much slower: that was the model loading into memory.")
    print("    OLLAMA_KEEP_ALIVE in .env keeps it loaded between questions.")
