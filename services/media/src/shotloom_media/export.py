"""Export: renderizza timeline/edit_<platform>.json → exports/<platform>.mp4.

Un singolo passaggio FFmpeg con filter_complex: trim dei clip della program
track dalle sorgenti (raw/ CFR), concat, scale/pad (16:9) o center-crop+scale
(9:16 — crop smart con face bbox in fase successiva), audio dalla cam ref con
loudnorm a -14 LUFS (single-pass; two-pass in Fase 9 se serve).
Sottotitoli (#3): off / sidecar (.srt accanto all'MP4) / burn (stampati nel video
via filtro subtitles, con safe area per formato). Più la caption stub (Fase 8: LLM).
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


def _fit_geometry(profile: PlatformProfile) -> str:
    """Porta UN segmento alla geometria del profilo.

    Applicato a ogni clip *prima* del concat: così tutti i segmenti hanno stessa
    risoluzione/SAR/pixel format e il concat regge anche con camere di risoluzioni
    diverse (altrimenti fallisce con "input link parameters do not match").
    """
    if profile.aspect == "9:16":
        # v1: center crop; crop smart su volto/azione in fase successiva
        geom = f"crop=ih*{profile.width}/{profile.height}:ih,scale={profile.width}:{profile.height}"
    else:
        geom = (
            f"scale={profile.width}:{profile.height}:force_original_aspect_ratio=decrease,"
            f"pad={profile.width}:{profile.height}:(ow-iw)/2:(oh-ih)/2"
        )
    return f"{geom},setsar=1,format=yuv420p"


def _subtitle_style(profile: PlatformProfile) -> str:
    """Stile libass per l'SRT bruciato (#3), con safe area per formato.

    Fontsize/MarginV sono in unita' di script libass, riscalate sul video: valori
    fini si tarano sulla macchina di export; qui bastano default leggibili.
    """
    if profile.aspect == "9:16":
        # verticale: font piu' piccolo, alzato sopra la UI social in basso
        return "Fontname=Arial,Fontsize=18,Outline=2,Shadow=0,Alignment=2,MarginV=120,BorderStyle=1"
    return "Fontname=Arial,Fontsize=24,Outline=2,Shadow=1,Alignment=2,MarginV=40,BorderStyle=1"


def _subtitle_source(project_dir: Path) -> Path | None:
    """SRT da usare: quello tradotto (subtitles.srt) se c'e', altrimenti il transcript."""
    for name in ("subtitles.srt", "transcript.srt"):
        cand = project_dir / "analysis" / name
        if cand.is_file():
            return cand
    return None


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
    subtitles_mode: str | None = None,
) -> Path:
    """Renderizza la timeline di `platform`. Ritorna il path dell'MP4.

    `subtitles_mode`: off (nessun sottotitolo), sidecar (.srt a parte), burn
    (stampati nel video). Default: settings del progetto, o `sidecar`.
    """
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

    # l'audio segue la traccia mix della timeline (che rispetta l'offset dell'hook
    # sugli shorts). Può avere N clip (dopo trim/split/ripple, #23: ogni segmento
    # program ha il suo pezzo audio); fallback: cam ref da 0 se la traccia manca.
    mix = next((t for t in timeline.tracks if t.role == Role.mix and t.clips), None)
    if mix is not None:
        audio_segments = [(c.camera_id, c.src_in_ms, c.src_out_ms) for c in mix.clips]
    else:
        audio_segments = [(ref_id, 0, duration_ms)]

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
    geom = _fit_geometry(profile)
    for i, clip in enumerate(program.clips):
        n = idx(clip.camera_id)
        parts.append(
            f"[{n}:v]trim=start={clip.src_in_ms / 1000:.3f}:end={clip.src_out_ms / 1000:.3f},"
            f"setpts=PTS-STARTPTS,{geom}[v{i}]"
        )
        labels.append(f"[v{i}]")
    parts.append(f"{''.join(labels)}concat=n={len(program.clips)}:v=1:a=0[vout]")

    a_labels: list[str] = []
    for j, (a_cam, a_in, a_out) in enumerate(audio_segments):
        parts.append(
            f"[{idx(a_cam)}:a]atrim=start={a_in / 1000:.3f}:end={a_out / 1000:.3f},"
            f"asetpts=PTS-STARTPTS[a{j}]"
        )
        a_labels.append(f"[a{j}]")
    if len(a_labels) == 1:
        parts.append(f"{a_labels[0]}loudnorm=I=-14:TP=-1.5:LRA=11[aout]")
    else:
        parts.append(f"{''.join(a_labels)}concat=n={len(a_labels)}:v=0:a=1[acat]")
        parts.append("[acat]loudnorm=I=-14:TP=-1.5:LRA=11[aout]")

    exports = project_dir / "exports"
    exports.mkdir(parents=True, exist_ok=True)

    # --- sottotitoli (#3): off / sidecar (.srt a parte) / burn (stampati nel video) ---
    mode = subtitles_mode or (
        project.settings.subtitles_mode.value if project.settings.subtitles_mode else "sidecar"
    )
    sub_src = _subtitle_source(project_dir) if mode != "off" else None
    vmap = "[vout]"
    ff_cwd: str | None = None
    if mode == "burn" and sub_src is not None:
        # copia l'SRT accanto all'MP4 e brucialo: filename nudo + cwd=exports così il
        # filtergraph non deve gestire l'escaping del path (Windows in primis)
        shutil.copy2(sub_src, exports / f"{platform}.srt")
        parts.append(
            f"[vout]subtitles=filename='{platform}.srt':"
            f"force_style='{_subtitle_style(profile)}'[vsub]"
        )
        vmap = "[vsub]"
        ff_cwd = str(exports)

    args: list[str] = []
    for path in inputs:
        args += ["-i", str(path)]
    args += ["-filter_complex", ";".join(parts), "-map", vmap, "-map", "[aout]"]

    encoder = "h264_nvenc" if (hw and _has_encoder("h264_nvenc")) else "libx264"
    args += ["-c:v", encoder]
    if encoder == "libx264":
        args += ["-preset", "medium", "-crf", "20"]
    else:
        args += ["-cq", "23"]
    # -ar 48000: loudnorm può riemettere a 96 kHz; riportiamo al sample rate standard
    args += ["-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart"]

    out = out_path or exports / f"{platform}.mp4"
    run_ffmpeg([*args, str(out)], cwd=ff_cwd)

    if mode == "sidecar" and sub_src is not None:
        shutil.copy2(sub_src, exports / f"{platform}.srt")
    # non sovrascrivere una caption vera già generata (Fase 8: shotloom edit caption)
    caption_path = exports / f"{platform}.caption.txt"
    if not caption_path.is_file():
        caption_path.write_text(_caption_stub(project.name, platform), encoding="utf-8")
    return out
