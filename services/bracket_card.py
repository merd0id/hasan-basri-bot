"""Turnuva eşleşmelerini tek görselde gösteren tablo."""

from services.canvas import ACCENT, GOLD, MUTED, OUTER, SCALE, TILE, TRACK, WHITE, Canvas

WIDTH, GAP, ROW, SPACE, TOP = 206, 34, 28, 16, 92


# Turdaki maç sayısını "Final" veya "Son 16" gibi başlığa çevirir. bracket_card her sütunun üstüne
# bunu yazar.
# Çağıran: bracket_card.
def heading(size):
    return {1: "Final", 2: "Yarı final", 4: "Çeyrek final"}.get(size, f"Son {size * 2}")


# Turnuvanın bütün turlarını soldan sağa sütunlar halinde çizer. Boyutu katılımcı sayısından
# hesaplar ve gönderilecek PNG belleğini döndürür.
# Çağıran: cogs.tournament.Tournaments.picture, tools.render_site.main.
# Kullandığı: services.canvas.Canvas, heading, cogs.bot_profile.Editor.draw.
def bracket_card(title, rounds, names, third=None):
    """Bütün turları çiz. Oynanmamış turların yerleri boş kutuyla görünür."""
    first = len(rounds[0])
    sizes = [first]
    while sizes[-1] > 1:
        sizes.append(sizes[-1] // 2)
    block = 2 * ROW + SPACE
    # Az katılımcıda üçüncülük maçı finalin altına sığsın.
    height = TOP + max(first * block, 3 * block if third else 0) + 34
    width = max(520, 40 + len(sizes) * WIDTH + (len(sizes) - 1) * GAP)
    card = Canvas(width, height, OUTER)
    card.panel(10)
    card.text(24, 46, card.name(title), 24, limit=width - 48)

    # Maç kutusunda tek oyuncunun satırını yazar. Kazanan altın ve kalın, elenen soluk görünür.
    # Çağıran: bracket_card.match.
    def slot(x, y, uid, winner, empty):
        won = uid is not None and uid == winner
        lost = winner is not None and not won
        text = card.name(names.get(uid, "?")) if uid is not None else empty
        color = GOLD if won else MUTED if lost or uid is None else WHITE
        card.text(x + 12, y + ROW / 2, text, 15, color, bold=won, anchor="lm", limit=WIDTH - 24)

    # İki oyunculu maç kutusunu ve ortadaki ayraç çizgisini çizer. Oynanmayı bekleyen maçın
    # çerçevesi vurgu rengindedir.
    # Çağıran: bracket_card.
    # Kullandığı: services.canvas.Canvas.box, bracket_card.slot.
    def match(x, y, data):
        a, b, winner = data or (None, None, None)
        card.box(x, y, WIDTH, 2 * ROW, 8, TILE, ACCENT if data and b and not winner else TRACK, 1)
        card.box(x + 8, y + ROW, WIDTH - 16, 1, 0, TRACK)
        slot(x, y, a, winner, "—")
        slot(x, y + ROW, b, winner, "Tur atladı" if data else "—")

    centers = [TOP + block * n + ROW for n in range(first)]
    for turn, size in enumerate(sizes):
        x = 20 + turn * (WIDTH + GAP)
        card.text(x + WIDTH / 2, 74, heading(size), 14, MUTED, anchor="ms")
        for index, center in enumerate(centers):
            data = rounds[turn][index] if turn < len(rounds) else None
            match(x, center - ROW, data)
            if turn + 1 < len(sizes):
                # Her çift, sonraki turdaki maçın ortasında birleşir.
                middle = (centers[index // 2 * 2] + centers[index // 2 * 2 + 1]) / 2
                joint = x + WIDTH + GAP / 2
                card.draw.line(
                    [
                        (point[0] * SCALE, point[1] * SCALE)
                        for point in (
                            (x + WIDTH, center),
                            (joint, center),
                            (joint, middle),
                            (x + WIDTH + GAP, middle),
                        )
                    ],
                    fill=TRACK,
                    width=2 * SCALE,
                )
        if size > 1:
            centers = [(a + b) / 2 for a, b in zip(centers[::2], centers[1::2], strict=True)]
    if third:
        x = 20 + (len(sizes) - 1) * (WIDTH + GAP)
        y = height - 34 - 2 * ROW
        card.text(x + WIDTH / 2, y - 7, "Üçüncülük", 14, MUTED, anchor="ms")
        match(x, y, third)
    return card.png()
