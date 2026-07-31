"""Export: renderizza timeline/edit_<platform>.json → exports/<platform>.mp4.

Un singolo passaggio FFmpeg con filter_complex: trim dei clip della program
track dalle sorgenti (raw/ CFR), concat, scale/pad (16:9) o crop+scale
(9:16 — crop smart che segue il volto, #19), audio dalla cam ref con
loudnorm a -14 LUFS (single-pass; two-pass in Fase 9 se serve).
Sottotitoli (#3): off / sidecar (.srt accanto all'MP4) / burn (stampati nel video
via filtro subtitles, con safe area per formato). Intro/outro (#17): sigla di canale
concatenata attorno al programma, per piattaforma. Più la caption stub (Fase 8: LLM).
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from shotloom_edit.profiles import PROFILES, PlatformProfile
from shotloom_types.io import load_project, ref_camera
from shotloom_types.project import Project, SubtitleStyle
from shotloom_types.timeline import Crop, Role, Timeline

from .ffmpeg import FFMPEG, run_ffmpeg
from .probe import probe
from .smartcrop import crop_center_x


def _fit_geometry(profile: PlatformProfile) -> str:
    """Porta UN segmento alla geometria del profilo.

    Applicato a ogni clip *prima* del concat: così tutti i segmenti hanno stessa
    risoluzione/SAR/pixel format e il concat regge anche con camere di risoluzioni
    diverse (altrimenti fallisce con "input link parameters do not match").
    """
    if profile.aspect == "9:16":
        # center crop (usato per intro/outro e come fallback); i clip del programma
        # usano invece _smart_crop_geom che segue il volto (#19)
        geom = f"crop=ih*{profile.width}/{profile.height}:ih,scale={profile.width}:{profile.height}"
    else:
        geom = (
            f"scale={profile.width}:{profile.height}:force_original_aspect_ratio=decrease,"
            f"pad={profile.width}:{profile.height}:(ow-iw)/2:(oh-ih)/2"
        )
    return f"{geom},setsar=1,format=yuv420p"


def _smart_crop_geom(profile: PlatformProfile, cx: float) -> str:
    """Geometria 9:16 con crop verticale centrato sul volto (#19), cx normalizzato 0..1.

    Il crop resta dentro il frame (clip su [0, in_w-out_w]); con cx=0.5 coincide col
    center-crop di prima → nessuna regressione quando non si rileva un volto.
    """
    cx = min(1.0, max(0.0, cx))
    w = f"in_h*{profile.width}/{profile.height}"
    # x usa out_w (= larghezza del crop); virgole dell'espressione escape con \,
    x = f"clip(in_w*{cx:.4f}-out_w/2\\,0\\,in_w-out_w)"
    return f"crop={w}:in_h:x={x}:y=0,scale={profile.width}:{profile.height},setsar=1,format=yuv420p"


def _viewport_geom(profile: PlatformProfile, crop: Crop) -> str:
    """Geometria per un viewport virtuale single-cam (#18): pre-crop del rect normalizzato
    (aspect del sorgente preservato), poi fit nel frame della piattaforma."""
    pre = f"crop=in_w*{crop.w:.4f}:in_h*{crop.h:.4f}:in_w*{crop.x:.4f}:in_h*{crop.y:.4f}"
    fit = (
        f"scale={profile.width}:{profile.height}:force_original_aspect_ratio=decrease,"
        f"pad={profile.width}:{profile.height}:(ow-iw)/2:(oh-ih)/2"
    )
    return f"{pre},{fit},setsar=1,format=yuv420p"


def _fill_crop_geom(profile: PlatformProfile, crop: Crop) -> str:
    """Pre-crop del rect + scale che RIEMPIE il frame (no pad). Per crop la cui forma
    combacia con l'aspect del target (smart 9:16, #19/#45): identico a ciò che il preview
    OpenCut rende via transform (scale+position) → anteprima == export, WYSIWYG."""
    pre = f"crop=in_w*{crop.w:.4f}:in_h*{crop.h:.4f}:in_w*{crop.x:.4f}:in_h*{crop.y:.4f}"
    return f"{pre},scale={profile.width}:{profile.height},setsar=1,format=yuv420p"


def _crop_fills_frame(crop: Crop, src_w: int, src_h: int, target_ar: float) -> bool:
    """True se il rect, portato nel frame, ha (quasi) lo stesso aspect del target: allora
    lo si può far RIEMPIRE senza deformare (smart crop). Altrimenti va in letterbox (#18)."""
    if crop.h <= 0 or src_h <= 0:
        return False
    out_ar = (crop.w * src_w) / (crop.h * src_h)
    return abs(out_ar - target_ar) <= 0.02 * target_ar


def _hex_to_ass(hex_color: str, alpha: str = "00") -> str:
    """#RRGGBB → &HAABBGGRR (libass: alpha, blu, verde, rosso). Alpha 00 = opaco."""
    h = (hex_color or "").lstrip("#")
    if len(h) != 6:
        return f"&H{alpha}FFFFFF"
    return f"&H{alpha}{h[4:6]}{h[2:4]}{h[0:2]}".upper()


_SIZE_FACTOR = {"s": 0.82, "m": 1.0, "l": 1.25}
_SUB_ALIGN = {"bottom": 2, "center": 5, "top": 8}


def _subtitle_style(profile: PlatformProfile, style: SubtitleStyle | None = None) -> str:
    """Stile libass per l'SRT bruciato (#3/#45), dalle scelte utente (font, box/contorno,
    colore, posizione, dimensione) con safe area per formato. Senza settings → default
    leggibili (box nero, lower third), invariati rispetto a prima.
    """
    vertical = profile.aspect == "9:16"
    base_size = 14 if vertical else 24
    margin = 55 if vertical else 40  # verticale: lower third, sopra la UI social
    font, size_f, align = "Arial", 1.0, 2
    text_col = "&H00FFFFFF"
    # default: box opaco nero semi-trasparente (leggibile ovunque, come il preview OpenCut)
    border = "OutlineColour=&H66000000,BorderStyle=3,Outline=6,Shadow=0"
    if style is not None:
        font = style.font or "Arial"
        size_f = _SIZE_FACTOR.get(str(style.size.value if style.size else "m"), 1.0)
        text_col = _hex_to_ass(style.text_color or "#ffffff")
        align = _SUB_ALIGN.get(str(style.position.value if style.position else "bottom"), 2)
        box = str(style.box.value if style.box else "box")
        col = style.box_color or "#000000"
        if box == "outline":  # solo contorno per contrasto (niente box)
            border = f"OutlineColour={_hex_to_ass(col)},BorderStyle=1,Outline=3,Shadow=0"
        elif box == "none":
            border = "BorderStyle=1,Outline=0,Shadow=0"
        else:  # box opaco dietro il testo
            border = f"OutlineColour={_hex_to_ass(col, '66')},BorderStyle=3,Outline=6,Shadow=0"
    fontsize = round(base_size * size_f)
    return (
        f"Fontname={font},Fontsize={fontsize},PrimaryColour={text_col},"
        f"{border},Alignment={align},MarginV={margin}"
    )


def _subtitle_source(project_dir: Path) -> Path | None:
    """SRT da usare: quello tradotto (subtitles.srt) se c'e', altrimenti il transcript."""
    for name in ("subtitles.srt", "transcript.srt"):
        cand = project_dir / "analysis" / name
        if cand.is_file():
            return cand
    return None


def _srt_ms(ts: str) -> int:
    h, m, rest = ts.strip().split(":")
    s, milli = rest.split(",")
    return ((int(h) * 60 + int(m)) * 60 + int(s)) * 1000 + int(milli)


def _srt_ts(ms: int) -> str:
    ms = max(0, ms)
    h, rem = divmod(ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, milli = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{milli:03d}"


def _parse_srt(text: str) -> list[tuple[int, int, str]]:
    """Blocchi SRT → (start_ms, end_ms, testo). Tollerante a numerazione/spazi."""
    blocks: list[tuple[int, int, str]] = []
    for raw in text.strip().split("\n\n"):
        lines = raw.splitlines()
        ti = next((i for i, ln in enumerate(lines) if "-->" in ln), None)
        if ti is None:
            continue
        a, b = lines[ti].split("-->")
        body = "\n".join(lines[ti + 1 :]).strip()
        if body:
            blocks.append((_srt_ms(a), _srt_ms(b), body))
    return blocks


def _remap_srt(text: str, ref_clips: list[tuple[int, int, int, int]]) -> str:
    """Riallinea un SRT (tempo sorgente ref) alla timeline montata (#30).

    `ref_clips`: (src_in, src_out, tl_in, tl_out) della traccia ref. Ogni sottotitolo
    è proiettato sulle finestre tenute; fuori da esse sparisce (teaser), a cavallo di
    più finestre viene emesso una volta per finestra. Tempi compattati come la timeline.
    """
    out: list[tuple[int, int, str]] = []
    for s, e, body in _parse_srt(text):
        for si, so, ti, _to in ref_clips:
            os_, oe = max(s, si), min(e, so)
            if os_ < oe:
                out.append((ti + (os_ - si), ti + (oe - si), body))
    out.sort()
    blocks = [
        f"{i}\n{_srt_ts(a)} --> {_srt_ts(b)}\n{body}" for i, (a, b, body) in enumerate(out, 1)
    ]
    return "\n\n".join(blocks) + ("\n" if blocks else "")


def _prepare_srt(sub_src: Path, timeline: Timeline, ref_id: str) -> str:
    """Testo SRT pronto per l'export: riallineato alla timeline se c'è la traccia ref."""
    text = sub_src.read_text(encoding="utf-8")
    ref_track = next(
        (
            t
            for t in timeline.tracks
            if t.role == Role.camera_reference and t.camera_id == ref_id and t.clips
        ),
        None,
    )
    if ref_track is None:
        return text
    clips = sorted(
        (c.src_in_ms, c.src_out_ms, c.timeline_in_ms, c.timeline_out_ms) for c in ref_track.clips
    )
    return _remap_srt(text, clips)


def _branding_paths(
    project: Project, project_dir: Path, platform: str, enabled: bool
) -> tuple[Path | None, Path | None]:
    """Path intro/outro per la piattaforma (#17), o (None, None) se assenti/spenti."""
    if not enabled:
        return None, None
    table = getattr(project.settings, "branding", None) or {}
    entry = table.get(platform)
    if entry is None:
        return None, None

    def resolve(rel: str | None) -> Path | None:
        if not rel:
            return None
        p = project_dir / rel
        return p if p.is_file() else None

    return resolve(entry.intro), resolve(entry.outro)


def _brand_audio(path: Path, n: int, label: str, parts: list[str]) -> str:
    """Audio della sigla normalizzato a 48k/stereo per il concat; silenzio se muta."""
    info = probe(path)
    if info.has_audio:
        parts.append(f"[{n}:a]aresample=48000,aformat=channel_layouts=stereo[{label}]")
    else:
        dur = info.duration_ms / 1000
        parts.append(f"anullsrc=r=48000:cl=stereo,atrim=0:{dur:.3f},asetpts=PTS-STARTPTS[{label}]")
    return f"[{label}]"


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


def _srt_from_track(timeline: Timeline) -> str | None:
    """SRT dai sottotitoli scritti NELLA timeline (#45 WYSIWYG): stessa fonte del preview
    OpenCut → burn == anteprima. None se non c'è traccia sottotitoli (→ fallback SRT)."""
    sub = next((t for t in timeline.tracks if t.role == Role.subtitles and t.clips), None)
    if sub is None:
        return None
    blocks = [
        f"{i}\n{_srt_ts(c.timeline_in_ms)} --> {_srt_ts(c.timeline_out_ms)}\n{c.text}"
        for i, c in enumerate((c for c in sub.clips if c.text), 1)
    ]
    return ("\n\n".join(blocks) + "\n") if blocks else None


def export_project(
    project_dir: Path | str,
    platform: str,
    *,
    hw: bool = False,
    out_path: Path | None = None,
    subtitles_mode: str | None = None,
    branding: bool = True,
) -> Path:
    """Renderizza la timeline di `platform`. Ritorna il path dell'MP4.

    `subtitles_mode`: off (nessun sottotitolo), sidecar (.srt a parte), burn
    (stampati nel video). Default: settings del progetto, o `sidecar`.
    `branding`: se True concatena intro/outro della piattaforma (#17); False li salta
    per questo singolo render senza toccare i default del canale.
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
    smart = profile.aspect == "9:16"  # crop verticale che segue il volto (#19)
    target_ar = profile.width / profile.height
    src_dims: dict[str, tuple[int, int]] = {}

    def dims(cam_id: str) -> tuple[int, int]:
        if cam_id not in src_dims:
            info = probe(cam_paths[cam_id])
            src_dims[cam_id] = (info.width, info.height)
        return src_dims[cam_id]

    for i, clip in enumerate(program.clips):
        n = idx(clip.camera_id)
        viewport = clip.meta.crop if clip.meta else None
        if viewport is not None:  # crop scritto nella timeline
            sw, sh = dims(clip.camera_id)
            if _crop_fills_frame(viewport, sw, sh, target_ar):
                # smart 9:16 (#19/#45): riempie il frame ⇒ identico al preview OpenCut
                clip_geom = _fill_crop_geom(profile, viewport)
            else:
                # viewport single-cam (#18): aspect del sorgente preservato, letterbox
                clip_geom = _viewport_geom(profile, viewport)
        elif smart:
            cx = crop_center_x(cam_paths[clip.camera_id], clip.src_in_ms, clip.src_out_ms)
            clip_geom = _smart_crop_geom(profile, cx)
        else:
            clip_geom = geom
        parts.append(
            f"[{n}:v]trim=start={clip.src_in_ms / 1000:.3f}:end={clip.src_out_ms / 1000:.3f},"
            f"setpts=PTS-STARTPTS,{clip_geom}[v{i}]"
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
        project.settings.subtitles_mode.value if project.settings.subtitles_mode else "burn"
    )
    # fonte sottotitoli: PRIMA la traccia scritta nella timeline (#45 → == preview),
    # poi in fallback l'SRT grezzo riallineato al montaggio (#30) per timeline vecchie.
    srt_text: str | None = None
    if mode != "off":
        srt_text = _srt_from_track(timeline)
        if srt_text is None:
            sub_src = _subtitle_source(project_dir)
            if sub_src is not None:
                srt_text = _prepare_srt(sub_src, timeline, ref_id)
    vmap = "[vout]"
    ff_cwd: str | None = None
    if mode == "burn" and srt_text is not None:
        # scrivi l'SRT accanto all'MP4 e brucialo: filename nudo + cwd=exports così il
        # filtergraph non deve gestire l'escaping del path
        (exports / f"{platform}.srt").write_text(srt_text, encoding="utf-8")
        parts.append(
            f"[vout]subtitles=filename='{platform}.srt':"
            f"force_style='{_subtitle_style(profile, getattr(project.settings, 'subtitle_style', None))}'[vsub]"
        )
        vmap = "[vsub]"
        ff_cwd = str(exports)

    # --- intro/outro per piattaforma (#17): concatena attorno al programma già
    # sottotitolato (la sigla non va sottotitolata e i tempi restano corretti) ---
    amap = "[aout]"
    intro_p, outro_p = _branding_paths(project, project_dir, platform, branding)
    if intro_p is not None or outro_p is not None:
        # normalizza l'audio programma (loudnorm può cambiare rate/layout) per il concat
        parts.append(f"{amap}aresample=48000,aformat=channel_layouts=stereo[aprogn]")
        vseq: list[str] = []
        aseq: list[str] = []
        if intro_p is not None:
            n = len(inputs)
            inputs.append(intro_p)
            parts.append(f"[{n}:v]{geom}[vintro]")
            vseq.append("[vintro]")
            aseq.append(_brand_audio(intro_p, n, "aintro", parts))
        vseq.append(vmap)
        aseq.append("[aprogn]")
        if outro_p is not None:
            n = len(inputs)
            inputs.append(outro_p)
            parts.append(f"[{n}:v]{geom}[voutro]")
            vseq.append("[voutro]")
            aseq.append(_brand_audio(outro_p, n, "aoutro", parts))
        parts.append(f"{''.join(vseq)}concat=n={len(vseq)}:v=1:a=0[vfinal]")
        parts.append(f"{''.join(aseq)}concat=n={len(aseq)}:v=0:a=1[afinal]")
        vmap, amap = "[vfinal]", "[afinal]"

    args: list[str] = []
    for path in inputs:
        args += ["-i", str(path)]
    args += ["-filter_complex", ";".join(parts), "-map", vmap, "-map", amap]

    encoder = "h264_nvenc" if (hw and _has_encoder("h264_nvenc")) else "libx264"
    args += ["-c:v", encoder]
    if encoder == "libx264":
        args += ["-preset", "medium", "-crf", "20"]
    else:
        args += ["-cq", "23"]
    # -ar 48000: loudnorm può riemettere a 96 kHz; riportiamo al sample rate standard
    args += ["-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart"]

    out = out_path or exports / f"{platform}.mp4"
    # scrivi su file temporaneo poi rename atomico (#38): evita FileResponse con
    # Content-Length su un MP4 ancora in scrittura (RuntimeError / Failed to fetch).
    # `.tmp` PRIMA dell'estensione (youtube.tmp.mp4): ffmpeg deve poter dedurre il
    # muxer dall'estensione — con `youtube.mp4.tmp` falliva ("Unable to choose format").
    tmp_out = out.with_name(f"{out.stem}.tmp{out.suffix}")
    if tmp_out.exists():
        tmp_out.unlink()
    run_ffmpeg([*args, str(tmp_out)], cwd=ff_cwd)
    tmp_out.replace(out)

    if mode == "sidecar" and srt_text is not None:
        (exports / f"{platform}.srt").write_text(srt_text, encoding="utf-8")
    # non sovrascrivere una caption vera già generata (Fase 8: shotloom edit caption)
    caption_path = exports / f"{platform}.caption.txt"
    if not caption_path.is_file():
        caption_path.write_text(_caption_stub(project.name, platform), encoding="utf-8")
    return out
