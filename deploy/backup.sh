#!/bin/sh
# Ежедневный бэкап Postgres: pg_dump в сжатый файл, хранятся последние 7 дней.
# Запуск по cron от root, например: 0 4 * * * /opt/vpn/deploy/backup.sh
set -eu

BACKUP_DIR="${BACKUP_DIR:-/opt/vpn-backups}"
KEEP_DAYS="${KEEP_DAYS:-7}"
STAMP="$(date +%Y%m%d-%H%M%S)"
TARGET="$BACKUP_DIR/db-$STAMP.sql.gz"

umask 077
mkdir -p "$BACKUP_DIR"

# Пишем во временный файл и переименовываем только после успеха, чтобы не оставлять битых дампов.
docker exec vpn-db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB"' | gzip > "$TARGET.tmp"

if [ ! -s "$TARGET.tmp" ]; then
    rm -f "$TARGET.tmp"
    echo "backup failed: empty dump" >&2
    exit 1
fi

mv "$TARGET.tmp" "$TARGET"
find "$BACKUP_DIR" -name 'db-*.sql.gz' -mtime "+$KEEP_DAYS" -delete
echo "backup ok: $TARGET ($(du -h "$TARGET" | cut -f1))"
