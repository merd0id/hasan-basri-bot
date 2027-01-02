"""Web panelindeki üye, kurulum ve canlı yönetim sayfaları."""

import asyncio
import json
import re
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, MagicMock, patch

import discord
import pytest
from aiohttp.test_utils import TestClient, TestServer

from cogs.dashboard import MANAGE, ORIGIN, Dashboard
from core.bot import create_bot
from core.panel_actor import PanelInteraction, plain
from database.store import Denied, Store
from services import live_panel, member_panel, setup_panel
from services.panel_fields import Field, parse, read

OWNER, STAFF, MEMBER, GUEST = 10, 11, 50, 51

PLAIN = discord.Permissions(view_channel=True, send_messages=True, read_message_history=True)


# Rol sırasını ve izinlerini gerçek Discord rolü gibi karşılaştırabilen sahte roldür.
# Kullanan: server, tests.test_staff_panel.g.
class Role:
    # Rolün adını, sırasını, üyelerini ve izinlerini ayarlar.
    def __init__(self, rid, name, position, members=(), perms=0):
        self.id, self.name, self.position = rid, name, position
        self.members, self.managed = list(members), False
        self.permissions = discord.Permissions(perms)
        self.colour = self.color = discord.Colour(0x5865F2 if position % 2 else 0)
        self.mention = f"<@&{rid}>"
        self.tags, self.mentionable = None, False
        self.secondary_colour, self.hoist = None, False

    # En alttaki rolün herkes rolü olduğunu bildirir.
    def is_default(self):
        return self.position == 0

    # Rolün daha aşağıda olup olmadığını sırasıyla karşılaştırır.
    def __lt__(self, other):
        return self.position < other.position

    # Rolün daha yukarıda olup olmadığını sırasıyla karşılaştırır.
    def __gt__(self, other):
        return self.position > other.position

    # Rolün aynı veya daha yukarıda olduğunu denetler.
    def __ge__(self, other):
        return self.position >= other.position

    # Rolün aynı veya daha aşağıda olduğunu denetler.
    def __le__(self, other):
        return self.position <= other.position


# Panel testlerinin kullanacağı rolleri ve profili belirli üyeyi kurar.
# Çağıran: server, tests.test_staff_panel.g.
def person(uid, name, roles, top):
    member = MagicMock(spec=discord.Member)
    member.id, member.name, member.display_name = uid, name.lower(), name
    member.global_name = member.nick = None
    member.bot, member.voice, member.timed_out_until = False, None, None
    member.joined_at = datetime.now(UTC) - timedelta(days=uid % 40)
    member.created_at = datetime(2020, 1, 1, tzinfo=UTC)
    member.roles, member.top_role, member.mention = roles, top, f"<@{uid}>"
    member.get_role = lambda rid: next((r for r in roles if r.id == rid), None)
    member.display_avatar = MagicMock(url="https://cdn.discordapp.com/embed/avatars/1.png")
    member.display_avatar.replace.return_value = member.display_avatar
    member.guild_permissions = discord.Permissions.none()
    member.status, member.activities = discord.Status.offline, ()
    return member


# Yazı veya ses kanalını, istenirse özel izinlerle kurar.
# Çağıran: tests.test_live.test_busy_rooms_first, server.
def room(cid, name, kind=discord.TextChannel, private=False):
    channel = MagicMock(spec=kind)
    channel.id, channel.name, channel.mention = cid, name, f"<#{cid}>"
    channel.category, channel.slowmode_delay, channel.user_limit = None, 0, 0
    channel.members, channel.overwrites = [], {}

    # Kanalı görmesi gereken kişi veya role izin verir, diğerlerinden gizler.
    # Çağıran: room.
    def permissions(who):
        if who.id in (2, 99):
            return discord.Permissions.all()
        hidden = private and who.id not in (9, OWNER, STAFF)
        return discord.Permissions.none() if hidden else PLAIN

    channel.permissions_for = permissions
    channel.overwrites_for = lambda who: discord.PermissionOverwrite()
    channel.send = AsyncMock(return_value=Obj(id=700, jump_url="https://discord.com/x"))
    return channel


# Kurucu, yetkili, üye ve ziyaretçi bulunan küçük sunucuyu hazırlar.
# Çağıran: g, tests.test_panel_home.setup_values, tests.test_staff_panel.g.
# Kullandığı: Role, person, room.
def server():
    """Roller, dört kanal ve dört üyeyle küçük bir sunucu kur."""
    everyone, member = Role(1, "@everyone", 0), Role(4, "Üye", 5)
    gift, mod = Role(5, "Oyuncu", 2), Role(9, "Moderatör", 8)
    staff, visitor = Role(8, "Kayıt Yetkilisi", 6), Role(3, "Kayıtsız", 1)
    boss = Role(99, "Bot", 50, perms=discord.Permissions.all().value)
    roles = [everyone, visitor, gift, member, staff, mod, boss]
    people = [
        person(OWNER, "Kurucu", [everyone, member, mod], mod),
        person(STAFF, "Deniz", [everyone, member, mod], mod),
        person(MEMBER, "Ada", [everyone, gift, member], member),
        person(GUEST, "Misafir", [everyone, visitor], visitor),
    ]
    mod.members = people[:2]
    text = [
        room(12, "genel"),
        room(13, "kayıtlar", private=True),
        room(14, "destek-ada", private=True),
    ]
    voice = [room(20, "Sohbet", discord.VoiceChannel)]
    voice[0].members = [people[2]]
    people[2].voice = Obj(
        channel=voice[0],
        deaf=False,
        mute=False,
        self_deaf=False,
        self_mute=True,
        self_stream=True,
        self_video=False,
        afk=False,
        suppress=False,
    )
    category = MagicMock(spec=discord.CategoryChannel)
    category.id, category.name = 30, "Odalar"
    category.overwrites_for = lambda who: discord.PermissionOverwrite()
    channels = [*text, *voice, category]
    me = person(2, "Bot", [boss], boss)
    me.guild_permissions = discord.Permissions.all()

    # Panelde aranacak tek yasaklı hesabı verir.
    # Çağıran: server.
    async def bans(limit):
        yield Obj(user=Obj(id=77, name="yasakli", global_name=None), reason="spam")

    guild = Obj(
        id=1,
        name="Sunucu",
        owner_id=OWNER,
        owner=people[0],
        me=me,
        default_role=everyone,
        roles=roles,
        members=people,
        member_count=4,
        chunked=True,
        icon=None,
        channels=channels,
        text_channels=text,
        voice_channels=voice,
        stage_channels=[],
        categories=[category],
        afk_channel=None,
        scheduled_events=[],
        unavailable=False,
        premium_subscription_count=0,
        features=[],
        bans=bans,
        get_role=lambda r: next((x for x in roles if x.id == r), None),
        get_member=lambda u: next((x for x in [*people, me] if x.id == u), None),
        get_channel=lambda c: next((x for x in channels if x.id == c), None),
        get_channel_or_thread=lambda c: next((x for x in channels if x.id == c), None),
        ban=AsyncMock(),
        unban=AsyncMock(),
        kick=AsyncMock(),
    )

    # Üyeyi hazır listeden Discord isteği gibi getirir.
    # Çağıran: server.
    async def fetch(uid):
        return guild.get_member(uid)

    guild.fetch_member = fetch
    for channel in channels:
        channel.guild = guild
    for one in [*people, me]:
        one.guild = guild
    return guild


# Bütün modülleri yüklü test botu verir ve sonunda veritabanını kapatır.
# Çağıran: pytest, adını parametre olarak alan testler, tests.test_live.test_status_counts,
# tests.test_live.test_busy_rooms_first, tests.test_live.test_status_unknown ve 8 yer daha.
# Kullandığı: database.store.Store, core.bot.create_bot, core.bot.Bot.load_modules.
@pytest.fixture
def bot():
    store = Store(":memory:")
    store.setup(1, 9, 4)
    bot = create_bot(store, {1})
    asyncio.run(bot.load_modules())
    yield bot
    store.db.close()


# Her teste değişiklikleri birbirine karışmayan yeni sunucu verir.
# Çağıran: pytest, adını parametre olarak alan testler, tests.test_live.test_status_counts,
# tests.test_live.test_busy_rooms_first, tests.test_live.test_status_unknown ve 8 yer daha.
# Kullandığı: server.
@pytest.fixture
def g():
    return server()


# Panelden çalıştırılan komutun kişisel yanıtının Discord'a gitmediğini, herkese açık yanıtın
# gittiğini sınar.
# Kullandığı: core.panel_actor.plain.
def test_actor_collects_replies(bot, g):
    # Aynı komut yanıtını kişisel ve herkese açık olarak gönderir.
    # Çağıran: test_actor_collects_replies.
    # Kullandığı: core.panel_actor.PanelInteraction.
    async def run():
        i = PanelInteraction(bot, g, OWNER, g.text_channels[0])
        await i.response.defer(ephemeral=True)
        await i.followup.send("<@50> uyarıldı", ephemeral=True)
        assert i.note == "@Ada uyarıldı"
        g.text_channels[0].send.assert_not_awaited()
        await i.followup.send("Herkese")
        g.text_channels[0].send.assert_awaited_once()

    asyncio.run(run())
    assert plain(g, "**Kanal** <#12>") == "Kanal #genel"


# Panel formunun yanlış tür, sınır ve hedefleri reddettiğini sınar.
# Kullandığı: database.store.Denied, services.panel_fields.parse.
@pytest.mark.parametrize(
    ("field", "value"),
    [
        (Field("a", "Sayı", "int", 1, 5, required=True), True),
        (Field("a", "Sayı", "int", 1, 5, required=True), 6),
        (Field("a", "Sayı", "int", 1, 5, required=True), None),
        (Field("a", "Durum", "bool"), 1),
        (Field("a", "Metin", "text", 2, 4), "x"),
        (Field("a", "Metin", "text", 1, 4, required=True), "  "),
        (Field("a", "Kanal", "channel"), "20"),
        (Field("a", "Ses", "voice"), "12"),
        (Field("a", "Rol", "role"), "1"),
        (Field("a", "Rol", "role"), 9),
        (Field("a", "Kanallar", "chats"), ["30"]),
        (Field("a", "Seçim", "choice", options=(("x", "X"),)), "y"),
    ],
)
def test_fields_reject(g, field, value):
    with pytest.raises(Denied):
        parse(g, field, value)


# Üye aramasının ad, kimlik ve durum süzgeçlerini doğrular.
def test_member_search(bot, g):
    # Verilen aramada bulunan üyelerin adlarını döndürür.
    # Çağıran: test_member_search.run.
    # Kullandığı: services.member_panel.search.
    async def names(**data):
        return [r["name"] for r in (await member_panel.search(bot, g, data))["rows"]]

    # Bütün arama süzgeçlerini sırayla dener.
    # Çağıran: test_member_search.
    # Kullandığı: test_member_search.names, database.store.Denied.
    async def run():
        assert await names(q="ada") == ["Ada"]
        assert await names(q="51") == ["Misafir"]
        assert await names(filter="guest") == ["Misafir"]
        assert await names(filter="voice") == ["Ada"]
        assert set(await names(filter="staff")) == {"Kurucu", "Deniz"}
        assert await names(filter="banned") == ["yasakli"]
        with pytest.raises(Denied):
            await names(filter="x")

    asyncio.run(run())


# Üye kartının işlemlerden sonra güncellendiğini ve korunan üyeye ceza verilmediğini sınar.
def test_member_card_and_acts(bot, g):
    # Panelden seçilen üyeye tek işlem uygular.
    # Çağıran: test_member_card_and_acts.run.
    # Kullandığı: services.member_panel.act.
    async def act(op, uid=MEMBER, **data):
        return await member_panel.act(bot, g, OWNER, {"op": op, "member": str(uid), **data})

    # Uyarı, puan, para, ad ve geçersiz işlemleri sırayla dener.
    # Çağıran: test_member_card_and_acts.
    # Kullandığı: test_member_card_and_acts.act, services.member_panel.card, database.store.Denied.
    async def run():
        ada = g.get_member(MEMBER)
        ada.send = AsyncMock()
        await act("warn", reason="Spam <@11>")
        await act("coins", amount=500, reason="Ödül")
        await act("xp", amount=100)
        await act("invites", amount=3)
        card = await member_panel.card(bot, g, MEMBER)
        json.dumps(card)
        assert card["warnings"] == 1 and card["cases"][0]["revoke"]
        assert card["wallet"] == 500 and card["xp"] == 100 and card["invites"][2] == 3
        assert card["manageable"] and card["registered"] and not card["staff"]
        assert [r["name"] for r in card["roles"] if r["removable"]] == ["Oyuncu"]
        await act("revoke", case=card["cases"][0]["id"])
        assert (await member_panel.card(bot, g, MEMBER))["warnings"] == 0
        await act("nick", name="Yeni")
        ada.edit.assert_awaited()
        for op, data in (
            ("coins", {"amount": -9999, "reason": "x"}),
            ("coins", {"amount": True, "reason": "x"}),
            ("warn", {"reason": ""}),
            ("timeout", {"minutes": 0, "reason": "x"}),
            ("roleAdd", {"role": "9", "minutes": None}),
            ("silinmez", {}),
        ):
            with pytest.raises(Denied):
                await act(op, **data)
        # Kurucuya ve ayrılmış üyeye ceza uygulanamaz.
        for uid in (OWNER, 999):
            with pytest.raises(Denied):
                await act("ban", uid, reason="x")
        g.ban.assert_not_awaited()

    asyncio.run(run())


# Kurulum ekranından adı verilen ayar grubunu bulur.
# Çağıran: test_setup_round_trip.run, test_setup_saves.values, test_setup_saves.run,
# tests.test_panel_home.setup_values ve 1 yer daha.
def group_of(view, key):
    return next(x for x in view["groups"] if x["id"] == key)


# Panelde değiştirilmeden kaydedilen ayarların aynen kaldığını sınar.
def test_setup_round_trip(bot, g):
    """Okunan değerler değişmeden kaydedilebilmeli. Kaydetmek ayarı bozmamalı."""

    # Her ayar grubunu okuyup aynı değerlerle geri kaydeder.
    # Çağıran: test_setup_round_trip.
    # Kullandığı: group_of, services.setup_panel.overview, services.setup_panel.update.
    async def run():
        with patch("services.setup_panel.audit_event", AsyncMock()):
            for key in setup_panel.GROUPS:
                before = group_of(setup_panel.overview(bot, g), key)
                if not before["fields"] or key == "registration":
                    continue
                data = {"group": key, "op": "save", "values": before["values"]}
                await setup_panel.update(bot, g, OWNER, data)
                after = group_of(setup_panel.overview(bot, g), key)
                assert after["values"] == before["values"], key

    asyncio.run(run())


# Panel ayarlarının doğru kayda yazıldığını ve hatalı işlemin eskisini bozmadığını sınar.
def test_setup_saves(bot, g):
    # Verilen ayar grubuna kurucu adına işlem gönderir.
    # Çağıran: test_setup_saves.run.
    # Kullandığı: services.setup_panel.update.
    async def send(group, op="save", **data):
        return await setup_panel.update(bot, g, OWNER, {"group": group, "op": op, **data})

    # Güncel ayarları okuyup yalnızca verilen alanları değiştirir.
    # Çağıran: test_setup_saves.run.
    # Kullandığı: group_of, services.setup_panel.overview.
    def values(key, **changes):
        return group_of(setup_panel.overview(bot, g), key)["values"] | changes

    # Log, güvenlik, seviye, destek ve komut ayarlarını sırayla kaydeder.
    # Çağıran: test_setup_saves.
    # Kullandığı: test_setup_saves.send, test_setup_saves.values, database.store.Denied, group_of,
    # services.setup_panel.overview ve 1 yer daha.
    async def run():
        get = lambda key: bot.store.get(1, key)
        await send("log", values=values("log", log="13", hour="9", digest="Haftalık"))
        assert get("log") == "13" and get("log_hour") == "9" and get("owner_digest") == "Haftalık"
        # Herkese açık kanal reddedilir ve eski ayar korunur.
        with pytest.raises(Denied):
            await send("log", values=values("log", log="12"))
        # Kanal kapatılınca rapor hedefsiz kalır. Kayıt yarım uygulanmamalı.
        with pytest.raises(Denied):
            await send("log", values=values("log", log=""))
        assert get("log") == "13"
        await send("guard", values=values("guard", caps=70, links=True, filter_exempt="5"))
        assert (get("caps"), get("links"), get("filter_exempt")) == ("70", "1", "5")
        await send("guard", values=values("guard", filter_exempt="", **{"limit:ban": 4}))
        assert get("filter_exempt") == "0" and get("limit:ban") == "4"
        await send("xp", values=values("xp", xp=15, off=["12"]))
        assert get("message_xp") == "15" and get("rank_off:12") == "1"
        await send("xp", values=values("xp", off=[]))
        assert get("rank_off:12") is None
        await send("birthday", values=values("birthday", channel="12"))
        assert json.loads(get("celebrate"))[0] == 12
        await send("support", values=values("support", claim=30, **{"on:ses": False}))
        assert get("claim_minutes") == "30" and get("ticket_off:ses") == "1"
        reward = {"role": "5", "measure": "seviye", "amount": 10}
        await send("xp", "add", name="rewards", values=reward)
        rows = group_of(setup_panel.overview(bot, g), "xp")["items"][0]["rows"]
        assert rows == [["5", "Oyuncu", "Seviye · 10"]]
        await send("xp", "remove", name="rewards", id="5")
        assert get("reward:5") is None
        await send(
            "policy", "add", name="rules", values={"name": "yasakla", "role": "9", "channel": ""}
        )
        assert get("policy:yasakla")
        await send("policy", "remove", name="rules", id="yasakla")
        for bad in (
            {"group": "yok", "op": "save", "values": {}},
            {"group": [], "op": "save", "values": {}},
            {"group": "xp", "op": "remove", "name": "rewards", "id": "5"},
            {"group": "xp", "op": "run", "name": "yok"},
            {"group": "counter", "op": "save", "values": {}},
            {"group": "xp", "op": "save", "values": None},
        ):
            with pytest.raises(Denied):
                await setup_panel.update(bot, g, OWNER, bad)

    with patch("services.setup_panel.audit_event", AsyncMock()):
        asyncio.run(run())


# Canlı ekran testleri için açık destek talebi ve çekiliş ekler.
# Çağıran: tests.test_live.test_previews_never_send_or_write, test_live_pages.run,
# tests.test_panel_home.test_attention_and_trends, tests.test_reports.test_ticket_buttons.
def seed(bot):
    now = int(time.time())
    with bot.store.db as db:
        db.execute(
            "INSERT INTO tickets(channel,guild,user,category,deadline) VALUES(14,1,50,'Genel destek',?)",
            (now + 9000,),
        )
        db.execute(
            "INSERT INTO giveaways(message,guild,channel,prize,deadline,winners) VALUES(500,1,12,'Oyun',?,1)",
            (now + 3600,),
        )
        db.execute("INSERT INTO entries(message,user) VALUES(500,50)")


# Canlı ekran sayılarının ve yönetim işlemlerinin doğru kayıtlara ulaştığını sınar.
def test_live_pages(bot, g):
    # Canlı sayfaları okuyup kanal, talep ve çekiliş işlemlerini dener.
    # Çağıran: test_live_pages.
    # Kullandığı: seed, services.live_panel.counts, services.live_panel.desk,
    # services.live_panel.entrants, database.store.Denied.
    async def run():
        seed(bot)
        live = live_panel.counts(bot, g)
        assert (live["tickets"], live["waiting"], live["draws"], live["voice"]) == (1, 1, 1, 1)
        for view in live_panel.VIEWS:
            json.dumps(live_panel.desk(bot, g, view))
        assert live_panel.desk(bot, g, "tickets")["data"]["open"][0]["name"] == "Ada"
        assert live_panel.desk(bot, g, "draws")["data"]["active"][0]["joined"] == 1
        assert live_panel.entrants(bot, g, {"id": "500"})[0][1] == "Ada"
        with pytest.raises(Denied):
            live_panel.desk(bot, g, "x")

        # Seçilen canlı sayfada kurucu adına tek işlem yapar.
        # Çağıran: test_live_pages.run.
        # Kullandığı: services.live_panel.act.
        async def act(view, op, **data):
            return await live_panel.act(bot, g, OWNER, {"view": view, "op": op, **data})

        await act("channels", "slow", channel="12", seconds=30)
        g.text_channels[0].edit.assert_awaited()
        form = {"title": "", "body": "Selam @everyone", "card": False}
        await act("channels", "send", channel="12", values=form)
        sent = g.text_channels[0].send.await_args
        assert (
            sent.kwargs["content"] == "Selam @everyone"
            and not sent.kwargs["allowed_mentions"].everyone
        )
        await act("tickets", "claim", channel="14")
        assert live_panel.desk(bot, g, "tickets")["data"]["open"][0]["handler"] == "Kurucu"
        for view, op, data in (
            ("tickets", "claim", {"channel": "12"}),
            ("draws", "cancel", {"id": "501"}),
            ("channels", "purge", {"channel": "12", "count": 101}),
            ("applications", "approve", {"id": 1, "rev": "x"}),
            ("x", "y", {}),
        ):
            with pytest.raises(Denied):
                await act(view, op, **data)

    asyncio.run(run())


# Canlı formların yalnızca zorunlu alanlar doldurulduğunda geçerli kaldığını doğrular.
# Kullandığı: services.panel_fields.read.
def test_forms_accept_defaults(g):
    """Yalnızca zorunlu alanları doldurulan formlar geçerli olmalı."""
    for fields in live_panel.FORMS.values():
        values = {}
        for f in fields:
            blank = {"bool": False, "int": None, "choice": f.options and f.options[0][0]}
            values[f.key] = f.default if f.default is not None else blank.get(f.kind, "")
            if f.required and values[f.key] in ("", None):
                values[f.key] = f.low if f.kind == "int" else "a" * max(f.low, 1)
        read(g, fields, values)


# Panel isteklerinin yetkisini, hatalarını ve oturum süresinin uzamasını sınar.
def test_api(bot, g, monkeypatch):
    # Test sunucusunda yönetici, süresi dolan ve salt okunur oturumları kullanır.
    # Çağıran: test_api.
    # Kullandığı: cogs.dashboard.Dashboard, cogs.dashboard.Dashboard.issue.
    async def run():
        now = [1000]
        monkeypatch.setattr("cogs.dashboard.monotonic", lambda: now[0])
        panel = Dashboard(bot)
        host = {"Host": "127.0.0.1:8765", "Origin": ORIGIN}
        bot.get_guild, bot.is_ready = lambda gid: g, lambda: True
        async with TestClient(TestServer(panel.app())) as client:
            # Verilen oturumla panel API'sine tek istek gönderir.
            # Çağıran: test_api.run.
            async def call(token, action, **data):
                return await client.post(
                    "/api",
                    json={"action": action, **data},
                    headers={**host, "Authorization": "Bearer " + token},
                )

            code = (await (await call(panel.issue(g), "login")).json())["session"]
            for action, data in (
                ("live", {}),
                ("members", {"q": "", "filter": "all"}),
                ("member", {"id": "50"}),
                ("setup", {}),
                ("desk", {"view": "channels"}),
            ):
                assert (await call(code, action, **data)).status == 200, action
            done = await call(code, "memberAct", op="xp", member="50", amount=5)
            assert done.status == 200 and "live" in await done.json()
            bad = await call(code, "memberAct", op="xp", member="50", amount="5")
            assert bad.status == 400 and (await bad.json())["problem"]
            assert (await call(code, "setupSave", group="xp", op="x")).status == 400

            # Etkin kullanım oturumu uzatır. Arka plandaki istek uzatmaz.
            now[0] += 800
            assert (await call(code, "live")).status == 200
            assert (await call(code, "setup", quiet=True)).status == 200
            now[0] += 101
            assert (await call(code, "live")).status == 401
            code = (await (await call(panel.issue(g), "login")).json())["session"]
            for _ in range(8 * 3600 // 800 - 1):
                now[0] += 800
                assert (await call(code, "setup")).status == 200
            now[0] += 800
            assert (await call(code, "setup")).status == 401
            assert not panel.births

            # Panel kalan süreyi sunucudan öğrenir. Arka plan isteği süreyi bildirir ama uzatmaz.
            code = (await (await call(panel.issue(g), "login")).json())["session"]
            now[0] += 800
            assert (await call(code, "live")).headers["X-Session-Left"] == "100"
            assert (await call(code, "renew")).headers["X-Session-Left"] == "900"
            assert (await call(code, "bilinmeyen")).headers["X-Session-Left"] == "900"
            panel.births[code] = now[0] - 8 * 3600 + 60
            capped = await call(code, "renew")
            assert capped.headers["X-Session-Left"] == capped.headers["X-Session-Limit"] == "60"
            assert "X-Session-Left" not in (await call(code, "logout")).headers
            assert (await call(code, "renew")).status == 401

            # Salt okunur ziyaretçi yönetim isteklerinin hiçbirini kullanamaz.
            panel.secret = "x"
            bot.store.put(1, "reader", "1")
            panel.sessions["okur"] = (1, OWNER, STAFF, now[0] + 900)
            assert (await call("okur", "renew")).status == 200
            assert (await call("okur", "desk", view="tickets")).status == 403
            for action in MANAGE:
                assert (await call("okur", action)).status == 403

    asyncio.run(run())


# Panelin bütün betiklerinde adı geçen alanların sayfada bulunduğunu sınar. Kaldırılan bir alanı
# temizlemeye çalışan reset, çıkışı yarıda bırakıyordu.
def test_every_script_id_exists():
    """Tek tek ve liste hâlinde aranan kimlikleri birlikte denetle."""
    root = Path("services/panel")
    ids = set(re.findall(r'\bid="([^"]+)"', (root / "index.html").read_text(encoding="utf8")))
    drawn = {"statMetric", "statSearch", "statLeaders", "pulseMetric"}
    for path in root.glob("*.js"):
        script = path.read_text(encoding="utf8")
        used = set(re.findall(r'\bel\("([^"]+)"\)', script))
        for names in re.findall(r"for ?\(const id of \[([^\]]*)\]\) ?el\(id\)", script):
            used |= set(re.findall(r'"([^"]+)"', names))
        assert used <= ids | drawn, (path.name, used - ids - drawn)


# JavaScript'in aradığı alanların HTML içinde bulunduğunu ve güvensiz HTML yazımı olmadığını
# denetler.
def test_manage_ids():
    """Yönetim ekranının kullandığı her alan sayfada bulunmalı."""
    root = Path("services/panel")
    html = (root / "index.html").read_text(encoding="utf8")
    script = "".join(
        (root / f).read_text(encoding="utf8")
        for f in ("manage.js", "stats.js", "live.js", "staff.js")
    )
    ids = set(re.findall(r'\bid="([^"]+)"', html))
    # Sıralama alanlarını stats.js çizer.
    drawn = {"statMetric", "statSearch", "statLeaders"}
    assert set(re.findall(r'\bel\("([^"]+)"\)', script)) <= ids | drawn
    assert "innerHTML" not in script
    pages = re.search(r"managePages=(\[.*?\])", script)[1]
    assert set(json.loads(pages)) <= ids
