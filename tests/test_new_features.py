import asyncio
import json
from datetime import timedelta
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, MagicMock, patch

import discord
import pytest

from core.bot import create_bot
from database.store import Denied, Store
from services import feeds, schedule, warnings
from services import tournament as cups


# Rolleri ayarlı ve kendi kimliği belli test botu verir.
# Çağıran: pytest, adını parametre olarak alan testler.
# Kullandığı: database.store.Store, core.bot.create_bot.
@pytest.fixture
def bot():
    store = Store(":memory:")
    store.setup(1, 5, 2)
    result = create_bot(store, {1})
    with patch.object(type(result), "user", Obj(id=99)):
        yield result
    store.db.close()


# Verilen durum koduyla Discord isteği hatası üretir.
# Çağıran: test_warning_steps.run, test_schedule_without_permission_or_with_error.run.
def http_error(status):
    return discord.HTTPException(Obj(status=status, reason="x", headers={}), "x")


# Uyarı kademesi


# Üyeye tamamlanmış bir uyarı kaydı ekler.
# Çağıran: test_warning_steps.run.
# Kullandığı: database.store.Store.reserve.
def warned(store, uid):
    store.finish(store.reserve(1, 11, uid, "warn", "Reklam", True), "completed")


# Uyarı kademesinin tam sayıda susturduğunu ve daha uzun cezayı kısaltmadığını sınar.
def test_warning_steps(bot):
    # Uyarı sayısını artırıp başarılı, gereksiz ve izinsiz susturmaları dener.
    # Çağıran: test_warning_steps.
    # Kullandığı: warned, services.warnings.escalate, services.warnings.configure, http_error,
    # services.warnings.steps.
    async def run():
        store = bot.store
        target = Obj(id=13, timed_out_until=None, timeout=AsyncMock())
        guild = Obj(id=1)
        warned(store, 13)
        assert await warnings.escalate(bot, guild, target) is None
        warnings.configure(store, 1, 2, 60)
        warned(store, 13)
        assert "60 dk" in await warnings.escalate(bot, guild, target)
        target.timeout.assert_awaited_once()
        assert store.history(1, 13)[0][1:4] == (99, 13, "timeout")
        assert ("timeout", 13) in {(a, t) for _, t, a in store.penalties(1)}

        # Daha uzun süren kısıtlama kısaltılmamalı.
        target.timed_out_until = discord.utils.utcnow() + timedelta(days=2)
        assert "değiştirilmedi" in await warnings.escalate(bot, guild, target)
        target.timeout.assert_awaited_once()

        target.timed_out_until = None
        target.timeout.side_effect = http_error(403)
        assert "uygulanamadı" in await warnings.escalate(bot, guild, target)
        assert store.history(1, 13)[0][6] == "rejected"

        # Kademe yalnızca tam sayıda çalışır. Sıfır dakika kaldırır.
        warned(store, 13)
        assert await warnings.escalate(bot, guild, target) is None
        warnings.configure(store, 1, 2, 0)
        assert not warnings.steps(store, 1)

    asyncio.run(run())


# Turnuva


# İkiden üst sınıra her katılımcı sayısında turnuvanın tek şampiyonla bittiğini sınar.
# Kullandığı: services.tournament.bracket, services.tournament.advance.
@pytest.mark.parametrize("count", range(2, cups.LIMIT + 1))
def test_bracket_always_finishes(count):
    rounds = [cups.bracket(list(range(1, count + 1)))]
    assert sorted(p for m in rounds[0] for p in m[:2] if p) == list(range(1, count + 1))
    assert all(a for a, _, _ in rounds[0])
    champion, played = cups.advance(rounds), 0
    while not champion:
        match = next(m for m in rounds[-1] if not m[2])
        match[2] = match[1]
        played += 1
        champion = cups.advance(rounds)
    assert played == count - 1


# Kayıt, kontenjan, sonuç ve ödülün yinelenen isteklerde bozulmadığını sınar.
# Kullandığı: services.tournament.install, services.tournament.create, database.store.Denied,
# services.tournament.join, services.tournament.start ve 3 yer daha.
def test_tournament_flow(bot):
    db = bot.store.db
    cups.install(db)
    cid = cups.create(db, 1, 12, "Kupa", True, 3, 500)
    with pytest.raises(Denied, match="Önce açık"):
        cups.create(db, 1, 12, "İkinci", False, 4, 0)
    with db:
        db.execute("UPDATE cups SET message=70 WHERE id=?", (cid,))
    cups.join(db, 1, 70, 21, "Kartal")
    for message, uid, name, error in (
        (70, 21, "Başka", "Zaten"),
        (70, 22, "kartal", "alınmış"),
        (71, 22, "Aslan", "kapandı"),
    ):
        with pytest.raises(Denied, match=error):
            cups.join(db, 1, message, uid, name)
    with pytest.raises(Denied, match="en az iki"):
        cups.start(db, 1)
    cups.join(db, 1, 70, 22, "Aslan")
    cups.join(db, 1, 70, 23, "Kaplan")
    with pytest.raises(Denied, match="Kontenjan"):
        cups.join(db, 1, 70, 24, "Kurt")
    cups.start(db, 1)
    for operation in (
        lambda: cups.join(db, 1, 70, 24, "Kurt"),
        lambda: cups.leave(db, 1, 70, 21),
        lambda: cups.start(db, 1),
    ):
        with pytest.raises(Denied):
            operation()

    champion = None
    while not champion:
        rounds = cups.active(db, 1)["rounds"]
        match = next(m for m in rounds[-1] if not m[2])
        champion = cups.result(db, 1, match[0], match)
        # Aynı onayın ikinci kez gönderilmesi sonucu veya ödülü yinelememeli.
        with pytest.raises(Denied):
            cups.result(db, 1, match[0], match)
    assert db.execute("SELECT user,balance FROM wallet").fetchall() == [(champion, 500)]
    assert cups.create(db, 1, 12, "Yeni", False, 4, 0)


# Coin ödülünü yalnızca sunucu sahibinin belirleyebildiğini doğrular.
def test_tournament_prize_is_owner_only(bot):
    # Aynı turnuvayı ödüllü ve ödülsüz olarak moderatörle açar.
    # Çağıran: test_tournament_prize_is_owner_only.
    # Kullandığı: core.bot.Bot.load_modules, database.store.Denied, services.tournament.active.
    async def run():
        await bot.load_modules()
        guild = Obj(id=1, owner_id=10, get_role=lambda r: r)
        i = Obj(
            client=bot,
            guild=guild,
            guild_id=1,
            channel_id=12,
            user=Obj(id=11, get_role=lambda r: r == 5),
            response=AsyncMock(),
            original_response=AsyncMock(return_value=Obj(id=70)),
        )
        command = bot.tree.get_command("turnuva")
        with pytest.raises(Denied, match="sunucu sahibi"):
            await command.callback(command.binding, i, "oluştur", "Kupa", ödül=100)
        await command.callback(command.binding, i, "oluştur", "Kupa")
        assert cups.active(bot.store.db, 1)["message"] == 70

    asyncio.run(run())


# En kalabalık ve uzun adlı turnuva kartının Discord sınırına sığdığını sınar.
# Kullandığı: services.tournament.bracket, services.tournament.advance, cogs.tournament.card.
def test_largest_card_fits():
    from cogs.tournament import card

    names = {n: "W" * 30 for n in range(1, 33)}
    rounds = [cups.bracket(list(names))]
    while not cups.advance(rounds):
        for match in rounds[-1]:
            match[2] = match[2] or match[0]
    cup = {"title": "K" * 80, "teams": 1, "capacity": 32, "prize": 1, "rounds": rounds}
    embed = card(cup | {"state": "bitti"}, names, 1)
    assert len(embed) <= 6000 and all(0 < len(f.value) <= 1024 for f in embed.fields)


# Yayın bildirimi


FEED = """<feed xmlns:yt="http://www.youtube.com/xml/schemas/2015" xmlns="http://www.w3.org/2005/Atom">
<title>Kanal</title>{}</feed>"""
ENTRY = "<entry><yt:videoId>v{0}</yt:videoId><title>Video {0}</title><published>2026-01-0{0}T00:00:00+00:00</published></entry>"


# YouTube ve Twitch hesap yazımlarının doğrulandığını ve eksik ayarın açıklandığını sınar.
# Kullandığı: services.feeds.parse_target, database.store.Denied.
def test_feed_targets(monkeypatch):
    uid = "UC" + "a" * 22
    assert feeds.parse_target("youtube", f"https://youtube.com/channel/{uid}/videos") == uid
    with pytest.raises(Denied):
        feeds.parse_target("youtube", "https://youtube.com/@kanal")
    monkeypatch.delenv("TWITCH_CLIENT_ID", raising=False)
    with pytest.raises(Denied, match="TWITCH_CLIENT_ID"):
        feeds.parse_target("twitch", "yayinci")
    monkeypatch.setenv("TWITCH_CLIENT_ID", "a")
    monkeypatch.setenv("TWITCH_CLIENT_SECRET", "b")
    assert feeds.parse_target("twitch", "https://www.twitch.tv/Yayinci") == "yayinci"


# Yeni videoların sırayla, aynı yayınların tek kez duyurulduğunu sınar.
def test_announces_only_new(bot):
    # Eski, yeni ve tekrar okunan yayınları işler.
    # Çağıran: test_announces_only_new.
    # Kullandığı: core.bot.Bot.load_modules, services.feeds.parse_videos,
    # cogs.streams.Streams.videos.
    async def run():
        await bot.load_modules()
        cog = bot.get_cog("Streams")
        channel = Obj(send=AsyncMock())
        guild = Obj(get_channel=lambda c: channel, get_role=lambda r: None)
        name, first = feeds.parse_videos(FEED.format(ENTRY.format(1)))
        assert name == "Kanal"
        db = bot.store.db
        db.execute(
            "INSERT INTO feeds VALUES(1,1,'youtube','UC','Kanal',50,0,?)", (str(first[0][0]),)
        )

        # Yayın takibinin güncel veritabanı satırını okur.
        # Çağıran: test_announces_only_new.run.
        def row():
            return db.execute(
                "SELECT id,guild,platform,target,name,channel,role,seen FROM feeds"
            ).fetchone()

        with patch.object(type(bot), "get_guild", lambda self, gid: guild):
            await cog.videos(row(), (name, first))
            channel.send.assert_not_awaited()
            found = feeds.parse_videos(FEED.format("".join(ENTRY.format(n) for n in (1, 3, 2))))
            await cog.videos(row(), found)
            urls = [c.kwargs["embed"].url[-2:] for c in channel.send.await_args_list]
            assert urls == ["v2", "v3"]
            await cog.videos(row(), found)
            assert channel.send.await_count == 2

            live = {"UC": {"id": "9", "title": "Oyun"}}
            await cog.stream(row(), live)
            await cog.stream(row(), live)
            # Twitch okunamadığında yayın bitmiş sayılmaz.
            await cog.stream(row(), None)
            assert channel.send.await_count == 3

    asyncio.run(run())


# Yıldız panosu


# Yıldız panosu testinin kanallarını, mesajını ve değiştirilebilir tepkilerini kurar.
# Çağıran: test_starboard.run, test_starboard_keeps_private_channels_private.run.
def star_world(hidden=False):
    """Üye rolü panoyu görür. hidden ise kaynağı göremez."""
    guild = Obj(id=1, roles=["member"])
    board = MagicMock(spec=discord.TextChannel)
    source = MagicMock(spec=discord.TextChannel)
    board.id, source.id, source.mention = 50, 12, "<#12>"
    board.is_nsfw.return_value = source.is_nsfw.return_value = False
    board.permissions_for = lambda r: Obj(view_channel=True)
    source.permissions_for = lambda r: Obj(view_channel=not hidden)
    board.send = AsyncMock(return_value=Obj(id=900))
    post = Obj(edit=AsyncMock(), delete=AsyncMock())
    board.get_partial_message = lambda mid: post
    guild.get_channel = guild.get_channel_or_thread = {50: board, 12: source}.get
    users = []

    # Mesaja yıldız veren sahte üyeleri sırayla verir.
    # Çağıran: star_world.
    async def reacted(limit):
        for user in users:
            yield user

    reaction = MagicMock(emoji="⭐", users=reacted)
    message = Obj(
        reactions=[reaction],
        author=Obj(id=13, display_name="Deniz", display_avatar=Obj(url="https://x/a.png")),
        content="Güzel an",
        created_at=discord.utils.utcnow(),
        jump_url="https://discord.com/x",
        attachments=[],
    )
    source.fetch_message = AsyncMock(return_value=message)

    # Yıldız veren üyeleri ve toplam sayıyı değiştirir.
    # Çağıran: star_world.
    def stars(*ids):
        users[:] = [Obj(id=n, bot=n == 99) for n in ids]
        reaction.count = len(ids)

    return guild, board, post, stars


# Panoya taşıma, sayı güncelleme ve kaynakla birlikte silmeyi sınar.
def test_starboard(bot):
    # Yıldızları eşiğin altından üstüne çıkarır ve kaynak mesajı siler.
    # Çağıran: test_starboard.
    # Kullandığı: core.bot.Bot.load_modules, star_world.
    async def run():
        await bot.load_modules()
        assert bot.intents.guild_reactions
        cog = bot.get_cog("Starboard")
        event = Obj(guild_id=1, channel_id=12, message_id=700, emoji=Obj(name="⭐"))
        guild, board, post, stars = star_world()
        with patch.object(type(bot), "get_guild", lambda self, gid: guild):
            stars(1, 2)
            await cog.on_raw_reaction_add(event)
            board.send.assert_not_awaited()
            bot.store.put(1, "starboard", json.dumps([50, 2]))
            # Yazarın ve botun yıldızı sayılmaz.
            stars(1, 13, 99)
            await cog.on_raw_reaction_add(event)
            board.send.assert_not_awaited()
            stars(1, 2)
            await cog.on_raw_reaction_add(event)
            stars(1, 2, 3)
            await cog.on_raw_reaction_add(event)
            board.send.assert_awaited_once()
            assert "**3**" in post.edit.await_args.kwargs["content"]
            await cog.on_raw_message_delete(Obj(guild_id=1, message_id=700))
            post.delete.assert_awaited_once()

    asyncio.run(run())


# Üyelerin göremediği kanaldaki mesajın panoya taşınmadığını doğrular.
def test_starboard_keeps_private_channels_private(bot):
    # Gizli kaynaktaki mesaja yeterli yıldız olayı gönderir.
    # Çağıran: test_starboard_keeps_private_channels_private.
    # Kullandığı: core.bot.Bot.load_modules, star_world.
    async def run():
        await bot.load_modules()
        bot.store.put(1, "starboard", json.dumps([50, 1]))
        guild, board, _, stars = star_world(hidden=True)
        stars(1, 2)
        with patch.object(type(bot), "get_guild", lambda self, gid: guild):
            await bot.get_cog("Starboard").on_raw_reaction_add(
                Obj(guild_id=1, channel_id=12, message_id=700, emoji=Obj(name="⭐"))
            )
        board.send.assert_not_awaited()

    asyncio.run(run())


# Etkinlik ve oylama


# Discord etkinliğinin haftalık günü ve yeri doğru biçimde gönderdiğini sınar.
# Kullandığı: services.schedule.payload.
def test_schedule_payload():
    # 21 Aralık 2026 Pazartesi 22.30 UTC. Türkiye'de salı olsa da kural UTC gününü ister.
    data = schedule.payload("Gece", 1797892200, 60, None, None, True, "#sohbet")
    assert data["recurrence_rule"]["by_weekday"] == [0]
    assert data["entity_type"] == 3 and data["entity_metadata"] == {"location": "#sohbet"}
    data = schedule.payload("Gece", 1797892200, 60, "x", Obj(id=8), False, "#sohbet")
    assert data["channel_id"] == "8" and "recurrence_rule" not in data


# İzin veya Discord hatasının etkinlik duyurusunu çökertmediğini sınar.
def test_schedule_without_permission_or_with_error():
    # Aynı etkinliği izinsiz, başarılı ve hatalı yanıtla yayımlar.
    # Çağıran: test_schedule_without_permission_or_with_error.
    # Kullandığı: services.schedule.publish, http_error.
    async def run():
        request = AsyncMock(return_value={"id": "5"})
        i = Obj(
            app_permissions=discord.Permissions.none(),
            channel=Obj(name="sohbet"),
            client=Obj(http=Obj(request=request)),
            guild_id=1,
            user=Obj(id=11),
        )
        args = (i, "Gece", 1797892200, 60, None, None, False)
        assert "izni ver" in await schedule.publish(*args)
        request.assert_not_awaited()
        i.app_permissions = discord.Permissions(create_events=True)
        assert "/events/1/5" in await schedule.publish(*args)
        request.side_effect = http_error(400)
        assert "oluşturulamadı" in await schedule.publish(*args)

    asyncio.run(run())


# Oylama komutunun seçenekleri, süreyi ve çoklu cevabı aktardığını doğrular.
def test_poll_options(bot):
    # Üç seçenekli oylamayı gerçek komutla oluşturur.
    # Çağıran: test_poll_options.
    # Kullandığı: core.bot.Bot.load_modules.
    async def run():
        await bot.load_modules()
        i = Obj(client=bot, guild=Obj(id=1), guild_id=1, response=AsyncMock())
        i.channel_id, i.original_response = 5, AsyncMock(return_value=Obj(id=900))
        command = bot.tree.get_command("oylama")
        await command.callback(
            command.binding, i, "Ne zaman?", "A", "B", üçüncü="C", saat=24, çoklu=True
        )
        poll = i.response.send_message.await_args.kwargs["poll"]
        assert [a.text for a in poll.answers] == ["A", "B", "C"]
        assert poll.multiple and poll.duration == timedelta(hours=24)
        # Sonuç özeti bitişten sonrasına planlanır.
        assert bot.store.db.execute("SELECT kind,target,data FROM timers").fetchone() == (
            "poll",
            900,
            "5",
        )

    asyncio.run(run())


# Birleştirilen komutlar


# Birleştirilen destek ve davet ayarlarının verilmeyen alanları koruduğunu sınar.
def test_merged_settings(bot):
    # Kategori yetkilisi ve davet ödülünü kaydeder, korur ve kaldırır.
    # Çağıran: test_merged_settings.
    # Kullandığı: core.bot.Bot.load_modules, database.store.Denied.
    async def run():
        await bot.load_modules()
        guild = Obj(id=1, owner_id=10, get_role=lambda r: r)
        response = AsyncMock()
        response.is_done = lambda: False
        i = Obj(client=bot, guild=guild, guild_id=1, user=Obj(id=10), response=response, extras={})
        support = bot.tree.get_command("destekayar")
        bot.store.put(1, "staff:Öneri", 77)
        with pytest.raises(Denied, match="kategori"):
            await support.callback(support.binding, i, rol=Obj(id=8))
        await support.callback(support.binding, i, dakika=15)
        assert bot.store.get(1, "staff:Öneri") == "77"
        await support.callback(support.binding, i, kategori="Öneri")
        assert bot.store.get(1, "staff:Öneri") is None

        invites = bot.tree.get_command("davetayar")
        with patch("cogs.automation.validate"):
            with pytest.raises(Denied, match="hedef"):
                await invites.callback(invites.binding, i, False, ödül=Obj(id=8))
            await invites.callback(invites.binding, i, False, 5, ödül=Obj(id=8))
        assert bot.store.get(1, "invite_reward") == "8"
        await invites.callback(invites.binding, i, False, 5)
        assert bot.store.get(1, "invite_reward") == "8"
        await invites.callback(invites.binding, i, False, 5, ödül_kaldır=True)
        assert bot.store.get(1, "invite_reward") is None

    asyncio.run(run())
