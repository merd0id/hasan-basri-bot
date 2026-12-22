import asyncio
from types import SimpleNamespace as Obj

import discord
import pytest

from cogs.guard import message_details
from services import delete_actor
from services.delete_actor import baseline, identify, mark_own


@pytest.fixture
def server(monkeypatch):
    monkeypatch.setattr("services.delete_match.WINDOW", 0.01)
    entries = []

    async def audit_logs(limit, action):
        assert action is discord.AuditLogAction.message_delete
        for entry in entries:
            yield entry

    me = Obj(guild_permissions=Obj(view_audit_log=True))
    return Obj(user=Obj(id=7)), Obj(id=1, me=me, audit_logs=audit_logs), entries


def record(number, count=1, moderator=93, author=42, channel=30):
    return Obj(
        id=number,
        user_id=moderator,
        target=Obj(id=author),
        extra=Obj(count=count, channel=Obj(id=channel)),
    )


def test_grown_counter_names_moderator(server):
    bot, guild, entries = server

    async def run():
        entries.append(record(500, count=1))
        await baseline(bot, guild)
        entries[0].extra.count = 2
        found = await identify(bot, guild, 30, 55, 42)
        assert (found.user_id, found.label, found.note) == (93, "🗑️ Silen yetkili", None)
        # Sayaç artmadıysa eski kayıt yeni silmeye bağlanmaz.
        found = await identify(bot, guild, 30, 56, 42)
        assert found.user_id == 42 and found.note == "Büyük olasılıkla kendisi"

    asyncio.run(run())


def test_gateway_match_consumes_first_count(server):
    from services.delete_match import match

    bot, guild, entries = server

    async def run():
        await baseline(bot, guild)
        entries.append(record(500))
        found, _ = await asyncio.gather(
            identify(bot, guild, 30, 55, 42), match(bot, 1, 30, 42, audit=entries[0])
        )
        assert found.user_id == 93
        await asyncio.sleep(0.03)
        assert (await identify(bot, guild, 30, 56, 42)).note == "Büyük olasılıkla kendisi"
        entries[0].extra.count = 2
        assert (await identify(bot, guild, 30, 57, 42)).user_id == 93

    asyncio.run(run())


def test_concurrent_deletions(server):
    bot, guild, entries = server

    async def run():
        await baseline(bot, guild)
        entries.append(record(500, count=2))
        both = await asyncio.gather(*(identify(bot, guild, 30, mid, 42) for mid in (55, 56)))
        assert [r.user_id for r in both] == [93, 93]
        # İki silmeden yalnızca biri yetkiliye aitse hangisi olduğu söylenemez.
        entries[0].extra.count = 3
        both = await asyncio.gather(*(identify(bot, guild, 30, mid, 42) for mid in (57, 58)))
        assert [r.user_id for r in both] == [None, None]
        # İki yetkili aynı kişiden sildiyse tahmin yapılmaz.
        entries[0].extra.count = 4
        entries.append(record(501, moderator=94))
        assert (await identify(bot, guild, 30, 59, 42)).user_id is None
        assert not delete_actor.state_of(bot, 1).pending

    asyncio.run(run())


def test_unknown_baseline_and_uncached_author(server):
    bot, guild, entries = server

    async def run():
        entries.append(record(500, count=4))
        # Başlangıç okuması yoksa eski sayaç kimseyi göstermez.
        assert (await identify(bot, guild, 30, 55, 42)).user_id is None
        entries[0].extra.count = 5
        found = await identify(bot, guild, 30, 56, None)
        assert (found.user_id, found.target.id) == (93, 42)
        found = await identify(bot, guild, 30, 57, None)
        assert found.user_id is None and found.note is None
        # Webhook mesajında yazar kendi mesajını silmiş sayılmaz.
        assert (await identify(bot, guild, 30, 58, None, 600)).user_id is None

    asyncio.run(run())


def test_own_deletion_and_missing_permission(server):
    bot, guild, _entries = server

    async def run():
        mark_own(bot, 55)
        found = await identify(bot, guild, 30, 55, 42)
        assert (found.user_id, found.label) == (7, "🗑️ Silen bot")
        guild.me.guild_permissions.view_audit_log = False
        found = await identify(bot, guild, 30, 56, 42)
        assert found.user_id is None and "izni yok" in found.note

    asyncio.run(run())


def test_card_text():
    bot = Obj(store=None, intents=Obj(message_content=False))
    payload = Obj(message_id=1584992252151861272, channel_id=30, cached_message=None)

    def shown(result):
        return dict(message_details(bot, Obj(id=1), payload, 42, deleter=result))

    own = delete_actor.Result(42, note="Büyük olasılıkla kendisi")
    assert shown(own)["🗑️ Silen"] == "<@42>\nBüyük olasılıkla kendisi"
    assert shown(None)["🗑️ Silen"] == "Belirlenemedi"
    assert shown(delete_actor.Result(note="neden"))["🗑️ Silen"] == "Belirlenemedi\nneden"
