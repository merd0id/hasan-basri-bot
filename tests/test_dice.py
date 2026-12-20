import asyncio
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock

import pytest
from PIL import Image, ImageChops, ImageStat

from cogs.arcade import DICE, Arcade, show_game
from database.modules import balance
from database.store import Denied, Store
from services.cards import wallet_card
from services.games import play


@pytest.mark.parametrize("face", range(1, 7))
@pytest.mark.parametrize("pick", ["tek", "çift"])
def test_roll(monkeypatch, face, pick):
    db = Store(":memory:").db
    balance(db, 1, 2, True)
    play(db, 1, 2, "zar")
    with pytest.raises(Denied):
        play(db, 1, 2, text="yanlış")
    monkeypatch.setattr("services.games.secrets.randbelow", lambda n: face - 1)
    result = play(db, 1, 2, text=pick)
    won = (face % 2 == 1) == (pick == "tek")
    assert result.face == face and result.won == won
    with pytest.raises(Denied):
        play(db, 1, 2, text=pick)
    assert balance(db, 1, 2) == (55 if won else 45, 1, int(won))
    db.close()


@pytest.mark.parametrize(
    "update,files", [(True, True), (False, True), (True, False), (False, False)]
)
def test_dice_delivery(monkeypatch, update, files):
    async def exercise():
        db = Store(":memory:").db
        balance(db, 1, 2, True)
        play(db, 1, 2, "zar")
        turn = play(db, 1, 2, text="tek")
        i = Obj(
            guild_id=1,
            user=Obj(id=2),
            response=AsyncMock(),
            edit_original_response=AsyncMock(),
            app_permissions=Obj(attach_files=files),
        )
        monkeypatch.setattr("cogs.arcade.asyncio.sleep", AsyncMock())
        await show_game(i, db, turn, update=update)
        i.response.defer.assert_awaited_once()
        first, middle, last = i.edit_original_response.await_args_list
        assert "yavaşlıyor" in middle.kwargs["content"]
        assert first.kwargs["view"] is None
        if files:
            assert first.kwargs["attachments"][0].fp.name == str(DICE / f"die-{turn.face}.gif")
            assert last.kwargs["attachments"][0].fp.name == str(DICE / f"die-{turn.face}.png")
        else:
            assert not first.kwargs["attachments"] and not last.kwargs["attachments"]
        assert f"Zar {turn.face} geldi" in last.kwargs["embed"].description
        db.close()

    asyncio.run(exercise())


def test_assets():
    for face in range(1, 7):
        with Image.open(DICE / f"die-{face}.gif") as clip:
            assert clip.n_frames == 56 and "loop" not in clip.info
            clip.seek(55)
            assert clip.size == (360, 360)
            with Image.open(DICE / f"die-{face}.png") as still:
                diff = ImageChops.difference(still.convert("RGB"), clip.convert("RGB"))
                assert max(ImageStat.Stat(diff).mean) < 2


def test_inline_guess(monkeypatch):
    async def exercise():
        store = Store(":memory:")
        db = store.db
        balance(db, 1, 2, True)
        monkeypatch.setattr("cogs.arcade.module", lambda i, key: store)
        monkeypatch.setattr("services.games.secrets.randbelow", lambda n: 3)
        send = AsyncMock()
        monkeypatch.setattr("cogs.arcade.show_game", send)
        i = Obj(guild_id=1, user=Obj(id=2))
        for kind, pick in [("zar", None), ("para", "tek")]:
            with pytest.raises(Denied):
                await Arcade.start.callback(None, i, kind, pick)
        assert balance(db, 1, 2) == (50, 0, 0)
        await Arcade.start.callback(None, i, "zar", "çift", bahis=20)
        assert send.await_args.args[2].face == 4
        assert balance(db, 1, 2) == (70, 1, 1)
        assert not db.execute("SELECT 1 FROM games").fetchone()
        db.close()

    asyncio.run(exercise())


@pytest.mark.parametrize("amount,games,wins", [(0, 0, 0), (1234567890123456789, 200, 199)])
def test_wallet_image(amount, games, wins):
    with Image.open(wallet_card(amount, games, wins)) as card:
        assert card.size == (1000, 442)
        card.verify()


def test_upload_failure(monkeypatch):
    async def exercise():
        db = Store(":memory:").db
        balance(db, 1, 2, True)
        turn = play(db, 1, 2, "zar", "tek")
        i = Obj(
            guild_id=1,
            user=Obj(id=2),
            response=AsyncMock(),
            edit_original_response=AsyncMock(side_effect=[OSError(), None]),
            app_permissions=Obj(attach_files=True),
        )
        await show_game(i, db, turn)
        final = i.edit_original_response.await_args.kwargs
        assert not final["attachments"]
        assert str(turn.face) in final["embed"].description
        assert balance(db, 1, 2)[1] == 1
        db.close()

    asyncio.run(exercise())


@pytest.mark.parametrize("images", [True, False])
def test_wallet_daily_status(monkeypatch, images):
    store = Store(":memory:")
    db = store.db
    monkeypatch.setattr("cogs.arcade.module", lambda i, key: store)
    i = Obj(
        guild_id=1,
        user=Obj(id=2, display_name="Test", display_avatar="https://example.org/avatar.png"),
        response=AsyncMock(),
        edit_original_response=AsyncMock(),
        app_permissions=Obj(attach_files=images),
    )

    def status():
        asyncio.run(Arcade.wallet.callback(None, i))
        result = i.edit_original_response.await_args.kwargs
        assert bool(result["attachments"]) == images
        return result["embed"].fields[0].value

    try:
        balance(db, 3, 2, True)
        assert "hazır" in status()
        assert balance(db, 1, 2)[0] == 0
        balance(db, 1, 2, True)
        claimed = db.execute("SELECT daily FROM wallet WHERE guild=1").fetchone()[0]
        message = status()
        assert f"<t:{claimed + 86400}:R>" in message
        assert f"<t:{claimed + 86400}:f>" in message
        db.execute("UPDATE wallet SET daily=unixepoch()-86400 WHERE guild=1")
        assert "hazır" in status()
        assert balance(db, 1, 2)[0] == 50
    finally:
        db.close()


def test_stake(monkeypatch):
    db = Store(":memory:").db
    balance(db, 1, 2, True)
    monkeypatch.setattr("services.games.secrets.randbelow", lambda n: 0)
    for bad in (0, -1, 51, 100001, 2.5):
        with pytest.raises(Denied):
            play(db, 1, 2, "zar", "tek", stake=bad)
    assert balance(db, 1, 2) == (50, 0, 0)
    play(db, 1, 2, "zar", stake=20)
    assert play(db, 1, 2, text="çift").stake == 20
    assert balance(db, 1, 2) == (30, 1, 0)
    for _ in range(50):
        play(db, 1, 2, "zar", "tek", stake=3)
    with pytest.raises(Denied, match="50 oyun"):
        play(db, 1, 2, "zar", "tek", stake=3)
    assert balance(db, 1, 2) == (180, 51, 50)
    db.close()
