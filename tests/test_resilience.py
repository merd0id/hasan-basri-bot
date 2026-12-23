import asyncio
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, patch

import pytest
from discord.ext import tasks

from core.loops import resilient
from database.store import Store
from services.moderation import perform


# Dönemsel görevin tek hatadan sonra durmadığını ve hatayı logladığını sınar.
# Kullandığı: core.loops.resilient.
def test_loop_survives_unexpected_error(caplog):
    calls = []

    # İlk turda hata verir, üçüncü turda kendini durdurur.
    # Çağıran: zamanlayıcı (seconds=0.01), test_loop_survives_unexpected_error.run.
    @tasks.loop(seconds=0.01)
    @resilient
    async def job():
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("geçici")
        if len(calls) == 3:
            job.stop()

    # Görevi başlatıp kendiliğinden bitmesini bekler.
    # Çağıran: test_loop_survives_unexpected_error.
    # Kullandığı: test_loop_survives_unexpected_error.job.
    async def run():
        job.start()
        await asyncio.wait_for(job.get_task(), 2)

    asyncio.run(run())
    assert len(calls) == 3
    assert "Dönemsel görev başarısız" in caplog.text


# Hata korumasının görev iptalini yutmadığını doğrular.
# Kullandığı: core.loops.resilient.
def test_resilient_keeps_cancellation():
    # Görevin iptal edilmesini taklit eder.
    # Çağıran: test_resilient_keeps_cancellation.
    @resilient
    async def job():
        raise asyncio.CancelledError

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(job())


# Bütün modül tabloları kurulu geçici veritabanı verir.
# Çağıran: pytest, adını parametre olarak alan testler.
# Kullandığı: database.store.Store, database.modules.install.
@pytest.fixture
def store():
    database = Store(":memory:")
    database.setup(1, 5, 2)
    from database.modules import install

    install(database.db)
    yield database
    database.db.close()


# Üyeye karantina rolüyle birlikte susturma uygular.
# Çağıran: test_repeat_timeout_extends_quarantine, test_manual_quarantine_role_is_left_alone.
# Kullandığı: services.moderation.perform.
def timeout(store, target, role, minutes):
    guild = Obj(
        name="Sunucu",
        id=1,
        owner_id=10,
        get_role=lambda rid: role if rid == role.id else None,
        fetch_member=AsyncMock(return_value=target),
    )
    interaction = Obj(
        client=Obj(store=store, allowed={1}),
        user=Obj(id=10),
        guild=guild,
        response=Obj(is_done=lambda: True),
        followup=Obj(send=AsyncMock()),
    )
    with (
        patch("services.moderation.access", return_value=(guild, True, (5, 2))),
        patch("services.moderation.check_target"),
        patch("services.moderation.audit_event", AsyncMock()),
        patch("cogs.automation.validate"),
    ):
        asyncio.run(perform(interaction, target, "timeout", "test", minutes, quarantine=role))
    return interaction.followup.send


# Üyenin karantina rolünün biteceği zamanı okur.
# Çağıran: test_repeat_timeout_extends_quarantine, test_manual_quarantine_role_is_left_alone.
def expiry(store):
    return store.db.execute("SELECT expires FROM timed_roles WHERE user=12").fetchone()


# Yeni susturmanın karantinayı uzatabildiğini ama kısaltmadığını sınar.
# Kullandığı: timeout, expiry.
def test_repeat_timeout_extends_quarantine(store):
    role = Obj(id=7)
    roles = set()

    # Üyeye verilen rolü test listesine ekler.
    # Çağıran: test_repeat_timeout_extends_quarantine.
    async def add_roles(r, reason=None):
        roles.add(r.id)

    target = Obj(
        id=12,
        mention="<@12>",
        get_role=lambda rid: rid in roles or None,
        timeout=AsyncMock(),
        send=AsyncMock(),
        add_roles=AsyncMock(side_effect=add_roles),
    )
    timeout(store, target, role, 10)
    first = expiry(store)[0]
    assert target.add_roles.await_count == 1
    assert store.get(1, "quarantine:12") == "7"

    timeout(store, target, role, 60)
    assert expiry(store)[0] >= first + 49 * 60
    assert target.add_roles.await_count == 1

    # Daha kısa yeni kısıtlama mevcut karantina süresini kısaltmaz.
    longest = expiry(store)[0]
    timeout(store, target, role, 1)
    assert expiry(store)[0] == longest


# Elle verilmiş karantina rolünün süreye bağlanmadığını doğrular.
# Kullandığı: timeout, expiry.
def test_manual_quarantine_role_is_left_alone(store):
    role = Obj(id=7)
    target = Obj(
        id=12,
        mention="<@12>",
        get_role=lambda rid: True,
        timeout=AsyncMock(),
        send=AsyncMock(),
        add_roles=AsyncMock(),
    )
    timeout(store, target, role, 10)
    assert expiry(store) is None
    assert store.get(1, "quarantine:12") is None
    assert target.timeout.await_count == 1
