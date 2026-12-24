#!/bin/sh
# Start or stop the studio on loopback. File transport is the default.
# Physical printing stays off until STUDIO_TRANSPORT=cups is set on purpose.
set -eu
ROOT="$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)"
HOST="${STUDIO_HOST:-127.0.0.1}"
PORT="${STUDIO_PORT:-8088}"
DATA="${STUDIO_DATA:-$ROOT/var}"
PID="$DATA/studio.pid"
mkdir -p "$DATA"
case "${1:-status}" in
  start)
    if [ -f "$PID" ] && kill -0 "$(cat "$PID")" 2>/dev/null; then
      echo "already running"
      exit 0
    fi
    cd "$ROOT"
    STUDIO_HOST="$HOST" STUDIO_PORT="$PORT" STUDIO_DATA="$DATA" \
      STUDIO_TRANSPORT="${STUDIO_TRANSPORT:-file}" \
      nohup python3 -m studio.web >"$DATA/studio.log" 2>&1 &
    echo $! >"$PID"
    ;;
  stop)
    if [ -f "$PID" ]; then
      kill "$(cat "$PID")" 2>/dev/null || true
      rm -f "$PID"
    fi
    ;;
  status)
    curl -fsS --max-time 3 "http://$HOST:$PORT/health" || echo "health: no answer"
    echo
    ;;
  *)
    echo "usage: studio-ctl.sh start|stop|status" >&2
    exit 2
    ;;
esac
