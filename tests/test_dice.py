import asyncio
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock

import pytest
from PIL import Image, ImageChops, ImageStat

from cogs.arcade import Arcade
from cogs.casino import DICE
from database.modules import balance
from database.store import Store
from services.cards import wallet_card


# Zar animasyonlarının tekrar etmediğini ve son karesinin sabit görselle aynı olduğunu sınar.
def test_assets():
    for face in range(1, 9):
        with Image.open(DICE / f"die-{face}.gif") as clip:
            assert clip.n_frames == 56 and "loop" not in clip.info
            clip.seek(55)
            assert clip.size == (360, 360)
            with Image.open(DICE / f"die-{face}.png") as still:
                diff = ImageChops.difference(still.convert("RGB"), clip.convert("RGB"))
                assert max(ImageStat.Stat(diff).mean) < 2


# Cüzdan kartının boş ve çok büyük sayılarla çizilebildiğini doğrular.
# Kullandığı: services.cards.wallet_card.
@pytest.mark.parametrize("amount,games,wins", [(0, 0, 0), (1234567890123456789, 200, 199)])
def test_wallet_image(amount, games, wins):
    with Image.open(wallet_card(amount, games, wins)) as card:
        assert card.size == (1000, 442)
        card.verify()


# Cüzdanın günlük ödül durumunu görselli ve görselsiz doğru gösterdiğini sınar.
# Kullandığı: database.store.Store, database.modules.balance.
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

    # Cüzdanı açıp günlük ödül satırını döndürür.
    # Çağıran: test_wallet_daily_status.
    # Kullandığı: cogs.arcade.Arcade.wallet, cogs.arcade.Arcade.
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
        assert "23 saat 59 dakika kaldı" in message or "24 saat 00 dakika kaldı" in message
        assert f"<t:{claimed + 86400}:f>" in message
        db.execute("UPDATE wallet SET daily=unixepoch()-86400 WHERE guild=1")
        assert "hazır" in status()
        assert balance(db, 1, 2)[0] == 50
    finally:
        db.close()
