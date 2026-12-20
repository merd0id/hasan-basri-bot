"""Pillow ile profil, seviye ve etkinlik kartları."""

from functools import lru_cache
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from core.config import BOT_NAME
from services.ranking import MONTHS, duration, level, level_progress, streak

# Kartın koyu zemini, vurgu renkleri ve açık metin rengi. Tema bunları geçersiz kılabilir.
INK = "#17152A"
LIME = "#CAFF61"
LILAC = "#B7ABFF"
WHITE = "#FAF9FF"
CORAL = "#FF946C"


@lru_cache(maxsize=40)
def font(size, bold=True):
    """Yazı tipini platforma göre seçip boyut ve kalınlıkla önbelleğe al."""
    for name in ("arialbd.ttf", "DejaVuSans-Bold.ttf") if bold else ("arial.ttf", "DejaVuSans.ttf"):
        for path in (Path("C:/Windows/Fonts"), Path("/usr/share/fonts/truetype/dejavu")):
            if (path / name).exists():
                return ImageFont.truetype(str(path / name), size)
    mac = Path("/System/Library/Fonts/Supplemental") / ("Arial Bold.ttf" if bold else "Arial.ttf")
    if mac.exists():
        return ImageFont.truetype(str(mac), size)
    return ImageFont.load_default(size=size)


def xp_color(fraction):
    """Seviye içindeki ilerlemeyi kırmızı, altın ve zümrüt arasında yumuşat."""
    f = max(0, min(1, fraction)) * 2
    red, gold, green = (246, 48, 61), (255, 206, 37), (24, 220, 108)
    a, b = (red, gold) if f <= 1 else (gold, green)
    t = f if f <= 1 else f - 1
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b, strict=True))


def glass(image, x, y, length, earned, required, rim=None):
    """Metal çerçeve, iç gölge ve cam yansımasını aynı yüzeye çiz."""
    pen = ImageDraw.Draw(image)
    pen.rounded_rectangle(
        (x - 5, y - 5, x + length + 4, y + 24),
        15,
        fill="#120F1D",
        outline=rim or "#C49D67",
        width=2,
    )
    pen.rounded_rectangle((x, y, x + length - 1, y + 19), 10, fill="#292637", outline="#514B62")
    pen.line((x + 9, y + 2, x + length - 10, y + 2), fill="#726D7B")
    width = max(0, min(length, length * earned // required))
    if not width:
        return None, None
    rgb = xp_color(earned / required)
    bar = Image.new("RGB", (width, 20))
    brush = ImageDraw.Draw(bar)
    for row in range(20):
        light = (0.26, 0.63, 0.43, 0.29, 0.18, 0.12, 0.07, 0.03, 0.0)[row] if row < 9 else 0
        depth = 1 - 0.38 * (row / 19) ** 2
        brush.line(
            (0, row, width - 1, row), fill=tuple(round(c * depth + (255 - c) * light) for c in rgb)
        )
    brush.line((0, 17, width - 1, 17), fill=rgb)
    mask = Image.new("L", (width, 20))
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, width - 1, 19), min(10, width // 2), fill=255)
    image.paste(bar, (x, y), mask)
    return bar, mask


def render(name, score, rank, year=None, days=None, theme=None, colors=None):
    """960 piksel genişlikte özet veya yıllık kart çiz.

    year verilirse takvim için yüksekliği 540 pikselden 1280 piksele çıkar.
    """
    colors = colors or {}
    ink, accent = {
        "kutup": ("#122C49", "#9AF9FF"),
        "lav": ("#391514", "#FF8654"),
        "galaksi": ("#2D134B", "#FFD1EE"),
        "orman": ("#0A3129", "#98FFD9"),
        "okyanus": ("#0A2348", "#66DBFF"),
        "günbatımı": ("#421E37", "#FFCA86"),
    }.get(theme, (INK, LIME))
    height = 1280 if year else 540
    image = Image.new("RGB", (960, height), ink)
    draw = ImageDraw.Draw(image)

    def label(x, y, text, size, color=WHITE, width=850, bold=True):
        """Uzun metni ayrılan genişliğe sığdırarak çiz."""
        text = str(text).replace("\n", " ")[:60]
        while size > 16 and draw.textlength(text, font=font(size, bold)) > width:
            size -= 2
        draw.text((x, y), text, font=font(size, bold), fill=color, anchor="lt")

    for index in range(11):
        offset = index * 19
        draw.ellipse(
            (605 + offset, -315 + offset, 1210 - offset, 290 - offset), outline=LILAC, width=8
        )
    label(
        54,
        44,
        BOT_NAME.replace("i", "İ").upper()
        + "    /    "
        + (f"{year}   YIL ÖZETİ" if year else "SEVİYE KARTI"),
        22,
        LIME,
    )
    label(52, 116, name, 65, WHITE, 540)
    label(54, 225, f"{score.xp:,} XP".replace(",", "."), 76, colors.get("xp", accent))
    label(54, 328, f"{rank}   /   Sunucu sıralaması", 27, colors.get("rank", WHITE))
    if not year:
        current = level(score.xp)
        earned, required = level_progress(score.xp)
        label(54, 399, f"Seviye {current}", 28, LILAC)
        label(510, 402, f"Sonraki seviyeye {required - earned} XP", 24, WHITE, 390)
        glass(image, 54, 462, 852, earned, required, colors.get("bar"))
    else:
        for index, (title, value, color) in enumerate(
            [
                ("PUANLI MESAJ", score.messages, LILAC),
                ("SESTE", duration(score.seconds), CORAL),
                ("AKTİF GÜN", score.days, LIME),
                ("EN UZUN SERİ", f"{streak(d for d, v in days.items() if v.days)} gün", WHITE),
            ]
        ):
            x = 54 + 434 * (index % 2)
            y = 400 + 166 * (index // 2)
            draw.rounded_rectangle((x, y, x + 418, y + 150), 22, fill=color)
            label(x + 25, y + 22, title, 21, INK)
            label(x + 25, y + 68, value, 53, INK, 365)
        label(54, 775, "Ay ay kazandığın XP", 35)
        values = monthly_scores(days)
        peak = max(values)
        for index, value in enumerate(values):
            x = 55 + index * 72
            bar = int(172 * value / max(1, peak))
            color = LIME if value == peak and value else LILAC
            draw.rounded_rectangle(
                (x, 1040 - bar, x + 55, 1046), 3, fill=color if value else "#464062"
            )
            label(x, 1064, MONTHS[index][:3], 20)
        best = max(days, key=lambda day: days[day].xp)
        label(
            54,
            1144,
            f"Zirve günün   /   {best.day} {MONTHS[best.month - 1]}   /   {days[best].xp} XP",
            29,
            LIME,
        )
        label(
            54,
            1210,
            "Yalnızca botun kaydettiği etkinlikler   •   Türkiye saati",
            21,
            WHITE,
            bold=False,
        )
    buffer = BytesIO()
    image.save(buffer, "PNG")
    buffer.seek(0)
    return buffer


def monthly_scores(days):
    """Aylık puanları kart için derle."""
    messages = [0] * 12
    seconds = [0] * 12
    for day, score in days.items():
        messages[day.month - 1] += score.messages * 10 + score.adjustment + score.bonus
        seconds[day.month - 1] += score.seconds
    return [m + s // 30 for m, s in zip(messages, seconds)]


def birthday_card(name):
    """Doğum günü görseli oluştur."""
    image = Image.new("RGB", (900, 320), INK)
    draw = ImageDraw.Draw(image)
    for index, color in enumerate([CORAL, LILAC, LIME]):
        x = 685 + index * 65
        draw.line((x, 160 - index * 20, x - 15, 290), fill=WHITE, width=2)
        draw.ellipse((x - 37, 65 - index * 20, x + 37, 160 - index * 20), fill=color)
    draw.text((42, 32), BOT_NAME, font=font(25), fill=LILAC)
    draw.text((42, 94), "İyi ki doğdun!", font=font(65), fill=WHITE)
    label = " ".join(name.split())[:32]
    size = 48
    while size > 18 and draw.textlength(label, font=font(size)) > 560:
        size -= 2
    draw.text((44, 197), label, font=font(size), fill=LIME)
    output = BytesIO()
    image.save(output, "PNG")
    output.seek(0)
    return output


def wallet_card(coins, total, wins):
    """Draw the private wallet without saving account data on disk."""
    from math import cos, pi, sin

    image = Image.new("RGB", (1000, 442), "#121127")
    d = ImageDraw.Draw(image)
    for x in range(1000):
        t = x / 999
        d.line((x, 0, x, 441), fill=(22 + int(46 * t), 20 + int(13 * t), 48 + int(64 * t)))
    for r in range(140, 450, 24):
        d.ellipse((809 - r, 110 - r, 809 + r, 110 + r), outline="#493578", width=2)

    def label(pos, text, size, color=WHITE, width=490):
        """Metni konumuna göre küçültüp çiz."""
        while size > 14 and d.textlength(text, font=font(size)) > width:
            size -= 2
        d.text(pos, text, font=font(size), anchor="lt", fill=color)

    gold = "#FFDA88"
    d.rounded_rectangle((45, 40, 59, 59), 5, fill=gold)
    label((74, 41), "HASAN BASRİ    /    CÜZDAN", 21, "#D3C9FF")
    label((42, 95), f"{coins:,}".replace(",", "."), 91, width=620)
    label((47, 208), "Basri Coin", 35, gold)
    for r, dy, color in [
        (100, 10, "#A66025"),
        (100, 0, "#FFE7A3"),
        (94, 0, "#F0A73E"),
        (82, 0, "#A85D24"),
        (79, 1, "#FFD074"),
    ]:
        d.ellipse((810 - r, 137 + dy - r, 810 + r, 137 + dy + r), fill=color)
    for k in range(48):
        a = k * pi / 24
        d.line([(810 + r * cos(a), 137 + r * sin(a)) for r in (85, 91)], fill="#FFE5A5", width=3)
    for dy, color in [(4, "#FFE8A9"), (0, "#844115")]:
        d.text((810, 133 + dy), "B", font=font(106), anchor="mm", fill=color)
    for x, y, r in [(694, 66, 14), (921, 208, 10), (936, 78, 6)]:
        d.polygon(
            [
                (
                    x + cos(k * pi / 4) * r * (1 if k % 2 == 0 else 0.32),
                    y + sin(k * pi / 4) * r * (1 if k % 2 == 0 else 0.32),
                )
                for k in range(8)
            ],
            fill=gold,
        )
    d.rounded_rectangle((30, 282, 970, 413), radius=25, fill="#191632", outline="#574681", width=2)
    for x in (336, 642):
        d.line((x, 314, x, 381), fill="#453C65", width=2)
    for x, key, value in [
        (60, "Oynanan oyun", str(total)),
        (370, "Galibiyet", str(wins)),
        (677, "Kazanma oranı", f"%{wins * 100 / total:.0f}" if total else "—"),
    ]:
        label((x, 308), key, 23, "#BFB5DE")
        label((x, 348), value, 38, width=245)
    buf = BytesIO()
    image.save(buf, format="PNG")
    buf.seek(0)
    return buf


def activity_chart(days, values, label):
    """Etkinliği grafik olarak çiz."""
    image = Image.new("RGB", (1000, 490), INK)
    d = ImageDraw.Draw(image)
    peak = max(values)
    d.text((45, 34), f"Son {len(days)} gün   /   {label}", font=font(30), fill=WHITE)
    d.text((45, 88), f"{days[0]:%d.%m.%Y} – {days[-1]:%d.%m.%Y}", font=font(21), fill=LILAC)
    d.text((950, 44), f"Zirve   {peak:,}".replace(",", "."), font=font(24), fill=LIME, anchor="ra")
    for y in (150, 215, 280, 345, 410):
        d.line((42, y, 958, y), fill="#393454", width=2)
    step = 912 / len(days)
    for j, (day, value) in enumerate(zip(days, values, strict=True)):
        x = round(44 + (j + 0.5) * step)
        width = min(38, round(step * 0.36))
        h = round(255 * value / max(1, peak))
        if value:
            d.rounded_rectangle(
                (x - width, 410 - max(3, h), x + width, 410),
                min(9, h // 2),
                fill=LIME if value == peak else LILAC,
            )
        else:
            d.ellipse((x - 3, 407, x + 3, 413), fill=LILAC)
        if len(days) == 7 or j in (0, 5, 10, 15, 20, 25, 29):
            d.text((x, 437), day.strftime("%d.%m"), font=font(18), fill=WHITE, anchor="ma")
        if len(days) == 7 and value:
            d.text((x, 380 - h), str(value), font=font(18), fill=WHITE, anchor="ma")
    buf = BytesIO()
    image.save(buf, format="PNG")
    buf.seek(0)
    return buf


def profile_card(
    name,
    xp,
    streak_days,
    medals,
    theme,
    frame,
    coins=0,
    photo=None,
    animated=False,
    bar_color=None,
    honor=None,
    background="Halkalar",
):
    """Kullanıcının seçtiği zemin ve çerçeveyle yatay profil kartı oluştur.

    xp toplam puandır. bar_color camın dış çerçevesini belirler. Dolgu XP oranına bağlıdır.
    animated ile GIF, aksi durumda PNG içeren bir bellek tamponu döner.
    """
    accent = {
        "kutup": "#94e8ff",
        "lav": "#ff7959",
        "galaksi": "#d7a2ff",
        "orman": "#65e5b0",
        "okyanus": "#48cfff",
        "günbatımı": "#ffc670",
    }.get(theme, LIME)
    rgb = tuple(bytes.fromhex(accent[1:]))
    image = Image.new("RGB", (960, 340), INK)
    pen = ImageDraw.Draw(image)
    for x in range(960):
        pen.line(
            (x, 0, x, 340), fill=tuple(12 + int(c * (0.08 + 0.28 * (x / 960) ** 2)) for c in rgb)
        )
    line = tuple(c // 3 for c in rgb)
    if background == "Dalgalar":
        import math

        for y in range(-30, 390, 22):
            pen.line(
                [(x, y + int(28 * math.sin(x / 80 + y / 75))) for x in range(0, 964, 4)],
                fill=line,
                width=2,
            )
    elif background == "Izgara":
        for x in range(-340, 1320, 72):
            pen.line((x, 0, x + 340, 340), fill=line)
            pen.line((x, 0, x - 340, 340), fill=line)
    else:
        for r in range(110, 410, 32):
            pen.ellipse(
                (860 - r, -80 - r, 860 + r, -80 + r), outline=tuple(c // 3 for c in rgb), width=2
            )
    edge = {"altın": "#ffd077", "buz": "#bceaff", "neon": accent}.get(frame)
    if edge:
        pen.rounded_rectangle((9, 9, 950, 330), radius=28, outline=edge, width=5)
        pen.rounded_rectangle((20, 20, 939, 319), radius=19, outline=edge)
    pen.rounded_rectangle((40, 34, 920, 304), 26, fill="#15182B")
    gold = "#FFD480"
    amount = f"{coins:,}".replace(",", ".")
    size = 34
    while size > 16 and pen.textlength(amount, font=font(size)) > 350:
        size -= 1
    pen.text((888, 64), "BASRİ COIN", font=font(19), fill=gold, anchor="rm")
    pen.text((888, 103), amount, font=font(size), fill=gold, anchor="rm")
    left = 72
    if photo:
        try:
            with Image.open(BytesIO(photo)) as source:
                avatar = source.convert("RGBA").resize((78, 78), Image.Resampling.LANCZOS)
            mask = Image.new("L", (78, 78))
            ImageDraw.Draw(mask).ellipse((0, 0, 77, 77), fill=255)
            pen.ellipse((68, 43, 153, 128), outline=accent, width=2)
            image.paste(avatar, (72, 47), mask)
            left = 172
        except OSError:
            pass
    pen.text(
        (left, 64), honor or "HASAN BASRİ   /   PROFİL", font=font(19), fill=accent, anchor="lm"
    )
    # Desteklenmeyen simgeleri kartta boş kutu olarak çizme. Tam ad Discord başlığında kalır.
    face = font(36)
    missing = bytes(face.getmask(chr(0x10FFFF)))
    display = "".join(c for c in name[:32] if bytes(face.getmask(c)) != missing).strip() or "Üye"
    title = display
    limit = min(560, 780 - (left - 72) - pen.textlength(amount, font=font(size)))
    while title and pen.textlength(title + "…", font=font(36)) > limit:
        title = title[:-1]
    pen.text(
        (left, 103),
        title + ("…" if title != display else ""),
        font=font(36),
        fill=WHITE,
        anchor="lm",
    )
    earned, required = level_progress(xp)
    pct = earned * 100 // required
    pen.text((72, 163), f"Seviye {level(xp)}   ·   %{pct}", font=font(24), fill=WHITE, anchor="lm")
    pen.text((888, 163), f"{earned} / {required} XP", font=font(23), fill="#CAD0EA", anchor="rm")
    bar, mask = glass(image, 72, 191, 816, earned, required, bar_color)
    width = bar.width if bar else 0
    pen.text(
        (72, 258),
        f"{level(xp) + 1}. seviyeye {required - earned} XP kaldı",
        font=font(22),
        fill=accent,
        anchor="lm",
    )
    pen.text(
        (888, 258),
        f"{streak_days} gün seri   ·   {len(medals)} rozet",
        font=font(21),
        fill=WHITE,
        anchor="rm",
    )
    buf = BytesIO()
    if animated:
        # Sabit palet, yalnızca ışık şeridinin değiştiği kareleri küçük tutar.
        palette = image.quantize(colors=240)
        frames = []
        for step in range(1, 17):
            frame = image.copy()
            if width:
                shine = bar.copy()
                glow = ImageDraw.Draw(shine)
                center = int((width + 100) * step / 16) - 50
                for x in range(max(0, center - 50), min(width, center + 51)):
                    weight = 0.75 * (1 - abs(x - center) / 50) ** 2
                    for y in range(20):
                        glow.point(
                            (x, y),
                            fill=tuple(int(c + (255 - c) * weight) for c in bar.getpixel((x, y))),
                        )
                frame.paste(shine, (72, 191), mask)
            else:
                ImageDraw.Draw(frame).arc(
                    (9, 9, 950, 330), step * 22, step * 22 + 14, fill=accent, width=3
                )
            frames.append(frame.quantize(palette=palette, dither=Image.Dither.NONE))
        palette.save(
            buf, "GIF", save_all=True, append_images=frames, duration=[900] + [80] * 16, loop=0
        )
    else:
        image.save(buf, "PNG")
    buf.seek(0)
    return buf


def promotion_card(name, previous, current, xp):
    """Duyuruyu uzak avatar indirmeden, bellekte hazırla."""
    image = Image.new("RGB", (800, 320), "#111523")
    draw = ImageDraw.Draw(image)
    for r in range(480, 0, -1):
        t = (1 - r / 480) ** 2
        draw.ellipse(
            (400 - r, 150 - r, 400 + r, 150 + r),
            fill=(17 + int(10 * t), 21 + int(79 * t), 35 + int(58 * t)),
        )
    for r in range(118, 471, 26):
        draw.arc((400 - r, 150 - r, 400 + r, 150 + r), 195, 345, fill="#265052", width=2)
    for x in (80, 160, 640, 720):
        draw.regular_polygon((x, 150, 5), 4, rotation=45, fill="#65F5BD")
    draw.ellipse((315, 65, 485, 235), fill="#65F5BD", outline="#C8FFE4", width=4)
    draw.ellipse((322, 72, 478, 228), outline="#269E81", width=2)
    draw.text(
        (400, 150),
        str(current),
        font=font(min(94, 210 // len(str(current)))),
        anchor="mm",
        fill="#102637",
    )
    draw.text((400, 33), "SEVİYE ATLADIN!", font=font(32), anchor="mm", fill="#8BFFD4")
    unicode_font = Path("/System/Library/Fonts/Supplemental/Arial Unicode.ttf")
    face = (
        ImageFont.truetype(str(unicode_font), 30)
        if "∮" in name and unicode_font.exists()
        else font(30)
    )
    missing = bytes(face.getmask(chr(0x10FFFF)))
    display = (
        "".join(c for c in " ".join(name.split())[:40] if bytes(face.getmask(c)) != missing).strip()
        or "Üye"
    )
    while draw.textlength(display, font=face) > 710:
        display = display[:-2] + "…"
    draw.text((400, 260), display, font=face, anchor="mm", fill=WHITE)
    draw.text(
        (400, 296),
        f"Seviye {previous} → {current}   •   {xp:,} XP".replace(",", "."),
        font=font(20),
        anchor="mm",
        fill="#ACD3CA",
    )
    output = BytesIO()
    image.save(output, "PNG")
    output.seek(0)
    return output
