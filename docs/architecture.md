# Architettura

Vedi anche PLAN.md sezioni 2–6.

## Confini

- **apps/web** → solo presentazione + chiamate API (React servita da `services/api`)
- **services/api** → orchestrazione job, I/O HTTP/WS, serve la build statica della web app
- **services/media** → FFmpeg exclusively
- **services/analysis** → sync / ASR / VAD / scores / VLM
- **services/edit** → decisioni di cut + caption
- **packages/schemas** → unica fonte di verità dei formati (+ codegen tipi in `packages/shared`)
- **deploy/** → Dockerfile e compose: unico modo di avviare il backend in dev/CI

## Flusso v1

```text
Import raw
  → media: probe (VFR→CFR) + proxy + wav
  → analysis: sync
  → analysis: asr
  → analysis: vad + scoring (+ vlm opz.)
  → edit: timeline per piattaforma
  → (utente override in UI browser)
  → media: export MP4 + SRT
```

## Runtime

- `docker compose up` su Windows / Linux / macOS; overlay `compose.gpu.yml` per NVIDIA (Linux / Win-WSL2)
- macOS: container CPU-only (Docker non accede alla GPU Apple); runner nativo `uv` opzionale per MLX
- API su `127.0.0.1`, porta casuale + token di sessione; la UI parla solo HTTP/WS
- Job in subprocess isolati, coda seriale, scritture JSON atomiche

## Decisioni

| ADR | Titolo |
|-----|--------|
| [0001](decisions/0001-monorepo-layout.md) | Monorepo a servizi |
| [0002](decisions/0002-runtime-docker-quantized.md) | Runtime Docker + modelli quantizzati RAM-first |
| [0003](decisions/0003-ui-web-first.md) | UI web-first (niente Tauri/Electron in v1) |
| [0004](decisions/0004-packaging-ffmpeg.md) | Packaging e licenza FFmpeg |
