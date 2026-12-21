import asyncio
import base64
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock

import discord
import pytest
from aiohttp.test_utils import TestClient, TestServer

from cogs.bot_profile import Editor, EditRotation, EditScreen, kept, quick_set
from cogs.dashboard import ORIGIN, Dashboard
from core.bot import create_bot
from database.registration import Applications
from database.store import Denied, Store
from services import presence as ps
from services.ranking import Ranking


def screen(text, kind="playing", **more):
    return {"kind": kind, "text": text, "detail": "", "url": "", **more}


@pytest.fixture
def context():
    store = Store(":memory:")
    Ranking(store)
    Applications(store)
    bot = create_bot(store, {1})
    bot.change_presence = AsyncMock()
    bot.application_info = AsyncMock(return_value=Obj(description="Eski", edit=AsyncMock()))
    guild = Obj(
        id=1, owner_id=10, name="Deneme", member_count=42, unavailable=False, voice_channels=[]
    )
    yield Obj(
        guild=guild,
        client=bot,
        user=Obj(id=10),
        response=AsyncMock(),
        followup=AsyncMock(),
        edit_original_response=AsyncMock(),
    )
    store.db.close()


def test_legacy_text(context):
    store = context.client.store
    store.put(1, "profile_text", "bir\n\niki\nbir")
    store.put(1, "profile_kind", "watching")
    show = ps.load(store, {1})
    assert show["items"] == [screen("bir", "watching"), screen("iki", "watching")]
    assert show["rotate"] and show["every"] == 5
    assert ps.current(show, 299)["text"] == "bir" and ps.current(show, 300)["text"] == "iki"
    store.put(1, "profile_text", "")
    assert ps.current(ps.load(store, {1})) is None
    store.put(1, ps.KEY, "{bozuk")
    assert ps.load(store, {1})["items"][0]["text"] == ps.DEFAULT


@pytest.mark.parametrize(
    "change",
    [
        {"items": [screen("")]},
        {"items": [screen("x" * 129)]},
        {"items": [screen("a"), screen("a")]},
        {"items": [screen(str(n)) for n in range(11)]},
        {"items": [screen("a", "unknown")]},
        {"items": [screen("a", "streaming", url="https://twitch.tv.example.com/x")]},
        {"pick": 1},
        {"pick": True},
        {"every": 2},
        {"rotate": 1},
        {"status": []},
    ],
)
def test_rejects(change):
    base = {"items": [screen("a")], "status": "online", "rotate": False, "every": 5, "pick": 0}
    assert ps.clean(base) == base
    with pytest.raises(Denied):
        ps.clean({**base, **change})


def test_activity_payload(context):
    item = ps.clean_item(
        screen("{üye} üye", "streaming", detail="{sunucu}", url="https://www.twitch.tv/kanal")
    )
    data = ps.activity(item, context.guild).to_dict()
    assert (data["type"], data["name"], data["state"]) == (1, "42 üye", "Deneme")
    assert data["url"] == "https://www.twitch.tv/kanal"
    # Türe uymayan alanlar saklanmaz.
    assert ps.clean_item({**item, "kind": "custom"}) == screen("{üye} üye", "custom")
    for preset in ps.PRESETS:
        assert ps.clean_item(preset) == preset


def test_editor(context):
    async def exercise():
        bot, store = context.client, context.client.store
        view = Editor(bot, context.guild)
        view.app = Obj(description="Eski")
        first = view.chosen
        await view.put(context, screen("Valorant"))
        assert view.chosen == screen("Valorant") and not view.pin.disabled
        # Yeni ekran seçilir ama sabitlenene kadar gösterilmez.
        assert ps.current(ps.load(store, {1})) == first
        await view.pin.callback(context)
        assert ps.current(ps.load(store, {1})) == screen("Valorant")
        assert bot.change_presence.await_args.kwargs["activity"].name == "Valorant"
        assert view.pin.disabled

        modal = EditRotation(view)
        modal.every._values = ["15"]
        await modal.on_submit(context)
        assert ps.load(store, {1})["rotate"] and "15 dakikada" in view.preview().fields[1].value

        modal = EditScreen(view)
        modal.kind._values = ["streaming"]
        modal.text._value = "Yayın"
        await modal.on_submit(context)
        assert "Twitch" in context.response.send_message.await_args.args[0]
        assert len(ps.load(store, {1})["items"]) == 2

        await view.remove.callback(context)
        await view.remove.callback(context)
        assert ps.load(store, {1})["items"] == [] and view.edit.disabled
        assert view.screens.disabled and view.preview().fields[2].value == "Yok"

        for n in range(ps.LIMIT):
            await view.put(context, screen("*" * 127 + str(n), detail="_" * 128))
        assert view.add.disabled and len(view.preview().fields[3].value) <= 1024
        assert sum(map(len, [view.preview()])) < 6000

    asyncio.run(exercise())


def test_kept_pin():
    show = {"items": [screen("a"), screen("b"), screen("c")], "pick": 2}
    assert kept(show, show["items"][1:])["pick"] == 1
    assert kept(show, show["items"][:2])["pick"] == 0


def test_quick_command(context):
    async def exercise():
        store = context.client.store
        await quick_set(context, "listening", "Lo-fi")
        await quick_set(context, "listening", "Lo-fi")
        show = ps.load(store, {1})
        assert len(show["items"]) == 2 and ps.current(show) == screen("Lo-fi", "listening")
        context.user.id = 11
        await quick_set(context, "playing", "İzinsiz")
        assert ps.load(store, {1}) == show
        with pytest.raises(Denied):
            await ps.update(context.client, context.guild, 11, lambda s: s)

    asyncio.run(exercise())


def test_failed_send_keeps_record(context):
    context.client.change_presence.side_effect = RuntimeError
    with pytest.raises(Denied):
        asyncio.run(ps.update(context.client, context.guild, 10, lambda s: {**s, "status": "idle"}))
    assert context.client.store.get(1, ps.KEY) is None


def test_rotation_sends_only_changes(context, monkeypatch):
    async def exercise():
        bot = context.client
        bot.is_ready = lambda: True
        bot.get_guild = lambda gid: context.guild
        await ps.update(bot, context.guild, 10, lambda s: {**s, "items": [screen("{üye} üye")]})
        bot.change_presence.reset_mock()
        await bot.rotate_profile.coro(bot)
        bot.change_presence.assert_not_awaited()
        context.guild.member_count = 43
        await bot.rotate_profile.coro(bot)
        assert bot.change_presence.await_args.kwargs["activity"].name == "43 üye"

    asyncio.run(exercise())


def test_web_panel(context, monkeypatch):
    async def exercise():
        bot, store = context.client, context.client.store
        bot.is_ready = lambda: True
        bot.get_guild = lambda gid: context.guild
        photo = Obj(url="a", read=AsyncMock(return_value=b"png"))
        photo.replace = lambda **_: photo
        bot._connection.user = Obj(name="Basri", display_avatar=photo)
        monkeypatch.delenv("DISCORD_OAUTH_SECRET", raising=False)
        audit = AsyncMock()
        monkeypatch.setattr("cogs.dashboard.audit_event", audit)
        cog = Dashboard(bot)
        monkeypatch.setattr(cog, "state", lambda g, readonly: {})
        async with TestClient(TestServer(cog.app())) as client:

            async def call(key, action, **more):
                res = await client.post(
                    "/api",
                    json={"action": action, **more},
                    headers={
                        "Host": "127.0.0.1:8765",
                        "Origin": ORIGIN,
                        "Authorization": "Bearer " + key,
                    },
                )
                return res.status, await res.json() if "json" in res.content_type else None

            key = (await call(cog.issue(context.guild), "login"))[1]["session"]
            _, data = await call(key, "presence")
            data = data["presence"]
            assert data["avatar"] == base64.b64encode(b"png").decode() and data["bio"] == "Eski"
            assert data["values"]["üye"] == "42"
            config = {
                **data["config"],
                "items": [screen("ç" * 128, detail="ğ" * 100 + str(n)) for n in range(10)],
                "rotate": True,
                "every": 1,
            }
            status, data = await call(key, "presenceSave", config=config)
            assert status == 200 and data["presence"]["config"] == config
            assert ps.load(store, {1}) == config
            photo.read.assert_awaited_once()
            status, data = await call(key, "presenceSave", config={**config, "every": 3})
            assert status == 400 and data["problem"]
            assert (await call(key, "presenceSave"))[0] == 400
            app = bot.application_info.return_value
            assert (await call(key, "bioSave", bio="x" * 401))[0] == 400
            app.edit.assert_not_awaited()
            assert (await call(key, "bioSave", bio=" Yeni "))[0] == 200
            app.edit.assert_awaited_once_with(description="Yeni")
            app.edit.side_effect = discord.HTTPException(Obj(status=500, reason=""), "x")
            assert (await call(key, "bioSave", bio="z"))[0] == 400
            rows = store.db.execute("SELECT setting,value FROM panel_history").fetchall()
            assert rows == [("presence", "10 ekran · 1 dakikada bir"), ("bio", "Güncellendi")]
            assert audit.await_count == 2
            bot.allowed.add(2)
            assert (await call(key, "presence"))[0] == 400

    asyncio.run(exercise())
