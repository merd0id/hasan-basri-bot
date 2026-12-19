"""Zar animasyonu üretimi."""

from math import cos, pi, sin
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

OUT = Path(__file__).resolve().parents[1] / "services" / "assets"
S = 2
SIZE = (480 * S, 240 * S)
PIPS = {
    1: [(0, 0)],
    2: [(-1, -1), (1, 1)],
    3: [(-1, -1), (0, 0), (1, 1)],
    4: [(-1, -1), (1, 1), (-1, 1), (1, -1)],
    5: [(-1, -1), (1, 1), (-1, 1), (1, -1), (0, 0)],
    6: [(x, y) for x in (-1, 1) for y in (-1, 0, 1)],
}


def backdrop():
    """Zarın arka planını hazırla."""
    image = Image.new("RGB", SIZE, "#100E25")
    d = ImageDraw.Draw(image)
    for n in range(100, 0, -1):
        r = n * 6
        d.ellipse(
            (480 - r, 240 - r, 480 + r, 240 + r), fill=(69 - n // 2, 40 - n // 4, 132 - n * 9 // 10)
        )
    for r in (354, 364, 438):
        d.ellipse((480 - r, 240 - r, 480 + r, 240 + r), outline="#503980", width=2)
    for x, y, r in [(76, 76, 9), (112, 124, 4), (53, 165, 3), (141, 53, 3), (90, 188, 6)]:
        for a, b in [(x, y), (480 - x, 240 - y)]:
            d.polygon(
                [
                    (
                        2 * a + cos(i * pi / 4) * r * (2 if i % 2 == 0 else 0.55),
                        2 * b + sin(i * pi / 4) * r * (2 if i % 2 == 0 else 0.55),
                    )
                    for i in range(8)
                ],
                fill="#C4A7FA",
            )
    for w, h, color in [(246, 41, "#7353AC"), (212, 31, "#AD8CED"), (191, 26, "#624894")]:
        d.ellipse((480 - w, 382 - h, 480 + w, 382 + h), outline=color, width=3)
    return image


def frame(bg, face, t):
    # Zar yavaşlayarak döner ve ikinci kez hafifçe sıçrar.
    """Zarın bir animasyon karesini oluştur."""
    u = 1 - (1 - t) ** 2
    hop = abs(sin(t * pi * 2)) * (1 - t) * 30
    cx, cy = 240 - 65 * (1 - u), 121 - hop
    ax, ay, az = 6.6 * (1 - u) + 0.20, 9.1 * (1 - u) - 0.28, 3.5 * (1 - u) - 0.08

    def rotate(x, y, z):
        """Zar geometrisini döndür."""
        y, z = y * cos(ax) - z * sin(ax), y * sin(ax) + z * cos(ax)
        x, z = x * cos(ay) + z * sin(ay), z * cos(ay) - x * sin(ay)
        return x * cos(az) - y * sin(az), x * sin(az) + y * cos(az), z

    image = bg.copy()
    shadow = Image.new("L", SIZE)
    w = 136 - hop
    ImageDraw.Draw(shadow).ellipse((cx * S - w, 356, cx * S + w, 414), fill=210 - int(hop * 3))
    image.paste("#0B0325", (0, 0, *SIZE), shadow.filter(ImageFilter.GaussianBlur(14)))
    d = ImageDraw.Draw(image)
    # Karşılıklı yüzlerin toplamını yedi tut.
    a, b = [n for n in (1, 2, 3) if n not in (face, 7 - face)]
    if face in (2, 4, 6):
        a, b = b, a
    sides = []
    for axis, val in enumerate((a, b, face)):
        for sign in (-1, 1):
            normal = rotate(*(sign if j == axis else 0 for j in range(3)))
            if normal[2] > 0:
                sides.append((normal[2], axis, sign, val if sign > 0 else 7 - val))
    for depth, axis, sign, num in sorted(sides):

        def pt(x, y, axis=axis, sign=sign):
            """Koordinatları çizim düzlemine aktar."""
            xyz = [x, y]
            xyz.insert(axis, sign)
            X, Y, _ = rotate(*xyz)
            return ((cx + X * 52) * S, (cy + Y * 52) * S)

        corners = [pt(x, y) for x, y in [(-1, -1), (1, -1), (1, 1), (-1, 1)]]
        color = (int(138 + 117 * depth), int(108 + 145 * depth), 250)
        d.polygon(corners, fill=color)
        d.line(corners + [corners[0]], fill="#E8DFFF", width=3, joint="curve")
        for x, y in PIPS[num]:
            for offset, r, fill in [
                (0, 0.165, "#B2A1D9"),
                (-0.012, 0.142, "#2C1857" if num != 1 else "#D13961"),
            ]:
                d.polygon(
                    [
                        pt(
                            0.54 * x + r * cos(k * pi / 16),
                            0.54 * y + offset + r * sin(k * pi / 16),
                        )
                        for k in range(32)
                    ],
                    fill=fill,
                )
    return image.resize((480, 240), Image.Resampling.LANCZOS).quantize(96, dither=Image.Dither.NONE)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True, parents=True)
    bg = backdrop()
    for face in range(1, 7):
        frames = [frame(bg, face, i / 32) for i in range(33)]
        frames[-1].save(OUT / f"die-{face}.png")
        frames[0].save(
            OUT / f"die-{face}.gif",
            save_all=True,
            append_images=frames[1:],
            duration=50,
            disposal=1,
            loop=0,
        )
