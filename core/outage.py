"""Kesinti türünü yalnızca gözlenen servis ve yayın verilerinden çıkar."""

import os
import re
import subprocess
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
MANAGED = os.getenv("RUNTIME_DIRECTORY") == "/run/hb-ready"


# systemd'de o anda çalışan hb-delivery birimini arar ve adındaki commit kimliğini alır. Kapanışın
# planlı güncelleme olduğu böyle anlaşılır. Birden çok sonuçta tahmin yürütmez.
# Çağıran: core.availability.Availability.change, stop_context.
def deployment():
    """Kurulu yayın servisi oneshot olduğu için işlem boyunca activating durumunda."""
    if not MANAGED:
        return None
    try:
        units = subprocess.check_output(
            [
                "systemctl",
                "list-units",
                "--state=activating",
                "--plain",
                "--no-legend",
                "--no-pager",
                "hb-delivery@*.service",
            ],
            timeout=2,
            text=True,
            stderr=subprocess.DEVNULL,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    matches = re.findall(r"^\s*hb-delivery@([a-f0-9]{40})\.service\s", units, re.MULTILINE)
    return matches[0] if len(matches) == 1 else None


# systemd'nin verdiği SERVICE_RESULT değerine bakar. Hata, güncelleme ve elle durdurma ayrımını
# deploy/offline.py için yapar.
# Çağıran: deploy.offline.pending.
# Kullandığı: deployment.
def stop_context():
    result = os.getenv("SERVICE_RESULT")
    if result and result != "success":
        return {"cause": "failure", "result": result, "exit": os.getenv("EXIT_STATUS", "—")}
    if target := deployment():
        return {"cause": "deploy", "target": target}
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
    elif cause == "stop":
        title, color = "Servis yeniden çevrimiçi", GREEN
    else:
        title, color = "Bot yeniden çevrimiçi", GREEN
    if current:
        fields.append(("Çalışan sürüm", f"v{VERSION} · `{current[:8]}`"))
    return title, color, fields
