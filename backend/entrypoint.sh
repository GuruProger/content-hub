#!/bin/sh
set -eu

cd /app/content-hub

echo "Applying database migrations..."
python scripts/migrate.py

echo "Starting uvicorn on port 8000..."
exec uvicorn main:app --host 0.0.0.0 --port 8000
