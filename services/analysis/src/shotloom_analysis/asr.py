"""ASR via faster-whisper (Fase 3): transcript.json + transcript.srt sulla cam ref.

RAM-first (ADR 0002): default CPU + int8; GPU opzionale via env SHOTLOOM_DEVICE=cuda
(impostata da compose.gpu.yml) o auto-detect tramite ctranslate2.
L'import di faster_whisper/ctranslate2 è lazy: i test unitari girano senza il pacchetto.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

from shotloom_types.transcript import Segment, Transcript, Word

from .jsonio import atomic_write_json
from .projects import load_project, ref_camera
from .srt import segments_to_srt

if TYPE_CHECKING:  # solo per i type hint: niente import a runtime
    from faster_whisper import WhisperModel

DEFAULT_MODEL = "large-v3"
MODELS_DIR_ENV = "SHOTLOOM_MODELS_DIR"
DEVICE_ENV = "SHOTLOOM_DEVICE"


class _TranscribeModel(Protocol):
    def transcribe(self, audio: str, **kwargs: Any) -> Any: ...


def models_dir() -> Path:
    return Path(os.environ.get(MODELS_DIR_ENV, Path.home() / ".shotloom" / "models"))


def pick_device() -> tuple[str, str]:
    """(device, compute_type): CUDA se disponibile/richiesta, altrimenti CPU int8."""
    pref = os.environ.get(DEVICE_ENV, "").lower()
    if pref in ("cuda", "gpu"):
        return "cuda", "float16"
    if pref == "cpu":
        return "cpu", "int8"
    try:
        import ctranslate2

        if ctranslate2.get_cuda_device_count() > 0:
            return "cuda", "float16"
    except ImportError:
        pass
    return "cpu", "int8"


def _load_model(model_size: str, device: str, compute_type: str) -> WhisperModel:
    from faster_whisper import WhisperModel

    return WhisperModel(
        model_size,
        device=device,
        compute_type=compute_type,
        download_root=str(models_dir()),
    )


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return f"sha256:{h.hexdigest()}"


def _ms(seconds: float) -> int:
    return int(round(seconds * 1000))


def transcribe_wav(
    wav_path: Path | str,
    *,
    model: _TranscribeModel | None = None,
    model_size: str = DEFAULT_MODEL,
    device: str | None = None,
    compute_type: str | None = None,
    language: str | None = None,
) -> Transcript:
    """Trascrive un WAV (16 kHz mono). `language=None` o "auto" → autodetect."""
    wav_path = Path(wav_path)
    if model is None:
        if device is None or compute_type is None:
            auto_device, auto_compute = pick_device()
            device = device or auto_device
            compute_type = compute_type or auto_compute
        model = _load_model(model_size, device, compute_type)
    else:
        device = device or "cpu"
        compute_type = compute_type or "int8"

    segments_iter, info = model.transcribe(
        str(wav_path),
        language=None if language in (None, "auto") else language,
        word_timestamps=True,
        vad_filter=True,
    )

    segments: list[Segment] = []
    for seg in segments_iter:
        words = None
        if seg.words:
            words = [
                Word(word=w.word.strip(), start_ms=_ms(w.start), end_ms=_ms(w.end))
                for w in seg.words
            ]
        segments.append(
            Segment(
                id=seg.id,
                start_ms=_ms(seg.start),
                end_ms=_ms(seg.end),
                text=seg.text.strip(),
                words=words,
            )
        )

    return Transcript(
        schema_version="1.0",
        language=info.language,
        model=f"faster-whisper-{model_size}-{compute_type}",
        audio_hash=_sha256(wav_path),
        segments=segments,
    )


def transcribe_project(
    project_dir: Path | str,
    *,
    model: _TranscribeModel | None = None,
    model_size: str = DEFAULT_MODEL,
    device: str | None = None,
    compute_type: str | None = None,
    language: str | None = None,
) -> Transcript:
    """Trascrive la cam ref → analysis/transcript.json + analysis/transcript.srt."""
    project_dir = Path(project_dir)
    project = load_project(project_dir)
    ref_cam = ref_camera(project)
    lang = language if language is not None else project.settings.language

    transcript = transcribe_wav(
        project_dir / "analysis" / "wav" / f"{ref_cam.id}.wav",
        model=model,
        model_size=model_size,
        device=device,
        compute_type=compute_type,
        language=lang,
    )

    atomic_write_json(
        project_dir / "analysis" / "transcript.json",
        transcript.model_dump(mode="json"),
    )
    (project_dir / "analysis" / "transcript.srt").write_text(
        segments_to_srt(transcript.segments), encoding="utf-8"
    )
    return transcript
