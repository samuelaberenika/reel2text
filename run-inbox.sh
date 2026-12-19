#!/bin/bash
# Run the reel2text Instagram inbox.
#
#   ./run-inbox.sh              live
#   ./run-inbox.sh --dry-run    print replies instead of sending (no token needed)
#
# Credentials come from /opt/data/.env.instagram (chmod 600). Nothing is
# hardcoded here, so this file is safe to show anyone.
set -euo pipefail

ENV_FILE="${IG_ENV:-/opt/data/.env.instagram}"
PY=/opt/data/venvs/asr/bin/python
SRC=/opt/data/projects/reel2text/src
OUT="${REEL2TEXT_OUT:-/opt/data/transcripts}"
PORT="${IG_PORT:-8089}"

[ -f "$ENV_FILE" ] || { echo "missing $ENV_FILE" >&2; exit 1; }

# Load the credentials without echoing them.
set -a
# shellcheck disable=SC1090
. "$ENV_FILE"
set +a

export PATH="/opt/data/home/.local/bin:$PATH"
export PYTHONPATH="$SRC"

exec "$PY" -m reel2text.inbox --port "$PORT" --out "$OUT" "$@"
