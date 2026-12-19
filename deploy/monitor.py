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
from services.system_health import sample
from services.webhooks import ROUTES, Event, Target, WebhookManager

DEFAULT = {"cpu": [80, 95], "ram": [80, 95], "disk": [80, 90]}
LABEL = {"cpu": "CPU", "ram": "RAM", "disk": "Veri diski", "backup_disk": "Yedek diski"}
STATE = Path("/var/lib/hb-monitor/state.json")
SOCKET = Path("/run/hb-monitor/control.sock")
SIGNALS = Path("/run/hb-signals/counts.json")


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


def observe(state: dict, metrics: dict, service: dict, boot: str, signals: dict, now: int) -> list:
    events = []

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


async def unit(name: str) -> dict:
    process = await asyncio.create_subprocess_exec(
        "systemctl",
        "show",
        name,
        "-p",
        "ActiveState,Result,InvocationID,NRestarts,ExecMainExitTimestampMonotonic",
        stdout=asyncio.subprocess.PIPE,
    )
    try:
        out, _ = await asyncio.wait_for(process.communicate(), 5)
    except TimeoutError:
        process.kill()
        await process.wait()
        raise
    if process.returncode:
        raise OSError("systemctl")
    return dict(line.split("=", 1) for line in out.decode().splitlines() if "=" in line)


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


def write(state: dict) -> None:
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state))
    tmp.replace(STATE)


class Monitor:
    def __init__(self, state: dict, hooks: WebhookManager):
        self.state = state
        self.hooks = hooks
        self.tests = {}
        self.pending = state.setdefault("pending", [])
        for key, target in hooks.targets.items():
            target.enabled = state.get("enabled", {}).get(key, target.enabled)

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
        }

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
            if backup["Result"] == "success":
                s["success"] = int(now - time.monotonic() + int(stamp) / 1e6)
                s.pop("stale", None)
            events.append(["backup", "💾 Yedekleme sonucu", status(backup["Result"]), now])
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
        # Son 40 servis ve yedek sonucunu sakla. Webhook adreslerini kaydetme.
        for category, title, body, ts in events:
            if category == "backup" or "Bot servisi" in title or "VPS yeniden" in title:
                s["timeline"] = (s.get("timeline", []) + [[ts, title, body]])[-40:]
        for entry in events:
            target = self.hooks.targets.get(entry[0])
            if target and target.enabled:
                self.pending.append(entry)
        self.pending[:] = [r for r in self.pending if now - r[3] < 86400][-200:]
        write(s)

    async def deliver(self) -> None:
        while True:
            for row in list(self.pending):
                if row not in self.pending:
                    continue
                key, title, body, stamp = row
                event = Event(
                    title, f"{body}\n<t:{stamp}:F>", 0xDF5757 if "🔴" in title else 0x7284EA
                )
                status = await self.hooks.send(key, event)
                if status not in ("limited", "retry") and row in self.pending:
                    self.pending.remove(row)
                    write(self.state)
            await asyncio.sleep(30)

    async def run(self) -> None:
        SOCKET.unlink(missing_ok=True)
        server = await asyncio.start_unix_server(self.handle, path=SOCKET, limit=1024)
        SOCKET.chmod(0o660)
        async with server, asyncio.TaskGroup() as group:
            group.create_task(self.deliver())
            while True:
                try:
                    await self.tick()
                except (OSError, ValueError, KeyError, TimeoutError) as exc:
                    logging.getLogger(__name__).warning("Ölçüm alınamadı • %s", type(exc).__name__)
                await asyncio.sleep(30)


async def main() -> None:
    logging.basicConfig(level=logging.INFO)
    targets = {}
    for key, (_, label) in ROUTES.items():
        if key == "development":
            continue
        prefix = "HB_" + key.upper()
        if url := os.getenv(prefix + "_WEBHOOK"):
            targets[key] = Target(
                url,
                os.getenv(prefix + "_NAME", "Hasan Basri • " + label),
                os.getenv(prefix + "_AVATAR", ""),
                os.getenv(prefix + "_ENABLED") == "1",
            )
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    async with aiohttp.ClientSession() as session:
        await Monitor(state, WebhookManager(session, targets)).run()


if __name__ == "__main__":
    asyncio.run(main())
