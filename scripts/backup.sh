#!/usr/bin/env bash
set -euo pipefail

BACKUP_DIR="data/backup"
mkdir -p "$BACKUP_DIR"

TS=$(date +%F)
sqlite3 data/autotube.db ".backup '$BACKUP_DIR/autotube-$TS.db'"

# Keep only 14 backups
ls -t "$BACKUP_DIR"/*.db 2>/dev/null | tail -n +15 | xargs -r rm

echo "Backup created: $BACKUP_DIR/autotube-$TS.db"