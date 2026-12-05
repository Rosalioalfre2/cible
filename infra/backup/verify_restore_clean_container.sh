#!/usr/bin/env bash
set -euo pipefail

# Prueba de restauración en contenedor limpio (pgvector/pgvector:pg16) + media_data temporal.
# Uso: ./verify_restore_clean_container.sh /ruta/al/db_*.dump [/ruta/al/media_*.tar.gz]

if [ $# -lt 1 ]; then
  echo "Uso: $0 <db_dump_path> [media_tar_gz_path]" >&2
  exit 1
fi

DB_DUMP="$(realpath "$1")"
MEDIA_ARCHIVE="${2:-}"
if [ -n "${MEDIA_ARCHIVE}" ]; then
  MEDIA_ARCHIVE="$(realpath "${MEDIA_ARCHIVE}")"
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TEST_CONTAINER="crm-restore-test-$$"
TEST_DB="crm_restore_verify"
TEST_USER="crm_verify"
TEST_PASS="verify_tmp_password_2026"
TMP_MEDIA_DIR="$(mktemp -d)"

cleanup() {
  docker rm -f "${TEST_CONTAINER}" >/dev/null 2>&1 || true
  rm -rf "${TMP_MEDIA_DIR}"
}
trap cleanup EXIT

echo "1) Levantando contenedor PostgreSQL limpio (${TEST_CONTAINER})..."
docker run -d \
  --name "${TEST_CONTAINER}" \
  -e POSTGRES_DB="${TEST_DB}" \
  -e POSTGRES_USER="${TEST_USER}" \
  -e POSTGRES_PASSWORD="${TEST_PASS}" \
  -v "${SCRIPT_DIR}:/infra/backup:ro" \
  -v "$(dirname "${DB_DUMP}"):/backups:ro" \
  -v "${TMP_MEDIA_DIR}:/restore_media" \
  pgvector/pgvector:pg16 >/dev/null

echo "2) Esperando disponibilidad de PostgreSQL..."
for _ in $(seq 1 30); do
  if docker exec "${TEST_CONTAINER}" pg_isready -U "${TEST_USER}" -d "${TEST_DB}" >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

if ! docker exec "${TEST_CONTAINER}" pg_isready -U "${TEST_USER}" -d "${TEST_DB}" >/dev/null 2>&1; then
  echo "ERROR: El contenedor limpio no respondió a tiempo." >&2
  exit 1
fi

RESTORE_ARGS=(
  --db-dump "/backups/$(basename "${DB_DUMP}")"
  --host 127.0.0.1
  --port 5432
  --db "${TEST_DB}"
  --user "${TEST_USER}"
  --media-dir /restore_media
  --yes
)

if [ -n "${MEDIA_ARCHIVE}" ]; then
  RESTORE_ARGS+=(--media-archive "/backups/$(basename "${MEDIA_ARCHIVE}")")
fi

echo "3) Ejecutando restore.sh dentro del contenedor limpio..."
docker exec -e PGPASSWORD="${TEST_PASS}" "${TEST_CONTAINER}" /infra/backup/restore.sh "${RESTORE_ARGS[@]}"

echo "4) Validación de restauración en contenedor limpio completada."
