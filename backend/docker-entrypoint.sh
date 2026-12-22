#!/bin/sh
set -e

cd /app/backend

echo "Running Alembic migrations..."
alembic upgrade head

echo "Seeding initial demo data (idempotent)..."
python scripts/seed.py

echo "Starting FastAPI server on 0.0.0.0:${BACKEND_PORT:-8000}..."
exec uvicorn app.main:app --host 0.0.0.0 --port "${BACKEND_PORT:-8000}"
