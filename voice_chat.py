"""Talk to JARVIS by voice.   Run:  python voice_chat.py
Options:  --text   type instead of using the microphone
          --mute   do not speak replies aloud
"""
import sys
import time

from ai_brain.brain import Jarvis, BrainError
from config import voice_settings as cfg
from voice.text_utils import extract_command, is_sleep_command
from voice.tts import Speaker


def get_reply(jarvis, text):
    print("[thinking]")
    print("JARVIS: ", end="", flush=True)
    reply = ""
    try:
        for piece in jarvis.ask(text):
            print(piece, end="", flush=True)
            reply += piece
        print()
    except BrainError as e:
        reply = f"Sorry, I have a problem. {e}"
        print(f"\n[Error] {e}")
    return reply


def say(speaker, mic, text, mute):
    """Speak text. Returns audio blocks if the user interrupted, else None."""
    if mute:
        return None
    print("[speaking]")
    speaker.speak(text)
    heard, loud = [], 0
    while speaker.is_speaking():
        if mic is not None and cfg.ALLOW_INTERRUPT:
            from voice.microphone import rms
            block = mic.read_block()
            heard.append(block)
            heard = heard[-20:]
            loud = loud + 1 if rms(block) > mic.threshold * 1.5 else 0
            if loud >= 8:                      # about 0.25 s of real speech
                speaker.stop()
                print("[interrupted]")
                return heard
        else:
            time.sleep(0.05)
    if mic is not None:
        mic.flush()
    return None


def text_mode(jarvis, speaker, mute):
    print("Text chat. Type /quit to exit.")
    while True:
        try:
            text = input("\nYou: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not text:
            continue
        if text == "/quit":
            break
        reply = get_reply(jarvis, text)
        say(speaker, None, reply, mute)
        speaker.wait()


def voice_mode(jarvis, speaker, mute):
    from voice.microphone import Microphone
    from voice.stt import SpeechToText

    mic = Microphone()
    mic.open()
    stt = SpeechToText()
    print("Calibrating background noise - stay quiet for 2 seconds...")
    ambient = mic.calibrate()
    print(f"Noise level {ambient:.4f} | speech threshold {mic.threshold:.4f}")
    print(f'Say "{cfg.WAKE_PHRASE}" to wake me. Say "goodbye" for standby. Ctrl+C to quit.')

    awake_until = 0.0
    lead_in = None
    try:
        while True:
            awake = time.time() < awake_until
            print("[listening]" if awake else "[standby - say the wake phrase]")
            wait = (awake_until - time.time()) if awake else None
            audio = mic.listen(wait_seconds=wait, lead_in=lead_in)
            lead_in = None
            if audio is None:
                print("[standby]")
                awake_until = 0.0
                continue

            text = stt.transcribe(audio)
            if not text:
                continue
            print(f"You said: {text}")

            woke, command = extract_command(text, cfg.WAKE_PHRASE)
            if not awake and not woke:
                print("(ignored - no wake phrase)")
                continue

            if not command:                       # only the wake phrase was said
                lead_in = say(speaker, mic, "Yes?", mute)
                awake_until = time.time() + cfg.CONVERSATION_SECONDS
                continue

            if is_sleep_command(command):
                say(speaker, mic, "Going to standby.", mute)
                awake_until = 0.0
                continue

            reply = get_reply(jarvis, command)
            lead_in = say(speaker, mic, reply, mute)
            awake_until = time.time() + cfg.CONVERSATION_SECONDS
    except KeyboardInterrupt:
        print("\nJARVIS: Goodbye.")
    finally:
        speaker.stop()
        mic.close()


def main():
    mute = "--mute" in sys.argv
    try:
        jarvis = Jarvis()
    except Exception as e:
        print("Setup problem:", e)
        return
    print(f"JARVIS online. Mode: {jarvis.mode} | Model: {jarvis.model}")
    speaker = Speaker()

    if "--text" in sys.argv:
        text_mode(jarvis, speaker, mute)
        return
    try:
        voice_mode(jarvis, speaker, mute)
    except Exception as e:
        print(f"\nVoice problem: {type(e).__name__} - {e}")
        print("Switching to text chat instead.")
        text_mode(jarvis, speaker, mute)


if __name__ == "__main__":
    main()
