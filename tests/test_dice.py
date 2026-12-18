import asyncio
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock

import pytest
from PIL import Image

from cogs.arcade import DICE, play, show_game
from database.modules import balance
from database.store import Denied, Store


@pytest.mark.parametrize("face", range(1, 7))
@pytest.mark.parametrize("pick", ["tek", "çift"])
def test_roll(monkeypatch, face, pick):
    db = Store(":memory:").db
    balance(db, 1, 2, True)
    play(db, 1, 2, "zar")
    with pytest.raises(Denied):
        play(db, 1, 2, text="yanlış")
    monkeypatch.setattr("cogs.arcade.secrets.randbelow", lambda n: face - 1)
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
        first = (i.response.edit_message if update else i.response.send_message).call_args.kwargs
        assert first["view"] is None
        if files:
            gif = first["attachments"][0] if update else first["file"]
            assert gif.fp.name == str(DICE / f"die-{turn.face}.gif")
            final = i.edit_original_response.call_args.kwargs["embed"]
        else:
            i.edit_original_response.assert_not_called()
            final = first["embed"]
        assert f"Zar {turn.face} geldi" in final.description
        db.close()

    asyncio.run(exercise())


def test_assets():
    for face in range(1, 7):
        with Image.open(DICE / f"die-{face}.gif") as clip:
            assert clip.n_frames == 33 and "loop" not in clip.info
            clip.seek(32)
            assert clip.size == (480, 240)
