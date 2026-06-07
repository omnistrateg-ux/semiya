#!/usr/bin/env bash
# Ежедневный бэкап SQLite (ставится в cron деплой-скриптом). Хранит 14 копий.
set -euo pipefail
DATA_DIR=/opt/semiya/data
BACKUP_DIR=/opt/semiya/backups
mkdir -p "$BACKUP_DIR"
STAMP=$(date +%Y%m%d_%H%M%S)
sqlite3 "$DATA_DIR/family_cell.db" ".backup '$BACKUP_DIR/family_cell_$STAMP.db'"
ls -1t "$BACKUP_DIR"/family_cell_*.db | tail -n +15 | xargs -r rm -f
