"""Stage 3 tests. Run ONE at a time:
    python tests\\test_stage3.py devices
    python tests\\test_stage3.py mic
    python tests\\test_stage3.py speak
    python tests\\test_stage3.py listen
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def devices():
    from voice.microphone import list_input_devices
    from voice.tts import list_voices
    print("Microphones (number, name):")
    for i, name in list_input_devices():
        print(f"  {i}: {name}")
    print("\nVoices (number, name):")
    for i, name in list_voices():
        print(f"  {i}: {name}")
    print("\nSet VOICE_INPUT_DEVICE=<number> or VOICE_INDEX=<number> in .env to choose.")


def mic():
    from voice.microphone import Microphone, rms
    m = Microphone()
    m.open()
    print("Stay quiet for 2 seconds...")
    ambient = m.calibrate()
    print(f"Background noise: {ambient:.4f} | speech threshold: {m.threshold:.4f}")
    print("Now talk normally for 8 seconds. Bars should grow when you speak:")
    end = time.time() + 8
    while time.time() < end:
        level = rms(m.read_block())
        bar = "#" * min(int(level * 400), 60)
        print(f"{'SPEECH' if level > m.threshold else '      '} |{bar}")
        time.sleep(0.1)
    m.close()
    print("Mic test finished. Did the SPEECH label appear when you talked?")


def speak():
    from voice.tts import Speaker
    s = Speaker()
    s.speak("Hello. I am Jarvis. If you can hear this, my voice is working.")
    s.wait()
    print("Did you hear the voice? If not, check volume and speakers.")


def listen():
    from voice.microphone import Microphone
    from voice.stt import SpeechToText
    m = Microphone()
    m.open()
    stt = SpeechToText()
    print("Calibrating - stay quiet for 2 seconds...")
    m.calibrate()
    print("Speak one sentence now...")
    audio = m.listen(wait_seconds=15)
    m.close()
    if audio is None:
        print("FAILED: heard nothing. Lower VOICE_SENSITIVITY (try 2.0) or check mic.")
        return
    print(f"Recorded {len(audio) / 16000:.1f} seconds. Transcribing...")
    text = stt.transcribe(audio)
    print("I heard:", repr(text))
    print("SUCCESS" if text else "FAILED: no words recognised.")


if __name__ == "__main__":
    modes = {"devices": devices, "mic": mic, "speak": speak, "listen": listen}
    if len(sys.argv) != 2 or sys.argv[1] not in modes:
        print(__doc__)
    else:
        modes[sys.argv[1]]()
