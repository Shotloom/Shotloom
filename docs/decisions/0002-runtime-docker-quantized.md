# ADR 0002 — Runtime Docker + modelli quantizzati RAM-first

## Stato

Accettato (2026-07-23)

## Contesto

Shotloom deve girare uguale su Windows, Linux e macOS fin dalla v1. Lo stack ML (whisper, VLM, FFmpeg) ha dipendenze native diverse per OS. Vincolo di prodotto: nessuna GPU obbligatoria — i modelli devono stare in RAM / unified memory (Apple Silicon), la GPU discreta è solo accelerazione.

## Decisione

- **Docker Compose** come unico runtime backend di sviluppo/CI sui tre OS (`deploy/`).
- GPU NVIDIA opzionale via overlay `compose.gpu.yml` (Linux / Win-WSL2, NVIDIA Container Toolkit).
- Default modelli **quantizzati**: faster-whisper int8 (CTranslate2), Qwen2.5/Qwen2.5-VL GGUF Q4 via llama.cpp.
- macOS: container CPU-only (Docker non accede alla GPU Apple); runner nativo `uv` opzionale per MLX, documentato ma non default.
- vLLM escluso: Linux-only.

## Conseguenze

- Parità ambiente dev/CI sui tre OS; onboarding = installa Docker + `compose up`.
- Su Mac l’analisi è più lenta (CPU): NFR3 ha target differenziato per piattaforma.
- Docker Desktop richiesto in dev (pesante; licenza a pagamento per aziende sopra certe soglie — gratis per OSS/piccoli team).
- In CI i runner GitHub Windows/macOS non supportano Linux container: lì i test girano sul path nativo `uv`, il che valida anche il fallback fuori Docker.
- La distribuzione agli utenti finali NON passa da Docker: vedi ADR 0004.
