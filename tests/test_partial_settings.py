"""Komutta yazılmayan ayarlar kayıtlı değerini korur."""

import asyncio
import json
import re
import time
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from core.bot import create_bot
from core.help_content import TOPICS
from database.store import Denied, Store
from services import live_panel, setup_panel
from tests.test_manage import OWNER, bot, g, group_of  # noqa: F401


def context(bot, g):  # noqa: F811
    return Obj(
        client=bot,
        guild=g,
        guild_id=1,
        channel_id=12,
        user=Obj(id=OWNER, mention="<@10>"),
        response=Obj(send_message=AsyncMock(), is_done=lambda: False),
    )


def call(bot, cog, name, i, *args, **kwargs):  # noqa: F811
    """Komutu çalıştır ve üyeye giden metni döndür."""
    module = bot.get_cog(cog)
    paths = [f"cogs.{m}" for m in ("ranks", "controls", "automation")]
    with (
        patch(paths[0] + ".reply", AsyncMock()) as one,
        patch(paths[1] + ".reply", AsyncMock()) as two,
        patch(paths[2] + ".reply", AsyncMock()) as three,
        patch(paths[0] + ".access", lambda i, owner=False: (i.guild, None, None)),
        patch(paths[1] + ".access", lambda i, owner=False: (i.guild, None, None)),
        patch(paths[1] + ".confirm", AsyncMock(return_value=True)),
    ):
        asyncio.run(getattr(module, name).callback(module, i, *args, **kwargs))
    return next((r.await_args.args[2] for r in (one, two, three) if r.await_args), "")


def test_xpayar_keeps_other_settings(bot, g):  # noqa: F811
    i, get = context(bot, g), lambda key: bot.store.get(1, key)
    call(bot, "Ranks", "xpconfig", i, puan=15, muaf=Obj(id=5), kanal=Obj(id=12), mesaj="{üye}!")
    call(bot, "Ranks", "xpconfig", i, puan=20)
    assert [get(k) for k in ("message_xp", "xp_exempt", "level_channel", "level_text")] == [
        "20",
        "5",
        "12",
        "{üye}!",
    ]
    text = call(bot, "Ranks", "xpconfig", i)
    assert "20 XP" in text and "<@&5>" in text and "<#12>" in text
    call(bot, "Ranks", "xpconfig", i, kaldır="muaf")
    assert get("xp_exempt") is None and get("level_channel") == "12"
    call(bot, "Ranks", "xpconfig", i, kaldır="kanal")
    assert get("level_channel") is None and get("message_xp") == "20"


def test_korumaayar_keeps_other_settings(bot, g):  # noqa: F811
    i, get = context(bot, g), lambda key: bot.store.get(1, key)
    call(bot, "Controls", "shield", i, etiket=9, tekrar=4, acil=True, muaf=Obj(id=5), yetki_al=True)
    call(bot, "Controls", "shield", i, hız=8)
    keys = ("mentions", "flood", "duplicates", "auto_emergency", "audit_exempt", "auto_strip")
    assert [get(k) for k in keys] == ["9", "8", "4", "1", "5", "1"]
    call(bot, "Controls", "shield", i, acil=False, muaf_kaldır=True)
    assert [get(k) for k in keys] == ["9", "8", "4", "0", None, "1"]


def draw(bot):  # noqa: F811
    with bot.store.db:
        bot.store.db.execute(
            "INSERT INTO giveaways VALUES(1,777,12,'Ödül',?,1,0,0,0,NULL)",
            (int(time.time()) + 600,),
        )


def manage(bot, g, i, *args, **kwargs):  # noqa: F811
    """Çekilişi yönet, kanala giden son metni döndür."""
    message = Obj(edit=AsyncMock())
    channel = Obj(get_partial_message=lambda mid: message, send=AsyncMock())
    with (
        patch.object(g, "get_channel_or_thread", lambda cid: channel, create=True),
        patch("cogs.events.access", lambda i, owner=False: (i.guild, None, None)),
        patch("cogs.events.reply", AsyncMock()),
    ):
        cog = bot.get_cog("Events")
        asyncio.run(cog.manage.callback(cog, i, *args, **kwargs))
    return channel.send.await_args.args[0] if channel.send.await_args else ""


def test_draw_rules_merge(bot, g):  # noqa: F811
    draw(bot)
    i = context(bot, g)
    rules = lambda: json.loads(bot.store.get(1, "rules:777") or "null")
    text = manage(bot, g, i, "düzenle", "777", tag="HB", gün=7)
    assert "Tag HB" in text and "7 gün" in text
    manage(bot, g, i, "düzenle", "777", mesaj=50)
    assert rules() == ["HB", 7, 50, 0]
    # Diğer alanları düzenlemek şartlara dokunmaz ve duyuru yapmaz.
    assert manage(bot, g, i, "düzenle", "777", ödül="Yeni") == ""
    assert rules() == ["HB", 7, 50, 0]
    manage(bot, g, i, "düzenle", "777", tag="-", gün=0)
    assert rules() == [None, 0, 50, 0]
    with pytest.raises(Denied):
        manage(bot, g, i, "bitir", "777", gün=3)
    manage(bot, g, i, "düzenle", "777", mesaj=0)
    assert rules() is None


def test_card_keeps_colors(bot, g):  # noqa: F811
    i = context(bot, g)
    colors = lambda: json.loads(bot.store.get(1, f"palette:{OWNER}") or "{}")
    call(bot, "Automation", "card", i, "gece", xp="#FFD580", sıra="FFFFFF")
    call(bot, "Automation", "card", i, "orman")
    assert colors() == {"xp": "#FFD580", "rank": "#FFFFFF"}
    call(bot, "Automation", "card", i, "orman", xp="-")
    assert colors() == {"rank": "#FFFFFF"}


def test_room_panel_saves_preferences(bot, g):  # noqa: F811
    from cogs.rooms import EditRoom, saved

    i = context(bot, g)
    i.response.defer = AsyncMock()
    room = Obj(id=33, name="Oda", user_limit=0, mention="#oda", edit=AsyncMock())

    async def submit():
        form = EditRoom(room)
        form.name._value, form.limit._value = "Takım", "5"
        with (
            patch("cogs.rooms.current_room", lambda i: room),
            patch("cogs.rooms.reply", AsyncMock()),
        ):
            await form.on_submit(i)

    asyncio.run(submit())
    room.edit.assert_awaited_once_with(name="Takım", user_limit=5)
    assert saved(bot.store, 1, OWNER) == {"name": "Takım", "limit": 5}


def test_panel_blank_still_clears(bot, g):  # noqa: F811
    """Komut boş alanı korur ama web formunda boşaltılan alan ayarı siler."""
    get = lambda key: bot.store.get(1, key)

    def save(**changes):
        values = group_of(setup_panel.overview(bot, g), "xp")["values"] | changes
        data = {"group": "xp", "op": "save", "values": values}
        asyncio.run(setup_panel.update(bot, g, OWNER, data))

    save(exempt="5", channel="12")
    assert (get("xp_exempt"), get("level_channel")) == ("5", "12")
    save(exempt="", channel="")
    assert get("xp_exempt") is None and get("level_channel") is None


def test_panel_draw_rules_replace(bot, g):  # noqa: F811
    draw(bot)
    bot.store.put(1, "rules:777", json.dumps(["HB", 7, 50, 0]))
    values = {"tag": "", "days": 0, "messages": 0, "voice": 30}
    data = {"id": "777", "values": values}
    channel = MagicMock(send=AsyncMock())
    channel.get_partial_message.return_value.edit = AsyncMock()
    with patch.object(g, "get_channel_or_thread", lambda cid: channel, create=True):
        asyncio.run(live_panel.draw_act(bot, g, OWNER, "rules", data))
    assert "30 dakika" in channel.send.await_args.args[0]
    assert json.loads(bot.store.get(1, "rules:777")) == [None, 0, 0, 30]


def test_guide_lists_every_command():
    """Kılavuzdaki komut dizini adları ve alanları koddan geri kalmaz."""

    async def run():
        store = Store(":memory:")
        tree = create_bot(store, {1})
        await tree.load_modules()
        guide = Path("docs/Hasan-Basri-Kullanim-Kilavuzu.md").read_text(encoding="utf8")
        sections = dict(re.findall(r"(?ms)^#### /(\S+)\n(.*?)(?=^#{2,4} |\Z)", guide))
        assert sorted(sections) == sorted(n for names in TOPICS.values() for n in names)
        for name, body in sections.items():
            options = tree.tree.get_command(name).to_dict(tree.tree)["options"]
            fields = " · ".join(o["name"] + "*" * bool(o.get("required")) for o in options)
            assert not fields or f"Alanlar · `{fields}`" in body, name
        store.db.close()

    asyncio.run(run())
