#!/usr/bin/env bash
# Shotloom - avvio one-shot con Docker (Linux / macOS / WSL).
# Guida completa: docs/install.md
set -euo pipefail
cd "$(dirname "$0")/.."  # radice repo

if ! command -v docker >/dev/null 2>&1; then
  echo "ERRORE: Docker non trovato. Installa Docker Desktop: https://docs.docker.com/get-docker/" >&2
  exit 1
fi

# in locale single-user: entra senza copiare il token dai log (#26). Metti a 0 per il gate manuale.
export SHOTLOOM_AUTOTOKEN="${SHOTLOOM_AUTOTOKEN:-1}"
PORT="${SHOTLOOM_PORT:-8765}"

echo "==> build + avvio (docker compose)..."
docker compose -f deploy/compose.yml up -d --build --wait

echo "==> healthcheck"
curl -fsS "http://127.0.0.1:${PORT}/health" >/dev/null && echo "    ok"

cat <<MSG

Shotloom e' pronto:  http://127.0.0.1:${PORT}

Modelli VLM/caption (opzionali, una volta sola):
  docker compose -f deploy/compose.yml run --rm api shotloom models pull --tier baseline

Stop:  docker compose -f deploy/compose.yml down
MSG
