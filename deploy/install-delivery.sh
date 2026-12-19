#!/usr/bin/env bash
# Bir defalık, isteğe bağlı yönetici kurulumu. CI bu dosyayı çağırmaz.
set -euo pipefail
umask 022
app=/opt/hasan-basri-bot
release=$(readlink -f "$app/current")
base=/var/lib/hb-delivery
[[ $EUID == 0 && -O $release && $release == "$app"/releases/* ]]
[[ ! -e $base && -x /usr/local/bin/uv && -d /etc/polkit-1/rules.d ]]
[[ $1 =~ ^[a-zA-Z0-9_-]+/[a-zA-Z0-9_.-]+$ ]]
ssh-keygen -lf "$2" >/dev/null
key=$(cat "$2")
[[ $key =~ ^ssh-ed25519\ [a-zA-Z0-9+/=]+(\ [^[:cntrl:]]*)?$ ]]
for user in hb-release hb-trigger; do
    ! id "$user" >/dev/null 2>&1 || exit 2
done
useradd --system --home-dir "$base" --no-create-home --shell /usr/sbin/nologin hb-release
useradd --system --home-dir /var/lib/hb-trigger --no-create-home --shell /bin/bash hb-trigger
install -d -m755 /var/lib/hb-trigger /var/lib/hb-trigger/.ssh /usr/local/lib/hasan-basri
install -d -m755 -o hb-release "$base"
printf '%s\n' "$1" > /etc/hb-delivery.repo
install -m644 "$release/deploy/release.py" /usr/local/lib/hasan-basri/
install -m755 "$release/deploy/trigger.sh" /usr/local/lib/hasan-basri/
install -m644 "$release/deploy/delivery.service" /etc/systemd/system/hb-delivery@.service
install -m644 "$release/deploy/rehearse.service" /etc/systemd/system/hb-rehearse.service
install -m644 "$release/deploy/delivery.rules.in" /etc/polkit-1/rules.d/49-hb-delivery.rules
ln -s "$release" "$base/current"
ln -s "$base/current" "$app/.delivery"
mv -Tf "$app/.delivery" "$app/current"
systemctl daemon-reload
printf 'restrict,command="/usr/local/lib/hasan-basri/trigger.sh" %s\n' "$key" > /var/lib/hb-trigger/.ssh/authorized_keys
chmod 644 /var/lib/hb-trigger/.ssh/authorized_keys
