import asyncio
from datetime import timedelta
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock

import discord

from cogs.safety import Safety, attribution
from database.store import Store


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
