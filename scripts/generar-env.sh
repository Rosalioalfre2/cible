#!/usr/bin/env sh
# Crea .env a partir de .env.example con secretos aleatorios. No sobrescribe un .env existente.
set -eu
cd "$(dirname "$0")/.."

if [ -f .env ]; then
  echo ".env ya existe: no se modifica." >&2
  exit 1
fi
command -v openssl >/dev/null 2>&1 || { echo "Se necesita openssl." >&2; exit 1; }

secret() { openssl rand -hex "$1"; }

sed \
  -e "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=$(secret 16)|" \
  -e "s|^DJANGO_SECRET_KEY=.*|DJANGO_SECRET_KEY=$(secret 40)|" \
  -e "s|^FIELD_ENCRYPTION_KEY=.*|FIELD_ENCRYPTION_KEY=$(secret 32)|" \
  -e "s|^EVOLUTION_API_KEY=.*|EVOLUTION_API_KEY=$(secret 24)|" \
  .env.example > .env
chmod 600 .env
echo ".env creado con secretos aleatorios. Guárdalo: FIELD_ENCRYPTION_KEY cifra las credenciales guardadas."
