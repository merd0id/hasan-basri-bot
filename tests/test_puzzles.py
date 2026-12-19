import asyncio
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock

import pytest

from cogs.arcade import Arcade
from database.modules import balance
from database.store import Denied, Store
from services.games import move, new_game, play


@pytest.mark.parametrize("difficulty", ["kolay", "orta", "zor"])
def test_sudoku(difficulty):
    game = new_game("sudoku", difficulty)
    answer = game["solution"]
    for j in range(9):
        assert len(set(answer[j * 9 : j * 9 + 9])) == len(set(answer[j::9])) == 9
    for k, cell in enumerate(game["cells"]):
        if not cell:
            _, won = move(game, f"{1 + k // 9} {1 + k % 9} {answer[k]}")
    assert won


@pytest.mark.parametrize("n", [3, 5])
def test_xox(n):
    game = new_game("xox" if n == 3 else "xox5")
    move(game)
    k = 2 if n == 3 else 3
    game["cells"][:k] = ["X"] * k
    assert move(game, str(k + 1))[1]


def test_bigger_grid_and_coin():
    game = new_game("mayın10")
    game["mines"] = list(range(1, 17))
    assert "100" in move(game)[0]
    assert move(game, "100")[1] is None
    with pytest.raises(Denied):
        move(game, "101")
    game = new_game("para")
    result = move(game, "yazı")
    assert result[1] == (game["coin"] == "Y")


def test_daily_quest_and_dice(monkeypatch):
    store = Store(":memory:")
    db = store.db
    balance(db, 1, 2, True)
    monkeypatch.setattr("services.games.secrets.randbelow", lambda n: 2)
    for _ in range(3):
        turn = play(db, 1, 2, "iki-zar", "6")
        assert turn.face == turn.second == 3 and turn.won
    monkeypatch.setattr("cogs.arcade.module", lambda i, key: store)
    monkeypatch.setattr("cogs.arcade.reply", AsyncMock())
    i = Obj(guild_id=1, user=Obj(id=2))
    for _ in range(2):
        asyncio.run(Arcade.quest.callback(None, i))
    assert balance(db, 1, 2) == (90, 3, 3)
    db.close()
