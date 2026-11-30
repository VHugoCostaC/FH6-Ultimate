#!/usr/bin/env bash
# Development on Linux/macOS: API (reload) + Vite dev server.
set -euo pipefail
cd "$(dirname "$0")/.."
uv run fh6 serve --reload & API=$!
trap 'kill $API' EXIT
(cd web && npm run dev)
