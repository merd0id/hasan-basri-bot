import asyncio
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock

import discord
import pytest

from cogs.content_guard import Appeal, ContentGuard, require_log
from cogs.guard import Guard
from database import content_cases as cases
from database.store import Denied, Store
from services import content_filter as cf


# İçerik koruması için sahte bot, bağlantılı mesaj ve log ortamı kurar.
# Çağıran: pytest, adını parametre olarak alan testler.
# Kullandığı: database.store.Store.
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


# Alan adı engelinin gizlenmiş yazımı yakaladığını, benzer güvenli adresleri bıraktığını sınar.
# Kullandığı: services.content_filter.blocked, services.content_filter.age_restricted.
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


# Hazır listenin zararlı siteleri yakaladığını ve olağan sohbeti engellemediğini doğrular.
# Kullandığı: services.content_filter.blocked.
def test_adult_and_illegal_sites():
    for s, why in {
        "https://tr.pornhub.com/x": "Yetişkin",
        "[tıkla](https://ornek.xxx/a)": "Yetişkin",
        "https://www.bets10.com": "Yasadışı",
        "https://casibom742.com/giris": "Yasadışı",
        "https://jojobet-giris.net": "Yasadışı",
        "https://dlscord-gift.ru/nitro": "Yasadışı",
        "https://steamcomunity.com/trade": "Yasadışı",
        "http://ornek.onion": "Yasadışı",
        "https://1337x.to/a": "Yasadışı",
    }.items():
        assert (cf.blocked(s) or "").startswith(why), s
    for s in [
        "https://klipy.com/gifs/onehappyinsaan-anupamaa-111",
        "https://tenor.com/view/a",
        "https://media.giphy.com/a.gif",
        "https://discord.com/channels/1/2",
        "https://discord.gift/a",
        "https://steamcommunity.com/id/a",
        "https://www.nesine.com",
        "https://www.essex.ac.uk",
        "https://google.com/search?q=casibom.com",
        "Güzel bir sahabet.Sonra konuşuruz",
        "Konu bu.Sex eğitimi önemli",
    ]:
        assert not cf.blocked(s), s


# Bağlantı denetiminin görsel ve video dosyalarını indirmediğini sınar.
# Kullandığı: cogs.content_guard.ContentGuard.
def test_media_ignored(setup):
    bot, m, audit = setup
    bot.store.put(3, "nsfw", "kaldır")
    m.content = ""
    m.attachments = [Obj(read=AsyncMock(), content_type=t) for t in ("image/png", "video/mp4")]
    assert not asyncio.run(ContentGuard(bot).check(m))
    for attachment in m.attachments:
        attachment.read.assert_not_awaited()
    audit.assert_not_awaited()
    m.delete.assert_not_awaited()


# Mesaj düzenlenince engellendiğini, tek bildirim gittiğini ve itirazın bir kez işlendiğini sınar.
def test_edits_dm_and_review(setup):
    bot, m, audit = setup
    db = bot.store.db

    # İhlal, düzenleme, itiraz ve yetkili kararını sırayla yürütür.
    # Çağıran: test_edits_dm_and_review.
    # Kullandığı: cogs.guard.Guard, cogs.guard.Guard.on_raw_message_edit,
    # database.content_cases.appeal, cogs.content_guard.Appeal, cogs.content_guard.Appeal.appeal ve
    # 3 yer daha.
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


# Özel log kanalı yoksa içerik korumasının açılamadığını doğrular.
# Kullandığı: database.store.Denied, cogs.content_guard.require_log.
def test_private_destination_required(setup):
    bot, m, _ = setup
    with pytest.raises(Denied):
        require_log(bot, m.guild)


# İzleme modunda silme olmadığını ve silinemeyen mesajın ihlal sayılmadığını sınar.
def test_watch_and_missing_permissions(setup):
    bot, m, audit = setup

    # Aynı mesajı izleme ve silme modlarında dener.
    # Çağıran: test_watch_and_missing_permissions.
    # Kullandığı: cogs.content_guard.ContentGuard, database.content_cases.count.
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


# İletilen mesajın kendi içeriğine göre denetlendiğini sınar.
# Kullandığı: cogs.content_guard.ContentGuard.
def test_forwarded_channel(setup):
    bot, m, _ = setup
    m.content = ""
    m.message_snapshots = [Obj(content="", attachments=[])]
    m.reference = Obj(guild_id=3, channel_id=45)
    m.guild.get_channel_or_thread = lambda cid: Obj(nsfw=True)
    bot.store.put(3, "nsfw", "kaldır")
    assert not asyncio.run(ContentGuard(bot).check(m))
    m.message_snapshots[0].content = "blocked.example"
    assert asyncio.run(ContentGuard(bot).check(m))
    m.delete.assert_awaited_once()


# Moderatörün uzun susturma için iki doğrulanmış ihlal aradığını doğrular.
# Kullandığı: database.content_cases.flag, database.store.Denied,
# cogs.moderation.Moderation.timeout, cogs.moderation.Moderation, database.content_cases.decide.
def test_extended_timeout_requires_two_verified_cases(setup, monkeypatch):
    from cogs.moderation import Moderation

    bot, m, _ = setup
    m.guild.owner_id = 4
    i = Obj(guild_id=3, guild=m.guild, user=m.guild.me, client=bot)
    apply = AsyncMock()
    monkeypatch.setattr("cogs.moderation.perform", apply)
    # Kurucu ve yönetici 7 güne kadar serbesttir. Kural moderatör için geçerlidir.
    monkeypatch.setattr("cogs.moderation.staff_level", lambda *_: "mod")
    for mid in [7, 8]:
        n = cases.flag(bot.store.db, 3, 4, 20, 12, mid, "test")
        with pytest.raises(Denied):
            asyncio.run(Moderation.timeout.callback(None, i, m.author, 10080, "test"))
        cases.decide(bot.store.db, 3, 20, n, 4, "doğrula")
    asyncio.run(Moderation.timeout.callback(None, i, m.author, 10080, "test"))
    apply.assert_awaited_once()


# Filtre ekranını açmanın ayar değiştirmediğini ve tek ayarın diğerlerini koruduğunu sınar.
def test_filter_panel_read_only_and_partial_change(setup, monkeypatch):
    from cogs.filter_panel import Settings, update

    bot, m, _ = setup
    m.guild.owner_id = m.author.id
    m.user = m.author
    m.client = bot
    m.response = AsyncMock()
    bot.store.put(3, "caps", 78)
    bot.store.put(3, "protect", 1)
    monkeypatch.setattr("cogs.filter_panel.audit_event", AsyncMock())

    # Paneli açar, tek ayarı değiştirir ve sahip değişince erişimi dener.
    # Çağıran: test_filter_panel_read_only_and_partial_change.
    # Kullandığı: cogs.filter_panel.update, cogs.filter_panel.Settings, database.store.Denied.
    async def check():
        await update(m, {})
        kwargs = m.response.send_message.await_args.kwargs
        assert kwargs["ephemeral"] and len(kwargs["view"].children) == 7
        assert "78" in str(kwargs["embed"].to_dict())
        assert len(Settings(m, False).to_components()) == 5
        assert len(Settings(m, True).to_components()) == 1
        await update(m, {"links": 1, "caps": None})
        assert bot.store.get(3, "caps") == "78" and bot.store.get(3, "links") == "1"
        m.guild.owner_id = 5
        with pytest.raises(Denied):
            await update(m, {"links": 0})

    asyncio.run(check())
