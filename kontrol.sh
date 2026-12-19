#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export UV_PROJECT_ENVIRONMENT=.runtime UV_PYTHON_INSTALL_DIR="$PWD/.python" UV_CACHE_DIR="$PWD/.uv-cache"
# Yerel ortamı kilit dosyasıyla eşitle. İlk hatada sonraki adımlar durur.
uv sync --locked
if [[ -e .git ]]; then .runtime/bin/python tools/check_private_files.py; fi
.runtime/bin/ruff check .
.runtime/bin/ruff format --check .
.runtime/bin/python -m pytest -q
