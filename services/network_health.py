"""Ağ yoklamaları ve bağlantı geçmişi. Yanıt gövdesi, IP adresi ve kullanıcı verisi saklanmaz."""

import asyncio
import re
import ssl
import time
from urllib.parse import urlsplit

from services.system_health import lines, traffic

DNS = "DNS"
API = "Discord API"
API_URL = "https://discord.com/api/v10/gateway"
TIMEOUT = 8
FAILURES = 3
CERT_DAYS = (10, 3)
# Yüzde olarak yeniden gönderilen TCP segmenti, SYN tekrarları hariç. Düşük trafikte tek
# kayıp bile oranı şişirir.
LOSS = [10, 25]
MIN_SEGMENTS = 500


# Yoklanacak adresleri ortam ayarından okuyup sıkı biçimde doğrular. İzleme servisi yanlış ayarla
# rastgele adreslere istek göndermesin diye vardır.
# Çağıran: deploy.monitor.main.
def targets(text: str) -> dict[str, str]:
    """HB_PROBE_URLS içindeki en fazla beş HTTPS adresi. Etiket adres ve yoldur."""
    result = {}
    for url in text.split():
        parts = urlsplit(url)
        if (
            parts.scheme != "https"
            or not re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", parts.netloc)
            or not re.fullmatch(r"[\w./-]*", parts.path, re.ASCII)
            or parts.query
            or parts.fragment
        ):
            raise ValueError("HB_PROBE_URLS yalnızca sorgusuz HTTPS adresleri kabul eder.")
        result[parts.netloc + parts.path.rstrip("/")] = url
    if len(result) > 5:
        raise ValueError("HB_PROBE_URLS en fazla beş adres alır.")
    return result


# Alan adını çözmeyi dener ve süresini ölçer. probe önce bunu çağırır, çünkü DNS bozuksa diğer
# sonuçlar anlamsızdır.
# Çağıran: probe.
async def resolve(host: str) -> dict:
    start = time.monotonic()
    try:
        async with asyncio.timeout(TIMEOUT):
            await asyncio.get_running_loop().getaddrinfo(host, 443)
    except TimeoutError:
        return {"ok": False, "ms": None, "why": "Zaman aşımı"}
    except OSError:
        return {"ok": False, "ms": None, "why": "Ad çözümlenemedi"}
    return {"ok": True, "ms": round((time.monotonic() - start) * 1000)}


# HTTPS bağlantısını elle kurup yalnızca ilk yanıt satırını okur. Süreyi, durum kodunu ve
# sertifikanın kalan gününü aynı sonuçta döndürür.
# Çağıran: probe.
async def fetch(url: str, limit: int = 400, context: ssl.SSLContext | None = None) -> dict:
    """Her seferinde yeni bağlantı kur. Süre TCP, TLS ve ilk yanıt satırını kapsar."""
    parts = urlsplit(url)
    result = {"ok": False, "ms": None}
    start = time.monotonic()
    writer = None
    try:
        async with asyncio.timeout(TIMEOUT):
            reader, writer = await asyncio.open_connection(
                parts.hostname,
                parts.port or 443,
                ssl=context or ssl.create_default_context(),
                happy_eyeballs_delay=0.25,
            )
            cert = writer.get_extra_info("peercert") or {}
            if "notAfter" in cert:
                left = ssl.cert_time_to_seconds(cert["notAfter"]) - time.time()
                result["cert"] = int(left // 86400)
            writer.write(
                (
                    f"GET {parts.path or '/'} HTTP/1.1\r\nHost: {parts.netloc}\r\n"
                    "User-Agent: hb-monitor\r\nAccept: */*\r\nConnection: close\r\n\r\n"
                ).encode()
            )
            await writer.drain()
            match = re.match(rb"HTTP/1\.[01] (\d{3})\b", await reader.readline())
        if not match:
            return result | {"why": "Geçersiz yanıt"}
        code = int(match[1])
        result["ms"] = round((time.monotonic() - start) * 1000)
        return result | ({"ok": True} if code < limit else {"why": f"HTTP {code}"})
    except TimeoutError:
        return result | {"why": "Zaman aşımı"}
    except ssl.SSLCertVerificationError:
        return result | {"why": "Sertifika geçersiz"}
    except (OSError, ValueError):
        return result | {"why": "Bağlantı kurulamadı"}
    finally:
        if writer:
            # Karşı tarafın TLS kapanışını bekleme. Yoklama yalnızca ilk satırı okur.
            writer.transport.abort()


# DNS, Discord ve ayarlı adresleri birlikte yoklar. İzleme servisi her turda bu sonucu judge ve
# record işlevlerine verir.
# Çağıran: deploy.monitor.Monitor.network.
# Kullandığı: resolve, fetch.
async def probe(urls: dict[str, str]) -> dict[str, dict]:
    """DNS çalışmıyorsa diğer hedefler ayrı arıza sayılmaz."""
    dns = await resolve("discord.com")
    if not dns["ok"]:
        return {DNS: dns}
    # Discord 4xx yanıtı da ağın ve API'nin ulaşılabilir olduğunu gösterir.
    rows = await asyncio.gather(fetch(API_URL, 500), *(fetch(url) for url in urls.values()))
    return {DNS: dns, **dict(zip([API, *urls], rows, strict=True))}


# Linux ağ sayaçlarını okur. Başka işletim sisteminde veya dosya eksikse boş döner, izleme
# çalışmayı sürdürür.
# Çağıran: deploy.monitor.Monitor.network.
# Kullandığı: services.system_health.lines, services.system_health.traffic.
def counters() -> dict | None:
    """Açılıştan beri artan bağlantı sayaçları."""
    tcp = [s.split()[1:] for s in lines("/proc/net/snmp") if s.startswith("Tcp:")]
    links = traffic()
    if len(tcp) != 2 or not links:
        return None
    named = dict(zip(*tcp, strict=False))
    # Port taraması ve yanıtsız adresler yalnızca SYN tekrarını artırır, hattaki kaybı göstermez.
    # Sayaç yoksa sıfır kalır ve bütün tekrarlar sayılır.
    extra = [s.split()[1:] for s in lines("/proc/net/netstat") if s.startswith("TcpExt:")]
    syn = dict(zip(*extra, strict=False)).get("TCPSynRetrans", 0) if len(extra) == 2 else 0
    return {
        "rx": sum(r[0] for r in links),
        "tx": sum(r[8] for r in links),
        "faults": sum(r[2] + r[3] + r[10] + r[11] for r in links),
        "sent": int(named["OutSegs"]),
        "again": int(named["RetransSegs"]),
        "syn": int(syn),
    }


# İki okuma arasındaki farktan hız ve yeniden gönderim oranı hesaplar. Az trafikte oran yanıltıcı
# olacağı için kayıp alanı boş kalır.
# Çağıran: deploy.monitor.Monitor.network.
def flow(before: dict | None, after: dict | None, seconds: float) -> dict:
    """İki sayaç arasındaki hız ve kayıp. Sayaç sıfırlandıysa bu aralığı atla."""
    if not before or not after or seconds <= 0 or any(after[k] < before[k] for k in after):
        return {}
    diff = {k: after[k] - before[k] for k in after}
    result = {
        "rx": round(diff["rx"] / seconds),
        "tx": round(diff["tx"] / seconds),
        "faults": diff["faults"],
        "loss": None,
    }
    if diff["sent"] >= MIN_SEGMENTS:
        # İki dosya art arda okunduğu için SYN farkı toplamı az da olsa geçebilir.
        again = max(0, diff["again"] - diff["syn"])
        result["loss"] = round(min(100, 100 * again / diff["sent"]), 2)
    return result


# Kesinti süresini dakika veya saat olarak yazar. judge geri dönüş bildiriminde kullanır.
# Çağıran: judge.
def length(seconds: int) -> str:
    minutes = max(1, round(seconds / 60))
    hours, minutes = divmod(minutes, 60)
    return f"{hours} sa {minutes} dk" if hours else f"{minutes} dk"


# Yoklama sonuçlarını önceki durumla karşılaştırıp bildirim listesi üretir. Tek seferlik aksama
# kanalda alarm oluşturmaz.
# Çağıran: deploy.monitor.Monitor.network.
# Kullandığı: length.
def judge(net: dict, results: dict[str, dict], names: list[str], now: int) -> list[list]:
    """Üç ardışık hatada bir uyarı, iki ardışık başarıda süreyle birlikte dönüş bildirimi."""
    events = []
    rows = net.setdefault("targets", {})
    for old in set(rows) - set(names):
        del rows[old]
    for name in set(rows) - set(results):
        # DNS kesintisinde diğer hedeflerin son sonucu güncelmiş gibi görünmesin.
        rows[name]["skipped"] = True
    for name, result in results.items():
        row = rows.setdefault(name, {"streak": 0})
        same = row.get("ok") == result["ok"]
        row["streak"] = min(FAILURES, row["streak"] + 1) if same else 1
        if not same:
            row["since"] = now
        row.pop("skipped", None)
        row.update(ok=result["ok"], ms=result["ms"], why=result.get("why", ""))
        if not result["ok"] and not row.get("down") and row["streak"] >= FAILURES:
            row["down"] = row["since"]
            events.append(["🔴 " + name + " yanıt vermiyor", f"{row['why']} · Üç ardışık deneme"])
        elif result["ok"] and row.get("down") and row["streak"] >= 2:
            down = row.pop("down")
            events.append(
                ["🟢 " + name + " geri geldi", f"Kesinti · {length(row['since'] - down)}"]
            )
        if (days := result.get("cert")) is not None and name != API:
            row["cert"] = days
            level = sum(days < limit for limit in CERT_DAYS)
            if level > row.get("warned", 0):
                events.append(
                    [
                        ("🔴 " if level == 2 else "🟠 ") + name + " sertifikası bitiyor",
                        f"Kalan süre · {max(0, days)} gün. Otomatik yenilemeyi kontrol et.",
                    ]
                )
            row["warned"] = level
    return events


# Sonuçları beş dakikalık satırlarda toplar ve 24 saatten eskisini atar. Panel grafiği her ölçümü
# ayrı saklamadan çizilir.
# Çağıran: deploy.monitor.Monitor.network.
def record(net: dict, now: int, results: dict[str, dict], rates: dict) -> None:
    """Son 24 saat için beş dakikalık toplamlar. Süre yalnızca başarılı API yanıtından alınır."""
    slot = now // 300
    history = net.setdefault("history", [])
    if history and history[-1][0] > slot:
        history.clear()
    if not history or history[-1][0] != slot:
        history.append([slot, 0, 0, 0, 0, 0, 0, 0])
    row = history[-1]
    row[1] += 1
    row[2] += all(r["ok"] for r in results.values())
    api = results.get(API, {})
    if api.get("ok"):
        row[3] += 1
        row[4] += api["ms"]
    if rates:
        row[5] += 1
        row[6] += rates["rx"]
        row[7] += rates["tx"]
    history[:] = [v for v in history if v[0] > slot - 288]


# Hedeflerin durumunu, çalışma oranını ve grafik noktalarını hazırlar. Web paneli ve Discord aynı
# hesaplanmış veriyi gösterir.
# Çağıran: deploy.monitor.Monitor.command, deploy.monitor.Monitor.tick, brief.
def summary(net: dict) -> dict:
    """Panel ve Discord kartının ortak görünümü."""
    history = net.get("history", [])
    checks = sum(r[1] for r in history)
    return {
        "targets": [
            [
                name,
                None if r.get("skipped") else r["ok"],
                r["ms"],
                r["why"],
                r.get("cert"),
                r.get("down"),
            ]
            for name, r in net.get("targets", {}).items()
        ],
        "uptime": round(100 * sum(r[2] for r in history) / checks, 2) if checks else None,
        "flow": net.get("flow", {}),
        "sampled": net.get("sampled"),
        "history": [
            [
                slot * 300,
                round(ms / good) if good else None,
                round(rx / n) if n else None,
                round(tx / n) if n else None,
            ]
            for slot, _, _, good, ms, n, rx, tx in history
        ],
    }


# Ağın başarı oranını ve API süresini tek satıra indirir. Günlük sistem özeti ölçüm varsa bu satırı
# ekler.
# Çağıran: services.health_history.daily.
# Kullandığı: summary.
def brief(net: dict) -> str:
    """Günlük özetin ağ satırı."""
    data = summary(net)
    if data["uptime"] is None:
        return ""
    times = [r[1] for r in data["history"] if r[1] is not None]
    speed = f"  ·  Discord API ortalama {sum(times) / len(times):.0f} ms" if times else ""
    return f"Ağ  ·  Başarılı kontrol %{data['uptime']:.2f}{speed}"
