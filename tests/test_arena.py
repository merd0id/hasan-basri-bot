from cogs.arena import resolve


def test_elimination():
    assert resolve([1, 2, 3, 4], {1: 0, 2: 2, 3: 1, 4: 1}) == ([1], [3, 4])
    for move in range(3):
        assert resolve([1, 2], {1: move, 2: (move + 1) % 3}) == ([2], [])


def test_votes():
    from cogs.board import vote
    from database.store import Store

    db = Store(":memory:").db
    for value in (1, 1, 2):
        assert vote(db, 1, 2, 3, 4, "idea", value) == {value: 1}
    assert vote(db, 1, 2, 3, 4, "idea", 0) == {}
    assert vote(db, 1, 2, 3, 4, "star", 1) == {1: 1}
    assert vote(db, 1, 3, 3, 5, "star", 1) == {1: 1}
    db.close()


def test_full_tournament():
    import asyncio
    from types import SimpleNamespace as Obj
    from unittest.mock import AsyncMock

    import pytest

    from cogs.arena import Match
    from database.store import Denied, Store

    async def run():
        s = Store(":memory:")
        match = Match(1, 4)

        async def press(uid, choice):
            button = match.children[choice]
            i = Obj(
                guild=Obj(id=1),
                guild_id=1,
                client=Obj(allowed={1}, store=s),
                user=Obj(id=uid),
                data={"custom_id": button.custom_id},
                response=AsyncMock(),
            )
            await button.callback(i)

        for uid in [2, 3, 4]:
            await press(uid, 0)
        a, b, c, d = match.players
        await press(a, 1)
        with pytest.raises(Denied):
            await press(a, 0)
        await press(b, 0)
        await press(c, 2)
        await press(d, 2)
        assert match.players == [c, d]
        await press(c, 1)
        await press(d, 2)
        assert match.players == [a, d]
        await press(a, 0)
        await press(d, 2)
        assert match.is_finished()
        assert s.db.execute("SELECT guild,user,points FROM arena").fetchall() == [(1, a, 3)]
        s.db.close()

    asyncio.run(run())
