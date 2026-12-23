#!/usr/bin/env bash
# Ubuntu üzerinde özel alan adını ilk kez etkinleştirir. Bot güncellemeleri root yetkisi almaz.
set -euo pipefail
set +x
base=$(cd "$(dirname "$0")/.." && pwd -P)
domain=hasanbasribot.merd0id.com
[[ -f "$base/services/site/index.html" && -f "$base/docs/assets/hasan-basri.png" ]] || exit 1
# Tanıtım sitesinin dosyalarını Caddy'nin sunduğu klasöre kopyalar. Dosyalar root hesabına ait
# olduğu için bot bunları değiştiremez. Bütün kurulum seçenekleri bunu kullanır.
publish_static() {
    sudo install -d -m755 /srv/hasan-basri/gallery
    sudo install -o root -g root -m644 "$base"/services/site/gallery/* /srv/hasan-basri/gallery/
    sudo install -d -o root -g root -m 755 /srv/hasan-basri
    sudo install -o root -g root -m644 "$base"/services/site/{index.html,site.css,site.js} /srv/hasan-basri/
    sudo install -o root -g root -m644 "$base/docs/assets/hasan-basri.png" /srv/hasan-basri/mascot.png
}
site=/etc/caddy/HasanBasri.Caddyfile
# Yalnızca eski stok yapılandırmayı otomatik güncelle. Elle değiştirilmiş dosyaya dokunma.
# Caddy ayarını denetleyip yeniler. --static ve --tema seçenekleri çağırır.
update_caddy() {
    local new="$base/deploy/HasanBasri.Caddyfile"
    sudo test -f "$site" || return 0
    sudo cmp -s "$new" "$site" && return 0
    if ! sed '/try_files/d' "$new" | sudo cmp -s - "$site" &&
       ! sed -e '/try_files/d' -e 's| /gallery/[*]||' "$new" | sudo cmp -s - "$site"; then
        echo "Özel Caddy yapılandırması var. deploy/HasanBasri.Caddyfile içindeki @site bölümünü kendi dosyana aktarıp Caddy'yi yeniden yükle."
        return 1
    fi
    sudo caddy validate --adapter caddyfile --config "$new"
    sudo install -m644 "$new" "$site"
    sudo systemctl reload caddy
}
# Panelden seçilen renk ve yazıları bot bu klasöre yazar. Bot başka bir web dosyasını değiştiremez.
# Botun yazabileceği ayrı site klasörünü kurar ve servise yalnızca o klasör için izin verir.
# --tema seçeneği çağırır.
enable_theme() {
    local live=/srv/hasan-basri/live
    sudo install -d -o discordbot -g discordbot -m755 "$live" "$live/gallery"
    sudo install -o discordbot -g discordbot -m644 "$base"/services/site/gallery/* "$live/gallery/"
    sudo install -o discordbot -g discordbot -m644 "$base"/services/site/{index.html,site.css,site.js} "$live/"
    sudo install -o discordbot -g discordbot -m644 "$base/docs/assets/hasan-basri.png" "$live/mascot.png"
    sudo install -d -m755 /etc/systemd/system/hasan-basri-bot.service.d
    printf '[Service]\nEnvironment=HB_SITE_DIR=%s\nReadWritePaths=-%s\n' "$live" "$live" |
        sudo tee /etc/systemd/system/hasan-basri-bot.service.d/site.conf >/dev/null
    sudo systemctl daemon-reload
}
if [[ ${1:-} == --static ]]; then
    update_caddy
    publish_static
    exit 0
fi
if [[ ${1:-} == --tema ]]; then
    sudo test -f "$site" || { echo "Önce bu betiği seçeneksiz çalıştırıp siteyi kur."; exit 1; }
    publish_static
    enable_theme
    update_caddy
    sudo systemctl restart hasan-basri-bot
    echo "Site bağlantısı hazır. Renk ve yazıları panelde Site görünümü sayfasından değiştir."
    exit 0
fi
if ! getent ahostsv4 "$domain" | awk '{print $1}' | grep -Fxf <(hostname -I | tr ' ' '\n' | grep -E '^[0-9.]+$') >/dev/null; then
    echo "Önce $domain için VPS IPv4 adresine A kaydı ekle ve DNS yayılımını bekle."
    exit 1
fi
if ! sudo test -e "$site"; then
    if command -v caddy >/dev/null || [[ -n $(ss -H -ltn '( sport = :80 or sport = :443 )') ]]; then
        echo "Mevcut web sunucusu algılandı. docs/web-site.md içindeki elle kurulum yolunu kullan."
        exit 1
    fi
    sudo apt-get update
    sudo apt-get install -y caddy
fi
publish_static
sudo install -m644 "$base/deploy/HasanBasri.Caddyfile" "$site"
sudo caddy validate --adapter caddyfile --config "$site"
sudo install -d -m755 /etc/systemd/system/caddy.service.d /etc/systemd/system/hasan-basri-bot.service.d
sudo tee /etc/systemd/system/caddy.service.d/hasan-basri.conf >/dev/null <<'UNIT'
[Service]
ExecStart=
ExecStart=/usr/bin/caddy run --adapter caddyfile --config /etc/caddy/HasanBasri.Caddyfile
ExecReload=
ExecReload=/usr/bin/caddy reload --adapter caddyfile --config /etc/caddy/HasanBasri.Caddyfile
UNIT
sudo systemctl daemon-reload
sudo systemctl enable caddy
sudo systemctl restart caddy
if command -v ufw >/dev/null && sudo env LC_ALL=C ufw status | grep -q '^Status: active'; then
    sudo ufw allow 80/tcp
    sudo ufw allow 443/tcp
fi
cfg=/etc/hasan-basri-bot/public-panel.env
if ! sudo test -s "$cfg"; then
    read -rsp "Discord OAuth2 Client Secret (gizli giriş): " secret
    echo
    [[ $secret =~ ^[A-Za-z0-9_.-]{16,256}$ ]] || { echo "Geçersiz değer."; exit 1; }
    sudo install -m600 /dev/null "$cfg"
    printf 'HB_PUBLIC_PANEL=1\nDISCORD_OAUTH_SECRET=%s\n' "$secret" | sudo tee "$cfg" >/dev/null
    unset secret
fi
printf '[Service]\nEnvironmentFile=%s\n' "$cfg" | sudo tee /etc/systemd/system/hasan-basri-bot.service.d/public-panel.conf >/dev/null
enable_theme
sudo systemctl daemon-reload
sudo systemctl restart hasan-basri-bot
for n in {1..45}; do
    if curl -fsS --max-time 4 "https://$domain/" >/dev/null 2>&1 &&
       [[ $(curl -s --max-time 4 -o /dev/null -w '%{http_code}' "https://$domain/panel") == 302 ]]; then
        echo "HTTPS ve panel yönlendirmesi hazır. https://$domain adresinde Discord ile giriş yap."
        exit 0
    fi
    sleep 2
done
echo "HTTPS veya panel henüz hazır değil. Caddy, DNS, güvenlik duvarı ve bot servislerini kontrol et."
exit 1
