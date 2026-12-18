#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
host=${1:?Kullanım: bash yayinla.sh kullanici@sunucu}
if [[ $(git branch --show-current) != main || -n $(git status --porcelain) ]]; then
  echo "main dalına geç ve bekleyen değişiklikleri kontrol edip commit et."
  exit 1
fi
sha=$(git rev-parse HEAD)
bash kontrol.sh
[[ $(git rev-parse HEAD) == "$sha" && -z $(git status --porcelain) ]] || {
  echo "Test sırasında proje değişti. Yeniden dene."
  exit 1
}
git push origin "$sha:refs/heads/main"
ssh -- "$host" "bash -se -- $sha" <<'REMOTE'
set -uo pipefail
cd "$HOME/hasan-basri-bot"
exec 9>"$HOME/.hasan-basri-deploy.lock"
flock -n 9 || { echo "Başka bir dağıtım sürüyor."; exit 1; }
[[ -f .env && $(git branch --show-current) == main && -z $(git status --porcelain) ]] || {
  echo "VPS üzerinde .env dosyasını, main dalını ve git status çıktısını kontrol et."
  exit 1
}
git fetch origin main
[[ $(git rev-parse FETCH_HEAD) == "$1" ]] || { echo "GitHub main değişti."; exit 1; }
git merge --ff-only "$1"
[[ $(git rev-parse HEAD) == "$1" ]]
docker compose up -d --build --wait
docker compose ps
docker compose logs --tail 15 bot
REMOTE
