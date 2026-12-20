"""Rulet ve kartları yalnızca oyuncuya açıklanan bilgilerden çiz."""

import math
from io import BytesIO

from PIL import Image, ImageDraw

from services.cards import font
from services.games import WHEEL, color

INK = "#111827"
GOLD = "#F8CE83"
PAINT = {"kırmızı": "#CE374D", "siyah": INK, "yeşil": "#10966C"}


def wheel(number):
    disk = Image.new("RGB", (320, 320), "#093D36")
    d = ImageDraw.Draw(disk)
    step = 360 / 37
    face = font(12)
    for j, n in enumerate(WHEEL):
        angle = (j - WHEEL.index(number)) * step - 90
        d.pieslice(
            (6, 6, 314, 314), angle - step / 2, angle + step / 2, fill=PAINT[color(n)], outline=GOLD
        )
        a = math.radians(angle)
        d.text((160 + 132 * math.cos(a), 160 + 132 * math.sin(a)), str(n), font=face, anchor="mm")
    d.ellipse((55, 55, 265, 265), fill="#10332F", outline=GOLD, width=4)
    big = font(54)
    for k in range(33):
        image = disk.rotate(
            720 * (1 - k / 32) ** 2, resample=Image.Resampling.BILINEAR, fillcolor="#093D36"
        )
        draw = ImageDraw.Draw(image)
        draw.polygon([(150, 0), (170, 0), (160, 16)], fill="white")
        draw.ellipse(
            (100, 100, 220, 220),
            fill=PAINT[color(number)] if k == 32 else INK,
            outline=GOLD,
            width=3,
        )
        draw.text((160, 160), str(number) if k == 32 else "?", font=big, anchor="mm", fill="white")
        yield image


def cards(message):
    lines = message.splitlines()
    face = font(19)
    for k in range(13):
        image = Image.new("RGB", (460, 210), "#093D36")
        draw = ImageDraw.Draw(image)
        for y, label, row in [(10, "Masa", lines[1]), (110, "Sen", lines[4])]:
            draw.text((12, y + 40), label, font=face, anchor="lm", fill=GOLD)
            hand = row.split()
            for j, c in enumerate(hand):
                x = (
                    78
                    + j * min(68, 310 // max(1, len(hand) - 1))
                    + round(390 * max(0, 1 - (k - min(6, j * 2)) / 6) ** 2)
                )
                hidden = c == "🂠"
                draw.rounded_rectangle(
                    (x, y, x + 59, y + 84),
                    7,
                    fill=INK if hidden else "#FFF8ED",
                    outline=GOLD,
                    width=2,
                )
                draw.text(
                    (x + 30, y + 42),
                    "?" if hidden else c,
                    font=face,
                    anchor="mm",
                    fill=GOLD if hidden else "#C32A41" if c[-1] in "♥♦" else INK,
                )
        yield image


def animation(turn):
    frames = list(
        cards(turn.message) if turn.asset == "cards" else wheel(int(turn.asset.split("-")[1]))
    )
    out = BytesIO()
    frames[0].save(out, "GIF", save_all=True, append_images=frames[1:], duration=60)
    out.seek(0)
    return out
