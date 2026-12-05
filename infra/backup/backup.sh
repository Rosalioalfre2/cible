#!/usr/bin/env bash
set -euo pipefail

# Respaldo diario de PostgreSQL (pgvector + evolution + procrastinate) y volumen media_data.
# Diseñado para ejecutarse vía cron dentro del contenedor postgres o manualmente.

if [ -f /etc/default/crm-backup ]; then
  # shellcheck disable=SC1091
  source /etc/default/crm-backup
fi

POSTGRES_HOST="${POSTGRES_HOST:-127.0.0.1}"
POSTGRES_PORT="${POSTGRES_PORT:-5432}"
POSTGRES_DB="${POSTGRES_DB:-crm_comunicacion}"
POSTGRES_USER="${POSTGRES_USER:-crm_user}"
export PGPASSWORD="${PGPASSWORD:-${POSTGRES_PASSWORD:-}}"

BACKUP_DIR="${BACKUP_DIR:-/backups}"
MEDIA_DIR="${MEDIA_DIR:-/media_data}"
BACKUP_INCLUDE_MEDIA="${BACKUP_INCLUDE_MEDIA:-true}"
BACKUP_RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-14}"
BACKUP_KEEP_MIN="${BACKUP_KEEP_MIN:-7}"
BACKUP_OFFSITE_CMD="${BACKUP_OFFSITE_CMD:-}"

TIMESTAMP="$(date -u +%Y%m%d_%H%M%S)"
ISO_NOW="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
LOCK_DIR="${BACKUP_DIR}/.backup.lock"

mkdir -p "${BACKUP_DIR}"

if ! mkdir "${LOCK_DIR}" 2>/dev/null; then
  echo "[${ISO_NOW}] ERROR: Ya existe un respaldo en ejecución (${LOCK_DIR})." >&2
  exit 1
fi
trap 'rmdir "${LOCK_DIR}" 2>/dev/null || true' EXIT

DB_FILE="db_${POSTGRES_DB}_${TIMESTAMP}.dump"
DB_PATH="${BACKUP_DIR}/${DB_FILE}"
DB_TMP="${DB_PATH}.tmp"

MEDIA_FILE=""
MEDIA_SIZE=0
MEDIA_SHA256=""

echo "[${ISO_NOW}] Iniciando respaldo de PostgreSQL '${POSTGRES_DB}' en ${POSTGRES_HOST}:${POSTGRES_PORT}..."

pg_dump \
  --host="${POSTGRES_HOST}" \
  --port="${POSTGRES_PORT}" \
  --username="${POSTGRES_USER}" \
  --dbname="${POSTGRES_DB}" \
  --format=custom \
  --compress=6 \
  --no-owner \
  --no-privileges \
  --file="${DB_TMP}"

# Verificar integridad estructural del archivo .dump antes de publicarlo
pg_restore --list "${DB_TMP}" >/dev/null
mv "${DB_TMP}" "${DB_PATH}"

DB_SIZE="$(stat -c%s "${DB_PATH}")"
DB_SHA256="$(sha256sum "${DB_PATH}" | awk '{print $1}')"
echo "${DB_SHA256}  ${DB_FILE}" > "${DB_PATH}.sha256"

if [ "${BACKUP_INCLUDE_MEDIA}" = "true" ] && [ -d "${MEDIA_DIR}" ]; then
  MEDIA_FILE="media_${TIMESTAMP}.tar.gz"
  MEDIA_PATH="${BACKUP_DIR}/${MEDIA_FILE}"
  MEDIA_TMP="${MEDIA_PATH}.tmp"
  tar -C "${MEDIA_DIR}" -czf "${MEDIA_TMP}" .
  gzip -t "${MEDIA_TMP}"
  mv "${MEDIA_TMP}" "${MEDIA_PATH}"
  MEDIA_SIZE="$(stat -c%s "${MEDIA_PATH}")"
  MEDIA_SHA256="$(sha256sum "${MEDIA_PATH}" | awk '{print $1}')"
  echo "${MEDIA_SHA256}  ${MEDIA_FILE}" > "${MEDIA_PATH}.sha256"
fi

PG_VERSION="$(psql --host="${POSTGRES_HOST}" --port="${POSTGRES_PORT}" --username="${POSTGRES_USER}" --dbname="${POSTGRES_DB}" -tAc "SHOW server_version;" 2>/dev/null || echo "16")"

MANIFEST_FILE="manifest_${TIMESTAMP}.json"
MANIFEST_PATH="${BACKUP_DIR}/${MANIFEST_FILE}"
cat > "${MANIFEST_PATH}" <<EOF
{
  "timestamp": "${ISO_NOW}",
  "id": "${TIMESTAMP}",
  "status": "ok",
  "database": "${POSTGRES_DB}",
  "pg_version": "${PG_VERSION}",
  "db_file": "${DB_FILE}",
  "db_size_bytes": ${DB_SIZE},
  "db_sha256": "${DB_SHA256}",
  "media_file": "${MEDIA_FILE}",
  "media_size_bytes": ${MEDIA_SIZE},
  "media_sha256": "${MEDIA_SHA256}",
  "retention_days": ${BACKUP_RETENTION_DAYS}
}
EOF

echo "[${ISO_NOW}] Respaldo completado: ${DB_FILE} (${DB_SIZE} bytes), media: ${MEDIA_FILE:-omitido} (${MEDIA_SIZE} bytes)."

# Rotación segura: conserva al menos BACKUP_KEEP_MIN manifiestos más recientes
mapfile -t ALL_MANIFESTS < <(ls -1t "${BACKUP_DIR}"/manifest_*.json 2>/dev/null || true)
TOTAL_COUNT="${#ALL_MANIFESTS[@]}"

if [ "${TOTAL_COUNT}" -gt "${BACKUP_KEEP_MIN}" ]; then
  CUTOFF_EPOCH=$(( $(date -u +%s) - BACKUP_RETENTION_DAYS * 86400 ))
  IDX=0
  for MF in "${ALL_MANIFESTS[@]}"; do
    IDX=$((IDX + 1))
    if [ "${IDX}" -le "${BACKUP_KEEP_MIN}" ]; then
      continue
    fi
    MTIME="$(stat -c%Y "${MF}")"
    if [ "${MTIME}" -lt "${CUTOFF_EPOCH}" ]; then
      BASE_TS="$(basename "${MF}" .json | sed 's/^manifest_//')"
      echo "[${ISO_NOW}] Rotando respaldo antiguo (${BASE_TS})..."
      rm -f \
        "${MF}" \
        "${BACKUP_DIR}/db_${POSTGRES_DB}_${BASE_TS}.dump" \
        "${BACKUP_DIR}/db_${POSTGRES_DB}_${BASE_TS}.dump.sha256" \
        "${BACKUP_DIR}/media_${BASE_TS}.tar.gz" \
        "${BACKUP_DIR}/media_${BASE_TS}.tar.gz.sha256"
    fi
  done
fi

# Copia opcional fuera del servidor (rclone / rsync / scp)
if [ -n "${BACKUP_OFFSITE_CMD}" ]; then
  echo "[${ISO_NOW}] Ejecutando copia fuera del servidor..."
  eval "${BACKUP_OFFSITE_CMD}"
fi
