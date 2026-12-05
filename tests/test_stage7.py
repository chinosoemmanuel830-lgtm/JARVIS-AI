"""Stage 7 tests for camera vision. Run:  python tests\\test_stage7.py
Uses a FAKE camera and FAKE AI, so no real camera turns on and nothing is saved."""
import json
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import cv2

from computer_vision import analysis
from computer_vision.assistant import VisionAssistant
from computer_vision.camera import Camera
from integrations.computer.assistant import ComputerAssistant

passed = failed = 0


def check(name, ok):
    global passed, failed
    passed, failed = (passed + 1, failed) if ok else (passed, failed + 1)
    print("PASS " if ok else "FAIL ", name)


class FakeCap:
    """A pretend camera: grey picture with a white square that moves."""
    def __init__(self, ok=True, frames_ok=True):
        self.ok, self.frames_ok, self.n, self.released = ok, frames_ok, 0, False
    def isOpened(self): return self.ok
    def set(self, *a): pass
    def release(self): self.released = True
    def read(self):
        if not self.frames_ok:
            return False, None
        self.n += 1
        f = np.full((240, 320, 3), 90, np.uint8)
        x = 20 + (self.n % 10) * 25
        f[80:160, x:x + 60] = 255
        return True, f


events = []
cam = Camera(index=0, idle_seconds=600, on_event=lambda lvl, t: events.append((lvl, t)),
             capture_factory=lambda i: FakeCap())

# ---- camera basics
check("camera starts off", not cam.is_on and cam.status()["on"] is False)
check("no picture while off", cam.frame() is None and cam.jpeg() is None)
ok, msg = cam.start()
check("camera turns on", ok and cam.is_on)
time.sleep(1.4)
st = cam.status()
check("movement is measured", st["motion"] > 0)
jpg = cam.jpeg()
check("jpeg picture available", jpg is not None and jpg[:2] == b"\xff\xd8")
check("auto-off timer is shown", 0 < st["auto_off_in"] <= 600)
cam.stop()
check("camera turns off and forgets the picture", not cam.is_on and cam.frame() is None)
check("on/off events reported", [e[1] for e in events][:2] == ["Camera turned ON.", "Camera turned OFF."])

bad = Camera(capture_factory=lambda i: FakeCap(ok=False))
ok, msg = bad.start()
check("camera that cannot open gives a clear message", (not ok) and "could not open" in msg)
ok, msg = Camera(capture_factory=lambda i: FakeCap(frames_ok=False)).start()
check("camera with no picture gives a clear message", (not ok) and "no picture" in msg)

idle_events = []
short = Camera(idle_seconds=1, on_event=lambda l, t: idle_events.append(t), capture_factory=lambda i: FakeCap())
short.start()
time.sleep(2.2)
check("camera switches itself off when unused", not short.is_on and any("automatically" in t for t in idle_events))

# ---- analysis
a = np.zeros((120, 160), np.uint8)
b = a.copy(); b[40:80, 0:30] = 255
pct, where = analysis.change_summary(cv2, a, b)
check("change on the left is located", pct > 5 and "left" in where)
b = a.copy(); b[40:80, 130:160] = 255
check("change on the right is located", "right" in analysis.change_summary(cv2, a, b)[1])
check("no change is reported as zero", analysis.change_summary(cv2, a, a)[0] == 0)
big = np.zeros((1080, 1920, 3), np.uint8)
enc = cv2.imdecode(np.frombuffer(analysis.encode_for_model(cv2, big), np.uint8), 1)
check("pictures are shrunk before the AI sees them", max(enc.shape[:2]) <= 768)
print("INFO  face detector available:", analysis.load_face_cascade(cv2) is not None)
try:
    img = np.full((200, 600, 3), 255, np.uint8)
    cv2.putText(img, "HELLO 42", (30, 120), cv2.FONT_HERSHEY_SIMPLEX, 3, (0, 0, 0), 6)
    text = " ".join(analysis.read_text(img)).upper().replace("0", "O")
    check("text is read from a picture", "HELLO" in text and "42" in text.replace("O", "0"))
except RuntimeError as e:
    print("SKIP  text reading:", e)

# ---- brain: vision model choice (fake AI)
import ai_brain.brain as brain


class FakeClient:
    def __init__(self, caps): self.caps, self.sent = caps, []
    def show(self, model):
        class R: pass
        r = R(); r.capabilities = self.caps; return r
    def chat(self, model, messages, **kw):
        self.sent.append((model, messages))
        return {"message": {"content": "A grey room with a white square."}}


def make_brain(mode, caps):
    b = brain.Jarvis.__new__(brain.Jarvis)
    b.mode, b.model, b.client, b.extra, b.history = mode, "chatmodel", FakeClient(caps), {}, []
    return b

os.environ.pop("OLLAMA_VISION_MODEL", None)
b = make_brain("local", ["completion", "vision"])
check("local vision model can answer", "grey room" in b.vision_ask("what?", b"img"))
check("picture is passed to the model", b.client.sent[0][1][1]["images"] == [b"img"])
try:
    make_brain("local", ["completion"]).vision_ask("what?", b"img"); check("model without vision is refused", False)
except brain.BrainError as e:
    check("model without vision is refused", "cannot see images" in str(e))
try:
    make_brain("cloud", ["vision"]).vision_ask("what?", b"img"); check("cloud needs your permission", False)
except brain.BrainError as e:
    check("cloud needs your permission", "stay on this computer" in str(e))
check("cloud works once allowed", "grey room" in make_brain("cloud", ["vision"]).vision_ask("what?", b"i", allow_cloud=True))

# ---- commands through the computer assistant
tmp = tempfile.mkdtemp()
files = os.path.join(tmp, "Files"); os.makedirs(files)
cfg = os.path.join(tmp, "p.json")
json.dump({"approved_folders": [files], "approved_apps": {}}, open(cfg, "w"))
asked = []
ca = ComputerAssistant(config_path=cfg, data_dir=os.path.join(tmp, "data"))
cam2 = Camera(capture_factory=lambda i: FakeCap())
va = VisionAssistant(cam2, lambda prompt, jpeg: asked.append((prompt, len(jpeg))) or "I see a grey room.", ca)
ca.add_routes(va.routes())


def run(t):
    r = ca.handle(t)
    return None if r is None else r.reply

check("asking while camera is off explains how to turn it on", "camera is off" in run("what do you see"))
r = run("turn on the camera")
check("turning on needs approval", "approval" in r and not cam2.is_on)
run("no")
check("denying keeps the camera off", not cam2.is_on)
run("turn on the camera"); run("yes")
check("approving turns it on", cam2.is_on)
check("describe uses the vision model", "grey room" in run("what do you see") and asked and asked[-1][1] > 100)
run("look and tell me what colour is the cup")
check("custom question is passed on", "what colour is the cup" in asked[-1][0].lower())
time.sleep(0.8)
reply = run("is anyone there").lower()
check("person check answers honestly (fake picture has no face)",
      "do not see a face" in reply or "do not see anyone" in reply or "not available" in reply)
reply = run("what changed").lower()
check("what changed gives a clear answer", "changed" in reply or "nothing significant" in reply)
r = run("take a snapshot")
check("snapshot asks first and saves nothing yet", "approval" in r and not os.path.exists(os.path.join(files, "Snapshots")))
run("yes")
shots = os.listdir(os.path.join(files, "Snapshots"))
check("approved snapshot is saved as a jpeg", len(shots) == 1 and shots[0].endswith(".jpg"))
def failing_ask(prompt, jpeg):
    raise brain.BrainError("The model “llama3.2:3b” cannot see images. Install a vision model.")
va.ask_model = failing_ask
check("AI errors are explained, not hidden", "cannot see images" in run("what do you see"))
va.ask_model = lambda prompt, jpeg: "I see a grey room."
run("turn off the camera")
check("camera turns off by command", not cam2.is_on)
check("normal chat is not intercepted", run("what is the capital of France") is None)
log = open(os.path.join(tmp, "data", "actions.log")).read()
check("camera actions are in the audit log", "camera_look" in log and "camera_off" in log)

print(f"\n{passed} passed, {failed} failed")
print("SUCCESS: Stage 7 camera logic works." if failed == 0 else "Some tests failed - read above.")
