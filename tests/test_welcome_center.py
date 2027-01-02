import asyncio
import json
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, Mock

import discord
import pytest
from PIL import Image, ImageDraw, ImageFont

from cogs.welcome_editor import Center, Edit
from database.store import Denied, Store
from services import welcome_center as wc


# Karşılama ayarları için bot, sunucu ve kanal hazırlar.
# Çağıran: pytest, adını parametre olarak alan testler.
# Kullandığı: database.store.Store.
@pytest.fixture
def context():
    store = Store(":memory:")
    bot = Obj(store=store, user=Obj(id=4), intents=Obj(presences=False))
    ch = Obj(
        id=32,
        permissions_for=lambda _: discord.Permissions.all(),
        send=AsyncMock(return_value=Obj(id=102)),
    )
    category = Obj(id=55, name="Sunucu Bilgileri")
    g = Obj(
        id=1,
        name="Ottoman",
        member_count=18,
        icon=None,
        me=Mock(display_name="Basri", created_at=None),
        default_role=Mock(),
        text_channels=[ch],
        categories=[category],
        get_channel=lambda cid: ch if cid == 32 else None,
    )
    yield bot, g, ch
    store.db.close()


# Eski karşılama ayarının yeni biçime geçtiğini ve hatalı kaydın reddedildiğini sınar.
# Kullandığı: services.welcome_center.snapshot, services.welcome_center.save,
# database.store.Denied, services.welcome_center.normalize.
def test_transition(context):
    bot, g, _ch = context
    bot.store.put(1, "greet", json.dumps([32, "Hey {üye}", True]))
    data = wc.snapshot(bot.store, 1)
    assert data["dm"]["enabled"] and not data["leave"]["enabled"]
    wc.save(bot.store, g, "join", dict(data["join"], enabled=False))
    assert wc.snapshot(bot.store, 1)["dm"]["enabled"]
    with pytest.raises(Denied):
        wc.save(bot.store, g, "leave", dict(data["leave"], enabled=True, channel="5"))
    with pytest.raises(Denied):
        wc.save(bot.store, g, "dm", dict(data["dm"], ring="broken"))
    with pytest.raises(Denied):
        wc.normalize(b"not a picture")


# Karşılama formlarının sınırları ile tanıtım mesajının yerinde güncellendiğini sınar.
def test_forms_and_posts(context):
    # Bütün formları kurar ve tanıtımı iki farklı görünümle yayımlar.
    # Çağıran: test_forms_and_posts.
    # Kullandığı: cogs.welcome_editor.Center, cogs.welcome_editor.Edit,
    # services.welcome_center.settings, services.welcome_center.save,
    # services.welcome_center.publish.
    async def run():
        bot, g, ch = context
        i = Obj(client=bot, guild_id=1)
        assert Center().to_components()
        for kind in wc.LABELS:
            for design in (True, False):
                assert 0 < len(Edit(i, kind, design).to_components()) <= 5
        intro = dict(wc.settings(bot.store, 1, "intro"), channel="32", enabled=True)
        wc.save(bot.store, g, "intro", intro)
        await wc.publish(bot, g)
        first = ch.send.await_args.kwargs
        assert first["embed"].title == "Ottoman"
        assert Image.open(first["file"].fp).size == (900, 400)
        post = Obj(author=bot.user, edit=AsyncMock())
        ch.fetch_message = AsyncMock(return_value=post)
        wc.save(bot.store, g, "intro", dict(intro, card=False, embed=False))
        await wc.publish(bot, g)
        assert post.edit.await_args.kwargs["attachments"] == []
        ch.send.assert_awaited_once()

    asyncio.run(run())


# Karşılamada üyenin etiketlendiğini, vedada etiketin yanına adının yazıldığını sınar.
def test_leave_and_mention(context):
    # Üyeye karşılama ve veda, bota veda göndermeyi dener.
    # Çağıran: test_leave_and_mention.
    # Kullandığı: services.welcome_center.settings, services.welcome_center.save,
    # services.welcome_center.send_event.
    async def run():
        bot, g, ch = context
        user = Obj(id=3, display_name="Ece", mention="<@3>", bot=False)
        for kind in ("join", "leave"):
            item = dict(
                wc.settings(bot.store, 1, kind),
                channel="32",
                enabled=True,
                embed=False,
                body="{üye} {sunucu} {üye_sayısı}",
            )
            wc.save(bot.store, g, kind, item)
            await wc.send_event(bot, g, user, kind)
            tag = "<@3>" if kind == "join" else "<@3> (Ece)"
            assert ch.send.await_args.args[0] == tag + " Ottoman 18"
        # Veda etiketi bildirim göndermez, görsel başlıkta ise düz ad kalır.
        assert not ch.send.await_args.kwargs["allowed_mentions"].users
        assert wc.expand(bot.store, g, user, "{üye}", "leave", True) == "Ece"
        # Kalan mesaj türlerinde de {üye} etikettir.
        for kind in ("dm", "approval", "intro"):
            assert wc.expand(bot.store, g, user, "{üye}", kind) == "<@3>"
        user.bot = True
        await wc.send_event(bot, g, user, "leave")
        assert ch.send.await_count == 2

    asyncio.run(run())


# Inter'de bulunmayan işaretin yedek yazı tipiyle çizildiğini, hiçbirinde olmayanın kutu bırakmadan
# atlandığını sınar.
# Kullandığı: services.welcome_center.settings, services.welcome_center.graphic.
def test_card_draws_missing_symbols(context, monkeypatch):
    item = wc.settings(context[0].store, 1, "leave")
    drawn = []
    original = ImageDraw.ImageDraw.text

    # Çizilen her parçayı yazı tipiyle birlikte kaydeder.
    def spy(self, xy, text, *args, font=None, **kwargs):
        drawn.append((text, font))
        return original(self, xy, text, *args, font=font, **kwargs)

    monkeypatch.setattr(ImageDraw.ImageDraw, "text", spy)
    monkeypatch.setattr(
        wc, "has_glyph", lambda c, fallback=False: c != "🏰" and (c != "∮" or fallback)
    )
    monkeypatch.setattr(wc, "runs", lambda text: [(c == "∮", c) for c in text])
    spare = ImageFont.load_default(40)
    monkeypatch.setattr(wc, "symbols", lambda size, bold=True: spare)
    wc.graphic(item, "merd∮id 🏰", "∮ Ottoman", None, None)
    assert "".join(text for text, _ in drawn) == "mmerd∮id∮ Ottoman"
    assert all((face is spare) == (text == "∮") for text, face in drawn)


# Sayaç kanallarının tekrar kurulumda çoğalmadığını ve bilgi kategorisinde açıldığını sınar.
def test_counter_setup(context):
    # Sayaç kurulumunu iki kez çalıştırır.
    # Çağıran: test_counter_setup.
    # Kullandığı: services.welcome_center.install_counters.
    async def run():
        bot, g, _ch = context
        channels = {}

        # Discord'un ses kanalı oluşturmasını taklit eder ve bağlanma iznini denetler.
        # Çağıran: test_counter_setup.run.
        async def create(name, overwrites, reason, category):
            assert overwrites[g.default_role].connect is False
            assert category.name == "Sunucu Bilgileri"
            new = Obj(
                id=100 + len(channels),
                category_id=category.id,
                edit=AsyncMock(),
            )
            channels[new.id] = new
            return new

        g.get_channel = channels.get
        g.create_voice_channel = create
        await wc.install_counters(bot, g)
        await wc.install_counters(bot, g)
        assert len(channels) == 4
        assert all(ch.category_id == 55 for ch in channels.values())

    asyncio.run(run())


# İzin düzenlemelerinin sayısını tutan sahte kanaldır.
# Kullanan: rooms.
class Room:
    """Overwrite kopyası döndüren sahte kanal. discord.py de her okumada kopya verir."""

    # Kanalın kimliğini ve başlangıç izinlerini ayarlar.
    def __init__(self, cid, rules):
        self.id, self.rules, self.mention, self.edits = cid, rules, f"<#{cid}>", 0

    # İzinleri Discord gibi kopya olarak verir, böylece yerinde değişiklik kaydedilmez.
    @property
    def overwrites(self):
        return {k: discord.PermissionOverwrite.from_pair(*v.pair()) for k, v in self.rules.items()}

    # Yeni izinleri uygular ve istek sayısını artırır.
    async def edit(self, overwrites, reason):
        self.rules = overwrites
        self.edits += 1


# Karşılama ve veda kanallarıyla kayıt rollerini hazır verir.
# Çağıran: pytest, adını parametre olarak alan testler.
# Kullandığı: database.store.Store, Room.
@pytest.fixture
def rooms():
    store = Store(":memory:")
    store.setup(1, 2, 3)
    store.put(1, "registration", "40,41,42,43,5,6")
    roles = {n: Mock(id=n) for n in (1, 2, 3, 5, 6, 8)}
    channels = {
        32: Room(32, {}),
        33: Room(33, {roles[8]: discord.PermissionOverwrite(view_channel=True)}),
    }
    me = Mock(guild_permissions=discord.Permissions.all())
    g = Obj(id=1, me=me, default_role=roles[1], get_role=roles.get, get_channel=channels.get)
    for kind, cid in (("join", "32"), ("leave", "33")):
        store.put(1, "arrival:" + kind, json.dumps({"enabled": True, "channel": cid}))
    yield Obj(store=store), g, channels, roles
    store.db.close()


# Karşılamanın herkese, vedanın yalnızca üyelere açıldığını ve gereksiz istek atılmadığını sınar.
# Kullandığı: services.welcome_center.set_visibility.
def test_visibility(rooms):
    bot, g, channels, roles = rooms
    channels[33].rules[roles[3]] = discord.PermissionOverwrite(send_messages=False)
    text = asyncio.run(wc.set_visibility(bot, g))
    assert "herkes görebilir" in text and "yalnızca üyeler" in text
    join, leave = channels[32].rules, channels[33].rules
    # Karşılama: @everyone, Kayıtsız ve Üye. Veda: Üye ve yetkililer.
    assert all(join[roles[n]].view_channel for n in (1, 6, 3, 2, 5))
    assert [leave[roles[n]].view_channel for n in (1, 6, 3, 2, 5)] == [False] * 2 + [True] * 3
    assert leave[roles[3]].send_messages is False and leave[roles[8]].view_channel
    assert leave[g.me].view_channel and leave[g.me].send_messages
    # İkinci çalıştırma gereksiz istek göndermez.
    asyncio.run(wc.set_visibility(bot, g))
    assert channels[32].edits == channels[33].edits == 1


# Log veya kayıt kanalının yanlışlıkla görünür yapılmadığını doğrular.
# Kullandığı: database.store.Denied, services.welcome_center.set_visibility.
@pytest.mark.parametrize(
    "key,value",
    [
        ("arrival:leave", json.dumps({"enabled": True, "channel": "32"})),
        ("log:member", "33"),
        ("arrival_cards", "33"),
        ("registration", "40,41,42,33,5,6"),
    ],
)
def test_visibility_keeps_other_channels_safe(rooms, key, value):
    bot, g, channels, _ = rooms
    bot.store.put(1, key, value)
    with pytest.raises(Denied):
        asyncio.run(wc.set_visibility(bot, g))
    assert not channels[32].edits and not channels[33].edits
