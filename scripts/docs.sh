#!/usr/bin/env bash
# See the documentation in the browser while it is written: each change that is saved appears at once.
#
#   scripts/docs.sh          in http://127.0.0.1:8000
#   scripts/docs.sh 8001     in another port
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
exec uv run --only-group docs zensical serve --dev-addr "127.0.0.1:${1:-8000}"
