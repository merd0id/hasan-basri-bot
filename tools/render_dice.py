"""3D zar GIF üretici. Bağımlılık: pillow, numpy.

render_spin(result) -> (gif_bytes, png_bytes, toplam_sure_sn)
Zar rastgele eksenlerde döner, yavaşlar ve `result` yüzü öne bakacak şekilde durur.
"""

import io
import math
import random
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

BG = (43, 45, 49)  # Discord embed arka plan rengi
SIZE = 360  # çıktı boyutu (px)
SS = 2  # süper-örnekleme (kenar yumuşatma)
FRAMES = 56
FRAME_MS = 50
HOLD_MS = 1500  # son karede bekleme

# (normal, u ekseni, v ekseni, değer) - karşılıklı yüzlerin toplamı 7
FACES = [
    ((0, 0, 1), (1, 0, 0), (0, 1, 0), 1),
    ((0, 0, -1), (-1, 0, 0), (0, 1, 0), 6),
    ((1, 0, 0), (0, 0, -1), (0, 1, 0), 3),
    ((-1, 0, 0), (0, 0, 1), (0, 1, 0), 4),
    ((0, 1, 0), (1, 0, 0), (0, 0, -1), 2),
    ((0, -1, 0), (1, 0, 0), (0, 0, 1), 5),
]
PIPS = {
    1: [(0, 0)],
    2: [(-1, -1), (1, 1)],
    3: [(-1, -1), (0, 0), (1, 1)],
    4: [(-1, -1), (1, -1), (-1, 1), (1, 1)],
    5: [(-1, -1), (1, -1), (0, 0), (-1, 1), (1, 1)],
    6: [(-1, -1), (-1, 0), (-1, 1), (1, -1), (1, 0), (1, 1)],
}
LIGHT = np.array([-0.4, 0.7, 0.6])
LIGHT = LIGHT / np.linalg.norm(LIGHT)


# Bir eksen çevresindeki dönüşü matrise çevirir. Zarın bütün hareketleri bu matrislerden kurulur.
# Çağıran: face_to_front, render_spin.
def rot_axis(axis, angle):
    a = np.array(axis, dtype=float)
    a /= np.linalg.norm(a)
    k = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + math.sin(angle) * k + (1 - math.cos(angle)) * (k @ k)


# İstenen zar yüzünü kameraya getiren dönüşü bulur, animasyon böylece doğru sonuçta biter.
# Çağıran: render_spin.
# Kullandığı: rot_axis.
def face_to_front(value):
    """`value` yüzünü +z (kameraya) çeviren döndürme matrisi."""
    n = np.array(next(f[0] for f in FACES if f[3] == value), dtype=float)
    z = np.array([0.0, 0.0, 1.0])
    if np.allclose(n, z):
        return np.eye(3)
    if np.allclose(n, -z):
        return rot_axis((0, 1, 0), math.pi)
    axis = np.cross(n, z)
    return rot_axis(axis, math.acos(float(np.clip(n @ z, -1, 1))))


# Üç boyutlu noktayı perspektifle resim konumuna çevirir.
# Çağıran: draw_frame.
def project(p, s, cx, cy):
    persp = 6.0 / (6.0 - p[2])
    return (cx + s * p[0] * persp, cy - s * p[1] * persp)


# Zarın görünen yüzlerini, noktalarını, ışığını ve gölgesini tek kareye çizer.
# Çağıran: render_spin.
# Kullandığı: project.
def draw_frame(M, hop, size):
    W = size * SS
    img = Image.new("RGB", (W, W), BG)
    d = ImageDraw.Draw(img)
    s = W * 0.2
    cx, cy = W / 2, W / 2 - hop * W

    # gölge (zıpladıkça küçülür/silikleşir)
    sh = 1.0 - min(hop * 3.5, 0.5)
    rw, rh = s * 1.45 * sh, s * 0.34 * sh
    sy = W / 2 + s * 1.9
    d.ellipse([cx - rw, sy - rh, cx + rw, sy + rh], fill=(30, 31, 34))

    for n, u, v, val in FACES:
        n, u, v = (np.array(x, dtype=float) for x in (n, u, v))
        nt = M @ n
        if nt[2] <= 0.02:
            continue
        corners = [n + su * u + sv * v for su, sv in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        poly = [project(M @ c, s, cx, cy) for c in corners]
        shade = 0.5 + 0.5 * max(0.0, float(nt @ LIGHT))
        col = tuple(int(c * shade) for c in (246, 244, 238))
        d.polygon(poly, fill=col, outline=(150, 148, 142))
        pip_col = (200, 30, 40) if val == 1 else (24, 24, 28)
        pip_col = tuple(int(c * (0.6 + 0.4 * shade)) for c in pip_col)
        r = 0.2 if val == 1 else 0.17
        for px, py in PIPS[val]:
            c0 = n + u * px * 0.5 + v * py * 0.5
            pts = []
            for k in range(16):
                a = 2 * math.pi * k / 16
                pts.append(project(M @ (c0 + r * math.cos(a) * u + r * math.sin(a) * v), s, cx, cy))
            d.polygon(pts, fill=pip_col)
    return img.resize((size, size), Image.LANCZOS)


# İstenen yüzde yavaşlayıp duran zar animasyonunu ve son karesini üretir.
# Çağıran: modül düzeyi.
# Kullandığı: rot_axis, face_to_front, draw_frame.
def render_spin(result, size=SIZE):
    face, quarter = {5: (1, 2), 7: (6, 1), 8: (6, 2)}.get(result, (result, 0))
    rv = rot_axis((0, 0, 1), quarter * math.pi / 2) @ face_to_front(face)
    tilt = rot_axis((1, 0, 0), math.radians(-24)) @ rot_axis((0, 1, 0), math.radians(32))
    a1 = np.random.randn(3)
    a2 = np.random.randn(3)
    k1, k2 = random.choice([2, 3]), random.choice([2, 3, 4])
    frames = []
    for i in range(FRAMES):
        t = i / (FRAMES - 1)
        e = 1 - (1 - t) ** 3  # yavaşlayarak dur
        spin = rot_axis(a1, 2 * math.pi * k1 * e) @ rot_axis(a2, 2 * math.pi * k2 * e)
        M = tilt @ spin @ rv
        hop = 0.11 * (1 - t) * abs(math.sin(t * math.pi * 4))
        frames.append(draw_frame(M, hop, size))

    durations = [FRAME_MS] * (FRAMES - 1) + [HOLD_MS]
    gif = io.BytesIO()
    frames[0].save(
        gif,
        format="GIF",
        save_all=True,
        append_images=frames[1:],
        duration=durations,
        optimize=False,
    )
    png = io.BytesIO()
    frames[-1].save(png, format="PNG")
    total = (FRAMES * FRAME_MS) / 1000
    return gif.getvalue(), png.getvalue(), total


if __name__ == "__main__":
    out = Path(__file__).resolve().parents[1] / "services" / "assets"
    out.mkdir(exist_ok=True, parents=True)
    random.seed(42)
    np.random.seed(42)
    for face in range(1, 9):
        gif, png, _ = render_spin(face)
        (out / f"die-{face}.gif").write_bytes(gif)
        (out / f"die-{face}.png").write_bytes(png)
