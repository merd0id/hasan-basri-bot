import pytest
from PIL import Image

from database.modules import balance
from database.store import Denied, Store
from services import games, operations
from services.casino_art import animation


# Oyunlarda bahis ile ödemenin bakiyeye doğru yansıdığını ve animasyonun üretildiğini sınar.
# Kullandığı: database.store.Store, database.modules.balance, services.games.play,
# services.casino_art.animation.
@pytest.mark.parametrize("kind", ["slot", "çark", "poker"])
def test_round(kind):
    db = Store(":memory:").db
    start = balance(db, 1, 2, True)[0]
    turn = games.play(db, 1, 2, kind, "oyna", stake=5)
    assert balance(db, 1, 2)[0] == start - 5 + turn.payout
    with Image.open(animation(turn)) as im:
        assert im.n_frames > 1
    db.close()


# Bahis üst sınırının coin harcanmadan uygulandığını ve sunucuya özgü kaldığını sınar.
# Kullandığı: database.store.Store, database.modules.balance, services.operations.update,
# database.store.Denied, services.games.play ve 1 yer daha.
def test_cap():
    store = Store(":memory:")
    db = store.db
    start = balance(db, 1, 2, True)[0]
    operations.update(store, 1, 42, dict(operations.DEFAULTS, casino_cap=4))
    with pytest.raises(Denied, match="sınır"):
        games.play(db, 1, 2, "slot", "oyna", stake=5)
    assert balance(db, 1, 2)[0] == start
    assert operations.settings(store, 2) == operations.DEFAULTS
    db.close()


# Pokerde asla başlayan küçük sıralı rengin tanındığını doğrular.
# Kullandığı: services.games.poker.
def test_low_ace():
    assert games.poker(["A♠", "2♠", "3♠", "4♠", "5♠"]) == ("Sıralı renk", 50)
