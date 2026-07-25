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


def _cmd_analysis_vlm(args: argparse.Namespace) -> int:
    # import lazy: default_vlm_scorer carica il GGUF (extra `vlm`), solo qui
    from shotloom_analysis.vlm import default_vlm_scorer, refine_scores_with_vlm

    result = refine_scores_with_vlm(
        args.project_dir,
        scorer=default_vlm_scorer(),
        margin=args.margin,
        max_candidates=args.max_candidates,
    )
    refined = sum(1 for b in result.buckets if any(s.vlm is not None for s in b.scores.values()))
    print(f"  VLM applicato a {refined} bucket candidati")
    print(f"OK: scores aggiornati in {args.project_dir}/analysis/shot_scores.json")
    return 0


def _cmd_edit_caption(args: argparse.Namespace) -> int:
    from shotloom_edit.caption import build_captions, default_caption_model

    names = args.platforms.split(",") if args.platforms else None
    captions = build_captions(
        args.project_dir, names, model=default_caption_model(), language=args.language
    )
    for name in captions:
        print(f"  {name}: exports/{name}.caption.txt")
    print(f"OK: caption in {args.project_dir}/exports/")
    return 0


def _cmd_models_pull(args: argparse.Namespace) -> int:
    from . import models

    targets = args.only.split(",") if args.only else ["caption", "vlm"]
    paths = models.pull(targets=targets, tier=args.tier, dest_dir=args.models_dir)
    print(f"OK: {len(paths)} file in {models.models_dir(args.models_dir)}")
    return 0


def _cmd_models_list(args: argparse.Namespace) -> int:
    from . import models

    manifest = models.load_manifest()
    for target in ("asr", "caption", "vlm"):
        spec = manifest.get(target, {})
        if spec.get("auto"):
            print(f"{target}: auto — {spec.get('note', '')}")
            continue
        print(f"{target} (env {spec.get('env', '')}):")
        for tier, entries in spec.get("tiers", {}).items():
            print(f"  {tier}: " + ", ".join(e["name"] for e in entries))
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

    vlm_p = analysis_sub.add_parser(
        "vlm",
        help="Affina la scelta camera col VLM sui bucket incerti → shot_scores.json",
    )
    vlm_p.add_argument("project_dir", type=Path, help="cartella progetto")
    vlm_p.add_argument("--margin", type=float, default=0.15, help="soglia gap top1-top2")
    vlm_p.add_argument(
        "--max-candidates", type=int, default=60, help="tetto chiamate VLM per progetto"
    )
    vlm_p.set_defaults(func=_cmd_analysis_vlm)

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

    caption_p = edit_sub.add_parser(
        "caption",
        help="Genera le caption dei post per piattaforma (LLM) → exports/<platform>.caption.txt",
    )
    caption_p.add_argument("project_dir", type=Path, help="cartella progetto")
    caption_p.add_argument(
        "--platforms",
        default=None,
        help="lista separata da virgole (default: target_platforms del progetto)",
    )
    caption_p.add_argument(
        "--language", default=None, help="lingua caption (default: settings del progetto)"
    )
    caption_p.set_defaults(func=_cmd_edit_caption)

    models_p = sub.add_parser("models", help="scarica/elenca i modelli GGUF (VLM, caption)")
    models_sub = models_p.add_subparsers(dest="command", required=True)
    pull_p = models_sub.add_parser(
        "pull", help="Scarica i modelli nel volume/cartella modelli (una volta)"
    )
    pull_p.add_argument(
        "--tier",
        choices=["baseline", "quality"],
        default="baseline",
        help="baseline (caption 7B Q3 single-file + VLM 7B, ~32GB) o quality (caption 72B Q4 shards, ~128GB)",
    )
    pull_p.add_argument(
        "--only", default=None, help="domini separati da virgola (default: caption,vlm)"
    )
    pull_p.add_argument(
        "--models-dir",
        type=Path,
        default=None,
        help="cartella modelli (default: SHOTLOOM_MODELS_DIR)",
    )
    pull_p.set_defaults(func=_cmd_models_pull)
    list_p = models_sub.add_parser("list", help="Elenca i modelli disponibili nel manifest")
    list_p.set_defaults(func=_cmd_models_list)

    return parser


def main(argv: list[str] | None = None) -> int:
    # Windows: la console di default è cp1252 e crasha su caratteri non ASCII (→)
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (FFmpegError, OSError, ValueError, RuntimeError) as exc:
        print(f"errore: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
