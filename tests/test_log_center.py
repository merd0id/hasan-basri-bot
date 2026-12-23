import asyncio
from datetime import datetime
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, Mock

import discord
import pytest

from cogs.guard import Guard
from core import log_cache, log_center
from core.log_buttons import Action, Reason
from database import logbook
from database.store import Denied, Store


# Diskte tutulan veritabanı ve sahte log kanalıyla mesaj kaydı testlerini hazırlar.
# Çağıran: pytest, adını parametre olarak alan testler.
# Kullandığı: database.store.Store.
@pytest.fixture
def env(tmp_path, monkeypatch):
    path = tmp_path / "test.sqlite"
    store = Store(path)
    channel = Mock(spec=discord.TextChannel)
    channel.id = 30
    channel.is_nsfw.return_value = False
    guild = Obj(
        id=1, owner_id=42, unavailable=False, get_channel=lambda cid: channel if cid == 30 else None
    )
    bot = Obj(
        store=store,
        intents=Obj(message_content=True),
        allowed={1},
        guilds=[guild],
        get_guild=lambda _: guild,
        get_cog=lambda _: None,
    )
    target = Obj(
        id=99,
        send=AsyncMock(return_value=Obj(id=404)),
        permissions_for=lambda user: discord.Permissions.all(),
    )
    for mod in ("core.audit", "core.log_cache", "core.log_center"):
        monkeypatch.setattr(mod + ".destination", lambda *args: (target, "ok"))
    for key in ("log_cache", "log_preview"):
        store.put(1, key, 1)
    msg = Obj(
        id=55,
        guild=guild,
        author=Obj(id=42, bot=False),
        channel=channel,
        content="merhaba parola=örnek",
    )
    yield bot, guild, target, msg, path
    bot.store.db.close()


# Mesajın eski hâlinin yeniden başlatmadan sonra da düzenleme ve silme kartına geldiğini sınar.
def test_restart_edit_delete(env):
    bot, _g, target, msg, path = env

    # Mesaj, düzenleme ve silme arasında veritabanını kapatıp açar.
    # Çağıran: test_restart_edit_delete.
    # Kullandığı: cogs.guard.Guard, database.store.Store, cogs.guard.Guard.on_raw_message_edit,
    # database.logbook.search.
    async def run():
        guard = Guard(bot)
        guard.content_guard.check = AsyncMock(return_value=True)
        await guard.on_message(msg)
        bot.store.db.close()
        bot.store = Store(path)
        p = Obj(
            guild_id=1,
            channel_id=30,
            message_id=55,
            cached_message=None,
            message=msg,
            data={"content": "yeni", "edited_timestamp": "now"},
        )
        await guard.on_raw_message_edit(p)
        card = target.send.await_args.kwargs["embed"].to_dict()
        assert "örnek" not in str(card) and "gizli" in str(card) and "```diff" in str(card)
        bot.store.db.close()
        bot.store = Store(path)
        target.send.return_value = Obj(id=405)
        await guard.on_raw_message_delete(p)
        kwargs = target.send.await_args.kwargs
        assert kwargs["embed"].fields[0].value == "```\nyeni\n```"
        assert len(kwargs["view"].children) <= 5
        rows = logbook.search(bot.store.db, 1, {"message": 99}, subject=42, query="yeni", source=30)
        assert [row[3] for row in rows] == [405, 404]
        assert not logbook.search(bot.store.db, 2, {"message": 99})
        assert not logbook.search(bot.store.db, 1, {"message": 98})
        assert not logbook.search(bot.store.db, 1, {"message": 99}, actor=40)

    asyncio.run(run())


# Kayıt veya kanal kapatılınca saklanan mesaj metninin silindiğini doğrular.
# Kullandığı: core.log_cache.remember, database.logbook.versions, core.log_cache.history.
@pytest.mark.parametrize(
    "key,value",
    [
        ("log_cache", 0),
        ("log_preview", 0),
        ("mute:message:30", 1),
        ("log:message", 0),
        ("log_preview_nsfw", 0),
    ],
)
def test_forget(env, key, value):
    bot, g, _target, msg, _ = env
    msg.channel.is_nsfw.return_value = True
    log_cache.remember(bot, g, msg, "secret", 55, 30)
    assert not logbook.versions(bot.store.db, 1, 30, 55)
    bot.store.put(1, "log_preview_nsfw", 1)
    log_cache.remember(bot, g, msg, "allowed", 55, 30)
    assert log_cache.history(bot, g, 30, 55)
    bot.store.put(1, key, value)
    assert not logbook.versions(bot.store.db, 1, 30, 55)


# Mesaj sürümlerinin sayı ve süre sınırını sınar.
# Kullandığı: database.logbook.save, database.logbook.versions, database.logbook.cleanup.
def test_capacity_and_expiry(env, monkeypatch):
    bot, *_ = env
    db = bot.store.db
    monkeypatch.setattr(logbook, "LIMIT", 2)
    for text in ("a", "b", "c", "c"):
        logbook.save(db, 1, 3, 4, 5, text, False)
    assert [r[1] for r in logbook.versions(db, 1, 3, 4)] == ["c", "b"]
    db.execute("UPDATE log_body SET created=1")
    assert not logbook.versions(db, 1, 3, 4)
    logbook.cleanup(db)
    assert not db.execute("SELECT 1 FROM log_body").fetchone()


# Günlük özetin seçilen saatte yalnızca bir kez gönderildiğini doğrular.
def test_daily_once(env):
    bot, _g, target, *_ = env

    # Özet döngüsünü farklı ve aynı saatlerde çağırır.
    # Çağıran: test_daily_once.
    # Kullandığı: core.log_center.tick.
    async def run():
        bot.store.put(1, "log_hour", 21)
        for hour in (20, 21, 21, 22):
            await log_center.tick(bot, datetime(2026, 12, 20, hour, tzinfo=logbook.TR))
        target.send.assert_awaited_once()
        assert "19.12.2026" in target.send.await_args.kwargs["embed"].title

    asyncio.run(run())


# Log araması sayfalarının ve yetki kontrolünün doğru çalıştığını sınar.
def test_pages_and_access(env):
    bot, g, target, *_ = env

    # Yedi kaydı sayfalayıp kanal iznini ve kullanıcıyı değiştirir.
    # Çağıran: test_pages_and_access.
    # Kullandığı: core.log_center.Results, database.store.Denied, core.log_buttons.Action,
    # core.log_buttons.Reason.
    async def run():
        i = Obj(user=Obj(id=42), guild=g, guild_id=1, client=bot)
        for n in range(7):
            bot.store.db.execute(
                "INSERT INTO audit_index(guild,kind,channel,message) VALUES(1,'message',99,?)", (n,)
            )
        v = log_center.Results({"query": None})
        assert len(v.card(i).fields) == 5 and not v.next.disabled
        v.page = 1
        assert len(v.card(i).fields) == 2 and v.next.disabled
        target.permissions_for = lambda _: discord.Permissions.none()
        assert not v.card(i).fields
        i.user.id = 88
        with pytest.raises(Denied):
            v.card(i)
        assert Action("undo", 42, 9).item.custom_id == "hb:log:undo:42:9:0"
        assert Reason("uyarısil", 42, 9).case == 9

    asyncio.run(run())


# Silinen mesajın medya önizlemelerinin yeniden başlatmadan sonra gönderilip temizlendiğini sınar.
def test_deleted_media_restart(env):
    bot, g, target, msg, path = env
    g.me = Obj(id=71)
    msg.content = "https://example.com/video"
    msg.attachments = [
        Obj(
            id=n,
            filename="example." + ext,
            content_type=mime,
            size=4,
            read=AsyncMock(return_value=b"data"),
        )
        for n, (ext, mime) in enumerate(
            [("jpg", "image/jpeg"), ("mp4", "video/mp4"), ("ogg", "audio/ogg")]
        )
    ]

    # Üç medya kaydedip botu yeniden açar ve mesajı siler.
    # Çağıran: test_deleted_media_restart.
    # Kullandığı: cogs.guard.Guard, database.store.Store.
    async def run():
        guard = Guard(bot)
        guard.content_guard.check = AsyncMock(return_value=True)
        await guard.on_message(msg)
        await asyncio.gather(*guard.previews.pending.values())
        bot.store.db.close()
        bot.store = Store(path)
        await Guard(bot).on_raw_message_delete(
            Obj(guild_id=1, channel_id=30, message_id=55, cached_message=None)
        )
        result = target.send.await_args.kwargs
        assert len(result["files"]) == 3
        assert result["embed"].image.url == "attachment://medya-0.jpg"
        assert "Bağlantı önizlemesi" in str(result["embed"].to_dict())
        assert not bot.store.db.execute("SELECT * FROM log_media").fetchall()

    asyncio.run(run())


# Medya kanalında yazılı veya boş mesajın silindiğini, düz medyanın kaldığını sınar.
def test_media_filter(env):
    from services.message_media import enforce

    bot, _g, _target, msg, _path = env
    bot.store.put(1, "media_only", 30)
    msg.delete = AsyncMock()
    msg.attachments = [Obj(filename="sample.mp4", content_type="video/mp4")]

    # Medya kuralını farklı mesaj ve kanallarla dener.
    # Çağıran: test_media_filter.
    # Kullandığı: services.message_media.enforce.
    async def run():
        assert await enforce(bot, msg)
        msg.content = ""
        assert not await enforce(bot, msg)
        msg.attachments = []
        assert await enforce(bot, msg)
        assert msg.delete.await_count == 2
        msg.channel = Obj(id=31)
        assert not await enforce(bot, msg)
        assert msg.delete.await_count == 2

    asyncio.run(run())


# Önizleme ayarı kapanınca saklanan medyanın da silindiğini doğrular.
def test_media_purge(env):
    bot, _g, _target, msg, _path = env
    msg.attachments = [
        Obj(
            id=5,
            filename="a.png",
            content_type="image/png",
            size=3,
            read=AsyncMock(return_value=b"png"),
        )
    ]

    # Önizleme kaydı oluşturup ayarı kapatır.
    # Çağıran: test_media_purge.
    # Kullandığı: cogs.guard.Guard.
    async def run():
        guard = Guard(bot)
        guard.content_guard.check = AsyncMock(return_value=True)
        await guard.on_message(msg)
        await asyncio.gather(*guard.previews.pending.values())
        assert bot.store.db.execute("SELECT count(*) FROM log_media").fetchone()[0] == 1
        bot.store.put(1, "log_preview", 0)
        assert bot.store.db.execute("SELECT count(*) FROM log_media").fetchone()[0] == 0

    asyncio.run(run())


# Medya indirilemese de mesaj metninin log kartında kaldığını sınar.
def test_unavailable_media_keeps_message(env):
    bot, g, target, msg, _path = env
    g.me = Obj(id=71)
    msg.pinned = False
    msg.attachments = [
        Obj(
            id=45,
            filename="test.mp4",
            content_type="video/mp4",
            size=20,
            read=AsyncMock(side_effect=OSError()),
        )
    ]

    # Dosyası okunamayan mesajı siler ve kartı inceler.
    # Çağıran: test_unavailable_media_keeps_message.
    # Kullandığı: cogs.guard.Guard.
    async def run():
        guard = Guard(bot)
        await guard.on_raw_message_delete(
            Obj(guild_id=1, channel_id=30, message_id=55, cached_message=msg)
        )
        card = target.send.await_args.kwargs["embed"].to_dict()
        assert "Eksik önizleme" in str(card) and "merhaba" in str(card)

    asyncio.run(run())


# Silme ile denetim kaydı hangi sırayla gelirse gelsin tek kart gittiğini sınar.
@pytest.mark.parametrize("reverse", [False, True])
def test_single_delete_card(env, monkeypatch, reverse):
    from cogs.safety import Safety

    monkeypatch.setattr("services.delete_match.WINDOW", 0)
    bot, guild, target, msg, _path = env
    payload = Obj(guild_id=1, channel_id=30, message_id=55, cached_message=msg)
    entry = Obj(
        guild=guild,
        action=Obj(name="message_delete"),
        user_id=93,
        target=msg.author,
        extra=Obj(count=1, channel=msg.channel),
    )

    # İki olayı birlikte işleyip kartın bütün bilgilerini denetler.
    # Çağıran: test_single_delete_card.
    # Kullandığı: cogs.guard.Guard, cogs.safety.Safety.on_audit_log_entry_create,
    # cogs.safety.Safety.
    async def run():
        events = [
            Guard(bot).on_raw_message_delete(payload),
            Safety.on_audit_log_entry_create(Obj(bot=bot), entry),
        ]
        await asyncio.gather(*(events[::-1] if reverse else events))
        target.send.assert_awaited_once()
        card = str(target.send.await_args.kwargs["embed"].to_dict())
        assert all(s in card for s in ("merhaba", "<@42>", "<@93>", "Silen yetkili", "<#30>"))

    asyncio.run(run())


# Tek kayıt iki silmeye uyuyorsa yetkilinin tahmin edilmediğini doğrular.
def test_ambiguous_deletion(monkeypatch):
    from services.delete_match import match

    monkeypatch.setattr("services.delete_match.WINDOW", 0)
    bot = Obj()
    entry = Obj(user_id=93, extra=Obj(count=1))

    # İki silme ile tek denetim kaydını aynı anda eşleştirir.
    # Çağıran: test_ambiguous_deletion.
    # Kullandığı: services.delete_match.match.
    async def run():
        assert (
            await asyncio.gather(
                match(bot, 1, 30, 42), match(bot, 1, 30, 42), match(bot, 1, 30, 42, audit=entry)
            )
            == [None] * 3
        )

    asyncio.run(run())


# Metni bilinmeyen mesajda da yazar ve silen yetkilinin gösterildiğini sınar.
@pytest.mark.parametrize("reverse", [False, True])
def test_uncached_delete_card(env, monkeypatch, reverse):
    from cogs.safety import Safety

    monkeypatch.setattr("services.delete_match.WINDOW", 0)
    bot, guild, target, msg, _path = env
    payload = Obj(guild_id=1, channel_id=30, message_id=55, cached_message=None)
    entry = Obj(
        guild=guild,
        action=Obj(name="message_delete"),
        user_id=93,
        target=msg.author,
        extra=Obj(count=1, channel=msg.channel),
    )

    # Önbellekte olmayan silme ile denetim olayını birlikte işler.
    # Çağıran: test_uncached_delete_card.
    # Kullandığı: cogs.guard.Guard, cogs.safety.Safety.on_audit_log_entry_create,
    # cogs.safety.Safety.
    async def run():
        events = [
            Guard(bot).on_raw_message_delete(payload),
            Safety.on_audit_log_entry_create(Obj(bot=bot), entry),
        ]
        await asyncio.gather(*(events[::-1] if reverse else events))
        target.send.assert_awaited_once()
        card = str(target.send.await_args.kwargs["embed"].to_dict())
        assert all(s in card for s in ("Önbellekte yok", "<@42>", "<@93>", "Silen yetkili"))
        assert "belirlenemedi" not in card and "olası" not in card
        embed = target.send.await_args.kwargs["embed"]
        # Yer, yazar ve silen tek satırda özetlenir. Alan olarak yalnızca metin kalır.
        assert len(embed.fields) == 1 and "42" in embed.footer.text and "55" in embed.footer.text
        assert not embed.thumbnail.url

    asyncio.run(run())


# Yazarı bilinmeyen ikinci silme varken yanlış yetkili yazılmadığını sınar.
def test_uncached_deletion_stays_ambiguous(monkeypatch):
    from services.delete_match import match

    monkeypatch.setattr("services.delete_match.WINDOW", 0.02)
    entry = Obj(user_id=93, extra=Obj(count=1))

    # Aynı, farklı ve gecikmiş silmeleri eşleştirir.
    # Çağıran: test_uncached_deletion_stays_ambiguous.
    # Kullandığı: services.delete_match.match.
    async def run():
        bot = Obj()
        # Aynı kanalda yazarı bilinen ve bilinmeyen iki silme tek kayda uyuyor.
        assert (
            await asyncio.gather(
                match(bot, 1, 30, None), match(bot, 1, 30, 42), match(bot, 1, 30, 42, audit=entry)
            )
            == [None] * 3
        )
        await asyncio.sleep(0.05)
        assert not bot._pending_message_deletes
        # Başka yazarın silmesi eşleşmeyi bozmaz.
        assert await asyncio.gather(
            match(bot, 1, 30, 7), match(bot, 1, 30, 42), match(bot, 1, 30, 42, audit=entry)
        ) == [None, entry, True]
        await asyncio.sleep(0.05)
        # Süresi geçmiş silme, sonradan gelen kayda bağlanmaz.
        assert await match(bot, 1, 30, None) is None
        assert await match(bot, 1, 30, 42, audit=entry) is None

    asyncio.run(run())
