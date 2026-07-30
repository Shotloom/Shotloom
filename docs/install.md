# Installazione (utente finale)

Shotloom gira **in locale** con Docker: un comando, poi apri il browser. Nessun account
cloud, nessun upload dei media. Per lo sviluppo del monorepo vedi invece
[architecture.md](architecture.md) e la root del repo.

## 1. Prerequisiti

- **Docker** con Compose v2:
  - Windows/macOS → [Docker Desktop](https://docs.docker.com/get-docker/)
  - Linux → Docker Engine + plugin `docker compose`
- ~2 GB liberi per l'immagine. Modelli AI opzionali (VLM/caption): 4–50 GB a seconda del tier.
- RAM: 8 GB per la pipeline base; 32 GB+ consigliati con i modelli LLM (vedi [models.md](models.md)).

## 2. Avvio (un comando)

Dalla cartella del progetto:

```bash
# Linux / macOS / WSL
./scripts/bootstrap.sh
```

```powershell
# Windows (PowerShell)
./scripts/bootstrap.ps1
```

Lo script fa `docker compose up --build --wait`, verifica l'healthcheck e stampa l'URL.
In alternativa, a mano:

```bash
SHOTLOOM_AUTOTOKEN=1 docker compose -f deploy/compose.yml up -d --build --wait
```

## 3. Entra

Apri **http://127.0.0.1:8765**.

- Con `SHOTLOOM_AUTOTOKEN=1` (default dello script, solo locale) entri **senza token**.
- Altrimenti incolla il **token di sessione** dai log: `docker compose -f deploy/compose.yml logs api`
  (riga `Token di sessione: …`). Per averlo stabile: imposta `SHOTLOOM_TOKEN=...` fisso.

Poi: **crea/apri un progetto** dalla lista (solo **nome**, niente path) → trascina 2–3 clip → esegui la pipeline → esporta.

## 4. Modelli AI (opzionali: VLM + caption)

La pipeline base (sync, ASR, scoring, montaggio, export, sottotitoli) funziona **senza** modelli LLM.
VLM e caption richiedono i GGUF e la libreria `llama-cpp-python`.

**Scarica i modelli** (una volta, restano nel volume `models`):

```bash
docker compose -f deploy/compose.yml run --rm api \
  uv run --no-sync --package shotloom-cli shotloom models pull --tier baseline
#   --tier quality  per il caption 72B (serve GPU o ~128 GB RAM)
# NB: `shotloom` non è sul PATH nudo nell'immagine (venv in /app/.venv) → serve `uv run`.
```

**Abilita la libreria nell'immagine** (così non sparisce al `--build`/recreate):

```bash
docker compose -f deploy/compose.yml build --build-arg WITH_LLM=1
docker compose -f deploy/compose.yml up -d --wait
```

Poi indica i file scaricati (una volta) e riavvia:

```bash
export SHOTLOOM_VLM_MODEL=/models/vlm/<file>.gguf
export SHOTLOOM_VLM_CLIP=/models/vlm/<mmproj>.gguf
export SHOTLOOM_CAPTION_MODEL=/models/caption/<file>.gguf
```

Se un modello manca, la UI mostra **VLM/Caption come "non disponibile"** e il resto funziona
lo stesso. Dettagli e risorse per tier: [models.md](models.md).

## 5. Comandi utili

```bash
docker compose -f deploy/compose.yml logs -f api    # log
docker compose -f deploy/compose.yml down           # stop (i volumi models/projects restano)
docker compose -f deploy/compose.yml down -v        # stop + cancella i volumi
```

I progetti vivono nel volume/cartella `SHOTLOOM_PROJECTS_DIR` (default `~/ShotloomProjects`):
sopravvivono al restart e ricompaiono nella lista "Apri progetto".

## 6. Troubleshooting

| Sintomo | Causa / rimedio |
|---------|-----------------|
| `port is already allocated` | Porta 8765 occupata → `SHOTLOOM_PORT=8900 ./scripts/bootstrap.sh` |
| 401 / "token non valido" | Prendi il token da `docker compose logs api`, o usa `SHOTLOOM_AUTOTOKEN=1` |
| VLM/Caption disabilitati in UI | Manca `llama-cpp` o i GGUF → build con `WITH_LLM=1` + `models pull` |
| Job VLM lentissimo su CPU | Normale senza GPU; usa `--tier baseline` o la GPU (`deploy/compose.gpu.yml`) |
| Dopo restart il progetto dà 404 | Aggiornato: il registry reidrata dal disco; assicurati che il progetto sia sotto `SHOTLOOM_PROJECTS_DIR` |
| `build ... failed` su llama-cpp | Serve la toolchain: già inclusa nell'immagine (build-essential/cmake) |

## 7. GPU (opzionale, NVIDIA)

```bash
docker compose -f deploy/compose.yml -f deploy/compose.gpu.yml up -d --build --wait
```

Richiede NVIDIA Container Toolkit (Linux / Windows-WSL2). macOS: solo CPU in Docker.
