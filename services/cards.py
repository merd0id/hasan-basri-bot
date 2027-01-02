"""Profil, cüzdan, grafik, yıl özeti ve doğum günü kartları."""

from datetime import timedelta
from io import BytesIO
from math import cos, pi, sin

from PIL import Image, ImageChops, ImageDraw

from services.canvas import (
    ACCENT,
    GOLD,
    MUTED,
    OUTER,
    PANEL,
    RED,
    SCALE,
    THEMES,
    TILE,
    TRACK,
    WHITE,
    Canvas,
    grouped,
    mix,
    number,
    skin,
)
from services.ranking import MONTHS, duration, level, level_progress, streak

SOFT = 0.42  # Grafikte en yüksek değer dışındaki sütunların vurgu oranı.


# Yıl özetindeki toplam, aylık grafik ve en iyi gün bölümlerini tek karta yerleştirir. Verisini
# sıralama servisi hazırlar, burası yalnızca çizer.
# Çağıran: cogs.ranks.Ranks.send_recap.
# Kullandığı: services.canvas.Canvas, services.canvas.Canvas.fit, services.canvas.grouped,
# services.ranking.Score.xp, services.ranking.duration ve 6 yer daha.
def render(name, score, rank, year, days, theme=None, colors=None, photo=None):
    """960 x 1280 piksellik yıl özeti kartını çiz."""
    colors = colors or {}
    outer, accent = THEMES.get(theme, (OUTER, ACCENT))
    card = Canvas(960, 1280, outer)
    card.panel(24)
    name = card.name(name)
    card.avatar(64, 68, 150, photo, name, accent, 5)
    card.text(250, 112, f"{year} YIL ÖZETİ", 24, accent)
    card.text(250, 164, name, 46, limit=640)
    card.text(250, 206, f"Sunucu sıralaması {rank}", 24, colors.get("rank", MUTED), bold=False)
    card.text(60, 296, "TOPLAM XP", 20, MUTED)
    card.fit(58, 372, grouped(score.xp), 80, colors.get("xp", accent), limit=844)
    for index, (label, value) in enumerate(
        [
            ("PUANLI MESAJ", grouped(score.messages)),
            ("SESTE GEÇEN SÜRE", duration(score.seconds)),
            ("AKTİF GÜN", f"{grouped(score.days)} gün"),
            ("EN UZUN SERİ", f"{streak(d for d, v in days.items() if v.days)} gün"),
        ]
    ):
        card.tile(60 + 428 * (index % 2), 412 + 128 * (index // 2), 412, 112, label, value, size=38)
    card.text(60, 728, "Ay ay kazandığın XP", 28)
    values = monthly_scores(days)
    peak = max(values)
    base = 1040
    for index, value in enumerate(values):
        x = 60 + index * 71
        height = max(8, round(215 * value / max(1, peak))) if value else 6
        top = value == peak and value
        color = (accent if top else mix(accent, PANEL, SOFT)) if value else TRACK
        card.box(x, base - height, 58, height, min(8, height // 2), color)
        if value:
            card.text(
                x + 29, base - height - 12, number(value), 17, WHITE if top else MUTED, anchor="ms"
            )
        card.text(x + 29, base + 32, MONTHS[index][:3], 19, WHITE if top else MUTED, anchor="ms")
    best = max(days, key=lambda day: days[day].xp)
    card.box(60, 1104, 840, 76, 12, TILE)
    card.text(80, 1142, "EN İYİ GÜNÜN", 17, MUTED, anchor="lm")
    used = card.text(880, 1142, f"{grouped(days[best].xp)} XP", 26, accent, anchor="rm")
    card.text(860 - used, 1142, f"{best.day} {MONTHS[best.month - 1]}   ·", 26, WHITE, anchor="rm")
    card.text(
        480,
        1222,
        "Yalnızca botun kaydettiği etkinlikler  ·  Türkiye saati",
        18,
        MUTED,
        bold=False,
        anchor="ms",
    )
    return card.png()


# Günlük kayıtları on iki aya toplar ve sese ait saniyeleri XP'ye çevirir. render bu listeyi grafik
# sütunlarında kullanır.
# Çağıran: cogs.ranks.summary_pages, render.
def monthly_scores(days):
    """Aylık puanları kart için derle."""
    messages = [0] * 12
    seconds = [0] * 12
    for day, score in days.items():
        messages[day.month - 1] += score.messages * 10 + score.adjustment + score.bonus
        seconds[day.month - 1] += score.seconds
    return [m + s // 30 for m, s in zip(messages, seconds)]


# Doğum günü duyurusunun görselini üretir. Fotoğraf alınamazsa Canvas.avatar baş harfe döner,
# kutlama yine gönderilir.
# Çağıran: cogs.automation.Automation.members, services.previews.birthday.
# Kullandığı: services.canvas.Canvas, cogs.bot_profile.Editor.draw, shine, services.canvas.mix,
# services.canvas.Canvas.fit.
def birthday_card(name, photo=None):
    """Doğum günü kutlamasını avatar ve balonlarla çiz."""
    card = Canvas(900, 320)
    card.panel()
    name = card.name(name)
    for x, y, color in ((700, 128, RED), (828, 122, GOLD), (764, 100, ACCENT)):
        card.line([(x, y + 48), (764, 272)], TRACK, 2)
        card.draw.ellipse(
            tuple(v * SCALE for v in (x - 38, y - 48, x + 38, y + 48)), fill=color, outline=PANEL
        )
        card.draw.polygon(
            [(p * SCALE, q * SCALE) for p, q in ((x, y + 44), (x - 8, y + 58), (x + 8, y + 58))],
            fill=color,
        )
        shine = tuple(v * SCALE for v in (x - 22, y - 32, x - 10, y - 12))
        card.draw.ellipse(shine, fill=mix(WHITE, color, 0.55))
    card.avatar(58, 85, 150, photo, name, ACCENT, 5)
    card.text(252, 124, "İYİ Kİ DOĞDUN!", 24, ACCENT)
    card.fit(252, 178, name, 44, limit=390, smallest=26)
    card.text(252, 216, "Nice mutlu yıllara", 22, MUTED, bold=False)
    return card.png()


# Verilen noktaya iç içe dairelerle Basri Coin çizer. Ayrı bir görsel dosyası gerekmediği için
# boyutu serbestçe değişir.
# Çağıran: wallet_card.
def coin(card, x, y, radius):
    """Basri Coin'i cüzdan kartına çiz."""
    dark, light = "#A85D24", "#FFE59A"
    card.circle(x, y + radius * 0.08, radius, dark)
    card.circle(x, y, radius, light)
    card.circle(x, y, radius * 0.95, "#F0A73E")
    for step in range(48):
        angle = step * pi / 24
        card.line(
            [(x + r * radius * cos(angle), y + r * radius * sin(angle)) for r in (0.86, 0.92)],
            light,
            2,
        )
    card.circle(x, y, radius * 0.82, dark)
    card.circle(x, y + 1, radius * 0.79, GOLD)
    size = round(radius * 1.05)
    card.text(x, y + 4, "B", size, light, anchor="mm")
    card.text(x, y, "B", size, "#844115", anchor="mm")


# Bakiye, oyun ve galibiyet sayılarını cüzdan kartına dizer. Hiç oyun yoksa sıfıra bölmek yerine
# çizgi gösterir.
# Çağıran: cogs.arcade.Arcade.wallet, services.previews.wallet, tools.render_guide.main,
# tools.render_site.main.
# Kullandığı: services.canvas.Canvas, services.canvas.Canvas.fit, services.canvas.grouped, coin,
# services.canvas.Canvas.tile.
def wallet_card(coins, total, wins):
    """Cüzdan bakiyesini ve oyun özetini çiz. Hesap verisini diske yazma."""
    card = Canvas(1000, 442)
    card.panel()
    card.text(56, 88, "CÜZDAN", 22, MUTED)
    card.fit(54, 186, grouped(coins), 88, limit=640)
    card.text(56, 236, "Basri Coin", 30, GOLD)
    coin(card, 836, 154, 92)
    for index, (label, value) in enumerate(
        [
            ("OYNANAN OYUN", grouped(total)),
            ("GALİBİYET", grouped(wins)),
            ("KAZANMA ORANI", f"%{wins * 100 / total:.0f}" if total else "—"),
        ]
    ):
        card.tile(48 + 306 * index, 288, 292, 104, label, value, size=36)
    return card.png()


# Yedi günde her sütunu, daha uzun dönemde aralıklı tarihleri etiketler. unit işlevi sayesinde aynı
# grafik mesaj ve süre için kullanılabilir.
# Çağıran: cogs.ranks.Ranks.graph, tools.render_site.main.
# Kullandığı: services.canvas.Canvas, services.canvas.mix, services.canvas.Canvas.box.
def activity_chart(days, values, label, unit=grouped):
    """Günlük etkinliği sütun grafik olarak çiz. unit, değerin yazılış biçimidir."""
    card = Canvas(1000, 490)
    card.panel()
    peak = max(values)
    right = 952
    for title, value, color in (
        ("EN YÜKSEK", unit(peak), ACCENT),
        ("TOPLAM", unit(sum(values)), WHITE),
    ):
        used = max(card.width(title, 15), card.width(value, 26))
        card.text(right, 66, title, 15, MUTED, anchor="rs")
        card.text(right, 98, value, 26, color, anchor="rs")
        right -= used + 36
    card.text(48, 72, label, 30, limit=right - 60)
    card.text(
        48,
        102,
        f"Son {len(days)} gün  ·  {days[0]:%d.%m.%Y} – {days[-1]:%d.%m.%Y}",
        19,
        MUTED,
        bold=False,
        limit=right - 60,
    )
    base, tall, weekly = 410, 230, len(days) == 7
    for step in range(5):
        y = base - tall * step / 4
        card.line([(48, y), (952, y)], TRACK if not step else TILE, 2)
    if not peak:
        card.text(500, 296, "Bu dönemde kayıtlı etkinlik yok", 24, MUTED, anchor="ms")
    step = 904 / len(days)
    width = min(76, round(step * 0.68))
    for index, (day, value) in enumerate(zip(days, values, strict=True)):
        x = 48 + (index + 0.5) * step
        top = value == peak and value
        height = max(4, round(tall * value / max(1, peak)))
        if value:
            color = ACCENT if top else mix(ACCENT, PANEL, SOFT)
            card.box(x - width / 2, base - height, width, height, min(8, height // 2), color)
        if weekly or index % 5 == 0 or index == len(days) - 1:
            color = WHITE if top else MUTED
            card.text(x, 442, day.strftime("%d.%m"), 17, color, anchor="ms")
        if weekly and value:
            color = WHITE if top else MUTED
            card.text(x, base - height - 10, unit(value), 17, color, anchor="ms")
    return card.png()


# Günlük log raporunun 24 sütunlu grafiğini çizer. Önceki günle ortak ölçek kullandığı için iki gün
# doğru karşılaştırılır.
# Çağıran: core.log_center.digest.
# Kullandığı: services.canvas.Canvas, services.canvas.Canvas.box, services.canvas.mix,
# services.canvas.grouped.
def hourly_chart(day, values, before):
    """Log yoğunluğunu saat saat çiz. İnce çizgiler önceki günün aynı saatini gösterir."""
    card = Canvas(1000, 420)
    card.panel()
    peak = max(values)
    card.text(48, 72, "Saatlik yoğunluk", 30)
    card.text(48, 102, f"{day:%d.%m.%Y}  ·  Türkiye saati", 19, MUTED, bold=False)
    # Açıklama: sütun raporun günü, çizgi önceki gün.
    today, previous = f"{day:%d.%m}", f"{day - timedelta(days=1):%d.%m}"
    left = 952 - card.width(previous, 17)
    card.text(left, 72, previous, 17, MUTED)
    card.box(left - 34, 64, 24, 4, 2, WHITE)
    left -= 58 + card.width(today, 17)
    card.text(left, 72, today, 17, MUTED)
    card.box(left - 26, 58, 16, 16, 4, ACCENT)
    base, tall, scale = 350, 190, max(1, peak, *before)
    card.line([(48, base), (952, base)], TRACK, 2)
    step = 904 / 24
    for hour, (value, old) in enumerate(zip(values, before, strict=True)):
        x = 48 + (hour + 0.5) * step
        height = max(4, round(tall * value / scale))
        if value:
            color = ACCENT if value == peak else mix(ACCENT, PANEL, SOFT)
            card.box(x - 12, base - height, 24, height, min(4, height // 2), color)
        if value == peak:
            level_y = max(height, round(tall * old / scale) + 4)
            card.text(x, base - level_y - 10, grouped(value), 17, WHITE, anchor="ms")
        if old:
            card.box(x - 15, base - round(tall * old / scale) - 2, 30, 4, 2, WHITE)
        if hour % 3 == 0:
            card.text(x, 380, f"{hour:02}.00", 16, MUTED, anchor="ms")
    return card.png()


# Dalga, ızgara veya halka desenini ayrı katmanda çizip maskeyle panele yapıştırır. profile_card
# içeriğinden önce çağrılır.
# Çağıran: profile_card.
# Kullandığı: services.canvas.Canvas.
def pattern(card, style, color):
    """Paneli, üyenin seçtiği zemin desenini soluk biçimde taşıyarak çiz."""
    layer = Canvas(*card.size, PANEL)
    width, height = card.size
    if style == "Dalgalar":
        for y in range(-30, height + 50, 26):
            layer.line(
                [(x, y + 24 * sin(x / 80 + y / 75)) for x in range(0, width + 4, 4)], color, 2
            )
    elif style == "Izgara":
        for x in range(-height, width + height, 72):
            layer.line([(x, 0), (x + height, height)], color)
            layer.line([(x, 0), (x - height, height)], color)
    else:
        for radius in range(110, 520, 34):
            layer.circle(width - 90, -60, radius, outline=color, line=2)
    # Desen panelin yuvarlak köşelerinden dışarı taşmasın.
    mask = Image.new("L", card.image.size)
    ImageDraw.Draw(mask).rounded_rectangle(
        (20 * SCALE, 20 * SCALE, (width - 20) * SCALE - 1, (height - 20) * SCALE - 1),
        16 * SCALE,
        fill=255,
    )
    card.image.paste(layer.image, (0, 0), mask)


# Seviye, XP, coin, seri ve rozetleri üyenin görünüm seçimiyle birleştirir. Komutlar aynı işlevi
# hem durağan hem hareketli kart için kullanır.
# Çağıran: cogs.community.Community.user_info, services.previews.profile, tools.render_guide.main,
# tools.render_site.main.
# Kullandığı: services.canvas.Canvas, pattern, services.canvas.mix, services.canvas.Canvas.box,
# services.ranking.level ve 6 yer daha.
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
    boost=None,
):
    """Kullanıcının seçtiği tema, zemin ve çerçeveyle yatay profil kartı oluştur.

    xp toplam puandır. bar_color çubuğun dış çerçevesini belirler.
    animated ile GIF, aksi durumda PNG içeren bir bellek tamponu döner.
    boost, takviyecinin süre etiketidir.
    """
    outer, accent = skin(theme, boost)
    card = Canvas(960, 340, outer)
    pattern(card, background, mix(accent, PANEL, 0.13))
    edge = {"altın": GOLD, "buz": "#BCEAFF", "neon": accent}.get(frame)
    if edge:
        card.box(17, 17, 926, 306, 19, None, edge, 3)
    name = card.name(name)
    card.avatar(50, 46, 104, photo, name, accent, 4)
    current = level(xp)
    left = 912 - card.text(912, 104, str(current), 62, accent, anchor="rs") - 12
    left -= card.text(left, 104, "SEVİYE", 20, accent, anchor="rs") + 28
    used = card.text(180, 82, card.name(honor or "PROFİL"), 19, accent, limit=left - 180)
    if boost:
        card.boosted(194 + used, 62, boost, left - 194 - used, not edge)
    card.text(180, 122, name, 36, limit=left - 180)
    earned, required = level_progress(xp)
    end = 912 - card.text(912, 178, f" / {number(required)} XP", 19, MUTED, anchor="rs")
    card.text(end, 178, number(earned), 19, anchor="rs")
    card.text(50, 178, f"{current + 1}. seviyeye {number(required - earned)} XP kaldı", 19, MUTED)
    clip = card.bar(48, 192, 864, 24, earned, required, accent, bar_color)
    for index, (label, value, color) in enumerate(
        [
            ("BASRİ COIN", grouped(coins), GOLD),
            ("GÜNLÜK SERİ", f"{streak_days} gün", WHITE),
            ("ROZET", str(len(medals)), WHITE),
        ]
    ):
        card.tile(48 + 293 * index, 232, 278, 72, label, value, color, 25)
    return shine(card, clip) if animated else card.png()


# Tek kartı 17 karelik döngüye dönüştürür. Işık yalnızca verilen maskenin içinde gezer, yazılar ve
# arka plan sabit kalır.
# Çağıran: birthday_card, profile_card.
# Kullandığı: services.canvas.Canvas, services.canvas.Canvas.bar.
def shine(card, clip):
    """Çubuğun dolu kısmından geçen ışıkla döngülü GIF üret."""
    image = card.finish()
    if not clip.getbbox():
        # Yeni seviyede dolgu yoktur. Işık boş çubuğun üzerinden geçsin.
        full = Canvas(*card.size)
        clip = full.bar(48, 192, 864, 24, 1, 1, ACCENT)
    clip = clip.resize(card.size, Image.Resampling.LANCZOS)
    left, _, right, _ = clip.getbbox()
    glow = Image.new("L", (100, 1))
    glow.putdata([round(170 * (1 - abs(x - 50) / 50) ** 2) for x in range(100)])
    glow = glow.resize((100, card.size[1]))
    # Sabit palet, yalnızca ışık şeridinin değiştiği kareleri küçük tutar.
    # Işığın ara tonları palette bulunsun diye örneğe geniş bir geçiş ekle.
    sample = image.copy()
    fade = Image.new("L", (101, 1))
    fade.putdata([round(170 * x / 100) for x in range(101)])
    sample.paste(WHITE, (0, 0, *card.size), ImageChops.multiply(fade.resize(card.size), clip))
    palette = sample.quantize(colors=240)
    still = image.quantize(palette=palette, dither=Image.Dither.NONE)
    frames = []
    for step in range(1, 17):
        light = Image.new("L", card.size)
        light.paste(glow, (left - 100 + round((right - left + 100) * step / 17), 0))
        frame = image.copy()
        frame.paste(WHITE, (0, 0, *card.size), ImageChops.multiply(light, clip))
        frames.append(frame.quantize(palette=palette, dither=Image.Dither.NONE))
    output = BytesIO()
    still.save(
        output, "GIF", save_all=True, append_images=frames, duration=[900] + [80] * 16, loop=0
    )
    output.seek(0)
    return output
