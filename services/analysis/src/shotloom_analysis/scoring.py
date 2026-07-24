"""Scoring classico per bucket × camera (Fase 4).

Metriche: sharpness (varianza Laplaciano), exposure (luma media), motion
(diff frame), speech (VAD silero via faster-whisper, niente torch).
`face` e `vlm` restano null: il VLM arriva in Fase 8, solo sui candidati.
Niente FFmpeg qui: i frame arrivano da `shotloom_media.frames`.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path

import numpy as np
from shotloom_media.frames import iter_frames
from shotloom_types.io import atomic_write_json, load_project
from shotloom_types.shot_scores import CameraScores, ScoreBucket, ShotScores

BUCKET_MS_DEFAULT = 1000
FRAME_FPS = 1.0  # un frame per bucket
FRAME_WIDTH = 320
W_SPEECH, W_SHARP, W_EXPO = 0.5, 0.3, 0.2

SpeechTimestamps = list[tuple[int, int]]  # (start_ms, end_ms)


# --- metriche singolo frame -------------------------------------------------


def sharpness_score(gray: np.ndarray) -> float:
    """Varianza del Laplaciano 3x3 (via slicing, niente convoluzioni)."""
    lap = (
        -4.0 * gray[1:-1, 1:-1]
        + gray[:-2, 1:-1]
        + gray[2:, 1:-1]
        + gray[1:-1, :-2]
        + gray[1:-1, 2:]
    )
    return float(lap.var())


def exposure_score(gray: np.ndarray) -> float:
    """1.0 con luma media 0.5; decresce linearmente verso nero/bruciato."""
    return float(max(0.0, 1.0 - 2.0 * abs(float(gray.mean()) - 0.5)))


def motion_score(prev: np.ndarray | None, curr: np.ndarray) -> float:
    if prev is None or prev.shape != curr.shape:
        return 0.0
    return float(np.abs(curr - prev).mean())


def normalize(values: list[float]) -> list[float]:
    """Scala [0,1] rispetto al percentile 95 (robusto agli outlier)."""
    if not values:
        return []
    ref = float(np.percentile(np.asarray(values, dtype=np.float64), 95))
    if ref <= 1e-12:
        return [0.0 for _ in values]
    return [min(1.0, v / ref) for v in values]


# --- speech (VAD) -----------------------------------------------------------


def default_vad(wav_path: Path) -> SpeechTimestamps:
    """Silero VAD venduto da faster-whisper (ONNX incluso, CPU). Import lazy."""
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    from .sync import read_wav_mono

    audio = read_wav_mono(wav_path)
    ts = get_speech_timestamps(audio, VadOptions())
    return [(int(t["start"] * 1000 / 16000), int(t["end"] * 1000 / 16000)) for t in ts]


def speech_fractions(speech: SpeechTimestamps, duration_ms: int, bucket_ms: int) -> list[float]:
    """Frazione di parlato [0,1] per bucket."""
    n = max(1, -(-duration_ms // bucket_ms))
    cover = np.zeros(n)
    for start, end in speech:
        if end <= start:
            continue
        first, last = start // bucket_ms, (end - 1) // bucket_ms
        for i in range(first, min(last, n - 1) + 1):
            cover[i] += min(end, (i + 1) * bucket_ms) - max(start, i * bucket_ms)
    return [min(1.0, float(v) / bucket_ms) for v in cover]


# --- regola di raccomandazione ----------------------------------------------


def composite(scores: CameraScores) -> float:
    """Punteggio unico: parlato dominante (interviste), poi nitidezza ed esposizione."""
    return (
        W_SPEECH * (scores.speech or 0.0)
        + W_SHARP * (scores.sharpness or 0.0)
        + W_EXPO * (scores.exposure or 0.0)
    )


def recommend(per_cam: dict[str, CameraScores]) -> str | None:
    """Argomax del composite (ordine deterministico a parità)."""
    best: tuple[float, str] | None = None
    for cam_id, scores in sorted(per_cam.items()):
        value = composite(scores)
        if best is None or value > best[0]:
            best = (value, cam_id)
    return best[1] if best else None


# --- entry point progetto ---------------------------------------------------


def score_project(
    project_dir: Path | str,
    *,
    bucket_ms: int = BUCKET_MS_DEFAULT,
    vad: Callable[[Path], SpeechTimestamps] | None = None,
    frames: Callable[[Path], Iterator[np.ndarray]] | None = None,
) -> ShotScores:
    """Calcola gli score di tutte le cam e scrive analysis/shot_scores.json."""
    project_dir = Path(project_dir)
    project = load_project(project_dir)
    if not project.cameras:
        raise ValueError("nessuna camera nel progetto")
    vad_fn = vad or default_vad
    frames_fn = frames or (lambda p: iter_frames(p, fps=FRAME_FPS, width=FRAME_WIDTH))

    raw: dict[str, dict[str, list[float]]] = {}
    for cam in project.cameras:
        proxy = project_dir / "proxy" / f"{cam.id}.mp4"
        src = proxy if proxy.is_file() else project_dir / cam.path
        sharp: list[float] = []
        expo: list[float] = []
        mot: list[float] = []
        prev: np.ndarray | None = None
        for frame in frames_fn(src):
            sharp.append(sharpness_score(frame))
            expo.append(exposure_score(frame))
            mot.append(motion_score(prev, frame))
            prev = frame
        if not sharp:
            raise ValueError(f"nessun frame decodificato da {src}")
        duration_ms = len(sharp) * bucket_ms  # 1 frame per bucket
        wav = project_dir / "analysis" / "wav" / f"{cam.id}.wav"
        speech = (
            speech_fractions(vad_fn(wav), duration_ms, bucket_ms)
            if wav.is_file()
            else [0.0] * len(sharp)
        )
        raw[cam.id] = {"sharpness": sharp, "exposure": expo, "motion": mot, "speech": speech}

    norm_sharp = {cid: normalize(v["sharpness"]) for cid, v in raw.items()}
    n_buckets = max(len(v["sharpness"]) for v in raw.values())

    buckets: list[ScoreBucket] = []
    for i in range(n_buckets):
        per_cam: dict[str, CameraScores] = {}
        for cid, v in raw.items():
            if i >= len(v["sharpness"]):
                continue
            per_cam[cid] = CameraScores(
                sharpness=round(norm_sharp[cid][i], 4),
                exposure=round(v["exposure"][i], 4),
                motion=round(v["motion"][i], 4),
                face=None,
                speech=round(v["speech"][i], 4) if i < len(v["speech"]) else 0.0,
                vlm=None,
            )
        buckets.append(
            ScoreBucket(
                index=i,
                start_ms=i * bucket_ms,
                scores=per_cam,
                recommended_camera_id=recommend(per_cam),
            )
        )

    result = ShotScores(
        schema_version="1.0",
        bucket_ms=bucket_ms,
        camera_ids=[c.id for c in project.cameras],
        buckets=buckets,
    )
    atomic_write_json(project_dir / "analysis" / "shot_scores.json", result.model_dump(mode="json"))
    return result
