# services/media

Motore media: **solo FFmpeg / ffprobe** (e wrapper Python).

## Responsabilità

- Ingest → `raw/`
- Probe metadati
- Generazione **proxy** e waveform
- Extract audio WAV per analysis
- **Export** finale da timeline (trim/concat/crop/scale/subtitles)

## Non mettere qui

- Sync multi-cam, ASR, VLM, scelte di montaggio

## CLI prevista

```bash
shotloom media ingest --project <path> --cam cam_a=<file> ...
shotloom media export --project <path> --platform youtube
```

## Stato

Primo modulo da scaffoldare (Sprint 1).
