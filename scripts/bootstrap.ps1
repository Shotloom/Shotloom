# Shotloom - avvio one-shot con Docker (Windows PowerShell).
# Guida completa: docs/install.md
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")  # radice repo

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
  Write-Error "Docker non trovato. Installa Docker Desktop: https://docs.docker.com/get-docker/"
  exit 1
}

# in locale single-user: entra senza copiare il token dai log (#26). Metti a 0 per il gate manuale.
if (-not $env:SHOTLOOM_AUTOTOKEN) { $env:SHOTLOOM_AUTOTOKEN = "1" }
$port = if ($env:SHOTLOOM_PORT) { $env:SHOTLOOM_PORT } else { "8765" }

Write-Host "==> build + avvio (docker compose)..."
docker compose -f deploy/compose.yml up -d --build --wait

Write-Host "==> healthcheck"
Invoke-RestMethod "http://127.0.0.1:$port/health" | Out-Null
Write-Host "    ok"

Write-Host ""
Write-Host "Shotloom e' pronto:  http://127.0.0.1:$port"
Write-Host "Modelli VLM/caption (opzionali, una volta sola):"
Write-Host "  docker compose -f deploy/compose.yml run --rm api shotloom models pull --tier baseline"
Write-Host "Stop:  docker compose -f deploy/compose.yml down"
