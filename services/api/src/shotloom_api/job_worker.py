"""Worker job in subprocess: isolamento crash e base per il resume (NFR6).

Eseguito come:
    python -m shotloom_api.job_worker --job jobs/<id>.json --dir <progetto> [--platform tiktok]

Aggiorna direttamente il file job (status/progress/message/error); il manager
dell'API lo legge a intervalli e inoltra gli aggiornamenti via WebSocket.
"""

from __future__ import annotations

import argparse
import json
import threading
import time
import traceback
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from shotloom_analysis.asr import transcribe_project
from shotloom_analysis.scoring import score_project
from shotloom_analysis.sync import sync_project
from shotloom_edit.timeline import build_timelines
from shotloom_media.export import export_project
from shotloom_media.ingest import ingest
from shotloom_types.io import atomic_write_json
from shotloom_types.job import Job, Status

JobFunc = Callable[[Path, dict[str, str]], Any]

HEARTBEAT_S = 2.0  # ogni quanto il worker scrive un "sono vivo" sul file job (#9)

# messaggio di fase per tipo di job: dà un segno di vita anche senza progress numerico
PHASE_MSG: dict[str, str] = {
    "ingest": "import clip",
    "analyze_sync": "sincronizzazione audio",
    "analyze_asr": "trascrizione",
    "analyze_scores": "scoring inquadrature",
    "analyze_vlm": "analisi VLM",
    "build_edit": "montaggio",
    "subtitles": "sottotitoli",
    "caption": "generazione caption",
    "export": "export video",
}


def _asr(project_dir: Path, params: dict[str, str]) -> None:
    transcribe_project(
        project_dir,
        model_size=params.get("model_size", "large-v3"),
        language=params.get("language"),
    )


def _build_edit(project_dir: Path, params: dict[str, str]) -> None:
    platforms = params.get("platforms")
    names = platforms.split(",") if platforms else None
    build_timelines(
        project_dir,
        names,
        reset=params.get("reset") == "1",
        audio_mode=params.get("audio_mode"),
    )
    # crop 9:16 sul volto scritto NELLA timeline (fonte unica preview+export, #45 WYSIWYG):
    # shotloom_media ha cv2/crop_center_x; shotloom_edit no, quindi annota qui dopo il build.
    from shotloom_media.smartcrop import annotate_smart_crops

    annotate_smart_crops(project_dir, names)


def _export(project_dir: Path, params: dict[str, str]) -> None:
    export_project(
        project_dir,
        params["platform"],
        hw=params.get("hw") == "1",
        subtitles_mode=params.get("subtitles_mode"),
        branding=params.get("no_branding") != "1",  # override per singolo render (#17)
    )


def _subtitles(project_dir: Path, params: dict[str, str]) -> None:
    # traduzione lazy: build_subtitles carica il modello (extra `llm`) solo se la
    # lingua sottotitoli differisce dal parlato; altrimenti riusa la trascrizione.
    from shotloom_edit.subtitles import build_subtitles

    build_subtitles(project_dir, target_language=params.get("subtitle_language"))


def _ingest(project_dir: Path, params: dict[str, str]) -> None:
    files: list[Path | str] = [Path(f) for f in params["files"].split("|") if f]
    ingest(project_dir, files)


def _scores(project_dir: Path, params: dict[str, str]) -> None:
    from shotloom_analysis.audio_quality import analyze_audio_quality
    from shotloom_types.io import load_project

    score_project(project_dir)
    analyze_audio_quality(project_dir)  # per la modalità best_mic (#2)
    if len(load_project(project_dir).cameras) == 1:  # viewport single-cam (#18)
        from shotloom_media.smartcrop import build_face_track

        build_face_track(project_dir)


def _vlm(project_dir: Path, params: dict[str, str]) -> None:
    # import lazy: default_vlm_scorer carica il GGUF (extra `vlm`), solo quando serve
    from shotloom_analysis.vlm import default_vlm_scorer, refine_scores_with_vlm

    refine_scores_with_vlm(
        project_dir,
        scorer=default_vlm_scorer(),
        margin=float(params.get("margin", "0.15")),
        max_candidates=int(params.get("max_candidates", "60")),
    )


def _caption(project_dir: Path, params: dict[str, str]) -> None:
    from shotloom_edit.caption import build_captions, default_caption_model

    platforms = params.get("platforms")
    build_captions(
        project_dir,
        platforms.split(",") if platforms else None,
        model=default_caption_model(),
        language=params.get("language"),
    )


JOB_FUNCS: dict[str, JobFunc] = {
    "ingest": _ingest,
    "analyze_sync": lambda d, _p: sync_project(d),
    "analyze_asr": _asr,
    "analyze_scores": _scores,
    "analyze_vlm": _vlm,
    "build_edit": _build_edit,
    "subtitles": _subtitles,
    "caption": _caption,
    "export": _export,
}


def _heartbeat_loop(job: Job, job_path: Path, phase: str, stop: threading.Event) -> None:
    """Aggiorna `message` con fase + secondi trascorsi finché il job lavora (#9).

    Unico writer del file durante il lavoro (il thread principale è dentro `func`);
    viene fermato e joinato PRIMA della scrittura finale → nessuna race sull'esito.
    """
    start = time.monotonic()
    while not stop.wait(HEARTBEAT_S):
        job.message = f"{phase} — {int(time.monotonic() - start)}s"
        try:
            atomic_write_json(job_path, job.model_dump(mode="json"))
        except OSError:
            pass


def run_job(job_path: Path, project_dir: Path, params: dict[str, str]) -> int:
    job = Job.model_validate(json.loads(job_path.read_text(encoding="utf-8")))
    phase = PHASE_MSG.get(job.type.value, "in corso")
    job.status = Status.running
    job.message = phase
    atomic_write_json(job_path, job.model_dump(mode="json"))

    stop = threading.Event()
    beat = threading.Thread(target=_heartbeat_loop, args=(job, job_path, phase, stop), daemon=True)
    beat.start()
    try:
        func = JOB_FUNCS.get(job.type.value)
        if func is None:
            raise ValueError(f"job type sconosciuto: {job.type.value}")
        func(project_dir, params)
        job.status = Status.succeeded
        job.progress = 1.0
        job.message = None
    except Exception as exc:
        job.status = Status.failed
        job.error = f"{exc}\n{traceback.format_exc(limit=3)}"
    finally:
        stop.set()
        beat.join(timeout=3.0)
    job.finished_at = datetime.now(UTC)
    atomic_write_json(job_path, job.model_dump(mode="json"))
    return 0 if job.status == Status.succeeded else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Shotloom job worker")
    parser.add_argument("--job", type=Path, required=True)
    parser.add_argument("--dir", type=Path, required=True)
    parser.add_argument("--files", default=None)
    parser.add_argument("--platform", default=None)
    parser.add_argument("--platforms", default=None)
    parser.add_argument("--model_size", default=None)
    parser.add_argument("--language", default=None)
    parser.add_argument("--hw", default="0")
    parser.add_argument("--margin", default=None)
    parser.add_argument("--max_candidates", default=None)
    parser.add_argument("--reset", default=None)
    parser.add_argument("--audio_mode", default=None)
    parser.add_argument("--subtitle_language", default=None)
    parser.add_argument("--subtitles_mode", default=None)
    parser.add_argument("--no_branding", default=None)
    args = parser.parse_args(argv)
    params = {
        k: v
        for k, v in {
            "files": args.files,
            "platform": args.platform,
            "platforms": args.platforms,
            "model_size": args.model_size,
            "language": args.language,
            "hw": args.hw,
            "margin": args.margin,
            "max_candidates": args.max_candidates,
            "reset": args.reset,
            "audio_mode": args.audio_mode,
            "subtitle_language": args.subtitle_language,
            "subtitles_mode": args.subtitles_mode,
            "no_branding": args.no_branding,
        }.items()
        if v is not None
    }
    return run_job(args.job, args.dir, params)


if __name__ == "__main__":
    raise SystemExit(main())
