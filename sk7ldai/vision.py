"""
vision.py - local webcam recognition for Sk7ld-AI.

Two recognition engines, both local, pick one in the sidebar:

  * YOLOv8 (ultralytics)  - fast, real-time BOUNDING BOXES + class labels every
                            frame. Great for "what objects are on screen".
  * Qwen2.5-VL (Ollama)   - a vision-language model. NOT a per-frame box detector:
                            it grabs a frame every few seconds and DESCRIBES the
                            scene in words (and lists the objects it sees). Slower,
                            but it understands context, text, and unusual objects.

Both feed the same clean label/describe API the rest of Sk7ld-AI consumes:
    eng.latest_labels()   # ["laptop", "person"]
    eng.describe()        # YOLO: "I can see: 2 person, 1 laptop"
                          # VL:   a natural-language scene description

Everything is lazy-imported and defensive.

Install:
    YOLO : pip install ultralytics opencv-python
    VL   : pip install opencv-python   +   ollama pull qwen2.5vl:3b
"""

from __future__ import annotations

import os
import re
import sys
import threading
import time
from typing import Callable, Dict, List, Optional, Tuple

LogFn = Callable[[str], None]
LabelsFn = Callable[[Dict[str, int]], None]

# Model dropdown. YOLO .pt models download from Ultralytics on first use; the VL
# model is pulled with `ollama pull qwen2.5vl:3b`.
MODELS = [
    ("yolov8n (nano, boxes, default)", "yolov8n.pt"),
    ("yolov8s (small, boxes)", "yolov8s.pt"),
    ("yolov8m (medium, boxes)", "yolov8m.pt"),
    ("qwen2.5-vl:3b (Ollama, describe)", "qwen2.5vl:3b"),
]
DEFAULT_MODEL = MODELS[0][1]
DEFAULT_CONF = 0.40          # YOLO: ignore detections below this confidence
VL_INTERVAL = 4.0           # VL: seconds between scene descriptions
VL_PROMPT = (
    "You are the eyes of a security assistant looking at a webcam frame. "
    "Reply with ONE short sentence describing the scene. Then a new line: "
    "'OBJECTS: ' followed by a comma-separated list of the distinct physical "
    "objects you can see. Be concise and literal."
)


def _can_import(name: str) -> bool:
    import importlib.util
    try:
        return importlib.util.find_spec(name) is not None
    except Exception:
        return False


def is_vl_model(model_id: str) -> bool:
    """True for a vision-language (Ollama) model rather than a YOLO .pt file."""
    return "vl" in (model_id or "").lower() and not model_id.endswith(".pt")


def available(model_id: str = DEFAULT_MODEL) -> bool:
    """Can this engine run? cv2 is needed either way; YOLO also needs ultralytics."""
    if not _can_import("cv2"):
        return False
    if is_vl_model(model_id):
        return True          # also needs the Ollama model (checked at run time)
    return _can_import("ultralytics")


def missing_hint(model_id: str = DEFAULT_MODEL) -> str:
    if is_vl_model(model_id):
        return "pip install opencv-python  +  ollama pull " + model_id
    return "pip install ultralytics opencv-python"


def model_labels() -> List[str]:
    return [label for label, _ in MODELS]


def label_to_id(label: str) -> str:
    for lbl, rid in MODELS:
        if lbl == label:
            return rid
    return DEFAULT_MODEL


# ── Ollama vision helpers (VL mode) ─────────────────────────────────────
def _ollama_has_model(base_url: str, model: str) -> bool:
    import json
    import urllib.request
    try:
        with urllib.request.urlopen(base_url + "/api/tags", timeout=5) as r:
            tags = [m.get("name", "") for m in
                    json.loads(r.read().decode()).get("models", [])]
        base = model.split(":")[0]
        return any(t == model or t.split(":")[0] == base for t in tags)
    except Exception:
        return False


def _ollama_vision(base_url: str, model: str, image_b64: str, prompt: str,
                   timeout: float = 90.0) -> str:
    import json
    import urllib.request
    payload = json.dumps({
        "model": model, "prompt": prompt, "images": [image_b64],
        "stream": False,
        "options": {"temperature": 0.2, "num_predict": 200},
    }).encode("utf-8")
    req = urllib.request.Request(base_url + "/api/generate", data=payload,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode()).get("response", "").strip()


def _parse_vl(text: str) -> Tuple[str, Dict[str, int]]:
    """Split a VL reply into (description, {object: count})."""
    labels: Dict[str, int] = {}
    desc = (text or "").strip()
    m = re.search(r"OBJECTS?\s*:\s*(.+)", text or "", re.I | re.S)
    if m:
        for item in re.split(r"[,\n;]", m.group(1)):
            item = re.sub(r"^[\s\-\*\d.]+", "", item).strip(" .").lower()
            if item and 2 <= len(item) <= 30:
                labels[item] = labels.get(item, 0) + 1
        desc = (text[:m.start()].strip() or desc)
    return desc, labels


class VisionEngine:
    """
    Webcam -> (YOLO boxes | Qwen-VL description), with labels + description
    exposed via a thread-safe API. The capture loop runs in its own thread with
    its own OpenCV preview window, so it never blocks the Tk main loop.
    """

    def __init__(self, model_id: str = DEFAULT_MODEL, camera_index: int = 0,
                 conf: float = DEFAULT_CONF, ollama_url: Optional[str] = None,
                 vl_interval: float = VL_INTERVAL,
                 on_labels: Optional[LabelsFn] = None,
                 on_status: Optional[LogFn] = None):
        self.model_id = model_id
        self.camera_index = camera_index
        self.conf = conf
        self.vl_interval = vl_interval
        try:
            from . import OLLAMA_BASE_URL as _BASE
        except Exception:
            _BASE = "http://localhost:11434"
        self.ollama_url = ollama_url or _BASE
        self.on_labels = on_labels or (lambda _: None)
        self.on_status = on_status or (lambda _: None)
        self._model = None
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self._latest: Dict[str, int] = {}
        self._desc: str = ""

    # ── public, thread-safe accessors ───────────────────────────────────
    @property
    def running(self) -> bool:
        return self._running

    def latest(self) -> Dict[str, int]:
        with self._lock:
            return dict(self._latest)

    def latest_labels(self) -> List[str]:
        with self._lock:
            return sorted(self._latest.keys())

    def describe(self) -> str:
        with self._lock:
            desc, counts = self._desc, dict(self._latest)
        if is_vl_model(self.model_id) and desc:
            return desc
        if not counts:
            return ("Nothing detected right now."
                    if self._running else "Object-detection mode is off.")
        parts = ", ".join(f"{n} {lbl}" for lbl, n in
                          sorted(counts.items(), key=lambda kv: -kv[1]))
        return f"I can see: {parts}."

    def set_model(self, model_id: str):
        if model_id != self.model_id:
            self.model_id = model_id
            self._model = None     # reload on next start

    def set_camera(self, index: int):
        self.camera_index = int(index)

    # ── control ─────────────────────────────────────────────────────────
    def start(self) -> bool:
        if self._running:
            return True
        if not available(self.model_id):
            self.on_status(f"[X] This recognition model needs: "
                           f"{missing_hint(self.model_id)}")
            return False
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        return True

    def stop(self):
        self._running = False

    # ── camera open (shared) ────────────────────────────────────────────
    def _open_camera(self, cv2):
        if _is_windows() and hasattr(cv2, "CAP_DSHOW"):
            cap = cv2.VideoCapture(self.camera_index, cv2.CAP_DSHOW)
        elif (os.name == "posix" and sys.platform != "darwin"
              and hasattr(cv2, "CAP_V4L2")):
            cap = cv2.VideoCapture(self.camera_index, cv2.CAP_V4L2)
            if not cap.isOpened():
                cap.release()
                cap = cv2.VideoCapture(self.camera_index)
        else:
            cap = cv2.VideoCapture(self.camera_index)
        if not cap or not cap.isOpened():
            self.on_status(f"[X] Could not open webcam {self.camera_index}.")
            try:
                from . import devices
                for ln in devices.camera_diagnostics():
                    self.on_status("    " + ln)
            except Exception:
                pass
            return None
        return cap

    # ── main thread dispatch ────────────────────────────────────────────
    def _loop(self):
        try:
            import cv2
        except Exception as exc:  # noqa: BLE001
            self.on_status(f"[X] OpenCV import failed: {exc}")
            self._running = False
            return
        cap = self._open_camera(cv2)
        if cap is None:
            self._running = False
            return
        win = "SK7LD-AI // Object Detection"
        try:
            if is_vl_model(self.model_id):
                self._run_vl(cap, cv2, win)
            else:
                self._run_yolo(cap, cv2, win)
        finally:
            self._running = False
            try:
                cap.release()
            except Exception:
                pass
            try:
                cv2.destroyWindow(win)
            except Exception:
                pass
            with self._lock:
                self._latest = {}
                self._desc = ""
            self.on_status("[*] Object detection stopped.")

    # ── YOLO engine (boxes) ─────────────────────────────────────────────
    def _run_yolo(self, cap, cv2, win):
        try:
            from ultralytics import YOLO
        except Exception as exc:  # noqa: BLE001
            self.on_status(f"[X] ultralytics missing: {exc}")
            return
        if self._model is None:
            try:
                self.on_status(f"[~] Loading {self.model_id} "
                               f"(first use downloads weights)...")
                self._model = YOLO(self.model_id)
            except Exception as exc:  # noqa: BLE001
                self.on_status(f"[X] Could not load model: {exc}")
                return
        self.on_status('[*] Object detection ON (YOLO boxes). Press ESC on the '
                       'preview window (or toggle off) to stop.')
        last_emit = 0.0
        while self._running:
            ok, frame = cap.read()
            if not ok:
                time.sleep(0.05)
                continue
            counts: Dict[str, int] = {}
            try:
                res = self._model(frame, verbose=False, conf=self.conf)[0]
                names = res.names
                for box in res.boxes:
                    cls = int(box.cls[0])
                    conf = float(box.conf[0])
                    label = names.get(cls, str(cls)) if isinstance(names, dict) \
                        else names[cls]
                    counts[label] = counts.get(label, 0) + 1
                    x1, y1, x2, y2 = (int(v) for v in box.xyxy[0])
                    cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 230, 255), 2)
                    cv2.putText(frame, f"{label} {conf:.2f}", (x1, max(18, y1 - 6)),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 230, 255), 2)
            except Exception:
                pass
            with self._lock:
                self._latest = counts
            now = time.time()
            if now - last_emit > 0.2:
                last_emit = now
                try:
                    self.on_labels(dict(counts))
                except Exception:
                    pass
            if not self._show(cv2, win, frame):
                break

    # ── Qwen-VL engine (describe) ───────────────────────────────────────
    def _run_vl(self, cap, cv2, win):
        import base64
        base, model = self.ollama_url, self.model_id
        if not _ollama_has_model(base, model):
            self.on_status(f"[X] {model} isn't pulled in Ollama. Run:  "
                           f"ollama pull {model}")
            return
        self.on_status(f"[*] VL recognition ON ({model}). Describing the scene "
                       f"every ~{int(self.vl_interval)}s. ESC/toggle to stop.")
        busy = {"v": False}
        last = 0.0

        def infer(frame):
            try:
                ok, buf = cv2.imencode(".jpg", frame)
                if ok:
                    b64 = base64.b64encode(buf.tobytes()).decode()
                    txt = _ollama_vision(base, model, b64, VL_PROMPT)
                    desc, labels = _parse_vl(txt)
                    with self._lock:
                        self._latest = labels
                        self._desc = desc
                    try:
                        self.on_labels(dict(labels))
                    except Exception:
                        pass
            except Exception as exc:  # noqa: BLE001
                self.on_status(f"[!] VL inference failed: {exc}")
            finally:
                busy["v"] = False

        while self._running:
            ok, frame = cap.read()
            if not ok:
                time.sleep(0.05)
                continue
            now = time.time()
            if not busy["v"] and now - last >= self.vl_interval:
                last = now
                busy["v"] = True
                threading.Thread(target=infer, args=(frame.copy(),),
                                 daemon=True).start()
            with self._lock:
                d = self._desc
            if d:
                self._overlay(cv2, frame, d)
            if not self._show(cv2, win, frame):
                break

    # ── display helpers ─────────────────────────────────────────────────
    def _show(self, cv2, win, frame) -> bool:
        """imshow + ESC check. Returns False to stop. Headless-safe."""
        try:
            cv2.imshow(win, frame)
            return not (cv2.waitKey(1) & 0xFF == 27)
        except Exception:
            time.sleep(0.03)          # no GUI backend - keep running
            return True

    def _overlay(self, cv2, frame, text):
        import textwrap
        y = 24
        for ln in textwrap.wrap(text, 54)[:3]:
            (w, h), _ = cv2.getTextSize(ln, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 1)
            cv2.rectangle(frame, (8, y - 17), (14 + w, y + 7), (0, 0, 0), -1)
            cv2.putText(frame, ln, (11, y), cv2.FONT_HERSHEY_SIMPLEX, 0.55,
                        (0, 230, 255), 1, cv2.LINE_AA)
            y += 26


def _is_windows() -> bool:
    return os.name == "nt"
