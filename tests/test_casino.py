import asyncio

import pytest
from PIL import Image

from cogs.casino import Table
from database.modules import balance
from database.store import Denied, Store
from services import games
from services.casino_art import animation


# Zar sonuçlarının dengeli olduğunu, görsel ve ödemenin aynı sonuca ait olduğunu sınar.
# Kullandığı: services.games.instant.
def test_corners(monkeypatch):
    assert len(set(games.CORNERS)) == 8
    assert sum(sum(f) % 2 for f in games.CORNERS) == 4
    for j, faces in enumerate(games.CORNERS):
        monkeypatch.setattr(games.secrets, "randbelow", lambda n, k=j: k)
        turn = games.instant("zar", "tek", 20)
        assert turn.asset == f"die-{j + 1}"
        assert turn.payout == 40 * (sum(faces) % 2)


# Rulet sayılarını, bütün bahis ödemelerini ve düğmelerin Discord sınırını doğrular.
# Kullandığı: services.games.roulette, services.games.color, services.casino_art.animation,
# services.games.instant.
def test_wheel():
    assert sorted(games.WHEEL) == list(range(37))
    for pick in (*games.COLORS, *games.OUTSIDE, *games.RANGES, "0", "36"):
        assert sum(games.roulette(pick, n) for n in range(37)) == 36
    assert games.roulette("yeşil", 0) == 36
    assert games.color(1) == "kırmızı" and games.color(2) == "siyah"
    with Image.open(animation(games.instant("rulet", "0", 5))) as image:
        assert image.n_frames > 20

    # Rulet masasında bütün bahislerin bulunduğunu ve satırlara sığdığını denetler.
    # Çağıran: test_wheel.
    # Kullandığı: cogs.casino.Table, services.games.roulette.
    async def check():
        buttons = Table(5, "rulet").children
        assert {b.label for b in buttons} >= set(games.OUTSIDE)
        assert all(sum(b.row == row for b in buttons) <= 5 for row in range(5))
        assert all(games.roulette(k, 0) == 0 for k in games.OUTSIDE)

    asyncio.run(check())


# Yirmi bir elinde bahsin bir kez alındığını, gizli kartın saklandığını ve eski hamlenin
# reddedildiğini sınar.
# Kullandığı: database.store.Store, database.modules.balance, database.store.Denied,
# services.games.play, services.casino_art.animation ve 1 yer daha.
def test_hand(monkeypatch):
    db = Store(":memory:").db
    balance(db, 1, 2, True)
    monkeypatch.setattr(
        games,
        "deal",
        lambda stake: {
            "kind": "blackjack",
            "stake": stake,
            "player": ["5♥", "6♣"],
            "dealer": ["9♠", "7♦"],
            "deck": ["2♣", "8♥"],
        },
    )
    with pytest.raises(Denied):
        games.play(db, 1, 2, "rulet", "37", stake=20)
    assert balance(db, 1, 2)[0] == 50
    t = games.play(db, 1, 2, "blackjack", stake=20)
    assert games.play(db, 1, 2) == t and "7♦" not in t.message
    with Image.open(animation(t)) as im:
        assert im.n_frames > 5
    u = games.play(db, 1, 2, text="kart", token=t.token)
    with pytest.raises(Denied):
        games.play(db, 1, 2, text="dur", token=t.token)
    assert balance(db, 1, 2)[0] == 30
    assert games.play(db, 1, 2, text="dur", token=u.token).payout == 40
    with pytest.raises(Denied):
        games.play(db, 1, 2, text="dur", token=u.token)
    assert balance(db, 1, 2)[0] == 70
    assert games.score(["A♥", "A♣", "K♠"]) == 12
    db.close()


# Para animasyonunun tekrar etmeden doğru yüzde durduğunu sınar.
def test_coin_landing():

    from cogs.casino import DICE

    for key in "YT":
        with Image.open(DICE / f"coin-{key}.gif") as gif:
            assert "loop" not in gif.info and gif.n_frames >= 70
            gif.seek(gif.n_frames - 1)
            with Image.open(DICE / f"coin-{key}-final.png") as still:
                assert still.format == "PNG" and still.n_frames == 1
                assert still.size == gif.size
                assert still.convert("RGB").tobytes() == gif.convert("RGB").tobytes()
            # 1 rakamının koyu dikey gövdesi, ay yıldız yüzünde açık altın zemin.
            assert (gif.convert("L").getpixel((180, 141)) < 135) == (key == "Y")


# Oyun seçimine göre yalnızca geçerli tahminlerin önerildiğini doğrular.
# Kullandığı: cogs.casino.Casino.predictions, cogs.casino.Casino.
def test_coin_choices():
    from types import SimpleNamespace

    from cogs.casino import Casino

    for game, expected in (("yazı-tura", ["yazı", "tura"]), ("zar", ["tek", "çift"]), (None, [])):
        i = SimpleNamespace(namespace=SimpleNamespace(oyun=game))
        assert [c.value for c in asyncio.run(Casino().predictions(i, ""))] == expected


# Animasyondan sonra aynı sonucun sabit görselinin gösterildiğini sınar.
# Kullandığı: services.games.Turn, database.store.Store, cogs.casino.show.
@pytest.mark.parametrize("asset", ["coin-Y", "coin-T", "die-1", "wheel-17"])
def test_result_replaces_spin(monkeypatch, asset):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from cogs.casino import DICE, show

    monkeypatch.setattr(asyncio, "sleep", AsyncMock())
    edits = []

    # Gösterilen dosyaları kaydeder, test animasyon ve sonuç sırasını buradan okur.
    # Çağıran: test_result_replaces_spin.
    async def edit(*, embed, attachments, view):
        (file,) = attachments
        edits.append((embed.image.url, file.fp.read()))

    interaction = SimpleNamespace(
        response=SimpleNamespace(defer=AsyncMock()),
        guild_id=1,
        user=SimpleNamespace(id=2),
        app_permissions=SimpleNamespace(attach_files=True),
        edit_original_response=edit,
    )
    coin = asset.startswith("coin")
    wheel = asset.startswith("wheel")
    turn = games.Turn("rulet" if wheel else "para" if coin else "zar", "Sonuç", 5, 10, asset)
    db = Store(":memory:").db
    asyncio.run(show(interaction, turn, db, "tek"))
    db.close()
    if wheel:
        from io import BytesIO

        assert [url for url, _ in edits] == ["attachment://spin.gif", "attachment://result.png"]
        with Image.open(BytesIO(edits[0][1])) as gif, Image.open(BytesIO(edits[1][1])) as still:
            assert "loop" not in gif.info
            gif.seek(gif.n_frames - 1)
            assert gif.convert("RGB").tobytes() == still.convert("RGB").tobytes()
        asyncio.sleep.assert_awaited_once_with(7.2)
        return
    suffix = "-final.png" if coin else ".png"
    assert edits == [
        ("attachment://spin.gif", (DICE / f"{asset}.gif").read_bytes()),
        ("attachment://result.png", (DICE / (asset + suffix)).read_bytes()),
    ]


# Varsayılan bahsi ve tekrar düğmesinin yalnızca bir kez oynattığını sınar.
# Kullandığı: database.store.Store, database.modules.balance.
def test_default_and_replay(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from cogs import casino

    db = Store(":memory:").db
    balance(db, 1, 2, True)
    monkeypatch.setattr(casino, "module", lambda *_: SimpleNamespace(db=db))
    monkeypatch.setattr(games.secrets, "randbelow", lambda n: 0)
    i = SimpleNamespace(
        guild_id=1,
        user=SimpleNamespace(id=2),
        app_permissions=SimpleNamespace(attach_files=False),
        response=AsyncMock(),
        edit_original_response=AsyncMock(return_value=SimpleNamespace(id=101)),
    )

    # Oyunu açıp tekrar ve tahmin değiştirme düğmelerini sırayla kullanır.
    # Çağıran: test_default_and_replay.
    # Kullandığı: cogs.casino.Casino.casino, cogs.casino.Casino, database.modules.balance,
    # database.store.Denied.
    async def run():
        assert not casino.Casino.casino.parameters[1].required
        await casino.Casino.casino.callback(casino.Casino(), i, oyun="zar", tahmin="tek")
        result = i.edit_original_response.await_args.kwargs
        assert result["embed"].fields[0].value == "5 Basri Coin"
        assert result["embed"].fields[2].value == f"{balance(db, 1, 2)[0]} Basri Coin"
        button = next(b for b in result["view"].children if b.label.startswith("Tekrar"))
        await button.callback(i)
        with pytest.raises(Denied):
            await button.callback(i)
        assert balance(db, 1, 2)[1] == 2
        latest = i.edit_original_response.await_args.kwargs
        await next(b for b in latest["view"].children if b.label == "Tahmini değiştir").callback(i)
        assert i.response.edit_message.await_args.kwargs["attachments"] == []
        assert balance(db, 1, 2)[1] == 2

    asyncio.run(run())
    db.close()


# Süresi dolan elin kaybının geçmişe tek kez yazıldığını doğrular.
# Kullandığı: database.store.Store, database.modules.balance, services.games.play.
def test_expired_hand_once():
    db = Store(":memory:").db
    balance(db, 1, 2, True)
    db.execute("""INSERT INTO games VALUES(1,2,'{"kind":"blackjack","stake":5}',1)""")
    games.play(db, 1, 2)
    games.play(db, 1, 2)
    assert balance(db, 1, 2)[:2] == (50, 1)
    assert db.execute("SELECT net FROM casino_history").fetchall() == [(-5,)]


# Her rulet sayısında topun çarktaki doğru yuvada durduğunu sınar.
# Kullandığı: services.wheel_render.render_spin.
def test_all_pockets(monkeypatch):
    import math

    from services import wheel_render as wheel

    positions = []

    # Gerçek kare çizmeden çark ve top konumlarını kaydeder, testi hızlandırır.
    # Kullanan: test_all_pockets.
    class Probe:
        # Verilen açı ve top konumunu saklayıp küçük boş kare döndürür.
        def frame(self, angle, ball):
            positions.append((angle, ball))
            return Image.new("RGB", (4, 4), "white")

    monkeypatch.setattr(wheel, "Renderer", Probe)
    for number in range(37):
        wheel.render_spin(number)
        for angle, (theta, radius, height) in positions[-2:]:
            slot = int(((theta - angle) % math.tau) / wheel.DELTA)
            assert games.WHEEL[slot] == number
            assert radius == pytest.approx(0.55) and height == 0


# Rulet masasının ilk açılışta ve düzenlemede görselle geldiğini doğrular.
def test_table_preview(monkeypatch):
    from types import SimpleNamespace

    from cogs import casino

    calls = []

    # Ekrana gönderilen dosyanın geçerli masa görseli olduğunu denetler.
    # Çağıran: test_table_preview.
    async def capture(i, **data):
        calls.append(data)
        assert data["embed"].image.url == "attachment://rulet.png"
        file = data["file"] if "file" in data else data["attachments"][0]
        assert file.fp.read(4) == b"\x89PNG"

    monkeypatch.setattr(casino, "personal", capture)
    i = SimpleNamespace(app_permissions=SimpleNamespace(attach_files=True))

    # Masayı önce yeni ekran, sonra düzenleme olarak açar.
    # Çağıran: test_table_preview.
    # Kullandığı: cogs.casino.open_table.
    async def run():
        await casino.open_table(i, 5, "rulet", 50)
        await casino.open_table(i, 5, "rulet", 50, edit=True)

    asyncio.run(run())
    assert [c["mode"] for c in calls] == ["send", "edit"]
