from database.modules import balance
from database.release import credit
from database.rewards import badges, series, weekly
from database.store import Store


def test_bonus_and_reset():
    db = Store(":memory:").db
    for _ in range(7):
        db.execute("UPDATE wallet SET daily=unixepoch()-86400")
        db.execute("UPDATE rewards SET last=unixepoch()-86400")
        balance(db, 1, 2, True)
    assert balance(db, 1, 2)[0] == 400
    assert badges(db, 1, 2) == ["Sadık"]
    db.execute("UPDATE rewards SET last=unixepoch()-172800")
    assert series(db, 1, 2) == (0, 7)
    db.close()


def test_chest_once():
    db = Store(":memory:").db
    for _ in range(5):
        credit(db, 1, 2, 10, "zar")
    for _ in range(3):
        credit(db, 1, 2, 50, "Günlük")
    assert "çıktı" in weekly(db, 1, 2, {"zar"})
    assert "açtın" in weekly(db, 1, 2, {"zar"})
    assert "açtın" not in weekly(db, 2, 2, {"zar"})
    assert balance(db, 1, 2)[0] in (225, 250, 275)
    db.close()
