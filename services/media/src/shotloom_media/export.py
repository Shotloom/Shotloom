"""Export: renderizza timeline/edit_<platform>.json → exports/<platform>.mp4.

Un singolo passaggio FFmpeg con filter_complex: trim dei clip della program
track dalle sorgenti (raw/ CFR), concat, scale/pad (16:9) o center-crop+scale
(9:16 — crop smart con face bbox in fase successiva), audio dalla cam ref con
loudnorm a -14 LUFS (single-pass; two-pass in Fase 9 se serve).
Accanto al video: SRT (se la trascrizione esiste) e caption stub (Fase 8: LLM).
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from shotloom_edit.profiles import PROFILES, PlatformProfile
from shotloom_types.io import load_project, ref_camera
from shotloom_types.timeline import Role, Timeline

from .ffmpeg import FFMPEG, run_ffmpeg


def _video_chain(profile: PlatformProfile) -> str:
    """Da [vcat] a [vout] nelle dimensioni del profilo."""
    if profile.aspect == "9:16":
        # v1: center crop; crop smart su volto/azione in fase successiva
        return (
            f"[vcat]crop=ih*{profile.width}/{profile.height}:ih,"
            f"scale={profile.width}:{profile.height},setsar=1[vout]"
        )
    return (
        f"[vcat]scale={profile.width}:{profile.height}:force_original_aspect_ratio=decrease,"
        f"pad={profile.width}:{profile.height}:(ow-iw)/2:(oh-ih)/2,setsar=1[vout]"
    )


def _has_encoder(name: str) -> bool:
    try:
        out = subprocess.run(
            [FFMPEG, "-hide_banner", "-encoders"],
            capture_output=True,
            text=True,
            check=False,
        )
        return name in out.stdout
    except OSError:
        return False


def _caption_stub(project_name: str, platform: str) -> str:
    return (
        "[STUB caption — il testo vero arriva in Fase 8 via LLM]\n"
        f"Progetto: {project_name}\n"
        f"Piattaforma: {platform}\n"
    )


def export_project(
    project_dir: Path | str,
    platform: str,
    *,
    hw: bool = False,
    out_path: Path | None = None,
) -> Path:
    """Renderizza la timeline di `platform`. Ritorna il path dell'MP4."""
    project_dir = Path(project_dir)
    project = load_project(project_dir)
    timeline = Timeline.model_validate(
        json.loads((project_dir / "timeline" / f"edit_{platform}.json").read_text(encoding="utf-8"))
    )
    profile = PROFILES[platform]
    cam_paths = {c.id: project_dir / c.path for c in project.cameras}
    ref_id = ref_camera(project).id
    program = next(t for t in timeline.tracks if t.role == Role.program)
    if not program.clips:
        raise ValueError(f"timeline {platform} senza clip")
    duration_ms = max(c.timeline_out_ms for c in program.clips)

    inputs: list[Path] = []
    input_idx: dict[str, int] = {}

    def idx(cam_id: str) -> int:
        if cam_id not in input_idx:
            if cam_id not in cam_paths:
                raise ValueError(f"clip con camera sconosciuta: {cam_id}")
            input_idx[cam_id] = len(inputs)
            inputs.append(cam_paths[cam_id])
        return input_idx[cam_id]

    parts: list[str] = []
    labels: list[str] = []
    for i, clip in enumerate(program.clips):
        n = idx(clip.camera_id)
        parts.append(
            f"[{n}:v]trim=start={clip.src_in_ms / 1000:.3f}:end={clip.src_out_ms / 1000:.3f},"
            f"setpts=PTS-STARTPTS[v{i}]"
        )
        labels.append(f"[v{i}]")
    parts.append(f"{''.join(labels)}concat=n={len(program.clips)}:v=1:a=0[vcat]")
    parts.append(_video_chain(profile))
    parts.append(
        f"[{idx(ref_id)}:a]atrim=start=0:end={duration_ms / 1000:.3f},"
        f"asetpts=PTS-STARTPTS,loudnorm=I=-14:TP=-1.5:LRA=11[aout]"
    )

    args: list[str] = []
    for path in inputs:
        args += ["-i", str(path)]
    args += ["-filter_complex", ";".join(parts), "-map", "[vout]", "-map", "[aout]"]

    encoder = "h264_nvenc" if (hw and _has_encoder("h264_nvenc")) else "libx264"
    args += ["-c:v", encoder]
    if encoder == "libx264":
        args += ["-preset", "medium", "-crf", "20"]
    else:
        args += ["-cq", "23"]
    args += ["-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart"]

    exports = project_dir / "exports"
    exports.mkdir(parents=True, exist_ok=True)
    out = out_path or exports / f"{platform}.mp4"
    run_ffmpeg([*args, str(out)])

    srt_src = project_dir / "analysis" / "transcript.srt"
    if srt_src.is_file():
        shutil.copy2(srt_src, exports / f"{platform}.srt")
    (exports / f"{platform}.caption.txt").write_text(
        _caption_stub(project.name, platform), encoding="utf-8"
    )
    return out
