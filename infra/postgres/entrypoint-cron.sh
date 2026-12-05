#!/usr/bin/env bash
set -euo pipefail

# Configura cron diario para respaldos dentro del contenedor postgres (sin 5.º contenedor).
if [ "${BACKUP_CRON_ENABLED:-true}" = "true" ] && [ -x /infra/backup/backup.sh ]; then
  mkdir -p "${BACKUP_DIR:-/backups}"
  cat > /etc/default/crm-backup <<EOF
POSTGRES_HOST=127.0.0.1
POSTGRES_PORT=5432
POSTGRES_DB=${POSTGRES_DB:-crm_comunicacion}
POSTGRES_USER=${POSTGRES_USER:-crm_user}
POSTGRES_PASSWORD=${POSTGRES_PASSWORD:-}
BACKUP_DIR=${BACKUP_DIR:-/backups}
MEDIA_DIR=${MEDIA_DIR:-/media_data}
BACKUP_INCLUDE_MEDIA=${BACKUP_INCLUDE_MEDIA:-true}
BACKUP_RETENTION_DAYS=${BACKUP_RETENTION_DAYS:-14}
BACKUP_KEEP_MIN=${BACKUP_KEEP_MIN:-7}
BACKUP_OFFSITE_CMD=${BACKUP_OFFSITE_CMD:-}
EOF
  chmod 600 /etc/default/crm-backup

  CRON_SCHEDULE="${BACKUP_CRON_SCHEDULE:-0 2 * * *}"
  cat > /etc/cron.d/crm-backup <<EOF
SHELL=/bin/bash
PATH=/usr/local/sbin:/usr/local/bin:/sbin:/bin:/usr/sbin:/usr/bin
${CRON_SCHEDULE} root /infra/backup/backup.sh >> ${BACKUP_DIR:-/backups}/cron.log 2>&1
EOF
  chmod 0644 /etc/cron.d/crm-backup
  cron
fi

exec docker-entrypoint.sh "$@"
