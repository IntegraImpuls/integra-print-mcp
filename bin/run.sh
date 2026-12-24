#!/bin/sh
# File transport by default. Physical printing stays off until STUDIO_TRANSPORT=cups.
cd "$(dirname "$0")/.." || exit 1
export STUDIO_HOST="${STUDIO_HOST:-127.0.0.1}"
export STUDIO_PORT="${STUDIO_PORT:-8088}"
export STUDIO_TRANSPORT="${STUDIO_TRANSPORT:-file}"
exec python3 -m studio.web
