import asyncio
from io import BytesIO
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, Mock

import discord
import pytest
from PIL import Image, ImageColor

from cogs.ranks import Leaderboard, Ranks
from database.store import Store
from services.ranking import Score, today
from services.social_cards import ACCENT, TRACK, leaderboard_card, number, rank_card


def pixel(card, point):
    with Image.open(card) as image:
        return image.convert("RGB").getpixel(point)


def interaction(store, attach=True):
    member = Obj(id=1, display_name="Gökçe 🎮", mention="<@1>")
    guild = Obj(id=1, get_member={1: member}.get)
    return Obj(
        user=member,
        guild=guild,
        guild_id=1,
        client=Obj(store=store, allowed={1}),
        command=Obj(name="seviye", qualified_name="seviye"),
        extras={},
        app_permissions=discord.Permissions(attach_files=attach),
        response=AsyncMock(),
        followup=AsyncMock(),
        edit_original_response=AsyncMock(),
        delete_original_response=AsyncMock(),
    )


@pytest.fixture
def store():
    value = Store(":memory:")
    yield value
    value.db.close()


def test_rank_bar_follows_progress():
    # İkinci seviye 100 ile 400 XP arasındadır. 250 XP çubuğu yarıya kadar doldurur.
    assert pixel(rank_card("Ada", 250, "#1"), (400, 214)) == ImageColor.getrgb(ACCENT)
    assert pixel(rank_card("Ada", 250, "#1"), (700, 214)) == ImageColor.getrgb(TRACK)
    assert pixel(rank_card("Ada", 100, "#1"), (275, 214)) == ImageColor.getrgb(TRACK)
    rim = rank_card("Ada", 250, "#1", colors={"bar": "#FF00FF"})
    assert pixel(rim, (560, 194)) == (255, 0, 255)


def test_photo_and_broken_photo():
    source = BytesIO()
    Image.new("RGB", (128, 128), "#FF0000").save(source, "PNG")
    assert pixel(rank_card("Ada", 5, "#1", source.getvalue()), (130, 141)) == (255, 0, 0)
    assert pixel(rank_card("🎮", 5, "—", b"bozuk"), (60, 141)) == ImageColor.getrgb(TRACK)


@pytest.mark.parametrize("theme", [None, "lav", "yok"])
def test_extreme_values(theme):
    with Image.open(rank_card("W" * 32, 10**12, "#123456", theme=theme)) as image:
        assert image.size == (934, 282)
    rows = [("#1234567", "W" * 32, "123456789 puanlı mesaj", None, True)] * 10
    with Image.open(leaderboard_card("Başlık", "Tarih", rows)) as image:
        assert image.size == (934, 880)


def test_number_never_rounds_up():
    assert [number(v) for v in (0, 9999, 10000, 12399, 999999, 1500000)] == [
        "0",
        "9.999",
        "10B",
        "12,3B",
        "999,9B",
        "1,5M",
    ]


@pytest.mark.parametrize("attach", [True, False])
def test_level_reply(store, attach):
    async def exercise():
        i = interaction(store, attach)
        ranks = Ranks(Obj(store=store, allowed={1}))
        ranks.refresh = Mock()
        await Ranks.profile.callback(ranks, i)
        sent = i.followup.send.await_args.kwargs
        assert ("file" in sent, "embed" in sent) == (attach, not attach)
        if attach:
            assert "Seviye 1" in sent["file"].description

    asyncio.run(exercise())


@pytest.mark.parametrize("failure", [False, True])
def test_leaderboard_picture(store, monkeypatch, failure):
    async def exercise():
        i = interaction(store)
        if failure:
            monkeypatch.setattr("cogs.ranks.leaderboard_card", Mock(side_effect=OSError()))
        view = Leaderboard(i, [Score(n, 10) for n in range(1, 13)], "week", "xp", today())
        await view.next_page.callback(i)
        i.response.defer.assert_awaited_once()
        sent = i.edit_original_response.await_args.kwargs
        if failure:
            assert sent["attachments"] == [] and "<@11>" in sent["embed"].description
        else:
            (file,) = sent["attachments"]
            assert sent["embed"].image.url == f"attachment://{file.filename}"
            assert "<@11>" not in sent["embed"].description

    asyncio.run(exercise())


@pytest.mark.parametrize("attach", [True, False])
def test_leaderboard_command(store, attach):
    async def exercise():
        i = interaction(store, attach)
        ranks = Ranks(Obj(store=store, allowed={1}))
        ranks.refresh = Mock()
        ranks.data.scores = Mock(return_value=[Score(1, 10)])
        await Ranks.leaderboard.callback(ranks, i)
        if attach:
            assert i.followup.send.await_args.kwargs["file"].filename == "siralama.png"
        else:
            assert "<@1>" in i.response.send_message.await_args.kwargs["embed"].description

    asyncio.run(exercise())
