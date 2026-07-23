# ADR 0004 — Packaging e licenza FFmpeg

## Stato

Accettato (2026-07-23)

## Contesto

Docker (ADR 0002) è il runtime di sviluppo, non una modalità di distribuzione sensata per i creator. FFmpeg in build GPL (libx264) impone obblighi di notice e disponibilità dei sorgenti. La licenza del repo (Q4) è ancora aperta.

## Decisione

- **v1:** distribuzione = repo + `docker compose up` (utente tecnico).
- **Post-v1:** installer one-click = Electron (ADR 0003) + backend Python frozen (es. PyInstaller) + FFmpeg bundled.
- FFmpeg: build ufficiale dentro l’immagine Docker; notice GPL e riferimenti ai sorgenti in `docs/licensing/` (da creare in Fase 9).
- Q4 (licenza repo) va chiusa **prima della prima release pubblica**, tenendo conto dei vincoli GPL/x264.

## Conseguenze

- Nessun lavoro di packaging oltre a Docker in v1.
- La scelta della licenza applicativa ha un vincolo esterno documentato, non più implicito.
