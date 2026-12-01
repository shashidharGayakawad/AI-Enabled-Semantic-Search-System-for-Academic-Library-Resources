#!/bin/sh
# Start-up sequence for the API container: migrate, ensure the admin exists, optionally load demo data, serve.
set -e

echo "Applying database migrations..."
alembic upgrade head

echo "Ensuring the admin account exists..."
python -m backend.scripts.seed_admin

if [ "${SEED_DEMO_DATA:-0}" = "1" ]; then
    echo "Loading demo library (idempotent)..."
    # Demo data is a convenience: if it fails, say so loudly but still start the API.
    python -m backend.scripts.seed_data || echo "WARNING: demo data could not be loaded (see error above); continuing without it"
fi

echo "Starting API on :8000"
exec uvicorn backend.main:app --host 0.0.0.0 --port 8000
