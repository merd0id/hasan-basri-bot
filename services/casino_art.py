"""Rulet ve kartları yalnızca oyuncuya açıklanan bilgilerden çiz."""

import math
from io import BytesIO

from PIL import Image, ImageDraw

from services.cards import font
from services.wheel_render import render_spin

INK = "#111827"
GOLD = "#F8CE83"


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
    if turn.kind == "rulet":
        return BytesIO(render_spin(int(turn.asset.split("-")[1]))[0])
    frames = list(specials(turn) if turn.kind in ("slot", "çark", "poker") else cards(turn.message))
    out = BytesIO()
    frames[0].save(out, "GIF", save_all=True, append_images=frames[1:], duration=60)
    out.seek(0)
    return out
