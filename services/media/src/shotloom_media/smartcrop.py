"""Crop 9:16 smart (#19): tiene la persona in quadro invece di un center fisso.

Rilevamento volto 100% locale con OpenCV (Haar cascade, CPU, nessun modello
pesante): campiona qualche frame nella finestra sorgente del clip, prende la
mediana della x del volto più grande e la usa come centro del crop verticale.
Se non trova volti torna al centro (0.5) → comportamento invariato.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from shotloom_types.io import atomic_write_json, load_project, ref_camera
from shotloom_types.timeline import Crop, Meta, Role, Timeline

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


def smart_crop_rect(src_ar: float, target_ar: float, cx: float, cy: float = 0.5) -> Crop:
    """Rect normalizzato che RIEMPIE il frame target (stesso aspect del target) centrato
    sul volto. Landscape→verticale: crop in larghezza, altezza piena (y=0,h=1), x segue il
    volto — coincide col crop di `_smart_crop_geom` (#19). Sorgente più stretto del target
    (raro): crop in altezza. `*_ar` = width/height; `cx,cy` centro volto normalizzato 0..1.

    Questo rect è la FONTE UNICA del crop: l'export lo rende via `_viewport_geom` e il
    preview OpenCut via transform (scale+position) → anteprima == export (#45 WYSIWYG).
    """
    if src_ar >= target_ar:
        w = min(1.0, target_ar / src_ar)
        h = 1.0
        x = min(1.0 - w, max(0.0, cx - w / 2))
        y = 0.0
    else:
        w = 1.0
        h = min(1.0, src_ar / target_ar)
        x = 0.0
        y = min(1.0 - h, max(0.0, cy - h / 2))
    return Crop(x=round(x, 4), y=round(y, 4), w=round(w, 4), h=round(h, 4))


def annotate_smart_crops(project_dir: Path | str, platforms: list[str] | None = None) -> None:
    """Scrive `meta.crop` (9:16 face-centered) sui clip del programma delle timeline
    verticali, così il crop vive NELLA timeline (fonte unica per preview + export, #45).

    Solo profili 9:16; salta i clip che hanno già un crop (viewport single-cam #18) e le
    tracce non-program. No-op per 16:9. Idempotente: dopo un rebuild i clip freschi non
    hanno crop → li annota; i clip bloccati conservano il loro.
    """
    from shotloom_edit.profiles import PROFILES

    project_dir = Path(project_dir)
    project = load_project(project_dir)
    cam_paths = {c.id: project_dir / c.path for c in project.cameras}
    src_ar: dict[str, float] = {}

    def cam_ar(cam_id: str) -> float:
        if cam_id not in src_ar:
            info = probe(cam_paths[cam_id])
            src_ar[cam_id] = (info.width / info.height) if info.height else 16 / 9
        return src_ar[cam_id]

    names = platforms or [p.value for p in project.settings.target_platforms]
    tl_dir = project_dir / "timeline"
    for name in names:
        profile = PROFILES.get(name)
        if profile is None or profile.aspect != "9:16":
            continue
        path = tl_dir / f"edit_{name}.json"
        if not path.is_file():
            continue
        timeline = Timeline.model_validate(json.loads(path.read_text(encoding="utf-8")))
        program = next((t for t in timeline.tracks if t.role == Role.program), None)
        if program is None:
            continue
        target_ar = profile.width / profile.height
        changed = False
        for clip in program.clips:
            if clip.meta and clip.meta.crop is not None:
                continue  # crop già presente (viewport #18 o lock): non sovrascrivere
            if clip.camera_id not in cam_paths:
                continue
            cx = crop_center_x(cam_paths[clip.camera_id], clip.src_in_ms, clip.src_out_ms)
            crop = smart_crop_rect(cam_ar(clip.camera_id), target_ar, cx)
            if clip.meta is None:
                clip.meta = Meta(crop=crop)
            else:
                clip.meta.crop = crop
            changed = True
        if changed:
            atomic_write_json(path, timeline.model_dump(mode="json", exclude_none=True))
