"""Rulet ve kartları yalnızca oyuncuya açıklanan bilgilerden çiz."""

import math
from io import BytesIO

from PIL import Image, ImageDraw

from services.canvas import GOLD, MUTED, OUTER, PANEL, TILE, TRACK, WHITE, font, symbols
from services.wheel_render import render_spin

INK = "#17191C"
SUIT = "#D0364A"


# Oyun mesajındaki masa ve oyuncu satırlarından kart dağıtma karelerini üretir. Yalnızca mesajda
# görünen kartları çizer, krupiyenin kapalı kartı soru işareti olarak kalır.
# Çağıran: animation.
# Kullandığı: services.canvas.symbols, services.canvas.font.
def cards(message):
    lines = message.splitlines()
    face = symbols(19)
    for k in range(13):
        image = Image.new("RGB", (460, 210), OUTER)
        draw = ImageDraw.Draw(image)
        draw.rounded_rectangle((4, 4, 455, 205), 14, fill=PANEL)
        for y, label, row in [(10, "Masa", lines[1]), (110, "Sen", lines[4])]:
            draw.text((18, y + 42), label, font=font(17), anchor="lm", fill=MUTED)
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
                    fill=TILE if hidden else WHITE,
                    outline=TRACK,
                    width=2,
                )
                draw.text(
                    (x + 30, y + 42),
                    "?" if hidden else c,
                    font=face,
                    anchor="mm",
                    fill=GOLD if hidden else SUIT if c[-1] in "♥♦" else INK,
                )
        yield image


# Çark, slot ve poker sonucunu 30 karelik harekete çevirir. Sonuç turn.asset içinden gelir;
# animasyon yeni sonuç üretmez, yalnızca belli olanı gösterir.
# Çağıran: animation.
# Kullandığı: services.canvas.symbols, services.canvas.font.
def specials(turn):
    from services.games import PRIZES

    _, result = turn.asset.split("-", 1)
    face = symbols(28)
    for k in range(30):
        image = Image.new("RGB", (460, 280), OUTER)
        d = ImageDraw.Draw(image)
        d.rounded_rectangle((8, 8, 451, 271), 16, fill=PANEL)
        if turn.kind == "çark":
            start = -112.5 - 45 * int(result) + 1080 * (1 - k / 29) ** 3
            for j, prize in enumerate(PRIZES):
                a = start + 45 * j
                d.pieslice(
                    (112, 22, 348, 258),
                    a,
                    a + 45,
                    fill=[TILE, "#2B7F98", "#B5475A", "", "#B8860B"][prize],
                    outline=PANEL,
                    width=2,
                )
                rad = math.radians(a + 22.5)
                d.text(
                    (230 + 84 * math.cos(rad), 140 + 84 * math.sin(rad)),
                    f"{prize}×",
                    font=font(21),
                    fill="white",
                    anchor="mm",
                )
            d.ellipse((204, 114, 256, 166), fill=PANEL, outline=GOLD, width=3)
            d.polygon([(218, 12), (242, 12), (230, 36)], fill=GOLD)
        else:
            slot = turn.kind == "slot"
            d.text(
                (230, 45),
                "SLOT" if slot else "POKER",
                anchor="mm",
                font=font(17),
                fill=MUTED,
            )
            for j, c in enumerate(result if slot else result.split()):
                x = 230 + (j - (1 if slot else 2)) * (112 if slot else 83)
                y = 145 if slot else 145 + round(255 * max(0, 1 - (k - j * 4) / 12) ** 2)
                if slot:
                    c = "ABCDE"[(ord(c) - 65 + int(30 * max(0, 1 - k / (19 + j * 5)) ** 2)) % 5]
                d.rounded_rectangle(
                    (x - 37, y - 57, x + 37, y + 57),
                    10,
                    fill=TILE if slot else WHITE,
                    outline=TRACK,
                    width=2,
                )
                d.text(
                    (x, y),
                    c,
                    anchor="mm",
                    font=face,
                    fill=GOLD if slot else SUIT if c[-1] in "♥♦" else INK,
                )
        yield image


# Oyun türüne uygun kareleri seçip tek GIF belleğinde birleştirir. Rulet hazır çark çizicisini,
# blackjack cards işlevini, diğerleri specials işlevini kullanır.
# Çağıran: cogs.casino.show.
# Kullandığı: services.wheel_render.render_spin, specials, cards.
def animation(turn):
    if turn.kind == "rulet":
        return BytesIO(render_spin(int(turn.asset.split("-")[1]))[0])
    frames = list(specials(turn) if turn.kind in ("slot", "çark", "poker") else cards(turn.message))
    out = BytesIO()
    frames[0].save(out, "GIF", save_all=True, append_images=frames[1:], duration=60)
    out.seek(0)
    return out
