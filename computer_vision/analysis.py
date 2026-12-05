"""Picture analysis that runs on this computer: face check, changes, text reading."""
import numpy as np

_ocr_engine = None


def load_face_cascade(cv2):
    """Return OpenCV's face detector, or None if this OpenCV version does not have it."""
    try:
        import os
        path = os.path.join(cv2.data.haarcascades, "haarcascade_frontalface_default.xml")
        if not os.path.isfile(path) or not hasattr(cv2, "CascadeClassifier"):
            return None
        cascade = cv2.CascadeClassifier(path)
        return None if cascade.empty() else cascade
    except Exception:
        return None


def small_gray(cv2, frame, size=(160, 120)):
    gray = cv2.cvtColor(cv2.resize(frame, size), cv2.COLOR_BGR2GRAY)
    return cv2.GaussianBlur(gray, (5, 5), 0)


def motion_percent(cv2, prev, cur, threshold=25):
    return round(float((cv2.absdiff(prev, cur) > threshold).mean() * 100), 1)


def change_summary(cv2, before, after, threshold=30):
    """Compare two small grey pictures. Returns (percent_changed, where_text)."""
    mask = cv2.absdiff(before, after) > threshold
    percent = round(float(mask.mean() * 100), 1)
    if not mask.any():
        return percent, ""
    ys, xs = np.nonzero(mask)
    h, w = mask.shape
    horiz = "left" if xs.mean() < w / 3 else "right" if xs.mean() > 2 * w / 3 else "middle"
    vert = "top" if ys.mean() < h / 3 else "bottom" if ys.mean() > 2 * h / 3 else "middle"
    where = "the " + (horiz if vert == "middle" else f"{vert} {horiz}" if horiz != "middle" else vert)
    return percent, where


def encode_for_model(cv2, frame, max_side=768, quality=85):
    """Shrink and compress a picture before giving it to the vision model."""
    h, w = frame.shape[:2]
    scale = max_side / max(h, w)
    if scale < 1:
        frame = cv2.resize(frame, (int(w * scale), int(h * scale)))
    ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    if not ok:
        raise RuntimeError("Could not encode the picture.")
    return buf.tobytes()


def read_text(frame):
    """Read text in a picture with RapidOCR (local). Returns a list of text lines."""
    global _ocr_engine
    try:
        from rapidocr_onnxruntime import RapidOCR
    except ImportError:
        raise RuntimeError("To read text, run: pip install rapidocr-onnxruntime")
    if _ocr_engine is None:
        _ocr_engine = RapidOCR()
    result, _ = _ocr_engine(frame)
    if not result:
        return []
    items = sorted(result, key=lambda r: (round(r[0][0][1] / 20), r[0][0][0]))  # top to bottom
    return [text for _box, text, score in items if float(score) >= 0.5]
