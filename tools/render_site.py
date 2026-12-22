"""Tanıtım sitesinin kart, para ve maskot görsellerini botun kendi çizim kodundan üret.

Madeni para dokusu için numpy gerekir (render_coin.py ile aynı).
Panel ekran görüntüleri (panel-*.webp) elle alınır, bu betik onlara dokunmaz.
"""

from datetime import date, timedelta
from io import BytesIO
from pathlib import Path

from PIL import Image

from services import cards, social_cards
from services.bracket_card import bracket_card
from services.member_colors import palette_png
from tools.render_coin import make_face

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "services/site/gallery"
MASCOT = ROOT / "docs/assets/hasan-basri.png"


def save(name, source, width=None):
    """Kartı WebP olarak yaz. Hareketli kartların bütün kareleri korunur."""
    with Image.open(BytesIO(source) if isinstance(source, bytes) else source) as image:
        if getattr(image, "n_frames", 1) > 1:
            image.save(OUT / f"{name}.webp", save_all=True, quality=80, method=6)
            return
        image = image.convert("RGBA" if image.mode in ("RGBA", "P") else "RGB")
        if width and image.width > width:
            image = image.resize(
                (width, round(image.height * width / image.width)), Image.Resampling.LANCZOS
            )
        image.save(OUT / f"{name}.webp", quality=84, method=6)


def raw(buffer):
    """Kart üreticileri bayt veya bellek dosyası döndürebilir."""
    return buffer if isinstance(buffer, bytes) else buffer.getvalue()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    photo = MASCOT.read_bytes()
    save("mascot", photo, 1000)
    with Image.open(MASCOT) as image:
        image.convert("RGB").resize((96, 96), Image.Resampling.LANCZOS).save(
            OUT / "icon.png", optimize=True
        )
    for kind in ("yazi", "tura"):
        face = make_face(kind).resize((400, 400), Image.Resampling.LANCZOS)
        face.save(OUT / f"coin-{kind}.webp", quality=88, method=6)
    profile = cards.profile_card(
        "Hasan Basri", 4820, 7, ["İlk adım", "Takım", "Seri"], "galaksi", "neon", 12450, photo, True
    )
    save("kart-profil", raw(profile))
    save("kart-cuzdan", raw(cards.wallet_card(12450, 126, 79)))
    save("kart-seviye", raw(social_cards.rank_card("Hasan Basri", 18420, "#3", photo, "okyanus")))
    save(
        "kart-siralama",
        raw(
            social_cards.leaderboard_card(
                "Haftanın sıralaması",
                "Ses süresi",
                [
                    ("#1", "Deniz", "14 sa 20 dk", None, False),
                    ("#2", "Ada", "12 sa 5 dk", None, False),
                    ("#3", "Kerem", "11 sa 48 dk", None, True),
                    ("#4", "Elif", "9 sa 31 dk", None, False),
                    ("#5", "Baran", "8 sa 2 dk", None, False),
                ],
            )
        ),
    )
    save("kart-terfi", raw(social_cards.promotion_card("Ada", 11, 12, 12650)))
    names = dict(
        enumerate(["Deniz", "Ada", "Kerem", "Elif", "Baran", "Zeynep", "Mira", "Atlas"], 1)
    )
    rounds = [[(1, 2, 1), (3, 4, 4), (5, 6, 6), (7, 8, 7)], [(1, 4, 1), (6, 7, None)]]
    save("kart-turnuva", raw(bracket_card("Cuma gecesi kupası", rounds, names)))
    end = date(2026, 12, 20)
    days = [end - timedelta(days=n) for n in reversed(range(7))]
    chart = cards.activity_chart(days, [412, 380, 455, 498, 690, 812, 744], "Mesaj")
    save("kart-grafik", raw(chart))
    save("kart-renkler", raw(palette_png()))


if __name__ == "__main__":
    main()
