"""Entry point `shotloom`: aggrega i subcommand dei domini.

Niente logica di dominio qui: ogni comando chiama la funzione del package
responsabile (shotloom_media, shotloom_analysis, shotloom_edit, …).
"""

from __future__ import annotations

import argparse
import io
import sys
from pathlib import Path

from shotloom_analysis.asr import transcribe_project
from shotloom_analysis.scoring import score_project
from shotloom_analysis.sync import sync_project
from shotloom_edit.timeline import build_timelines
from shotloom_media.export import export_project
from shotloom_media.ffmpeg import FFmpegError
from shotloom_media.ingest import ingest


def _cmd_media_ingest(args: argparse.Namespace) -> int:
    project = ingest(args.project_dir, [Path(p) for p in args.files])
    for cam in project.cameras:
        print(f"  {cam.id}: {cam.label} ({cam.path})")
    print(f"OK: progetto aggiornato in {args.project_dir}/project.json")
    return 0


def _cmd_media_export(args: argparse.Namespace) -> int:
    out = export_project(args.project_dir, args.platform, hw=args.hw)
    print(f"OK: export {args.platform} → {out}")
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


def _cmd_analysis_scores(args: argparse.Namespace) -> int:
    result = score_project(args.project_dir, bucket_ms=args.bucket_ms)
    counts: dict[str, int] = {}
    for bucket in result.buckets:
        if bucket.recommended_camera_id:
            counts[bucket.recommended_camera_id] = counts.get(bucket.recommended_camera_id, 0) + 1
    total = max(1, len(result.buckets))
    for cam_id in result.camera_ids:
        print(f"  {cam_id}: {counts.get(cam_id, 0)}/{total} bucket raccomandati")
    print(f"OK: scores scritti in {args.project_dir}/analysis/shot_scores.json")
    return 0


def _cmd_edit_build(args: argparse.Namespace) -> int:
    names = args.platforms.split(",") if args.platforms else None
    timelines = build_timelines(args.project_dir, names)
    for name, timeline in timelines.items():
        program = next(t for t in timeline.tracks if t.role and t.role.value == "program")
        print(f"  {name}: {len(program.clips)} clip")
    print(f"OK: timeline in {args.project_dir}/timeline/")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="shotloom", description="Shotloom CLI")
    sub = parser.add_subparsers(dest="domain", required=True)

    media = sub.add_parser("media", help="FFmpeg: ingest, probe, proxy, export")
    media_sub = media.add_subparsers(dest="command", required=True)
    ingest_p = media_sub.add_parser(
        "ingest",
        help="Importa clip: copia raw/, CFR se VFR, proxy, WAV, waveform, project.json",
    )
    ingest_p.add_argument("project_dir", type=Path, help="cartella progetto (creata se manca)")
    ingest_p.add_argument("files", nargs="+", help="clip da importare (max 3 in v1)")
    ingest_p.set_defaults(func=_cmd_media_ingest)

    export_p = media_sub.add_parser(
        "export",
        help="Renderizza timeline/edit_<platform>.json → exports/<platform>.mp4 (+ SRT, caption)",
    )
    export_p.add_argument("project_dir", type=Path, help="cartella progetto")
    export_p.add_argument(
        "platform",
        choices=["youtube", "tiktok", "instagram", "facebook"],
        help="piattaforma target",
    )
    export_p.add_argument("--hw", action="store_true", help="usa h264_nvenc se disponibile")
    export_p.set_defaults(func=_cmd_media_export)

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

    scores_p = analysis_sub.add_parser(
        "scores",
        help="Score classici + VAD per bucket × cam → analysis/shot_scores.json",
    )
    scores_p.add_argument("project_dir", type=Path, help="cartella progetto")
    scores_p.add_argument("--bucket-ms", type=int, default=1000, help="dimensione bucket (ms)")
    scores_p.set_defaults(func=_cmd_analysis_scores)

    edit = sub.add_parser("edit", help="rough cut + profili piattaforma")
    edit_sub = edit.add_subparsers(dest="command", required=True)
    build_p = edit_sub.add_parser(
        "build",
        help="Costruisci timeline AI → timeline/edit_<platform>.json + .otio",
    )
    build_p.add_argument("project_dir", type=Path, help="cartella progetto")
    build_p.add_argument(
        "--platforms",
        default=None,
        help="lista separata da virgole (default: target_platforms del progetto)",
    )
    build_p.set_defaults(func=_cmd_edit_build)

    return parser


def main(argv: list[str] | None = None) -> int:
    # Windows: la console di default è cp1252 e crasha su caratteri non ASCII (→)
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (FFmpegError, FileNotFoundError, ValueError) as exc:
        print(f"errore: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
