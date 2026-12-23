"""Host ölçümlerini ayrı iş parçacığında al. Ağ sayacı gerçek trafik hızıdır."""

import asyncio
import json
import math
import os
import shutil
import statistics
import time
from pathlib import Path


# Sistem dosyasını satırlara böler. Dosya yoksa boş liste vererek Linux dışındaki ortamlarda da
# ölçümü sürdürür.
# Çağıran: deploy.monitor.oom_kills, services.network_health.counters, traffic, counters ve 1 yer
# daha.
def lines(path):
    try:
        return Path(path).read_text().splitlines()
    except OSError:
        return []


# Konteyner köprüleri aynı trafiği fiziksel arayüzle birlikte ikinci kez sayar.
VIRTUAL = ("lo", "veth", "docker", "br-", "virbr")


# Gerçek ağ kartlarının sayaçlarını okur. Konteyner arayüzlerini ayıklayarak trafiğin iki kez
# sayılmasını önler.
# Çağıran: services.network_health.counters, counters.
# Kullandığı: lines.
def traffic():
    """Fiziksel arayüzlerin /proc/net/dev sütunları."""
    rows = (s.split(":", 1) for s in lines("/proc/net/dev") if ":" in s)
    return [
        list(map(int, fields.split()))
        for name, fields in rows
        if not name.strip().startswith(VIRTUAL)
    ]


# İşlemci çekirdeklerinin çalışma süresini ve ağ toplamını birlikte okur. sample iki okuma
# arasındaki farktan anlık değeri çıkarır.
# Çağıran: sample.
# Kullandığı: lines, traffic.
def counters():
    cores = {}
    for line in lines("/proc/stat"):
        key, *fields = line.split()
        if key.startswith("cpu") and key[3:].isdigit():
            times = list(map(int, fields[:8]))
            cores[key] = (sum(times), sum(times[3:5]))
    net = traffic()
    return cores, [sum(s[i] for s in net) for i in (0, 8)] if net else []


# Verilen kalıba uyan dosyaların sayısını, boyutunu ve son tarihini bulur. Klasöre erişim yoksa
# durumu bilinmiyor diye boş bırakır.
# Çağıran: sample.
def storage(folder, pattern):
    try:
        files = [p.stat() for p in folder.glob(pattern) if not p.is_symlink() and p.is_file()]
        return {
            "count": len(files),
            "size": sum(f.st_size for f in files),
            "last": max((f.st_mtime for f in files), default=None),
        }
    except OSError:
        return None


# Disk, bellek, işlemci, ağ, yedek ve veritabanı süresini tek sözlükte toplar. Kısa bekleme
# içerdiği için olay döngüsünün dışında çağrılmalıdır.
# Çağıran: cogs.dashboard.Dashboard.perform, deploy.monitor.collect.
# Kullandığı: counters, lines, storage.
def sample(folder, latency, timings):
    disk = shutil.disk_usage(folder)
    inode = None
    if hasattr(os, "statvfs"):
        fs = os.statvfs(folder)
        if fs.f_files:
            inode = round(100 * (1 - fs.f_favail / fs.f_files), 1)
    start = time.monotonic()
    before, rx = counters()
    time.sleep(0.2)
    cores, tx = counters()
    elapsed = time.monotonic() - start
    rates = [round(max(0, b - a) / elapsed) for a, b in zip(rx, tx)]
    info = [s.split(":", 1)[1].strip() for s in lines("/proc/cpuinfo") if s.startswith("cpu MHz")]
    cpu = []
    for key, (total, idle) in cores.items():
        t, i = before.get(key, (total, idle))
        busy = round(100 * (1 - (idle - i) / (total - t)), 1) if total > t else None
        idx = int(key[3:])
        cpu.append([idx, busy, info[idx] if idx < len(info) else None])
    mem = {
        s.split(":")[0]: int(s.split()[1]) * 1024
        for s in lines("/proc/meminfo") + lines("/proc/self/status")
        if s.startswith(("MemTotal:", "MemAvailable:", "SwapTotal:", "SwapFree:", "VmRSS:"))
    }
    durations = sorted(timings)
    return {
        "total": disk.total,
        "used": disk.used,
        "free": disk.free,
        "percent": round(100 * disk.used / max(1, disk.used + disk.free), 1),
        "inode": inode,
        "db": storage(folder, "bot.sqlite3*"),
        "logs": storage(folder, "bot.log*"),
        "backups": storage(Path("/var/backups/hasan-basri-bot"), "bot-*.sqlite3"),
        "cpu": cpu,
        "mem": mem,
        "rates": rates,
        "uptime": int(float(boot[0].split()[0])) if (boot := lines("/proc/uptime")) else None,
        "load": [round(x, 2) for x in os.getloadavg()] if hasattr(os, "getloadavg") else [],
        "ping": round(latency * 1000) if math.isfinite(latency) else None,
        "n": len(durations),
        "median": round(statistics.median(durations)) if durations else None,
        "p95": round(durations[math.ceil(0.95 * len(durations)) - 1]) if durations else None,
    }


# Sunucudaki bakım servisine sabit yerel soket üzerinden kod gönderir ve yanıtı okur. Bot sürecinin
# sistem yetkisi almasına gerek kalmaz.
# Çağıran: cogs.dashboard.Dashboard.perform.
async def maintenance(code):
    """Sabit Unix socket dışına istek yapılmaz."""
    async with asyncio.timeout(35):
        reader, writer = await asyncio.open_unix_connection("/run/hasan-basri-stage.sock")
        try:
            writer.write((code + "\n").encode())
            await writer.drain()
            return json.loads(await reader.readline())
        finally:
            writer.close()
            await writer.wait_closed()
