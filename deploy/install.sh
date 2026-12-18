#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
stage=$PWD
app=/opt/hasan-basri-bot
data=/var/lib/hasan-basri-bot
config=/etc/hasan-basri-bot
unit=hasan-basri-bot.service
[[ $EUID == 0 && -n ${SUDO_USER:-} && -f revision ]]
exec 9>/run/hasan-basri-deploy.lock
flock -n 9 || exit 1
sha=$(cat revision)
[[ $sha =~ ^[0-9a-f]{40}$ ]]
previous=$(readlink "$app/current" || true)
if [[ -z $previous ]]; then
    if [[ -e $app/current || -e $app/.env || -e $app/bot.sqlite3 || -e $data/bot.sqlite3 ]] || systemctl is-active --quiet "$unit"; then
        echo "Mevcut kurulum veya veri bulundu. Önce aktarım planını kontrol et."
        exit 1
    fi
fi
install -d -m 700 "$config"
if [[ ! -s $config/bot.env ]]; then
    [[ -s ../bot.env && ! -L ../bot.env ]]
    install -m 600 ../bot.env "$config/bot.env"
    unlink ../bot.env
fi
# Kaynak kodunu servis hesabının değiştirmesini engelle.
chown root:discordbot "$app"
chmod 751 "$app"
install -d -m 751 "$app/releases"
install -d -o discordbot -g discordbot -m 750 "$data" /var/backups/hasan-basri-bot
release=$(mktemp -d "$app/releases/$sha.XXXXXX")
chown "$SUDO_USER" "$release"
runuser -u "$SUDO_USER" -- bash -se -- "$release" <<'BUILD'
dest=$1
uv=$PWD/../tools/bin/uv
cp -R main.py core cogs services database deploy pyproject.toml uv.lock "$dest/"
base=$(../.venv/bin/python -c 'import sys; print(sys.base_prefix)')
cp -a "$base" "$dest/python"
cd "$dest"
"$uv" sync --locked --no-dev --python "$dest/python/bin/python3.13" --link-mode copy
.venv/bin/python -B -c 'import main,sys; assert sys.version_info[:2] == (3,13)'
BUILD
chown -R root:discordbot "$release"
chmod -R u=rwX,g=rX,o= "$release"
runuser -u discordbot -- "$release/.venv/bin/python" -B -c "import sys;sys.path.insert(0,'$release');import main"
if [[ -f $data/bot.sqlite3 ]]; then
    runuser -u discordbot -- bash -c 'umask 077; python3 -B "$1"' _ "$release/deploy/backup.py"
fi
activate() {
    ln -s "$1" "$app/.next-$$"
    mv -Tf "$app/.next-$$" "$app/current"
    install -m 644 "$1"/deploy/hasan-basri-*.* /etc/systemd/system/
    systemctl daemon-reload
    systemctl reset-failed "$unit" || true
    systemctl restart "$unit"
}
ready() {
    local id
    id=$(systemctl show "$unit" -p InvocationID --value)
    [[ -n $id ]] || return 1
    for i in {1..45}; do
        if journalctl "_SYSTEMD_INVOCATION_ID=$id" -o cat --no-pager | grep -F ' çevrimiçi' >/dev/null && systemctl is-active --quiet "$unit"; then
            return 0
        fi
        sleep 2
    done
    return 1
}
rollback() {
    trap - ERR
    echo "Yayın başarısız. Veritabanı korunuyor."
    if [[ -n $previous ]]; then
        activate "$previous"
        ready && echo "Önceki sürüm çevrimiçi."
    else
        systemctl stop "$unit"
    fi
    exit 1
}
trap rollback ERR
activate "$release"
ready
trap - ERR
systemctl enable "$unit"
systemctl enable --now hasan-basri-backup.timer
systemctl start hasan-basri-backup.service
echo "$sha çevrimiçi. İlk yedekleme tamamlandı."
