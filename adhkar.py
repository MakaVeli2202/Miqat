"""Local adhkar schedule and the compact reminder banner."""
import math
import random
import time
from tkinter import font

from PIL import Image, ImageDraw, ImageTk


PHRASES = (
    ("صلِّ على النبي ﷺ", "Send blessings upon the Prophet"),
    ("سبحان الله وبحمده", "Glory and praise be to Allah"),
    ("أستغفر الله وأتوب إليه", "I seek Allah’s forgiveness and repent to Him"),
    ("لا حول ولا قوة إلا بالله", "There is no power or strength except through Allah"),
    ("سبحان الله، والحمد لله، والله أكبر", "Glory to Allah, praise to Allah, Allah is greatest"),
    ("لا إله إلا الله", "There is no god but Allah"),
    ("سبحان الله العظيم", "Glory be to Allah, the Magnificent"),
)
WIDTH, HEIGHT = 436, 78


class Schedule:
    def __init__(self, settings):
        self.last = None
        self.restart(settings)

    def restart(self, settings):
        self.due = (time.monotonic() + 60 * settings["adhkar_minutes"]
                    if settings["adhkar_enabled"] else None)

    def ready(self):
        return self.due is not None and time.monotonic() >= self.due

    def phrase(self, language):
        self.last = random.choice([p for p in PHRASES if p != self.last])
        return self.last[0 if language == "ar" else 1]


def _backdrop(rtl):
    # Supersample the curved string and beads so the small icon stays smooth.
    scale = 4
    w, h = WIDTH * scale, HEIGHT * scale
    image = Image.new("RGB", (w, h))
    draw = ImageDraw.Draw(image)
    for x in range(w):
        glow = math.exp(-((x / w - 0.08) / 0.36) ** 2)
        draw.line((x, 0, x, h), (12, 29 + round(45 * glow), 46 + round(34 * glow)))

    def circle(x, y, r, color):
        draw.ellipse(tuple(round(v * scale) for v in (x-r, y-r, x+r, y+r)), fill=color)

    def line(points, color, weight):
        draw.line([(round(x*scale), round(y*scale)) for x, y in points],
                  fill=color, width=round(weight*scale))

    # A jade misbaha with brass separators and a fine hanging tassel.
    for index in range(17):
        angle = math.radians(76 + 21 * index)
        x, y = 40 + 17 * math.cos(angle), 32 + 17 * math.sin(angle)
        gold = index in (4, 12)
        circle(x, y + 0.7, 3, "#062c34")
        circle(x, y, 2.65, "#efc585" if gold else "#58bda7")
        circle(x - 0.45, y - 0.45, 1.95, "#ffdf9a" if gold else "#85e1c5")
        circle(x - 1, y - 1, 0.78, "#fcffff")
    line([(40, 48), (40, 55)], "#edd098", 2.2)
    for x in (35, 37.5, 40, 42.5, 45):
        line([(40, 55), (x, 64 - abs(40-x)*0.35)], "#edc487", 1.3)
    circle(40, 54, 2.2, "#ffe5ae")
    if rtl:
        image = image.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    mask = Image.new("L", (w, h))
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w-1, h-1), radius=23*scale, fill=255)
    image.putalpha(mask)
    return image.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)


def draw_banner(canvas, phrase, lang):
    rtl = lang == "ar"
    canvas.backdrop = ImageTk.PhotoImage(_backdrop(rtl), master=canvas)
    canvas.create_image(0, 0, image=canvas.backdrop, anchor="nw")
    x, anchor = (WIDTH-82, "e") if rtl else (82, "w")
    canvas.create_text(x, 20, text="تذكير بالأذكار" if rtl else "Dhikr reminder",
                       font=("Segoe UI", -14, "bold"), fill="#90e2cd", anchor=anchor)
    face = font.Font(root=canvas, family="Tahoma" if rtl else "Segoe UI",
                     size=-22 if rtl else -18, weight="bold")
    while face.measure(phrase) > WIDTH - 100 and abs(face.cget("size")) > 14:
        face.configure(size=face.cget("size") + 1)
    canvas.phrase_font = face
    canvas.create_text(x, 49, text=phrase, fill="#f4faf9", anchor=anchor, font=face,
                       width=WIDTH-100, justify="right" if rtl else "left")
