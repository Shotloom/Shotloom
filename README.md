# Shotloom

NLE assistito da AI, **100% locale**: multi-cam → sync → rough cut → editor → export per YouTube / TikTok / Instagram / Facebook + sottotitoli e caption.

Cross-platform (Windows / Linux / macOS) via **Docker**; UI = web app locale nel browser; modelli quantizzati in RAM, GPU opzionale.

## Stato

Fondamenta repo + piano operativo. Implementazione pipeline in corso.

## Documentazione

- **[PLAN.md](./PLAN.md)** — piano di sviluppo, architettura, schemi, sprint, backlog
- **[docs/](./docs/)** — architettura, NFR, profili export, ADR
- **[AGENTS.md](./AGENTS.md)** — IssueBeam: tracking issue GitHub dalla chat LLM

## Issue tracking (IssueBeam)

Bug/task da chat → issue su **`Shotloom/Shotloom`** (non sul repo IssueBeam).

```bash
cp .env.example .env   # poi inserisci GITHUB_TOKEN
python scripts/github_issue.py labels --apply
python scripts/github_issue.py list
python scripts/github_issue.py create "Titolo" --labels task
```

Token e repo vanno in `.env` (gitignored). Dettagli: [issuebeam docs IT](https://issuebeam.github.io/docs/it/).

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
