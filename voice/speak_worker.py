"""Speaks text in its own process so it can be stopped instantly.
Usage (internal): python -m voice.speak_worker ENGINE RATE VOLUME VOICE_INDEX PIPER_MODEL
Reads lines of text from stdin until it is closed. With Piper, each line is spoken as soon
as it arrives, so JARVIS can start talking while the AI is still writing.
"""
import json
import queue
import subprocess
import sys
import threading


class PiperFailed(Exception):
    """Piper could not produce any audio (so the Windows voice can take over)."""


class FeedState:
    def __init__(self):
        self.spoken = []                    # every line handed to Piper (for the fallback)
        self.eof = threading.Event()        # set when the end of the text was reached


def speak_windows(lines, rate, volume, voice_index):
    """Speak each line as soon as it arrives (lines can be a live iterator)."""
    import pyttsx3

    engine = pyttsx3.init()
    engine.setProperty("rate", rate)
    engine.setProperty("volume", volume)
    voices = engine.getProperty("voices")
    if voices and 0 <= voice_index < len(voices):
        engine.setProperty("voice", voices[voice_index].id)
    for line in lines:
        engine.say(line)
        engine.runAndWait()


def piper_command(model, rate):
    """Command that makes Piper stream raw 16-bit audio to stdout."""
    length_scale = max(0.5, min(2.0, 175.0 / max(rate, 50)))   # bigger = slower speech
    return [sys.executable, "-m", "piper", "--model", model, "--output-raw",
            "--length-scale", f"{length_scale:.3f}", "--sentence-silence", "0.2"]


def speak_piper_stream(q, rate, volume, model, state, command=None):
    """Play Piper's audio while lines are still arriving on queue q (None = the end)."""
    import numpy as np
    import sounddevice as sd

    with open(model + ".json", encoding="utf-8") as f:
        sample_rate = int(json.load(f)["audio"]["sample_rate"])

    proc = subprocess.Popen(command or piper_command(model, rate),
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE)
    errors = []
    stop_feed = threading.Event()

    def feed():
        while not stop_feed.is_set():
            try:
                item = q.get(timeout=0.1)
            except queue.Empty:
                continue
            if item is None:
                state.eof.set()
                try:
                    proc.stdin.close()
                except OSError:
                    pass
                return
            state.spoken.append(item)
            try:
                proc.stdin.write(item.encode("utf-8") + b"\n")
                proc.stdin.flush()
            except OSError:
                pass                          # Piper died; we keep the text for the fallback

    feeder = threading.Thread(target=feed, daemon=True)
    feeder.start()
    threading.Thread(target=lambda: errors.append(proc.stderr.read()), daemon=True).start()

    stream = sd.RawOutputStream(samplerate=sample_rate, channels=1, dtype="int16")
    prebuffer = int(sample_rate * 2 * 0.35)       # collect ~0.35 s first to avoid stutter
    held, held_bytes, leftover = [], 0, b""
    started = False
    try:
        while True:
            chunk = proc.stdout.read1(8192)
            if not chunk:
                break
            data = leftover + chunk
            cut = len(data) // 2 * 2              # keep whole 16-bit samples only
            data, leftover = data[:cut], data[cut:]
            if not data:
                continue
            samples = np.frombuffer(data, dtype=np.int16).astype(np.float32) * volume
            data = np.clip(samples, -32768, 32767).astype(np.int16).tobytes()
            if started:
                stream.write(data)
            else:
                held.append(data)
                held_bytes += len(data)
                if held_bytes >= prebuffer:
                    stream.start()
                    started = True
                    stream.write(b"".join(held))
                    held = []
        if not started and held:
            stream.start()
            started = True
            stream.write(b"".join(held))
        if started:
            stream.stop()                         # waits until the audio has finished
    finally:
        stream.close()
        if proc.poll() is None:
            proc.kill()
    proc.wait()
    if not started:
        stop_feed.set()
        feeder.join(timeout=1)
        detail = (errors[0].decode("utf-8", "replace")[-400:] if errors else "").strip()
        raise PiperFailed(detail or "no audio produced")


def main():
    engine = sys.argv[1]
    rate, volume = int(sys.argv[2]), float(sys.argv[3])
    voice_index = int(sys.argv[4])
    model = sys.argv[5] if len(sys.argv) > 5 else ""

    q = queue.Queue()

    def read_stdin():
        for raw in iter(sys.stdin.buffer.readline, b""):
            line = raw.decode("utf-8", "replace").strip()
            if line:
                q.put(line)
        q.put(None)

    threading.Thread(target=read_stdin, daemon=True).start()

    state = FeedState()
    if engine == "piper":
        try:
            speak_piper_stream(q, rate, volume, model, state)
            return
        except PiperFailed as e:
            print(f"[voice] Piper failed ({e}). Using the Windows voice instead.",
                  file=sys.stderr)

    # Windows voice (or Piper fallback): speak lines as they arrive.
    def live_lines():
        for line in state.spoken:                 # lines Piper never got to speak
            yield line
        while not state.eof.is_set():
            item = q.get()
            if item is None:
                break
            yield item

    speak_windows(live_lines(), rate, volume, voice_index)


if __name__ == "__main__":
    main()
