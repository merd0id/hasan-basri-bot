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
        angle = math.radians(-90 + 1080 * (1 - k / 32) ** 2)
        x, y = 160 + 115 * math.cos(angle), 160 + 115 * math.sin(angle)
        draw.ellipse((x - 5, y - 5, x + 5, y + 5), fill="white", outline=INK)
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


def specials(turn):
    from services.games import PRIZES

    _, result = turn.asset.split("-", 1)
    face = font(28)
    for k in range(30):
        image = Image.new("RGB", (460, 280), "#0C2529")
        d = ImageDraw.Draw(image)
        d.rounded_rectangle((8, 8, 451, 271), 20, outline="#43766F", width=2)
        if turn.kind == "çark":
            start = -112.5 - 45 * int(result) + 1080 * (1 - k / 29) ** 3
            for j, prize in enumerate(PRIZES):
                a = start + 45 * j
                d.pieslice(
                    (112, 22, 348, 258),
                    a,
                    a + 45,
                    fill=["#172E39", "#277C72", "#A34842", "", "#9B621C"][prize],
                    outline=GOLD,
                )
                rad = math.radians(a + 22.5)
                d.text(
                    (230 + 84 * math.cos(rad), 140 + 84 * math.sin(rad)),
                    f"{prize}×",
                    font=font(21),
                    fill="white",
                    anchor="mm",
                )
            d.ellipse((204, 114, 256, 166), fill=INK, outline=GOLD, width=3)
            d.polygon([(218, 12), (242, 12), (230, 36)], fill=GOLD)
        else:
            slot = turn.kind == "slot"
            d.text(
                (230, 45),
                "BASRİ   /   SLOT" if slot else "BASRİ   /   POKER",
                anchor="mm",
                font=font(17),
                fill=GOLD,
            )
            for j, c in enumerate(result if slot else result.split()):
                x = 230 + (j - (1 if slot else 2)) * (112 if slot else 83)
                y = 145 if slot else 145 + round(255 * max(0, 1 - (k - j * 4) / 12) ** 2)
                if slot:
                    c = "ABCDE"[(ord(c) - 65 + int(30 * max(0, 1 - k / (19 + j * 5)) ** 2)) % 5]
                d.rounded_rectangle(
                    (x - 37, y - 57, x + 37, y + 57),
                    10,
                    fill=INK if slot else "#FFF8ED",
                    outline=GOLD,
                    width=2,
                )
                d.text(
                    (x, y),
                    c,
                    anchor="mm",
                    font=face,
                    fill=GOLD if slot else "#C32A41" if c[-1] in "♥♦" else INK,
                )
        yield image


def animation(turn):
    frames = list(
        specials(turn)
        if turn.kind in ("slot", "çark", "poker")
        else cards(turn.message)
        if turn.asset == "cards"
        else wheel(int(turn.asset.split("-")[1]))
    )
    out = BytesIO()
    frames[0].save(out, "GIF", save_all=True, append_images=frames[1:], duration=60)
    out.seek(0)
    return out
