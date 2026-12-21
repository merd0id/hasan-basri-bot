import asyncio
from datetime import timedelta
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock

import discord
import pytest

from cogs.safety import Safety, attribution
from database.store import Store
from services.member_log import exit_reason


def test_ambiguous_invites():
    old = {"a": (0, 42), "b": (0, 43)}
    assert attribution(old, {"a": (1, 42), "b": (1, 43)}) is None
    assert attribution(old, {"a": (2, 42), "b": (0, 43)}) is None
    assert attribution(old, {"a": (1, 42)}) is None


def test_membership_cycle(monkeypatch):
    store = Store(":memory:")
    store.setup(1, 2, 3)
    store.put(1, "track", 1)
    code = "privatecode"
    g = Obj(
        id=1,
        owner_id=99,
        member_count=25,
        get_role=lambda _: 3,
        invites=AsyncMock(return_value=[Obj(code=code, uses=2, inviter=Obj(id=42))]),
    )
    now = discord.utils.utcnow()
    user = Obj(
        name="tester",
        display_name="Tester",
        id=7,
        bot=False,
        created_at=now - timedelta(days=9),
        display_avatar=Obj(url="https://example.org/test"),
    )
    member = Obj(**vars(user), guild=g, roles=[], joined_at=now - timedelta(hours=1))
    cog = Safety(Obj(store=store, allowed={1}, get_guild=lambda _: g))
    cog.cache[1] = {code: (1, 42)}
    send = AsyncMock()
    monkeypatch.setattr("cogs.safety.audit_event", send)

    async def run():
        await cog.on_member_join(member)
        first = send.await_args_list[0].kwargs
        assert "Kayıtsız" in dict(first["fields"])["Kayıt durumu"]
        assert code not in str(send.await_args_list)
        store.db.execute(
            "INSERT INTO cases VALUES(NULL,1,888,7,'approve','',unixepoch(),'completed')"
        )
        await cog.on_raw_member_remove(Obj(guild_id=1, user=user))
        last = dict(send.await_args.kwargs["fields"])
        assert "<@42>" in last["Olası davet eden"]
        assert "<@888>" in last["Kaydeden"]
        assert "1 sa" in last["Üyelik süresi"]
        assert not store.db.execute("SELECT * FROM member_origins").fetchall()
        store.put(1, "track", 0)
        member.roles = [Obj(id=3, mention="<@&3>")]
        await cog.on_member_join(member)
        fields = dict(send.await_args.kwargs["fields"])
        assert "Üye" in fields["Kayıt durumu"]
        assert "kapalı" in fields["Katılım kaynağı"]
        g.invites.assert_awaited_once()

    asyncio.run(run())
    store.db.close()


def guild_with_audit(entries, allowed=True, error=None):
    async def audit_logs(limit, action):
        if error:
            raise error
        for entry in entries.get(action.name, []):
            yield entry

    return Obj(
        id=1,
        me=Obj(guild_permissions=Obj(view_audit_log=allowed)),
        audit_logs=audit_logs,
    )


def entry(target, actor, reason, age=5):
    return Obj(
        target=Obj(id=target),
        user_id=actor,
        reason=reason,
        created_at=discord.utils.utcnow() - timedelta(seconds=age),
    )


@pytest.mark.parametrize(
    "entries,expected",
    [
        ({"ban": [entry(7, 50, "Hile")]}, ["Yasaklandı", "<@50>", "Sebep: Hile"]),
        ({"kick": [entry(7, 51, None)]}, ["Atıldı", "<@51>", "Sebep belirtilmedi"]),
        # Başka üyenin kaydı ve süresi geçmiş kayıt bu ayrılmaya bağlanmaz.
        ({"kick": [entry(8, 51, "x"), entry(7, 51, "eski", age=600)]}, ["Kendi ayrıldı"]),
        ({}, ["Kendi ayrıldı"]),
    ],
)
def test_exit_reason_from_audit_log(entries, expected):
    store = Store(":memory:")
    bot = Obj(store=store)
    text = asyncio.run(exit_reason(bot, guild_with_audit(entries), 7, attempts=2, delay=0))
    assert all(part in text for part in expected), text
    store.db.close()


def test_exit_reason_prefers_bot_case_and_reports_missing_access():
    store = Store(":memory:")
    bot = Obj(store=store)
    guild = guild_with_audit({}, allowed=False)
    assert "izni yok" in asyncio.run(exit_reason(bot, guild, 7))
    failure = discord.Forbidden(Obj(status=403, reason="Forbidden"), "")
    assert "okunamadı" in asyncio.run(
        exit_reason(bot, guild_with_audit({}, error=failure), 7, attempts=1)
    )
    store.reserve(1, 60, 7, "ban", "Reklam")
    text = asyncio.run(exit_reason(bot, guild, 7))
    assert "Yasaklandı" in text and "<@60>" in text and "Reklam" in text
    store.db.close()
