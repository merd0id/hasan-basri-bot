"""Yazı tura animasyonu üretimi."""

from math import cos, pi, sin
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parents[1] / "services" / "assets"


def frame(t, face):
    """Dönen paranın tek karesini çiz."""
    image = Image.new("RGB", (800, 380), "#18142F")
    draw = ImageDraw.Draw(image)
    flip = cos(pi * (5.5 * (1 - t) ** 1.5 + 0.5))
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
        glyph = face.resize((width * 2, 204), Image.Resampling.LANCZOS)
        image.paste(glyph, (400 - width, y - 102), glyph)
    return image.resize((400, 190), Image.Resampling.LANCZOS)


if __name__ == "__main__":
    with Image.open(OUT / "coin-Y.png") as source:
        face = source.convert("RGBA")
        frames = [frame(i / 32, face) for i in range(33)]
    frames[0].save(OUT / "coin-spin.gif", save_all=True, append_images=frames[1:], duration=55)
