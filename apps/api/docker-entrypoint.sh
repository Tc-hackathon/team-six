#!/bin/sh
set -eu

if [ "${RUN_MIGRATIONS_ON_START:-false}" = "true" ]; then
  echo "[doxa-api] Exécution des migrations Alembic..."
  alembic upgrade head
fi

PORT_VALUE="${PORT:-8000}"
WORKERS_VALUE="${WEB_CONCURRENCY:-2}"

exec uvicorn recrutement_api.main:app \
  --host 0.0.0.0 \
  --port "$PORT_VALUE" \
  --workers "$WORKERS_VALUE" \
  --proxy-headers \
  --forwarded-allow-ips="*"
