"""Checks your REAL camera and vision model.
    python tests\\camera_check.py list      finds cameras
    python tests\\camera_check.py preview   shows the camera for 6 seconds (nothing is saved)
    python tests\\camera_check.py model     tests that your AI model can really see a picture
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def open_cam(i):
    import cv2
    cap = cv2.VideoCapture(i, cv2.CAP_DSHOW) if sys.platform.startswith("win") else cv2.VideoCapture(i)
    return cap


def list_cameras():
    found = 0
    for i in range(4):
        cap = open_cam(i)
        if cap.isOpened():
            ok, frame = cap.read()
            if ok and frame is not None:
                h, w = frame.shape[:2]
                print(f"Camera {i}: works ({w}x{h})")
                found += 1
        cap.release()
    if not found:
        print("No working camera found. Check that it is plugged in, not used by another program,")
        print("and allowed in Windows Settings > Privacy & security > Camera (including desktop apps).")
    else:
        print("\nIf the wrong camera is used, add CAMERA_INDEX=<number> to your .env file.")


def preview():
    import cv2
    idx = int(os.getenv("CAMERA_INDEX", "0"))
    cap = open_cam(idx)
    if not cap.isOpened():
        print(f"Could not open camera {idx}. Run the 'list' check first.")
        return
    print(f"Showing camera {idx} for 6 seconds. Nothing is recorded or saved.")
    end = time.time() + 6
    try:
        while time.time() < end:
            ok, frame = cap.read()
            if not ok:
                continue
            cv2.imshow("JARVIS camera test (closes by itself)", frame)
            if cv2.waitKey(30) & 0xFF in (ord("q"), 27):
                break
    except cv2.error:
        print("This OpenCV cannot open a window (headless build). Use: pip install \"opencv-python<5\"")
    finally:
        cap.release()
        cv2.destroyAllWindows()
    print("Did you see yourself? If yes: camera works.")


def model_check():
    import cv2
    import numpy as np
    from ai_brain.brain import Jarvis, BrainError
    from computer_vision.analysis import encode_for_model

    img = np.full((360, 640, 3), 255, np.uint8)
    cv2.circle(img, (160, 180), 90, (0, 0, 255), -1)                 # red circle (BGR)
    cv2.rectangle(img, (400, 90), (580, 270), (255, 0, 0), -1)       # blue square
    cv2.putText(img, "STOP 42", (210, 340), cv2.FONT_HERSHEY_SIMPLEX, 1.6, (0, 0, 0), 4)
    jpeg = encode_for_model(cv2, img)
    try:
        j = Jarvis()
        print(f"Chat model: {j.model} ({j.mode}). Vision model: "
              f"{os.getenv('OLLAMA_VISION_MODEL') or 'same as chat model'}")
        print("Asking the AI about a test picture (a red circle, a blue square and the text STOP 42)...")
        start = time.time()
        answer = j.vision_ask("What shapes and colours do you see, and what text is written?", jpeg)
    except BrainError as e:
        print("FAILED:", e)
        return
    print(f"\nAI answer ({time.time() - start:.0f} s):\n{answer}\n")
    low = answer.lower()
    print("Mentions a red circle :", "YES" if "red" in low and "circle" in low else "no")
    print("Mentions a blue square:", "YES" if "blue" in low and "square" in low else "no")
    print("Read the text 42      :", "YES" if "42" in low else "no")
    print("\nIf all three say YES, this model really can see. If not, try another vision model.")


if __name__ == "__main__":
    modes = {"list": list_cameras, "preview": preview, "model": model_check}
    if len(sys.argv) != 2 or sys.argv[1] not in modes:
        print(__doc__)
    else:
        modes[sys.argv[1]]()
