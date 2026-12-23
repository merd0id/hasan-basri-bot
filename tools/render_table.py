"""Rulet bahis görselini üretmek için python -m tools.render_table çalıştır."""

from pathlib import Path

from PIL import Image, ImageDraw

from services.canvas import OUTER, PANEL, TILE, TRACK, WHITE, font
from services.games import color


# Rulet bahis alanlarını tek görselde çizer. Casino ekranındaki masa resmi bu işlevle hazırlanır.
# Çağıran: modül düzeyi.
# Kullandığı: services.games.color.
def board():
    image = Image.new("RGB", (1376, 536), OUTER)
    d = ImageDraw.Draw(image)
    d.rounded_rectangle((9, 9, 1366, 526), radius=24, fill=PANEL)
    paints = {"kırmızı": "#b42235", "siyah": "#2B2F33", "yeşil": "#23894F"}

    # Masadaki tek kutuyu rengi ve yazısıyla çizer.
    # Çağıran: board.
    # Kullandığı: services.canvas.font.
    def cell(x, y, w, h, label, fill=TILE, size=32):
        d.rounded_rectangle(
            (x + 3, y + 3, x + w - 3, y + h - 3), radius=13, fill=fill, outline=TRACK, width=2
        )
        d.text((x + w / 2, y + h / 2), str(label), font=font(size), anchor="mm", fill=WHITE)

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
            {"KIRMIZI": paints["kırmızı"], "SİYAH": paints["siyah"]}.get(label, TILE),
            28,
        )
    return image.resize((1032, 402), Image.Resampling.LANCZOS)


if __name__ == "__main__":
    board().save(Path(__file__).resolve().parents[1] / "services/assets/rulet.png")
