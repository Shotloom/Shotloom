# Modelli e risorse (Fase 8)

Shotloom gira **100% locale, RAM-first** (ADR 0002): tutto quantizzato, la GPU è
accelerazione **opzionale**, mai un requisito. La pipeline è **sequenziale** (un
modello alla volta), quindi il picco di memoria è dettato dal **modello più grande**,
non dalla somma.

## Cosa usa ogni stage

| Stage | Modello / algoritmo | Runtime | Dipendenza |
|-------|---------------------|---------|------------|
| `analyze_sync` | cross-correlazione FFT | NumPy | inclusa |
| `analyze_asr` | faster-whisper `large-v3` int8 | CTranslate2 | inclusa (`faster-whisper`) |
| `analyze_scores` | sharpness/exposure/motion + Silero-VAD | NumPy + ONNX | inclusa |
| `analyze_vlm` | **Qwen2.5-VL 7B GGUF Q4** (solo sui bucket incerti) | llama.cpp | **opzionale** `analysis[vlm]` |
| `caption` | **Qwen2.5 7–14B GGUF Q4** | llama.cpp | **opzionale** `edit[llm]` |

I due modelli "grossi" (VLM, caption LLM) sono **opt-in**: non installati di default
né in CI. Il codice li importa in modo lazy e i test girano con modelli finti.

## Come abilitarli (sulla macchina con risorse)

```bash
# libreria (una sola, serve a entrambi)
uv sync --extra vlm --extra llm          # oppure: pip install 'shotloom-analysis[vlm]' 'shotloom-edit[llm]'
# GPU NVIDIA: compilare llama.cpp con CUDA
CMAKE_ARGS="-DGGML_CUDA=on" pip install --force-reinstall --no-cache-dir llama-cpp-python
```

## Scaricare i modelli (Docker o nativo, una volta)

L'immagine Docker **non** contiene i pesi (resterebbe enorme e la CI la ricostruirebbe
a ogni push). I modelli vivono nel **volume** `models:` montato e si scaricano una volta:

```bash
shotloom models list                       # cosa c'è nel manifest
shotloom models pull --tier baseline       # caption Q3_K_M single-file + VLM 7B Q4 (macchina ~32 GB)
shotloom models pull --tier quality        # caption 72B Q4 (2 shard, 128 GB RAM / GPU grossa)
# in Docker:
#   docker compose exec api uv run --no-sync --package shotloom-cli shotloom models pull --tier baseline
```

`pull` scarica nel `SHOTLOOM_MODELS_DIR` (volume `/models` in Docker), verifica lo
sha256, riprende i download interrotti e salta i file già presenti e validi. Whisper
(ASR) si scarica da solo al primo uso: non è nel `pull`.

> **Tier** (in `services/cli/src/shotloom_cli/models.manifest.json`): `baseline` = caption
> **Qwen2.5-7B Q3_K_M** (un solo file; il Q4 ufficiale è spezzato in 2 shard su HF) + VLM 7B Q4;
> `quality` = caption 72B Q4 (2 shard). Il VLM resta 7B anche in `quality`.
> Gli `sha256` sono `null`: vengono fissati al primo download — riempili e committa per
> un pinning forte, e verifica repo/file su Hugging Face prima della produzione.

Variabili d'ambiente (impostate in automatico da `pull`; utili se punti a file tuoi):

| Variabile | Cosa |
|-----------|------|
| `SHOTLOOM_MODELS_DIR` | cartella dei modelli (default `~/.shotloom/models`, `/models` in Docker) |
| `SHOTLOOM_CAPTION_MODEL` | path al GGUF del caption LLM (Qwen2.5) |
| `SHOTLOOM_VLM_MODEL` | path al GGUF del VLM (Qwen2.5-VL) |
| `SHOTLOOM_VLM_CLIP` | path al `mmproj`/clip GGUF del VLM |
| `SHOTLOOM_DEVICE` | `cuda` o `cpu` per l'ASR (default: auto-detect) |

CLI di analisi/caption (sulla macchina con i modelli):

```bash
shotloom analysis vlm  <progetto> [--margin 0.15] [--max-candidates 60]
shotloom edit caption  <progetto> [--platforms youtube,tiktok] [--language it]
```

## Risorse consigliate per la macchina di test

Memoria stimata per modello (Q4/int8):

| Modello | RAM (CPU) | VRAM (GPU) | File su disco |
|---------|-----------|------------|---------------|
| Whisper large-v3 int8 | ~3–4 GB | ~2–3 GB | ~1.5 GB |
| Silero-VAD | < 0.5 GB | — | ~10 MB |
| Qwen2.5-VL 7B Q4 (VLM, `baseline`+`quality`) | ~6–8 GB | ~6–8 GB | ~5 GB + mmproj ~1 GB |
| Qwen2.5 7B Q3 (caption `baseline`) | ~4–5 GB | ~4–5 GB | ~3.8 GB |
| **Qwen2.5 72B Q4 (caption `quality`)** ⭐ | ~45–50 GB | ~45–50 GB | ~47 GB (2 shard) |
| Qwen2.5 14B Q4 (caption, opz.) | ~9–10 GB | ~9–10 GB | ~9 GB |

### Opzione A — solo CPU (economica, lenta) ✅ funziona

- **8+ core, 32 GB RAM, NVMe.** Nessuna GPU.
- Va bene per **sviluppo e validazione funzionale**: tutto gira, ma il VLM sui candidati
  e il caption LLM sono lenti (minuti). ASR ~6× realtime (NFR3).

### Opzione B — GPU (consigliata per testare davvero) ⭐

- **1 GPU NVIDIA con 16–24 GB VRAM**, 16–32 GB RAM di sistema, NVMe, ~30 GB disco per i modelli.
- **16 GB VRAM** (es. T4, RTX 4060 Ti 16GB, RTX 4070) → basta per i 7B Q4 + Whisper, girando in sequenza.
- **24 GB VRAM** (es. RTX 4090, A10G, L4, RTX 3090) → margine comodo, permette anche il caption **14B** e batch più grossi. **Sweet spot per una macchina in affitto.**
- Su cloud: istanze tipo `A10G`/`L4`/`RTX 4090` da ~24 GB VRAM sono l'ideale; `T4` 16 GB è il minimo utile.

> Poiché i modelli girano uno alla volta, **non serve sommare** le VRAM: 16 GB coprono
> l'intera pipeline v1 con modelli 7B Q4. I 24 GB servono solo per headroom / modello caption 14B.
