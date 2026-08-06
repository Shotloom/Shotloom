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
apps/web          Dashboard React+Vite — unico frontend (Media / Captions / Settings)
services/api      Orchestratore FastAPI + serve la web app
services/media    FFmpeg: ingest, proxy, export
services/analysis Sync, ASR, VAD, scoring, VLM
services/edit     Motore montaggio + profili piattaforma
packages/schemas  Contratti JSON
packages/shared   Tipi codegen / util condivise
deploy/           Dockerfile + compose (runtime unico)
docs/             Documentazione + ADR
fixtures/         Media di test
scripts/          Bootstrap e smoke test
third_party/      OpenCut classic (gitignored; fetch script)
```

## Quickstart

Guida completa (prerequisiti, modelli, troubleshooting): **[docs/install.md](./docs/install.md)**.

```bash
# Linux / macOS / WSL
./scripts/bootstrap.sh
# Windows (PowerShell)
./scripts/bootstrap.ps1
```

Poi apri **http://127.0.0.1:8765**. A mano, senza script:

```bash
SHOTLOOM_AUTOTOKEN=1 docker compose -f deploy/compose.yml up -d --build --wait
# GPU NVIDIA opzionale (Linux/Win-WSL2):
docker compose -f deploy/compose.yml -f deploy/compose.gpu.yml up -d --build --wait
```

Modelli VLM/caption (opzionali): `docker compose -f deploy/compose.yml run --rm api shotloom models pull --tier baseline` — vedi [docs/models.md](./docs/models.md).

## Licenza

Da definire (open question Q4 nel PLAN; vincoli FFmpeg in ADR 0004).

## Credits

UI dashboard Creator (CapCut/Descript). ADR [0007](docs/decisions/0007-remove-opencut.md): niente port OpenCut runtime.
Issue prodotto **#44**. Riferimento MIT opzionale in `third_party/` (fetch script).
