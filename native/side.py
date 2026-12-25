"""The pictures in the installer's window: Otium's mark as a lamp going down behind the bowl, on the app's own dark ground.

    python native/side.py
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
W, H = 570, 1134                                    # three times 190 x 378
TOP, FOOT, LAMP, BOWL = (22, 22, 28), (11, 11, 14), (255, 180, 84), (244, 241, 234)


def mark(size, over=4):
    """The mark without its tile, as in docs/logo.png, on a square of this size."""
    n = size * over
    k = n / 280
    p = Image.new("RGBA", (n, n))
    d = ImageDraw.Draw(p)
    d.arc([0, 86 * k - 140 * k, 280 * k, 86 * k + 140 * k], 0, 180, fill=BOWL, width=round(46 * k))
    for x in (23, 257):
        d.ellipse([(x - 23) * k, (86 - 23) * k, (x + 23) * k, (86 + 23) * k], fill=BOWL)
    d.ellipse([(140 - 63) * k, 0, (140 + 63) * k, 126 * k], fill=LAMP)
    return p.resize((size, size), Image.LANCZOS)


p = Image.new("RGB", (W, H))
d = ImageDraw.Draw(p)
for y in range(H):
    d.line([(0, y), (W, y)], fill=tuple(round(a + (b - a) * y / H) for a, b in zip(TOP, FOOT)))

big = 760
x, y = (W - big) // 2, 560
glow = Image.new("L", (W, H))
c, r = (W // 2, y + round(63 / 280 * big)), 250
ImageDraw.Draw(glow).ellipse([c[0] - r, c[1] - r, c[0] + r, c[1] + r], fill=120)
p.paste(Image.new("RGB", (W, H), LAMP), (0, 0), glow.filter(ImageFilter.GaussianBlur(120)))
p.paste(mark(big), (x, y), mark(big))
d.text((66, 158), "Otium", font=ImageFont.truetype(str(HERE / "Otium" / "Assets" / "BarlowCondensed-SemiBold.ttf"), 132), fill=BOWL, anchor="ls")
said = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 34)
for i, line in enumerate(("Everything you watch,", "play, read and hear")):
    d.text((68, 226 + i * 48), line, font=said, fill=(178, 176, 172), anchor="ls")
p.save(HERE / "Setup" / "side.png", optimize=True)

small = Image.open(HERE.parent / "docs" / "logo.png").convert("RGBA")
small.resize((144, 144), Image.LANCZOS).save(HERE / "Setup" / "corner.png", optimize=True)
