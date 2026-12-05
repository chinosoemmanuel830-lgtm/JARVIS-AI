"""Terminal chat with JARVIS. Run:  python chat.py"""
from ai_brain.brain import Jarvis, BrainError

HELP = "Commands: /reset (forget conversation), /info (show model), /quit"


def main():
    try:
        jarvis = Jarvis()
    except Exception as e:
        print("Setup problem:", e)
        return

    print(f"JARVIS online. Mode: {jarvis.mode} | Model: {jarvis.model}")
    print(HELP)

    while True:
        try:
            text = input("\nYou: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nJARVIS: Goodbye.")
            break

        if not text:
            continue
        if text == "/quit":
            print("JARVIS: Goodbye.")
            break
        if text == "/reset":
            jarvis.reset()
            print("JARVIS: Conversation cleared.")
            continue
        if text == "/info":
            print(f"Mode: {jarvis.mode} | Model: {jarvis.model} | "
                  f"Messages remembered: {len(jarvis.history)}")
            continue

        print("JARVIS: ", end="", flush=True)
        try:
            for piece in jarvis.ask(text):
                print(piece, end="", flush=True)
            print()
        except BrainError as e:
            print(f"\n[Error] {e}")


if __name__ == "__main__":
    main()
