"""Crop 9:16 smart (#19): tiene la persona in quadro invece di un center fisso.

Rilevamento volto 100% locale con OpenCV (Haar cascade, CPU, nessun modello
pesante): campiona qualche frame nella finestra sorgente del clip, prende la
mediana della x del volto più grande e la usa come centro del crop verticale.
Se non trova volti torna al centro (0.5) → comportamento invariato.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import cv2
import numpy as np
from shotloom_types.io import atomic_write_json, load_project, ref_camera

from .probe import probe

SAMPLES = 3  # frame campionati per clip: pochi bastano (persona ~ferma per camera)
_cascade: cv2.CascadeClassifier | None = None


def _face_cascade() -> cv2.CascadeClassifier:
    global _cascade
    if _cascade is None:
        # cv2.data è un sottomodulo non coperto dagli stub di opencv
        cascades = cv2.data.haarcascades  # type: ignore[attr-defined]
        _cascade = cv2.CascadeClassifier(cascades + "haarcascade_frontalface_default.xml")
    return _cascade


def face_center_x(frame: np.ndarray) -> float | None:
    """x normalizzata (0..1) del centro del volto più grande, o None se nessuno."""
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    faces = _face_cascade().detectMultiScale(
        gray, scaleFactor=1.1, minNeighbors=5, minSize=(40, 40)
    )
    if len(faces) == 0:
        return None
    x, _y, w, _h = max(faces, key=lambda f: int(f[2]) * int(f[3]))
    return float(x + w / 2) / float(frame.shape[1])


def crop_center_x(
    video_path: Path | str, src_in_ms: int, src_out_ms: int, samples: int = SAMPLES
) -> float:
    """Centro x del crop per un clip: mediana della x del volto sui frame campionati.

    Fallback 0.5 (centro) se il video non apre o non si rileva alcun volto.
    """
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return 0.5
    span = max(0, src_out_ms - src_in_ms)
    xs: list[float] = []
    try:
        for i in range(max(1, samples)):
            t = src_in_ms + span * (i + 0.5) / max(1, samples)
            cap.set(cv2.CAP_PROP_POS_MSEC, t)
            ok, frame = cap.read()
            if not ok:
                continue
            cx = face_center_x(frame)
            if cx is not None:
                xs.append(cx)
    finally:
        cap.release()
    if not xs:
        return 0.5
    xs.sort()
    return xs[len(xs) // 2]


def face_box(frame: np.ndarray) -> tuple[float, float, float, float] | None:
    """Box del volto più grande, normalizzato: (cx, cy, w, h) in 0..1; None se nessuno."""
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    faces = _face_cascade().detectMultiScale(
        gray, scaleFactor=1.1, minNeighbors=5, minSize=(40, 40)
    )
    if len(faces) == 0:
        return None
    x, y, w, h = (int(v) for v in max(faces, key=lambda f: int(f[2]) * int(f[3])))
    fh, fw = frame.shape[0], frame.shape[1]
    return ((x + w / 2) / fw, (y + h / 2) / fh, w / fw, h / fh)


def build_face_track(project_dir: Path | str, bucket_ms: int = 1000) -> Path:
    """Traccia del volto per bucket sul video master (#18) → analysis/faces.json.

    Serve al montaggio single-cam per proporre viewport (close sul parlante) senza
    zoom cieco. Box mancanti (nessun volto rilevato) semplicemente non compaiono.
    """
    project_dir = Path(project_dir)
    project = load_project(project_dir)
    cam = ref_camera(project)
    info = probe(project_dir / cam.path)
    n_buckets = max(1, info.duration_ms // bucket_ms)
    cap = cv2.VideoCapture(str(project_dir / cam.path))
    boxes: dict[str, list[float]] = {}
    try:
        for i in range(n_buckets):
            cap.set(cv2.CAP_PROP_POS_MSEC, i * bucket_ms + bucket_ms / 2)
            ok, frame = cap.read()
            if not ok:
                continue
            box = face_box(frame)
            if box is not None:
                boxes[str(i)] = [round(v, 4) for v in box]
    finally:
        cap.release()
    result: dict[str, Any] = {
        "schema_version": "1.0",
        "camera_id": cam.id,
        "bucket_ms": bucket_ms,
        "boxes": boxes,
    }
    out = project_dir / "analysis" / "faces.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_json(out, result)
    return out
