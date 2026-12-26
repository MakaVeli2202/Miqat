"""Original layered landscape illustrations for the prayer and settings cards."""
from functools import lru_cache
import math
from random import Random

from PIL import Image, ImageColor, ImageDraw, ImageFilter, ImageOps

# Zenith, horizon, distant hills, foreground, atmospheric light.
SKIES = {
    "Fajr": ("#373653", "#e8ad99", "#897586", "#211f31", "#ffe7bc"),
    "Dhuhr": ("#45658c", "#e4e0d0", "#8d9fa6", "#29353b", "#fff5d6"),
    "Asr": ("#766958", "#ecc68e", "#ad8662", "#332d2a", "#ffe8ae"),
    "Maghrib": ("#513f58", "#ef9261", "#995a50", "#251f32", "#fff1b0"),
    "Isha": ("#0e152c", "#40547c", "#324056", "#101420", "#ffdda0"),
}


def mix(a, b, f):
    return tuple(round(x + (y-x)*f) for x, y in zip(a, b))


@lru_cache(maxsize=5)
def landscape(code):
    sky, horizon, ridge, ink, glow = map(ImageColor.getrgb, SKIES[code])
    rng = Random(741)
    n = 1024
    im = Image.new("RGB", (n, n))
    d = ImageDraw.Draw(im, "RGBA")
    for y in range(n):
        d.line((0, y, n, y), fill=mix(sky, horizon, min(1, y/720)**1.2))
    night = code == "Isha"
    if night or code == "Fajr":
        for _ in range(230 if night else 35):
            x, y = rng.randrange(n), rng.randrange(520)
            r = rng.choice((.5, .7, 1, 1.6))
            d.ellipse((x-r, y-r, x+r, y+r), fill=(*glow, rng.randrange(60, 210)))
    else:
        clouds = Image.new("RGBA", im.size)
        brush = ImageDraw.Draw(clouds)
        for _ in range(20):
            x, y = rng.randrange(n), rng.randrange(30, 610)
            for j in range(22):
                u, v = rng.gauss(x, 92), rng.gauss(y, 9)
                r = rng.randrange(12, 88)
                brush.ellipse((u-r, v-r*.18, u+r, v+r*.12), fill=(*glow, rng.randrange(10, 44)))
        clouds = clouds.filter(ImageFilter.GaussianBlur(8))
        im.paste(clouds, mask=clouds.getchannel("A"))
    x, y, radius = {"Fajr": (385, 686, 22), "Dhuhr": (405, 117, 31),
                    "Asr": (393, 323, 41), "Maghrib": (405, 635, 60),
                    "Isha": (835, 128, 42)}[code]
    for r in range(radius*6, radius, -3):
        d.ellipse((x-r, y-r, x+r, y+r), fill=(*glow, 1 if night else 2))
    d.ellipse((x-radius, y-radius, x+radius, y+radius), fill=glow)
    if night:
        d.ellipse((x-radius-15, y-radius-10, x+radius-15, y+radius-10), fill=mix(sky, horizon, .14))
    # Independent silhouettes keep the receding foothills soft and irregular.
    rng.seed(744)
    for layer in range(6):
        color = mix(ridge, ink, layer/5)
        phases = [rng.random()*6.28 for _ in range(5)]
        points = []
        for u in range(0, n+1, 2):
            y = 683 + layer*55 + sum(46/2**j * math.sin(u/180*2.5**j+p) for j,p in enumerate(phases))
            points.append((u, y+rng.uniform(-1, 1)))
        d.polygon([(0, n), *points, (n, n)], fill=color)
        if layer in (2, 3, 4):
            for _ in range(45):
                u, y = rng.choice(points)
                y += rng.randint(4, 32)
                d.rectangle((u, y, u+9, y+6), fill=mix(color, ink, .4))
                d.rectangle((u+2, y+2, u+4, y+4), fill=(*glow, 185 if night else 72))

    def minaret(u, v, r):
        d.polygon([(u-r, v+400), (u-r*.6, v), (u+r*.6, v), (u+r, v+400)], fill=ink)
        d.polygon([(u-r, v), (u, v-7*r), (u+r, v)], fill=ink)
        for level in (v+28, v+74):
            d.rectangle((u-r*1.5, level, u+r*1.5, level+7), fill=ink)
            d.line((u-r*1.5, level, u+r*1.5, level), fill=(*glow, 160), width=2)
        d.line((u, v-8*r, u, v-6*r), fill=glow, width=2)

    def dome(u, v, r):
        d.pieslice((u-r, v-r, u+r, v+r), 180, 360, fill=ink)
        d.arc((u-r, v-r, u+r, v+r), 185, 251, fill=(*glow, 160), width=3)
        d.rectangle((u-r, v, u+r, n), fill=ink)
        d.line((u, v-r-22, u, v-r+3), fill=ink, width=4)
        d.ellipse((u-4, v-r-24, u+4, v-r-16), fill=glow)
        for j in range(-3, 4):
            a = u+j*r*.25
            d.rounded_rectangle((a-4, v+12, a+4, v+32), 4, fill=(*glow, 180 if night else 96))

    minaret(919, 596, 12)
    minaret(672, 695, 9)
    dome(807, 808, 98)
    dome(691, 866, 55)
    dome(935, 867, 66)
    for _ in range(70):
        u = rng.randrange(n)
        v = rng.randrange(889, 1040)
        r = rng.randrange(9, 29)
        d.polygon([(u-r, n), (u, v-r*2), (u+r, n)], fill=ink)
    return im


def panel(code, size, light=False, row=False, active=False):
    """Keep the horizon visible while shading the regions behind text."""
    scene = ImageOps.fit(landscape(code), size, Image.Resampling.LANCZOS,
                         centering=(.82, .69 if row else .5))
    light = light and not active
    backing = Image.new("RGB", size, "#f9f7f2" if light else "#101115")
    mask = Image.linear_gradient("L")
    if row:
        mask = mask.rotate(90).point(lambda v: 100 + 82*abs(v-128)/128)
    else:
        mask = mask.point(lambda v: 105 + 143*min(1, (abs(v-124)/105)**3))
    if light:
        mask = mask.point(lambda v: v*.68)
    return Image.composite(scene, backing, mask.resize(size))
