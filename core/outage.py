"""Kesinti türünü yalnızca gözlenen servis ve yayın verilerinden çıkar."""

import os
import re
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

from core.config import ROOT, VERSION
from core.theme import ACCENT, GREEN, ORANGE, RED


# Linux'un her açılışta ürettiği kimliği okur. Değişmişse kesintinin nedeni sunucunun yeniden
# başlamasıdır. Linux dışında None döner.
# Çağıran: modül düzeyi.
def boot_id():
    try:
        return Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    except OSError:
        return None


BOOT = boot_id()
REVISION = ROOT.name.split(".")[0] if re.fullmatch(r"[a-f0-9]{40}\..+", ROOT.name) else None
APT_LOG = Path("/var/log/apt/history.log")
MANAGED = os.getenv("RUNTIME_DIRECTORY") == "/run/hb-ready"


# Verilen kalıba uyan ve o anda işini yapan systemd birimlerini listeler. systemd yoksa veya yanıt
# vermezse boş metin döner, böylece çağıran tahmin yürütmez.
# Çağıran: deployment, system_update.
def activating(pattern):
    """Oneshot servisler iş bitene kadar activating durumunda kalır."""
    if not MANAGED:
        return ""
    try:
        return subprocess.check_output(
            [
                "systemctl",
                "list-units",
                "--state=activating",
                "--plain",
                "--no-legend",
                "--no-pager",
                pattern,
            ],
            timeout=2,
            text=True,
            stderr=subprocess.DEVNULL,
        )
    except (OSError, subprocess.SubprocessError):
        return ""


# Çalışan hb-delivery biriminin adındaki commit kimliğini alır. Kapanışın planlı güncelleme olduğu
# böyle anlaşılır. Birden çok sonuçta tahmin yürütmez.
# Çağıran: core.availability.Availability.change, stop_context.
# Kullandığı: activating.
def deployment():
    """Yayın sürüyorsa hedef commit'i döndür."""
    units = activating("hb-delivery@*.service")
    matches = re.findall(r"^\s*hb-delivery@([a-f0-9]{40})\.service\s", units, re.MULTILINE)
    return matches[0] if len(matches) == 1 else None


# Ubuntu'nun günlük otomatik güncellemesi o anda sürüyor mu diye bakar. Güncelleme bitince servisleri
# aynı birim içinden yeniden başlattığı için bot kapanırken birim hâlâ çalışır.
# Çağıran: stop_context.
# Kullandığı: activating.
def system_update():
    units = activating("apt-daily-upgrade.service")
    return bool(re.search(r"^\s*apt-daily-upgrade\.service\s", units, re.MULTILINE))


# apt geçmişinden son 15 dakikada otomatik güncellenen paketleri okur. Aynı sürüm geçişini yaşayan
# paketleri tek satırda toplar. Dosya okunamazsa boş metin döner ve kart paketsiz gider.
# Çağıran: stop_context.
def updated_packages():
    """Paketleri `eski` → `yeni` sürümüyle, kart alanına sığacak uzunlukta yaz."""
    try:
        entries = APT_LOG.read_text(errors="replace").split("\n\n")
    except OSError:
        return ""
    now = datetime.now()
    groups = {}
    for entry in entries:
        start = re.search(r"^Start-Date: (\S+)\s+(\S+)", entry, re.MULTILINE)
        upgrade = re.search(r"^Upgrade: (.+)", entry, re.MULTILINE)
        if not start or not upgrade or "unattended-upgrade" not in entry:
            continue
        try:
            age = now - datetime.fromisoformat(f"{start[1]} {start[2]}")
        except ValueError:
            continue
        if not timedelta(0) <= age <= timedelta(minutes=15):
            continue
        for name, old, new in re.findall(r"([^\s:,]+):\S+ \(([^,()]+), ([^,()]+)\)", upgrade[1]):
            names = groups.setdefault((old, new), [])
            if name[:40] not in names:
                names.append(name[:40])
    rows = []
    for (old, new), names in list(groups.items())[:4]:
        more = f" ve {len(names) - 3} paket daha" if len(names) > 3 else ""
        rows.append(f"{', '.join(names[:3])}{more} · `{old[:40]}` → `{new[:40]}`")
    if len(groups) > 4:
        rows.append(f"ve {sum(map(len, list(groups.values())[4:]))} paket daha")
    return "\n".join(rows)


# systemd'nin verdiği SERVICE_RESULT değerine bakar. Hata, yayın, sistem güncellemesi
# ve elle durdurma ayrımını deploy/offline.py için yapar.
# Çağıran: deploy.offline.pending.
# Kullandığı: deployment, system_update, updated_packages.
def stop_context():
    result = os.getenv("SERVICE_RESULT")
    if result and result != "success":
        return {"cause": "failure", "result": result, "exit": os.getenv("EXIT_STATUS", "—")}
    if target := deployment():
        return {"cause": "deploy", "target": target}
    if system_update():
        return {"cause": "system", "packages": updated_packages()}
    return {"cause": "stop"}


# Son kayıt ile çalışan sürümü karşılaştırıp dönüş kartının başlığını, rengini ve kanıt alanlarını
# seçer. Sıralama önemlidir: sunucunun yeniden başlaması en kesin kanıt olduğu için ilk sınanır.
# Çağıran: core.availability.Availability.change.
def recovery(last, current):
    """Başlangıçta eski veri biçimini de kabul et. Sürüm numarası aynı kalabilir."""
    old = last.get("revision")
    target = last.get("target")
    cause = last.get("cause")
    fields = []
    if last.get("boot") and BOOT and last["boot"] != BOOT:
        title, color = "VPS yeniden başlatıldı", ACCENT
        fields.append(("Kanıt", "Linux açılış kimliği değişti."))
    elif target and current and target != current:
        title, color = "Hedef sürüm devrede değil", ORANGE
        fields.append(("Hedef commit", f"`{target[:8]}`"))
    elif current and (target == current or (old and old != current)):
        title, color = "Güncelleme tamamlandı", GREEN
        fields.append(
            (
                "Önceki sürüm",
                f"v{last.get('version', '?')} · `{old[:8]}`" if old else "Önceki kayıt eksik",
            )
        )
    elif cause == "gateway":
        title, color = "Discord Gateway bağlantısı geri geldi", GREEN
    elif cause == "failure" or last["online"]:
        title, color = "Beklenmeyen kapanma sonrası yeniden çevrimiçi", RED
        fields.append(
            (
                "Servis sonucu",
                f"{last['result']} · {last.get('exit', '—')}"
                if last.get("result")
                else "Kapanış kaydı yok. Kesin neden bilinmiyor.",
            )
        )
    elif cause == "system":
        title, color = "Sistem güncellemesi sonrası yeniden çevrimiçi", GREEN
        reason = (
            "Ubuntu otomatik güncelleme kurdu ve servisleri yeniden başlattı. "
            "Botta hata yok, bir şey yapman gerekmiyor."
        )
        fields.append(("Neden", reason))
        if last.get("packages"):
            fields.append(("Güncellenen paketler", last["packages"]))
    elif cause == "stop":
        title, color = "Servis yeniden çevrimiçi", GREEN
    else:
        title, color = "Bot yeniden çevrimiçi", GREEN
    if current:
        fields.append(("Çalışan sürüm", f"v{VERSION} · `{current[:8]}`"))
    return title, color, fields
