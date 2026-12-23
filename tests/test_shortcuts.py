import asyncio
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock

import discord
import pytest

from core import shortcuts as s
from core.bot import create_bot
from database.store import Denied, Store


# Kısayolları tek kanalda açık bot, örnek mesaj ve ayar verir.
# Çağıran: pytest, adını parametre olarak alan testler.
# Kullandığı: database.store.Store, core.bot.create_bot, core.shortcuts.settings,
# core.shortcuts.panel.
@pytest.fixture
def setup():
    store = Store(":memory:")
    bot = create_bot(store, {1}, True)
    ch = Obj(
        id=88, name="bot", send=AsyncMock(), permissions_for=lambda _: discord.Permissions.all()
    )
    g = Obj(id=1, owner_id=5, name="HB", text_channels=[ch], me=Obj())
    m = Obj(
        id=900,
        content="!b",
        guild=g,
        channel=ch,
        author=Obj(id=7, bot=False, mention="<@7>", get_role=lambda _: None),
        delete=AsyncMock(),
    )
    cfg = s.settings(store, 1)
    assert not cfg["enabled"]
    cfg.update(enabled=True, channels=["88"], delete=True)
    s.panel(bot, g, {"action": "shortcutsSave", "config": cfg})
    yield bot, m, cfg
    store.db.close()


# Kısayol metinlerinin doğru komuta çevrildiğini ve hatalı ayarın kaydedilmediğini sınar.
# Kullandığı: core.shortcuts.parse, database.store.Denied, core.shortcuts.panel,
# core.shortcuts.settings.
def test_parse(setup):
    bot, m, cfg = setup
    for prefix in ["!", "!."]:
        assert s.parse(prefix, cfg) == ("yardım", "", False)
        assert s.parse(prefix + "YARDIM casino", cfg) == ("yardım", "casino", False)
        assert s.parse(prefix + "bilgi <@123456789012345678>", cfg) == (
            "kullanıcıbilgi",
            "<@123456789012345678>",
            False,
        )
        assert s.parse(prefix + "bakye", cfg) == ("bakiye", "", True)
        assert not s.parse(prefix + "yasakla @foo", cfg)
    assert s.parse("!b", cfg | {"disabled": ["bakiye"]}) is None
    assert s.parse("!alt", cfg | {"aliases": {"market": "alt"}}) == ("market", "", False)
    for patch in [
        {"aliases": {"casino": "ping"}},
        {"aliases": {"ban": "b"}},
        {"channels": []},
        {"channels": ["77"]},
        {"ttl": 0},
        {"wait": True},
        {"prefix": "!", "alt": "!"},
    ]:
        with pytest.raises(Denied):
            s.panel(bot, m.guild, {"action": "shortcutsSave", "config": cfg | patch})
    assert s.settings(bot.store, 1) == cfg
    assert not s.settings(bot.store, 2)["enabled"]


# Kısayol kartının yalnızca yazana ve komut kuralına uyarak kişisel yanıt açtığını sınar.
def test_button(setup):
    bot, m, _cfg = setup

    # Kısayolu iki kez yazar, düğmeyi farklı kişi ve kurallarla dener.
    # Çağıran: test_button.
    # Kullandığı: core.bot.Bot.load_modules, core.shortcuts.handle.
    async def run():
        await bot.load_modules()
        for n in s.COMMANDS:
            c = bot.tree.get_command(n)
            assert c and not c.checks and c.default_permissions is None
            assert not any(p.required for p in c.parameters)
        assert await s.handle(bot, m)
        assert await s.handle(bot, m)
        m.channel.send.assert_awaited_once()
        m.delete.assert_awaited_once()
        data = m.channel.send.await_args.kwargs
        assert data["delete_after"] == 60 and "Coin" not in data["embed"].description
        view = data["view"]
        i = Obj(
            client=bot,
            user=Obj(id=8),
            channel=m.channel,
            channel_id=88,
            guild=m.guild,
            guild_id=1,
            extras={},
            response=AsyncMock(),
            message=AsyncMock(),
            app_permissions=discord.Permissions.none(),
        )
        await view.open.callback(i)
        assert not view.used
        i.edit_original_response = AsyncMock()
        i.user = m.author
        i.user.display_name = "HB"
        i.user.display_avatar = "https://example.org/icon.png"
        bot.store.put(1, "policy:bakiye", "[0,99]")
        await view.open.callback(i)
        assert not view.used
        bot.store.put(1, "policy:bakiye", None)
        i.response.reset_mock()
        await view.open.callback(i)
        assert view.used
        i.response.defer.assert_awaited_once_with(ephemeral=True, thinking=True)
        i.message.delete.assert_awaited_once()
        await view.open.callback(i)
        assert bot.shortcut_counts[1]["text"] == 1

    asyncio.run(run())


# Botun webhook, normal mesaj, başka kanal ve acil durumda sessiz kaldığını doğrular.
def test_silence(setup):
    bot, m, _cfg = setup

    # Yanıt gerektirmeyen her mesajı sırayla gönderir.
    # Çağıran: test_silence.
    # Kullandığı: core.shortcuts.handle.
    async def run():
        for field, value in [
            ("webhook_id", 999),
            ("content", "!temizle 2"),
            ("content", "normal mesaj"),
        ]:
            assert not await s.handle(bot, Obj(**(vars(m) | {field: value})))
        m.channel.id = 99
        assert not await s.handle(bot, m)
        m.channel.id = 88
        bot.store.put(1, "emergency", 1)
        await s.handle(bot, m)
        m.channel.send.assert_not_awaited()

    asyncio.run(run())


# Kısayolla yardımın düğmeli, ping'in doğrudan yanıt verdiğini sınar.
def test_help_and_ping(setup):
    bot, m, _cfg = setup

    # Yardım ve ping kısayollarını yazıp yanıtları inceler.
    # Çağıran: test_help_and_ping.
    # Kullandığı: core.bot.Bot.load_modules, core.shortcuts.handle.
    async def run():
        await bot.load_modules()
        m.content = "!.yardim casino"
        assert await s.handle(bot, m)
        view = m.channel.send.await_args.kwargs["view"]
        i = Obj(
            client=bot,
            user=m.author,
            channel=m.channel,
            channel_id=88,
            guild=m.guild,
            guild_id=1,
            extras={},
            response=AsyncMock(),
            message=AsyncMock(),
        )
        await view.open.callback(i)
        payload = i.response.send_message.await_args.kwargs
        assert payload["ephemeral"] and "!casino" in str(payload["embed"].to_dict())
        assert "!.casino" in str(payload["embed"].to_dict())
        bot.shortcut_wait.clear()
        m.content = "!ping"
        assert await s.handle(bot, m)
        assert m.channel.send.await_args.kwargs["view"] is None
        assert bot.shortcut_counts[1]["text"] == 2

    asyncio.run(run())
