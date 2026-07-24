"""Entry point `shotloom`: aggrega i subcommand dei domini.

Niente logica di dominio qui: ogni comando chiama la funzione del package
responsabile (shotloom_media, shotloom_analysis, …).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from shotloom_analysis.asr import transcribe_project
from shotloom_analysis.sync import sync_project
from shotloom_media.ffmpeg import FFmpegError
from shotloom_media.ingest import ingest


def _cmd_media_ingest(args: argparse.Namespace) -> int:
    project = ingest(args.project_dir, [Path(p) for p in args.files])
    for cam in project.cameras:
        print(f"  {cam.id}: {cam.label} ({cam.path})")
    print(f"OK: progetto aggiornato in {args.project_dir}/project.json")
    return 0


def _cmd_analysis_sync(args: argparse.Namespace) -> int:
    result = sync_project(args.project_dir, max_lag_s=args.max_lag_s)
    for cam_id, offset in result.offsets_ms.items():
        conf = result.confidence.get(cam_id)
        suffix = f" (confidence {conf})" if conf is not None else " (ref)"
        print(f"  {cam_id}: {offset:+d} ms{suffix}")
    print(f"OK: sync scritto in {args.project_dir}/analysis/sync.json")
    return 0


def _cmd_analysis_asr(args: argparse.Namespace) -> int:
    transcript = transcribe_project(
        args.project_dir,
        model_size=args.model,
        language=args.language,
    )
    print(f"  lingua: {transcript.language} | segmenti: {len(transcript.segments)}")
    print(f"  modello: {transcript.model}")
    print(f"OK: transcript scritto in {args.project_dir}/analysis/transcript.json (+ .srt)")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="shotloom", description="Shotloom CLI")
    sub = parser.add_subparsers(dest="domain", required=True)

    media = sub.add_parser("media", help="FFmpeg: ingest, probe, proxy")
    media_sub = media.add_subparsers(dest="command", required=True)
    ingest_p = media_sub.add_parser(
        "ingest",
        help="Importa clip: copia raw/, CFR se VFR, proxy, WAV, waveform, project.json",
    )
    ingest_p.add_argument("project_dir", type=Path, help="cartella progetto (creata se manca)")
    ingest_p.add_argument("files", nargs="+", help="clip da importare (max 3 in v1)")
    ingest_p.set_defaults(func=_cmd_media_ingest)

    analysis = sub.add_parser("analysis", help="sync, ASR, scoring")
    analysis_sub = analysis.add_subparsers(dest="command", required=True)
    sync_p = analysis_sub.add_parser(
        "sync",
        help="Sync cam via cross-correlazione audio → analysis/sync.json",
    )
    sync_p.add_argument("project_dir", type=Path, help="cartella progetto")
    sync_p.add_argument("--max-lag-s", type=float, default=10.0, help="lag massimo ±(s)")
    sync_p.set_defaults(func=_cmd_analysis_sync)

    asr_p = analysis_sub.add_parser(
        "asr",
        help="Trascrivi la cam ref → analysis/transcript.json + .srt",
    )
    asr_p.add_argument("project_dir", type=Path, help="cartella progetto")
    asr_p.add_argument("--model", default="large-v3", help="modello whisper (default large-v3)")
    asr_p.add_argument(
        "--language",
        default=None,
        help="codice lingua (default: settings del progetto; 'auto' = autodetect)",
    )
    asr_p.set_defaults(func=_cmd_analysis_asr)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (FFmpegError, FileNotFoundError, ValueError) as exc:
        print(f"errore: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
