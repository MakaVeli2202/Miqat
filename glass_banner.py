"""Compact photo-backed prayer banner for PrayerDesk."""
import ctypes
import math
import sys
from functools import lru_cache
from pathlib import Path
from tkinter import font

from PIL import Image, ImageDraw, ImageFont, ImageTk, ImageOps

ASSETS = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
WIDTH, HEIGHT = 518, 90
SCALE = 4
FONT_PATH = ASSETS / "Tajawal-Bold.ttf"
ACCENTS = {False: "#96d2ff", True: "#80efd0"}


@lru_cache(maxsize=1)
def arabic_face():
    if sys.platform == "win32" and FONT_PATH.is_file():
        # Register only for this process, never in the Windows font directory.
        register = ctypes.windll.gdi32.AddFontResourceExW
        register.argtypes = (ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_void_p)
        if register(str(FONT_PATH), 0x10, None):
            return "Tajawal"
    return "Tahoma"


@lru_cache(maxsize=2)
def _glass(is_now):
    s = SCALE
    w, h = WIDTH*s, HEIGHT*s
    base = (5, 37, 38) if is_now else (9, 25, 51)
    tint = (7, 89, 65) if is_now else (15, 61, 106)
    panel = Image.new("RGB", (w, h), base)
    draw = ImageDraw.Draw(panel)
    for x in range(w):
        glow = math.exp(-((x/w - 0.9) / 0.36)**2)
        draw.line((x, 0, x, h), fill=tuple(int(a+b*glow) for a,b in zip(base,tint)))
    # The Kaaba lies at the lower left of the supplied wallpaper. A center
    # crop of the full image would leave only sky in this short banner.
    try:
        background = ASSETS / "Miqat-notification-bg.png"
        if not background.is_file():
            background = ASSETS / "prayer_background.png"
        with Image.open(background) as wallpaper:
            photo = ImageOps.fit(wallpaper.convert("RGB"), (190*s, h),
                                 method=Image.Resampling.LANCZOS,
                                 centering=(.28, .5))
        fade = Image.new("L", (190*s, 1))
        for x in range(190*s):
            t = min(1, max(0, (x/s-57)/110))
            fade.putpixel((x, 0), round(239*(1-t*t*(3-2*t))))
        panel.paste(photo, (0, 0), fade.resize(photo.size))
    except OSError:
        pass

    sheen = Image.new("RGBA", panel.size)
    brush = ImageDraw.Draw(sheen)
    for y in range(h):
        brush.line((0, y, w, y), fill=(209, 240, 255, round(42*math.exp(-y/(11*s)))))
    brush.ellipse((-w//4, -h*2, w*5//4, h//2), fill=(210, 243, 255, 8))
    brush.rounded_rectangle((0, 0, w-1, h-1), radius=h//2, outline=(224, 249, 255, 55), width=s)
    panel = Image.alpha_composite(panel.convert("RGBA"), sheen)
    mask = Image.new("L", panel.size)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w-1, h-1), radius=h//2, fill=255)
    panel.putalpha(mask)
    return panel


def banner_surface(is_now, theme):
    base = _glass(is_now)
    if theme != "light":
        neutral = base.convert("LA").convert("RGBA")
        return Image.blend(neutral, base, 0.12)
    panel = ImageOps.colorize(base.convert("L"), "#ecf6f2", "#81ada8")
    panel.putalpha(base.getchannel("A"))
    return panel


def _dial(panel, hhmm):
    s = SCALE
    cx, cy = (WIDTH-47)*s, HEIGHT*s//2
    pen = ImageDraw.Draw(panel)

    def circle(radius, color):
        r = round(radius*s)
        pen.ellipse((cx-r, cy-r, cx+r, cy+r), fill=color)

    def point(turn, radius):
        theta = math.tau*turn
        return (round(cx+math.sin(theta)*radius*s), round(cy-math.cos(theta)*radius*s))

    circle(33, "#0a2030")
    circle(31.5, "#b88b4f")
    circle(30.5, "#f4d59b")
    circle(29.5, "#122234")
    circle(28, "#091928")
    for mark in range(60):
        major = mark % 5 == 0
        pen.line([point(mark/60, 23.5 if major else 25), point(mark/60, 26.7)],
                 fill="#f5d9a4" if major else "#77848c", width=5 if major else 2)
    dial_font = ImageFont.truetype(str(FONT_PATH), 11*s)
    for number in (12, 3, 6, 9):
        pen.text(point(number/12, 18.7), str(number), anchor="mm", font=dial_font, fill="#ffe7b9")
    hour, minute = map(int, hhmm.split(":")[:2])
    pen.line([point((hour+minute/60)/12, -3), point((hour+minute/60)/12, 13)],
             fill="#f4c677", width=11)
    pen.line([point(minute/60, -4), point(minute/60, 21)], fill="#fff0cc", width=6)
    circle(2.6, "#ebc98e")
    circle(1, "#70492c")


def draw(canvas, is_now, lang, headline, subline, hhmm, theme="dark"):
    panel = banner_surface(is_now, theme)
    light = theme == "light"
    accent = ("#12665C" if is_now else "#18548A") if light else ACCENTS[is_now]
    _dial(panel, hhmm)
    canvas.photo = ImageTk.PhotoImage(panel.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS), master=canvas)
    canvas.create_image(0, 0, image=canvas.photo, anchor="nw")
    rtl = lang == "ar"
    left, right = 136, WIDTH-98
    x, anchor = (right, "e") if rtl else (left, "w")
    face = font.Font(root=canvas, family=arabic_face() if rtl else "Segoe UI",
                     size=-23 if rtl else -19, weight="bold")
    while face.measure(headline) > right-left and abs(face.cget("size")) > 10:
        face.configure(size=face.cget("size")+1)
    canvas.headline_font = face
    canvas.create_text(x, 29, anchor=anchor, text=headline, font=face, fill="#1E2936" if light else "#fafcff", tags="headline")
    detail = font.Font(root=canvas, family="Segoe UI", size=-15, weight="bold")
    while detail.measure(subline) > right-left and abs(detail.cget("size")) > 10:
        detail.configure(size=detail.cget("size")+1)
    canvas.detail_font = detail
    canvas.create_text(x, 60, anchor=anchor, text=subline, font=detail,
                       fill=accent, tags="subline")
    canvas.create_line(left, 76, right, 76, width=2, fill="#375161", capstyle="round")
    bar = canvas.create_line(left, 76, right, 76, width=2, fill=accent, capstyle="round", tags="progress")

    def remaining(fraction):
        span = (right-left)*fraction
        start, end = (right-span, right) if rtl else (left, left+span)
        canvas.coords(bar, start, 76, end, 76)

    return remaining
