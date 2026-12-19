#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
# --stage testleri ve aktarımı yapar, sudo ile kurulumu VPS kullanıcısına bırakır.
stage_only=0
if [[ ${1:-} == --stage ]]; then
    stage_only=1
    shift
fi
host=${1:-hasan-basri-bot}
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
# Çalışma dizinini değil, test edilen commit içindeki seçili yolları aktar.
git archive "$sha" main.py core cogs database services deploy pyproject.toml uv.lock tests |
    ssh -o StrictHostKeyChecking=yes -- "$host" "bash -ec '
        umask 077
        cd ~/hb-stage
        exec 8<.
        flock -s 8
        mkdir -p $sha
        cd $sha
        tar xf -
        echo $sha > revision
        UV_PROJECT_ENVIRONMENT=../.venv ../tools/bin/uv sync --locked --python 3.13
        ../.venv/bin/python -B -m pytest -q
    '"
if (( stage_only )); then
    printf 'VPS terminalinde çalıştırın\nsudo bash ~/hb-stage/%s/deploy/install.sh\n' "$sha"
    exit 0
fi
ssh -t -o StrictHostKeyChecking=yes -- "$host" "cd ~/hb-stage/$sha && sudo bash deploy/install.sh"
