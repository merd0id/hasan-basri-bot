from database.modules import balance
from database.release import credit
from database.rewards import badges, series, weekly
from database.store import Store


# Yedi günlük seri ödülünü, rozeti ve ara verilince sıfırlanmayı sınar.
# Kullandığı: database.store.Store, database.modules.balance, database.rewards.badges,
# database.rewards.series.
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


# Haftalık sandığın sunucu başına yalnızca bir kez açıldığını doğrular.
# Kullandığı: database.store.Store, database.release.credit, database.rewards.weekly,
# database.modules.balance.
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


# Profil çerçevelerinin birbirinden farklı ve doğru boyutta çizildiğini sınar.
# Kullandığı: services.cards.profile_card.
def test_profile_frames():
    from PIL import Image

    from services.cards import profile_card

    data = [
        profile_card("İ" * 32, 160, 7, ["Sadık", "İlk zafer"], "lav", f)
        for f in ("buz", "altın", "neon", "yok")
    ]
    assert len({buf.getvalue() for buf in data}) == 4
    for buf in data:
        with Image.open(buf) as img:
            assert img.size == (960, 340)


# Profil çubuğundaki seviye ilerlemesinin sınır değerlerini doğrular.
# Kullandığı: services.ranking.level_progress.
def test_profile_xp_thresholds():
    from services.ranking import level_progress

    assert level_progress(0) == (0, 100)
    assert level_progress(99) == (99, 100)
    assert level_progress(100) == (0, 300)
    assert level_progress(187) == (87, 300)
    assert level_progress(400) == (0, 500)
