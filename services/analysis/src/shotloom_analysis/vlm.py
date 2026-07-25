"""VLM scoring refinement (Fase 8): affina la scelta camera sui bucket "incerti".

Regola RAM-first (ADR 0002 / PLAN §6): il VLM gira **solo sui candidati** — i
bucket dove i punteggi classici sono quasi in pareggio — così il costo resta
limitato. Il modello reale è un Qwen2.5-VL GGUF via llama.cpp, importato in modo
lazy e opzionale (extra `vlm`). `scorer` e `grab` sono iniettabili: i test usano
finti e non toccano né modello né ffmpeg.

Legge/riscrive analysis/shot_scores.json: aggiunge `vlm` alle CameraScores dei
candidati e ricalcola `recommended_camera_id` con il VLM nel mix.
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from pathlib import Path

from shotloom_media.frames import grab_jpeg
from shotloom_types.io import atomic_write_json, load_project
from shotloom_types.shot_scores import CameraScores, ShotScores

VlmScorer = Callable[[bytes], float]  # JPEG → qualità inquadratura 0..1
FrameGrabber = Callable[[str, int], bytes]  # (camera_id, start_ms) → JPEG

VLM_MODEL_ENV = "SHOTLOOM_VLM_MODEL"  # path al GGUF del VLM
VLM_CLIP_ENV = "SHOTLOOM_VLM_CLIP"  # path al mmproj/clip GGUF
MODELS_DIR_ENV = "SHOTLOOM_MODELS_DIR"

MARGIN_DEFAULT = 0.15  # gap top1-top2 sotto cui il bucket è "incerto"
MAX_CANDIDATES_DEFAULT = 60  # tetto alle chiamate VLM per progetto
W_VLM_DEFAULT = 0.3  # peso del VLM nel comporre il punteggio finale


def _base_composite(s: CameraScores) -> float:
    """Punteggio classico (stessi pesi di scoring.composite)."""
    return 0.5 * (s.speech or 0.0) + 0.3 * (s.sharpness or 0.0) + 0.2 * (s.exposure or 0.0)


def _composite(s: CameraScores, w_vlm: float) -> float:
    """Composite con il VLM nel mix quando presente."""
    base = _base_composite(s)
    if s.vlm is None:
        return base
    return (1.0 - w_vlm) * base + w_vlm * s.vlm


def _recommend(per_cam: dict[str, CameraScores], w_vlm: float) -> str | None:
    """Argmax del composite (ordine deterministico a parità), come scoring.recommend."""
    best: tuple[float, str] | None = None
    for cam_id, scores in sorted(per_cam.items()):
        value = _composite(scores, w_vlm)
        if best is None or value > best[0]:
            best = (value, cam_id)
    return best[1] if best else None


def select_candidates(scores: ShotScores, margin: float, max_candidates: int) -> list[int]:
    """Indici dei bucket più incerti (gap top1-top2 < margin), i più incerti prima."""
    gaps: list[tuple[float, int]] = []
    for i, bucket in enumerate(scores.buckets):
        if len(bucket.scores) < 2:
            continue  # una sola cam: nessuna scelta da affinare
        ranked = sorted((_base_composite(s) for s in bucket.scores.values()), reverse=True)
        gap = ranked[0] - ranked[1]
        if gap < margin:
            gaps.append((gap, i))
    gaps.sort()
    return [i for _, i in gaps[:max_candidates]]


def refine_scores_with_vlm(
    project_dir: Path | str,
    *,
    scorer: VlmScorer,
    grab: FrameGrabber | None = None,
    margin: float = MARGIN_DEFAULT,
    max_candidates: int = MAX_CANDIDATES_DEFAULT,
    w_vlm: float = W_VLM_DEFAULT,
) -> ShotScores:
    """Affina shot_scores.json col VLM sui bucket incerti. Ritorna il risultato."""
    project_dir = Path(project_dir)
    scores_path = project_dir / "analysis" / "shot_scores.json"
    if not scores_path.is_file():
        raise FileNotFoundError(f"servono gli score prima del VLM: {scores_path}")
    scores = ShotScores.model_validate(json.loads(scores_path.read_text(encoding="utf-8")))
    grab_fn = grab or _default_grabber(project_dir)

    for i in select_candidates(scores, margin, max_candidates):
        bucket = scores.buckets[i]
        for cam_id, cam_scores in bucket.scores.items():
            jpeg = grab_fn(cam_id, bucket.start_ms)
            cam_scores.vlm = round(max(0.0, min(1.0, scorer(jpeg))), 4)
        bucket.recommended_camera_id = _recommend(bucket.scores, w_vlm)

    atomic_write_json(scores_path, scores.model_dump(mode="json"))
    return scores


def _default_grabber(project_dir: Path) -> FrameGrabber:
    """Grabber di default: fotogramma dal proxy della cam (fallback: sorgente raw)."""
    project = load_project(project_dir)
    paths = {c.id: c.path for c in project.cameras}

    def grab(camera_id: str, start_ms: int) -> bytes:
        proxy = project_dir / "proxy" / f"{camera_id}.mp4"
        src = proxy if proxy.is_file() else project_dir / paths[camera_id]
        return grab_jpeg(src, start_ms)

    return grab


def default_vlm_scorer(
    model_path: Path | str | None = None, clip_path: Path | str | None = None
) -> VlmScorer:
    """Adapter llama.cpp per Qwen2.5-VL GGUF. Import lazy: richiede l'extra `vlm`."""
    try:
        from llama_cpp import Llama
        from llama_cpp.llama_chat_format import Qwen25VLChatHandler
    except ImportError as exc:  # pragma: no cover - dipende dall'extra opzionale
        raise RuntimeError(
            "VLM non disponibile: installa l'extra 'vlm' "
            "(pip install 'shotloom-analysis[vlm]' oppure llama-cpp-python)"
        ) from exc

    import base64

    model, clip = _resolve_vlm_paths(model_path, clip_path)
    llm = Llama(
        model_path=str(model),
        chat_handler=Qwen25VLChatHandler(clip_model_path=str(clip)),
        n_ctx=4096,
        verbose=False,
    )
    prompt = (
        "Rate the visual quality of this video frame as a subject/interview shot "
        "from 0 to 1 (framing, focus, exposure, engagement). Answer with only the number."
    )

    def score(jpeg: bytes) -> float:  # pragma: no cover - richiede il modello
        uri = "data:image/jpeg;base64," + base64.b64encode(jpeg).decode()
        out = llm.create_chat_completion(
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": {"url": uri}},
                        {"type": "text", "text": prompt},
                    ],
                }
            ],
            temperature=0.0,
            max_tokens=8,
        )
        return _parse_score(str(out["choices"][0]["message"]["content"]))

    return score


def _parse_score(text: str) -> float:  # pragma: no cover - usato solo col modello reale
    import re

    match = re.search(r"[0-1](?:\.\d+)?", text)
    return float(match.group()) if match else 0.0


def _resolve_vlm_paths(
    model_path: Path | str | None, clip_path: Path | str | None
) -> tuple[Path, Path]:  # pragma: no cover - richiede i file GGUF
    models = Path(os.environ.get(MODELS_DIR_ENV, Path.home() / ".shotloom" / "models"))
    model = Path(model_path or os.environ.get(VLM_MODEL_ENV, ""))
    clip = Path(clip_path or os.environ.get(VLM_CLIP_ENV, ""))
    if not model.name:
        raise RuntimeError(f"imposta {VLM_MODEL_ENV} al GGUF del VLM (in {models})")
    if not clip.name:
        raise RuntimeError(f"imposta {VLM_CLIP_ENV} al mmproj/clip GGUF (in {models})")
    return model, clip
