"""1 liralık madeni para yazı-tura animasyonu. Bağımlılık: pillow, numpy.

render_flip(result, start_side=0) -> (gif_bytes, png_bytes, toplam_sure_sn)
result: 0 = Yazı (1 LİRA yüzü), 1 = Tura (ay-yıldız yüzü)
Para olduğu yerde hızlıca döner, yavaşlar ve `result` yüzü öne bakacak şekilde durur.
"""

import io
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H = 360, 300
SS = 2
CX, CY = 180, 150
R, HH = 112, 7  # yarıçap, yarım kalınlık
BG = (43, 45, 49)

SPIN_SEC = 1.9
FPS = 40
HOLD_MS = 1800

_SANS = [
    "DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "arialbd.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "Arial Bold.ttf",
]
_SERIF = [
    "DejaVuSerif-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
    "georgiab.ttf",
    "timesbd.ttf",
    "/System/Library/Fonts/Supplemental/Georgia Bold.ttf",
]


# Adaylardan bulunan ilk yazı tipini açar, yoksa Pillow'un kendi yazı tipine döner.
# Çağıran: make_face.
def font(cands, size):
    for c in cands:
        try:
            return ImageFont.truetype(c, size)
        except OSError:
            pass
    return ImageFont.load_default(size)


# ---------- matris yardımcıları (satır-major 3x3) ----------
# İki döndürme matrisini çarpar. Paranın eğimi ve dönüşü böyle birleştirilir.
# Çağıran: modül düzeyi, mat_for.
def mul(a, b):
    return (np.array(a).reshape(3, 3) @ np.array(b).reshape(3, 3)).ravel()


# Verilen eksen ve açı için üç boyutlu döndürme matrisi üretir.
# Çağıran: modül düzeyi, mat_for.
def rot(axis, ang):
    ax = np.array(axis, float)
    x, y, z = ax / np.linalg.norm(ax)
    c, s = math.cos(ang), math.sin(ang)
    t = 1 - c
    return np.array(
        [
            t * x * x + c,
            t * x * y - s * z,
            t * x * z + s * y,
            t * x * y + s * z,
            t * y * y + c,
            t * y * z - s * x,
            t * x * z - s * y,
            t * y * z + s * x,
            t * z * z + c,
        ]
    )


TILT = mul(rot([1, 0, 0], -0.35), rot([0, 1, 0], 0.38))
LIGHT = np.array([-0.4, -0.7, 0.6])
LIGHT /= np.linalg.norm(LIGHT)
HALF = LIGHT + np.array([0, 0, 1.0])
HALF /= np.linalg.norm(HALF)


# Paranın o andaki dönüşünü ve hafif yalpalamasını sabit bakış eğimiyle birleştirir.
# Çağıran: render_flip.
# Kullandığı: mul, rot.
def mat_for(theta, yaw=0.0):
    return mul(TILT, mul(rot([0, 1, 0], yaw), rot([1, 0, 0], theta)))


# ---------- doku üretimi ----------
# Metal yüzey için merkezden kenara renk geçişi çizer.
# Çağıran: make_face.
def radial(size, cx, cy, rmax, stops):
    yy, xx = np.mgrid[0:size, 0:size]
    t = np.clip(np.hypot(xx - cx, yy - cy) / rmax, 0, 1)
    pos = np.linspace(0, 1, len(stops))
    ch = [np.interp(t, pos, [s[k] for s in stops]) for k in range(3)]
    return Image.fromarray(np.stack(ch, -1).astype(np.uint8), "RGB")


# Kenarları yumuşatılmış daire maskesi üretir.
# Çağıran: make_face.
def circle_mask(size, cx, cy, r):
    m = Image.new("L", (size * 4, size * 4), 0)
    ImageDraw.Draw(m).ellipse([(cx - r) * 4, (cy - r) * 4, (cx + r) * 4, (cy + r) * 4], fill=255)
    return m.resize((size, size), Image.LANCZOS)


# Tek harfi verilen açıyla döndürüp paranın üzerine yerleştirir.
# Çağıran: arc_text.
def paste_char(img, ch, pos, angle_deg, fnt, fill):
    bb = fnt.getbbox(ch)
    tw, th = bb[2] - bb[0] + 10, bb[3] - bb[1] + 10
    t = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    ImageDraw.Draw(t).text((tw // 2, th // 2), ch, font=fnt, fill=fill, anchor="mm")
    t = t.rotate(angle_deg, resample=Image.BICUBIC, expand=True)
    img.alpha_composite(t, (int(pos[0] - t.width / 2), int(pos[1] - t.height / 2)))


# Yazıyı paranın kenarı boyunca yay üzerinde dizer.
# Çağıran: make_face.
# Kullandığı: paste_char.
def arc_text(img, text, r, fnt, fill):
    d = ImageDraw.Draw(img)
    ws = [d.textlength(c, font=fnt) + 3 for c in text]
    total = sum(ws) / r
    a = -total / 2
    for ch, w in zip(text, ws):
        mid = a + w / r / 2
        pos = (256 + r * math.sin(mid), 256 - r * math.cos(mid))
        if ch != " ":
            paste_char(img, ch, pos, -math.degrees(mid), fnt, fill)
        a += w / r


# Beş köşeli yıldızın çizim noktalarını hesaplar.
# Çağıran: make_face.shapes, make_face.
def star_pts(cx, cy, r, rot_a=-math.pi / 2):
    return [
        (
            cx + (r if i % 2 == 0 else r * 0.4) * math.cos(rot_a + i * math.pi / 5),
            cy + (r if i % 2 == 0 else r * 0.4) * math.sin(rot_a + i * math.pi / 5),
        )
        for i in range(10)
    ]


# Döndürülmüş elipsin noktalarını hesaplar, başak taneleri bununla çizilir.
# Çağıran: make_face.
def ellipse_pts(cx, cy, rx, ry, ang, n=24):
    ca, sa = math.cos(ang), math.sin(ang)
    out = []
    for i in range(n):
        t = 2 * math.pi * i / n
        x, y = rx * math.cos(t), ry * math.sin(t)
        out.append((cx + x * ca - y * sa, cy + x * sa + y * ca))
    return out


# Paranın yazı veya tura yüzünü metal halka ve kabartmalarla çizer. Renderer bu dokuyu her karede
# yeniden kullanır.
# Çağıran: Renderer, tools.render_site.main.
# Kullandığı: radial, circle_mask, ellipse_pts, font, star_pts ve 1 yer daha.
def make_face(kind):
    tex = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
    # gümüş dış halka (iç kısım sonra altın zeminle kaplanır)
    ring = radial(512, 256, 256, 254, [(211, 214, 220), (243, 244, 246), (163, 167, 175)])
    tex.paste(ring, (0, 0), circle_mask(512, 256, 256, 254))
    d = ImageDraw.Draw(tex)
    d.ellipse([10, 10, 502, 502], outline=(138, 142, 151, 255), width=5)
    for i in range(90):
        a = i / 90 * 2 * math.pi
        x, y = 256 + math.cos(a) * 236, 256 + math.sin(a) * 236
        d.ellipse([x - 2.6, y - 2.6, x + 2.6, y + 2.6], fill=(154, 158, 166, 255))
    gold = radial(512, 215, 215, 250, [(255, 240, 166), (226, 188, 60), (184, 144, 28)])
    tex.paste(gold, (0, 0), circle_mask(512, 256, 256, 170))
    d.ellipse([86, 86, 426, 426], outline=(125, 100, 16, 255), width=4)
    d.ellipse([96, 96, 416, 416], outline=(255, 246, 200, 255), width=2)

    # Aynı şekli açık, koyu ve ana renkle kaydırarak kabartma görünümü verir.
    # Çağıran: make_face.
    def emboss(fn):
        for off, c in (
            ((-2, -2), (255, 243, 184, 255)),
            ((2, 2), (111, 86, 12, 255)),
            ((0, 0), (160, 127, 20, 255)),
        ):
            fn(off, c)

    if kind == "yazi":
        for side in (0, 1):
            for k in range(9):
                a = math.radians(110 + k * 17.5)
                x, y = 256 + 135 * math.cos(a), 256 + 135 * math.sin(a)
                ang = a
                if side:
                    x, ang = 512 - x, math.pi - a
                ang += 0.4 if k % 2 else -0.4
                pts = ellipse_pts(x, y, 7, 17, ang)
                d.polygon(pts, fill=(184, 144, 28, 255), outline=(111, 86, 12, 255))
        f1, f2, f3 = font(_SERIF, 190), font(_SERIF, 52), font(_SERIF, 30)

        # Yazı yüzündeki değer ve yıl metnini tek renkte çizer.
        # Çağıran: make_face.
        def txt(off, c):
            d.text((256 + off[0], 214 + off[1]), "1", font=f1, fill=c, anchor="mm")
            d.text((256 + off[0], 324 + off[1]), "LİRA", font=f2, fill=c, anchor="mm")
            d.text((256 + off[0], 376 + off[1]), "2026", font=f3, fill=c, anchor="mm")

        emboss(txt)
    else:
        # Tura yüzündeki ay ve yıldızı tek renkte çizer.
        # Çağıran: make_face.
        # Kullandığı: star_pts.
        def shapes(off, c):
            ox, oy = off
            d.ellipse([212 - 78 + ox, 256 - 78 + oy, 212 + 78 + ox, 256 + 78 + oy], fill=c)
            d.polygon([(x + ox, y + oy) for x, y in star_pts(335, 256, 36)], fill=c)

        emboss(shapes)
        # hilali açmak için iç daireyi altın zeminle kapat
        tex.paste(gold, (0, 0), circle_mask(512, 238, 256, 64))
        # yıldız tekrar çizilmiş zeminin üstünde kalsın diye yeniden çiz
        emboss(
            lambda off, c: d.polygon(
                [(x + off[0], y + off[1]) for x, y in star_pts(335, 256, 36)], fill=c
            )
        )
        fnt = font(_SANS, 34)
        arc_text(tex, "TÜRKİYE CUMHURİYETİ", 208, fnt, (108, 112, 120, 255))
        for k in (-1, 0, 1):
            a = math.pi + k * 0.22
            cx, cy = 256 + 208 * math.sin(a), 256 - 208 * math.cos(a)
            d.polygon(star_pts(cx, cy, 13, a + math.pi), fill=(108, 112, 120, 255))
    return tex


# ---------- kare çizimi ----------
# Paranın iki yüzünü bir kez hazırlayıp animasyon karelerini üretir.
# Kullanan: render_flip.
class Renderer:
    # Yazı ve tura dokularını oluşturur.
    # Kullandığı: make_face.
    def __init__(self):
        self.tex = {0: make_face("yazi"), 1: make_face("tura")}

    # Görünen yüzü açısına göre büker, ışık ve gölge ekleyip kareye koyar.
    # Çağıran: Renderer.frame.
    def face(self, canvas, M, front):
        k = R / 256
        a, b = M[0], M[3]
        c, dd = (M[1], M[4]) if front else (-M[1], -M[4])
        sgn = 1 if front else -1
        e0, f0 = sgn * M[2] * HH, sgn * M[5] * HH
        A = np.array([[a * k, c * k], [b * k, dd * k]]) * SS
        t = np.array([(CX + e0) * SS, (CY + f0) * SS]) - A @ np.array([256, 256])
        inv = np.linalg.inv(A)
        off = -inv @ t
        data = (inv[0, 0], inv[0, 1], off[0], inv[1, 0], inv[1, 1], off[1])
        face = self.tex[0 if front else 1].transform(
            canvas.size, Image.AFFINE, data, resample=Image.BICUBIC
        )
        mask = face.split()[3]
        n = sgn * np.array([M[2], M[5], M[8]])
        b_ = 0.58 + 0.42 * max(0.0, float(n @ LIGHT))
        dark = Image.new("RGBA", canvas.size, (8, 8, 16, 255))
        dark.putalpha(mask.point(lambda v: int(v * (1 - b_) * 0.7)))
        sp = max(0.0, float(n @ HALF)) ** 20
        light = Image.new("RGBA", canvas.size, (255, 255, 255, 255))
        light.putalpha(mask.point(lambda v: int(v * sp * 0.45)))
        canvas.alpha_composite(face)
        canvas.alpha_composite(dark)
        canvas.alpha_composite(light)

    # Paranın kenarını ve ön yüzünü verilen açıda çizer.
    # Kullandığı: Renderer.face.
    def frame(self, M):
        img = Image.new("RGBA", (W * SS, H * SS), BG + (255,))
        d = ImageDraw.Draw(img)
        front = M[8] > 0
        N = 14
        for i in range(N + 1):
            f = i / N if front else 1 - i / N
            dz = -HH + 2 * HH * f
            pts = []
            for j in range(72):
                t = 2 * math.pi * j / 72
                x, y = R * math.cos(t), R * math.sin(t)
                pts.append(
                    (
                        (CX + M[0] * x + M[1] * y + M[2] * dz) * SS,
                        (CY + M[3] * x + M[4] * y + M[5] * dz) * SS,
                    )
                )
            sh = int(150 + f * 60)
            d.polygon(pts, fill=(sh, sh + 3, sh + 10))
        for k in range(72):
            t = k / 72 * 2 * math.pi
            x, y = R * math.cos(t), R * math.sin(t)
            wz = M[6] * x + M[7] * y
            if wz <= 0:
                continue
            wx, wy = M[0] * x + M[1] * y, M[3] * x + M[4] * y
            col = (40, 42, 50) if k % 2 else (225, 227, 232)
            d.line(
                [
                    (CX + wx - M[2] * HH) * SS,
                    (CY + wy - M[5] * HH) * SS,
                    (CX + wx + M[2] * HH) * SS,
                    (CY + wy + M[5] * HH) * SS,
                ],
                fill=col,
                width=1,
            )
        self.face(img, M, front)
        return img.convert("RGB").resize((W, H), Image.LANCZOS)


# Kareleri ortak renk paletiyle GIF yapar. Ortak palet renklerin kareler arasında titremesini
# önler.
# Çağıran: render_flip.
def to_gif(frames, durations):
    sample = Image.new("RGB", (W, H * 6))
    step = max(1, len(frames) // 6)
    for i, f in enumerate(frames[::step][:6]):
        sample.paste(f, (0, i * H))
    pal = sample.quantize(255, method=Image.MEDIANCUT)
    q = [f.quantize(palette=pal, dither=0) for f in frames]
    buf = io.BytesIO()
    q[0].save(
        buf, format="GIF", save_all=True, append_images=q[1:], duration=durations, optimize=False
    )
    return buf.getvalue()


# Paranın istenen yüzde duran animasyonunu ve son karesini üretir. Oyunun kullandığı hazır
# görseller bununla oluşturulur.
# Çağıran: modül düzeyi.
# Kullandığı: Renderer, mat_for, to_gif.
def render_flip(result, start_side=0, fps=FPS, spin_sec=SPIN_SEC):
    rd = Renderer()
    TW = 2 * math.pi
    theta0 = math.pi * start_side
    target = math.pi * result
    delta = ((target - theta0) % TW + TW) % TW
    total = delta + TW * 4
    n = int(spin_sec * fps)
    frames = []
    for i in range(n):
        t = i / (n - 1)
        e = 1 - (1 - t) ** 3
        yaw = 0.4 * math.sin(TW * 1.5 * t) * (1 - t) ** 1.5
        frames.append(rd.frame(mat_for(theta0 + total * e, yaw)))
    final = rd.frame(mat_for(target, 0.0))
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


if __name__ == "__main__":
    out = Path(__file__).resolve().parents[1] / "services" / "assets"
    for result, key in enumerate("YT"):
        gif, still, _ = render_flip(result)
        (out / f"coin-{key}.gif").write_bytes(gif)
        (out / f"coin-{key}-final.png").write_bytes(still)
