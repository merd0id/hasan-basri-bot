#!/usr/bin/env bash
# Manuel kurulum ve güncelleme. Çalışan bottan bağımsız, sabit bir sürüm kullan.
set -euo pipefail
app=/opt/hasan-basri-bot
delivery=/var/lib/hb-delivery
# Kurulumu açıklayıcı mesajla durdurur. Bu dosyadaki ön denetimler, eksik koşulda yarım kurulum
# yapmamak için bunu kullanır.
fail() {
    echo "İzleyici güncellenmedi. $1" >&2
    exit 1
}
trap 'echo "İzleyici kurulumu yarıda kaldı • satır $LINENO" >&2' ERR
[[ $EUID == 0 ]] || fail "Komutu sudo ile çalıştır."
release=$(readlink -f "$app/current")
[[ -f "$release/deploy/monitor.py" ]] || fail "Etkin sürümde izleyici bulunamadı."
id hb-monitor >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin hb-monitor
if [[ ! -O "$release" ]]; then
    # Onaylı yayının dosyaları hb-release hesabına aittir ve sonraki yayınlarda silinir.
    [[ $release == "$delivery"/* && $(stat -c %U "$release") == hb-release ]] || fail "Sürümün sahibi beklenen hesap değil."
    install -d -m751 -o root -g discordbot "$app/monitors"
    copy=$(mktemp -d "$app/monitors/${release##*/}.XXXXXX")
    cp -a "$release/." "$copy/"
    rm -rf -- "$copy/.git"
    # -h olmadan .venv içindeki bağlantının gösterdiği ortak Python'ın sahibi değişir.
    chown -hR root:discordbot "$copy"
    chmod -R u=rwX,g=rX,o= "$copy"
    release=$copy
fi
# Çalışan izleyiciyi değiştirmeden önce yeni kopyanın servis hesabıyla açıldığını doğrula.
(cd "$release" && runuser -u hb-monitor -g discordbot -- .venv/bin/python -B -c 'import deploy.monitor')
install -Dm644 "$release/deploy/signals.py" /usr/local/lib/hasan-basri/signals.py
for unit in signals monitor; do
    install -m644 "$release/deploy/$unit.service" "/etc/systemd/system/hb-$unit.service"
done
ln -sfn "$release" "$app/monitor"
systemctl daemon-reload
systemctl enable hb-signals.service hb-monitor.service
systemctl restart hb-signals.service hb-monitor.service
sleep 3
systemctl is-active --quiet hb-monitor.service || fail "Servis açılmadı. journalctl -u hb-monitor çıktısını kontrol et."
for old in "$app"/monitors/*; do
    [[ -d $old && ! -L $old && ! $old -ef $release ]] || continue
    rm -rf --one-file-system -- "$old"
done
version=$(sed -n 's/^VERSION = "\(.*\)"$/\1/p' "$release/core/config.py")
echo "İzleyici güncellendi • v$version"
