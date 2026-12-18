#!/bin/bash
set -eu
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
if ! command -v uv >/dev/null; then
  echo "Önce uv kurun. Homebrew kullanıyorsanız: brew install uv"
  exit 1
fi
if [ ! -f .env ]; then
  (umask 077; cp .env.example .env)
  echo ".env dosyasına DISCORD_TOKEN ve GUILD_IDS girip yeniden çalıştırın."
  exit 1
fi
export UV_PROJECT_ENVIRONMENT=.runtime UV_PYTHON_INSTALL_DIR="$PWD/.python" UV_CACHE_DIR="$PWD/.uv-cache"
exec uv run --locked --python 3.13 python main.py
