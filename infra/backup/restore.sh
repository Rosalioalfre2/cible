#!/usr/bin/env bash
set -euo pipefail

# Script de restauración de PostgreSQL y archivos media_data.
# Uso:
#   ./restore.sh --db-dump /backups/db_crm_comunicacion_20260101_020000.dump [--media-archive /backups/media_20260101_020000.tar.gz] [--yes]

DB_DUMP=""
MEDIA_ARCHIVE=""
MEDIA_TARGET_DIR="${MEDIA_TARGET_DIR:-/media_data}"
POSTGRES_HOST="${POSTGRES_HOST:-127.0.0.1}"
POSTGRES_PORT="${POSTGRES_PORT:-5432}"
POSTGRES_DB="${POSTGRES_DB:-crm_comunicacion}"
POSTGRES_USER="${POSTGRES_USER:-crm_user}"
export PGPASSWORD="${PGPASSWORD:-${POSTGRES_PASSWORD:-}}"
AUTO_YES="false"
SKIP_CHECKSUM="false"

while [ $# -gt 0 ]; do
  case "$1" in
    --db-dump)
      DB_DUMP="$2"
      shift 2
      ;;
    --media-archive)
      MEDIA_ARCHIVE="$2"
      shift 2
      ;;
    --media-dir)
      MEDIA_TARGET_DIR="$2"
      shift 2
      ;;
    --host)
      POSTGRES_HOST="$2"
      shift 2
      ;;
    --port)
      POSTGRES_PORT="$2"
      shift 2
      ;;
    --db)
      POSTGRES_DB="$2"
      shift 2
      ;;
    --user)
      POSTGRES_USER="$2"
      shift 2
      ;;
    --yes|-y)
      AUTO_YES="true"
      shift
      ;;
    --skip-checksum)
      SKIP_CHECKSUM="true"
      shift
      ;;
    *)
      echo "Argumento desconocido: $1" >&2
      exit 1
      ;;
  esac
done

if [ -z "${DB_DUMP}" ] || [ ! -f "${DB_DUMP}" ]; then
  echo "ERROR: Debes especificar --db-dump apuntando a un archivo .dump existente." >&2
  exit 1
fi

if [ "${SKIP_CHECKSUM}" != "true" ] && [ -f "${DB_DUMP}.sha256" ]; then
  echo "Verificando SHA-256 de ${DB_DUMP}..."
  (cd "$(dirname "${DB_DUMP}")" && sha256sum -c "$(basename "${DB_DUMP}").sha256")
fi

if [ -n "${MEDIA_ARCHIVE}" ]; then
  if [ ! -f "${MEDIA_ARCHIVE}" ]; then
    echo "ERROR: Archivo media no encontrado: ${MEDIA_ARCHIVE}" >&2
    exit 1
  fi
  if [ "${SKIP_CHECKSUM}" != "true" ] && [ -f "${MEDIA_ARCHIVE}.sha256" ]; then
    echo "Verificando SHA-256 de ${MEDIA_ARCHIVE}..."
    (cd "$(dirname "${MEDIA_ARCHIVE}")" && sha256sum -c "$(basename "${MEDIA_ARCHIVE}").sha256")
  fi
fi

echo "Validando listado de objetos del dump..."
pg_restore --list "${DB_DUMP}" >/dev/null

if [ "${AUTO_YES}" != "true" ]; then
  echo "ATENCIÓN: Se restaurará '${DB_DUMP}' sobre la base '${POSTGRES_DB}' en ${POSTGRES_HOST}:${POSTGRES_PORT}."
  read -r -p "¿Continuar? [escribe SI para confirmar]: " CONFIRM
  if [ "${CONFIRM}" != "SI" ]; then
    echo "Restauración cancelada."
    exit 1
  fi
fi

echo "Preparando extensiones y esquemas base..."
psql \
  --host="${POSTGRES_HOST}" \
  --port="${POSTGRES_PORT}" \
  --username="${POSTGRES_USER}" \
  --dbname="${POSTGRES_DB}" \
  -v ON_ERROR_STOP=1 \
  -c "CREATE EXTENSION IF NOT EXISTS vector; CREATE SCHEMA IF NOT EXISTS evolution;"

echo "Restaurando base de datos '${POSTGRES_DB}'..."
pg_restore \
  --host="${POSTGRES_HOST}" \
  --port="${POSTGRES_PORT}" \
  --username="${POSTGRES_USER}" \
  --dbname="${POSTGRES_DB}" \
  --clean \
  --if-exists \
  --no-owner \
  --no-privileges \
  --exit-on-error \
  "${DB_DUMP}"

if [ -n "${MEDIA_ARCHIVE}" ]; then
  echo "Restaurando archivos multimedia en '${MEDIA_TARGET_DIR}'..."
  mkdir -p "${MEDIA_TARGET_DIR}"
  tar -C "${MEDIA_TARGET_DIR}" -xzf "${MEDIA_ARCHIVE}"
fi

echo "Verificación post-restauración:"
psql \
  --host="${POSTGRES_HOST}" \
  --port="${POSTGRES_PORT}" \
  --username="${POSTGRES_USER}" \
  --dbname="${POSTGRES_DB}" \
  -c "SELECT extname, extversion FROM pg_extension WHERE extname = 'vector';" \
  -c "SELECT nspname FROM pg_namespace WHERE nspname IN ('public', 'evolution') ORDER BY nspname;" \
  -c "SELECT count(*) AS tablas_public FROM information_schema.tables WHERE table_schema = 'public';"

echo "Restauración completada exitosamente."
