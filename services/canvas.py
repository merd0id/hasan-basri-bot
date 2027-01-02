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
BOOST = theme.css(theme.BOOST)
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
    "takviye": ("#4A1D52", BOOST),
}
SCALE = 2
FONTS = Path(__file__).parent / "assets/fonts"


# Depodaki Inter dosyasını istenen boyutta açar. Aynı boyut tekrar istenince dosya okunmasın diye
# sonuç önbellekte kalır.
# Çağıran: symbols, has_glyph, Canvas.width, Canvas.text ve 4 yer daha.
@lru_cache(maxsize=80)
def font(size, bold=True):
    """Her platformda aynı görünen, depoyla gelen Inter yazı tipini yükle."""
    return ImageFont.truetype(str(FONTS / f"Inter-{'Bold' if bold else 'Medium'}.otf"), size)


# Kart işaretleri gibi simgeler için Linux, Windows ve macOS yazı tiplerini sırayla arar. Hiçbiri
# yoksa çizim durmaz, Inter ile sürer.
# Çağıran: has_glyph, Canvas.width, Canvas.text, services.casino_art.cards ve 1 yer daha.
# Kullandığı: font.
@lru_cache(maxsize=80)
def symbols(size, bold=True):
    """Inter'de bulunmayan simgeler için sistem yazı tipini, yoksa Inter'i döndür."""
    for name in ("DejaVuSans-Bold.ttf", "arialbd.ttf") if bold else ("DejaVuSans.ttf", "arial.ttf"):
        for folder in ("/usr/share/fonts/truetype/dejavu", "C:/Windows/Fonts"):
            if (Path(folder) / name).exists():
                return ImageFont.truetype(str(Path(folder) / name), size)
    mac = Path("/System/Library/Fonts/Supplemental") / ("Arial Bold.ttf" if bold else "Arial.ttf")
    return ImageFont.truetype(str(mac), size) if mac.exists() else font(size, bold)


# Karakterin çizimini, kesin olarak bulunmayan bir karakterin çizimiyle karşılaştırır. Aynıysa yazı
# tipinde karşılığı yoktur.
# Çağıran: runs, Canvas.name.
# Kullandığı: symbols, font.
@lru_cache(maxsize=4096)
def has_glyph(char, fallback=False):
    """Yazı tipinin simgeyi boş kutu yerine gerçekten çizebildiğini doğrula."""
    face = symbols(36) if fallback else font(36)
    return char == " " or bytes(face.getmask(char)) != bytes(face.getmask(chr(0x10FFFF)))


# Ardışık karakterleri aynı yazı tipini kullanan gruplara böler. text ve width bu grupları sırayla
# işleyerek karışık metni doğru ölçer.
# Çağıran: Canvas.width, Canvas.text.
# Kullandığı: has_glyph.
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


# Sayıya Türkçe binlik noktası koyar. Kesin değer gereken bakiye ve toplamlarda kullanılır.
# Çağıran: cogs.ranks.Ranks.graph, number, services.cards.render, services.cards.wallet_card ve 5
# yer daha.
def grouped(value):
    """Sayıyı kısaltmadan, binlik ayırıcıyla yaz."""
    return f"{value:,}".replace(",", ".")


# Bin ve milyonları B ve M ile kısaltır. Dar çubuk ve grafik etiketlerinde sayı taşmasını önler.
# Çağıran: services.cards.render, services.cards.profile_card, services.social_cards.rank_card,
# services.social_cards.promotion_card.
# Kullandığı: grouped.
def number(value):
    """Büyük sayıları karta sığacak biçimde kısalt."""
    for limit, suffix in ((1_000_000, "M"), (10_000, "B")):
        if value >= limit:
            # Yukarı yuvarlama, henüz ulaşılmamış bir puanı göstermesin.
            tenths = value * 10 // (1_000_000 if suffix == "M" else 1000)
            return f"{tenths // 10}" + (f",{tenths % 10}" if tenths % 10 else "") + suffix
    return grouped(value)


# İki HEX rengin ara tonunu üretir. Kartlardaki soluk sütun ve desenler saydamlık kullanmadan bu
# renkle çizilir.
# Çağıran: services.cards.render, services.cards.birthday_card, services.cards.activity_chart,
# services.cards.hourly_chart ve 1 yer daha.
def mix(color, base, amount):
    """color rengini base üzerine amount oranında karıştır."""
    pairs = zip(bytes.fromhex(color[1:]), bytes.fromhex(base[1:]), strict=True)
    return "#" + "".join(f"{round(b + (a - b) * amount):02X}" for a, b in pairs)


# Kartın zeminini ve vurgu rengini seçer. Takviyeci tema seçmediyse takviye temasını alır.
# Çağıran: services.cards.profile_card, services.social_cards.rank_card.
def skin(name, boost):
    """(dış zemin, vurgu rengi) ikilisi."""
    return THEMES.get(name or ("takviye" if boost else None), (OUTER, ACCENT))


# Tüm kartların çizim yüzeyidir; ölçüler gerçek piksel olarak verilir. Büyütme ve küçültmeyi
# içeride yaptığı için çağıran kod ölçekle uğraşmaz.
# Kullanan: services.bracket_card.bracket_card, services.cards.render,
# services.cards.birthday_card, services.cards.wallet_card ve 11 yer daha.
class Canvas:
    """Şekilleri iki kat büyük çizip küçülterek kenarları yumuşat."""

    # Verilen boyutun iki katı büyüklükte boş görüntü açar. Pillow çizim nesnesini de aynı yerde
    # hazırlar.
    def __init__(self, width, height, background=OUTER):
        self.size = width, height
        self.image = Image.new("RGB", (width * SCALE, height * SCALE), background)
        self.draw = ImageDraw.Draw(self.image)

    # Kenardan pay bırakarak yuvarlak köşeli koyu alanı çizer. Bütün kartların aynı çerçeveye sahip
    # olmasını sağlar.
    # Kullandığı: Canvas.box.
    def panel(self, margin=20, radius=16):
        """Kartın içeriğini taşıyan koyu paneli çiz."""
        width, height = self.size
        self.box(margin, margin, width - 2 * margin, height - 2 * margin, radius, PANEL)

    # Ölçeği uygulayıp yuvarlak köşeli dikdörtgen çizer. Panel, kutu, çubuk ve sütunların temel
    # aracıdır.
    # Çağıran: services.bracket_card.bracket_card.match, Canvas.panel, Canvas.tile, Canvas.avatar
    # ve 7 yer daha.
    # Kullandığı: cogs.bot_profile.Editor.draw.
    def box(self, x, y, width, height, radius, fill, outline=None, line=0):
        self.draw.rounded_rectangle(
            (x * SCALE, y * SCALE, (x + width) * SCALE - 1, (y + height) * SCALE - 1),
            radius * SCALE,
            fill=fill,
            outline=outline,
            width=line * SCALE,
        )

    # Merkez ve yarıçapı Pillow'un istediği köşe koordinatlarına çevirir. Coin ve profil desenleri
    # bunu kullanır.
    # Kullandığı: cogs.bot_profile.Editor.draw.
    def circle(self, x, y, radius, fill=None, outline=None, line=0):
        """Merkezi verilen daireyi çiz."""
        self.draw.ellipse(
            tuple(v * SCALE for v in (x - radius, y - radius, x + radius, y + radius)),
            fill=fill,
            outline=outline,
            width=line * SCALE,
        )

    # Noktaları ölçekleyip çizgiyle birleştirir. Grafik eksenleri ve desenler aynı ölçek kuralına
    # uyar.
    # Kullandığı: cogs.bot_profile.Editor.draw.
    def line(self, points, fill, width=1):
        self.draw.line([(x * SCALE, y * SCALE) for x, y in points], fill=fill, width=width * SCALE)

    # Metnin gerçek piksel genişliğini yedek yazı tiplerini de hesaba katarak ölçer. Hizalama ve
    # kısaltma bu ölçüye dayanır.
    # Çağıran: Canvas.text, Canvas.fit.
    # Kullandığı: cogs.bot_profile.Editor.draw, symbols, font, runs.
    def width(self, text, size, bold=True):
        return (
            sum(
                self.draw.textlength(part, font=(symbols if fallback else font)(size * SCALE, bold))
                for fallback, part in runs(text)
            )
            / SCALE
        )

    # Metni istenen hizada, parça parça doğru yazı tipiyle yazar. Döndürdüğü genişlik yanına başka
    # metin yerleştirmek için kullanılır.
    # Çağıran: Canvas.fit, Canvas.tile, Canvas.avatar.
    # Kullandığı: Canvas.width, runs, symbols, font, cogs.bot_profile.Editor.draw.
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

    # Yazıyı sığana kadar küçültür, en küçük boyda da sığmazsa kısaltır. Büyük bakiye ve uzun adlar
    # için kullanılır.
    # Çağıran: Canvas.tile, Canvas.avatar, services.cards.render, services.cards.birthday_card ve 4
    # yer daha.
    # Kullandığı: Canvas.width, Canvas.text.
    def fit(self, x, y, text, size, color=WHITE, *, limit, smallest=16, anchor="ls"):
        """Kesilmemesi gereken değeri alana sığana kadar küçült."""
        while size > smallest and self.width(text, size) > limit:
            size -= 1
        return self.text(x, y, text, size, color, anchor=anchor, limit=limit)

    # İstatistik kutusunu ve içindeki iki satırı çizer. Profil, cüzdan ve özet kartlarında aynı
    # görünüm sağlanır.
    # Çağıran: services.cards.render, services.cards.wallet_card, services.cards.profile_card.
    # Kullandığı: Canvas.box, Canvas.text, Canvas.fit.
    def tile(self, x, y, width, height, label, value, color=WHITE, size=30):
        """Başlığı üstte, değeri altta duran bilgi kutusunu çiz."""
        self.box(x, y, width, height, 12, TILE)
        middle = y + height / 2
        self.text(x + 20, middle - size * 0.32, label, 17, MUTED, limit=width - 40)
        self.fit(x + 20, middle + size * 0.85, str(value), size, color, limit=width - 40)

    # Üye adından çizilemeyecek simgeleri çıkarır ve boşlukları düzeltir. Geriye bir şey kalmazsa
    # "Üye" yazılır.
    # Kullandığı: has_glyph.
    def name(self, value):
        """Hiçbir yazı tipinde bulunmayan simgeleri boş kutu olarak çizme."""
        shown = "".join(c for c in value[:64] if has_glyph(c) or has_glyph(c, True))
        return " ".join(shown.split()) or "Üye"

    # Fotoğrafı daire maskesiyle yapıştırır, bozuk veya eksikse adın ilk harfini çizer. Türkçe i
    # harflerini ayrıca ele alır.
    # Kullandığı: Canvas.box, Canvas.fit, Canvas.text.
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

    # İlerleme çubuğunu taşmadan çizer. Döndürdüğü maske shine içinde ışığın yalnızca dolu bölümde
    # görünmesini sağlar.
    # Çağıran: services.cards.profile_card, services.cards.shine, services.social_cards.rank_card,
    # services.social_cards.promotion_card.
    # Kullandığı: Canvas.box.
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

    # Takviyecinin kartına pembe çerçeve ve süre etiketi ekler. Yer darsa etiket kısalır, hiç
    # sığmazsa yalnızca çerçeve kalır.
    # Çağıran: services.cards.profile_card, services.social_cards.rank_card.
    def boosted(self, x, y, label, limit, frame=True):
        """Etiketi sol üst köşesi (x, y) olacak biçimde yerleştir."""
        if frame:
            width, height = self.size
            self.box(17, 17, width - 34, height - 34, 19, None, BOOST, 3)
        for text in (label, label.split(" ·")[0]):
            wide = self.width(text, 16) + 24
            if wide <= limit:
                self.box(x, y, wide, 26, 13, BOOST)
                self.text(x + 12, y + 13, text, 16, PANEL, anchor="lm")
                return

    # Büyük çizimi kaliteli yöntemle küçültür. Kenarlar bu adımda pürüzsüz hale gelir.
    # Çağıran: Canvas.png.
    def finish(self):
        """Kartı gerçek boyutuna indir."""
        return self.image.resize(self.size, Image.Resampling.LANCZOS)

    # Bitmiş kartı bellekte PNG dosyasına çevirir. Diske geçici dosya yazılmadan Discord'a
    # gönderilebilir.
    # Kullandığı: Canvas.finish.
    def png(self):
        output = BytesIO()
        self.finish().save(output, "PNG")
        output.seek(0)
        return output
