"""Draws Otium's mark and builds the icon file: python native/brand/make.py (needs Pillow; the drawing is only circles and one arc)."""
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
GROUND, BONE, SUN = "#17151C", "#F4F1EA", "#FFB454"


def draw(size, grow=1.0, tile=True):
    """`grow` makes the mark larger inside its tile: small icons need it to stay readable."""
    k, up = size / 512, 8                       # drawn eight times larger, then reduced, for clean edges
    n = size * up
    im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if tile:
        d.rounded_rectangle((0, 0, n - 1, n - 1), radius=118 * k * up, fill=GROUND)

    def at(x, y):
        return (256 + (x - 256) * grow) * k * up, (256 + (y - 255) * grow) * k * up

    def disc(x, y, r, fill):
        cx, cy = at(x, y)
        r *= grow * k * up
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=fill)
    cx, cy = at(256, 236)
    r = (144 + 28) * grow * k * up
    d.arc((cx - r, cy - r, cx + r, cy + r), 0, 180, fill=BONE, width=round(56 * grow * k * up))
    disc(112, 236, 28, BONE)
    disc(400, 236, 28, BONE)
    disc(256, 208, 78, SUN)
    return im.resize((size, size), Image.LANCZOS)


if __name__ == "__main__":
    sizes = {16: 1.3, 20: 1.28, 24: 1.24, 32: 1.16, 40: 1.12, 48: 1.08, 64: 1.04, 128: 1.0, 256: 1.0}
    ims = [draw(s, g) for s, g in sizes.items()]
    ims[-1].save(HERE.parent / "Otium" / "Assets" / "otium.ico", append_images=ims[:-1], sizes=[(s, s) for s in sizes])
    draw(1024).save(HERE / "otium-1024.png")
    draw(128).save(HERE.parent / "Otium" / "Assets" / "otium.png", optimize=True)       # beside the messages Windows shows
    sheet = Image.new("RGB", (900, 300), "#F3F3F5")
    sheet.paste("#202026", (450, 0, 900, 300))
    for side in (0, 450):
        x = side + 16
        for im in reversed(ims[:-1]):
            sheet.paste(im, (x, 150 - im.height // 2), im)
            x += im.width + 14
    sheet.save(HERE / "sizes.png")
