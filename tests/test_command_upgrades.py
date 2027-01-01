"""12.33.0 ile gelen süreli işler, düello, bildirimler ve metin komutu seçenekleri."""

import asyncio
import json
import sqlite3
import time
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, MagicMock, patch

import discord
import pytest

from cogs import duel, welcome
from cogs.hub import usage_card
from core import shortcuts, suggest
from core.when import minutes_between, minutes_of
from database import release
from database.store import Denied
from services import away, duels, jobs, notices, timers
from tests.test_manage import GUEST, MEMBER, OWNER, STAFF, bot, g  # noqa: F401
from tests.test_reports import interaction


# Discord'un verdiği durum koduyla istek hatası üretir.
# Çağıran: test_ban_retry_and_missing.
def http(kind, status):
    return kind(Obj(status=status, reason="x", headers={}), "x")


# Üyenin cüzdan tutarını okur.
# Çağıran: düello ve transfer testleri.
def coins(bot, uid):  # noqa: F811
    row = bot.store.db.execute(
        "SELECT balance FROM wallet WHERE guild=1 AND user=?", (uid,)
    ).fetchone()
    return row[0] if row else 0


# Cüzdanlara para koyar.
# Çağıran: düello ve transfer testleri.
def fund(bot, **amounts):  # noqa: F811
    with bot.store.db:
        for uid, amount in amounts.items():
            release.credit(bot.store.db, 1, int(uid[1:]), amount, "Deneme")


# Kayıtlı bütün süreli işlerin zamanını geçmişe alır.
# Çağıran: süreli iş testleri.
def overdue(bot):  # noqa: F811
    with bot.store.db:
        bot.store.db.execute("UPDATE timers SET due=unixepoch()-1")


# Süreli yasağı gerçek komutla açar.
# Çağıran: yasak testleri.
def ban(bot, g, duration=None):  # noqa: F811
    i = interaction(bot, g, OWNER)
    g.ban, g.unban, g.fetch_member = AsyncMock(), AsyncMock(), AsyncMock(side_effect=g.get_member)
    cog = bot.get_cog("Moderation")
    with (
        patch("services.moderation.confirm", AsyncMock(return_value=True)),
        patch("services.moderation.log_action", AsyncMock()),
    ):
        asyncio.run(cog.ban.callback(cog, i, g.get_member(MEMBER), "Reklam", duration=duration))
    return bot.store.db.execute("SELECT max(id) FROM cases").fetchone()[0]


# Süreli işleri, log göndermeden bir kez işler.
# Çağıran: süreli iş testleri.
def tick(bot, g):  # noqa: F811
    with (
        patch("services.moderation.log_action", AsyncMock()),
        patch("services.timers.audit_event", AsyncMock()),
    ):
        asyncio.run(timers.run(bot, g))


# Süreli yasağın bitişte kalktığını, kaydın bir kez işlendiğini ve sicile yazıldığını sınar.
def test_timed_ban_lifts_once(bot, g):  # noqa: F811
    case = ban(bot, g, "1 gün")
    due, data = bot.store.db.execute("SELECT due,data FROM timers WHERE kind='ban'").fetchone()
    assert abs(due - time.time() - 86400) < 5 and json.loads(data) == case
    audit = g.ban.await_args.kwargs["reason"]
    g.fetch_ban = AsyncMock(return_value=Obj(reason=audit))
    tick(bot, g)
    g.unban.assert_not_awaited()
    overdue(bot)
    tick(bot, g)
    tick(bot, g)
    g.unban.assert_awaited_once()
    assert not bot.store.db.execute("SELECT 1 FROM timers").fetchone()
    assert bot.store.history(1, MEMBER)[0][3] == "unban"
    assert not bot.store.penalties(1)


# Elle yenilenen yasağın kaldırılmadığını ve süresiz yasağın eski süreyi sildiğini sınar.
def test_newer_ban_is_kept(bot, g):  # noqa: F811
    ban(bot, g, "1 gün")
    g.fetch_ban = AsyncMock(return_value=Obj(reason="Elle verildi"))
    overdue(bot)
    tick(bot, g)
    g.unban.assert_not_awaited()
    assert not bot.store.db.execute("SELECT 1 FROM timers").fetchone()
    with bot.store.db:
        bot.store.db.execute("DELETE FROM cases")
    ban(bot, g, "1 gün")
    with bot.store.db:
        bot.store.db.execute("UPDATE cases SET status='revoked'")
    ban(bot, g)
    assert not bot.store.db.execute("SELECT 1 FROM timers").fetchone()


# Discord hatasında işin silinmeden ertelendiğini, yasak kalmadıysa silindiğini sınar.
# Kullandığı: http.
def test_ban_retry_and_missing(bot, g):  # noqa: F811
    ban(bot, g, "1 gün")
    for error, wait in (
        (http(discord.HTTPException, 503), timers.RETRY),
        (http(discord.Forbidden, 403), timers.BLOCKED),
    ):
        overdue(bot)
        g.fetch_ban = AsyncMock(side_effect=error)
        tick(bot, g)
        due = bot.store.db.execute("SELECT due FROM timers").fetchone()[0]
        assert abs(due - time.time() - wait) < 5
    overdue(bot)
    g.fetch_ban = AsyncMock(side_effect=http(discord.NotFound, 404))
    tick(bot, g)
    assert not bot.store.db.execute("SELECT 1 FROM timers").fetchone()


# Elle kaldırılan yasağın zamanlayıcısının da silindiğini sınar.
def test_manual_unban_drops_timer(bot, g):  # noqa: F811
    ban(bot, g, "1 gün")
    cog, i = bot.get_cog("Moderation"), interaction(bot, g, OWNER)
    with (
        patch("cogs.moderation.log_action", AsyncMock()),
        patch("cogs.moderation.log_cards.settle", AsyncMock()),
        patch("cogs.moderation.reply", AsyncMock()),
    ):
        asyncio.run(cog.unban.callback(cog, i, str(10**17), "İtiraz"))
        assert bot.store.db.execute("SELECT 1 FROM timers").fetchone()
        timers.plan(bot.store.db, 1, "ban", 10**17, time.time() + 99, 1)
        asyncio.run(cog.unban.callback(cog, i, str(10**17), "İtiraz"))
    assert bot.store.db.execute("SELECT target FROM timers").fetchall() == [(MEMBER,)]


# Ceza listesinin sebebi, yetkiliyi ve bitişi yazdığını sınar.
def test_penalties_show_details(bot, g):  # noqa: F811
    ban(bot, g, "1 gün")
    cog, i = bot.get_cog("Moderation"), interaction(bot, g, OWNER)
    with patch("cogs.moderation.reply", AsyncMock()) as reply:
        asyncio.run(cog.penalties.callback(cog, i))
    text = reply.await_args.args[2]
    assert "Reklam" in text and f"<@{OWNER}>" in text and "bitiş <t:" in text
    assert "1440 dk" not in text


# Süreli kilidin açıldığını ve elle açılan kanalın zamanlayıcısının silindiğini sınar.
def test_timed_lock(bot, g):  # noqa: F811
    channel, state = g.get_channel(12), discord.PermissionOverwrite()
    channel.guild, channel.overwrites_for = g, lambda who: state
    channel.set_permissions = AsyncMock()
    g.default_role = g.roles[0]
    cog, i = bot.get_cog("Admin"), interaction(bot, g, OWNER, 12)
    with (
        patch("cogs.admin.reply", AsyncMock()),
        patch("cogs.admin.audit_event", AsyncMock()),
        patch("cogs.admin.owner_channel", lambda i: i.channel),
    ):
        asyncio.run(cog.lock.callback(cog, i, "30 dk", "Duyuru @everyone"))
        card = channel.send.await_args.kwargs["embed"].description
        assert state.send_messages is False and "Duyuru" in card and "@everyone" not in card
        overdue(bot)
        tick(bot, g)
        assert state.send_messages is None and not bot.store.get(1, "lock:12")
        asyncio.run(cog.lock.callback(cog, i, "30 dk"))
        asyncio.run(cog.unlock.callback(cog, i))
    assert not bot.store.db.execute("SELECT 1 FROM timers").fetchone()


# Yavaş modun ilk değere döndüğünü, elle değişen ayara dokunulmadığını sınar.
def test_timed_slowmode(bot, g):  # noqa: F811
    channel = g.get_channel(12)
    channel.slowmode_delay = 5

    # Kanal düzenlemesini sahte kanala uygular.
    # Çağıran: test_timed_slowmode.
    async def edit(slowmode_delay, **_):
        channel.slowmode_delay = slowmode_delay

    channel.edit = edit
    cog, i = bot.get_cog("Admin"), interaction(bot, g, OWNER, 12)
    with (
        patch("cogs.admin.reply", AsyncMock()),
        patch("cogs.admin.audit_event", AsyncMock()),
        patch("cogs.admin.owner_channel", lambda i: i.channel),
    ):
        asyncio.run(cog.slowmode.callback(cog, i, 30, "1 saat"))
        asyncio.run(cog.slowmode.callback(cog, i, 60, "1 saat"))
        overdue(bot)
        tick(bot, g)
        assert channel.slowmode_delay == 5
        asyncio.run(cog.slowmode.callback(cog, i, 30, "1 saat"))
        channel.slowmode_delay = 90
        overdue(bot)
        tick(bot, g)
        assert channel.slowmode_delay == 90


# Oylama özetinin oyları ve eşit birincileri doğru yazdığını sınar.
def test_poll_summary():
    poll = Obj(
        question="Ne zaman?", answers=[Obj(vote_count=n, text=t) for n, t in ((1, "A"), (3, "B"))]
    )
    card = timers.poll_card(poll)
    assert card.description.startswith("🏆 **B**") and "%75 · 3 oy" in card.description
    empty = timers.poll_card(Obj(question="?", answers=[Obj(vote_count=0, text="A")]))
    assert empty.description == "Hiç oy kullanılmadı."


# Düello parasının her durumda korunduğunu sınar: açılış, çift kabul ve tek sonuç.
def test_duel_settles_once(bot, g):  # noqa: F811
    db = bot.store.db
    fund(bot, u50=100, u51=100)
    key = duels.propose(db, 1, 12, MEMBER, GUEST, 40)
    assert coins(bot, MEMBER) == 60
    for uid, attempt in ((MEMBER, duels.propose), (STAFF, duels.accept)):
        args = (12, uid, GUEST, 1) if attempt is duels.propose else (key, uid)
        with pytest.raises(Denied):
            attempt(db, 1, *args)
    *_, winner = duels.accept(db, 1, key, GUEST)
    assert sorted((coins(bot, MEMBER), coins(bot, GUEST))) == [60, 140]
    assert coins(bot, winner) == 140
    for call in (duels.accept, duels.cancel):
        with pytest.raises(Denied):
            call(db, 1, key, GUEST)
    assert coins(bot, MEMBER) + coins(bot, GUEST) == 200
    rows = db.execute("SELECT net FROM hb_rounds ORDER BY net").fetchall()
    assert rows == [(-40,), (40,)]


# Ret, iptal ve süre aşımında bahsin bir kez geri geldiğini sınar.
def test_duel_refunds(bot, g):  # noqa: F811
    db = bot.store.db
    fund(bot, u50=100)
    for uid in (MEMBER, GUEST):
        duels.cancel(db, 1, duels.propose(db, 1, 12, MEMBER, GUEST, 40), uid)
        assert coins(bot, MEMBER) == 100
    duels.propose(db, 1, 12, MEMBER, GUEST, 40)
    with db:
        db.execute("UPDATE duels SET expires=1,message=7")
    partial = MagicMock(edit=AsyncMock())
    g.get_channel(12).get_partial_message = MagicMock(return_value=partial)
    g.get_channel_or_thread = g.get_channel
    asyncio.run(duel.refund(bot, g))
    asyncio.run(duel.refund(bot, g))
    partial.edit.assert_awaited_once()
    assert coins(bot, MEMBER) == 100


# Mola, kayıp sınırı ve yetersiz bakiyenin iki tarafı da koruduğunu, paranın değişmediğini sınar.
def test_duel_limits(bot, g):  # noqa: F811
    db = bot.store.db
    fund(bot, u50=100, u51=10)
    key = duels.propose(db, 1, 12, MEMBER, GUEST, 40)
    with pytest.raises(Denied, match="40 Basri Coin"):
        duels.accept(db, 1, key, GUEST)
    fund(bot, u51=90)
    with db:
        db.execute("INSERT INTO hb_limits VALUES(1,?,100000,30)", (GUEST,))
    with pytest.raises(Denied, match="sınırın"):
        duels.accept(db, 1, key, GUEST)
    with db:
        db.execute("DELETE FROM hb_limits")
        db.execute("INSERT INTO hb_pause VALUES(1,?,unixepoch()+99)", (MEMBER,))
    with pytest.raises(Denied, match="Karşı taraf"):
        duels.accept(db, 1, key, GUEST)
    assert (coins(bot, MEMBER), coins(bot, GUEST)) == (60, 100)
    duels.cancel(db, 1, key, MEMBER)
    with pytest.raises(Denied):
        duels.propose(db, 1, 12, MEMBER, GUEST, 1)
    assert coins(bot, MEMBER) == 100


# Teklif mesajı gönderilemeyince bahsin geri geldiğini, bota ve kendine teklif yapılamadığını sınar.
# Kullandığı: http.
def test_duel_message(bot, g):  # noqa: F811
    fund(bot, u50=100)
    i = interaction(bot, g, MEMBER, 12)
    i.original_response = AsyncMock(return_value=Obj(id=77))
    casino = bot.get_cog("Casino")
    asyncio.run(casino.casino.callback(casino, i, bahis=20, rakip=g.get_member(OWNER)))
    assert len(i.response.send_message.await_args.kwargs["view"].children) == 2
    assert bot.store.db.execute("SELECT message FROM duels").fetchone() == (77,)
    with pytest.raises(Denied):
        asyncio.run(casino.casino.callback(casino, i, "zar", 5, None, g.get_member(OWNER)))
    with pytest.raises(Denied):
        asyncio.run(casino.casino.callback(casino, i, rakip=g.get_member(MEMBER)))
    i = interaction(bot, g, STAFF, 12)
    fund(bot, u11=50)
    i.response.send_message.side_effect = http(discord.HTTPException, 500)
    with pytest.raises(discord.HTTPException):
        asyncio.run(casino.casino.callback(casino, i, bahis=20, rakip=g.get_member(OWNER)))
    assert coins(bot, STAFF) == 50


# Yinelenen hatırlatıcının kaçan günleri atlayıp aynı saatte sürdüğünü, ertelemenin tek kayıt
# açtığını sınar.
def test_recurring_reminder_and_snooze(bot, g):  # noqa: F811
    db, member = bot.store.db, g.get_member(MEMBER)
    member.send = AsyncMock()
    past = int(time.time()) - 3 * 86400 - 50
    with db:
        db.execute(
            "INSERT INTO reminders(guild,user,due,body,cycle) VALUES(1,?,?,'İlaç',86400)",
            (MEMBER, past),
        )
    cog = bot.get_cog("Welcome")
    bot.get_guild, bot.is_ready = (lambda gid: g), (lambda: True)
    asyncio.run(cog.deliver.coro(cog))
    asyncio.run(cog.deliver.coro(cog))
    member.send.assert_awaited_once()
    due = db.execute("SELECT due FROM reminders").fetchone()[0]
    assert due > time.time() and (due - past) % 86400 == 0
    i = Obj(
        client=bot,
        guild=None,
        user=member,
        message=Obj(content=member.send.await_args.args[0]),
        response=AsyncMock(),
    )
    button = welcome.Snooze(1)
    asyncio.run(button.callback(i))
    asyncio.run(button.callback(i))
    rows = db.execute("SELECT body,cycle FROM reminders ORDER BY id").fetchall()
    assert rows == [("İlaç", 86400), ("İlaç", 0)]


# Eski hatırlatıcı tablosuna yineleme sütununun veri kaybetmeden eklendiğini sınar.
def test_reminder_migration():
    db = sqlite3.connect(":memory:")
    db.execute(
        "CREATE TABLE reminders(id INTEGER PRIMARY KEY AUTOINCREMENT,guild INTEGER,user INTEGER,"
        "due INTEGER,body TEXT,attempt INTEGER DEFAULT 0)"
    )
    db.execute("INSERT INTO reminders(guild,user,due,body) VALUES(1,2,3,'x')")
    for _ in range(2):
        welcome.Welcome(Obj(store=Obj(db=db)))
    assert db.execute("SELECT body,cycle FROM reminders").fetchall() == [("x", 0)]


# Mesleklerin ortalamasının eşit kaldığını ve kazancın sıfıra düşmediğini sınar.
def test_jobs_are_fair():
    for _, _, ranges, _ in jobs.JOBS.values():
        weight = sum(w for w, _, _ in ranges)
        assert abs(sum(w * (low + high) / 2 for w, low, high in ranges) / weight - 15) < 0.1
        assert min(low for _, low, _ in ranges) + min(n for n, _ in jobs.EVENTS) > 0
    assert sum(n for n, _ in jobs.EVENTS) == 0
    assert jobs.title(None) == jobs.title("garson")


# Transfer haberinin art arda gitmediğini, kapatılabildiğini ve notta bağlantı olamadığını sınar.
def test_transfer_notice(bot, g):  # noqa: F811
    fund(bot, u50=100)
    target = g.get_member(GUEST)
    target.send = AsyncMock()
    cog, i = bot.get_cog("Arcade"), interaction(bot, g, MEMBER, 12)
    with pytest.raises(Denied):
        asyncio.run(cog.send.callback(cog, i, target, 5, "https://x.test"))
    assert coins(bot, GUEST) == 0
    for _ in range(2):
        asyncio.run(cog.send.callback(cog, i, target, 5, "*Teşekkürler*"))
    target.send.assert_awaited_once()
    assert coins(bot, GUEST) == 10
    bot.transfer_told = {}
    notices.set_transfer(bot.store, 1, GUEST, False)
    asyncio.run(cog.send.callback(cog, i, target, 5))
    target.send.assert_awaited_once()


# Günlük ödül mesajının her ödülde bir kez ve yalnızca isteyene gittiğini sınar.
# Kullandığı: http.
def test_daily_notice(bot, g):  # noqa: F811
    fund(bot, u50=1, u51=1)
    member = g.get_member(MEMBER)
    member.send = AsyncMock()
    g.get_member(GUEST).send = AsyncMock()

    # Ödülün alınma anını geçmişe yazar.
    # Çağıran: test_daily_notice.
    def claimed(ago):
        with bot.store.db:
            bot.store.db.execute("UPDATE wallet SET daily=unixepoch()-?", (ago,))

    claimed(90000)
    notices.set_daily(bot.store, 1, MEMBER, True)
    asyncio.run(notices.daily(bot, g))
    member.send.assert_not_awaited()
    claimed(100)
    asyncio.run(notices.daily(bot, g))
    member.send.assert_not_awaited()
    claimed(86401)
    asyncio.run(notices.daily(bot, g))
    asyncio.run(notices.daily(bot, g))
    member.send.assert_awaited_once()
    g.get_member(GUEST).send.assert_not_awaited()
    claimed(88000)
    member.send.side_effect = http(discord.Forbidden, 403)
    asyncio.run(notices.daily(bot, g))
    assert not notices.wants_daily(bot.store, 1, MEMBER)


# Uzaktaki üye etiketlenince bilgi verildiğini, tekrar yazılmadığını ve dönünce durumun kalktığını
# sınar.
def test_away(bot, g):  # noqa: F811
    channel = g.get_channel(12)
    away.save(bot.store, 1, MEMBER, "**mola**")

    # Kanala üye adına mesaj gönderilmiş gibi yapar.
    # Çağıran: test_away.
    def say(uid, *mentions):
        message = Obj(guild=g, author=g.get_member(uid), channel=channel, mentions=list(mentions))
        asyncio.run(away.handle(bot, message))

    say(GUEST, g.get_member(MEMBER))
    say(GUEST, g.get_member(MEMBER))
    channel.send.assert_awaited_once()
    assert r"\*\*mola" in channel.send.await_args.args[0]
    say(MEMBER)
    assert bot.store.get(1, f"afk:{MEMBER}")
    bot.store.put(1, f"afk_since:{MEMBER}", 1)
    say(MEMBER)
    assert not bot.store.get(1, f"afk:{MEMBER}") and channel.send.await_count == 2
    with pytest.raises(Denied):
        away.save(bot.store, 1, MEMBER, "discord.gg/abc")


# Metin komutu seçeneklerinin doğru parametreye çevrildiğini ve eski kısayol çakışmasını sınar.
def test_text_options(g):  # noqa: F811
    parse = shortcuts.options
    assert parse(g, "sıralama", "ses ay") == {"metric": "seconds", "period": "month"}
    assert parse(g, "zenginler", "Hafta") == {"dönem": "hafta"}
    assert parse(g, "grafik", "30 mesaj") == {"gün": 30, "ölçüt": "mesaj"}
    assert parse(g, "çalış", "balıkçı") == {"meslek": "balıkçı"}
    assert parse(g, "afk", "yemekteyim") == {"reason": "yemekteyim"}
    for name, arg in (("sıralama", "ses mesaj"), ("zenginler", "dün"), ("bakiye", "x")):
        with pytest.raises(Denied):
            parse(g, name, arg)
    cfg = {"disabled": [], "fold": True, "aliases": {"bakiye": "b afk calis"}}
    assert shortcuts.mapping(shortcuts.current(cfg))["afk"] == "afk"
    assert cfg["aliases"]["bakiye"] == "b"


# Metin komutlarındaki her kelimenin gerçek komut seçeneğine karşılık geldiğini sınar.
def test_text_options_match_commands(bot):  # noqa: F811
    for name, words in shortcuts.WORDS.items():
        known = {p.name: p for p in bot.tree.get_command(name).parameters}
        for key, value in words.values():
            choices = [c.value for c in known[key].choices]
            assert not choices or value in choices, (name, key, value)


# İleri saatli ekip ilanının kadroyu bir kez çağırdığını ve oyunun önerildiğini sınar.
def test_planned_lobby(bot, g):  # noqa: F811
    db, channel = bot.store.db, g.get_channel(12)
    cog, i = bot.get_cog("Lobbies"), interaction(bot, g, MEMBER, 12)
    i.response.send_message.return_value = Obj(message_id=800)
    i.channel.guild = g
    start = int(time.time()) + 3600
    asyncio.run(cog.publish(i, "Valorant", 5, "Rahat", None, start=start))
    mid, raw, expires = db.execute("SELECT message,state,expires FROM lobby").fetchone()
    assert json.loads(raw)["start"] == start and expires == start + 1800
    bot.get_channel = g.get_channel
    asyncio.run(cog.summon())
    channel.send.reset_mock()
    with db:
        state = json.loads(raw) | {"start": 1}
        db.execute("UPDATE lobby SET state=? WHERE message=?", (json.dumps(state), mid))
    asyncio.run(cog.summon())
    asyncio.run(cog.summon())
    channel.send.assert_awaited_once()
    assert f"<@{MEMBER}>" in channel.send.await_args.args[0]
    i.namespace, i.command = Obj(oyun="valorant"), Obj(name="oyuncuara")
    assert [c.value for c in asyncio.run(suggest.games(None, i, "val"))] == ["Valorant"]
    assert asyncio.run(suggest.sizes(None, i, ""))[0].value == 5


# Kullanım raporunun toplamı, hiç kullanılmayanları ve kaldırılan komutları ayırdığını sınar.
def test_usage_report(bot):  # noqa: F811
    with bot.store.db:
        bot.store.db.executemany(
            "INSERT INTO stat_count VALUES(1,date('now','+3 hours'),?,'command',?,?)",
            [(1, "ping", 2), (2, "ping", 3), (1, "eski", 9)],
        )
    card = usage_card(bot.store.db, 1, {"ping": "info", "afk": "community"})
    assert card.description == "`/ping` · **5**"
    assert card.fields[0].value == "`/afk`"


# Herkesi taşımanın yetkisiz hedefleri atladığını ve kalanı bildirdiğini sınar.
def test_move_everyone(bot, g):  # noqa: F811
    source, goal = g.get_channel(20), MagicMock(spec=discord.VoiceChannel)
    goal.id, goal.mention = 21, "<#21>"
    goal.permissions_for = lambda who: discord.Permissions.all()
    source.permissions_for = goal.permissions_for
    source.members = [g.get_member(MEMBER), g.get_member(OWNER), g.get_member(STAFF)]
    for member in source.members:
        member.move_to = AsyncMock()
    cog, i = bot.get_cog("Policy"), interaction(bot, g, STAFF)
    with (
        patch("cogs.policy.confirm", AsyncMock(return_value=True)),
        patch("cogs.policy.audit_event", AsyncMock()),
        patch("cogs.policy.reply", AsyncMock()) as reply,
    ):
        asyncio.run(
            cog.voice.callback(cog, i, "herkesi taşı", "Etkinlik", kanal=goal, kaynak=source)
        )
    g.get_member(OWNER).move_to.assert_not_awaited()
    g.get_member(MEMBER).move_to.assert_awaited_once()
    assert "2 üye" in reply.await_args.args[2] and "1 üye taşınamadı" in reply.await_args.args[2]
    with pytest.raises(Denied):
        asyncio.run(cog.voice.callback(cog, i, "taşı", "x", kanal=goal))


# Sicil sayfalarının ve tür süzgecinin doğru kayıtları getirdiğini sınar.
def test_record_pages(bot):  # noqa: F811
    store = bot.store
    for n in range(10):
        action = "warn" if n % 2 else "note"
        store.finish(store.reserve(1, OWNER, MEMBER, action, f"s{n}", True), "completed")
    assert [len(store.history(1, MEMBER, None, p)) for p in range(3)] == [8, 2, 0]
    assert {row[3] for row in store.history(1, MEMBER, "warn")} == {"warn"}


# Sık yazılan sebeplerin süresiz yazımıyla önde geldiğini ve bot kayıtlarının girmediğini sınar.
def test_reason_suggestions(bot, g):  # noqa: F811
    store = bot.store
    for actor, reason in ((STAFF, "5 dk • Flood"), (STAFF, "60 dk • Flood"), (2, "Otomatik")):
        store.finish(store.reserve(1, actor, MEMBER, "timeout", reason, True), "completed")
    i = interaction(bot, g, STAFF)
    i.command = Obj(name="sustur")
    with patch.object(type(bot), "user", Obj(id=2)):
        names = [c.value for c in asyncio.run(suggest.reasons(None, i, ""))]
    assert names[0] == "Flood" and "Otomatik" not in names and "Reklam" in names


# Süre sınırlarını ve ay birimini sınar.
def test_length_bounds():
    assert minutes_of("1 ay") == 43200 and minutes_between(60, 1, 90) == 60
    with pytest.raises(Denied, match="1 dakika ile 1 saat 30 dakika"):
        minutes_between("2 saat", 1, 90)


# Çekiliş şartlarının açılışta kaydedildiğini ve kartta göründüğünü sınar.
def test_draw_conditions(bot, g):  # noqa: F811
    cog, i = bot.get_cog("Events"), interaction(bot, g, STAFF, 12)
    i.original_response = AsyncMock(return_value=Obj(id=321))
    asyncio.run(cog.start_draw.callback(cog, i, "Oyun", "3 gün", gün=7, mesaj=20))
    assert json.loads(bot.store.get(1, "rules:321"))[1:3] == [7, 20]
    card = i.response.send_message.await_args.kwargs["embed"]
    assert card.fields[0].value == "7 gün üyelik · 20 puanlı mesaj"
    ends = bot.store.db.execute("SELECT deadline FROM giveaways").fetchone()[0]
    assert abs(ends - time.time() - 3 * 86400) < 5
