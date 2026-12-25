"""Shared Tk surfaces for Miqat preferences and status pages."""
from functools import lru_cache
import tkinter as tk
from tkinter import ttk
from PIL import Image, ImageDraw, ImageTk
from ui_text import tr


class RoundedPanel(tk.Canvas):
    """A pixel-sized background for real Tk controls, sized by pack or grid."""

    def __init__(self, parent, bg, fill, border, radius=10, **kwargs):
        super().__init__(parent, bg=bg, bd=0, highlightthickness=0, **kwargs)
        self.radius = radius
        self.fill = fill
        self.border = border
        self.bind("<Configure>", self._draw)

    def _draw(self, event):
        w, h = event.width - 1, event.height - 1
        r = min(self.radius, w // 2, h // 2)
        self.delete("surface")
        self.create_polygon(r, 0, w-r, 0, w, 0, w, r, w, h-r, w, h, w-r, h,
                            r, h, 0, h, 0, h-r, 0, r, 0, 0, smooth=True,
                            fill=self.fill, outline=self.border, tags="surface")

    def paint(self, fill, border):
        self.fill, self.border = fill, border
        self.itemconfigure("surface", fill=fill, outline=border)

# Reuse the same visual vocabulary for tabs and their section headings.
ICONS = {"location": "location", "offsets": "offsets", "appearance": "appearance",
         "prayers": "prayers", "iqama": "reminders", "adhkar": "prayers",
         "background": "desktop", "taskbar": "desktop", "updates": "updates"}


def card(parent, key, colors, icons, face):
    bg = colors["card"]
    frame = RoundedPanel(parent, parent["bg"], bg, colors["border"], radius=18)
    header = tk.Frame(frame, bg=bg)
    header.pack(fill="x", padx=20, pady=(14, 12))
    title = tk.Label(header, bg=bg, fg=colors["text"], bd=0, padx=0, pady=0,
                     font=face(22, True))
    sign = tk.Label(header, bg=bg, image=icons.get(ICONS[key]), bd=0, padx=0, pady=0)
    tk.Frame(frame, bg=colors["border"], height=1).pack(fill="x", padx=18)
    body = tk.Frame(frame, bg=bg)
    body.pack(fill="x", padx=4, pady=(14, 16))
    return frame, title, sign, body


def setting_row(parent, colors, face, *, description=False):
    """A label stack and a trailing widget, placed by layout_row."""
    row = RoundedPanel(parent, parent["bg"], colors["row"], colors["row_border"], radius=14)
    copy = tk.Frame(row, bg=row.fill)
    title = tk.Label(copy, bg=row.fill, fg=colors["text"], font=face(16, True),
                     bd=0, padx=0, pady=0)
    title.pack(fill="x")
    detail = None
    if description:
        detail = tk.Label(copy, bg=row.fill, fg=colors["muted"], font=face(13),
                          bd=0, padx=0, pady=0)
        detail.pack(fill="x", pady=(4, 0))
    return row, copy, title, detail


def layout_row(parts, width, rtl, compact):
    row, copy, title, detail, field = parts
    stacked = width < 510
    field_width = 310 if width >= 680 else min(290, max(240, width - 282))
    gap = 12 if compact else 16
    limit = width - 90 - (0 if stacked else field_width + 18)
    for label in (title, detail):
        if label is not None:
            label.configure(wraplength=max(85, limit), anchor="e" if rtl else "w",
                            justify="right" if rtl else "left")
    row.columnconfigure(0, weight=int(stacked or not rtl))
    row.columnconfigure(1, weight=int(not stacked and rtl))
    copy.grid(row=0, column=0 if stacked else int(rtl), sticky="ew", padx=16,
              pady=(gap, 5 if stacked else gap))
    field.configure(width=field_width)
    field.grid(row=int(stacked), column=0 if stacked else int(not rtl), sticky="ew",
               padx=16 if stacked else (16, 4) if rtl else (4, 16),
               pady=(0, gap) if stacked else gap)


def select_row(parent, colors, face, *, description=False, **kwargs):
    row, copy, title, detail = setting_row(parent, colors, face, description=description)
    row.pack(fill="x", pady=(0, 10))
    field = tk.Frame(row, height=42, bg=row.fill)
    field.pack_propagate(False)
    box = ttk.Combobox(field, style="Prayer.TCombobox", **kwargs)
    box.pack(fill="both", expand=True)
    return (row, copy, title, detail, field), box


def switch_images(root, colors):
    """The native Checkbutton owns focus, variable changes and the Space key."""
    images = {}
    for rtl in (False, True):
        for active in (False, True):
            im = Image.new("RGBA", (144, 72))
            draw = ImageDraw.Draw(im)
            track = colors["switch"] if active else colors["switch_off"]
            draw.rounded_rectangle((0, 0, 143, 71), radius=36, fill=track)
            center = 108 if active != rtl else 36
            draw.ellipse((center-25, 10, center+25, 60), fill="white")
            track_image = im.resize((40, 20), Image.Resampling.LANCZOS)
            images[rtl, active, False] = ImageTk.PhotoImage(track_image, master=root)
            faded = Image.blend(track_image, Image.new("RGBA", track_image.size, colors["row"]), .5)
            faded.putalpha(track_image.getchannel("A"))
            images[rtl, active, True] = ImageTk.PhotoImage(faded, master=root)
    return images


def switch(parent, colors, face, variable, command=None):
    row = RoundedPanel(parent, parent["bg"], colors["row"], colors["row_border"], radius=12)
    box = tk.Checkbutton(row, variable=variable, command=command, indicatoron=False,
                         bg=row.fill, fg=colors["text"], selectcolor=row.fill,
                         activebackground=colors["highlight"], activeforeground=colors["text"],
                         disabledforeground=colors["muted"], cursor="hand2", font=face(14, True),
                         bd=0, relief="flat", offrelief="flat", overrelief="flat", takefocus=True,
                         highlightbackground=row.fill, highlightcolor=colors["accent2"],
                         highlightthickness=1, padx=3, pady=3)
    box.pack(fill="x", padx=9, pady=7)
    # The same native checkbutton owns selection, focus and Space for the entire row.
    box.track = tk.Label(row, bg=row.fill, bd=0, cursor="hand2")
    box.selection = variable
    def refresh(*_):
        if hasattr(box, "tracks"):
            box.track.configure(image=box.tracks[box.rtl, variable.get(), box["state"] == "disabled"])
    token = variable.trace_add("write", refresh)
    box.bind("<Destroy>", lambda _: variable.trace_remove("write", token))
    box.refresh_track = refresh
    for area in (row, box.track):
        area.bind("<Button-1>", lambda _: box.invoke() if box["state"] != "disabled" else None)
    return box


def layout_switch(box, images, rtl, width):
    box.tracks, box.rtl = images, rtl
    box.configure(anchor="e" if rtl else "w", justify="right" if rtl else "left",
                  wraplength=max(82, width-88))
    box.pack_configure(padx=(60, 10) if rtl else (10, 60))
    box.track.place(relx=0 if rtl else 1, rely=.5, x=12 if rtl else -12, anchor="w" if rtl else "e")
    box.refresh_track()


def preview_tiles(parent, themes, current, face, select):
    """Clickable miniatures of the actual card, rail and accent colors."""
    frame = tk.Frame(parent, bg=parent["bg"])
    frame.pack(fill="x", pady=(4, 4))
    buttons = {}
    for index, (key, palette) in enumerate(themes.items()):
        frame.columnconfigure(index, weight=1, uniform="theme")
        tile = RoundedPanel(frame, frame["bg"], palette["page"],
                            themes[current]["accent"] if key == current else themes[current]["border"], radius=14)
        tile.grid(row=0, column=index, sticky="ew", padx=(0, 6) if not index else (6, 0))
        sample = tk.Canvas(tile, bg=palette["page"], height=72, width=100, highlightthickness=0)
        sample.pack(fill="x", padx=12, pady=(10, 2))
        def draw(event, c=palette):
            cv, w = event.widget, event.width
            cv.delete("all")
            cv.create_rectangle(0, 0, w*.24, 72, fill=c["rail"], outline=c["border"])
            for i in range(3):
                y = 10 + 20*i
                cv.create_line(8, y+5, w*.24-8, y+5, fill=c["accent"] if not i else c["muted"], width=4)
                cv.create_rectangle(w*.28, y-4, w-2, y+12, fill=c["selection" if i==1 else "card"], outline=c["border"])
                cv.create_line(w*.32, y+4, w*.6, y+4, fill="white" if i==1 else c["text"], width=2)
                cv.create_line(w*.82, y+4, w-11, y+4, fill="white" if i==1 else c["accent2"], width=3)
        sample.bind("<Configure>", draw)
        button = tk.Button(tile, command=lambda i=index: select(i), bg=palette["page"], fg=palette["text"],
                           activebackground=palette["selection"], activeforeground="white", relief="flat",
                           bd=0, highlightbackground=palette["page"], highlightcolor=palette["accent2"],
                           takefocus=True, cursor="hand2", font=face(15, True))
        button.pack(fill="x", padx=10, pady=(0, 8))
        for widget in (sample, tile):
            widget.configure(cursor="hand2")
            widget.bind("<Button-1>", lambda _, b=button: b.invoke())
        buttons[key] = button
    return buttons


def rounded_action(parent, colors, face, command):
    slot = RoundedPanel(parent, parent["bg"], colors["selection"], colors["selection"], radius=12)
    button = action(slot, colors, face, command, primary=True)
    button.configure(highlightbackground=slot.fill)
    button.pack(fill="x", padx=9, pady=3)
    slot.bind("<Button-1>", lambda _: button.invoke())
    return button


def action(parent, colors, face, command, *, primary=False):
    return tk.Button(parent, command=command, relief="flat", bd=0, cursor="hand2",
                     bg=colors["selection"] if primary else colors["row"],
                     disabledforeground=colors["muted"], fg="white" if primary else colors["text"], activebackground=colors["accent"],
                     activeforeground=colors["on_accent"], font=face(14, True), takefocus=True,
                     highlightbackground=parent["bg"], highlightcolor=colors["accent2"],
                     highlightthickness=1, pady=5, padx=8)


def preview_label(lang):
    return tr(lang, "Taskbar preview", "معاينة شريط المهام", "Aperçu de la barre des tâches",
              "Vorschau der Taskleiste")


@lru_cache(maxsize=48)
def schedule_surface(code, width, height, fill, rtl, accent, border):
    """Cache pixels only. Tk owns each window's image handles."""
    from PIL import Image, ImageDraw
    from home_view import icon
    glyph = {"Fajr": 0, "Sunrise": 0, "Dhuhr": 1, "Asr": 2, "Maghrib": 3, "Isha": 4}
    image = Image.new("RGBA", (width, height))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((0, 0, width-1, height-1), radius=15, fill=fill, outline=border)
    icon(draw, width-29 if rtl else 29, 30 if height > 80 else 35, 16, glyph[code], accent, fill)
    return image
