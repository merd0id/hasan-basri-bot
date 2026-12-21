#!/usr/bin/env bash
# Ubuntu üzerinde özel alan adını ilk kez etkinleştirir. Bot güncellemeleri root yetkisi almaz.
set -euo pipefail
set +x
base=$(cd "$(dirname "$0")/.." && pwd -P)
domain=hasanbasribot.merd0id.com
[[ -f "$base/services/site/index.html" && -f "$base/docs/assets/hasan-basri.png" ]] || exit 1
publish_static() {
    sudo install -d -m755 /srv/hasan-basri/gallery
    sudo install -m644 "$base"/docs/assets/{dashboard-1366.png,dashboard-390.png,profile-current.gif,basri-coin.png,palette.png,command-panel.png,webhook-security.png} "$base"/services/assets/{coin-Y.gif,die-1.gif} /srv/hasan-basri/gallery/
    sudo install -d -o root -g root -m 755 /srv/hasan-basri
    sudo install -o root -g root -m644 "$base"/services/site/{index.html,site.css,site.js} /srv/hasan-basri/
    sudo install -o root -g root -m644 "$base/docs/assets/hasan-basri.png" /srv/hasan-basri/mascot.png
}
if [[ ${1:-} == --static ]]; then
    site=/etc/caddy/HasanBasri.Caddyfile
    if sudo test -f "$site" && ! sudo grep -Fq '/gallery/*' "$site"; then
        # Yalnızca eski stok yapılandırmayı otomatik güncelle.
        if ! sed 's| /gallery/[*]||' "$base/deploy/HasanBasri.Caddyfile" | sudo cmp -s - "$site"; then
            echo "Özel Caddy yapılandırması var. @site path satırına /gallery/* ekleyip Caddy'yi yeniden yükle."
            exit 1
        fi
        sudo caddy validate --adapter caddyfile --config "$base/deploy/HasanBasri.Caddyfile"
        sudo install -m644 "$base/deploy/HasanBasri.Caddyfile" "$site"
        sudo systemctl reload caddy
    fi
    publish_static
    exit 0
fi
if ! getent ahostsv4 "$domain" | awk '{print $1}' | grep -Fxf <(hostname -I | tr ' ' '\n' | grep -E '^[0-9.]+$') >/dev/null; then
    echo "Önce $domain için VPS IPv4 adresine A kaydı ekle ve DNS yayılımını bekle."
    exit 1
fi
site=/etc/caddy/HasanBasri.Caddyfile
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
