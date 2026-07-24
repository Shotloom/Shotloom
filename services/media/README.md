# services/media

FFmpeg di Shotloom — **unico modulo autorizzato a invocare FFmpeg** (regola anti-sporcizia #2).

## Cosa fa (Fase 1 + Fase 6)

- `probe` via ffprobe, incluso **detect VFR** (avg vs base frame rate)
- ingest: copia in `raw/`, **normalizzazione VFR → CFR** (`raw/<cam>.cfr.mp4`, originale conservato)
- proxy `proxy/<cam>.mp4` (720p H.264, `+faststart` per il browser)
- WAV `analysis/wav/<cam>.wav` (16 kHz mono, per ASR/sync)
- waveform `analysis/waveform/<cam>.json` (picchi per bucket)
- **export**: renderizza `timeline/edit_<platform>.json` → `exports/<platform>.mp4` (H.264+AAC, loudness −14 LUFS, crop 9:16 center v1), più `.srt` e `.caption.txt` (stub → Fase 8)
- `frames`: decoder frame via pipe per l'analisi (grayscale float32)
- aggiorna `project.json` (scrittura atomica, tipi da `packages/schemas`)

## CLI

```bash
shotloom media ingest <project_dir> <clip1> [clip2] [clip3]
shotloom media export <project_dir> <youtube|tiktok|instagram|facebook> [--hw]
```

L'entry point `shotloom` vive in `services/cli`.

Binari: `ffmpeg`/`ffprobe` nel PATH, oppure env `SHOTLOOM_FFMPEG` / `SHOTLOOM_FFPROBE`.  
In Docker i binari sono nell'immagine.

## Test

```bash
uv run pytest services/media
```

I test generano clip sintetiche con ffmpeg in directory temporanee (nessun media committato).
