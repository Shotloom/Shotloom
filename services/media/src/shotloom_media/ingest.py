"""Ingest di clip in un progetto Shotloom (Fase 1).

Per ogni clip: copia in raw/, probe, normalizzazione VFR→CFR se serve,
proxy 720p, WAV 16 kHz mono, waveform JSON; poi aggiorna project.json.
"""

from __future__ import annotations

import json
import shutil
import uuid
from datetime import UTC, datetime
from pathlib import Path

from shotloom_types.io import atomic_write_json
from shotloom_types.project import Camera, Project, Role, Settings, TargetPlatform

from .ffmpeg import run_ffmpeg
from .probe import probe
from .waveform import compute_peaks

PROXY_HEIGHT = 720
WAV_SAMPLE_RATE = 16000
MAX_CAMERAS = 3  # v1 (PLAN Q1)

_SUBDIRS = ("raw", "proxy", "analysis/wav", "analysis/waveform", "timeline", "exports", "jobs")


def _now() -> datetime:
    return datetime.now(UTC)


def _load_or_create_project(project_dir: Path) -> Project:
    project_json = project_dir / "project.json"
    if project_json.exists():
        return Project.model_validate(json.loads(project_json.read_text(encoding="utf-8")))
    now = _now()
    return Project(
        schema_version="1.0",
        id=uuid.uuid4(),
        name=project_dir.name,
        created_at=now,
        updated_at=now,
        cameras=[],
        settings=Settings(
            language="it",
            target_platforms=[
                TargetPlatform.youtube,
                TargetPlatform.tiktok,
                TargetPlatform.instagram,
                TargetPlatform.facebook,
            ],
        ),
    )


def create_project(project_dir: Path | str, name: str | None = None) -> Project:
    """Crea (o apre) un progetto: struttura cartelle + project.json. Usata da API e CLI."""
    project_dir = Path(project_dir)
    project_dir.mkdir(parents=True, exist_ok=True)
    for sub in _SUBDIRS:
        (project_dir / sub).mkdir(parents=True, exist_ok=True)
    project = _load_or_create_project(project_dir)
    if name:
        project.name = name
    atomic_write_json(project_dir / "project.json", project.model_dump(mode="json"))
    return project


def _next_camera_id(project: Project) -> str:
    existing = {c.id for c in project.cameras}
    for suffix in ("a", "b", "c"):
        cam_id = f"cam_{suffix}"
        if cam_id not in existing:
            return cam_id
    raise ValueError(f"max {MAX_CAMERAS} camere in v1")


def _normalize_cfr(src: Path, dst: Path, fps: float) -> None:
    run_ffmpeg(
        [
            "-i",
            str(src),
            "-vf",
            f"fps={fps}",
            "-c:v",
            "libx264",
            "-preset",
            "fast",
            "-crf",
            "18",
            "-c:a",
            "aac",
            "-movflags",
            "+faststart",
            str(dst),
        ]
    )


def _make_proxy(src: Path, dst: Path) -> None:
    # profilo baseline + yuv420p: H.264 decodabile da WebCodecs/mediabunny (l'editor
    # OpenCut in browser). High profile + B-frames (default libx264) faceva fallire
    # `videoTrack.canDecode()` → niente anteprima/thumbnail nell'editor.
    run_ffmpeg(
        [
            "-i",
            str(src),
            "-vf",
            f"scale=-2:{PROXY_HEIGHT}",
            "-c:v",
            "libx264",
            "-profile:v",
            "baseline",
            "-pix_fmt",
            "yuv420p",
            "-preset",
            "veryfast",
            "-crf",
            "28",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-movflags",
            "+faststart",
            str(dst),
        ]
    )


def _extract_wav(src: Path, dst: Path) -> None:
    run_ffmpeg(
        [
            "-i",
            str(src),
            "-vn",
            "-ac",
            "1",
            "-ar",
            str(WAV_SAMPLE_RATE),
            "-c:a",
            "pcm_s16le",
            str(dst),
        ]
    )


def ingest(project_dir: Path | str, sources: list[Path | str]) -> Project:
    """Importa clip nel progetto e genera proxy/wav/waveform. Ritorna il progetto aggiornato."""
    project_dir = Path(project_dir)
    project = create_project(project_dir)
    if len(project.cameras) + len(sources) > MAX_CAMERAS:
        raise ValueError(f"max {MAX_CAMERAS} camere in v1")

    for source in sources:
        src = Path(source)
        if not src.is_file():
            raise FileNotFoundError(src)
        cam_id = _next_camera_id(project)

        raw_dest = project_dir / "raw" / f"{cam_id}{src.suffix.lower()}"
        shutil.copy2(src, raw_dest)

        info = probe(raw_dest)
        working = raw_dest
        if info.vfr:
            # Clip da telefono: normalizza a CFR prima di qualsiasi cut ms-accurato
            working = project_dir / "raw" / f"{cam_id}.cfr.mp4"
            _normalize_cfr(raw_dest, working, info.base_fps or info.fps)

        proxy_path = project_dir / "proxy" / f"{cam_id}.mp4"
        _make_proxy(working, proxy_path)

        wav_path = project_dir / "analysis" / "wav" / f"{cam_id}.wav"
        _extract_wav(working, wav_path)

        peaks = compute_peaks(wav_path)
        atomic_write_json(
            project_dir / "analysis" / "waveform" / f"{cam_id}.json",
            {"schema_version": "1.0", "bucket_ms": 100, "peaks": peaks},
        )

        project.cameras.append(
            Camera(
                id=cam_id,
                label=src.stem,
                path=working.relative_to(project_dir).as_posix(),
                role=Role.ref if not project.cameras else Role.additional,
            )
        )

    project.updated_at = _now()
    atomic_write_json(project_dir / "project.json", project.model_dump(mode="json"))
    return project
