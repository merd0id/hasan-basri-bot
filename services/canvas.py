"""Bütün görsel kartların ortak zemini, yazı tipi ve çizim araçları."""

from functools import lru_cache
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageOps

from core import theme

OUTER = "#23272A"
PANEL = "#111315"
TILE = "#1D2023"
TRACK = "#484B4E"
WHITE = "#FFFFFF"
MUTED = "#A3A7AC"
ACCENT = theme.css(theme.ACCENT)
GOLD = theme.css(theme.GOLD)
RED = "#F47B7B"  # Koyu panelde yazı olarak okunması için embed kırmızısından açık.
MEDALS = {"#1": GOLD, "#2": "#C3CCD6", "#3": "#D98B4A"}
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
FONTS = Path(__file__).parent / "assets/fonts"


@lru_cache(maxsize=80)
def font(size, bold=True):
    """Her platformda aynı görünen, depoyla gelen Inter yazı tipini yükle."""
    return ImageFont.truetype(str(FONTS / f"Inter-{'Bold' if bold else 'Medium'}.otf"), size)


@lru_cache(maxsize=80)
def symbols(size, bold=True):
    """Inter'de bulunmayan simgeler için sistem yazı tipini, yoksa Inter'i döndür."""
    for name in ("DejaVuSans-Bold.ttf", "arialbd.ttf") if bold else ("DejaVuSans.ttf", "arial.ttf"):
        for folder in ("/usr/share/fonts/truetype/dejavu", "C:/Windows/Fonts"):
            if (Path(folder) / name).exists():
                return ImageFont.truetype(str(Path(folder) / name), size)
    mac = Path("/System/Library/Fonts/Supplemental") / ("Arial Bold.ttf" if bold else "Arial.ttf")
    return ImageFont.truetype(str(mac), size) if mac.exists() else font(size, bold)


@lru_cache(maxsize=4096)
def has_glyph(char, fallback=False):
    """Yazı tipinin simgeyi boş kutu yerine gerçekten çizebildiğini doğrula."""
    face = symbols(36) if fallback else font(36)
    return char == " " or bytes(face.getmask(char)) != bytes(face.getmask(chr(0x10FFFF)))


def runs(text):
    """Metni Inter ve yedek yazı tipiyle çizilecek parçalara ayır."""
    parts = []
    for char in text:
        fallback = not has_glyph(char) and has_glyph(char, True)
        if parts and parts[-1][0] == fallback:
            parts[-1][1] += char
        else:
            parts.append([fallback, char])
    return parts


def grouped(value):
    """Sayıyı kısaltmadan, binlik ayırıcıyla yaz."""
    return f"{value:,}".replace(",", ".")


def number(value):
    """Büyük sayıları karta sığacak biçimde kısalt."""
    for limit, suffix in ((1_000_000, "M"), (10_000, "B")):
        if value >= limit:
            # Yukarı yuvarlama, henüz ulaşılmamış bir puanı göstermesin.
            tenths = value * 10 // (1_000_000 if suffix == "M" else 1000)
            return f"{tenths // 10}" + (f",{tenths % 10}" if tenths % 10 else "") + suffix
    return grouped(value)


def mix(color, base, amount):
    """color rengini base üzerine amount oranında karıştır."""
    pairs = zip(bytes.fromhex(color[1:]), bytes.fromhex(base[1:]), strict=True)
    return "#" + "".join(f"{round(b + (a - b) * amount):02X}" for a, b in pairs)


class Canvas:
    """Şekilleri iki kat büyük çizip küçülterek kenarları yumuşat."""

    def __init__(self, width, height, background=OUTER):
        self.size = width, height
        self.image = Image.new("RGB", (width * SCALE, height * SCALE), background)
        self.draw = ImageDraw.Draw(self.image)

    def panel(self, margin=20, radius=16):
        """Kartın içeriğini taşıyan koyu paneli çiz."""
        width, height = self.size
        self.box(margin, margin, width - 2 * margin, height - 2 * margin, radius, PANEL)

    def box(self, x, y, width, height, radius, fill, outline=None, line=0):
        self.draw.rounded_rectangle(
            (x * SCALE, y * SCALE, (x + width) * SCALE - 1, (y + height) * SCALE - 1),
            radius * SCALE,
            fill=fill,
            outline=outline,
            width=line * SCALE,
        )

    def circle(self, x, y, radius, fill=None, outline=None, line=0):
        """Merkezi verilen daireyi çiz."""
        self.draw.ellipse(
            tuple(v * SCALE for v in (x - radius, y - radius, x + radius, y + radius)),
            fill=fill,
            outline=outline,
            width=line * SCALE,
        )

    def line(self, points, fill, width=1):
        self.draw.line([(x * SCALE, y * SCALE) for x, y in points], fill=fill, width=width * SCALE)

    def width(self, text, size, bold=True):
        return (
            sum(
                self.draw.textlength(part, font=(symbols if fallback else font)(size * SCALE, bold))
                for fallback, part in runs(text)
            )
            / SCALE
        )

    def text(self, x, y, text, size, color=WHITE, *, bold=True, anchor="ls", limit=None):
        """Metni yaz ve genişliğini döndür. limit aşılırsa sonunu kısalt."""
        if limit is not None and self.width(text, size, bold) > limit:
            while text and self.width(text + "…", size, bold) > limit:
                text = text[:-1]
            text = text.rstrip() + "…"
        total = self.width(text, size, bold)
        left = x - {"l": 0, "m": total / 2, "r": total}[anchor[0]]
        for fallback, part in runs(text):
            face = (symbols if fallback else font)(size * SCALE, bold)
            self.draw.text(
                (left * SCALE, y * SCALE), part, font=face, fill=color, anchor="l" + anchor[1]
            )
            left += self.draw.textlength(part, font=face) / SCALE
        return total

    def fit(self, x, y, text, size, color=WHITE, *, limit, smallest=16, anchor="ls"):
        """Kesilmemesi gereken değeri alana sığana kadar küçült."""
        while size > smallest and self.width(text, size) > limit:
            size -= 1
        return self.text(x, y, text, size, color, anchor=anchor, limit=limit)

    def tile(self, x, y, width, height, label, value, color=WHITE, size=30):
        """Başlığı üstte, değeri altta duran bilgi kutusunu çiz."""
        self.box(x, y, width, height, 12, TILE)
        middle = y + height / 2
        self.text(x + 20, middle - size * 0.32, label, 17, MUTED, limit=width - 40)
        self.fit(x + 20, middle + size * 0.85, str(value), size, color, limit=width - 40)

    def name(self, value):
        """Hiçbir yazı tipinde bulunmayan simgeleri boş kutu olarak çizme."""
        shown = "".join(c for c in value[:64] if has_glyph(c) or has_glyph(c, True))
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
        """XP çubuğunu çiz ve dolu alanın maskesini döndür.

        rim, üyenin /kart ile seçtiği dış çerçeve rengidir.
        """
        if rim:
            self.box(x - 3, y - 3, width + 6, height + 6, (height + 6) // 2, rim)
        self.box(x, y, width, height, height // 2, TRACK)
        filled = max(0, min(width, width * earned // required))
        clip = Image.new("L", self.image.size)
        if filled:
            # Dar dolgu da çubuğun yuvarlak sol kenarından taşmamalı.
            radius = height * SCALE // 2
            left, top = x * SCALE, y * SCALE
            bottom = top + height * SCALE - 1
            mask = Image.new("L", self.image.size)
            ImageDraw.Draw(mask).rounded_rectangle(
                (left, top, left + width * SCALE - 1, bottom), radius, fill=255
            )
            start = min(left, left + (filled - height) * SCALE)
            ImageDraw.Draw(clip).rounded_rectangle(
                (start, top, left + filled * SCALE - 1, bottom), radius, fill=255
            )
            clip = ImageChops.multiply(clip, mask)
            self.image.paste(color, (0, 0, *self.image.size), clip)
        return clip

    def finish(self):
        """Kartı gerçek boyutuna indir."""
        return self.image.resize(self.size, Image.Resampling.LANCZOS)

    def png(self):
        output = BytesIO()
        self.finish().save(output, "PNG")
        output.seek(0)
        return output
