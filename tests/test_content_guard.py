import asyncio
from io import BytesIO
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock

import discord
import pytest
from PIL import Image

from cogs.content_guard import Appeal, ContentGuard, require_log
from cogs.guard import Guard
from database import content_cases as cases
from database.store import Denied, Store
from services import content_filter as cf


@pytest.fixture
def setup(monkeypatch):
    store = Store(":memory:")
    guild = Obj(id=3, me=Obj(id=4), name="Test")
    bot = Obj(
        allowed={3},
        user=guild.me,
        store=store,
        intents=Obj(message_content=True),
        get_guild=lambda gid: guild,
    )
    message = Obj(
        id=7,
        channel=Obj(id=12, nsfw=False),
        guild=guild,
        content="https://cdn.blocked.example/a",
        attachments=[],
        author=Obj(id=20, bot=False, send=AsyncMock(return_value=Obj(id=99))),
        delete=AsyncMock(),
    )
    audit = AsyncMock()
    monkeypatch.setattr("cogs.content_guard.audit_event", audit)
    monkeypatch.setattr("cogs.guard.audit_event", AsyncMock())
    store.put(3, "nsfw_domains", "blocked.example")
    yield bot, message, audit
    store.db.close()


def test_domains_and_threads():
    for s in [
        "https://sub.blocked.example:80/page",
        "BLOCKED.example",
        "||blocked.\u200bexample||",
        "https://name@blocked.example",
    ]:
        assert cf.blocked(s, ["blocked.example"])
    for s in [
        "notblocked.example",
        "blocked.example.safe.org",
        "https://safe.org/blocked.example",
        "https://blocked.example@safe.org",
        "https://[bad",
    ]:
        assert not cf.blocked(s, ["blocked.example"])
    assert cf.age_restricted(Obj(parent=Obj(nsfw=True)))
    assert not cf.age_restricted(Obj(name="nsfw", nsfw=False))


def test_real_model():
    buf = BytesIO()
    Image.new("RGB", (128, 128), "#6643c7").save(buf, "PNG")
    assert 0 <= cf.score(buf.getvalue()) < 0.92


@pytest.mark.parametrize("risk,removed,reported", [(0.1, 0, 0), (0.75, 0, 1), (0.96, 1, 1)])
def test_media(setup, monkeypatch, risk, removed, reported):
    bot, m, audit = setup
    bot.store.put(3, "nsfw", "kaldır")
    m.content = ""
    m.attachments = [
        Obj(
            filename="photo.png",
            content_type="image/png",
            size=3,
            read=AsyncMock(return_value=b"img"),
        )
    ]
    monkeypatch.setattr(cf, "score", lambda data: risk)
    asyncio.run(ContentGuard(bot).check(m))
    assert m.delete.await_count == removed
    assert audit.await_count == reported
    assert not cases.count(bot.store.db, 3, 20)


def test_unavailable_model(setup, monkeypatch):
    bot, m, audit = setup
    bot.store.put(3, "nsfw", "kaldır")
    m.content = ""
    m.attachments = [
        Obj(filename="a.gif", content_type=None, size=3, read=AsyncMock(side_effect=OSError()))
    ]
    asyncio.run(ContentGuard(bot).check(m))
    m.delete.assert_not_awaited()
    audit.assert_awaited_once()
    assert not bot.store.history(3)


def test_edits_dm_and_review(setup):
    bot, m, audit = setup
    db = bot.store.db

    async def run():
        guard = Guard(bot)
        await guard.on_message(m)
        m.delete.assert_not_awaited()
        bot.store.put(3, "nsfw", "kaldır")
        m.channel.nsfw = True
        assert not await guard.content_guard.check(m)
        m.channel.nsfw = False
        for _ in range(2):
            await guard.on_raw_message_edit(
                Obj(guild_id=3, data={"content": m.content}, channel_id=12, message_id=7, message=m)
            )
        assert m.delete.await_count == 2
        m.author.send.assert_awaited_once()
        assert audit.await_count == 1
        assert "blocked.example" not in str(audit.await_args.args[2])
        n = bot.store.history(3)[0][0]
        assert not cases.appeal(db, 99, 21, {3})
        assert not cases.appeal(db, 99, 20, {2})
        view = Appeal()
        assert view.is_persistent()
        i = Obj(client=bot, guild=None, message=Obj(id=99), user=m.author, response=AsyncMock())
        await view.appeal.callback(i)
        i.response.edit_message.assert_awaited_once()
        assert not cases.appeal(db, 99, 20, {3})
        for gid, uid, actor in [(4, 20, 1), (3, 21, 1), (3, 20, 20)]:
            with pytest.raises(Denied):
                cases.decide(db, gid, uid, n, actor, "doğrula")
        assert cases.decide(db, 3, 20, n, 1, "doğrula") == 1
        other = cases.flag(db, 3, 4, 20, 12, 8, "test")
        assert cases.decide(db, 3, 20, other, 1, "doğrula") == 2
        assert cases.decide(db, 3, 20, n, 1, "iptal") == 1
        with pytest.raises(Denied):
            cases.decide(db, 3, 20, n, 1, "doğrula")

    asyncio.run(run())


def test_private_destination_required(setup):
    bot, m, _ = setup
    with pytest.raises(Denied):
        require_log(bot, m.guild)


def test_watch_and_missing_permissions(setup):
    bot, m, audit = setup

    async def run():
        guard = ContentGuard(bot)
        bot.store.put(3, "nsfw", "izle")
        await guard.check(m)
        m.delete.assert_not_awaited()
        bot.store.put(3, "nsfw", "kaldır")
        m.id = 8
        m.author.send.return_value.id = 100
        m.delete.side_effect = discord.Forbidden(Obj(status=403, reason="Forbidden"), "denied")
        await guard.check(m)
        assert "Silinemedi" in audit.await_args.args[2]
        assert not cases.count(bot.store.db, 3, 20)

    asyncio.run(run())


def test_forwarded_channel(setup):
    bot, m, _ = setup
    m.content = ""
    m.message_snapshots = [Obj(content="", attachments=[])]
    m.reference = Obj(guild_id=3, channel_id=45)
    m.guild.get_channel_or_thread = lambda cid: Obj(nsfw=True)
    bot.store.put(3, "nsfw", "kaldır")
    assert asyncio.run(ContentGuard(bot).check(m))
    m.delete.assert_awaited_once()


def test_extended_timeout_requires_two_verified_cases(setup, monkeypatch):
    from cogs.moderation import Moderation

    bot, m, _ = setup
    m.guild.owner_id = 4
    i = Obj(guild_id=3, guild=m.guild, user=m.guild.me, client=bot)
    apply = AsyncMock()
    monkeypatch.setattr("cogs.moderation.perform", apply)
    for mid in [7, 8]:
        n = cases.flag(bot.store.db, 3, 4, 20, 12, mid, "test")
        with pytest.raises(Denied):
            asyncio.run(Moderation.timeout.callback(None, i, m.author, 10080, "test"))
        cases.decide(bot.store.db, 3, 20, n, 4, "doğrula")
    asyncio.run(Moderation.timeout.callback(None, i, m.author, 10080, "test"))
    apply.assert_awaited_once()
