import asyncio

import pytest
from PIL import Image

from cogs.casino import Table
from database.modules import balance
from database.store import Denied, Store
from services import games
from services.casino_art import animation


def test_corners(monkeypatch):
    assert len(set(games.CORNERS)) == 8
    assert sum(sum(f) % 2 for f in games.CORNERS) == 4
    for j, faces in enumerate(games.CORNERS):
        monkeypatch.setattr(games.secrets, "randbelow", lambda n, k=j: k)
        turn = games.instant("zar", "tek", 20)
        assert turn.asset == f"die-{j + 1}"
        assert turn.payout == 40 * (sum(faces) % 2)


def test_wheel():
    assert sorted(games.WHEEL) == list(range(37))
    for pick in (*games.COLORS, *games.RANGES, "0", "36"):
        assert sum(games.roulette(pick, n) for n in range(37)) == 36
    assert games.roulette("yeşil", 0) == 36
    assert games.color(1) == "kırmızı" and games.color(2) == "siyah"
    with Image.open(animation(games.instant("rulet", "0", 5))) as image:
        assert image.n_frames > 20

    async def check():
        assert len(Table(5, "rulet").children) == 10

    asyncio.run(check())


def test_hand(monkeypatch):
    db = Store(":memory:").db
    balance(db, 1, 2, True)
    monkeypatch.setattr(
        games,
        "deal",
        lambda stake: {
            "kind": "blackjack",
            "stake": stake,
            "player": ["5♥", "6♣"],
            "dealer": ["9♠", "7♦"],
            "deck": ["2♣", "8♥"],
        },
    )
    with pytest.raises(Denied):
        games.play(db, 1, 2, "rulet", "37", stake=20)
    assert balance(db, 1, 2)[0] == 50
    t = games.play(db, 1, 2, "blackjack", stake=20)
    assert games.play(db, 1, 2) == t and "7♦" not in t.message
    with Image.open(animation(t)) as im:
        assert im.n_frames > 5
    u = games.play(db, 1, 2, text="kart", token=t.token)
    with pytest.raises(Denied):
        games.play(db, 1, 2, text="dur", token=t.token)
    assert balance(db, 1, 2)[0] == 30
    assert games.play(db, 1, 2, text="dur", token=u.token).payout == 40
    with pytest.raises(Denied):
        games.play(db, 1, 2, text="dur", token=u.token)
    assert balance(db, 1, 2)[0] == 70
    assert games.score(["A♥", "A♣", "K♠"]) == 12
    db.close()


def test_coin_landing():
    from PIL import ImageChops, ImageStat

    from cogs.casino import DICE

    for key in "YT":
        with Image.open(DICE / f"coin-{key}.gif") as gif:
            assert "loop" not in gif.info and gif.n_frames >= 70
            gif.seek(gif.n_frames - 1)
            with Image.open(DICE / f"coin-{key}-final.png") as still:
                assert still.format == "PNG" and still.n_frames == 1
                assert still.size == gif.size
                assert still.convert("RGB").tobytes() == gif.convert("RGB").tobytes()
            landed = gif.convert("RGB").crop((118, 59, 282, 223)).crop((30, 30, 134, 134))
            errors = {}
            for side in "YT":
                with Image.open(DICE / f"coin-{side}.png") as face:
                    center = face.convert("RGB").resize((164, 164)).crop((30, 30, 134, 134))
                    errors[side] = sum(ImageStat.Stat(ImageChops.difference(center, landed)).mean)
            assert min(errors, key=errors.get) == key


def test_coin_choices():
    from types import SimpleNamespace

    from cogs.casino import Casino

    for game, expected in (("yazı-tura", ["yazı", "tura"]), ("zar", ["tek", "çift"]), (None, [])):
        i = SimpleNamespace(namespace=SimpleNamespace(oyun=game))
        assert [c.value for c in asyncio.run(Casino().predictions(i, ""))] == expected


@pytest.mark.parametrize("asset", ["coin-Y", "coin-T", "die-1"])
def test_result_replaces_spin(monkeypatch, asset):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from cogs.casino import DICE, show

    monkeypatch.setattr(asyncio, "sleep", AsyncMock())
    edits = []

    async def edit(*, embed, attachments, view):
        (file,) = attachments
        edits.append((embed.image.url, file.fp.read()))

    interaction = SimpleNamespace(
        response=SimpleNamespace(defer=AsyncMock()),
        app_permissions=SimpleNamespace(attach_files=True),
        edit_original_response=edit,
    )
    coin = asset.startswith("coin")
    turn = games.Turn("para" if coin else "zar", "Sonuç", 5, 10, asset)
    asyncio.run(show(interaction, turn))
    suffix = "-final.png" if coin else ".png"
    assert edits == [
        ("attachment://spin.gif", (DICE / f"{asset}.gif").read_bytes()),
        ("attachment://result.png", (DICE / (asset + suffix)).read_bytes()),
    ]
