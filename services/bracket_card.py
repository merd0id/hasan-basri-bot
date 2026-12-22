"""Turnuva eşleşmelerini tek görselde gösteren tablo."""

from services.social_cards import ACCENT, MUTED, OUTER, PANEL, SCALE, TRACK, WHITE, Canvas

WIDTH, GAP, ROW, SPACE, TOP = 206, 34, 28, 16, 92
GOLD = "#FFCB2B"


def heading(size):
    return {1: "Final", 2: "Yarı final", 4: "Çeyrek final"}.get(size, f"Son {size * 2}")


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
    card.box(10, 10, width - 20, height - 20, 12, PANEL)
    card.text(24, 46, card.name(title), 24, limit=width - 48)

    def slot(x, y, uid, winner, empty):
        won = uid is not None and uid == winner
        lost = winner is not None and not won
        text = card.name(names.get(uid, "?")) if uid is not None else empty
        color = GOLD if won else MUTED if lost or uid is None else WHITE
        card.text(x + 12, y + ROW / 2, text, 15, color, bold=won, anchor="lm", limit=WIDTH - 24)

    def match(x, y, data):
        a, b, winner = data or (None, None, None)
        card.box(x, y, WIDTH, 2 * ROW, 7, OUTER, ACCENT if data and b and not winner else TRACK, 1)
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
