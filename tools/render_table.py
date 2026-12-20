"""Rulet bahis görselini üretmek için python -m tools.render_table çalıştır."""

from pathlib import Path

from PIL import Image, ImageDraw

from services.cards import font
from services.games import color


def board():
    image = Image.new("RGB", (1376, 536), "#084933")
    d = ImageDraw.Draw(image)
    d.rounded_rectangle((9, 9, 1366, 526), radius=30, outline="#bbac70", width=3)
    paints = {"kırmızı": "#b42235", "siyah": "#17171f", "yeşil": "#177b45"}

    def cell(x, y, w, h, label, fill="#10583f", size=32):
        d.rounded_rectangle(
            (x + 3, y + 3, x + w - 3, y + h - 3), radius=13, fill=fill, outline="#60977a", width=2
        )
        d.text((x + w / 2, y + h / 2), str(label), font=font(size), anchor="mm", fill="#fffbec")

    cell(32, 28, 96, 288, 0, paints[color(0)], 40)
    for n in range(1, 37):
        cell(128 + 92 * ((n - 1) // 3), 28 + 96 * ((-n) % 3), 92, 96, n, paints[color(n)])
    for i in range(3):
        cell(1232, 28 + 96 * i, 112, 96, "2:1", size=28)
        cell(128 + 368 * i, 316, 368, 96, f"{1 + i * 12}–{12 + i * 12}")
    for i, label in enumerate(("1–18", "ÇİFT", "KIRMIZI", "SİYAH", "TEK", "19–36")):
        cell(
            128 + 184 * i,
            412,
            184,
            96,
            label,
            paints.get(label.replace("İ", "i").lower(), "#10583f"),
            28,
        )
    return image.resize((1032, 402), Image.Resampling.LANCZOS)


if __name__ == "__main__":
    board().save(Path(__file__).resolve().parents[1] / "services/assets/rulet.png")
