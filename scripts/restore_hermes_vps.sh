#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 1 ]]; then
  echo "Uso: $0 /ruta/hermes-backup.zip"
  exit 1
fi

BACKUP_ZIP="$1"
if [[ ! -f "$BACKUP_ZIP" ]]; then
  echo "No existe: $BACKUP_ZIP"
  exit 1
fi

mkdir -p "$HOME/.hermes"
unzip -o "$BACKUP_ZIP" -d "$HOME/.hermes/"

echo "Restaurado en $HOME/.hermes"
hermes status || true
