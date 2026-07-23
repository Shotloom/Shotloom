# ADR 0003 — UI web-first (niente Tauri/Electron in v1)

## Stato

Accettato (2026-07-23)

## Contesto

La v1 deve essere cross-platform da subito con attrito minimo. Tauri richiede toolchain Rust e WebView diversi per OS (WebView2 / WebKit / WebKitGTK) con comportamenti da verificare; Electron li uniforma ma richiede packaging per-OS. Il browser offre già playback H.264, seeking via range request e WebSocket senza dipendenze native.

## Decisione

- `apps/web`: React + TS + Vite, servita come build statica da `services/api` su `127.0.0.1:<porta random>`.
- L’utente apre il browser; nessuna app desktop packaged in v1.
- **Electron** come wrapper opzionale post-v1 attorno alla stessa web app, senza riscrittura.

## Conseguenze

- Niente toolchain Rust; niente spike WebView; stessa UI sui tre OS.
- UX “app-like” rimandata (niente icona/installer fino a Electron).
- Sicurezza localhost obbligatoria: token di sessione + bind `127.0.0.1` (NFR5).
