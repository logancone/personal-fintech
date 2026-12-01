#!/usr/bin/env bash
# Nightly SQLite backup for the Docker deployment. Keeps the newest 14 copies.
# Needs the sqlite3 CLI on the host: sudo apt install sqlite3
#
# Example cron line (crontab -e), runs at 03:30 every night:
#   30 3 * * * /home/<you>/personal-fintech/scripts/backup.sh >> /home/<you>/personal-fintech/data/backups/backup.log 2>&1
set -euo pipefail

cd "$(dirname "$0")/.."
mkdir -p data/backups
chmod 700 data/backups

# .backup takes a consistent snapshot even while the app is writing.
sqlite3 data/app_database.db ".backup data/backups/app_$(date +%F).db"
chmod 600 "data/backups/app_$(date +%F).db"

# Keep the newest 14 backups, delete older ones.
ls -1t data/backups/app_*.db | tail -n +15 | xargs -r rm --
