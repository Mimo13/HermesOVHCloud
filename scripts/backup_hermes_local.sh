#!/usr/bin/env bash
set -euo pipefail

OUT_DIR="${1:-/Volumes/Almacen/Desarrollo/ovh-cloud/backups}"
mkdir -p "$OUT_DIR"
TS="$(date +%Y%m%d-%H%M%S)"
OUT_FILE="$OUT_DIR/hermes-backup-$TS.zip"

hermes backup -o "$OUT_FILE"
echo "Backup creado: $OUT_FILE"
