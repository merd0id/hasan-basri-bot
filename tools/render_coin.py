"""Yazı tura animasyonu üretimi."""

from math import cos, pi, sin
from pathlib import Path

from PIL import Image, ImageDraw

from services.cards import font

OUT = Path(__file__).resolve().parents[1] / "services" / "assets"


def frame(t, side):
    """Dönen paranın tek karesini çiz."""
    image = Image.new("RGB", (800, 380), "#18142F")
    draw = ImageDraw.Draw(image)
    flip = cos(5 * pi * (1 - t) ** 1.5)
    width = round(102 * abs(flip))
    y = round(230 - 103 * sin(pi * t))
    for radius in (140, 182, 225, 270, 318):
        draw.ellipse(
            (400 - radius, 190 - radius, 400 + radius, 190 + radius), outline="#392C64", width=2
        )
    draw.ellipse((240, 321, 560, 353), fill="#0B0920")
    for offset in range(17, -1, -1):
        draw.ellipse(
            (400 - width + offset, y - 102, 400 + width + offset, y + 102),
            fill="#A45918" if offset else "#FFE998",
        )
    if width > 8:
        draw.ellipse((406 - width, y - 94, 394 + width, y + 94), fill="#EDAA42")
        glyph = Image.new("RGBA", (180, 180))
        g = ImageDraw.Draw(glyph)
        label = side if flip >= 0 else ("T" if side == "Y" else "Y")
        g.text((90, 85), label, fill="#79360C", font=font(125), anchor="mm")
        glyph = glyph.resize((width * 2 - 12, 180), Image.Resampling.LANCZOS)
        image.paste(glyph, (406 - width, y - 90), glyph)
    return image.resize((400, 190), Image.Resampling.LANCZOS)


if __name__ == "__main__":
    for side in "YT":
        frames = [frame(i / 32, side) for i in range(33)]
        frames[-1].save(OUT / f"coin-{side}.png")
        frames[0].save(
            OUT / f"coin-{side}.gif", save_all=True, append_images=frames[1:], duration=55, loop=0
        )
