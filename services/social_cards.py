"""Seviye, sıralama ve üye duyuruları için koyu zeminli, avatarlı kartlar."""

from services.canvas import (
    ACCENT,
    GOLD,
    MEDALS,
    MUTED,
    OUTER,
    PANEL,
    RED,
    TRACK,
    WHITE,
    Canvas,
    grouped,
    number,
    skin,
)
from services.ranking import level, level_progress


# Seviye, sıra ve XP çubuğunu üyenin renkleriyle çizer. Seviye komutu ve panel önizlemesi aynı
# kartı kullanır.
# Çağıran: cogs.ranks.Ranks.profile, services.previews.rank, tools.render_site.main.
# Kullandığı: services.canvas.Canvas, services.ranking.level, services.ranking.level_progress,
# services.canvas.number, services.canvas.Canvas.bar.
def rank_card(name, xp, rank, photo=None, theme=None, colors=None, boost=None):
    """Üyenin sırasını, seviyesini ve XP çubuğunu 934 x 282 karta çiz."""
    colors = colors or {}
    outer, accent = skin(theme, boost)
    card = Canvas(934, 282, outer)
    card.panel()
    name = card.name(name)
    card.avatar(50, 61, 160, photo, name, accent)
    right = 878
    for title, value, color in (
        ("SEVİYE", str(level(xp)), colors.get("xp") or accent),
        ("SIRA", str(rank), colors.get("rank") or WHITE),
    ):
        right -= card.text(right, 102, value, 58, color, anchor="rs") + 10
        right -= card.text(right, 102, title, 22, color, anchor="rs") + 28
    if boost:
        card.boosted(256, 78, boost, right - 256)
    earned, required = level_progress(xp)
    amount = f" / {number(required)} XP"
    end = 878 - card.text(878, 178, amount, 22, MUTED, anchor="rs")
    end -= card.text(end, 178, number(earned), 22, WHITE, anchor="rs")
    card.text(256, 178, name, 34, limit=end - 256 - 24)
    card.bar(254, 196, 626, 36, earned, required, accent, colors.get("bar"))
    return card.png()


# Satır sayısına göre kart yüksekliğini ayarlar. İlk üç sırayı madalya rengiyle, isteyen üyeyi
# çerçeveyle ayırır. Üye listede değilse satırı altta, çizgiyle ayrılmış olarak çizilir.
# Çağıran: cogs.ranks.Leaderboard.picture, tools.render_site.main.
# Kullandığı: services.canvas.Canvas, services.canvas.Canvas.box.
def leaderboard_card(title, subtitle, rows, outside=None):
    """Sıralamanın ilk üyelerini çiz.

    rows öğeleri (sıra, ad, değer, avatar, kendisi mi) biçimindedir. outside aynı biçimdedir.
    """
    split = 118 + 74 * len(rows)
    card = Canvas(934, split + 22 + (92 if outside else 0), OUTER)
    card.text(32, 58, title, 32, limit=870)
    card.text(32, 94, subtitle, 20, MUTED, bold=False, limit=870)
    placed = [(118 + 74 * index, row) for index, row in enumerate(rows)]
    if outside:
        card.box(32, split + 8, 870, 2, 1, TRACK)
        placed.append((split + 26, outside))
    for y, (rank, name, value, photo, own) in placed:
        card.box(20, y, 894, 66, 10, PANEL, ACCENT if own else None, 2 if own else 0)
        medal = MEDALS.get(rank)
        if medal:
            card.box(36, y + 13, 58, 40, 20, medal)
        size = 20 if len(rank) < 5 else 15
        card.text(65, y + 33, rank, size, PANEL if medal else MUTED, anchor="mm")
        name = card.name(name)
        card.avatar(112, y + 9, 48, photo, name, medal or ACCENT)
        used = card.text(890, y + 33, value, 22, medal or WHITE, anchor="rm")
        card.text(178, y + 33, name, 24, anchor="lm", limit=890 - used - 178 - 24)
    return card.png()


# Ölçüt birincilerini iki sütunlu kutulara çizer. Kutu sayısı tekse sonuncusu satırı doldurur.
# Çağıran: cogs.ranks.Ranks.leaders.
# Kullandığı: services.canvas.Canvas, services.canvas.Canvas.box, services.canvas.Canvas.fit.
def leaders_card(title, subtitle, rows):
    """Her ölçütün birincisini avatarıyla çiz.

    rows öğeleri (ölçüt, ad, değer, avatar, eşit puanlı diğer kişi sayısı) biçimindedir.
    """
    card = Canvas(934, 118 + 174 * ((len(rows) + 1) // 2) + 6, OUTER)
    card.text(32, 58, title, 32, limit=870)
    card.text(32, 94, subtitle, 20, MUTED, bold=False, limit=870)
    for index, (label, name, value, photo, others) in enumerate(rows):
        alone = index == len(rows) - 1 and index % 2 == 0
        x, y = 20 + 453 * (index % 2), 118 + 174 * (index // 2)
        width = 894 if alone else 441
        card.box(x, y, width, 160, 14, PANEL)
        name = card.name(name)
        card.avatar(x + 24, y + 32, 96, photo, name, GOLD, 3)
        left, limit = x + 146, width - 146 - 22
        card.text(left, y + 44, label.replace("i", "İ").upper(), 17, MUTED, limit=limit)
        extra = f"+{others} kişi" if others else ""
        room = card.width(extra, 18, False) + 12 if extra else 0
        used = card.text(left, y + 84, name, 28, limit=limit - room)
        if extra:
            card.text(left + used + 12, y + 84, extra, 18, MUTED, bold=False)
        card.fit(left, y + 124, value, 26, GOLD, limit=limit)
    return card.png()


# Eski ve yeni seviyeyi, sonraki seviyeye kalan XP ile birlikte çizer. Ranks seviye duyurusuna
# ekler.
# Çağıran: cogs.automation.Automation.members, services.previews.promotion, tools.render_site.main.
# Kullandığı: services.canvas.Canvas, services.ranking.level_progress, services.canvas.number,
# services.canvas.Canvas.bar.
def promotion_card(name, previous, current, xp, photo=None):
    """Seviye atlayan üyenin duyurusunu 934 x 282 karta çiz."""
    card = Canvas(934, 282, OUTER)
    card.panel()
    name = card.name(name)
    card.avatar(56, 67, 148, photo, name, ACCENT, 5)
    used = card.text(878, 160, str(current), 84, ACCENT, anchor="rs")
    card.text(878, 84, "SEVİYE", 20, MUTED, anchor="rs")
    limit = 878 - max(used, 90) - 254 - 28
    card.text(254, 90, "SEVİYE ATLADIN!", 24, ACCENT, limit=limit)
    card.text(254, 140, name, 38, limit=limit)
    earned, required = level_progress(xp)
    remaining = f"{current + 1}. seviyeye {number(required - earned)} XP kaldı"
    card.text(254, 178, f"Seviye {previous}  →  Seviye {current}", 20, MUTED, bold=False)
    card.text(878, 188, remaining, 18, MUTED, bold=False, anchor="rs")
    card.bar(254, 204, 626, 24, earned, required, ACCENT)
    return card.png()


# Katılma veya ayrılma kartını avatar, sunucu ve üye sayısıyla çizer. Renk ve metin yön bilgisine
# göre değişir.
# Çağıran: services.arrival_cards.post_arrival.
# Kullandığı: services.canvas.Canvas, services.canvas.grouped.
def arrival_png(name, server, count, avatar, leaving):
    """Katılan veya ayrılan üye için avatarı ortalanmış kart çiz."""
    accent = RED if leaving else ACCENT
    card = Canvas(934, 400, OUTER)
    card.panel()
    name = card.name(name)
    card.avatar(392, 48, 150, avatar, name, accent, 5)
    card.text(467, 244, "GÜLE GÜLE" if leaving else "HOŞ GELDİN", 20, accent, anchor="ms")
    card.text(467, 290, name, 40, anchor="ms", limit=820)
    server = card.name(server)
    ending = "sunucusundan ayrıldı" if leaving else "sunucusuna katıldı"
    while server and card.width(f"{server} {ending}", 23, False) > 820:
        server = server.rstrip("…")[:-1] + "…"
    card.text(467, 326, f"{server} {ending}", 23, WHITE, bold=False, anchor="ms")
    if count is not None:
        total = grouped(count)
        label = f"{total} üye kaldı" if leaving else f"{total}. üye"
        card.text(467, 358, label, 19, MUTED, anchor="ms")
    return card.png()
