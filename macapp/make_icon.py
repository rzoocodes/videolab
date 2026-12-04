"""Draws the VideoLab app icon (1024 px PNG): red-to-purple rounded square, clapperboard + play."""
import sys
from PIL import Image, ImageDraw, ImageFilter

S = 1024
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
grad = Image.new("RGBA", (S, S))
g = ImageDraw.Draw(grad)
for y in range(S):
    t = y / S
    g.line([(0, y), (S, y)], fill=(int(235 - 90 * t), int(50 + 10 * t), int(80 + 120 * t), 255))
mask = Image.new("L", (S, S), 0)
ImageDraw.Draw(mask).rounded_rectangle([100, 100, S - 100, S - 100], 185, fill=255)
sh = Image.new("RGBA", (S, S), (0, 0, 0, 0))
ImageDraw.Draw(sh).rounded_rectangle([100, 120, S - 100, S - 80], 185, fill=(0, 0, 0, 110))
img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(18)))
img.paste(grad, (0, 0), mask)
d = ImageDraw.Draw(img)
W = (255, 255, 255, 255)
# clapper body
d.rounded_rectangle([250, 430, 774, 790], 40, fill=W)
# clapper top bar (tilted) with stripes
bar = Image.new("RGBA", (S, S), (0, 0, 0, 0))
b = ImageDraw.Draw(bar)
b.rounded_rectangle([250, 300, 774, 400], 30, fill=W)
for x in range(300, 760, 120):
    b.polygon([(x, 300), (x + 60, 300), (x + 10, 400), (x - 50, 400)], fill=(200, 55, 110, 255))
bar = bar.rotate(10, resample=Image.BICUBIC, center=(260, 410))
img.alpha_composite(bar)
# play triangle
d.polygon([(450, 520), (450, 700), (600, 610)], fill=(200, 55, 110, 255))
img.save(sys.argv[1])
