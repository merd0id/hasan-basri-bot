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
