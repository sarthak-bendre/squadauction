#!/bin/sh
set -e
# Apply migrations and load the fictional catalogue (idempotent), then serve.
alembic upgrade head
if [ "${SEED_DEMO_USERS:-false}" = "true" ]; then
  python -m app.seed --demo-users
else
  python -m app.seed
fi
# One worker: the deadline worker and socket registry live in this process.
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1 \
  --ws-max-size 65536 --proxy-headers --forwarded-allow-ips='*'
