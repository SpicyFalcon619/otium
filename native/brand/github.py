"""Draws Otium's pictures on GitHub: python native/brand/github.py (needs Pillow, and Segoe UI, so Windows).

avatar.png   the organization's picture. No rounded corners of its own, because GitHub cuts them.
social.png   what a link to the repository shows (Settings, General, Social preview; 1280 x 640).
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from make import BONE, GROUND, HERE, SUN, draw

W, H, UP = 1280, 640, 2

avatar = Image.new("RGB", (1024, 1024), GROUND)
mark = draw(1024, tile=False)
avatar.paste(mark, (0, 0), mark)
avatar.save(HERE / "avatar.png", optimize=True)

w, h = W * UP, H * UP
card = Image.new("RGB", (w, h), GROUND)
cx, cy, r = 930 * UP, 268 * UP, 122 * UP                                   # the sun; the bowl hangs from it as in the mark
light = Image.new("L", (w, h), 0)
ImageDraw.Draw(light).ellipse((cx - 2 * r, cy - 2 * r, cx + 2 * r, cy + 2 * r), fill=96)
card.paste(SUN, (0, 0), light.filter(ImageFilter.GaussianBlur(110 * UP)))
size = round(r / 78 * 512)                                                  # the mark at the size where its sun has this radius
big = draw(size, tile=False)
card.paste(big, (cx - size // 2, round(cy - size * 208 / 512)), big)
d = ImageDraw.Draw(card)
d.text((88 * UP, 196 * UP), "Otium", font=ImageFont.truetype(str(HERE.parent / "Otium" / "Assets" / "BarlowCondensed-SemiBold.ttf"), 168 * UP), fill=BONE, anchor="lt")
say = ImageFont.truetype("segoeui.ttf", 34 * UP)
for i, line in enumerate(("Everything you watch, play,", "read and hear, in one place.")):
    d.text((90 * UP, (366 + i * 48) * UP), line, font=say, fill="#BDB9B4", anchor="lt")
card.resize((W, H), Image.LANCZOS).save(HERE / "social.png", optimize=True)
