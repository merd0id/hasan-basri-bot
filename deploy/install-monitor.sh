#!/usr/bin/env bash
# Manuel ilk kurulum. Çalışan bottan bağımsız, sabit bir sürüm kullan.
set -euo pipefail
app=/opt/hasan-basri-bot
release=$(readlink -f "$app/current")
[[ $EUID == 0 && -f "$release/deploy/monitor.py" && -O "$release" ]]
id hb-monitor >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin hb-monitor
install -Dm644 "$release/deploy/signals.py" /usr/local/lib/hasan-basri/signals.py
for unit in signals monitor; do
    install -m644 "$release/deploy/$unit.service" "/etc/systemd/system/hb-$unit.service"
done
ln -sfn "$release" "$app/monitor"
systemctl daemon-reload
systemctl enable hb-signals.service hb-monitor.service
systemctl restart hb-signals.service hb-monitor.service
