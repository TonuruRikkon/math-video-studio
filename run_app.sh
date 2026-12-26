#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export HF_HUB_OFFLINE="${HF_HUB_OFFLINE:-1}"
export MVS_PORT="${MVS_PORT:-7860}"
export MVS_OPEN_BROWSER="${MVS_OPEN_BROWSER:-1}"
exec "$ROOT/.venv/bin/python" -m studio.app
