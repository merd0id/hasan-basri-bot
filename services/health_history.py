"""Sınırlı ölçüm geçmişi ve günlük sistem özeti. Kullanıcı verisi tutulmaz."""

from datetime import datetime, timedelta, timezone
from statistics import median

from services.network_health import brief

TR = timezone(timedelta(hours=3))
GIB = 1024**3
NAMES = {
    "active": "Çalışıyor",
    "inactive": "Durduruldu",
    "failed": "Başarısız",
    "activating": "Başlatılıyor",
    "deactivating": "Durduruluyor",
    "success": "Başarılı",
    "exit-code": "Hatalı çıkış",
    "signal": "Sinyalle durdu",
    "timeout": "Zaman aşımı",
    "oom-kill": "Bellek yetersiz",
    "start-limit-hit": "Başlatma sınırı aşıldı",
    "—": "Veri yok",
}


def status(value: str) -> str:
    return NAMES.get(value, "Durum bilinmiyor")


def meter(value: float, limits: list[int]) -> str:
    color = "🟥" if value >= limits[1] else "🟧" if value >= limits[0] else "🟩"
    n = max(0, min(8, round(value * 8 / 100)))
    return color * n + "⬛" * (8 - n)


def record(state: dict, now: int, metrics: dict, free: int, total: int) -> None:
    """Son 24 saat için beş dakika ortalamaları, eğilim için saatlik boş alan."""
    slot = now // 300
    history = state.setdefault("history", [])
    if history and (history[-1][0] > slot or state.get("capacity") != total):
        history.clear()
        state["space"] = []
    state.update(free=free, capacity=total)
    if not history or history[-1][0] != slot:
        history.append([slot, 0, 0, 0, 0])
    row = history[-1]
    if "cpu" in metrics:
        row[1] += 1
        for i, key in enumerate(("cpu", "ram", "disk"), 2):
            row[i] += metrics[key]
    history[:] = [v for v in history if v[0] > slot - 288]
    hour = now // 3600
    space = state.setdefault("space", [])
    if not space or space[-1][0] != hour:
        space.append([hour, free])
    else:
        space[-1][1] = free
    space[:] = [v for v in space if v[0] > hour - 168]


def chart(state: dict) -> list:
    return [
        [slot * 300, *(round(v / n, 1) for v in sums)]
        for slot, n, *sums in state.get("history", [])
        if n
    ]


def forecast(state: dict) -> str:
    """Günlük farkların medyanı kısa süreli yayın ve yedek dalgalanmalarını azaltır."""
    samples = dict(state.get("space", []))
    if len(samples) < 49:
        return "En az 49 saatlik ölçüm noktası bekleniyor."
    changes = [samples[h - 24] - v for h, v in samples.items() if h - 24 in samples]
    if len(changes) < 24:
        return "Kesintisiz ölçüm bekleniyor."
    growth = median(changes)
    if growth < 1024**2:
        return "Belirgin net büyüme yok."
    free = state["free"]
    days = free / growth
    speed = f"{growth / 1024**2:.1f} MiB/gün"
    if days > 365:
        return f"{speed} · Bir yıldan uzun"
    end = datetime.fromtimestamp(state["sampled"], TR) + timedelta(days=days)
    reserve = max(0, (free - 6 * GIB) / growth)
    return f"{speed} · 6 GiB sınırına yaklaşık {reserve:.1f} gün · Tahmini dolum {end:%d.%m.%Y}"


def daily(state: dict, now: int) -> str:
    local = datetime.fromtimestamp(now, TR)
    day = local.date().isoformat()
    if local.hour < 9 or state.get("reported", "") >= day:
        return ""
    rows = chart(state)
    if not rows:
        return ""
    state["reported"] = day
    lines = [f"**{local:%d.%m.%Y} · İstanbul**  ·  Son 24 saat ({len(rows)}/288 ölçüm aralığı)"]
    for col, label in enumerate(("CPU", "RAM", "Disk"), 1):
        values = [r[col] for r in rows]
        lines.append(
            f"{label}  ·  Ortalama %{sum(values) / len(values):.1f}  ·  Tepe %{max(values):.1f}"
        )
    lines.extend(
        [
            f"**Boş alan**  ·  {state['free'] / GIB:.2f} GiB",
            forecast(state),
            "Bot · "
            + status(state["unit"]["ActiveState"])
            + "  ·  Yedek · "
            + status(state.get("backup_status", "—")),
        ]
    )
    if network := brief(state.get("net", {})):
        lines.append(network)
    if failed := state.get("failed"):
        lines.append("Başarısız servis · " + ", ".join(failed[:5]))
    if state.get("reboot"):
        lines.append("Sistem güncellemesi için VPS yeniden başlatma bekliyor.")
    if state.get("success"):
        lines.append(f"Son başarılı yedek <t:{state['success']}:R>")
    if (p := state.get("performance")) and p.get("n"):
        lines.append(f"Son {p['n']} komut · Medyan {p['median']} ms · P95 {p['p95']} ms")
    return "\n".join(lines)
