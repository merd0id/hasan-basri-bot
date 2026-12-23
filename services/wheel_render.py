"""İzometrik rulet çarkı animasyonu. Bağımlılık: Pillow.

render_spin(result) -> (gif_bytes, png_bytes, toplam_sure_sn)
Çark bir yöne döner, top ters yöne atılır, yavaşlayıp içeri düşer, sekerek
`result` numaralı cebe oturur.
"""

import io
import math
import random
from threading import Lock

from PIL import Image, ImageDraw, ImageFont

from services.games import WHEEL as ORDER

RED = set(ORDER[1::2])
COLORS = {"g": (26, 127, 60), "r": (179, 32, 42), "b": (22, 22, 26)}

W, H = 560, 320  # çıktı boyutu
SS = 1  # süper-örnekleme
S, K = 240, 0.5  # çark yarıçapı, izometrik dikey ölçek
CX, CY = 280, 150
DEPTH = 28
DELTA = 2 * math.pi / 37
BG = (43, 45, 49)  # Discord embed arka planı
GOLD = (212, 175, 55)

SPIN_SEC = 7.2
FPS = 22
HOLD_MS = 2500

_BOLD = [
    "DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "arialbd.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "Arial Bold.ttf",
]


# Çarkın sayıları için sistemdeki ilk uygun kalın yazı tipini açar. Hiçbiri yoksa Pillow'un kendi
# yazı tipini kullanır.
# Çağıran: build_wheel_texture.
def font(size):
    for c in _BOLD:
        try:
            return ImageFont.truetype(c, size)
        except OSError:
            pass
    return ImageFont.load_default(size)


# Rulet sayısının renk kodunu bulur. Doku çizimi cep rengini buradan seçer.
# Çağıran: build_wheel_texture.
def col(n):
    return "g" if n == 0 else ("r" if n in RED else "b")


# Renk durakları arasında verilen oran için ara renk hesaplar. Ahşap ve metal geçişleri bununla
# çizilir.
# Çağıran: disks, build_wheel_texture, draw_hub.
def lerp_stops(stops, t):
    t = max(0.0, min(1.0, t)) * (len(stops) - 1)
    i = min(int(t), len(stops) - 2)
    f = t - i
    a, b = stops[i], stops[i + 1]
    return tuple(int(a[k] + (b[k] - a[k]) * f) for k in range(3))


# Merkez ve yarıçapa göre yatık elips çizer. Çarkın eğik bakışı K oranından gelir.
# Çağıran: disks, build_background, draw_hub.
def ellipse(d, cx, cy, r, fill=None, outline=None, width=1):
    d.ellipse([cx - r, cy - r * K, cx + r, cy + r * K], fill=fill, outline=outline, width=width)


# İç içe elipslerle parlak halka üretir. Kenar, top yolu ve metal şerit aynı yöntemi kullanır.
# Çağıran: build_background.
# Kullandığı: ellipse, lerp_stops.
def disks(d, cx, cy, r_out, r_in, stops, steps=28):
    """Dıştan içe eşmerkezli elipslerle radyal gradyanlı halka (iç kısım sonradan boyanır)."""
    for i in range(steps + 1):
        r = r_out + (r_in - r_out) * i / steps
        ellipse(d, cx, cy, r, fill=lerp_stops(stops, i / steps))


# Dönmeyen ahşap gövdeyi ve top yolunu bir kez çizer. Her karede baştan çizilmediği için animasyon
# daha hızlı oluşur.
# Çağıran: Renderer.
# Kullandığı: ellipse, disks.
def build_background():
    img = Image.new("RGBA", (W * SS, H * SS), BG + (255,))
    d = ImageDraw.Draw(img)
    cx, cy, s = CX * SS, CY * SS, S * SS
    for dd in range(DEPTH, 0, -1):
        ellipse(d, cx, cy + dd * SS, s, fill=(70 - dd, int(40 - dd * 0.6), int(20 - dd * 0.3)))
    # kenar (ahşap), top yolu, eğim halkası
    disks(d, cx, cy, s, s * 0.92, [(160, 106, 53), (107, 63, 29), (160, 106, 53)])
    ellipse(d, cx, cy, s, outline=GOLD, width=3)
    ellipse(d, cx, cy, s * 0.92, outline=GOLD, width=3)
    disks(d, cx, cy, s * 0.92, s * 0.76, [(90, 58, 32), (44, 27, 14), (74, 46, 24)])
    disks(d, cx, cy, s * 0.76, s * 0.70, [(122, 90, 16), (230, 198, 90), (154, 116, 24)], steps=8)
    return img


# Yay üzerindeki noktaları hesaplar. Cep ve iç koni dilimleri iki yayın noktalarından kapalı şekil
# olarak kurulur.
# Çağıran: build_wheel_texture.
def arc_pts(c, r, a0, a1, n=10):
    return [
        (c + r * math.cos(a0 + (a1 - a0) * i / n), c + r * math.sin(a0 + (a1 - a0) * i / n))
        for i in range(n + 1)
    ]


# Sayıyı ayrı katmanda çizip döndürür ve çarka yapıştırır. Her sayı kendi cebinin yönüne bakar.
# Çağıran: build_wheel_texture.
def paste_text(img, text, pos, angle_deg, fnt, fill):
    bbox = fnt.getbbox(text)
    tw, th = bbox[2] - bbox[0] + 8, bbox[3] - bbox[1] + 8
    t = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    ImageDraw.Draw(t).text((tw // 2, th // 2), text, font=fnt, fill=fill, anchor="mm")
    t = t.rotate(angle_deg, resample=Image.BICUBIC, expand=True)
    img.alpha_composite(t, (int(pos[0] - t.width / 2), int(pos[1] - t.height / 2)))


# Bütün cepleri ve sayıları üstten görünümde tek dokuya çizer. Kareler bu dokuyu yalnızca döndürüp
# yassılaştırır.
# Çağıran: Renderer.
# Kullandığı: arc_pts, col, font, paste_text, lerp_stops.
def build_wheel_texture():
    """Üstten görünüm: cepler, numaralar, iç koni. Karelerde döndürülüp ezilir."""
    size = 2 * S * SS
    c = size // 2
    s = S * SS
    tex = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(tex)
    for i, n in enumerate(ORDER):
        a0, a1 = i * DELTA, (i + 1) * DELTA
        poly = arc_pts(c, s * 0.70, a0, a1) + arc_pts(c, s * 0.50, a1, a0)
        d.polygon(poly, fill=COLORS[col(n)] + (255,), outline=GOLD + (255,))
    fnt = font(15 * SS)
    for i, n in enumerate(ORDER):
        a = (i + 0.5) * DELTA
        pos = (c + s * 0.64 * math.cos(a), c + s * 0.64 * math.sin(a))
        paste_text(tex, str(n), pos, -(math.degrees(a) + 90), fnt, (255, 255, 255, 255))
    # iç koni
    for k in range(29):
        r = s * 0.50 - s * 0.20 * k / 28
        d.ellipse(
            [c - r, c - r, c + r, c + r],
            fill=lerp_stops([(90, 52, 20), (138, 85, 36), (63, 36, 16)], k / 28) + (255,),
        )
    over = Image.new("RGBA", tex.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(over)
    for k in range(8):
        a0, a1 = k * math.pi / 4, k * math.pi / 4 + math.pi / 8
        od.polygon(arc_pts(c, s * 0.50, a0, a1) + arc_pts(c, s * 0.30, a1, a0), fill=(0, 0, 0, 51))
    tex.alpha_composite(over)
    d = ImageDraw.Draw(tex)
    d.ellipse(
        [c - s * 0.50, c - s * 0.50, c + s * 0.50, c + s * 0.50], outline=GOLD + (255,), width=3
    )
    d.ellipse(
        [c - s * 0.30, c - s * 0.30, c + s * 0.30, c + s * 0.30],
        fill=(43, 26, 13, 255),
        outline=GOLD + (255,),
        width=3,
    )
    return tex


# Topu açı, uzaklık ve yükseklikten ekrandaki yerine koyar. Üç dairenin tonu topa hacim verir.
# Çağıran: Renderer.frame.
def draw_ball(d, th, r, z):
    x = (CX + r * S * math.cos(th)) * SS
    y = (CY + r * S * math.sin(th) * K - z - 1) * SS
    rr = 6.5 * SS
    d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=(185, 185, 190))
    r2 = rr * 0.72
    d.ellipse([x - r2 - 1, y - r2 - 1, x + r2 - 1, y + r2 - 1], fill=(235, 235, 238))
    r3 = rr * 0.32
    d.ellipse(
        [x - rr * 0.45 - r3, y - rr * 0.45 - r3, x - rr * 0.45 + r3, y - rr * 0.45 + r3],
        fill=(255, 255, 255),
    )


# Ortadaki metal göbeği ve dönen dört kolu çizer. Topun önünde veya arkasında kalabilmesi için ayrı
# katmandır.
# Çağıran: Renderer.frame.
# Kullandığı: ellipse, lerp_stops.
def draw_hub(d, wa):
    cx, cy = CX * SS, CY * SS
    for h in range(17):
        ellipse(d, cx, cy - h * SS, S * SS * 0.17, fill=(120 + h * 5, 88 + h * 4, 20 + h))
    top = cy - 16 * SS
    for i in range(10):
        ellipse(
            d,
            cx,
            top,
            S * SS * 0.17 * (1 - i / 10),
            fill=lerp_stops([(201, 162, 39), (255, 241, 176)], i / 9),
        )
    for k in range(4):
        a = wa + k * math.pi / 2
        ex, ey = cx + math.cos(a) * S * SS * 0.27, top + math.sin(a) * S * SS * 0.27 * K
        d.line([cx, top, ex, ey], fill=(201, 162, 39), width=5 * SS)
        d.ellipse([ex - 6 * SS, ey - 6 * SS, ex + 6 * SS, ey + 6 * SS], fill=(243, 213, 104))
    r = S * SS * 0.05
    ellipse(d, cx, top, r, fill=(255, 246, 200))


# Sabit gövde ve çark dokusunu bir animasyon boyunca saklar. _spin her kareyi bundan ister.
# Kullanan: _spin.
class Renderer:
    # Pahalı iki çizimi baştan hazırlar. Karelerde aynı işin yüzlerce kez yapılmasını önler.
    # Kullandığı: build_background, build_wheel_texture.
    def __init__(self):
        self.bg = build_background()
        self.tex = build_wheel_texture()
        self.sq_h = int(self.tex.height * K)

    # Çarkı istenen açıya getirip topu doğru derinlikte yerleştirir. Son boyuta küçülterek tek
    # animasyon karesi verir.
    # Kullandığı: draw_ball, draw_hub.
    def frame(self, wa, ball=None):
        img = self.bg.copy()
        rot = self.tex.rotate(-math.degrees(wa), resample=Image.BICUBIC)
        sq = rot.resize((rot.width, self.sq_h), Image.LANCZOS)
        img.alpha_composite(sq, (CX * SS - sq.width // 2, CY * SS - sq.height // 2))
        d = ImageDraw.Draw(img)
        if ball and math.sin(ball[0]) < 0:
            draw_ball(d, *ball)
        draw_hub(d, wa)
        if ball and math.sin(ball[0]) >= 0:
            draw_ball(d, *ball)
        return img.convert("RGB").resize((W, H), Image.LANCZOS)


# Kareleri süreleriyle tek GIF dosyasında birleştirir. Diske yazmadan bayt olarak döndürür.
# Çağıran: _spin.
def to_gif(frames, durations):
    buf = io.BytesIO()
    frames[0].save(
        buf,
        format="GIF",
        save_all=True,
        append_images=frames[1:],
        duration=durations,
        optimize=False,
    )
    return buf.getvalue()


_render_lock = Lock()


# Rulet animasyonunu kilit altında üretir. Aynı anda iki masa oynansa da bellek kullanımı iki
# katına çıkmaz.
# Çağıran: cogs.casino.show, services.casino_art.animation.
# Kullandığı: _spin.
def render_spin(result, fps=FPS, spin_sec=SPIN_SEC):
    # Birden fazla masanın yüksek bellek kullanan kareleri aynı anda üretmesini önle.
    with _render_lock:
        return _spin(result, fps, spin_sec)


# Çark ve topun yavaşlama yollarını hesaplar, kareleri çizer. Topun son karede verilen sayının
# cebinde durmasını sağlar.
# Çağıran: render_spin.
# Kullandığı: Renderer, to_gif.
def _spin(result, fps, spin_sec):
    rd = Renderer()
    idx = ORDER.index(result)
    nw = 1.5 + random.random() * 0.4
    b0 = random.random() * math.tau
    # Son cebi üstte, numarası okunur durumda bırak.
    w_end = -math.pi / 2 - (idx + 0.5) * DELTA
    w0 = w_end - math.tau * nw
    target = w_end + (idx + 0.5) * DELTA
    x = (b0 - target) / (2 * math.pi)
    nb = 6 + (x - math.floor(x)) + random.choice([0, 1])

    n = int(spin_sec * fps)
    # Tüm RGB karelerini bellekte tutmadan tek paletle kodla.
    final = rd.frame(w_end, (target, 0.55, 0.0)).quantize(255, method=Image.MEDIANCUT)
    frames = []
    for i in range(n):
        t = i / (n - 1)
        wa = w0 + 2 * math.pi * nw * (1 - (1 - t) ** 2)
        th = b0 - 2 * math.pi * nb * (1 - (1 - t) ** 2.2)
        u = max(0.0, min(1.0, (t - 0.62) / 0.34))
        r = 0.84 - (0.84 - 0.55) * u**1.5
        z = 0.0
        if 0 < u < 1:
            r += 0.045 * (1 - u) * math.sin(u * 38)
            z = 12 * (1 - u) ** 1.5 * abs(math.sin(u * 20))
        frames.append(rd.frame(wa, (th, r, z)).quantize(palette=final, dither=0))

    frames.append(final)
    durations = [10 * (round((i + 1) * 100 / fps) - round(i * 100 / fps)) for i in range(n)] + [
        HOLD_MS
    ]
    gif = to_gif(frames, durations)
    png = io.BytesIO()
    with Image.open(io.BytesIO(gif)) as decoded:
        decoded.seek(decoded.n_frames - 1)
        decoded.convert("RGB").save(png, format="PNG")
    return gif, png.getvalue(), spin_sec
