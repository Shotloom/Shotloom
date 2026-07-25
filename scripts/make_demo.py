"""Genera clip demo multicam in fixtures/multicam/ (offline, solo ffmpeg).

Due modalità:

1) DA UN VIDEO REALE  →  `python scripts/make_demo.py --from ripresa.mp4`
   Ricava due angoli da UNA ripresa di una persona che parla:
   - cam_a = campo largo (frame intero, 1280x720)
   - cam_b = primo piano (crop/zoom sul volto, 854x480) + audio sfasato 400 ms
   Stesso parlato reale → sync, ASR, VAD, VLM e caption si possono debuggare davvero.
   (È IL modo utile: serve una sorgente con una persona che parla e audio.)

2) SINTETICA (fallback plumbing)  →  `python scripts/make_demo.py`
   Pattern di test + `fixtures/multicam/speech.wav`. Utile SOLO a validare il "tubo"
   (sync/CFR/export), NON la scelta camera / il VLM / le caption (audio identico,
   nessun contenuto reale).

Poi:
    shotloom media ingest <progetto> fixtures/multicam/cam_a.mp4 fixtures/multicam/cam_b.mp4
    ...oppure trascina le clip nella Media bin del browser.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "fixtures" / "multicam"
SPEECH = DEMO / "speech.wav"
OFFSET_MS = 400


def _ffmpeg(args: list[str]) -> None:
    subprocess.run(["ffmpeg", "-hide_banner", "-y", *args], check=True, capture_output=True)


def from_real(source: Path, cam_a: Path, cam_b: Path) -> None:
    """Due angoli da una ripresa reale: largo (cam_a) e primo piano (cam_b, +400 ms)."""
    # cam_a: frame intero adattato a 1280x720
    _ffmpeg(
        [
            "-i",
            str(source),
            "-vf",
            "scale=1280:720:force_original_aspect_ratio=decrease,"
            "pad=1280:720:(ow-iw)/2:(oh-ih)/2,setsar=1",
            "-map",
            "0:v:0",
            "-map",
            "0:a:0",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "23",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            str(cam_a),
        ]
    )
    # cam_b: crop centrato/alto sul volto → 854x480, audio ritardato di OFFSET_MS
    _ffmpeg(
        [
            "-i",
            str(source),
            "-filter_complex",
            f"[0:v]crop=iw/2:ih/2:iw/4:ih/8,scale=854:480,setsar=1[v];[0:a]adelay={OFFSET_MS}[a]",
            "-map",
            "[v]",
            "-map",
            "[a]",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "23",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            str(cam_b),
        ]
    )


def synthetic(cam_a: Path, cam_b: Path) -> int:
    """Clip sintetiche (solo plumbing) dal parlato seme speech.wav."""
    if not SPEECH.is_file():
        print(f"manca il parlato seme: {SPEECH}", file=sys.stderr)
        return 1
    _ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "testsrc=size=1280x720:rate=30:duration=11",
            "-i",
            str(SPEECH),
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "30",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-shortest",
            str(cam_a),
        ]
    )
    _ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "smptebars=size=640x480:rate=30:duration=11.5",
            "-i",
            str(SPEECH),
            "-filter_complex",
            f"[1:a]adelay={OFFSET_MS}[a]",
            "-map",
            "0:v",
            "-map",
            "[a]",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "30",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-shortest",
            str(cam_b),
        ]
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Genera clip demo multicam")
    parser.add_argument(
        "--from",
        dest="source",
        type=Path,
        default=None,
        help="video reale (persona che parla): ne ricava largo + primo piano",
    )
    args = parser.parse_args(argv)
    DEMO.mkdir(parents=True, exist_ok=True)
    cam_a, cam_b = DEMO / "cam_a.mp4", DEMO / "cam_b.mp4"

    if args.source is not None:
        if not args.source.is_file():
            print(f"sorgente non trovata: {args.source}", file=sys.stderr)
            return 1
        from_real(args.source, cam_a, cam_b)
    else:
        print("modalità sintetica (solo plumbing): per un test VERO usa --from <video reale>")
        rc = synthetic(cam_a, cam_b)
        if rc:
            return rc

    for f in (cam_a, cam_b):
        print(f"  {f.relative_to(ROOT).as_posix()}  ({f.stat().st_size // 1024} KB)")
    print(
        "OK. Importa con:\n"
        f"  shotloom media ingest <progetto> {cam_a.relative_to(ROOT).as_posix()} "
        f"{cam_b.relative_to(ROOT).as_posix()}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
