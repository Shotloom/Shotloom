#!/usr/bin/env python3
"""Rebuild Shotloom logo SVGs + raster favicons."""

from __future__ import annotations

import shutil
import struct
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parents[1]
LOGO_DIR = ROOT / "assets" / "images" / "logo"
SITE_LOGO_DIR = ROOT.parent / "shotloom.github.io" / "assets" / "images" / "logo"
FONT_CANDIDATES = [
    Path(r"C:\Windows\Fonts\segoeuib.ttf"),
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
]

# Mark: 3 camera viewfinders → merge into one timeline cut (shot + loom).
MARK_SVG_INNER = """  <defs>
    <linearGradient id="{gid}" x1="4" y1="8" x2="60" y2="8" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#ff5b45"/>
      <stop offset="55%" stop-color="#ff7a66"/>
      <stop offset="100%" stop-color="#ff3d8b"/>
    </linearGradient>
  </defs>
  <!-- three camera bodies (shot) -->
  <rect x="3" y="4" width="17" height="14" rx="3" fill="url(#{gid})"/>
  <rect x="6.5" y="7" width="10" height="7" rx="1.5" fill="#0b0d12"/>
  <circle cx="11.5" cy="10.5" r="2.2" fill="url(#{gid})"/>
  <rect x="23.5" y="2" width="17" height="16" rx="3" fill="url(#{gid})"/>
  <rect x="27" y="5.5" width="10" height="8" rx="1.5" fill="#0b0d12"/>
  <circle cx="32" cy="9.5" r="2.4" fill="url(#{gid})"/>
  <rect x="44" y="4" width="17" height="14" rx="3" fill="url(#{gid})"/>
  <rect x="47.5" y="7" width="10" height="7" rx="1.5" fill="#0b0d12"/>
  <circle cx="52.5" cy="10.5" r="2.2" fill="url(#{gid})"/>
  <!-- loom: strands into one timeline cut -->
  <path d="M11.5 18C11.5 29 22 37 32 46" stroke="url(#{gid})" stroke-width="5" stroke-linecap="round" fill="none"/>
  <path d="M32 18V46" stroke="url(#{gid})" stroke-width="5" stroke-linecap="round" fill="none"/>
  <path d="M52.5 18C52.5 29 42 37 32 46" stroke="url(#{gid})" stroke-width="5" stroke-linecap="round" fill="none"/>
  <!-- timeline clip + play -->
  <rect x="7" y="47" width="50" height="12" rx="3.5" fill="#ff3d8b"/>
  <path fill="#0b0d12" d="M28 50l10 3.5-10 3.5z"/>"""

SYMBOL_X_END = 68
WORDMARK_GAP = 12


def wordmark_path(
    font: TTFont,
    text: str = "Shotloom",
    size: float = 38.0,
    *,
    x_offset: float = SYMBOL_X_END + WORDMARK_GAP,
) -> tuple[str, float]:
    glyph_set = font.getGlyphSet()
    cmap = font.getBestCmap()
    units_per_em = font["head"].unitsPerEm
    scale = size / units_per_em
    letter_spacing = -0.8

    x = 0.0
    chunks: list[str] = []
    for i, ch in enumerate(text):
        glyph_name = cmap.get(ord(ch))
        if not glyph_name:
            continue
        pen = SVGPathPen(glyph_set)
        tpen = TransformPen(pen, (scale, 0, 0, -scale, x + x_offset, 52.0))
        glyph_set[glyph_name].draw(tpen)
        d = pen.getCommands()
        if d:
            chunks.append(d)
        advance = font["hmtx"][glyph_name][0] * scale
        x += advance + (letter_spacing if i < len(text) - 1 else 0.0)

    total_width = x_offset + x + 8.0
    return " ".join(chunks), max(total_width, x_offset + 140.0)


def resolve_font() -> Path:
    for candidate in FONT_CANDIDATES:
        if candidate.is_file():
            return candidate
    raise SystemExit("Nessun font trovato (Segoe UI Bold / DejaVu Sans Bold).")


def mark_inner(gid: str) -> str:
    return MARK_SVG_INNER.format(gid=gid)


def write_horizontal(path: Path, *, variant: str, wordmark: str, width: float) -> None:
    fill = "#f3f5fa" if variant == "dark" else "#0b0d12"
    bg_desc = "sfondi scuri" if variant == "dark" else "sfondi chiari"
    gid = f"slCam{variant}"
    inner = mark_inner(gid)
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:.0f} 80" fill="none" role="img" aria-label="Shotloom">
  <title>Shotloom</title>
  <desc>Logo Shotloom per {bg_desc}: tre viewfinder multicam intrecciati in una timeline, wordmark vettoriale</desc>
  <g transform="translate(2,6) scale(1.0)">
{inner}
  </g>
  <path fill="{fill}" fill-rule="nonzero" d="{wordmark}"/>
</svg>
"""
    path.write_text(svg, encoding="utf-8", newline="\n")


def write_mark(path: Path) -> None:
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" fill="none" role="img" aria-label="Shotloom mark">
  <title>Shotloom</title>
  <desc>Tre camere (shot) intrecciate (loom) in un solo clip timeline</desc>
{mark_inner("slMark")}
</svg>
"""
    path.write_text(svg, encoding="utf-8", newline="\n")


def write_favicon_svg(path: Path) -> None:
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" fill="none" role="img" aria-label="Shotloom">
  <title>Shotloom</title>
  <rect width="64" height="64" rx="14" fill="#0b0d12"/>
  <g transform="translate(4,2) scale(0.88)">
{mark_inner("slFav")}
  </g>
</svg>
"""
    path.write_text(svg, encoding="utf-8", newline="\n")


def write_png_from_mark(png_path: Path, size: int = 32, *, with_bg: bool = True) -> None:
    """Draw favicon with Pillow (no cairo / renderPM dependency)."""
    from PIL import Image, ImageDraw

    # draw at 4x then downscale for cleaner edges
    scale = 4
    canvas = size * scale
    img = Image.new("RGBA", (canvas, canvas), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    def sx(v: float) -> float:
        # mark is 64x64; favicon pads with translate(4,2) scale(0.88)
        return (4 + v * 0.88) / 64 * canvas

    def sy(v: float) -> float:
        return (2 + v * 0.88) / 64 * canvas

    def rect(x: float, y: float, w: float, h: float, rx: float, fill) -> None:
        draw.rounded_rectangle(
            [sx(x), sy(y), sx(x + w), sy(y + h)],
            radius=max(1, sx(rx) - sx(0)),
            fill=fill,
        )

    def blend(t: float) -> tuple[int, int, int]:
        t = max(0.0, min(1.0, t))
        return (255, int(0x5B + (0x3D - 0x5B) * t), int(0x45 + (0x8B - 0x45) * t))

    if with_bg:
        draw.rounded_rectangle([0, 0, canvas - 1, canvas - 1], radius=canvas * 14 / 64, fill=(0x0B, 0x0D, 0x12, 255))

    dark = (0x0B, 0x0D, 0x12, 255)
    # cameras with lens
    cams = [
        (3, 4, 17, 14, 3, 6.5, 7, 10, 7, 11.5, 10.5, 2.2, 0.15),
        (23.5, 2, 17, 16, 3, 27, 5.5, 10, 8, 32, 9.5, 2.4, 0.5),
        (44, 4, 17, 14, 3, 47.5, 7, 10, 7, 52.5, 10.5, 2.2, 0.85),
    ]
    for x, y, w, h, rx, ix, iy, iw, ih, lx, ly, lr, t in cams:
        c = (*blend(t), 255)
        rect(x, y, w, h, rx, c)
        rect(ix, iy, iw, ih, 1.5, dark)
        r = max(1.0, (sx(lx + lr) - sx(lx - lr)) / 2)
        draw.ellipse(
            [sx(lx) - r, sy(ly) - r, sx(lx) + r, sy(ly) + r],
            fill=c,
        )

    # stems (approx curves as polylines)
    stroke = max(2, int(5 * 0.88 / 64 * canvas))
    for pts, t in (
        ([(11.5, 18), (11.5, 28), (22, 37), (32, 46)], 0.2),
        ([(32, 18), (32, 46)], 0.5),
        ([(52.5, 18), (52.5, 28), (42, 37), (32, 46)], 0.85),
    ):
        xy = [(sx(x), sy(y)) for x, y in pts]
        draw.line(xy, fill=(*blend(t), 255), width=stroke, joint="curve")
        r = stroke / 2
        for x, y in xy:
            draw.ellipse([x - r, y - r, x + r, y + r], fill=(*blend(t), 255))

    # timeline
    rect(7, 47, 50, 12, 3.5, (0xFF, 0x3D, 0x8B, 255))
    # play triangle
    play = [(sx(28), sy(50)), (sx(38), sy(53.5)), (sx(28), sy(57))]
    draw.polygon(play, fill=dark)

    out = img.resize((size, size), Image.Resampling.LANCZOS)
    out.save(png_path, format="PNG")


def write_ico(path: Path, png32: bytes) -> None:
    count = 1
    header = struct.pack("<HHH", 0, 1, count)
    entry = struct.pack("<BBBBHHII", 32, 32, 0, 0, 1, 32, len(png32), 6 + 16)
    path.write_bytes(header + entry + png32)


def write_readme(path: Path) -> None:
    path.write_text(
        """# Shotloom — branding

**shot** (inquadrature / camere) + **loom** (telaio): tre viewfinder che si intrecciano in un solo clip timeline.

## Mark

Tre camere stilizzate (corpo + schermo) → steli che convergono → barra timeline con play.
Leggibile a 16–32 px.

## Palette

| Ruolo | Hex | Uso |
|-------|-----|-----|
| Accent primary | `#ff5b45` | coral |
| Accent secondary | `#ff3d8b` | magenta / timeline |
| Accent tertiary | `#ff7a66` | coral light |
| Testo dark bg | `#f3f5fa` | wordmark |
| Testo light bg | `#0b0d12` | wordmark |
| Sfondo favicon | `#0b0d12` | app icon |

## File

| File | Uso |
|------|-----|
| `logo-mark.svg` | Solo simbolo |
| `logo-horizontal-dark.svg` | Lockup sfondi scuri |
| `logo-horizontal-light.svg` | Lockup sfondi chiari |
| `favicon.svg` | Favicon moderna |
| `favicon.ico` / `favicon-32.png` | Fallback browser / Windows |

## Rigenerare

```bash
python scripts/build_shotloom_logos.py
```

## Regole

- Area di rispetto = altezza simbolo su ogni lato
- Non distorcere proporzioni
- Mark minimo: 16 px
""",
        encoding="utf-8",
        newline="\n",
    )


def sync_to_site() -> None:
    if not SITE_LOGO_DIR.parent.is_dir():
        return
    SITE_LOGO_DIR.mkdir(parents=True, exist_ok=True)
    for name in (
        "logo-horizontal-dark.svg",
        "logo-horizontal-light.svg",
        "logo-mark.svg",
        "favicon.svg",
        "favicon.ico",
        "favicon-32.png",
        "README.md",
    ):
        src = LOGO_DIR / name
        if src.is_file():
            shutil.copy2(src, SITE_LOGO_DIR / name)
    # site root favicon fallback
    site_root = SITE_LOGO_DIR.parents[2]
    fav = LOGO_DIR / "favicon.ico"
    if fav.is_file() and site_root.is_dir():
        shutil.copy2(fav, site_root / "favicon.ico")


def main() -> int:
    LOGO_DIR.mkdir(parents=True, exist_ok=True)
    font = TTFont(resolve_font())
    wordmark, width = wordmark_path(font, x_offset=72)

    write_horizontal(LOGO_DIR / "logo-horizontal-dark.svg", variant="dark", wordmark=wordmark, width=width)
    write_horizontal(LOGO_DIR / "logo-horizontal-light.svg", variant="light", wordmark=wordmark, width=width)
    write_mark(LOGO_DIR / "logo-mark.svg")
    fav_svg = LOGO_DIR / "favicon.svg"
    write_favicon_svg(fav_svg)

    png32_path = LOGO_DIR / "favicon-32.png"
    write_png_from_mark(png32_path, size=32, with_bg=True)
    write_ico(LOGO_DIR / "favicon.ico", png32_path.read_bytes())
    # large preview for review (gitignored optional — write beside logos)
    write_png_from_mark(LOGO_DIR / "_preview-mark.png", size=256, with_bg=True)

    write_readme(LOGO_DIR / "README.md")
    sync_to_site()
    print(f"OK logos + favicons (viewBox width {width:.0f})")
    print(f"  {LOGO_DIR}")
    if SITE_LOGO_DIR.is_dir():
        print(f"  synced -> {SITE_LOGO_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
