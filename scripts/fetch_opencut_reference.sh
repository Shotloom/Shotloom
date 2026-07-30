#!/usr/bin/env bash
# Clona OpenCut classic (MIT) come riferimento locale — gitignored.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DEST="$ROOT/third_party/opencut-classic"
URL="${OPENCUT_CLASSIC_URL:-https://github.com/OpenCut-app/opencut-classic.git}"
mkdir -p "$ROOT/third_party"
if [[ -d "$DEST/.git" ]]; then
  git -C "$DEST" fetch --depth 1 origin main
  git -C "$DEST" checkout -f FETCH_HEAD
  echo "Updated $DEST"
else
  rm -rf "$DEST"
  git clone --depth 1 "$URL" "$DEST"
  echo "Cloned $DEST"
fi
echo "Vedi docs/decisions/0006-opencut-first-editor.md e docs/editor-tools.md"
