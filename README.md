# Shotloom

NLE assistito da AI, **100% locale**: multi-cam → sync → rough cut → editor → export per YouTube / TikTok / Instagram / Facebook + sottotitoli e caption.

Cross-platform (Windows / Linux / macOS) via **Docker**; UI = web app locale nel browser; modelli quantizzati in RAM, GPU opzionale.

## Stato

Fondamenta repo + piano operativo. Implementazione pipeline in corso.

## Documentazione

- **[PLAN.md](./PLAN.md)** — piano di sviluppo, architettura, schemi, sprint, backlog
- **[docs/](./docs/)** — architettura, NFR, profili export, ADR

## Struttura

```text
apps/web          UI React + TS (browser, localhost)
services/api      Orchestratore FastAPI + serve la web app
services/media    FFmpeg: ingest, proxy, export
services/analysis Sync, ASR, VAD, scoring, VLM
services/edit     Motore montaggio + profili piattaforma
packages/schemas  Contratti JSON
packages/shared   Tipi codegen / util condivise
deploy/           Dockerfile + compose (runtime unico)
docs/             Documentazione di dominio + ADR
fixtures/         Media di test
scripts/          Bootstrap e smoke test
```

## Quickstart (quando lo scaffold sarà pronto)

```bash
docker compose up --build                          # backend + web app su http://127.0.0.1:8765
# GPU NVIDIA opzionale (Linux/Win-WSL2):
docker compose -f compose.yml -f deploy/compose.gpu.yml up --build
```

Vedi PLAN.md sezione 18 per i prossimi passi.

## Licenza

Da definire (open question Q4 nel PLAN; vincoli FFmpeg in ADR 0004).
