# Profili export v1

| Piattaforma | Aspect | Risoluzione | Container | Video | Audio |
|-------------|--------|-------------|-----------|-------|-------|
| YouTube | 16:9 | 1920×1080 | MP4 | H.264 | AAC |
| TikTok | 9:16 | 1080×1920 | MP4 | H.264 | AAC |
| Instagram Reels | 9:16 | 1080×1920 | MP4 | H.264 | AAC |
| Facebook | 16:9 | 1920×1080 | MP4 | H.264 | AAC |

## Ritmo / editing (linee guida)

- **YouTube:** hold più lunghi, meno tagli nervosi
- **TikTok / IG:** hook nei primi 3s, tagli più frequenti, crop smart
- **Facebook:** intermedio

## Encoding

- Default: **libx264 + AAC** (CPU, identico ovunque).
- Opzionale: **NVENC** (Linux/Windows con GPU, via `compose.gpu.yml`) come flag di preset.
- **VideoToolbox** disponibile solo sul runner nativo macOS (non in Docker) — post-v1.
- **Loudness:** normalizzazione a **-14 LUFS** in export (da confermare sui preset in Fase 6).

## Sottotitoli

- Sempre file `.srt` accanto all’export
- Burn-in opzionale (flag) soprattutto per shorts

## Note

Bitrate esatti e preset FFmpeg si fissano in `services/media` quando si implementa l’export; aggiornare questa tabella di conseguenza.
