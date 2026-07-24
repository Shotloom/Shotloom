# services/analysis

Intelligenza Shotloom: sync multi-cam, ASR, VAD, scoring, VLM.  
Mai FFmpeg qui: i media arrivano dagli artefatti di `services/media` (`analysis/wav/`, proxy).

## Fase 2 — sync audio

`sync_project` legge `analysis/wav/<cam>.wav` e scrive `analysis/sync.json` (schema `sync`):

- cross-correlazione FFT su audio 16 kHz mono (NumPy)
- offset in ms per cam; convenzione: `t_ref = t_cam + offset_ms` (esempio PLAN sez. 8.2: cam "iniziata prima" → offset negativo)
- confidence normalizzata [0,1]; metodo `audio_xcorr`

L'applicazione degli offset alla timeline arriva con l'edit engine (Fase 5).

## Fase 3 — ASR (faster-whisper)

`transcribe_project` trascrive il WAV della cam ref → `analysis/transcript.json` + `analysis/transcript.srt`:

- default **CPU + int8** (RAM-first, ADR 0002); GPU via env `SHOTLOOM_DEVICE=cuda` o auto-detect
- modello default `large-v3` (CLI: `--model tiny|base|...`), cache in `SHOTLOOM_MODELS_DIR` o `~/.shotloom/models`
- lingua da `settings.language` del progetto; `--language auto` per autodetect
- `vad_filter` attivo (silero integrato in faster-whisper)

## Fase 4 — scoring classico + VAD

`score_project` produce `analysis/shot_scores.json` (griglia 1s × cam):

- **sharpness** (varianza Laplaciano), **exposure** (luma), **motion** (diff frame) sui frame dei proxy, decodificati via `shotloom_media.frames` (niente FFmpeg qui)
- **speech**: VAD silero integrato in faster-whisper (ONNX, CPU — niente torch) + frazione di parlato per bucket
- `recommended_camera_id` per bucket: composite 0.5·speech + 0.3·sharpness + 0.2·exposure (documentato, debug ispezionabile — NFR7)
- `face` e `vlm` restano null (Fase 8, solo sui candidati)

## CLI

```bash
shotloom analysis sync <project_dir> [--max-lag-s 10]
shotloom analysis asr <project_dir> [--model large-v3] [--language it|auto]
shotloom analysis scores <project_dir> [--bucket-ms 1000]
```

## Test

```bash
uv run pytest services/analysis
```

Segnali sintetici con offset noto, nessun media committato.
