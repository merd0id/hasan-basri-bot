#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname "$0")/.."
app=/opt/hasan-basri-bot
if [[ -e /var/lib/hb-delivery/current ]]; then
    echo "Onaylı yayın etkin. İki kurulum yolunu karıştırma."
    exit 1
fi
data=/var/lib/hasan-basri-bot
config=/etc/hasan-basri-bot
unit=hasan-basri-bot.service
[[ $EUID == 0 && -n ${SUDO_USER:-} && -f revision ]]
# İki kurulumun aynı anda current bağlantısını değiştirmesini engelle.
exec 9>/run/hasan-basri-deploy.lock
flock -n 9 || exit 1
exec 8<..
flock -s 8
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
if (( $(df --output=avail -B1 "$app" | tail -1) < 6*1024**3 )); then
    echo "Yayın için en az 6 GiB boş alan gerekiyor."
    exit 1
fi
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
# Önceki sürüm çalışırken bu yayına ait kapalı yedeği ayrı dizinde doğrula.
(
    cd "$release"
    if [[ -f $data/bot.sqlite3 ]]; then
        retention=()
        if [[ -f $config/backup.env ]]; then
            while IFS= read -r line || [[ -n $line ]]; do
                [[ -z $line || $line == '#'* ]] && continue
                [[ $line =~ ^HB_BACKUP_(DAYS|GIB)=[0-9]+$ ]] || exit 1
                retention+=("$line")
            done < "$config/backup.env"
        fi
        snapshot=$(runuser -u discordbot -- env "${retention[@]}" bash -c 'umask 077; python3 -B "$1"' _ "$release/deploy/backup.py")
        runuser -u discordbot -- "$release/.venv/bin/python" -B -m deploy.restore_check "$snapshot"
    else
        runuser -u discordbot -- "$release/.venv/bin/python" -B -m deploy.preflight
    fi
)
# Verilen sürümü etkinleştirip botu yeniden başlatır. Bağlantı tek adımda değiştiği için arada
# eksik sürüm kalmaz. Yeni yayın ve rollback aynı yolu kullanır.
activate() {
    ln -s "$1" "$app/.next-$$"
    mv -Tf "$app/.next-$$" "$app/current"
    install -m 644 "$1"/deploy/hasan-basri-*.* /etc/systemd/system/
    if [[ -f $1/deploy/journald@hasan-basri.conf ]]; then
        install -m 644 "$1/deploy/journald@hasan-basri.conf" /etc/systemd/
    fi
    systemctl daemon-reload
    systemctl reset-failed "$unit" 2>/dev/null || true
    systemctl restart "$unit"
}
# Botun bu başlatmada Discord'a bağlandığını günlükten doğrular ve üç saniye sonra hâlâ
# çalıştığına bakar. 45 denemede sonuç alamazsa yayın başarısız sayılır.
ready() {
    local id marker=' çevrimiçi'
    if [[ -f "$app/current/deploy/preflight.py" ]]; then
        marker='Yayın doğrulandı v'
    fi
    local -a journal=(journalctl)
    if grep -qx 'LogNamespace=hasan-basri' "$app/current/deploy/$unit"; then
        journal+=(--namespace=hasan-basri)
    fi
    id=$(systemctl show "$unit" -p InvocationID --value)
    [[ -n $id ]] || return 1
    for i in {1..45}; do
        if "${journal[@]}" "_SYSTEMD_INVOCATION_ID=$id" -o cat --no-pager | grep -F "$marker" >/dev/null && systemctl is-active --quiet "$unit"; then
            sleep 3
            [[ $(systemctl show "$unit" -p InvocationID --value) == "$id" ]] && systemctl is-active --quiet "$unit" || return 1
            return 0
        fi
        sleep 2
    done
    return 1
}
# Yayın hata verince trap tarafından çağrılır. Veritabanına dokunmadan önceki sürüme döner,
# önceki sürüm yoksa botu durdurur.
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
if [[ $# -gt 0 ]]; then
    [[ $# == 2 && $1 == --active-channel && $2 =~ ^[0-9]{16,19}$ ]] || exit 2
    (umask 077; printf 'ENABLE_PRESENCES=1\nACTIVE_MEMBER_CHANNEL=%s\n' "$2" > "$config/counter.env")
fi
trap rollback ERR
activate "$release"
ready
trap - ERR
systemctl enable "$unit"
systemctl enable --now hasan-basri-backup.timer
systemctl start hasan-basri-backup.service
# SSH üzerinden gizli günlükleri okumadan doğrulanabilir yayın makbuzu.
printf '%s %s\n' "$sha" "$(systemctl show "$unit" -p InvocationID --value)" > /run/hasan-basri-release
chmod 644 /run/hasan-basri-release
echo "$sha çevrimiçi. İlk yedekleme tamamlandı."
# Yalnızca bu yükleyicinin oluşturduğu sürümleri temizle.
touch "$release/.managed-release"
for old in "$app"/releases/*; do
    [[ ! "$old" -ef "$app/monitor" ]] || continue
    [[ $old != "$release" && $old != "$previous" ]] || continue
    [[ ${old##*/} =~ ^[a-f0-9]{40}\.[a-zA-Z0-9]{6}$ ]] || continue
    [[ ! -L $old && -f $old/.managed-release ]] || continue
    rm -rf --one-file-system -- "$old"
done

# Botun ev dizinine veya sudo'ya erişimi yoktur. Yardımcı yalnızca yayın hesabıyla çalışır.
home_dir=$(getent passwd "$SUDO_USER" | cut -d: -f6)
if [[ $SUDO_USER =~ ^[a-z_][a-z0-9_-]*$ && $home_dir =~ ^/home/[a-z_][a-z0-9_-]*$ && "$PWD" == "$home_dir/hb-stage/$sha" ]]; then
    install -m 755 "$release/deploy/maintenance.py" /usr/local/bin/hb-temizle
    sed -e "s|@ACCOUNT@|$SUDO_USER|g" -e "s|@HOME@|$home_dir|g" "$release/deploy/stage.service.in" > /etc/systemd/system/hasan-basri-stage@.service
    install -m 644 "$release/deploy/stage.socket.in" /etc/systemd/system/hasan-basri-stage.socket
    systemctl daemon-reload
    systemctl enable --now hasan-basri-stage.socket
fi
