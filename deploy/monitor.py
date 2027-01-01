"""Bot, Gateway ve canlı SQLite dosyasından bağımsız Linux izleyicisi."""

import asyncio
import json
import logging
import os
import time
from pathlib import Path

import aiohttp

from services.health_history import chart, daily, forecast, status
from services.health_history import record as record_sample
from services.healthchecks import INTERVAL, Pinger, addresses
from services.network_health import API, DNS, LOSS, counters, flow, judge, probe, summary, targets
from services.network_health import record as record_network
from services.system_health import lines, sample
from services.webhooks import ROUTES, Event, Target, WebhookManager

DEFAULT = {"cpu": [80, 95], "ram": [80, 95], "disk": [80, 90]}
LABEL = {"cpu": "CPU", "ram": "RAM", "disk": "Veri diski", "backup_disk": "Yedek diski"}
# Bu servislerin sonucu ayrı izlenir. İkinci bir genel uyarı gönderme.
WATCHED = {"hasan-basri-bot.service", "hasan-basri-backup.service"}
BACKUP_DONE = "💾 Yedekleme sonucu"
STATE = Path("/var/lib/hb-monitor/state.json")
SOCKET = Path("/run/hb-monitor/control.sock")
SIGNALS = Path("/run/hb-signals/counts.json")


# Kaynak kullanımının uyarı düzeyini üç ardışık ölçümle değiştirir. Kısa dalgalanmalar tekrar
# tekrar bildirim üretmez.
# Çağıran: observe, Monitor.network.
def alarm(state: dict, key: str, value: float, limits: list[int], now: int) -> str:
    """Üç ardışık örnek, beş puan histerezis ve aynı uyarı için 15 dk bekleme."""
    row = state.setdefault(key, {"level": 0})
    old = row["level"]
    warn, critical = limits
    level = 2 if value >= critical else 1 if value >= warn else 0
    if old and level < old and value > limits[old - 1] - 5:
        level = old
    if row.get("candidate") != level:
        row.update(candidate=level, count=0)
    row["count"] = min(3, row["count"] + 1)
    if level == old or row["count"] < 3:
        return ""
    if level == 1 and old == 0 and now - row.get("warn", -900) < 900:
        return ""
    row["level"] = level
    if level == 1:
        row["warn"] = now
    return ["🟢 Normal", "🟠 Uyarı", "🔴 Kritik"][level]


# Yeni kaynak, servis ve hata ölçümlerini önceki durumla karşılaştırır. Yalnızca haber verilmesi
# gereken değişiklikleri döndürür.
# Çağıran: Monitor.tick.
# Kullandığı: alarm, services.health_history.status.
def observe(state: dict, metrics: dict, service: dict, boot: str, signals: dict, now: int) -> list:
    events = []

    # Tek uyarıyı hedefi, başlığı, açıklaması ve zamanıyla olay listesine ekler.
    # Çağıran: observe.
    def add(key, title, body):
        events.append([key, title, body, now])

    if state.get("boot", boot) != boot:
        add("system", "🔄 VPS yeniden başladı", "Yeni sistem açılışı algılandı.")
        state.pop("signals", None)
    state["boot"] = boot
    for name, value in metrics.items():
        limits = state.get("limits", {}).get(
            "disk" if name == "backup_disk" else name, DEFAULT.get(name, DEFAULT["disk"])
        )
        level = alarm(state.setdefault("alarms", {}), name, value, limits, now)
        if level:
            add(
                "system",
                level + " · " + LABEL[name],
                f"Kullanım %{value:.1f} · Eşikler %{limits[0]} / %{limits[1]}",
            )
    last = state.get("unit", {})
    active = service["ActiveState"]
    if (
        service.get("Result") != "success"
        and service.get("Result")
        and (last.get("Result"), last.get("NRestarts"))
        != (service["Result"], service.get("NRestarts"))
    ):
        add("system", "🔴 Bot servis hatası", status(service["Result"]))
    elif active != "active" and active != last.get("ActiveState"):
        add("system", "🟠 Bot servisi çalışmıyor", status(active))
    elif (
        active == "active"
        and last
        and (
            last.get("ActiveState") != "active"
            or last.get("InvocationID") != service.get("InvocationID")
            or last.get("NRestarts") != service.get("NRestarts")
        )
    ):
        add("system", "🟢 Bot servisi tekrar aktif", "Yeni servis oturumu.")
    state["unit"] = service
    if signals:
        for key, label in (
            ("ssh", "Başarısız SSH girişleri"),
            ("db", "SQLite hatası"),
            ("error", "Kritik uygulama hatası"),
        ):
            count = signals.get(key, 0)
            limits = state.setdefault("last_signal", {})
            if count >= (5 if key == "ssh" else 1) and now - limits.get(key, 0) >= 900:
                add(
                    "security" if key == "ssh" else "system", label, f"Son 5 dakika · {count} kayıt"
                )
                limits[key] = now
    return events


# Yeni başarısız servisleri ve bellek yetersizliğinden kapanan süreçleri bulur. İlk ölçümde geçmiş
# olayları bildirmez.
# Çağıran: Monitor.tick.
def host(state: dict, failed: list[str], kills: int | None, boot: str, now: int) -> list:
    """Yeni başarısız servisler ve çekirdeğin bellek yetersizliğinde kapattığı süreçler."""
    events = []
    failed = sorted(set(failed) - WATCHED)
    if new := [name for name in failed if name not in state.get("failed", [])]:
        events.append(["system", "🔴 Servis başarısız", ", ".join(new)[:1000], now])
    state["failed"] = failed
    if kills is not None:
        old = state.get("oom")
        # Sayaç her açılışta sıfırdan başlar. İlk ölçümde geçmiş olaylar bildirilmez.
        if old and old[0] == boot and kills > old[1]:
            events.append(
                [
                    "system",
                    "🔴 Bellek yetersiz",
                    f"Linux {kills - old[1]} süreci kapattı. RAM kullanımını kontrol et.",
                    now,
                ]
            )
        state["oom"] = [boot, kills]
    return events


# Servis komutunu beş saniye sınırıyla çalıştırır. Yanıt vermezse süreci kapatıp hatayı çağırana
# bildirir.
# Çağıran: unit, failures.
async def systemctl(*args: str) -> str:
    process = await asyncio.create_subprocess_exec(
        "systemctl", *args, stdout=asyncio.subprocess.PIPE
    )
    try:
        out, _ = await asyncio.wait_for(process.communicate(), 5)
    except TimeoutError:
        process.kill()
        await process.wait()
        raise
    if process.returncode:
        raise OSError("systemctl")
    return out.decode()


# Tek servisin durumunu ve son sonucunu sözlük olarak okur.
# Çağıran: Monitor.tick.
# Kullandığı: systemctl.
async def unit(name: str) -> dict:
    out = await systemctl(
        "show",
        name,
        "-p",
        "ActiveState,Result,InvocationID,NRestarts,ExecMainExitTimestampMonotonic",
    )
    return dict(line.split("=", 1) for line in out.splitlines() if "=" in line)


# Başarısız durumdaki systemd birimlerinin adlarını listeler.
# Çağıran: Monitor.tick.
# Kullandığı: systemctl.
async def failures() -> list[str]:
    out = await systemctl("list-units", "--state=failed", "--plain", "--no-legend", "--no-pager")
    return [line.split()[0] for line in out.splitlines() if line.strip()]


# Çekirdeğin bellek yetersizliğinde kapattığı süreç sayacını okur.
# Çağıran: Monitor.tick.
# Kullandığı: services.system_health.lines.
def oom_kills() -> int | None:
    rows = [s.split() for s in lines("/proc/vmstat") if s.startswith("oom_kill ")]
    return int(rows[0][1]) if rows else None


# CPU, RAM, disk, açılış kimliği ve hata sayaçlarını toplar. Dosya okumaları izleme döngüsünü
# bekletmesin diye ayrı iş parçacığında çağrılır.
# Çağıran: Monitor.tick.
# Kullandığı: services.system_health.sample.
def collect() -> tuple:
    report = sample(Path("/var/lib"), float("nan"), [])
    cpu = [v for _, v, _ in report["cpu"] if v is not None]
    mem = report["mem"]
    values = {"ram": 100 * (1 - mem["MemAvailable"] / mem["MemTotal"]), "disk": report["percent"]}
    if cpu:
        values["cpu"] = sum(cpu) / len(cpu)
    if Path("/var/backups").stat().st_dev != Path("/var/lib").stat().st_dev:
        values["backup_disk"] = sample(Path("/var/backups"), float("nan"), [])["percent"]
    signals = {}
    if SIGNALS.exists() and time.time() - SIGNALS.stat().st_mtime < 100:
        signals = json.loads(SIGNALS.read_text())
    return (
        report["free"],
        report["total"],
        values,
        Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
        signals,
    )


# İzleme durumunu geçici dosya üzerinden kaydeder. Yazma yarıda kalsa da önceki sağlam dosya durur.
# Çağıran: Monitor.command, Monitor.network, Monitor.tick, Monitor.deliver ve 1 yer daha.
def write(state: dict) -> None:
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state))
    tmp.replace(STATE)


# Bot kapalıyken de sunucu durumunu izleyen servistir. Uyarıları webhook ile yollar, bot
# komutlarına yerel bağlantıdan yanıt verir.
# Kullanan: main.
class Monitor:
    # Kaydedilmiş durumu, webhook hedeflerini ve dış sinyal göndericisini bağlar.
    def __init__(
        self,
        state: dict,
        hooks: WebhookManager,
        urls: dict[str, str] | None = None,
        pinger: Pinger | None = None,
    ):
        self.state = state
        self.urls = urls or {}
        self.pinger = pinger
        self.links = None
        self.hooks = hooks
        self.tests = {}
        self.pending = state.setdefault("pending", [])
        for key, target in hooks.targets.items():
            target.enabled = state.get("enabled", {}).get(key, target.enabled)

    # Kurucunun eşik, açma-kapama, test ve durum isteklerini uygular. Panele webhook adreslerini
    # vermez.
    # Çağıran: Monitor.handle.
    # Kullandığı: cogs.rooms.RoomControls.blocked, write, services.health_history.forecast,
    # services.health_history.chart, services.network_health.summary.
    async def command(self, data: dict) -> dict:
        action = data["action"]
        key = data.get("key")
        if action == "threshold":
            warn, critical = data["warn"], data["critical"]
            if (
                key not in DEFAULT
                or type(warn) != int
                or type(critical) != int
                or not 0 < warn < critical <= 100
            ):
                raise ValueError
            self.state.setdefault("limits", {})[key] = [warn, critical]
            self.state.get("alarms", {}).pop(key, None)
        elif action == "toggle":
            target = self.hooks.targets[key]
            if type(data["enabled"]) != bool:
                raise ValueError
            if target.enabled == data["enabled"] and not target.blocked:
                raise ValueError
            target.enabled = data["enabled"]
            if key == "system":
                self.state["alarms"] = {}
            target.blocked = False
            self.state.setdefault("enabled", {})[key] = target.enabled
            self.pending[:] = [r for r in self.pending if r[0] != key]
        elif action == "test":
            if key not in self.hooks.targets or self.tests.get(key, 0) > time.monotonic():
                raise ValueError
            self.tests[key] = time.monotonic() + 60
            return {"result": await self.hooks.test(key)}
        elif action != "status":
            raise ValueError
        if action != "status":
            write(self.state)
            logging.getLogger(__name__).info("Kontrol • %s • %s", action, key)
        return {
            "limits": DEFAULT | self.state.get("limits", {}),
            "targets": {
                k: "blocked" if t.blocked else "on" if t.enabled else "off"
                for k, t in self.hooks.targets.items()
            },
            "free": self.state.get("free"),
            "total": self.state.get("capacity"),
            "forecast": forecast(self.state),
            "history": chart(self.state),
            "timeline": self.state.get("timeline", []),
            "performance": self.state.get("performance", {}),
            "metrics": self.state.get("metrics", {}),
            "sampled": self.state.get("sampled"),
            "backup": self.state.get("backup_status", "—"),
            "success": self.state.get("success"),
            "service": self.state.get("unit", {}).get("ActiveState", "—"),
            "queue": len(self.pending),
            "signals": self.state.get("signals", False),
            "network": summary(self.state.get("net", {})),
            "failed": self.state.get("failed", []),
            "reboot": self.state.get("reboot", False),
        }

    # Yerel bağlantıdan tek isteği okuyup command sonucunu döndürür. Hatalı istek servisi
    # durdurmaz.
    # Çağıran: Monitor.run.
    # Kullandığı: Monitor.command.
    async def handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            try:
                request = json.loads(await asyncio.wait_for(reader.readline(), 3))
                result = await self.command(request)
            except (OSError, ValueError, TypeError, KeyError, TimeoutError):
                result = {"error": True}
            writer.write(json.dumps(result).encode() + b"\n")
            await writer.drain()
        finally:
            writer.close()

    # Uyarıları yalnızca açık hedefler için gönderim kuyruğuna alır.
    # Çağıran: Monitor.network, Monitor.tick.
    def publish(self, events: list, now: int) -> None:
        """Yalnızca açık hedefler için kuyruğa al. Kuyruk 24 saat ve 200 kayıtla sınırlı."""
        for entry in events:
            target = self.hooks.targets.get(entry[0])
            if target and target.enabled:
                self.pending.append(entry)
        self.pending[:] = [r for r in self.pending if now - r[3] < 86400][-200:]

    # Paneldeki olay geçmişine kısa kayıt ekler ve yalnızca son kırkını tutar.
    # Çağıran: Monitor.network, Monitor.tick.
    def remember(self, title: str, body: str, now: int) -> None:
        """Son 40 olayı sakla. Webhook adreslerini kaydetme."""
        self.state["timeline"] = (self.state.get("timeline", []) + [[now, title, body]])[-40:]

    # Site, DNS, Discord ve TCP kaybını ölçer, sorun değişince uyarı üretir.
    # Çağıran: Monitor.watch_network.
    # Kullandığı: services.network_health.probe, services.network_health.counters,
    # services.network_health.flow, services.network_health.judge, Monitor.remember ve 4 yer daha.
    async def network(self) -> None:
        """Yavaş bir yoklama disk ve servis ölçümünü geciktirmesin diye ayrı döngüde çalışır."""
        results = await probe(self.urls)
        now = int(time.time())
        links, stamp = counters(), time.monotonic()
        rates = flow(self.links[0], links, stamp - self.links[1]) if self.links else {}
        self.links = (links, stamp)
        net = self.state.setdefault("net", {})
        found = judge(net, results, [DNS, API, *self.urls], now)
        for title, body in found:
            self.remember(title, body, now)
        if (loss := rates.get("loss")) is not None:
            level = alarm(self.state.setdefault("alarms", {}), "loss", loss, LOSS, now)
            if level:
                found.append(
                    [
                        level + " · TCP yeniden gönderim",
                        f"Oran %{loss:.1f} · Eşikler %{LOSS[0]} / %{LOSS[1]}",
                    ]
                )
        record_network(net, now, results, rates)
        net.update(flow=rates, sampled=now)
        self.publish([["system", title, body, now] for title, body in found], now)
        write(self.state)

    # Ağ yoklamasını dakikada bir çalıştırır. Yavaş bağlantı disk ve servis izlemesini geciktirmez.
    # Çağıran: Monitor.run.
    # Kullandığı: Monitor.network.
    async def watch_network(self) -> None:
        while True:
            try:
                await self.network()
            except (OSError, ValueError, KeyError) as exc:
                logging.getLogger(__name__).warning("Ağ ölçülemedi • %s", type(exc).__name__)
            await asyncio.sleep(60)

    # Kaynak, servis ve yedek durumunu ölçüp geçmişe yazar. Yeni olayları ve günlük raporu kuyruğa
    # verir.
    # Çağıran: Monitor.run.
    # Kullandığı: collect, unit, services.health_history.record, observe, host ve 9 yer daha.
    async def tick(self) -> None:
        free, total, metrics, boot, signals = await asyncio.to_thread(collect)
        service = await unit("hasan-basri-bot.service")
        backup = await unit("hasan-basri-backup.service")
        now = int(time.time())
        s = self.state
        s.update(metrics=metrics, sampled=now, signals=bool(signals))
        record_sample(s, now, metrics, free, total)
        s["performance"] = {}
        try:
            perf = json.loads(Path("/run/hb-ready/performance.json").read_text())
            if 0 <= now - perf["time"] < 95:
                s["performance"] = perf
        except (OSError, ValueError, KeyError, TypeError):
            pass
        events = observe(s, metrics, service, boot, signals, now)
        try:
            events += host(s, await failures(), oom_kills(), boot, now)
        except (OSError, TimeoutError) as exc:
            # Ek denetim yanıt vermese de disk ve yedek uyarıları sürmeli.
            logging.getLogger(__name__).warning("Servisler okunamadı • %s", type(exc).__name__)
        s["reboot"] = Path("/run/reboot-required").exists()
        active = self.hooks.targets.get("system")
        marker = SOCKET.with_name("disk-watch")
        if (
            active
            and active.enabled
            and not active.blocked
            and not any(row[0] == "system" for row in self.pending)
        ):
            marker.touch()
        else:
            marker.unlink(missing_ok=True)
        stamp = backup.get("ExecMainExitTimestampMonotonic", "0")
        if stamp != "0" and s.get("backup") != [boot, stamp]:
            s["backup"] = [boot, stamp]
            s["backup_status"] = backup["Result"]
            if self.pinger and "backup" in self.pinger.urls:
                # İletilene kadar durum dosyasında kalır.
                s["backup_ping"] = backup["Result"]
            if backup["Result"] == "success":
                s["success"] = int(now - time.monotonic() + int(stamp) / 1e6)
                s.pop("stale", None)
            events.append(["backup", BACKUP_DONE, status(backup["Result"]), now])
        if now - s.get("success", s.setdefault("started", now)) > 26 * 3600 and not s.get("stale"):
            events.append(
                [
                    "backup",
                    "🔴 Yedek gecikti",
                    "26 saattir başarılı zamanlanmış yedek görülmedi.",
                    now,
                ]
            )
            s["stale"] = True
        if active and active.enabled and not active.blocked and (summary := daily(s, now)):
            events.append(["system", "📊 Günlük VPS raporu", summary, now])
        kept = ("Bot servisi", "VPS yeniden", "Servis başarısız", "Bellek yetersiz")
        for category, title, body, ts in events:
            if category == "backup" or any(part in title for part in kept):
                self.remember(title, body, ts)
        self.publish(events, now)
        write(s)

    # Bekleyen uyarıları Discord'a yollar. Geçici hata alanları sonraki deneme için kuyrukta tutar.
    # Çağıran: Monitor.run.
    # Kullandığı: services.webhooks.Event, services.health_history.status, write.
    async def deliver(self) -> None:
        while True:
            for row in list(self.pending):
                if row not in self.pending:
                    continue
                key, title, body, stamp = row
                ready = key == "backup" and title == BACKUP_DONE and body == status("success")
                event = Event(
                    title,
                    f"{body}\n<t:{stamp}:F>",
                    0xDF5757 if "🔴" in title else 0x7284EA,
                    button=("⬇️ Yedeği indir", f"hb:backup:{stamp}") if ready else None,
                )
                result = await self.hooks.send(key, event)
                if result not in ("limited", "retry") and row in self.pending:
                    self.pending.remove(row)
                    write(self.state)
            await asyncio.sleep(30)

    # Dış izleme hizmetine düzenli yaşam sinyali yollar. Discord kesintisinden ayrı çalıştığı için
    # o sırada da haber verir.
    # Çağıran: Monitor.run.
    # Kullandığı: services.healthchecks.Pinger.beat, write.
    async def ping(self) -> None:
        """Discord kuyruğundan bağımsız çalışır. Discord kesintisi bu sinyalleri durdurmaz."""
        while True:
            # Site kontrolü yalnızca ilk adresi izler. Panel botla birlikte kapanır.
            site = next(iter(self.urls), None)
            try:
                if await self.pinger.beat(self.state, site, int(time.time())):
                    write(self.state)
            except OSError as exc:
                logging.getLogger(__name__).warning(
                    "Sinyal durumu yazılamadı • %s", type(exc).__name__
                )
            await asyncio.sleep(INTERVAL)

    # Yerel bağlantıyı açıp ölçüm, teslim ve ağ döngülerini birlikte yürütür.
    # Kullandığı: Monitor.handle, Monitor.deliver, Monitor.watch_network, Monitor.ping,
    # Monitor.tick.
    async def run(self) -> None:
        SOCKET.unlink(missing_ok=True)
        server = await asyncio.start_unix_server(self.handle, path=SOCKET, limit=1024)
        SOCKET.chmod(0o660)
        async with server, asyncio.TaskGroup() as group:
            group.create_task(self.deliver())
            group.create_task(self.watch_network())
            if self.pinger:
                group.create_task(self.ping())
            while True:
                try:
                    await self.tick()
                except (OSError, ValueError, KeyError, TimeoutError) as exc:
                    logging.getLogger(__name__).warning("Ölçüm alınamadı • %s", type(exc).__name__)
                await asyncio.sleep(30)


# Ortam değişkenlerinden hedefleri okuyup Monitor servisini başlatır. Hatalı site adresi diğer
# izlemeleri kapatmaz.
# Çağıran: modül düzeyi.
# Kullandığı: services.network_health.targets, services.webhooks.Target,
# services.healthchecks.addresses, services.healthchecks.Pinger, Monitor ve 1 yer daha.
async def main() -> None:
    logging.basicConfig(level=logging.INFO)
    try:
        urls = targets(os.getenv("HB_PROBE_URLS", ""))
    except ValueError as exc:
        # Hatalı bir adres yüzünden disk ve servis izlemesi durmamalı.
        logging.getLogger(__name__).error("%s Site kontrolü kapalı.", exc)
        urls = {}
    hooks = {}
    for key, (_, label) in ROUTES.items():
        if key == "development":
            continue
        prefix = "HB_" + key.upper()
        if url := os.getenv(prefix + "_WEBHOOK"):
            hooks[key] = Target(
                url,
                os.getenv(prefix + "_NAME", "Hasan Basri • " + label),
                os.getenv(prefix + "_AVATAR", ""),
                os.getenv(prefix + "_ENABLED") == "1",
            )
    pings = addresses(os.environ)
    if "site" in pings and not urls:
        logging.getLogger(__name__).error("HB_PING_SITE için HB_PROBE_URLS gerekli.")
        del pings["site"]
    if pings:
        logging.getLogger(__name__).info("Healthchecks açık • %s", ", ".join(pings))
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    async with aiohttp.ClientSession() as session:
        pinger = Pinger(session, pings) if pings else None
        await Monitor(state, WebhookManager(session, hooks), urls, pinger).run()


if __name__ == "__main__":
    asyncio.run(main())
