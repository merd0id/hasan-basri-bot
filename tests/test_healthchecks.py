import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import aiohttp
import pytest
from aiohttp import web

from core.bot import Bot
from deploy import monitor as module
from deploy.monitor import Monitor
from services import healthchecks as hc
from services.webhooks import WebhookManager

UUID = "5bf66975-d4c7-4bf5-bcc8-b8d8a82ea278"
URL = hc.HOST + UUID
SITE = "hasanbasribot.merd0id.com"
NOW = 10_000


# Sağlıklı izleme durumunu üretir, test yalnızca bozacağı alanı değiştirir.
# Çağıran: test_bot_outage_stops_only_bot_signal, test_site_outage_stops_only_site_signal,
# test_older_bot_and_empty_state, test_signals_over_http.run.
def state(**changes):
    return {
        "sampled": NOW - 30,
        "unit": {"ActiveState": "active"},
        "performance": {"time": NOW - 30, "online": True},
        "net": {"sampled": NOW - 60, "targets": {SITE: {"ok": True}}},
    } | changes


# Hatalı sinyal adresinin reddedildiğini ve değerinin günlüğe yazılmadığını sınar.
# Kullandığı: services.healthchecks.addresses.
def test_addresses_hide_invalid_values(caplog):
    env = {"HB_PING_VPS": URL, "HB_PING_BOT": "https://example.com/gizli", "HB_PING_SITE": ""}
    assert hc.addresses(env) == {"vps": URL}
    assert "HB_PING_BOT" in caplog.text and "gizli" not in caplog.text
    for bad in (URL + "/fail", URL + "?a=1", URL.replace("https", "http")):
        assert not hc.addresses({"HB_PING_VPS": bad})


# Bot kapanınca VPS ve site sinyallerinin sürdüğünü doğrular.
# Kullandığı: services.healthchecks.healthy, state.
@pytest.mark.parametrize(
    "changes",
    [
        {"sampled": NOW - 600},
        {"unit": {"ActiveState": "failed"}},
        {"performance": {}},
        {"performance": {"time": NOW - 600, "online": True}},
        {"performance": {"time": NOW, "online": False}},
    ],
)
def test_bot_outage_stops_only_bot_signal(changes):
    assert hc.healthy(state(**changes), SITE, NOW) == {"vps": True, "bot": False, "site": True}


# Site hatasının bot sinyalini durdurmadığını doğrular.
# Kullandığı: services.healthchecks.healthy, state.
@pytest.mark.parametrize(
    "net",
    [
        {},
        {"sampled": NOW - 600, "targets": {SITE: {"ok": True}}},
        {"sampled": NOW, "targets": {SITE: {"ok": False}}},
        {"sampled": NOW, "targets": {SITE: {"ok": True, "skipped": True}}},
    ],
)
def test_site_outage_stops_only_site_signal(net):
    assert hc.healthy(state(net=net), SITE, NOW) == {"vps": True, "bot": True, "site": False}


# Eski biçimli veya henüz boş durum dosyasının doğru yorumlandığını sınar.
# Kullandığı: services.healthchecks.healthy, state.
def test_older_bot_and_empty_state():
    assert hc.healthy(state(performance={"time": NOW}), SITE, NOW)["bot"]
    assert hc.healthy({}, None, NOW) == {"vps": True, "bot": False, "site": False}


# Başarısız yedek sinyalinin teslim edilene kadar saklandığını sınar.
def test_signals_over_http(caplog):
    """Gerçek HTTP yanıtları. Silinmiş kontrol 200 dönse de teslim sayılmaz."""
    seen = []
    reply = {"text": "OK"}

    # Gelen sinyal adresini kaydedip seçilen yanıtı veren yerel sunucudur.
    # Çağıran: test_signals_over_http.run.
    async def handler(request):
        seen.append(request.path)
        return web.Response(text=reply["text"])

    # Sinyalleri başarılı, silinmiş ve kapalı hedefe gönderir.
    # Çağıran: test_signals_over_http.
    # Kullandığı: test_signals_over_http.handler, services.healthchecks.Pinger, state,
    # services.healthchecks.Pinger.beat.
    async def run():
        app = web.Application()
        app.router.add_post("/{path:.*}", handler)
        runner = web.AppRunner(app)
        await runner.setup()
        listener = web.TCPSite(runner, "127.0.0.1", 0)
        await listener.start()
        base = f"http://127.0.0.1:{runner.addresses[0][1]}/"
        try:
            async with aiohttp.ClientSession() as session:
                pinger = hc.Pinger(session, {k: base + k for k in hc.KEYS})
                data = state(backup_ping="exit-code")
                assert await pinger.beat(data, SITE, NOW)
                assert sorted(seen) == ["/backup/fail", "/bot", "/site", "/vps"]
                assert "backup_ping" not in data
                reply["text"] = "OK (not found)"
                data["backup_ping"] = "success"
                for _ in range(2):
                    assert not await pinger.beat(data, SITE, NOW)
                assert data["backup_ping"] == "success"
                reply["text"] = "OK"
                assert await pinger.beat(data, SITE, NOW)
        finally:
            await runner.cleanup()
        # Sunucu kapalı. Hata izleyiciyi durdurmamalı.
        async with aiohttp.ClientSession() as session:
            assert not await hc.Pinger(session, {"vps": base}).send("vps")

    asyncio.run(run())
    assert caplog.text.count("iletilemedi • backup") == 1
    assert "127.0.0.1" not in caplog.text


# Yedek sonucunun dış izleme açıkken gönderilmek üzere kaydedildiğini doğrular.
# Kullandığı: services.healthchecks.Pinger.
def test_backup_result_is_kept_for_delivery(tmp_path, monkeypatch):
    monkeypatch.setattr(module, "STATE", tmp_path / "state")
    monkeypatch.setattr(module, "SOCKET", tmp_path / "socket")
    monkeypatch.setattr(module, "collect", lambda: (1, 2, {}, "boot", {}))
    monkeypatch.setattr(module, "failures", AsyncMock(return_value=[]))
    unit = {
        "ActiveState": "inactive",
        "Result": "exit-code",
        "ExecMainExitTimestampMonotonic": "5000000",
    }
    monkeypatch.setattr(module, "unit", AsyncMock(return_value=unit))

    # Tek izleme turunu çalıştırıp yazılan durum dosyasını okur.
    # Çağıran: test_backup_result_is_kept_for_delivery.
    # Kullandığı: deploy.monitor.Monitor, services.webhooks.WebhookManager.
    async def run(pinger):
        watch = Monitor({}, WebhookManager(Mock(), {}), pinger=pinger)
        await watch.tick()
        return json.loads((tmp_path / "state").read_text())

    assert asyncio.run(run(hc.Pinger(Mock(), {"backup": URL})))["backup_ping"] == "exit-code"
    assert "backup_ping" not in asyncio.run(run(None))


# Botun performans dosyasında Discord bağlantı durumunu doğru yazdığını sınar.
# Kullandığı: core.bot.Bot.heartbeat, core.bot.Bot.
@pytest.mark.parametrize("connected", [set(), {1}])
def test_bot_reports_gateway(tmp_path, monkeypatch, connected):
    monkeypatch.setenv("RUNTIME_DIRECTORY", "/run/hb-ready")
    monkeypatch.setattr("core.bot.Path", lambda p: tmp_path / p.rsplit("/", 1)[1])
    bot = SimpleNamespace(availability=Mock(connected=connected), timings=[5])
    asyncio.run(Bot.heartbeat.coro(bot))
    perf = json.loads((tmp_path / "performance.json").read_text())
    assert perf["online"] is bool(connected) and perf["median"] == 5
