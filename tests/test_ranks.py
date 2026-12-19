from datetime import date, datetime
from types import SimpleNamespace as Obj
from unittest.mock import patch

import discord
import pytest
from PIL import Image

from cogs.ranks import Ranks, board, eligible, summary_pages
from core.permissions import safe_role
from database.store import Denied, Store
from services.cards import render
from services.ranking import LOCAL, Ranking, Score, bounds, level, placement, streak


@pytest.fixture
def data():
    store = Store(":memory:")
    yield Ranking(store)
    store.db.close()


def test_midnight_and_outage(data):
    now = int(datetime(2026, 12, 31, 23, 59, 30, tzinfo=LOCAL).timestamp())
    data.update_voice(1, {1, 2}, now)
    data.update_voice(1, {1, 2}, now + 60)
    data.update_voice(1, set(), now + 500)
    for year in (2026, 2027):
        rows = data.scores(1, "year", date(year, 1, 1))
        assert [(s.seconds, s.xp) for s in rows] == [(30, 1), (30, 1)]
    assert data.scores(1)[0].seconds == 60


def test_calendar():
    assert bounds("week", date(2027, 1, 1)) == (date(2026, 12, 28), date(2027, 1, 4))
    assert bounds("month", date(2024, 2, 29)) == (date(2024, 2, 1), date(2024, 3, 1))
    assert streak([date(2024, 2, 28), date(2024, 2, 29), date(2024, 3, 1), date(2024, 3, 5)]) == 3


def test_restart_and_message_limit(data):
    assert data.message(1, 5, 10, 100)
    other = Ranking(data.store)
    assert not other.message(1, 5, 11, 144)
    assert other.message(1, 5, 11, 145)
    assert not other.message(1, 5, 11, 400)
    assert other.scores(1)[0].xp == 20
    assert not other.scores(2)


def test_ties_and_level():
    scores = [Score(1, 10), Score(2, 10), Score(3, 5)]
    assert [placement(scores, s) for s in scores] == ["#1", "#1", "#3"]
    assert [level(xp) for xp in (0, 99, 100, 399, 400)] == [1, 1, 2, 2, 3]
    assert board(scores, "xp").count("#1") == 2


def test_eligible():
    def human(uid):
        return Obj(
            id=uid, bot=False, voice=Obj(afk=False, suppress=False, deaf=False, self_deaf=False)
        )

    room = Obj(members=[human(1), human(2), human(3)])
    room.members[2].bot = True
    assert eligible(room) == {1, 2}
    room.members[0].voice.self_deaf = True
    assert not eligible(room)


def test_repeated_text_and_channel(data):
    ranks = Ranks(Obj(store=data.store))
    message = Obj(
        webhook_id=None,
        channel=Obj(id=11, guild=Obj(id=1)),
        guild=Obj(id=1),
        type=discord.MessageType.default,
        is_system=lambda: False,
        author=Obj(id=8),
        id=1,
        content="Selam ekip",
    )
    with patch("services.ranking.time.time", return_value=100):
        ranks.credit_message(message)
    message.id = 2
    message.content = "SELAM    EKİP"
    with patch("services.ranking.time.time", return_value=200):
        ranks.credit_message(message)
        message.content = "https://example.com"
        ranks.credit_message(message)
        data.store.put(1, "rank_off:11", 1)
        message.content = "Nasılsınız?"
        ranks.credit_message(message)
    assert data.scores(1)[0].xp == 10


def test_summary():
    days = {date(2026, 12, 18): Score(123, 10, 90, 1)}
    score = next(iter(days.values()))
    pages = summary_pages(Obj(display_name="Gökçe"), score, "#1", 2026, days)
    assert len(pages) == 4 and "Aralık" in pages[2].description
    assert Image.open(render("Gökçe", score, "#1", 2026, days)).size == (960, 1280)


def test_audit_read_only_moderator():
    role = Obj(
        is_default=lambda: False,
        managed=False,
        permissions=discord.Permissions(view_audit_log=True),
    )
    guild = Obj(channels=[])
    safe_role(guild, role, moderator=True)
    with pytest.raises(Denied):
        safe_role(guild, role)
    role.permissions.kick_members = True
    with pytest.raises(Denied):
        safe_role(guild, role, moderator=True)


def test_palette_and_activity_graph():
    from datetime import timedelta

    from services.cards import activity_chart

    with Image.open(render("Ada", Score(1, 5), 1, colors={"bar": "#FF00FF"})) as img:
        assert img.convert("RGB").getpixel((90, 457)) == (255, 0, 255)
        red, green, blue = img.convert("RGB").getpixel((90, 470))
        assert red > green > blue
    for length in (7, 30):
        dates = [date(2026, 12, 1) + timedelta(days=k) for k in range(length)]
        with Image.open(activity_chart(dates, [0] * length, "XP")) as img:
            assert img.size == (1000, 490)


def test_xp_gradient():
    from services.cards import xp_color

    assert xp_color(0) == (246, 48, 61)
    assert xp_color(0.5) == (255, 206, 37)
    assert xp_color(1) == (24, 220, 108)
