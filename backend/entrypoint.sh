#!/bin/sh
set -eu

cd /app/content-hub

echo "Applying database migrations..."
alembic upgrade head

echo "Starting uvicorn on port ${BACKEND_PORT:-8000}..."
exec uvicorn main:app --host 0.0.0.0 --port "${BACKEND_PORT:-8000}"
