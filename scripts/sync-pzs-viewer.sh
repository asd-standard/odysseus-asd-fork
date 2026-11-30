#!/usr/bin/env bash
# Rebuild PzsWebVisualizer and copy its static bundle into Odysseus.
#
# Usage:
#   scripts/sync-pzs-viewer.sh
#   PZS_WEB_VISUALIZER=/path/to/PzsWebVisualizer scripts/sync-pzs-viewer.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SRC="${PZS_WEB_VISUALIZER:-$ROOT/../PzsWebVisualizer}"

if [ ! -d "$SRC" ]; then
  echo "error: PzsWebVisualizer checkout not found at $SRC" >&2
  echo "set PZS_WEB_VISUALIZER to the correct path" >&2
  exit 1
fi

echo "building PzsWebVisualizer in $SRC"
(
  cd "$SRC"
  npm ci
  npm run build
)

DEST="$ROOT/static/pzs-viewer"
rm -rf "$DEST"
mkdir -p "$DEST"
cp -r "$SRC/dist/." "$DEST/"
# Source maps are not needed in the deployed bundle.
find "$DEST" -name '*.map' -delete

echo "synced PzsWebVisualizer bundle to $DEST"
