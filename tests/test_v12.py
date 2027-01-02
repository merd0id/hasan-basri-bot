"""12.0.0 sürümünde genişletilen koruma, görev, market, turnuva, destek ve ekip akışları."""

import asyncio
import json
import time
from datetime import timedelta
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, Mock, patch

import discord
import pytest

from cogs import lobby
from cogs.events import Events, Rating, span
from core.bot import create_bot
from database.community import prices
from database.release import credit
from database.store import Denied, Store
from services import containment, quests, shop, systems_panel, warnings
from services import tournament as cups
from services.ranking import today


# Bütün modülleri yüklü test botu verir ve sonunda veritabanını kapatır.
# Çağıran: pytest, adını parametre olarak alan testler.
# Kullandığı: database.store.Store, core.bot.create_bot, core.bot.Bot.load_modules.
@pytest.fixture
def bot():
    store = Store(":memory:")
    store.setup(1, 9, 4)
    bot = create_bot(store, {1})
    asyncio.run(bot.load_modules())
    yield bot
    store.db.close()


# Discord izin hatası üretir.
# Çağıran: test_shop_role_refund_and_extend.run,
# test_transcript_failure_does_not_block_close.run.history.
def http(status=403):
    return discord.Forbidden(Obj(status=status, reason="x"), "x")


# Koruma testleri için sıralanabilen ve izinleri değiştirilebilen sahte roldür.
# Kullanan: server, test_contain_and_restore.run, test_rebuild_remaps_settings.run,
# test_rebuilt_channel_stays_private.run ve 3 yer daha.
class Role:
    """Sıralaması karşılaştırılabilen rol."""

    # Rolün sırasını, izinlerini ve bot tarafından yönetilip yönetilmediğini ayarlar.
    def __init__(self, rid, position, perms=0, managed=False, bot=False):
        self.id, self.position, self.managed, self._bot = rid, position, managed, bot
        self.name, self.mention = f"rol-{rid}", f"<@&{rid}>"
        self.permissions = discord.Permissions(perms)
        self.mentionable = True
        self.edit = AsyncMock()
        self.colour = discord.Colour(0)
        self.hoist = False
        self.members = []

    # Rolün daha aşağıda olup olmadığını sırasıyla karşılaştırır.
    def __lt__(self, other):
        return self.position < other.position

    # Rolün aynı veya daha yukarıda olduğunu denetler.
    def __ge__(self, other):
        return self.position >= other.position

    # Sırası sıfır olan rolü herkes rolü sayar.
    def is_default(self):
        return self.position == 0

    # Rolün bir bota ait olup olmadığını bildirir.
    def is_bot_managed(self):
        return self._bot


ADMIN = discord.Permissions(administrator=True).value


# Verilen rollerle tek üye ve kurucusu olan sahte sunucu kurar.
# Çağıran: test_contain_and_restore.run, test_contain_skips_owner_and_bot.run,
# test_verdict_only_owner.run, test_rebuild_remaps_settings.run.
# Kullandığı: Role.
def server(roles, member_roles, uid=50):
    member = Obj(id=uid, roles=member_roles, edit=AsyncMock(), add_roles=AsyncMock())
    owner = Obj(id=10, send=AsyncMock())
    by_id = {r.id: r for r in roles}
    guild = Obj(
        id=1,
        name="Sunucu",
        owner_id=10,
        owner=owner,
        channels=[],
        roles=roles,
        me=Obj(top_role=Role(99, 50), guild_permissions=discord.Permissions.all()),
        fetch_member=AsyncMock(return_value=member),
        get_role=by_id.get,
        get_member=lambda u: member if u == uid else None,
        get_channel=lambda c: None,
        ban=AsyncMock(),
        create_role=AsyncMock(),
    )
    return guild, member, owner


# Koruma


# Saldıran hesabın tehlikeli rollerinin alındığını ve kurucu isteyince geri verildiğini sınar.
def test_contain_and_restore(bot):
    # Saldırıyı durdurur, kurucuya giden kartı inceler ve rolleri geri yükler.
    # Çağıran: test_contain_and_restore.
    # Kullandığı: Role, server, services.containment.contain, services.containment.restore.
    async def run():
        plain, mod, high = Role(4, 1), Role(9, 5), Role(8, 60, ADMIN)
        admin, robot = Role(7, 6, ADMIN), Role(6, 7, ADMIN, managed=True, bot=True)
        guild, member, owner = server(
            [plain, mod, high, admin, robot], [plain, mod, high, admin, robot]
        )
        case = await containment.contain(bot, guild, 50, "3 silme")
        member.edit.assert_awaited_once()
        assert member.edit.await_args.kwargs["roles"] == [plain, high, robot]
        assert robot.edit.await_args.kwargs["permissions"].value == 0
        embed = owner.send.await_args.kwargs["embed"]
        # Botun üstündeki rol alınamadı. Kart başarı bildirmemeli.
        assert "durdurulamadı" in embed.title and "rol-8" in embed.fields[1].value
        ids = [c.custom_id for c in owner.send.await_args.kwargs["view"].children]
        assert ids == [f"hb:contain:{a}:{case}" for a in ("restore", "ban", "rebuild")]

        text = await containment.restore(bot, guild, case)
        assert set(member.add_roles.await_args.args) == {mod, admin}
        assert robot.edit.await_args.kwargs["permissions"].value == ADMIN
        assert "geri aldı" in text

    with patch.object(type(bot), "user", Obj(id=2)):
        asyncio.run(run())


# Korumanın kurucuya ve botun kendisine uygulanmadığını doğrular.
def test_contain_skips_owner_and_bot(bot):
    # Kurucu ve bot kimliğiyle rol almayı dener.
    # Çağıran: test_contain_skips_owner_and_bot.
    # Kullandığı: server, services.containment.contain.
    async def run():
        guild, member, _ = server([], [])
        for uid in (10, 2):
            assert await containment.contain(bot, guild, uid, "x") is None
        guild.fetch_member.assert_not_awaited()
        member.edit.assert_not_awaited()

    with patch.object(type(bot), "user", Obj(id=2)):
        asyncio.run(run())


# Saldırı kararını yalnızca kurucunun ve bir kez verebildiğini sınar.
def test_verdict_only_owner(bot):
    # Aynı yasaklama düğmesini üye ve kurucu olarak kullanır.
    # Çağıran: test_verdict_only_owner.
    # Kullandığı: server, services.containment.Verdict, database.store.Denied.
    async def run():
        guild, _, _ = server([], [])
        with bot.store.db as db:
            db.execute(
                "INSERT INTO containments(id,guild,user,roles,reason,state) VALUES(5,1,50,'[]','x','active')"
            )
        i = Obj(client=bot, user=Obj(id=50), guild=None, followup=AsyncMock())
        with patch.object(type(bot), "get_guild", lambda self, gid: guild):
            item = containment.Verdict("ban", 5)
            with pytest.raises(Denied, match="sunucu sahibi"):
                await item.decide(i)
            i.user.id = 10
            with (
                patch.object(containment, "confirm", AsyncMock(return_value=True)),
                patch.object(containment, "audit_event", AsyncMock()),
            ):
                await item.decide(i)
                guild.ban.assert_awaited_once()
                with pytest.raises(Denied, match="zaten"):
                    await containment.Verdict("restore", 5).decide(i)

    asyncio.run(run())


# Korumanın yalnızca açıkken ve silme sınırı aşılınca rol aldığını sınar.
def test_safety_threshold(bot):
    from cogs.safety import Safety

    # Farklı kişi, işlem ve muafiyetlerle denetim olayları gönderir.
    # Çağıran: test_safety_threshold.
    # Kullandığı: cogs.safety.Safety.
    async def run():
        cog = Safety(bot)
        actor = Obj(id=50, get_role=lambda r: None)
        guild = Obj(id=1, owner_id=10, get_member=lambda u: actor)
        with patch.object(containment, "contain", AsyncMock()) as contain:
            # Verilen sayıda denetim olayını korumaya iletir.
            # Çağıran: test_safety_threshold.run.
            # Kullandığı: cogs.safety.Safety.stop_attack.
            async def act(n, action="channel_delete", uid=50):
                for target in range(n):
                    entry = Obj(guild=guild, user_id=uid, target=Obj(id=target))
                    await cog.stop_attack(entry, action, "kanal")

            await act(5)
            contain.assert_not_awaited()
            bot.store.put(1, "auto_strip", 1)
            await act(5, uid=10)
            await act(5, "overwrite_update")
            await act(5, "role_assignment")
            await act(5, "channel_update")
            await act(2)
            contain.assert_not_awaited()
            await act(1)
            contain.assert_awaited_once()
            bot.store.put(1, "audit_exempt", 77)
            actor.get_role = lambda r: r == 77
            await act(5)
            contain.assert_awaited_once()

    with patch.object(type(bot), "user", Obj(id=2)):
        asyncio.run(run())


# Silinen rol yeniden kurulunca ayarların yeni role bağlandığını sınar.
def test_rebuild_remaps_settings(bot):
    # Kayıtlı silinmiş rolü geri kurar ve ikinci kez denemeyi reddettirir.
    # Çağıran: test_rebuild_remaps_settings.
    # Kullandığı: server, Role, services.containment.blame, services.containment.remember,
    # services.containment.rebuild ve 1 yer daha.
    async def run():
        guild, member, _ = server([], [], uid=60)
        fresh = Role(700, 1)
        guild.create_role.return_value = fresh
        guild.me.guild_permissions = discord.Permissions(kick_members=True)
        perms = discord.Permissions(kick_members=True, ban_members=True).value
        data = {
            "permissions": perms,
            "color": 5,
            "hoist": True,
            "mentionable": False,
            "position": 3,
            "managed": False,
            "members": [60, 50],
            "channels": {},
        }
        db = bot.store.db
        containment.blame(db, 1, 9, 50)
        containment.remember(db, 1, (9, "role", "Mod", data))
        bot.store.put(1, "audit_exempt", 9)
        with db:
            db.execute(
                "INSERT INTO containments(guild,user,roles,reason,state) VALUES(1,50,'[[9, null]]','x','active')"
            )
        text = await containment.rebuild(bot, guild, 50)
        assert text.startswith("1 kanal veya rol")
        made = guild.create_role.await_args.kwargs
        assert made["permissions"].value == discord.Permissions(kick_members=True).value
        member.add_roles.assert_awaited_once()
        assert bot.store.roles(1)[0] == 700 and bot.store.get(1, "audit_exempt") == "700"
        assert json.loads(db.execute("SELECT roles FROM containments").fetchone()[0])[0][0] == 700
        with pytest.raises(Denied):
            await containment.rebuild(bot, guild, 50)

    asyncio.run(run())


# Eski rolü bulunamayan gizli kanalın herkese açılmadığını sınar.
def test_rebuilt_channel_stays_private(bot):
    # Kaybolan rol engeli bulunan kanalı yeniden kurar.
    # Çağıran: test_rebuilt_channel_stays_private.
    # Kullandığı: Role, services.containment.create_channel.
    async def run():
        default = Role(1, 0)
        guild = Obj(
            default_role=default,
            me=Role(2, 9),
            get_role=lambda r: default if r == 1 else None,
            get_member=lambda u: None,
            get_channel=lambda c: None,
            create_text_channel=AsyncMock(),
            create_category=None,
            create_voice_channel=None,
            create_stage_channel=None,
            create_forum=None,
        )
        hide = discord.Permissions(view_channel=True).value
        # Silinmiş bir role ait engel bilinmiyorsa kanal herkese açılmamalı.
        data = {
            "type": "text",
            "position": 1,
            "category": None,
            "overwrites": [[1, True, 0, 0], [55, True, 0, hide]],
        }
        await containment.create_channel(guild, "özel", data, {}, 50)
        rules = guild.create_text_channel.await_args.kwargs["overwrites"]
        assert rules[default].view_channel is False

    asyncio.run(run())


# Baskında yalnızca yeni açılmış üye hesaplarının susturulduğunu sınar.
def test_raid_restricts_only_young(bot):
    # Baskın öncesi ve sonrası katılan farklı hesapları işler.
    # Çağıran: test_raid_restricts_only_young.
    # Kullandığı: services.containment.arrived, services.containment.restrict,
    # services.containment.raid.
    async def run():
        guild = Obj(id=1)
        now = discord.utils.utcnow()

        # Hesap yaşı ve bot olup olmadığı belirli sahte üye üretir.
        # Çağıran: test_raid_restricts_only_young.run.
        def member(uid, days, robot=False):
            return Obj(
                id=uid,
                bot=robot,
                guild=guild,
                created_at=now - timedelta(days=days),
                timeout=AsyncMock(),
            )

        young, old, robot, late = member(5, 1), member(6, 90), member(7, 1, True), member(8, 2)
        bot.store.put(1, "raid_timeout", 30)
        with patch.object(containment, "audit_event", AsyncMock()):
            for m in (young, old, robot):
                containment.arrived(bot, m)
            await containment.restrict(bot, guild)
            young.timeout.assert_not_awaited()
            containment.raid(bot, guild, 30)
            await containment.restrict(bot, guild)
            containment.arrived(bot, late)
            await containment.restrict(bot, guild)
        young.timeout.assert_awaited_once()
        late.timeout.assert_awaited_once()
        old.timeout.assert_not_awaited()
        robot.timeout.assert_not_awaited()

    with patch.object(type(bot), "user", Obj(id=2)):
        asyncio.run(run())


# Görev ve market


# Üyenin test bakiyesini doğrudan ayarlar.
# Çağıran: test_quests_pay_once, test_shop_role_refund_and_extend.run, test_shop_title_and_season,
# cup_with.
def wallet(db, uid, amount):
    with db:
        db.execute("INSERT OR REPLACE INTO wallet(guild,user,balance) VALUES(1,?,?)", (uid, amount))


# Üyenin güncel bakiyesini veritabanından okur.
# Çağıran: test_quests_pay_once, test_shop_role_refund_and_extend.run, test_shop_title_and_season,
# test_third_place_and_prize.
def balance(db, uid):
    return db.execute("SELECT balance FROM wallet WHERE guild=1 AND user=?", (uid,)).fetchone()[0]


# Günlük görevlerin sabit seçildiğini ve ödülün bir kez verildiğini sınar.
# Kullandığı: services.ranking.today, services.quests.pick, wallet, services.quests.settle,
# services.quests.mark ve 2 yer daha.
def test_quests_pay_once(bot):
    db, day = bot.store.db, today()
    kinds = set()
    for uid in range(60):
        plan = quests.pick(1, uid, day)
        assert plan == quests.pick(1, uid, day)
        assert len({k for k, _, _ in plan}) == 3
        assert {"messages", "seconds"} & {k for k, _, _ in plan}
        kinds |= {k for k, _, _ in plan}
        assert not {"messages", "seconds"} & {k for k, _, _ in quests.pick(1, uid, day, False)}
    assert kinds == set(quests.POOL)

    wallet(db, 5, 0)
    plan = [("messages", 10, 10), ("social", 1, 15), ("daily", 1, 5)]
    with patch.object(quests, "pick", return_value=plan):
        assert quests.settle(db, 1, 5)[1] == 0
        quests.mark(db, 1, 5, 900)
        quests.mark(db, 1, 5, 900)
        assert db.execute("SELECT n FROM quest_progress").fetchone() == (1,)
        rows, paid = quests.settle(db, 1, 5)
        assert paid == 15 and rows[1][1] == 1
        with db:
            db.execute(
                "INSERT INTO rank_daily(guild,user,day,messages) VALUES(1,5,?,12)", (str(day),)
            )
            credit(db, 1, 5, 7, "Günlük")
        assert quests.settle(db, 1, 5)[1] == 15 + quests.BONUS
        assert quests.settle(db, 1, 5)[1] == 0
    assert balance(db, 5) == 15 + 7 + 15 + quests.BONUS


# Mağazaya hatalı veya aynı adlı ürün eklenemediğini doğrular.
def test_shop_validation(bot):
    # Geçersiz ve yinelenen ürünleri eklemeyi dener.
    # Çağıran: test_shop_validation.
    # Kullandığı: database.community.prices, services.ranking.today, database.store.Denied,
    # services.shop.add.
    async def run():
        guild = Obj(id=1, get_role=lambda r: None)
        base = {"kind": "title", "price": 10, "stock": None, "sale": None}
        ready = next(iter(prices(today())[0]))
        for bad in ({"name": "x"}, {"name": ready.upper()}, {"name": "Usta", "price": 0}):
            with pytest.raises(Denied):
                await shop.add(bot.store, guild, base | bad)
        await shop.add(bot.store, guild, base | {"name": "Usta"})
        with pytest.raises(Denied, match="Bu adda"):
            await shop.add(bot.store, guild, base | {"name": "usta"})
        with pytest.raises(Denied, match="rolü seç"):
            await shop.add(bot.store, guild, base | {"name": "Rol", "kind": "role", "days": 1})

    asyncio.run(run())


# Satın alma testi için veritabanına mağaza ürünü ekler.
# Çağıran: test_shop_role_refund_and_extend.run, test_shop_title_and_season.
# Kullandığı: services.shop.find.
def product(db, **kw):
    row = {
        "guild": 1,
        "name": "VIP",
        "kind": "role",
        "price": 40,
        "role": 30,
        "days": 7,
        "stock": 1,
        "ends": None,
    } | kw
    with db:
        db.execute(
            f"INSERT INTO shop_items({','.join(row)}) VALUES({','.join('?' * len(row))})",
            tuple(row.values()),
        )
    return shop.find(db, 1, row["name"])


# Rol verilemezse paranın iade edildiğini, tekrar alımın süreyi uzattığını sınar.
def test_shop_role_refund_and_extend(bot, monkeypatch):
    monkeypatch.setattr("cogs.automation.validate", lambda *a: None)

    # Aynı rolü hatalı, başarılı, stoksuz ve parasız durumlarda satın alır.
    # Çağıran: test_shop_role_refund_and_extend.
    # Kullandığı: product, wallet, http, database.store.Denied, services.shop.buy ve 2 yer daha.
    async def run():
        db = bot.store.db
        item = product(db)
        held = {4}
        user = Obj(id=5, get_role=lambda r: r if r in held else None, add_roles=AsyncMock())
        guild = Obj(id=1, owner_id=10, get_role=lambda r: Obj(id=r))
        wallet(db, 5, 100)
        user.add_roles.side_effect = http()
        with pytest.raises(Denied, match="iade"):
            await shop.buy(bot.store, guild, user, user, item)
        assert balance(db, 5) == 100 and shop.find(db, 1, "vip").stock == 1
        assert not db.execute("SELECT 1 FROM timed_roles").fetchone()

        user.add_roles.side_effect = lambda *a, **k: held.add(30)
        await shop.buy(bot.store, guild, user, user, item)
        assert balance(db, 5) == 60
        until = db.execute("SELECT expires FROM timed_roles").fetchone()[0]
        assert abs(until - time.time() - 7 * 86400) < 5
        with pytest.raises(Denied, match="tükendi"):
            await shop.buy(bot.store, guild, user, user, item)
        with db:
            db.execute("UPDATE shop_items SET stock=NULL")
        await shop.buy(bot.store, guild, user, user, item)
        assert db.execute("SELECT expires FROM timed_roles").fetchone()[0] == until + 7 * 86400
        with pytest.raises(Denied, match="Yeterli"):
            await shop.buy(bot.store, guild, user, user, item)
        assert balance(db, 5) == 20

    asyncio.run(run())


# Unvan hediyesinin bir kez alındığını ve süresi biten ürünün listeden çıktığını sınar.
# Kullandığı: wallet, product, services.shop.charge, database.store.Denied, balance ve 1 yer daha.
def test_shop_title_and_season(bot):
    db = bot.store.db
    wallet(db, 5, 100)
    title = product(db, name="Usta", kind="title", role=None, days=0, stock=None)
    shop.charge(db, 1, 5, title, 6)
    assert db.execute("SELECT user,item FROM inventory").fetchone() == (6, "Usta")
    with pytest.raises(Denied, match="zaten"):
        shop.charge(db, 1, 5, title, 6)
    assert balance(db, 5) == 60
    product(db, name="Kış", ends=int(time.time()) + 1)
    with db:
        db.execute("UPDATE shop_items SET ends=1 WHERE name='Kış'")
    assert [p.name for p in shop.listing(db, 1)] == ["Usta"]


# Turnuva


# Verilen oyuncularla başlamış ödüllü turnuva kurar.
# Çağıran: test_third_place_and_prize, test_correct_result, test_claims,
# test_match_rooms_open_and_close.run.
# Kullandığı: services.tournament.create, services.tournament.join, wallet,
# services.tournament.start.
def cup_with(db, users, **kw):
    cid = cups.create(db, 1, 12, "Kupa", False, 32, 100, **kw)
    with db:
        db.execute("UPDATE cups SET message=70")
    for uid in users:
        cups.join(db, 1, 70, uid, f"Oyuncu {uid}")
        wallet(db, uid, 0)
    cups.start(db, 1)
    return cid


# Oyuncunun sıradaki maçını kazandığını kaydeder.
# Çağıran: test_third_place_and_prize, test_correct_result, test_match_rooms_open_and_close.run.
# Kullandığı: services.tournament.active, services.tournament.result, services.tournament.pending.
def win(db, uid):
    cup = cups.active(db, 1)
    return cups.result(db, 1, uid, cups.pending(cup["rounds"], uid, cup["third"]))


# Üçüncülük maçı bitmeden turnuva ödülünün verilmediğini sınar.
# Kullandığı: cup_with, services.tournament.active, win, services.tournament.load, balance.
def test_third_place_and_prize(bot):
    db = bot.store.db
    cid = cup_with(db, range(20, 24), third=True)
    first, second = cups.active(db, 1)["rounds"][0]
    assert win(db, first[0]) is None and win(db, second[0]) is None
    cup = cups.load(db, cid)
    assert set(cup["third"][:2]) == {first[1], second[1]}
    # Final bitti ama üçüncülük sürüyor. Ödül henüz verilmemeli.
    assert win(db, first[0]) is None
    assert balance(db, first[0]) == 0
    assert win(db, second[1]) == first[0]
    cup = cups.load(db, cid)
    assert cup["state"] == "bitti" and cup["third"][2] == second[1]
    assert balance(db, first[0]) == 100


# Yanlış maç sonucunun sonraki maç başlamadan düzeltilebildiğini sınar.
# Kullandığı: cup_with, services.tournament.active, win, services.tournament.correct,
# services.tournament.mistake ve 2 yer daha.
def test_correct_result(bot):
    db = bot.store.db
    cid = cup_with(db, range(20, 24), third=True)
    first, second = cups.active(db, 1)["rounds"][0]
    win(db, first[0])
    cup = cups.active(db, 1)
    cups.correct(db, 1, first[1], cups.mistake(cup, first[1]))
    win(db, second[0])
    cup = cups.active(db, 1)
    spot = cups.mistake(cup, first[0])
    cups.correct(db, 1, first[0], spot)
    cup = cups.load(db, cid)
    assert set(cup["rounds"][1][0][:2]) == {first[0], second[0]}
    assert set(cup["third"][:2]) == {first[1], second[1]}
    with pytest.raises(Denied):
        cups.correct(db, 1, first[1], (0, 9))
    win(db, first[0])
    with pytest.raises(Denied, match="Sonraki maç"):
        cups.mistake(cups.active(db, 1), first[1])


# Maç sonucunun iki oyuncu anlaşınca kabul edildiğini doğrular.
# Kullandığı: cup_with, services.tournament.active, database.store.Denied,
# services.tournament.claim, services.tournament.result.
def test_claims(bot):
    db = bot.store.db
    cid = cup_with(db, (20, 21))
    a, b, _ = cups.active(db, 1)["rounds"][0][0]
    with db:
        db.execute("INSERT INTO cup_rooms VALUES(?,?,?,500,600,NULL)", (cid, a, b))
    with pytest.raises(Denied, match="oyuncular"):
        cups.claim(db, 1, 600, 99, True)
    assert cups.claim(db, 1, 600, a, True)[0] == "bekliyor"
    assert cups.claim(db, 1, 600, b, True)[0] == "anlaşmazlık"
    state, winner, match = cups.claim(db, 1, 600, b, False)
    assert (state, winner) == ("sonuç", a)
    assert cups.result(db, 1, winner, match) == a


# Takım kadrosunda aynı oyuncunun iki takıma giremediğini ve ayrılmanın çalıştığını sınar.
# Kullandığı: services.tournament.create, services.tournament.join, services.tournament.set_roster,
# database.store.Denied, services.tournament.roster ve 1 yer daha.
def test_roster(bot):
    db = bot.store.db
    cid = cups.create(db, 1, 12, "Kupa", True, 4, 0)
    with db:
        db.execute("UPDATE cups SET message=70")
    cups.join(db, 1, 70, 20, "Kartal")
    cups.join(db, 1, 70, 21, "Şahin")
    cups.set_roster(db, 1, 70, 20, [30, 31])
    for captain, users in ((21, [30]), (21, [20]), (40, [41])):
        with pytest.raises(Denied):
            cups.set_roster(db, 1, 70, captain, users)
    with pytest.raises(Denied, match="kadrosundasın"):
        cups.join(db, 1, 70, 30, "Yeni")
    assert cups.roster(db, cid) == {20: [30, 31]}
    cups.leave(db, 1, 70, 31)
    cups.leave(db, 1, 70, 20)
    assert not cups.roster(db, cid)


# Maç odalarının tur başına bir kez açılıp bitince kapandığını sınar.
def test_match_rooms_open_and_close(bot):
    # Turnuvayı eşitler, maçları bitirir ve oda sayısını izler.
    # Çağıran: test_match_rooms_open_and_close.
    # Kullandığı: cup_with, services.tournament.active, win.
    async def run():
        cog = bot.get_cog("Tournaments")
        db = bot.store.db
        cid = cup_with(db, range(20, 24), rooms=True)
        numbers = iter(range(800, 900))
        partial = Obj(edit=AsyncMock())

        # Discord'un maç odası açmasını bellekte taklit eder.
        # Çağıran: test_match_rooms_open_and_close.run.
        def thread(**kw):
            room = Mock(spec=discord.Thread, id=next(numbers))
            room.send = AsyncMock(return_value=Obj(id=next(numbers)))
            room.get_partial_message = lambda mid: partial
            room.edit = AsyncMock()
            made[room.id] = room
            return room

        made = {}
        channel = Mock(spec=discord.TextChannel, id=12)
        channel.permissions_for = lambda m: discord.Permissions.all()
        channel.create_thread = AsyncMock(side_effect=thread)
        channel.get_partial_message = lambda mid: partial
        guild = Obj(id=1, me=1, get_channel_or_thread=lambda c: channel if c == 12 else made.get(c))
        await cog.sync(guild, cid)
        assert channel.create_thread.await_count == 2
        assert partial.edit.await_args_list[0].kwargs["attachments"][0].filename == "turnuva.png"
        await cog.sync(guild, cid)
        assert channel.create_thread.await_count == 2
        first, second = cups.active(db, 1)["rounds"][0]
        win(db, first[0])
        win(db, second[0])
        await cog.sync(guild, cid)
        assert channel.create_thread.await_count == 3
        assert sum(r.edit.await_count for r in made.values()) == 2
        assert db.execute("SELECT count(*) FROM cup_rooms").fetchone() == (1,)

    asyncio.run(run())


# Destek


# Destek dökümünün silmeden önce kaydedildiğini ve puanın talep sahibinden bir kez alındığını
# sınar.
def test_ticket_transcript_and_rating(bot):
    # Talebi kapatır, dökümü okur ve farklı kişilerle puan verir.
    # Çağıran: test_ticket_transcript_and_rating.
    # Kullandığı: cogs.events.Events, cogs.events.Events.end_ticket, cogs.events.Rating.
    async def run():
        cog = Events(bot)
        db = bot.store.db
        order = []
        log = Obj(send=AsyncMock(side_effect=lambda *a, **k: order.append("log")))

        # Kanal geçmişinde gizli bilgi taşıyan tek mesaj verir.
        # Çağıran: test_ticket_transcript_and_rating.run.
        async def history(limit):
            yield Obj(
                content="parola: gizli123",
                embeds=[],
                author=Obj(id=9),
                created_at=discord.utils.utcnow(),
            )

        channel = Obj(
            id=5,
            history=history,
            delete=AsyncMock(side_effect=lambda **k: order.append("sil")),
        )
        g = Obj(id=1, name="Sunucu", get_channel=lambda _: channel)
        user = Obj(send=AsyncMock())
        with db:
            db.execute("INSERT INTO tickets VALUES(1,5,9,'Test',NULL,0,0)")
        bot._connection._intents.message_content = True
        with (
            patch("cogs.events.destination", return_value=(log, "")),
            patch("cogs.events.audit_event", AsyncMock()),
            patch.object(type(bot), "get_user", lambda self, uid: user),
        ):
            await cog.end_ticket(g, 5, 3)
        assert order == ["log", "sil"]
        body = log.send.await_args.kwargs["file"].fp.read().decode()
        assert "gizli123" not in body and "[gizli]" in body
        view = user.send.await_args.kwargs["view"]
        assert len(view.children) == 5

        i = Obj(client=bot, user=Obj(id=8), response=AsyncMock())
        await Rating(1, 5, 4).callback(i)
        assert db.execute("SELECT rating FROM support_history").fetchone() == (None,)
        i.user.id = 9
        await Rating(1, 5, 4).callback(i)
        await Rating(1, 5, 1).callback(i)
        assert db.execute("SELECT rating FROM support_history").fetchone() == (4,)

    asyncio.run(run())


# Döküm alınamasa da talebin kapanabildiğini sınar.
# Kullandığı: cogs.events.span.
def test_transcript_failure_does_not_block_close(bot):
    # Döküm almayı hatalı ve kapalı durumda dener.
    # Çağıran: test_transcript_failure_does_not_block_close.
    # Kullandığı: cogs.events.Events, cogs.events.Events.keep_transcript.
    async def run():
        cog = Events(bot)

        # Kanal geçmişi okunurken izin hatası verir.
        # Çağıran: test_transcript_failure_does_not_block_close.run.
        # Kullandığı: http.
        async def history(limit):
            raise http()
            yield

        bot._connection._intents.message_content = True
        channel = Obj(id=5, history=history)
        with patch("cogs.events.destination", return_value=(Obj(send=AsyncMock()), "")):
            assert await cog.keep_transcript(Obj(id=1), channel, 9) == "Kaydedilemedi"
            bot.store.put(1, "ticket_transcript", "0")
            assert await cog.keep_transcript(Obj(id=1), channel, 9) == "Kapalı"

    asyncio.run(run())
    assert [span(s) for s in (None, 20, 600, 7500)] == [
        "—",
        "1 dakikadan kısa",
        "10 dk",
        "2 sa 5 dk",
    ]


# Ekip arama


# Ekip ilanındaki düğmeye basan sahte etkileşimi üretir.
# Çağıran: test_lobby_leadership_and_rematch.run, test_lobby_role_ping.run.
def press(bot, uid, mid=5):
    return Obj(
        guild=Obj(id=1, owner_id=77),
        guild_id=1,
        user=Obj(id=uid),
        client=bot,
        message=Obj(id=mid, edit=AsyncMock()),
        channel_id=6,
        response=Obj(
            defer=AsyncMock(), send_message=AsyncMock(return_value=Obj(message_id=mid + 1))
        ),
        edit_original_response=AsyncMock(),
        followup=AsyncMock(),
    )


# Ekip liderliğinin uygun üyeye geçtiğini ve ekibin yeniden çağrılabildiğini sınar.
def test_lobby_leadership_and_rematch(bot):
    # Katılma, uzatma, ayrılma, kapatma ve yeniden arama adımlarını uygular.
    # Çağıran: test_lobby_leadership_and_rematch.
    # Kullandığı: cogs.lobby.LobbyView, cogs.lobby.LobbyView.press, press, database.store.Denied,
    # cogs.lobby.Again ve 1 yer daha.
    async def run():
        db = bot.store.db
        s = {
            "players": [1],
            "size": 3,
            "ready": [],
            "game": "A",
            "mode": "B",
            "end": int(time.time()) + 1800,
        }
        with db:
            db.execute("INSERT INTO lobby VALUES(1,5,6,1,?,?)", (s["end"], json.dumps(s)))
            # 2 numaralı üyenin başka ilanı var. Liderlik 3'e geçmeli.
            db.execute("INSERT INTO lobby VALUES(1,50,6,2,?,?)", (s["end"], json.dumps(s)))
        view = lobby.LobbyView()
        await view.press(press(bot, 2), "join")
        last = press(bot, 3)
        await view.press(last, "join")
        last.followup.send.assert_awaited_once()
        with pytest.raises(Denied, match="lideri"):
            await view.press(press(bot, 3), "extend")
        await view.press(press(bot, 1), "extend")
        expires = db.execute("SELECT expires FROM lobby WHERE message=5").fetchone()[0]
        assert expires == s["end"] + 1800
        await view.press(press(bot, 1), "leave")
        host, state = db.execute("SELECT host,state FROM lobby WHERE message=5").fetchone()
        assert host == 3 and json.loads(state)["players"] == [3, 2]
        # Kadro yeniden dolduğunda ikinci kez etiketleme yok.
        again = press(bot, 4)
        await view.press(again, "join")
        again.followup.send.assert_not_awaited()

        done = press(bot, 3)
        await view.press(done, "close")
        assert isinstance(done.edit_original_response.await_args.kwargs["view"], lobby.Again)
        rematch = lobby.Again()
        button = rematch.children[0]
        with pytest.raises(Denied, match="önceki ekipteki"):
            await rematch.again.callback(press(bot, 99))
        i = press(bot, 4)
        await rematch.again.callback(i)
        assert set(i.response.send_message.await_args.args[0].split()) == {"<@3>", "<@2>"}
        with pytest.raises(Denied, match="süresi doldu"):
            await rematch.again.callback(press(bot, 3))
        assert button.custom_id == "hb:party:again"

    asyncio.run(run())


# Ekip ilanında yalnızca izinli oyun rolünün ve aralıklarla etiketlendiğini sınar.
def test_lobby_role_ping(bot):
    # Tanımsız, tanımlı ve bekleme süresindeki rolle ilan açar.
    # Çağıran: test_lobby_role_ping.
    # Kullandığı: Role, database.store.Denied, press.
    async def run():
        cog = bot.get_cog("Lobbies")
        role = Role(30, 1)
        with pytest.raises(Denied, match="rol panelindeki"):
            await cog.publish(press(bot, 1), "A", 2, "B", role)
        bot.store.put(1, "role:30", 1)
        i = press(bot, 1)
        await cog.publish(i, "A", 2, "B", role)
        assert i.response.send_message.await_args.args[0] == role.mention
        with pytest.raises(Denied, match="10 dakikada"):
            await cog.publish(press(bot, 2, 20), "A", 2, "B", role)

    asyncio.run(run())


# Kadro dolunca ilk yedeğin kartta belirtildiğini doğrular.
# Kullandığı: cogs.lobby.card.
def test_lobby_footer():
    s = {"players": [1, 2, 3], "size": 2, "ready": [], "game": "A", "mode": "B", "end": 1}
    assert "ilk yedek" in lobby.card(s).footer.text


# Oda, etkinlik ve uyarı


# Oda tercihlerinin hatırlandığını ve üyeliği kalkan arkadaşa izin verilmediğini sınar.
# Kullandığı: database.store.Store, cogs.rooms.save, cogs.rooms.befriend, Role,
# cogs.rooms.restored.
def test_room_preferences():
    from cogs import rooms

    store = Store(":memory:")
    store.setup(1, 9, 4)
    rooms.save(store, 1, 5, name="Kamp", limit=4, open=True)
    for uid in (6, 7, 6):
        rooms.befriend(store, 1, 5, uid, True)
    rooms.befriend(store, 1, 5, 7, False)
    rooms.befriend(store, 1, 5, 8, True)
    friend = Mock(id=6, get_role=lambda r: True)
    former = Mock(id=8, get_role=lambda r: None)
    role = Role(4, 1)
    guild = Obj(id=1, get_member={6: friend, 8: former}.get, get_role=lambda r: role)
    options, rules = rooms.restored(store, guild, Obj(id=5))
    assert options == {"name": "Kamp", "user_limit": 4}
    assert set(rules) == {friend, role}
    assert rooms.restored(store, guild, Obj(id=9)) == ({}, {})
    store.db.close()


# Etkinlik hatırlatmasının yalnızca katılanlara ve bir kez gittiğini sınar.
def test_event_reminder_once(bot):
    # Yaklaşan ve geçmiş etkinliğin hatırlatmasını iki kez çalıştırır.
    # Çağıran: test_event_reminder_once.
    # Kullandığı: cogs.events.Events.
    async def run():
        cog = Events(bot)
        db = bot.store.db
        now = int(time.time())
        channel = Obj(send=AsyncMock())
        guild = Obj(get_channel_or_thread=lambda c: channel)
        with db:
            db.executemany(
                "INSERT INTO event_reminders VALUES(1,6,?,?,?,?,NULL)",
                [(70, "Turnuva", now + 900, now), (71, "Eski", now - 5000, now - 5900)],
            )
            db.executemany(
                "INSERT INTO votes(guild,channel,message,user,kind,value) VALUES(1,6,70,?,'event',?)",
                [(5, 1), (6, 2), (7, 1)],
            )
        with patch.object(type(bot), "get_guild", lambda self, gid: guild):
            await cog.remind()
            await cog.remind()
        channel.send.assert_awaited_once()
        text = channel.send.await_args.args[0]
        assert "<@5> <@7>" in text and "<@6>" not in text

    asyncio.run(run())


# Süresi dolan uyarının cezaya sayılmadığını, sayılınca yasaklamanın uygulandığını sınar.
def test_warning_expiry_and_ban(bot):
    # Eski ve yeni uyarıyı süre ayarı açık ve kapalıyken sayar.
    # Çağıran: test_warning_expiry_and_ban.
    # Kullandığı: services.warnings.configure, database.store.Denied, services.warnings.count,
    # services.warnings.escalate.
    async def run():
        store = bot.store
        guild = Obj(id=1)
        target = Obj(id=5, timed_out_until=None, ban=AsyncMock(), kick=AsyncMock())
        warnings.configure(store, 1, 2, "ban")
        with pytest.raises(Denied):
            warnings.configure(store, 1, 3, "sil")
        with store.db:
            for age in (40 * 86400, 0):
                store.db.execute(
                    "INSERT INTO cases VALUES(NULL,1,9,5,'warn','x',?,'completed')",
                    (time.time() - age,),
                )
        store.put(1, warnings.DAYS, 30)
        assert warnings.count(store, 1, 5) == 1
        assert await warnings.escalate(bot, guild, target) is None
        store.put(1, warnings.DAYS, None)
        assert "yasaklama uygulandı" in await warnings.escalate(bot, guild, target)
        target.ban.assert_awaited_once()

    with patch.object(type(bot), "user", Obj(id=2)):
        asyncio.run(run())


# Panel


# Paneldeki sistem ayarlarının kaydedildiğini ve hatalı isteklerin reddedildiğini sınar.
def test_systems_panel(bot):
    # Koruma, uyarı, yıldız, mağaza ve turnuva ayarlarını sırayla kaydeder.
    # Çağıran: test_systems_panel.
    # Kullandığı: Role, services.systems_panel.overview, database.store.Denied.
    async def run():
        channel = Obj(
            id=12,
            name="genel",
            permissions_for=lambda m: discord.Permissions.all(),
            send=AsyncMock(return_value=Obj(id=70)),
        )
        me = Obj(id=2, guild_permissions=discord.Permissions.all(), top_role=Role(99, 50))
        guild = Obj(
            features=[],
            id=1,
            me=me,
            roles=[],
            text_channels=[channel],
            get_channel=lambda c: channel if c == 12 else None,
            get_channel_or_thread=lambda c: None,
            get_role=lambda r: None,
        )
        channel.guild = guild

        # Sistem paneline tek işlem gönderir.
        # Çağıran: test_systems_panel.run.
        # Kullandığı: services.systems_panel.update.
        async def save(op, **kw):
            return await systems_panel.update(bot, guild, {"op": op, **kw})

        await save("strip", active=True)
        await save("warnStep", count=3, penalty="kick")
        await save("warnDays", days=30)
        await save("star", active=True, channel="12", stars=4)
        await save("transcript", active=False)
        await save("shopAdd", name="Usta", kind="title", price=5, stock=3, sale=2)
        await save(
            "cupCreate",
            title="Kupa",
            channel="12",
            capacity=8,
            prize=0,
            teams=False,
            third=True,
            rooms=True,
        )
        view = systems_panel.overview(bot, guild)
        json.dumps(view)
        assert view["strip"] and view["steps"] == [[3, "kick", "sunucudan çıkarma"]]
        assert view["star"] == ["12", 4] and not view["transcript"]
        assert view["shop"][0][1] == "Usta" and "<t:" not in view["shop"][0][4]
        assert view["cup"]["state"] == "kayıt" and view["cup"]["capacity"] == 8
        for op, kw in (
            ("raid", {"active": True, "count": 5, "seconds": 30, "emergency": False, "timeout": 5}),
            ("star", {"active": True, "channel": "13", "stars": 4}),
            ("warnStep", {"count": True, "penalty": 5}),
            ("silinmez", {}),
        ):
            with pytest.raises(Denied):
                await save(op, **kw)
        await save("cupCancel")
        await save("shopRemove", id=view["shop"][0][0])
        assert systems_panel.overview(bot, guild)["cup"] is None

    asyncio.run(run())


# Komut sayısının ve düğme kimliklerinin Discord sınırlarına uyduğunu doğrular.
# Kullandığı: services.containment.Verdict, cogs.events.Rating.
def test_command_limit_and_dynamic_buttons(bot):
    slash = bot.tree.get_commands(type=discord.AppCommandType.chat_input)
    assert len(slash) <= 100
    assert containment.Verdict("ban", 5).item.custom_id == "hb:contain:ban:5"
    assert Rating(2**62, 2**62, 5).item.custom_id.endswith(":5")
