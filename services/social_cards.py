"""Seviye, sıralama ve üye duyuruları için koyu zeminli, avatarlı kartlar."""

from io import BytesIO

from PIL import Image, ImageDraw, ImageOps

from services.cards import font
from services.ranking import level, level_progress

OUTER = "#23272A"
PANEL = "#111315"
TRACK = "#484B4E"
WHITE = "#FFFFFF"
MUTED = "#A3A7AC"
ACCENT = "#62D3F5"
RED = "#F47B7B"
MEDALS = {"#1": "#FFCB2B", "#2": "#C3CCD6", "#3": "#D98B4A"}
# Dış zemin ve vurgu rengi. Anahtarlar /kart temalarıyla aynıdır.
THEMES = {
    "kutup": ("#1D3E5C", "#94E8FF"),
    "lav": ("#54201A", "#FF7959"),
    "galaksi": ("#3E2160", "#D7A2FF"),
    "orman": ("#14463A", "#65E5B0"),
    "okyanus": ("#123A63", "#48CFFF"),
    "günbatımı": ("#5B2D43", "#FFC670"),
}
SCALE = 2


def number(value):
    """Büyük sayıları karta sığacak biçimde kısalt."""
    for limit, suffix in ((1_000_000, "M"), (10_000, "B")):
        if value >= limit:
            # Yukarı yuvarlama, henüz ulaşılmamış bir puanı göstermesin.
            tenths = value * 10 // (1_000_000 if suffix == "M" else 1000)
            return f"{tenths // 10}" + (f",{tenths % 10}" if tenths % 10 else "") + suffix
    return f"{value:,}".replace(",", ".")


class Canvas:
    """Şekilleri iki kat büyük çizip küçülterek kenarları yumuşat."""

    def __init__(self, width, height, background):
        self.size = width, height
        self.image = Image.new("RGB", (width * SCALE, height * SCALE), background)
        self.draw = ImageDraw.Draw(self.image)

    def box(self, x, y, width, height, radius, fill, outline=None, line=0):
        self.draw.rounded_rectangle(
            (x * SCALE, y * SCALE, (x + width) * SCALE - 1, (y + height) * SCALE - 1),
            radius * SCALE,
            fill=fill,
            outline=outline,
            width=line * SCALE,
        )

    def width(self, text, size, bold=True):
        return self.draw.textlength(text, font=font(size * SCALE, bold)) / SCALE

    def text(self, x, y, text, size, color=WHITE, *, bold=True, anchor="ls", limit=None):
        """Metni yaz ve genişliğini döndür. limit aşılırsa sonunu kısalt."""
        if limit is not None and self.width(text, size, bold) > limit:
            while text and self.width(text + "…", size, bold) > limit:
                text = text[:-1]
            text = text.rstrip() + "…"
        self.draw.text(
            (x * SCALE, y * SCALE), text, font=font(size * SCALE, bold), fill=color, anchor=anchor
        )
        return self.width(text, size, bold)

    def name(self, value):
        """Yazı tipinde bulunmayan simgeleri boş kutu olarak çizme."""
        face = font(36)
        missing = bytes(face.getmask(chr(0x10FFFF)))
        shown = "".join(c for c in value[:64] if c == " " or bytes(face.getmask(c)) != missing)
        return " ".join(shown.split()) or "Üye"

    def avatar(self, x, y, size, photo, name, accent, ring=0):
        """Yuvarlak avatarı, yoksa baş harfi yerleştir."""
        if ring:
            edge = ring * 2
            self.box(x - edge, y - edge, size + 2 * edge, size + 2 * edge, size, accent)
            self.box(x - ring, y - ring, size + 2 * ring, size + 2 * ring, size, PANEL)
        pixels = size * SCALE
        if photo:
            try:
                with Image.open(BytesIO(photo)) as source:
                    layer = source.convert("RGBA")
                face = Image.new("RGBA", layer.size, TRACK)
                face.alpha_composite(layer)
                face = ImageOps.fit(face.convert("RGB"), (pixels, pixels))
                mask = Image.new("L", (pixels, pixels))
                ImageDraw.Draw(mask).ellipse((0, 0, pixels - 1, pixels - 1), fill=255)
                self.image.paste(face, (x * SCALE, y * SCALE), mask)
                return
            except (OSError, ValueError):
                pass
        self.box(x, y, size, size, size // 2, TRACK)
        initial = {"i": "İ", "ı": "I"}.get(name[0], name[0].upper())[:1]
        self.text(x + size / 2, y + size / 2, initial, max(12, size * 9 // 20), accent, anchor="mm")

    def bar(self, x, y, width, height, earned, required, color, rim=None):
        """XP çubuğunu çiz. rim, üyenin /kart ile seçtiği dış çerçeve rengidir."""
        if rim:
            self.box(x - 3, y - 3, width + 6, height + 6, (height + 6) // 2, rim)
        self.box(x, y, width, height, height // 2, TRACK)
        filled = max(0, min(width, width * earned // required))
        if filled:
            # Dar dolgu da çubuğun yuvarlak sol kenarından taşmamalı.
            mask = Image.new("L", self.image.size)
            pen = ImageDraw.Draw(mask)
            left, top = x * SCALE, y * SCALE
            shape = (left, top, left + width * SCALE - 1, top + height * SCALE - 1)
            pen.rounded_rectangle(shape, height * SCALE // 2, fill=255)
            layer = Image.new("L", self.image.size)
            start = left + (filled - height) * SCALE
            ImageDraw.Draw(layer).rounded_rectangle(
                (min(left, start), top, left + filled * SCALE - 1, shape[3]),
                height * SCALE // 2,
                fill=255,
            )
            clip = Image.new("L", self.image.size)
            clip.paste(layer, (0, 0), mask)
            self.image.paste(color, (0, 0, *self.image.size), clip)

    def png(self):
        output = BytesIO()
        self.image.resize(self.size, Image.Resampling.LANCZOS).save(output, "PNG")
        output.seek(0)
        return output


def rank_card(name, xp, rank, photo=None, theme=None, colors=None):
    """Üyenin sırasını, seviyesini ve XP çubuğunu 934 x 282 karta çiz."""
    colors = colors or {}
    outer, accent = THEMES.get(theme, (OUTER, ACCENT))
    card = Canvas(934, 282, outer)
    card.box(20, 20, 894, 242, 12, PANEL)
    name = card.name(name)
    card.avatar(50, 61, 160, photo, name, accent)
    right = 878
    for title, value, color in (
        ("SEVİYE", str(level(xp)), colors.get("xp") or accent),
        ("SIRA", str(rank), colors.get("rank") or WHITE),
    ):
        right -= card.text(right, 102, value, 58, color, anchor="rs") + 10
        right -= card.text(right, 102, title, 22, color, anchor="rs") + 28
    earned, required = level_progress(xp)
    amount = f" / {number(required)} XP"
    end = 878 - card.text(878, 178, amount, 22, MUTED, anchor="rs")
    end -= card.text(end, 178, number(earned), 22, WHITE, anchor="rs")
    card.text(256, 178, name, 34, limit=end - 256 - 24)
    card.bar(254, 196, 626, 36, earned, required, accent, colors.get("bar"))
    return card.png()


def leaderboard_card(title, subtitle, rows):
    """Bir sayfalık sıralamayı çiz.

    rows öğeleri (sıra, ad, değer, avatar, kendisi mi) biçimindedir.
    """
    card = Canvas(934, 126 + 74 * len(rows) + 14, OUTER)
    card.text(32, 58, title, 32, limit=870)
    card.text(32, 94, subtitle, 20, MUTED, bold=False, limit=870)
    for index, (rank, name, value, photo, own) in enumerate(rows):
        y = 118 + 74 * index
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


def promotion_card(name, previous, current, xp, photo=None):
    """Seviye atlayan üyenin duyurusunu 934 x 282 karta çiz."""
    card = Canvas(934, 282, OUTER)
    card.box(20, 20, 894, 242, 12, PANEL)
    name = card.name(name)
    card.avatar(56, 67, 148, photo, name, ACCENT, 5)
    used = card.text(878, 160, str(current), 84, ACCENT, anchor="rs")
    card.text(878, 84, "SEVİYE", 20, MUTED, anchor="rs")
    limit = 878 - max(used, 90) - 254 - 28
    card.text(254, 90, "SEVİYE ATLADIN!", 24, ACCENT, limit=limit)
    card.text(254, 140, name, 38, limit=limit)
    card.text(254, 176, f"Seviye {previous}  →  Seviye {current}", 21, MUTED, bold=False)
    earned, required = level_progress(xp)
    card.bar(254, 200, 626, 24, earned, required, ACCENT)
    return card.png()


def arrival_png(name, server, count, avatar, leaving):
    """Katılan veya ayrılan üye için avatarı ortalanmış kart çiz."""
    accent = RED if leaving else ACCENT
    card = Canvas(934, 400, OUTER)
    card.box(20, 20, 894, 360, 12, PANEL)
    name = card.name(name)
    card.avatar(387, 52, 160, avatar, name, accent, 5)
    card.text(467, 274, name, 40, anchor="ms", limit=820)
    server = card.name(server)
    ending = "sunucusundan ayrıldı" if leaving else "sunucusuna katıldı"
    while server and card.width(f"{server} {ending}", 24, False) > 820:
        server = server.rstrip("…")[:-1] + "…"
    card.text(467, 314, f"{server} {ending}", 24, WHITE, bold=False, anchor="ms")
    if count is not None:
        total = f"{count:,}".replace(",", ".")
        label = f"{total} üye kaldı" if leaving else f"{total}. üye"
        card.text(467, 350, label, 21, accent, anchor="ms")
    return card.png()
