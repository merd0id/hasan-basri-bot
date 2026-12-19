from cogs.arena import resolve


def test_elimination():
    assert resolve([1, 2, 3, 4], {1: 0, 2: 2, 3: 1, 4: 1}) == ([1], [3, 4])
    for move in range(3):
        assert resolve([1, 2], {1: move, 2: (move + 1) % 3}) == ([2], [])
