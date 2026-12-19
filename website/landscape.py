# /// script
# requires-python = ">=3.11,<3.13"
# dependencies = ["numpy==2.4.6", "scipy==1.17.1", "pillow==13.0.0", "resvg-py==0.5.0"]
# ///
"""Rebuild the offline site's landscape with uv run website/landscape.py."""

import math
import random
from io import BytesIO
from pathlib import Path

import numpy as np
import resvg_py
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter

ASSETS = Path(__file__).parent / "assets"
np.random.seed(71)
random.seed(71)
r = random.uniform
S = 3
# Expand the terrain horizontally for the banner. Keep trees and architecture to scale.
stretch = 1.5
W, H = int(1000 * S * stretch), 550 * S
X = np.arange(W) / (S * stretch)


def px(x):
    return x * stretch * S


im = Image.new("RGB", (W, H), "#faf8f0")
d = ImageDraw.Draw(im)


def poly(points, c):
    d.polygon([(px(x), y * S) for x, y in points], c)


def line(points, c, w=1):
    d.line([(px(x), y * S) for x, y in points], c, round(w * S), joint="curve")


def dot(x, y, r, c):
    d.ellipse((px(x) - r * S, (y - r) * S, px(x) + r * S, (y + r) * S), c)


def noise(scale):
    return np.interp(
        X, np.arange(0, 1001 + scale, scale), np.random.randn(len(np.arange(0, 1001 + scale, scale)))
    )


def ridge(p, amp=1):
    return np.interp(X, *zip(*p)) + sum(noise(k) * k**0.69 for k in [32, 16, 8, 4, 2, 1, 0.5]) * 0.5 * amp


def fill(y, c):
    d.polygon([(i, j * S) for i, j in enumerate(y)] + [(W, H), (0, H)], c)


def h(x, y):
    return y[min(W - 1, int(px(x)))]


def pine(x, y, a, c):
    b = a * r(0.106, 0.22) / stretch

    def pt(u, v):
        return (x + b * u, y + a * v - a)

    poly([pt(-0.067, 1), pt(0, 0), pt(0.067, 1)], c)
    for sign in [-1, 1]:
        for t in np.arange(0.03, 0.93, 1 / r(13, 23)):
            g = sign * (t**0.73) * r(0.56, 1.19)
            q = t + r(0.03, 0.12) * (t**0.4)
            poly(
                [
                    pt(0, t - 0.045),
                    pt(g * 0.48, t),
                    pt(g * 0.62, t - 0.014),
                    pt(g * 0.59, t + 0.018),
                    pt(g * 0.90, q - 0.018),
                    pt(g, q - 0.032),
                    pt(g * 0.95, q),
                    pt(g * 1.11, q + 0.006),
                    pt(g * 0.72, q + 0.003),
                    pt(g * 0.79, q + 0.016),
                    pt(g * 0.32, q),
                    pt(g * 0.47, q + 0.025),
                    pt(0, q),
                ],
                c,
            )


def forest(Y, c, a=15, step=1.5, start=15, end=1000):
    fill(Y, c)
    for x in np.arange(start, end, step):
        pine(x, h(x, Y) + 2, a * r(0.35, 1.25), c)


dot(645, 166, 90, "#ea8247")
for x, y, length in [
    (350, 107, 120),
    (754, 159, 206),
    (505, 188, 123),
    (876, 92, 180),
    (513, 214, 118),
    (665, 210, 112),
    (315, 179, 84),
]:
    for i in range(19):
        x1 = x + r(-0.55, 0.12) * length
        x2 = x + r(0.16, 0.6) * length
        y1 = y + r(-4, 4)
        poly(
            [(x1, y1), (r(x1, x2), y1 - r(1, 4)), (x2, y1), (x1 + 6, y1 + 0.6)],
            "#f5efdc" if i % 5 else "#faf8f0",
        )
# distant ranges
fill(
    ridge(
        [
            (0, 360),
            (350, 217),
            (413, 228),
            (542, 199),
            (632, 260),
            (700, 216),
            (765, 240),
            (960, 140),
            (1000, 168),
        ],
        0.9,
    ),
    "#dbddc7",
)


def mountain(pts, snow, light, mid, dark):
    y = ridge(pts, 0.74)
    fill(y, light)
    # Schist, shadows and snow fields. Vary each pass along gullies.
    for j in range(2):
        for i in range(len(pts) - 1):
            x1, v = pts[i]
            x2, w = pts[i + 1]
            for _ in range(int((x2 - x1) * 1.4)):
                x = r(x1, x2)
                start = h(x, y)
                direction = 1 if w > v else -1
                L = r(12, 114)
                if j:
                    L *= r(0.1, 0.52)
                dx = (direction * r(0.48, 1.6) - 0.22) * L
                if j and direction == 1:
                    dx *= 0.5
                width = r(1, 19)
                color = random.choice(
                    ([dark, mid, dark] if direction == 1 else [mid, light, light])
                    if not j
                    else ([light, light, snow, mid] if direction == 1 else [light, snow, snow, snow])
                )
                P = []
                for t in np.linspace(0, 1, 13):
                    xx = x + dx * t + r(-2, 2)
                    P.append((xx, max(h(xx, y), start + L * t + r(-3, 3))))
                poly(
                    P
                    + [
                        (xx + width * r(0.2, 1) * math.sin(t * 3.14), yy)
                        for t, (xx, yy) in zip(np.linspace(1, 0, len(P)), reversed(P))
                    ],
                    color,
                )
    return y


mountain(
    [
        (160, 347),
        (256, 264),
        (289, 281),
        (356, 222),
        (375, 229),
        (421, 178),
        (447, 190),
        (491, 141),
        (533, 190),
        (551, 179),
        (629, 253),
        (643, 246),
        (694, 269),
        (773, 210),
        (824, 216),
        (897, 150),
        (957, 205),
        (993, 180),
        (1050, 196),
    ],
    "#f8f4e2",
    "#c1ccbc",
    "#a5b9ac",
    "#899f94",
)
Y = ridge(
    [
        (0, 430),
        (200, 340),
        (319, 265),
        (353, 286),
        (391, 280),
        (536, 329),
        (595, 292),
        (660, 309),
        (765, 261),
        (919, 223),
        (984, 270),
    ],
    1,
)
forest(Y, "#96ada0", 7, 0.92)
Y = ridge(
    [
        (0, 452),
        (168, 370),
        (298, 305),
        (396, 323),
        (545, 376),
        (633, 331),
        (696, 332),
        (826, 287),
        (920, 310),
        (1000, 253),
    ],
    0.78,
)
forest(Y, "#678e81", 15, 1.5)
# water
poly([(0, 376), (1000, 376), (1000, 550), (0, 550)], "#eee6c8")
for i in range(1750):
    x = r(130, 1000)
    y = r(376, 550)
    line([(x, y), (x + r(2, 78), y)], random.choice(["#b0bda4", "#fdf5d8", "#d8d8bb"]), r(0.2, 0.8))


def shore(coords, c, a):
    Y = ridge(coords, 0.41)
    Y = np.maximum(Y, 0)
    X0 = coords[0][0]
    X1 = coords[-1][0]
    poly([(x, h(x, Y)) for x in np.arange(X0, X1, 0.5)] + [(X1, coords[-1][1]), (X0, coords[-1][1])], c)
    for x in np.arange(X0, X1, 1.6):
        t = (x - X0) / (X1 - X0) if X0 else (X1 - x) / (X1 - X0)
        pine(x, h(x, Y) + 1, a * r(0.42, 1.28) * t**0.45, c)
    for i in range(120):
        x = r(X0, X1)
        y = coords[-1][1] + r(-1, 7)
        line([(x, y), (x + r(-20, 16), y)], c, r(0.2, 1))


shore([(0, 315), (290, 334), (383, 350), (426, 348), (501, 379), (605, 392)], "#477566", 27)
shore(
    [(484, 421), (576, 402), (693, 364), (768, 342), (803, 338), (886, 358), (1000, 279), (1000, 421)],
    "#305d51",
    37,
)
# radio tower
ink = "#243f39"
x = 795


def tower():
    def at(y):
        return 2.2 + max(0, y - 129) ** 1.43 * 0.008

    def pos(y, s):
        return x + s * at(y) / stretch, y

    for sign in (-1, 1):
        line([(x, 102), (x + sign * 58, 375)], "#55655a", 0.56)
        line([pos(y, sign) for y in range(100, 360)], ink, 2)
        line([(x, 193), (x + sign * 84, 370)], "#536656", 0.6)
    y = 103
    while y < 344:
        z = y + at(y) * 1.8 + 3
        for sign in (-1, 1):
            line([pos(y, sign), pos(z, -sign)], ink, 1.1)
        line([pos(y, 1), pos(y, -1)], ink, 1)
        y = z
    line([(x, 61), (x, 113)], ink, 2)
    for cy in [108, 167, 217]:
        a = (at(cy) + 6) / stretch
        line([(x - a, cy), (x + a, cy)], ink, 3)
        if cy != 217:
            for xx in [x - a, x + a]:
                line([(xx, cy + 3), (xx, cy - 14)], ink, 3.5)
                line([(xx, cy - 1), (x, cy - 7)], ink, 1.4)
    dot(x, 62, 3.7, "#df6836")
    for b in [14, 24, 34]:
        for o in [0, 180]:
            d.arc([px(x) - b * S, (62 - b) * S, px(x) + b * S, (62 + b) * S], o - 45, o + 45, "#d96d3e", 4)


tower()
Y = ridge([(640, 432), (696, 375), (780, 339), (810, 343), (888, 378), (1000, 321)], 0.35)
poly([(x, h(x, Y)) for x in range(640, 1001)] + [(1000, 433), (633, 433)], "#264f43")
for x in range(641, 1000, 2):
    pine(x, h(x, Y) + 3, r(6, 25) * (1.6 if x > 853 else 1), "#264f43")
shore([(0, 367), (256, 368), (391, 408), (447, 430), (552, 450), (630, 460)], "#224f45", 59)
for x in [313, 365, 385, 411, 434, 460, 493, 514, 526]:
    pine(x, 449, (531 - x) * r(0.23, 0.65) + 28, "#224f45")
Y = ridge(
    [(0, 569), (361, 565), (471, 537), (570, 498), (659, 479), (757, 437), (862, 419), (1000, 348)], 0.34
)
fill(Y, "#193f35")
for x in range(575, 1001, 2):
    if 625 < x < 747:
        continue
    pine(x, h(x, Y) + 5, r(10, 54) * ((x - 480) / 290), "#193f35")
for x in [760, 780, 822, 844, 895, 924, 937, 960, 980, 998]:
    pine(x, h(x, Y) + 7, r(62, 118) * (x - 615) / 226, "#193f35")
# A wooded bank and a narrow dock just beyond the pines.
poly(
    [(644, 482), (650, 472), (661, 464), (678, 463), (703, 454), (726, 451), (746, 469), (730, 481)],
    "#193f35",
)
line([(579, 484), (611, 483)], "#17392f", 2.7)
line([(579, 482), (608, 481)], "#ad986c", 0.75)
for x in (580, 590, 600):
    line([(x, 479), (x, 490)], "#17392f", 1.4)
for i in range(6):
    x = 579 + i * 3
    line([(x, 490 + i % 3 * 2), (x + 7, 490 + i % 3 * 2)], "#718d77", 0.7)
# Print the SVG onto the same paper before applying the grain and foreground.
cabin = Image.open(BytesIO(resvg_py.svg_to_bytes(svg_path=str(ASSETS / "cabin.svg"), zoom=S * 0.88))).convert(
    "RGBA"
)
im.paste(cabin, (round(px(654)), round(427 * S)), cabin)
state = random.getstate()
for x, a in [(651, 16), (658, 25), (659, 12), (692, 10), (699, 24), (705, 56), (714, 39), (730, 68)]:
    pine(x, h(x, Y) + 4, a, "#14392f")
for x, a in [(712, 23), (718, 27), (722, 32), (725, 42), (735, 31), (747, 52)]:
    pine(x, h(x, Y) + 5, a, "#14392f")
for i in range(70):
    x = r(644, 714)
    y = min(471 + (670 - x) * 0.23, h(x, Y)) + r(-1, 4)
    dot(x, y, r(1, 4), "#163b31")
for i in range(45):
    x = r(649, 698)
    y = 474 + (656 - x) * 0.25 + r(0, 6)
    line([(x, y), (x + r(1, 5), y - 1)], random.choice(["#52684e", "#345040", "#1a372f"]), r(0.3, 1.4))
random.setstate(state)
for x in [609, 628, 642, 740, 751, 849, 883, 948, 990]:
    pine(x, h(x, Y) + 10, r(46, 95) * (1.9 if x > 820 else 1), "#102f2a")
for i in range(110):
    x = r(460, 1000)
    y = h(x, Y) + r(2, 37)
    line([(x, y), (x + r(1, 23), y - 2)], "#37584a", r(0.35, 1.1))
Y = ridge([(0, 403), (210, 444), (325, 486), (400, 515), (481, 551), (630, 570)], 0.52)
forest(Y, "#143930", 29, 4, 122, 400)
for x in [203, 227, 256, 268, 286, 296, 335, 357, 368, 397, 420, 454]:
    pine(x, h(x, Y) + 15, r(44, 124), "#143930")
for x, y, b in [(558, 105, 8), (581, 99, 6), (574, 122, 4), (529, 115, 4), (604, 83, 4), (723, 210, 4)]:
    b /= stretch
    poly(
        [
            (x - b, y - b * 0.4),
            (x - 0.4 * b, y - b * 0.33),
            (x, y),
            (x + 0.2 * b, y - 0.41 * b),
            (x + 1.2 * b, y - 0.62 * b),
            (x + 0.4 * b, y - b * 0.21),
            (x + 0.07 * b, y + 0.38 * b),
        ],
        "#28483e",
    )
# paper grain
a = np.asarray(im).astype("float32")
paper = np.array([250, 248, 240])
alpha = np.clip((X[None, :] - 253 + np.linspace(0, 180, H)[:, None]) / 240, 0, 1)
alpha = alpha * alpha * (3 - 2 * alpha)
a = paper + (a - paper) * alpha[:, :, None]
a += (
    (
        np.random.randn(H, W) * 12
        + gaussian_filter(np.random.randn(H, W), 0.88) * 31
        + gaussian_filter(np.random.randn(H, W), 2.4) * 41
    )
    * (0.35 + np.minimum(1, (250 - a[:, :, 0]) / 55))
    * np.minimum(1, alpha * 1.85)
)[:, :, None]
im = Image.fromarray(np.clip(a, 0, 255).astype("uint8")).resize((2700, 990), Image.Resampling.LANCZOS)
original = ASSETS / "range.webp"
im.save(original, quality=86)

# Derive web assets from the same image shipped in the offline build.
with Image.open(original) as desktop:
    # Exclude the sides that never appear at the mobile layout's 84% object position.
    mobile = desktop.crop((504, 0, 2604, 990))
    for name, source, widths in (
        ("range", desktop, (960, 1680, 2400)),
        ("range-mobile", mobile, (600, 1050, 1320)),
    ):
        for width in widths:
            size = (width, round(width * source.height / source.width))
            source.resize(size, Image.Resampling.LANCZOS).save(
                ASSETS / f"{name}-{width}.webp", quality=82, method=6
            )
