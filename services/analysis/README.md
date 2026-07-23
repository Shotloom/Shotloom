# services/analysis

Pipeline di analisi: sync, ASR, scene detect, scoring, VLM.

## Moduli previsti

| Modulo | Output |
|--------|--------|
| `sync` | `analysis/sync.json` |
| `asr` | `analysis/transcript.json` + SRT |
| `scene` | marker / shot boundaries |
| `scoring` | `analysis/shot_scores.json` |
| `vlm` | arricchimento score (opz., dopo scoring classico) |

## Regole

- Scrivere solo sotto `analysis/` del progetto utente
- Cache per hash file (non rianalizzare a caso)
- Nessun export MP4 qui

## Stato

Sync + ASR = Sprint 1–2; scoring Sprint 3; VLM Sprint 6.
