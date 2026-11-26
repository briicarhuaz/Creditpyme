#!/bin/sh
# Se ejecuta una sola vez, al crear el volumen: crea la base de pruebas de integración.
set -eu

if [ -n "${POSTGRES_TEST_DB:-}" ] && [ "${POSTGRES_TEST_DB}" != "${POSTGRES_DB}" ]; then
  psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
    -v base="$POSTGRES_TEST_DB" -v propietario="$POSTGRES_USER" <<'SQL'
SELECT format('CREATE DATABASE %I OWNER %I', :'base', :'propietario')
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = :'base')
\gexec
SQL
fi
