# Shotloom — Piano di sviluppo

Documento operativo: guida prodotto + esecuzione.  
Aggiornare questo file quando cambiano scope, schemi o priorità.

| Campo | Valore |
|--------|--------|
| Brand / org | [Shotloom](https://github.com/Shotloom) |
| Repo | [Shotloom/Shotloom](https://github.com/Shotloom/Shotloom) |
| Lingua docs | Italiano |
| Principio | 100% locale, nessun upload cloud dei media di default |
| Piattaforme | Windows, Linux, macOS — stesso stack via Docker (ADR 0002) |
| UI | Web app locale nel browser, niente app desktop in v1 (ADR 0003) |

---

## 1. Visione prodotto

**Shotloom** è un NLE assistito da AI che:

1. Ingerisce **2–3 video multi-camera** della stessa registrazione (+ audio)
2. Li **sincronizza** e analizza inquadrature / ritmo / qualità
3. Propone un **montaggio automatico** (rough cut)
4. Lo mostra in un **editor timeline** dove l’utente corregge
5. Esporta versioni per **YouTube / TikTok / Instagram / Facebook**
6. Genera **sottotitoli** e **titoli / caption** dei post

> Non è uno script one-shot: è **pipeline di analisi + editor con AI come copilota**.

### Obiettivo v1 (done = sì/no)

> Web app locale (browser su localhost): sync multi-cam → rough cut per 4 piattaforme → sottotitoli + caption → override su timeline → export FFmpeg. Backend in Docker, modelli quantizzati in RAM, GPU opzionale.

### Fuori scope v1

- Color grade automatico, music bed AI, effetti fancy
- Face tracking cinematico / multicam switch “broadcast”
- Sync cloud, collaboration multi-utente
- Marketplace plugin, account SaaS
- App desktop packaged (Electron): post-v1 (ADR 0003)
- GPU come requisito: la GPU accelera, non è mai obbligatoria (ADR 0002)

### Open questions (da chiudere entro Sprint 1)

| ID | Domanda | Default proposto | Stato |
|----|---------|------------------|--------|
| Q1 | Max camere v1? | 3 | Aperto |
| Q2 | Piattaforme? | Win + Linux + macOS da subito, via Docker | Chiuso (ADR 0002) |
| Q3 | Lingua UI default? | Italiano + EN stringhe | Aperto |
| Q4 | Licenza repo? | Da decidere — vincolata a FFmpeg GPL (ADR 0004) | Aperto |
| Q5 | Dove vivono i modelli? | Volume Docker + cache host `~/.shotloom/models` | Proposto |

---

## 2. Architettura logica

```text
Browser (apps/web, React+TS — build statica servita da services/api)
   │ HTTP + WebSocket su 127.0.0.1:<porta random> + token di sessione
   ▼
docker compose (deploy/)
 ├── services/api        FastAPI: progetti, jobs, WS, serve la web app
 ├── services/media      FFmpeg: ingest, probe, proxy, waveform, export
 ├── services/analysis   sync, ASR, VAD, scoring, VLM (quantizzato)
 └── services/edit       regole montaggio, OTIO, profili piattaforma, caption LLM
   │ tutti dipendono da
   └── packages/schemas (contratti JSON) + packages/shared (codegen tipi / util)

GPU NVIDIA opzionale via compose.gpu.yml (Linux / Win-WSL2).
macOS: stessi container, CPU-only; runner nativo opzionale per MLX (ADR 0002).
```

### Regole anti-sporcizia

1. **Niente logica ML in `apps/web`** — solo UI + chiamate API.
2. **Niente FFmpeg sparso** — solo in `services/media`.
3. **Niente formati inventati ad hoc** — ogni artefatto ha schema in `packages/schemas` + tipi generati in `packages/shared`.
4. **Fixture solo in `fixtures/`** — mai media di test nella root.
5. **Docs di dominio in `docs/`** — `PLAN.md` resta la mappa; i dettagli lunghi vanno in docs.
6. **Scritture JSON atomiche** (tmp + rename) su `project.json`, `jobs/*.json` e ogni artefatto: un crash non deve lasciare file tronchi.
7. **La UI non sa dove gira il backend** (Docker o nativo): parla solo HTTP/WS su localhost.

---

## 3. Struttura repository (canonico)

```text
Shotloom/
├── PLAN.md                 # questo piano (fonte di verità roadmap)
├── README.md               # overview + quickstart
├── compose.yml             # entrypoint `docker compose up` → include deploy/compose.yml
├── .gitignore
├── apps/
│   └── web/                # React + TS + Vite (UI NLE nel browser)
├── services/
│   ├── api/                # FastAPI: progetti, jobs, websocket, serve apps/web
│   ├── media/              # ingest, probe, proxy, waveform, export FFmpeg
│   ├── analysis/           # sync, ASR, VAD, scene, scoring, VLM
│   └── edit/               # motore montaggio + profili piattaforma + caption LLM
├── packages/
│   ├── schemas/            # JSON Schema (project, sync, transcript, timeline, job)
│   └── shared/             # tipi codegen (TS + Python) e util condivise
├── deploy/                 # Dockerfile, compose.yml, compose.gpu.yml
├── docs/
│   ├── architecture.md     # diagrammi e decisioni
│   ├── export-profiles.md  # spec piattaforme
│   ├── nfr.md              # requisiti non funzionali
│   └── decisions/          # ADR (Architecture Decision Records)
├── fixtures/
│   └── multicam/           # clip corti di test (git-lfs se pesanti)
├── scripts/                # bootstrap dev, check toolchain, smoke test
└── .shotloom/              # (locale, gitignored) cache modelli / temp — non in repo
```

### Dove mettere cosa (cheat sheet)

| Vuoi aggiungere… | Mettilo in… |
|------------------|-------------|
| Schermata / timeline UI | `apps/web` |
| Endpoint REST/WS | `services/api` |
| Comando FFmpeg / proxy | `services/media` |
| Whisper / sync / VAD / score cam | `services/analysis` |
| Scelta tagli / OTIO / caption | `services/edit` |
| Nuovo campo in `project.json` | `packages/schemas` + codegen + update PLAN/docs |
| Container / compose / Dockerfile | `deploy/` |
| Spec lunga / ADR | `docs/` |
| Video di test | `fixtures/` |
| One-off setup | `scripts/` |

---

## 4. Stack

| Layer | Scelta | Note |
|--------|--------|------|
| Container | **Docker Compose** | Runtime unico Win/Linux/macOS; overlay GPU opzionale |
| Media | **FFmpeg** | Unico motore cut/concat/crop/export; hw encode opzionale |
| Timeline | **OTIO** + JSON Shotloom | Pinnare versione: verificare wheel Py3.12 all’introduzione |
| Linguaggio ML | **Python 3.12** + `uv` workspace | ruff + mypy + pytest |
| API | **FastAPI** + WebSocket | Serve anche la build statica di `apps/web` |
| UI | **React + TS + Vite** | Web app su localhost; Electron post-v1 (ADR 0003) |
| Node | **pnpm** workspace | codegen tipi TS dagli schemi |
| ASR | **faster-whisper** int8 | + WhisperX se serve word-align |
| VAD | **silero-vad** + energia audio per cam | Segnale “chi parla” per lo scoring |
| Vision | **Qwen2.5-VL GGUF** via llama.cpp | Solo su candidati; MLX opzionale su Mac nativo |
| Caption LLM | **Qwen2.5 GGUF** 7–14B | Template IT/EN per piattaforma |
| Sync | NumPy/SciPy cross-correlation | Offset ms tra cam |
| Scene | PySceneDetect + librosa | Tagli / ritmo |
| CI | GitHub Actions | Lint, test, smoke (dettagli sez. 15) |

### Evitare

- **vLLM** (Linux-only; qui deve girare ovunque)
- **Tauri / Electron in v1** (ADR 0003)
- MoviePy come motore principale
- Logica di montaggio dentro la UI
- Modelli fp16 come default: il default è **quantizzato**
- GPU come requisito obbligatorio
- Un solo modello “fa tutto”
- Notebook monolitici come architettura di prodotto

---

## 5. Runtime e container

Un solo modo di avviare il backend, identico sui tre OS:

```bash
docker compose up --build                                        # backend + web app (dalla root)
docker compose -f compose.yml -f deploy/compose.gpu.yml up       # con GPU NVIDIA (Linux / Win-WSL2)
```

La `compose.yml` nella root è solo un entrypoint che include `deploy/compose.yml` (definizione canonica).

- **Immagine unica** per i servizi Python (`deploy/Dockerfile`), FFmpeg incluso nell’immagine.
- **GPU opzionale**: overlay `compose.gpu.yml` con NVIDIA Container Toolkit. Senza overlay tutto gira su CPU con modelli quantizzati (sez. 6).
- **macOS**: Docker non accede alla GPU Apple → container CPU-only. Runner nativo opzionale (`uv run` su host) per MLX: stessa codebase, stessa API; documentato in `docs/`, non è il default.
- **Media I/O**: su Windows tenere i progetti dentro il filesystem WSL2 (o volumi named); bind mount da `C:\` o da macOS è lento su file grandi.
- **Porta e token**: `services/api` binda su `127.0.0.1` con porta casuale e token di sessione stampato a console / passato alla UI. Niente API aperta a qualunque processo locale.
- **Job queue**: coda seriale (un job pesante alla volta); ogni job gira in **subprocess isolato** (crash del worker ≠ crash dell’API) e scrive progress su file → base per NFR6 (resume).
- **Docker in CI**: test e smoke girano in container su Linux; su Windows/macOS i runner CI usano il path nativo `uv` (i GitHub runner Win/Mac non supportano Linux container) — così si validano entrambi i path.

---

## 6. Modelli e memoria (vincolo RAM-first)

I modelli devono girare **in RAM / unified memory quantizzati**. La GPU discreta (VRAM) è accelerazione opzionale, mai requisito.

| Modello | Formato | Runtime | RAM stimata |
|---------|---------|---------|-------------|
| ASR | faster-whisper large-v3 **int8** | CTranslate2 CPU (CUDA f16 se GPU) | ~3–4 GB |
| VAD | silero-vad | torch/ONNX CPU | < 0.5 GB |
| VLM | Qwen2.5-VL 7B **GGUF Q4** | llama.cpp | ~6–8 GB |
| Caption LLM | Qwen2.5 7–14B **GGUF Q4** | llama.cpp | ~5–10 GB |

- **Download manager** in `services/analysis`: revision pinnata (snapshot HF o URL GGUF), checksum, resume del download. Cache in volume Docker + `~/.shotloom/models` (Q5).
- **MLX** (Apple, solo runner nativo): stessi modelli in formato MLX quantizzato; path opzionale documentato.
- Regola di budget: se un modello quantizzato non entra in 32 GB di RAM insieme agli altri, non entra in v1.

---

## 7. Hardware target

| Livello | Spec | Uso |
|---------|------|-----|
| Baseline v1 | 32 GB RAM (o unified 36 GB su Apple), 8+ core, NVMe | Pipeline completa con modelli quantizzati, nessuna GPU |
| Accelerazione opzionale | NVIDIA 12–16 GB VRAM | Analisi più veloce via `compose.gpu.yml` (Linux/Win) |
| Apple | M-series Pro/Max, 36–64 GB unified | Docker CPU-only; MLX nativo opzionale |

Sempre: **proxy** per preview; full-res solo in export.

---

## 8. Schemi dati (contratti)

Fonte: `packages/schemas/`. Versione in ogni file (`schema_version`).  
I tipi TS (per `apps/web`) e Python (per i servizi) sono **generati in CI** dagli schemi — mai scritti a mano.

### 8.1 `project.json`

```json
{
  "schema_version": "1.0",
  "id": "uuid",
  "name": "Intervista Mario",
  "created_at": "ISO-8601",
  "updated_at": "ISO-8601",
  "cameras": [
    { "id": "cam_a", "label": "Wide", "path": "raw/cam_a.mp4", "role": "ref" }
  ],
  "audio_master": null,
  "proxy_dir": "proxy/",
  "analysis_dir": "analysis/",
  "timeline_dir": "timeline/",
  "exports_dir": "exports/",
  "settings": {
    "language": "it",
    "target_platforms": ["youtube", "tiktok", "instagram", "facebook"]
  }
}
```

### 8.2 `analysis/sync.json`

```json
{
  "schema_version": "1.0",
  "ref_camera_id": "cam_a",
  "offsets_ms": { "cam_a": 0, "cam_b": -412, "cam_c": 88 },
  "confidence": { "cam_b": 0.93, "cam_c": 0.81 },
  "method": "audio_xcorr"
}
```

### 8.3 `analysis/transcript.json`

- Segmenti con `start_ms`, `end_ms`, `text`, opz. `words[]`
- Lingua rilevata, modello usato, hash audio

### 8.4 `analysis/shot_scores.json`

- Griglia tempo (es. 1s) × camera
- Score compositi: `sharpness`, `exposure`, `motion`, `face`, `speech` (VAD), `vlm` (nullable)
- `recommended_camera_id` per bucket

### 8.5 Timeline (`timeline/edit_<platform>.json` ↔ OTIO)

- Track video (programma), track per source cam (riferimento), audio, subtitles
- Ogni clip: `camera_id`, `src_in_ms`, `src_out_ms`, `timeline_in_ms`, `timeline_out_ms`
- Metadati: `ai_generated`, `user_locked`, `reason` (debug)

### 8.6 Job (`jobs/<id>.json`)

```json
{
  "id": "uuid",
  "type": "analyze_sync | analyze_asr | analyze_scores | build_edit | export",
  "project_id": "uuid",
  "status": "queued | running | succeeded | failed | cancelled",
  "progress": 0.0,
  "message": "Sync cam_b…",
  "error": null,
  "created_at": "ISO-8601",
  "finished_at": null
}
```

### Layout progetto utente (runtime, non repo)

```text
~/ShotloomProjects/intervista/
  project.json
  raw/
  proxy/
  analysis/
  timeline/
  exports/
  jobs/
```

---

## 9. Profili export (v1)

Dettaglio operativo anche in `docs/export-profiles.md`.

| Piattaforma | Aspect | Risoluzione target | Ritmo | Note |
|-------------|--------|--------------------|-------|------|
| YouTube | 16:9 | 1920×1080 | Hold più lunghi | SRT separato + opz. burn-in |
| TikTok | 9:16 | 1080×1920 | Tagli più rapidi, hook 0–3s | Crop smart su volto/azione |
| Instagram Reels | 9:16 | 1080×1920 | Come TikTok | Safe zone UI IG |
| Facebook | 16:9 (default) | 1920×1080 | Intermedio | Opz. 1:1 in v1.1 |

**Codec v1:** H.264 (libx264) + AAC, container MP4.  
**Encoding hw opzionale:** NVENC (Linux/Windows con GPU); VideoToolbox solo su runner nativo macOS (non disponibile in Docker).  
**Audio:** normalizzazione loudness -14 LUFS in export.  
**Sottotitoli:** `.srt` sempre; burn-in flag per shorts.

---

## 10. NFR (requisiti non funzionali)

Dettaglio in `docs/nfr.md`. Target v1:

| ID | Requisito | Target |
|----|-----------|--------|
| NFR1 | Durata progetto supportata | fino a **20 min** multi-cam (3 cam) |
| NFR2 | Sync accuracy tipica | **&lt; 100 ms** su parlato chiaro |
| NFR3 | Tempo analisi (sync+ASR+scores, senza VLM full) | **≤ 2× realtime** con GPU opzionale; **≤ 6× realtime** CPU-only (es. macOS in Docker) — da misurare in Fase 9 |
| NFR4 | Preview | Proxy **720p** nel browser, avvio &lt; 2s dopo open progetto |
| NFR5 | Privacy | Media e modelli restano sul disco locale; API solo `127.0.0.1` + token |
| NFR6 | Ripresa job | Job interrotto ripartibile senza rifare tutto (cache hash, worker in subprocess) |
| NFR7 | Debug | Ogni swap cam AI ha `reason` ispezionabile |
| NFR8 | Cross-platform | Pipeline green in CI: Docker su Linux, path nativo su Windows/macOS |

---

## 11. Contratti API (bozza)

Base URL: `http://127.0.0.1:<porta random>/v1`  
Auth: header `Authorization: Bearer <token>` (token generato a ogni avvio).  
WS: `ws://127.0.0.1:<port>/v1/ws/jobs/<id>`

| Metodo | Path | Scopo |
|--------|------|--------|
| POST | `/projects` | Crea progetto (path cartella) |
| GET | `/projects/{id}` | Metadati + stato |
| POST | `/projects/{id}/import` | Registra camere / file |
| POST | `/projects/{id}/jobs` | Avvia job (`type`, params) |
| GET | `/projects/{id}/jobs/{job_id}` | Stato job |
| GET | `/projects/{id}/timeline/{platform}` | Timeline corrente |
| PUT | `/projects/{id}/timeline/{platform}` | Salva override utente |
| POST | `/projects/{id}/export` | Export piattaforma |
| GET | `/projects/{id}/artifacts/...` | Serve proxy/SRT/export (range request per preview) |

WebSocket events: `progress`, `log`, `completed`, `failed`.

Implementazione: solo in `services/api`; i worker chiamano i package `media` / `analysis` / `edit`. La build statica di `apps/web` è servita dallo stesso processo.

---

## 12. Editor UI — MVP vs dopo

### MVP (Fase 7) — obbligatorio

- Open progetto / import 2–3 clip
- Preview proxy nel browser (`<video>` H.264, range request) + playhead
- Timeline multi-track (programma + cam source + audio + subs)
- Trim, split, swap camera su segmento
- Lock clip (non sovrascrivere da “Rigenera AI”)
- Progress job + log errori
- Export per piattaforma + download SRT/caption

### Post-MVP

- Wrapper **Electron** della stessa web app (ADR 0003)
- Ripple edit avanzato, multicam viewer simultaneo
- Retiming, transition, audio ducking
- Editor caption WYSIWYG
- Confronto A/B rough cut

---

## 13. Fasi di implementazione

### Fase 0 — Fondamenta repo

- Schemi JSON minimi in `packages/schemas` + codegen tipi
- Skeleton `deploy/` (Dockerfile + compose) e CI minima (lint + test)
- `docs/` seed + ADR

**Done:** `docker compose up` avvia lo stack vuoto; CI verde.

### Fase 1 — Media foundation (`services/media`)

- Probe (incluso **detect VFR**), copia `raw/`, **normalizzazione a CFR**, proxy, waveform, extract WAV
- CLI: `shotloom media ingest …`

**Done:** progetto cartella apribile con proxy; clip VFR da telefono normalizzati.

### Fase 2 — Sync (`services/analysis`)

- Cross-correlation → `sync.json`
- Applicazione offset in timeline

**Done:** offset &lt; 100 ms su fixture.

### Fase 3 — ASR (`services/analysis`)

- faster-whisper → `transcript.json` + `.srt`

**Done:** sottotitoli allineati su cam ref.

### Fase 4 — Scoring (`services/analysis`)

- Metriche classiche (sharpness, exposure, motion, face opz.)
- **VAD (silero) + energia audio per cam** → segnale “chi parla”
- `shot_scores.json` senza VLM obbligatorio

**Done:** recommended cam per secondo + debug.

### Fase 5 — Edit engine (`services/edit`)

- Regole + profili piattaforma → timeline JSON/OTIO
- CLI rough cut

**Done:** export grezzo guardabile da CLI.

### Fase 6 — Export (`services/media` + `edit`)

- FFmpeg da timeline; preset 4 piattaforme; SRT; loudness -14 LUFS
- Flag encode hw (NVENC) dove disponibile

**Done:** 4 MP4 + SRT + caption stub.

### Fase 7 — Web UI (`apps/web` + `services/api`)

- Web app React + API jobs + override timeline

**Done:** correggi cut AI nel browser e riesporta senza rianalizzare.

### Fase 8 — VLM + caption

- Qwen2.5-VL GGUF sui candidati; LLM per post

**Done:** score migliori + 4 testi editabili.

### Fase 9 — Hardening

- Cache hash, resume job, benchmark 10–20 min **per OS**, log reason
- `docs/licensing/` con notice FFmpeg

**Done:** NFR1–8 misurati su fixture + 1 progetto reale.

---

## 14. Roadmap sprint

| Sprint | Deliverable | Dipende da |
|--------|-------------|------------|
| S0 | Struttura repo + schemi + codegen + Docker skeleton + CI | — |
| S1 | Ingest (CFR) + proxy + sync | S0 |
| S2 | ASR + SRT | S1 |
| S3 | Scoring classico + VAD + CLI edit | S2 |
| S4 | Export multi-piattaforma CLI | S3 |
| S5 | API + web UI MVP editor | S4 |
| S6 | VLM + caption | S5 |
| S7 | Polish NFR / crop 9:16 | S6 |

Stime indicative (1 persona full-time): S0 2–3g, S1–S2 1.5–2sett, S3–S4 2sett, S5 2–3sett, S6–S7 2sett.  
Ricalibrare dopo S1.

---

## 15. Piano test

| Tipo | Cosa | Dove |
|------|------|------|
| Unit | xcorr offset, score sharpness, trim math | `services/*/tests` |
| Fixture | 2–3 cam 30–60s parlato (incl. clip VFR) | `fixtures/multicam` |
| Golden | sync.json e EDL attesi (tolleranze) | `fixtures/multicam/expected` |
| Smoke | ingest → sync → asr → edit → export | `scripts/smoke_pipeline.py` |
| CI | Lint + unit + smoke in Docker (Linux); nativo su Win/macOS | GitHub Actions |
| Manual | UI trim/swap/export | checklist in `docs/` |

Regola: nessuna PR su `analysis`/`edit` senza test su fixture (anche minimo).  
Regola: gli schemi in `packages/schemas` hanno codegen in CI — PR fallisce se i tipi generati non sono aggiornati.

---

## 16. Backlog v1 (ticket-oriented)

### P0 — bloccanti

- [x] Schemi `project`, `sync`, `transcript`, `shot_scores`, `timeline`, `job` + codegen tipi
- [x] `deploy/`: Dockerfile + compose.yml (CPU) + compose.gpu.yml
- [x] CI GitHub Actions: lint + test + smoke
- [x] `media`: ingest (VFR→CFR) + proxy + probe
- [x] `analysis`: sync audio
- [x] `analysis`: ASR → SRT
- [x] `edit`: rough cut YouTube 16:9
- [x] `media`: export da timeline
- [x] `api`: create project + job progress WS + serve web app
- [x] `web`: timeline MVP + export

### P1 — qualità v1

- [ ] Profili TikTok/IG 9:16 + crop smart
- [ ] Facebook export
- [x] VAD + energia cam nello scoring
- [x] Caption LLM + template IT/EN (codice + CLI + test con modello finto; validazione modello reale su macchina GPU)
- [x] VLM scoring refinement (GGUF) (codice + CLI + test con scorer finto; validazione modello reale su macchina GPU)
- [x] Model download manager (revision pinnata + checksum) — `shotloom models pull/list`, manifest a tier baseline/quality, sha256 + resume + skip; Docker scarica nel volume, non nell'immagine
- [ ] Loudness -14 LUFS + flag NVENC
- [ ] Cache analisi per hash file
- [ ] Reason string su ogni cut AI

### P2 — dopo v1

- [ ] Wrapper Electron (installer one-click, ADR 0003/0004)
- [ ] Runner nativo macOS + MLX + VideoToolbox
- [ ] 1:1 Facebook
- [ ] Multicam viewer simultaneo
- [ ] Word-level highlight karaoke subs

---

## 17. Rischi

| Rischio | Impatto | Mitigazione |
|---------|---------|-------------|
| Sync cattivo | Edit inutilizzabile | Fixture + confidence score + UI “adjust sync” |
| Clip VFR da telefoni | Cut fuori sync di frame | Detect VFR + normalizzazione CFR in ingest (Fase 1) |
| macOS CPU-only lento | Analisi lunga su Mac | Quantizzazione, NFR3 differenziato, MLX nativo opzionale |
| Docker Desktop requisito dev | Barriera installazione (peso; licenza a pagamento per aziende grandi) | Quickstart docs; installer one-click post-v1 (ADR 0004) |
| Bind mount lento (Win/Mac) | Ingest/export lenti | Progetti in WSL2 fs / volumi named; nota in docs |
| VLM lento | UX morta | Scoring classico prima; VLM Q4 solo su candidati |
| Crop 9:16 cieco | Reel illeggibili | BBox face/action; fallback center-crop |
| Scope editor infinito | Ritardi | MVP lock (sez. 12) |
| File mediatici in git | Repo gonfio | `fixtures` piccoli + LFS / download script |
| Licenza app vs FFmpeg GPL | Problemi in distribuzione | ADR 0004; chiudere Q4 prima di release pubblica |

---

## 18. Prossimi passi immediati

1. ~~Organizzare cartelle repo~~ (fatto)
2. ~~Decisione runtime/UI: Docker + web app (ADR 0002/0003/0004)~~ (fatto)
3. ~~Seed schemi JSON in `packages/schemas` + setup codegen~~ (fatto, Fase 0)
4. ~~Skeleton `deploy/` (Dockerfile + compose) + CI minima~~ (fatto, Fase 0)
5. ~~Scaffold minimo `services/media` (CLI ingest)~~ (fatto, Fase 1)
6. ~~Aggiungere fixture multicam corte~~ (fatto: `fixtures/multicam/` cam_a 720p + cam_b 480p sfasata −400 ms, parlato reale, generate da `scripts/make_demo.py`; VFR già coperto dai test unità)
7. ~~Fase 2: sync audio in `services/analysis`~~ (fatto: xcorr FFT → sync.json, CLI `shotloom analysis sync`)
8. ~~Fase 3: ASR (faster-whisper → transcript.json + SRT)~~ (fatto: CPU int8, GPU opzionale, test con modello finto)
9. ~~Fase 4: scoring (metriche classiche + VAD)~~ (fatto: sharpness/exposure/motion su proxy + VAD silero → shot_scores.json)
10. ~~Fase 5: edit engine (regole + profili → timeline JSON/OTIO)~~ (fatto: CLI `shotloom edit build`, 4 profili, hook shorts, fallback ref)
11. ~~Fase 6: export (`services/media` da timeline, preset 4 piattaforme, SRT)~~ (fatto: MP4 + SRT + caption stub, loudness −14 LUFS, crop 9:16)
12. ~~Fase 7: API completa + web app (timeline editor nel browser)~~ (fatto: swap cam con offset sync, lock, export dal browser; trim/split → backlog)
13. Fase 8: VLM + caption ← **prossimo** (opzionale su PC deboli)
14. Fase 9: hardening NFR

---

## Changelog piano

| Data | Nota |
|------|------|
| 2026-07-23 | Prima versione operativa + struttura repo |
| 2026-07-23 | Architettura cross-platform: Docker ovunque, UI web-first (no Tauri), modelli quantizzati RAM-first, GPU opzionale; aggiunti VAD, CFR, codegen, CI, ADR 0002–0004 |
| 2026-07-23 | Fase 0 completata: schemi JSON, codegen tipi, workspace uv/pnpm, skeleton `services/api`, `deploy/` + CI |
| 2026-07-23 | Fase 1 completata: `services/media` (probe VFR, normalizzazione CFR, proxy 720p, WAV 16k, waveform, CLI `shotloom media ingest`) + package `shotloom-types`; schema `project` reso compatibile con progetto senza camere |
| 2026-07-23 | Fase 2 completata: `services/analysis` (sync via cross-correlazione FFT → `sync.json`, confidence normalizzata sull'overlap); entry point `shotloom` spostato in `services/cli` |
| 2026-07-23 | Fase 3 completata: ASR faster-whisper (CPU int8 default, GPU opzionale via `SHOTLOOM_DEVICE`) → `transcript.json` + `transcript.srt`; script utente (`agent_feedback`, `github_issue`) esclusi da ruff senza modificarli |
| 2026-07-24 | CI resa eseguibile: `uv.lock` committato, `uv sync --locked --all-packages` in Dockerfile e workflow (il bug che faceva fallire ogni run), scaffold `services/edit` |
| 2026-07-24 | CI verde su tutti i job (ffmpeg esplicito in ubuntu/macos/windows, fail-fast off, pin Python <3.14); Fase 4 completata: `shotloom_media.frames` (decoder via pipe) + scoring classico/VAD silero → `shot_scores.json`; schema `shot_scores` rifatto con `$defs` per nomi di tipo puliti |
| 2026-07-24 | Fase 5 completata: edit engine (segmentazione per profilo, hold/tagli-min, hook shorts, offset sync, fallback ref) → `timeline/edit_<platform>.json` + `.otio`; helper consolidati in `shotloom_types.io`; CLI `shotloom edit build` |
| 2026-07-24 | Fase 6 completata: export FFmpeg da timeline (trim+concat in un passaggio, loudness −14 LUFS, scale/pad 16:9, center-crop 9:16, flag `--hw` NVENC) → `exports/<platform>.mp4` + `.srt` + caption stub; pipeline CLI end-to-end chiusa |
| 2026-07-24 | Smoke test end-to-end su clip costruite con ground truth (sample JFK + cam sfasata 400ms, una VFR): VFR→CFR ok, **sync −400 ms esatti** (conf 1.0), whisper base int8 su CPU ok, VAD reale ok, export 1080p ok. Bug reale trovato e fisso: crash Unicode su console Windows (stdout/stderr ora UTF-8 con `errors=replace`) |
| 2026-07-24 | Fase 7 completata: API completa (progetti, job in subprocess con WS, timeline GET/PUT, artifacts con Range, static serving UI) + web app React (`apps/web`: token gate, import, job progress, preview, swap cam con offset sync, lock, export + download). Bug fixato: `asyncio.Queue` del JobManager creata sul loop sbagliato (hang multi-loop). Trim/split UI restano in backlog |
| 2026-07-25 | Fix bug lasciati dal commit phase 7/8 (CI era rossa su lint/type/test): (1) `python-multipart` mancante → l'API non importava affatto (endpoint upload); aggiunto a `services/api` + lock; (2) Dockerfile ora multi-stage (builda `apps/web` e serve la UI: prima l'immagine non conteneva `dist`); (3) worker `ingest` accettava `--files` (upload→ingest da browser era sempre `failed`) + job non terminali marcati `failed` invece di restare `queued`; (4) desync A/V sugli shorts con hook: la traccia audio e l'export ora partono dall'offset dell'hook, non da 0. Ripuliti anche B008 (`fastapi.File`) e invarianza mypy in `_ingest`. `ruff`/`mypy`/`pytest` (42) verdi |
| 2026-07-25 | Lock clip reso funzionante (prima il 🔒 era cosmetico): `build_timelines` legge i clip `user_locked` dalla timeline salvata e `build_timeline` li reinserisce ritagliando i clip AI che li coprono (semantica: segmento congelato al suo posto, niente ripple; durata src=timeline → ritaglio lineare). Rigenerare il rough cut non cancella più le correzioni bloccate. +3 test (`pytest` 45 verdi) |
| 2026-07-25 | Export robusto a camere di risoluzioni diverse: la geometria del profilo (scale/pad 16:9, crop/scale 9:16, `setsar=1,format=yuv420p`) è applicata **per-segmento prima del concat** invece che dopo — prima il `concat` falliva con sorgenti di risoluzione diversa ("input link parameters do not match"). +1 test con cam 640×480 + 1280×720 (`pytest` 46 verdi) |
| 2026-07-25 | Fase 8 (sviluppo, senza modelli pesanti installati qui): **Caption LLM** (`shotloom_edit.caption`: prompt IT/EN per piattaforma da transcript → `exports/<platform>.caption.txt`, l'export non sovrascrive più una caption vera) + **VLM scoring** (`shotloom_analysis.vlm`: refine dei soli bucket incerti, `grab_jpeg` per fotogramma a colori, ricalcolo `recommended_camera_id` col VLM nel mix). Modelli Qwen2.5(-VL) GGUF via llama.cpp dietro import lazy + extra opzionali `analysis[vlm]`/`edit[llm]` (non installati né in CI); `scorer`/`model` iniettabili → test con finti. CLI `analysis vlm` e `edit caption`. `docs/models.md` con risorse macchina. +11 test (`pytest` 57 verdi). Validazione modelli reali → su macchina GPU |
| 2026-07-25 | Model download manager: `shotloom models pull/list` con manifest **a tier** (`baseline` 7B / `quality` caption 70B; VLM resta 7B) nel package CLI, sha256 + ripresa + skip-se-valido, `fetcher` iniettabile → test con downloader finto. Docker scarica i pesi nel **volume** `models:`, non nell'immagine (CI non li tocca). +8 test (`pytest` 65 verdi) |
| 2026-07-25 | VLM e caption collegati alla UI: nuovi job type `analyze_vlm` e `caption` (schema + codegen Python/TS), wiring nel worker (JOB_FUNCS, con caricamento modello lazy → job fallisce pulito se manca l'extra), pulsante **VLM** nella pipeline e **Caption AI** + download nell'export card. Ora l'intera pipeline è cliccabile dal browser. +1 test API (`pytest` 66 verdi). Manca solo: scaricare i modelli e validarne la qualità sulla macchina GPU |
| 2026-07-25 | Montaggio più vivo + audio: regola di **varietà** (`max_hold_ms` per profilo) — se una cam resta oltre la soglia si stacca sulla migliore alternativa, così anche YouTube ha tagli (prima poteva restare a inquadratura unica). Export: `-ar 48000` (loudnorm riemetteva a 96 kHz). Verificato sul demo reale: YouTube 7 stacchi, TikTok 17, audio 48 kHz. Nota aperta: l'audio usa la traccia della cam ref; selezione "traccia migliore" richiede una metrica di qualità audio (da fare). +1 test, 2 aggiornati (`pytest` 67 verdi) |
