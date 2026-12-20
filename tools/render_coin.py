"""İki yüzü de kullanarak tek sefer oynayan sonuç animasyonlarını üret."""

from math import cos, pi, sin
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parents[1] / "services" / "assets"


def frame(t, turns, faces):
    angle = pi * (turns * (1 - t) ** 2 + turns % 2)
    flip = cos(angle)
    lift = sin(pi * t) ** 2
    y = round(283 - 90 * lift)
    w = max(1, round(164 * abs(flip)))
    edge = round(12 * sin(angle))
    image = Image.new("RGB", (800, 500), "#141329")
    draw = ImageDraw.Draw(image)
    for r in range(350, 90, -32):
        draw.ellipse((400 - r, 250 - r, 400 + r, 250 + r), outline="#292341", width=2)
    shadow = 160 - round(60 * lift)
    draw.ellipse((400 - shadow, 440, 400 + shadow, 474), fill="#09091A")
    # Dönüş yönüne göre görünen kenar, paranın iki tarafı arasında geçer.
    x = 400 + (edge if flip > 0 else -edge)
    for dx in range(800 - x, x + (1 if x >= 400 else -1), 1 if x >= 400 else -1):
        draw.ellipse(
            (dx - w, y - 164, dx + w, y + 164),
            fill="#BA863F",
            outline="#FFE29C" if dx % 4 == 0 else "#744723",
        )
    face = faces[int(flip < 0)].resize((2 * w, 328), Image.Resampling.LANCZOS)
    image.paste(face, (x - w, y - 164), face)
    return image.resize((400, 250), Image.Resampling.LANCZOS)


def main():
    faces = [Image.open(OUT / f"coin-{key}.png").convert("RGBA") for key in "YT"]
    for key, turns in (("Y", 8), ("T", 9)):
        frames = [frame(i / 80, turns, faces) for i in range(81)]
        frames[0].save(
            OUT / f"coin-{key}.gif", save_all=True, append_images=frames[1:], duration=40
        )
        # Palet dönüşümü dahil, Discord'da görünen son kareyi koru.
        with Image.open(OUT / f"coin-{key}.gif") as gif:
            gif.seek(gif.n_frames - 1)
            gif.convert("RGB").save(OUT / f"coin-{key}-final.png")


if __name__ == "__main__":
    main()
