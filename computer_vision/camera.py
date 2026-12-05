"""Camera control. Private by default: off until asked, switches itself off when
unused, and keeps only the latest picture in memory (nothing is saved to disk)."""
import os
import sys
import threading
import time

from computer_vision import analysis


class Camera:
    def __init__(self, index=None, idle_seconds=None, on_event=None, capture_factory=None):
        self.index = int(os.getenv("CAMERA_INDEX", "0")) if index is None else index
        self.idle_seconds = (int(os.getenv("CAMERA_IDLE_SECONDS", "600"))
                             if idle_seconds is None else idle_seconds)
        self._on_event = on_event or (lambda level, text: None)
        self._factory = capture_factory          # for tests: fake camera
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = None
        self._cap = None
        self._frame = None
        self._last_touch = time.time()
        self._baseline = None
        self._faces_seen_at = 0.0
        self._was_present = False
        self.faces = 0
        self.face_detection = False
        self.motion = 0.0
        self.since = None
        self.error = None

    # ---------- state ----------
    @property
    def is_on(self):
        return self._thread is not None and self._thread.is_alive() and not self._stop.is_set()

    def touch(self):
        """Tell the camera it is still being used (resets the auto-off timer)."""
        self._last_touch = time.time()

    def status(self):
        on = self.is_on
        left = max(0, int(self.idle_seconds - (time.time() - self._last_touch))) if on else 0
        return {"on": on, "motion": self.motion if on else 0.0,
                "faces": self.faces if on else 0,
                "person_present": bool(on and time.time() - self._faces_seen_at < 3),
                "face_detection": self.face_detection, "auto_off_in": left,
                "index": self.index, "error": self.error}

    # ---------- start / stop ----------
    def _open(self):
        if self._factory:
            return self._factory(self.index)
        import cv2
        cap = (cv2.VideoCapture(self.index, cv2.CAP_DSHOW)
               if sys.platform.startswith("win") else cv2.VideoCapture(self.index))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        return cap

    def start(self):
        """Returns (ok, message)."""
        if self.is_on:
            return True, "The camera is already on."
        try:
            cap = self._open()
        except Exception as e:
            self.error = f"Could not start the camera ({type(e).__name__})."
            return False, self.error
        if not cap.isOpened():
            cap.release()
            self.error = ("I could not open the camera. It may be in use by another program, "
                          "blocked in Windows privacy settings, or CAMERA_INDEX may be wrong.")
            return False, self.error
        for _ in range(5):                       # let auto-exposure settle
            cap.read()
        ok, frame = cap.read()
        if not ok or frame is None:
            cap.release()
            self.error = "The camera opened but gave no picture. Another program may be using it."
            return False, self.error
        self._cap = cap
        self._frame = frame
        self._baseline = None
        self._was_present = False
        self._stop.clear()
        self._last_touch = time.time()
        self.since = time.time()
        self.error = None
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        self._on_event("info", "Camera turned ON.")
        return True, "The camera is on."

    def stop(self, reason="Camera turned OFF."):
        was_on = self.is_on
        self._stop.set()
        t = self._thread
        if t is not None and t is not threading.current_thread():
            t.join(timeout=3)
        with self._lock:
            self._frame = None                   # do not keep pictures in memory
        self.faces, self.motion = 0, 0.0
        if was_on:
            self._on_event("info", reason)

    # ---------- background loop ----------
    def _loop(self):
        import cv2
        cascade = analysis.load_face_cascade(cv2)
        self.face_detection = cascade is not None
        prev, last_check, failures = None, 0.0, 0
        auto_off = False
        try:
            while not self._stop.is_set():
                ok, frame = self._cap.read()
                if not ok or frame is None:
                    failures += 1
                    if failures > 40:
                        self.error = "The camera stopped sending pictures."
                        break
                    time.sleep(0.05)
                    continue
                failures = 0
                with self._lock:
                    self._frame = frame
                now = time.time()
                if now - last_check >= 0.5:
                    last_check = now
                    gray = analysis.small_gray(cv2, frame)
                    if prev is not None:
                        self.motion = analysis.motion_percent(cv2, prev, gray)
                    prev = gray
                    if cascade is not None:
                        g = cv2.cvtColor(cv2.resize(frame, (320, 240)), cv2.COLOR_BGR2GRAY)
                        found = cascade.detectMultiScale(cv2.equalizeHist(g), 1.2, 5, minSize=(30, 30))
                        self.faces = len(found)
                        if self.faces:
                            self._faces_seen_at = now
                        present = self.faces > 0 or (now - self._faces_seen_at < 3)
                        if present != self._was_present:      # someone arrived or left
                            self._was_present = present
                            self._on_event("info", "Someone entered the camera view." if present
                                           else "The camera view is now empty.")
                if self.idle_seconds and now - self._last_touch > self.idle_seconds:
                    auto_off = True
                    break
                time.sleep(0.03)
        finally:
            self._stop.set()
            try:
                self._cap.release()
            except Exception:
                pass
            with self._lock:
                self._frame = None
            self.faces, self.motion = 0, 0.0
            if auto_off:
                self._on_event("warn", "Camera switched OFF automatically (not used for a while).")
            elif self.error:
                self._on_event("error", self.error)

    # ---------- pictures ----------
    def frame(self):
        with self._lock:
            return None if self._frame is None else self._frame.copy()

    def jpeg(self, quality=70):
        import cv2
        f = self.frame()
        if f is None:
            return None
        ok, buf = cv2.imencode(".jpg", f, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
        return buf.tobytes() if ok else None

    def mark_baseline(self):
        import cv2
        f = self.frame()
        if f is not None:
            self._baseline = analysis.small_gray(cv2, f)

    def changes_since_baseline(self):
        """Returns (percent, where) or None if there is no baseline yet."""
        import cv2
        f = self.frame()
        if f is None or self._baseline is None:
            return None
        return analysis.change_summary(cv2, self._baseline, analysis.small_gray(cv2, f))
