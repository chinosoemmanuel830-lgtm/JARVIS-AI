"""Camera commands. Only the user's own sentence is matched against fixed patterns;
text found in pictures is never treated as an instruction."""
import os
import re
import time

from computer_vision import analysis
from integrations.computer import safety
from integrations.computer.actions import ActionError
from integrations.computer.assistant import ActionResult


def _r(p):
    return re.compile(p, re.IGNORECASE)


class VisionAssistant:
    def __init__(self, camera, ask_model, computer):
        self.camera = camera
        self.ask_model = ask_model        # function(prompt, jpeg_bytes) -> text
        self.computer = computer          # used for approvals and the audit log

    def routes(self):
        return [
            (_r(r"^(?:(?:turn|switch)\s+on|start|enable)\s+(?:the\s+|my\s+)?camera$"), self._on),
            (_r(r"^(?:(?:turn|switch)\s+off|stop|disable|close)\s+(?:the\s+|my\s+)?camera$"), self._off),
            (_r(r"^(?:what\s+do\s+you\s+see|what\s+can\s+you\s+see|what(?:'s|\s+is)\s+in\s+front\s+of\s+you|(?:describe|explain)\s+(?:what\s+you\s+see|the\s+camera(?:\s+view)?|the\s+scene|the\s+view|your\s+surroundings)|look\s+around)$"), self._describe),
            (_r(r"^look\s+(?:and\s+)?(?:tell\s+me|answer|check)\s+(.+)$|^using\s+the\s+camera,?\s+(.+)$"), self._question),
            (_r(r"^(?:read|ocr)\s+(?:the\s+|this\s+|any\s+)?(?:text|writing|sign|label|words)(?:\s+(?:on\s+the\s+camera|you\s+see|in\s+front\s+of\s+you))?$"), self._ocr),
            (_r(r"^(?:is\s+(?:there\s+)?(?:anyone|anybody|someone|somebody|a\s+person)(?:\s+(?:there|here|in\s+front\s+of\s+(?:you|the\s+camera)))?|(?:do|can)\s+you\s+see\s+(?:anyone|someone|me|a\s+person))$"), self._presence),
            (_r(r"^(?:what\s+(?:has\s+)?changed|(?:did|has)\s+(?:anything|something)\s+changed|anything\s+new)$"), self._changed),
            (_r(r"^(?:what\s+gesture\s+am\s+i\s+(?:making|showing)|recogni[sz]e\s+(?:my\s+)?(?:hand\s+)?gesture|what\s+(?:hand\s+)?sign\s+am\s+i\s+(?:making|showing))$"), self._gesture),
            (_r(r"^(?:take|save)\s+(?:a\s+)?(?:snapshot|photo|picture)(?:\s+of\s+(?:this|the\s+camera))?$"), self._snapshot),
        ]

    # ---------- helpers ----------
    def _off_message(self):
        return ActionResult("The camera is off. Say “turn on the camera” (I will ask for your "
                            "approval) or press the camera button on the dashboard.",
                            "The camera is off.")

    def _picture(self):
        """Returns (frame, None) or (None, ActionResult explaining why not)."""
        if not self.camera.is_on:
            return None, self._off_message()
        self.camera.touch()
        frame = self.camera.frame()
        if frame is None:
            return None, ActionResult("I am not getting a picture from the camera right now.")
        return frame, None

    def _look(self, prompt):
        import cv2
        frame, problem = self._picture()
        if problem:
            return problem
        jpeg = analysis.encode_for_model(cv2, frame)
        self.computer._audit("camera_look", prompt[:80])
        try:
            answer = self.ask_model(prompt, jpeg).strip()
        except Exception as e:                      # show the real reason, e.g. "model cannot see images"
            raise ActionError(str(e) or f"The vision request failed ({type(e).__name__}).")
        self.camera.mark_baseline()
        return ActionResult(answer, answer)

    # ---------- handlers ----------
    def _on(self, m, perms):
        if self.camera.is_on:
            return ActionResult("The camera is already on.", "The camera is already on.")

        def run():
            ok, msg = self.camera.start()
            if ok:
                self.camera.mark_baseline()
            return ActionResult(msg, msg)
        return self.computer._confirm(
            "Turn the camera ON. (A red CAMERA ON indicator shows while it is on. Nothing is "
            "recorded, and it switches off by itself after a while.)", run, "turn on the camera")

    def _off(self, m, perms):
        if not self.camera.is_on:
            return ActionResult("The camera is already off.", "The camera is already off.")
        self.camera.stop()
        self.computer._audit("camera_off", "by command")
        return ActionResult("The camera is off.", "The camera is off.")

    def _describe(self, m, perms):
        return self._look("Describe what you see in this camera picture in two or three short "
                          "sentences. Mention people, objects and anything that looks like an "
                          "obstacle. Only describe what is visible.")

    def _question(self, m, perms):
        q = (m.group(1) or m.group(2)).strip()[:300]
        return self._look("Answer this question about the picture briefly, using only what is "
                          f"visible. If you cannot tell, say so. Question: {q}")

    def _gesture(self, m, perms):
        res = self._look("Is a person in this picture making a hand gesture such as thumbs up, "
                         "thumbs down, open palm, peace sign, pointing or a fist? Answer in one "
                         "short sentence naming the gesture, or say there is none.")
        if isinstance(res, ActionResult) and self.camera.is_on:
            res.reply += "\n(Gesture recognition is experimental and depends on your AI model.)"
        return res

    def _ocr(self, m, perms):
        frame, problem = self._picture()
        if problem:
            return problem
        try:
            lines = analysis.read_text(frame)
        except RuntimeError as e:
            raise ActionError(str(e))
        self.computer._audit("camera_read_text", f"{len(lines)} lines")
        if not lines:
            return ActionResult("I could not find any readable text. Try moving closer, adding "
                                "light, or holding the text still.", "I could not find any readable text.")
        text = "\n".join(lines)
        return ActionResult("Text I can read:\n" + text, "I read: " + ". ".join(lines)[:300])

    def _presence(self, m, perms):
        if not self.camera.is_on:
            return self._off_message()
        self.camera.touch()
        s = self.camera.status()
        if not s["face_detection"]:
            return ActionResult("Face detection is not available with this OpenCV version. "
                                "Ask “what do you see” instead.")
        if s["faces"] or s["person_present"]:
            n = max(s["faces"], 1)
            msg = f"Yes, I can see {n} face{'s' if n > 1 else ''}."
        elif s["motion"] > 2:
            msg = "I do not see a face, but there is movement."
        else:
            msg = ("I do not see anyone right now. (I only detect faces turned toward the "
                   "camera.)")
        return ActionResult(msg, msg.split(" (")[0])

    def _changed(self, m, perms):
        if not self.camera.is_on:
            return self._off_message()
        self.camera.touch()
        res = self.camera.changes_since_baseline()
        self.camera.mark_baseline()
        if res is None:
            return ActionResult("I had nothing to compare with yet. I will remember this view; "
                                "ask again later.", "I will remember this view. Ask again later.")
        percent, where = res
        if percent < 2:
            msg = "Nothing significant has changed since I last looked."
        else:
            msg = f"About {percent:g}% of the picture has changed, mostly in {where}."
        return ActionResult(msg, msg)

    def _snapshot(self, m, perms):
        if not self.camera.is_on:
            return self._off_message()
        if not perms.folders:
            raise ActionError("I have no approved folder to save pictures in.")
        folder = os.path.join(safety.real(perms.folders[0]), "Snapshots")
        if not safety.in_approved(folder, perms.folders):
            raise ActionError("The snapshot folder must be inside an approved folder.")

        def run():
            data = self.camera.jpeg(quality=90)
            if data is None:
                return ActionResult("The camera is not giving a picture, so nothing was saved.")
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, f"snapshot-{time.strftime('%Y%m%d-%H%M%S')}.jpg")
            with open(path, "xb") as f:
                f.write(data)
            return ActionResult(f"Saved the snapshot as {path}", "The snapshot is saved.")
        return self.computer._confirm(f"Save one camera picture as a JPEG file in {folder}",
                                      run, "save a camera snapshot")
