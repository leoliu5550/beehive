#!/bin/bash
set -e

python manage.py wait_for_db
# Wait for migrations
python manage.py wait_for_migrations

# Without --concurrency, Celery starts one process per CPU core
if ! [[ "${WORKER_CONCURRENCY:=2}" =~ ^[1-9][0-9]*$ ]]; then
  echo "WORKER_CONCURRENCY must be a whole number above 0, not \"$WORKER_CONCURRENCY\". Using 2." >&2
  WORKER_CONCURRENCY=2
fi
# Run the processes
celery -A beehive worker --concurrency="$WORKER_CONCURRENCY" -l info