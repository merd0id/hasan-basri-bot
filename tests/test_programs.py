"""Takviye ve vakit programları ile üye profili istatistikleri."""

import asyncio
import json
from collections import defaultdict
from datetime import datetime, timedelta
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, MagicMock, patch

import discord
import pytest
from PIL import Image, ImageColor

from cogs.automation import Automation
from cogs.community import reject_palette_role
from cogs.registration import Registration
from database import programs as ledger
from database.registration import Applications
from database.store import Denied, Store
from services import member_facts, progress_rooms, role_links, role_order, setup_panel, vakit, vip
from services.canvas import BOOST
from services.cards import profile_card
from services.ranking import LOCAL, Ranking, today
from services.social_cards import rank_card

OWNER, ADA, DENIZ, CAN = 1, 5, 6, 7
STAFF, MEMBER, BOT = 20, 21, 22


# Sırası ve rengi değişebilen sahte roldür.
# Kullanan: guild.
class Role:
    def __init__(self, g, rid, name, position, **fields):
        self.g, self.id, self.name, self.position = g, rid, name, position
        self.permissions = fields.get("permissions") or discord.Permissions.none()
        self.colour = fields.get("colour") or discord.Colour(0)
        self.secondary_colour = fields.get("secondary_color")
        self.hoist, self.managed = fields.get("hoist", False), False
        self.mention = f"<@&{rid}>"

    async def edit(self, **fields):
        for key in ("name", "colour", "position"):
            setattr(self, key, fields.get(key, getattr(self, key)))

    async def delete(self, reason):
        self.g.roles.remove(self)
        for m in self.g.members:
            m.roles = [r for r in m.roles if r is not self]

    def is_default(self):
        return self.position == 0

    def __lt__(self, other):
        return (self.position, -self.id) < (other.position, -other.id)

    def __gt__(self, other):
        return other < self

    def __ge__(self, other):
        return not self < other


# Rolleri gerçekten alıp bırakabilen sahte üyedir.
# Çağıran: world.
def person(g, uid, months=None, roles=()):
    m = Obj(id=uid, bot=False, guild=g, roles=list(roles), mention=f"<@{uid}>", nick=None)
    m.name = m.display_name = m.global_name = f"Üye{uid}"
    m.premium_since = m.joined_at = None
    m.joined_at = discord.utils.utcnow() - timedelta(days=40)
    if months is not None:
        m.premium_since = discord.utils.utcnow() - timedelta(days=30 * months + 1)
    m.display_avatar = Obj(url="https://cdn.discordapp.com/x.png")
    m.get_role = lambda rid: next((r for r in m.roles if r.id == rid), None)

    async def add(*new, reason=None):
        m.roles += new

    async def remove(*old, reason=None):
        m.roles = [r for r in m.roles if r not in old]

    m.add_roles, m.remove_roles = add, remove
    return m


# Üç kayıtlı üyesi, duyuru kanalı ve gerçek veritabanı olan küçük bir sunucu kurar.
@pytest.fixture
def world():
    store = Store(":memory:")
    store.setup(1, STAFF, MEMBER)
    Applications(store)
    g = Obj(id=1, owner_id=OWNER, features=[], channels=[], chunked=True, members=[])
    g.premium_subscription_count = 3
    g.roles = [
        Role(g, 1, "@everyone", 0),
        Role(g, MEMBER, "Üye", 5),
        Role(g, STAFF, "Moderatör", 8, permissions=discord.Permissions(kick_members=True)),
        Role(g, BOT, "Bot", 50, permissions=discord.Permissions.all()),
    ]
    g.default_role = g.roles[0]
    g.get_role = lambda rid: next((r for r in g.roles if r.id == rid), None)
    g.get_member = lambda uid: next((m for m in g.members if m.id == uid), None)
    g.me = Obj(id=99, top_role=g.get_role(BOT), guild_permissions=discord.Permissions.all())
    made = iter(range(100, 200))

    async def create_role(name, permissions, reason, **fields):
        role = Role(g, next(made), name, 1, permissions=permissions, **fields)
        g.roles.append(role)
        return role

    async def fetch_member(uid):
        return g.get_member(uid)

    g.create_role, g.fetch_member = create_role, fetch_member
    member = g.get_role(MEMBER)
    g.members = [person(g, ADA, 7, [member]), person(g, DENIZ, None, [member]), person(g, CAN, 0)]
    room = MagicMock(spec=discord.TextChannel)
    room.id, room.send = 30, AsyncMock(return_value=Obj(id=700))
    room.permissions_for = lambda who: discord.Permissions.all()
    room.get_partial_message.return_value = Obj(edit=AsyncMock(), delete=AsyncMock())
    g.get_channel = lambda cid: room if cid == 30 else None
    bot = MagicMock(store=store, allowed={1}, room=room)
    bot.intents.members = True
    cogs = {
        "Ranks": Obj(data=Ranking(store)),
        "Registration": Obj(registry=Obj(locks=defaultdict(asyncio.Lock)), bot=bot),
    }
    bot.get_cog = cogs.get
    cogs["Automation"] = Automation(bot)
    yield bot, g, store
    store.db.close()


# Programı açık kaydeder.
def boost(bot, g, **changes):
    asyncio.run(vip.configure(bot, g, vip.DEFAULTS | {"active": True, "channel": 30} | changes))


# Cüzdandaki parayı okur.
def coins(store, uid):
    row = store.db.execute("SELECT balance FROM wallet WHERE user=?", (uid,)).fetchone()
    return row[0] if row else 0


# Yüzdelik bonusun mesajda ve sesteki küçük parçalarda kaybolmadığını sınar.
def test_bonus_xp():
    store = Store(":memory:")
    ranking = Ranking(store)
    now = int(datetime(2026, 5, 5, 12, tzinfo=LOCAL).timestamp())
    assert ranking.message(1, ADA, 9, now, rate=25)
    assert ranking.message(1, ADA, 10, now + 60, rate=25)
    ranking.rates[1] = {ADA: 20}
    for n in range(46):
        ranking.update_voice(1, {ADA, DENIZ}, now + 20 * n)
    rows = {s.user: s for s in ranking.scores(1, "all")}
    # İki mesaj 20 XP üzerinden 5, 900 saniye ses 30 XP üzerinden 6 bonus verir.
    assert (rows[ADA].seconds, rows[ADA].bonus) == (900, 11)
    assert rows[DENIZ].bonus == 0
    store.db.close()


# Kademenin süreye göre seçildiğini, yalnızca onaylı takviyecinin rol ve hediye aldığını sınar.
def test_boost_sweep(world):
    bot, g, store = world
    ada = g.get_member(ADA)
    assert vip.tier(ada) == "elit" and vip.tier(g.get_member(DENIZ)) is None
    asyncio.run(vip.sweep(bot, g))
    assert len(g.roles) == 4 and coins(store, ADA) == 0, "Program kapalıyken hiçbir şey değişmez."
    boost(bot, g)
    roles = [g.get_role(int(store.get(1, "vip_role:" + key))) for key in vip.TIERS]
    assert all(r.hoist and not r.permissions.value for r in roles)
    asyncio.run(vip.sweep(bot, g))
    asyncio.run(vip.sweep(bot, g))
    assert roles[2] in ada.roles and coins(store, ADA) == 500
    assert coins(store, CAN) == 0, "Kaydı onaylanmayan takviyeci beklemede kalır."
    assert vip.rate(store, 1, ada) == 20 and vip.badge(store, 1, ada) == "TAKVİYE · 7 AY"
    with pytest.raises(Denied):
        reject_palette_role(store, 1, roles[0].id)
    assert roles[0].id in role_links.busy(store, g), "Kademe rolü statüye bağlanamaz."
    ada.premium_since = None
    asyncio.run(vip.sweep(bot, g))
    assert roles[2] not in ada.roles and vip.rate(store, 1, ada) == 0
    boost(bot, g, active=False)
    assert len([r for r in g.roles if "Takviyeci" in r.name]) == 4


# Teşekkürün ayda bir kez gittiğini ve takviye olayının iki yönünü sınar.
def test_boost_events(world):
    bot, g, store = world
    boost(bot, g)
    ada = g.get_member(ADA)
    cog = bot.get_cog("Registration")
    update = Registration.on_member_update
    before = Obj(roles=ada.roles, premium_since=None)
    asyncio.run(update(cog, before, ada))
    asyncio.run(update(cog, before, ada))
    assert bot.room.send.await_count == 1 and coins(store, ADA) == 500
    role, _ = asyncio.run(vip.set_own(bot, g, ADA, "Gece Kuşu", "#112233"))
    before, ada.premium_since = Obj(roles=ada.roles, premium_since=ada.premium_since), None
    asyncio.run(update(cog, before, ada))
    assert role not in g.roles and not store.get(1, f"vip_own:{ADA}")


# Kişisel rolün kurulmasını, düzenlenmesini ve ayrılan üyede silinmesini sınar.
def test_own_role(world):
    bot, g, _ = world
    with pytest.raises(Denied):
        asyncio.run(vip.set_own(bot, g, ADA, "Gece", "#112233"))
    boost(bot, g)
    with pytest.raises(Denied):
        asyncio.run(vip.set_own(bot, g, DENIZ, "Gece", "#112233"))
    with pytest.raises(Denied):
        asyncio.run(vip.set_own(bot, g, ADA, "Gece", "#112233", icon="🎉"))
    role, blocker = asyncio.run(vip.set_own(bot, g, ADA, "Gece", "#112233"))
    assert role in g.get_member(ADA).roles and blocker is None
    again, _ = asyncio.run(vip.set_own(bot, g, ADA, "Gündüz", "#445566"))
    assert again is role and role.name == "Gündüz" and role.colour.value == 0x445566
    _, rest, groups, _ = role_order.plan(bot, g)
    assert role in groups[0] and rest.index(role) > rest.index(g.get_role(MEMBER))
    assert len(groups[4]) == 4
    g.chunked, ada = False, g.get_member(ADA)
    g.members.remove(ada)
    asyncio.run(vip.clean(bot, g))
    assert role in g.roles, "Üye listesi eksikken ayrıldığı varsayılmaz."
    g.chunked = True
    asyncio.run(vip.clean(bot, g))
    assert role not in g.roles


# Yetkiliyi veya var olan rolü taklit eden adların reddedildiğini sınar.
@pytest.mark.parametrize(
    "name",
    [
        "YÖNETİCİ",
        "Mod",
        "ＡＤＭＩＮ",
        "moderatör",
        "üye",
        "x",
        "<@1>",
        "!!!",
        "Kurucu Ada",
        "a" * 25,
    ],
)
def test_own_names(world, name):
    with pytest.raises(Denied):
        vip.own_name(world[1], name)
    assert vip.own_name(world[1], " Modern   Işık ") == "Modern Işık"


# Vitrinin yalnızca içerik değişince düzenlendiğini ve silinen mesajın bırakıldığını sınar.
def test_showcase(world):
    bot, g, store = world
    with pytest.raises(Denied):
        asyncio.run(vip.publish(bot, g, bot.room))

    async def run():
        await vip.configure(bot, g, vip.DEFAULTS | {"active": True})
        await vip.publish(bot, g, bot.room)
        card = bot.room.send.await_args.kwargs["embed"]
        assert f"<@{ADA}>" in card.fields[2].value and "3/7" in card.fields[0].value
        edit = bot.room.get_partial_message.return_value.edit
        await vip.refresh(bot, g)
        edit.assert_not_awaited()
        g.premium_subscription_count = 7
        await vip.refresh(bot, g)
        edit.assert_awaited_once()
        edit.side_effect = discord.NotFound(Obj(status=404, reason=""), "")
        g.premium_subscription_count = 8
        await vip.refresh(bot, g)
        assert store.get(1, "boost_panel") is None

    asyncio.run(run())


# İlk taramanın sessiz ödeme yaptığını, sonraki basamağın duyurulduğunu ve rolün taşındığını
# sınar.
def test_time_program(world):
    bot, g, store = world
    day = today().isoformat()
    last = (today() - timedelta(days=today().weekday() + 7)).isoformat()
    with store.db:
        store.db.executemany(
            "INSERT INTO rank_daily(guild,user,day,messages,seconds) VALUES(1,?,?,?,?)",
            [(ADA, last, 30, 11 * 3600), (DENIZ, last, 300, 60), (CAN, last, 999, 99 * 3600)],
        )

    async def run():
        await vakit.sweep(bot, g)
        assert len(g.roles) == 4
        await vakit.configure(bot, g, vakit.DEFAULTS | {"active": True, "channel": 30})
        await vakit.sweep(bot, g)
        ada, deniz = g.get_member(ADA), g.get_member(DENIZ)
        assert {r.name for r in ada.roles} == {"Üye", "🥉 Ses Çırağı", "🎙️ Haftanın Sesi"}
        assert {r.name for r in deniz.roles} == {"Üye", "🥉 Sohbet Çırağı", "✍️ Haftanın Kalemi"}
        assert coins(store, ADA) == coins(store, DENIZ) == 350 and not coins(store, CAN)
        assert bot.room.send.await_count == 1, "Yalnızca haftanın yıldızları duyurulur."
        with store.db:
            store.db.execute(
                "INSERT INTO rank_daily(guild,user,day,messages,seconds) VALUES(1,?,?,0,?)",
                (ADA, day, 140 * 3600),
            )
        await vakit.sweep(bot, g)
        await vakit.sweep(bot, g)
        assert bot.room.send.await_count == 2
        assert "🥇 Ses Müdavimi" in bot.room.send.await_args.kwargs["embed"].description
        assert coins(store, ADA) == 350 + 250 + 750
        names = {r.name for r in ada.roles}
        assert "🥇 Ses Müdavimi" in names and "🥉 Ses Çırağı" not in names
        store.put(1, "module:rank", "0")
        await vakit.sweep(bot, g)
        assert [r.name for r in ada.roles] == ["Üye"]

    asyncio.run(run())


# Basamakların artması gerektiğini ve /vakit kartının okunabildiğini sınar.
def test_time_card(world):
    bot, g, store = world
    with pytest.raises(Denied):
        asyncio.run(vakit.configure(bot, g, vakit.DEFAULTS | {"voice": [10, 10, 20, 30]}))
    ranking = bot.get_cog("Ranks").data
    i = Obj(client=bot, guild=g, guild_id=1, user=g.get_member(ADA), extras={})
    text = str(vakit.status_card(i, ranking, i.user).to_dict())
    assert "Sıradaki" not in text and "Henüz kayıt yok." in text
    store.put(1, "time_program", json.dumps({"active": True}))
    assert "Sıradaki 🥉 Ses Çırağı · 10 saat" in str(
        vakit.status_card(i, ranking, i.user).to_dict()
    )


# Aynı hediyenin ve basamağın ikinci kez ödenmediğini sınar.
def test_paid_once(world):
    store = world[2]
    assert [ledger.gift(store.db, 1, ADA, "2026-05", "gift", 5) for _ in range(2)] == [True, False]
    assert [ledger.claim(store.db, 1, ADA, "voice", 0, 7) for _ in range(2)] == [True, False]
    assert coins(store, ADA) == 12


# Yaşın yıl geçtikçe arttığını, eski adın okunduğunu ve silinen bilginin geri gelmediğini sınar.
def test_facts(world):
    bot, g, store = world
    db = store.db
    old = int(datetime(today().year - 2, 1, 1, tzinfo=LOCAL).timestamp())
    with db:
        db.execute(
            "INSERT INTO applications(id,guild,user,state,resolved) VALUES(1,1,?,'approved',?)",
            (DENIZ, old),
        )
        db.execute(
            "INSERT INTO application_archive(application_id,guild,nickname) VALUES(1,1,'∮ Deniz 19')"
        )
    request = Obj(gender="Kadın", age=24, games="Rust, CS2")
    member_facts.remember(db, 1, ADA, request)
    with db:
        db.execute("UPDATE member_facts SET updated=?", (old,))
    with db:
        db.execute(
            "INSERT INTO rank_daily(guild,user,day,messages,seconds) VALUES(1,?,?,8,3600)",
            (ADA, today().isoformat()),
        )
    report = member_facts.report(bot, g)
    assert report["total"] == 2 and report["gender"] == [1, 0, 0, 1]
    assert (report["age"]["low"], report["age"]["high"]) == (21, 26)
    bands = {row[0]: row[1:] for row in report["bands"]}
    assert bands["25–29"] == [1, 0, 0, 0] and bands["21–24"] == [0, 0, 0, 1]
    assert [row[0] for row in report["games"]] == ["CS2", "Rust"]
    assert report["habits"]["gender"] == [["Kadın", 1, 3600, 8]]
    assert dict(map(tuple, report["tenure"]))["1–3 ay"] == 2
    assert report["boost"]["people"] == 1
    assert "Üye5" not in json.dumps(report, ensure_ascii=False)
    member_facts.drop_game(db, 1, ADA, "Rust")
    assert member_facts.read(db, 1, ADA)["games"] == "CS2"
    member_facts.clear(db, 1, ADA)
    member_facts.clear(db, 1, DENIZ)
    assert member_facts.report(bot, g)["age"] is None
    g.members = [g.get_member(DENIZ)]
    member_facts.tidy(bot, g)
    assert member_facts.read(db, 1, ADA) is None and member_facts.read(db, 1, DENIZ)


# Formun mevcut bilgiyle açıldığını ve boş alanı sildiğini sınar.
def test_facts_form(world):
    bot, _, store = world
    member_facts.save(store.db, 1, ADA, gender="Erkek", age=30, games="Rust")

    async def run():
        form = member_facts.FactsForm(store.db, 1, ADA)
        assert form.age.default == "30"
        assert [o.label for o in form.games.options if o.default] == ["Rust"]
        i = Obj(client=bot, guild_id=1, user=Obj(id=ADA))
        form.age._value, form.gender._values, form.games._values = "", ["Diğer"], ["CS2"]
        with patch("core.ui.reply", AsyncMock()):
            await form.on_submit(i)
            form.age._value = "500"
            with pytest.raises(Denied):
                await form.on_submit(i)

    asyncio.run(run())
    row = member_facts.read(store.db, 1, ADA)
    assert (row["gender"], row["age"], row["games"]) == ("Diğer", None, "CS2")


# Kurulum alanlarının programı aynı değerlerle açtığını sınar.
def test_setup_groups(world):
    bot, g, store = world
    for name, key in (("boost", "boost_program"), ("time", "time_program")):
        group, c = setup_panel.GROUPS[name], setup_panel.Context(bot, g, OWNER)
        values = group.values(c) | {"active": True}
        assert set(values) == {f.key for f in group.fields}
        parsed = setup_panel.read(g, group.fields, values)
        asyncio.run(group.save(c, parsed))
        assert group.values(c) == values and json.loads(store.get(1, key))["active"]


# Takviye kartında çerçeveyi, biten takviyede temanın geri alınmasını sınar.
def test_cards(world):
    bot, g, store = world
    for make in (
        lambda b: rank_card("Ada", 250, "#1", boost=b),
        lambda b: profile_card("Ada", 250, 1, [], None, None, boost=b),
    ):
        with Image.open(make("TAKVİYE · 7 AY")) as lit, Image.open(make(None)) as plain:
            shades = [im.convert("RGB").getpixel((300, 18)) for im in (lit, plain)]
            far = [sum(map(abs, map(int.__sub__, ImageColor.getrgb(BOOST), p))) for p in shades]
            assert far[0] < 20 < far[1]
    rank_card("W" * 32, 10**12, "#123456", boost="TAKVİYE · 120 AY")
    store.put(1, f"theme:{ADA}", "takviye")
    assert vip.theme(store, 1, g.get_member(ADA)) is None
    boost(bot, g)
    assert vip.theme(store, 1, g.get_member(ADA)) == "takviye"


# Kanal kurulumunun eksikleri açtığını, duyurulara bağladığını ve tekrarında çoğaltmadığını sınar.
def test_progress_rooms(world):
    bot, g, store = world
    rooms, made = {}, iter(range(300, 400))
    g.me = MagicMock(guild_permissions=discord.Permissions.all())
    g.get_channel = lambda cid: rooms.get(cid)

    def add(name, category=None, **fields):
        room = Obj(id=next(made), name=name, category_id=category and category.id, **fields)
        room.channels = []

        async def edit(category, sync_permissions, reason):
            assert not sync_permissions
            room.category_id = category.id

        room.edit = edit
        rooms[room.id] = room
        return room

    g.create_text_channel = AsyncMock(side_effect=add)
    g.create_category = AsyncMock(side_effect=add)
    old, chosen = add("genel-seviye"), add("Topluluk")
    store.put(1, "level_channel", old.id)
    store.put(1, "time_program", json.dumps({"star": 77}))
    run = setup_panel.GROUPS["time"].actions["channels"].run
    c = setup_panel.Context(bot, g, OWNER)

    def build(category, move=False):
        return asyncio.run(run(c, {"category": category, "move": move}))

    # Yarıda kalan kurulum açılan kanalı unutmaz.
    fail = discord.HTTPException(Obj(status=500, reason=""), "")
    first = add("⏳・vakit", chosen)
    g.create_text_channel.side_effect = [first, fail]
    with pytest.raises(discord.HTTPException):
        build(chosen)
    settings = vakit.program(store, 1)
    assert settings["channel"] == first.id and settings["star"] == 77 and not settings["active"]
    g.create_text_channel.side_effect = add
    assert "Açılan: 🤖・komutlar" in build(chosen)
    made_rules = g.create_text_channel.await_args.kwargs["overwrites"]
    assert made_rules[g.default_role].view_channel is False
    assert made_rules[g.get_role(MEMBER)].send_messages is True
    assert (
        progress_rooms.rules(g, g.get_role(MEMBER), False)[g.get_role(MEMBER)].send_messages
        is False
    )
    count = len(rooms)
    assert build(chosen).startswith("Yerinde kalan: genel-seviye") and len(rooms) == count
    assert old.category_id is None
    assert "Taşınan: genel-seviye" in build(chosen, True) and old.category_id == chosen.id
    assert int(store.get(1, "level_channel")) == old.id
    # Kategori seçilmezse yenisi bir kez açılır.
    store.put(1, "level_channel", None)
    store.put(1, "progress_commands", None)
    build(None)
    store.put(1, "level_channel", None)
    build(None)
    g.create_category.assert_awaited_once()
    # Dolu kategori ve eksik Üye rolü baştan reddedilir.
    store.put(1, "level_channel", None)
    chosen.channels = [None] * 50
    with pytest.raises(Denied):
        build(chosen)
    g.roles.remove(g.get_role(MEMBER))
    with pytest.raises(Denied):
        build(None)
