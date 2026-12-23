import asyncio
from unittest.mock import AsyncMock, Mock

import pytest

from deploy.monitor import Monitor, alarm, observe
from deploy.signals import counts
from services.webhooks import Event, Target, WebhookManager

ENDPOINT = "https://discord.com/api/webhooks/" + "1" * 18 + "/" + "x" * 64


# Kaynak uyarılarının üç ölçüm ve geri dönüş payıyla değiştiğini sınar.
# Kullandığı: deploy.monitor.alarm.
def test_limits():
    state = {}
    assert not alarm(state, "cpu", 96, [80, 95], 1000)
    assert not alarm(state, "cpu", 70, [80, 95], 1030)
    for value, expected in ((85, "Uyarı"), (99, "Kritik"), (99, ""), (40, "Normal")):
        for _ in range(3):
            level = alarm(state, "cpu", value, [80, 95], 1100)
        assert expected in level


# VPS, servis ve hata olaylarının bir kez bildirildiğini doğrular.
# Kullandığı: deploy.monitor.observe, deploy.signals.counts.
def test_service_events():
    s = {}
    service = {"ActiveState": "active", "Result": "success", "InvocationID": "a"}
    assert not observe(s, {}, service, "1", {}, 1000)
    restarted = service | {"InvocationID": "b"}
    assert len(observe(s, {}, restarted, "2", {"ssh": 5}, 1100)) == 3
    assert not observe(s, {}, restarted, "2", {"ssh": 6}, 1110)
    assert counts(["Failed password for example"], ["sqlite3.Error: example"]) == {
        "ssh": 1,
        "db": 1,
        "error": 0,
    }


# Webhook adresinin doğrulandığını, gizli kaldığını ve etiket oluşturmadığını sınar.
# Kullandığı: services.webhooks.Target, services.webhooks.Event.payload, services.webhooks.Event.
def test_urls_and_mentions():
    for invalid in (
        ENDPOINT + "?bad",
        ENDPOINT.replace("discord.com", "discord.com.other"),
        ENDPOINT.replace("https", "http"),
    ):
        with pytest.raises(ValueError):
            Target(invalid, "test")
    target = Target(ENDPOINT, "test")
    payload = Event("test", "@everyone " + ENDPOINT).payload(target)
    assert ENDPOINT not in repr(target) + str(payload)
    assert payload["allowed_mentions"] == {"parse": []}


# Geçici gönderim hatalarının denendiğini, kalıcı hatada hedefin kapandığını sınar.
def test_retries(monkeypatch):
    # Sınırlama, sunucu hatası, başarı ve silinmiş webhook yanıtlarını sırayla verir.
    # Çağıran: test_retries.
    # Kullandığı: services.webhooks.WebhookManager, services.webhooks.Target.
    async def run():
        session = Mock()

        # Verilen durum kodunu taşıyan sahte webhook yanıtı kurar.
        # Çağıran: test_retries.run.
        def response(code):
            ctx = AsyncMock()
            ctx.__aenter__.return_value = Mock(
                status=code, headers={}, json=AsyncMock(return_value={"retry_after": 0.01})
            )
            return ctx

        session.post.side_effect = [response(code) for code in [429, 503, 204, 404]]
        hooks = WebhookManager(session, {"system": Target(ENDPOINT, "test")})
        assert await hooks.test("system") == "disabled"
        hooks.targets["system"].enabled = True
        assert await hooks.test("system") == "sent"
        assert await hooks.test("system") == "rejected"
        assert await hooks.test("system") == "disabled"
        assert session.post.call_count == 4
        assert not session.post.call_args.kwargs["allow_redirects"]

    monkeypatch.setattr("services.webhooks.asyncio.sleep", AsyncMock())
    asyncio.run(run())


# İzleme ayarlarının doğrulandığını ve webhook adresinin yanıtta sızmadığını sınar.
def test_control(tmp_path, monkeypatch):
    # Hatalı eşik ve geçerli hedef açma işlemini dener.
    # Çağıran: test_control.
    # Kullandığı: deploy.monitor.Monitor, services.webhooks.WebhookManager,
    # services.webhooks.Target.
    async def run():
        monitor = Monitor({}, WebhookManager(Mock(), {"system": Target(ENDPOINT, "test")}))
        with pytest.raises(ValueError):
            await monitor.command({"action": "threshold", "key": "ram", "warn": 80, "critical": 70})
        result = await monitor.command({"action": "toggle", "key": "system", "enabled": True})
        assert result["targets"]["system"] == "on" and ENDPOINT not in str(result)

    monkeypatch.setattr("deploy.monitor.STATE", tmp_path / "state")
    asyncio.run(run())


# Güvenlik uyarısının ayırt edilebilir başlık ve kategoriyle gittiğini doğrular.
# Kullandığı: services.webhooks.WebhookManager, services.webhooks.Target.
def test_security_shield():
    session = Mock()
    ctx = AsyncMock()
    ctx.__aenter__.return_value = Mock(status=204)
    session.post.return_value = ctx
    hooks = WebhookManager(session, {"security": Target(ENDPOINT, "test")})
    hooks.targets["security"].enabled = True
    assert asyncio.run(hooks.test("security")) == "sent"
    card = session.post.call_args.kwargs["json"]["embeds"][0]
    assert card["title"].startswith("🛡️")
    assert "Güvenlik" in card["author"]["name"]
