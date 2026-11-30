#!/usr/bin/env bash
set -eu

alembic upgrade head

uvicorn prices.api:create_app --factory --host 0.0.0.0 --port 8000 &
api_pid=$!
python -m prices.worker &
worker_pid=$!

stop_children() {
  kill -TERM "$api_pid" "$worker_pid" 2>/dev/null || true
  wait "$api_pid" "$worker_pid" 2>/dev/null || true
}
trap 'stop_children; exit 0' TERM INT
status=0
wait -n "$api_pid" "$worker_pid" || status=$?
stop_children
if [ "$status" -eq 0 ]; then
  status=1
fi
exit "$status"
