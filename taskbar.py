"""Non-activating Windows companion windows, driven by PrayerDesk's existing tick."""
import ctypes as c
from ctypes import wintypes as w
import math
import tkinter as tk
from tkinter import font
from ui_text import tr

user=c.WinDLL("user32")
user.FindWindowExW.restype=w.HWND
user.FindWindowExW.argtypes=[w.HWND,w.HWND,w.LPCWSTR,w.LPCWSTR]
user.MonitorFromWindow.restype=w.HANDLE
user.MonitorFromWindow.argtypes=[w.HWND,w.DWORD]
user.GetMonitorInfoW.argtypes=[w.HANDLE,c.c_void_p]
user.GetWindowRect.argtypes=[w.HWND,c.POINTER(w.RECT)]
user.GetForegroundWindow.restype=w.HWND
user.GetParent.restype=w.HWND
user.GetParent.argtypes=[w.HWND]
user.SetWindowPos.argtypes=[w.HWND,w.HWND,c.c_int,c.c_int,c.c_int,c.c_int,w.UINT]

class Monitor(c.Structure):
    _fields_=[("size",w.DWORD),("bounds",w.RECT),("work",w.RECT),("flags",w.DWORD)]

def rect(r):
    return r.left,r.top,r.right,r.bottom

def bounds(hwnd):
    r=w.RECT()
    if user.GetWindowRect(hwnd,c.byref(r)):
        return rect(r)

def covers(r,screen):
    l,t,x,y=screen
    return bool(r and r[0]<=l and r[1]<=t and r[2]>=x and r[3]>=y)

def foreground():
    h=user.GetForegroundWindow()
    name=c.create_unicode_buffer(128)
    user.GetClassNameW(w.HWND(h),name,128)
    if name.value not in ("WorkerW","Progman","Shell_TrayWnd","Shell_SecondaryTrayWnd"):
        return bounds(h)

def bars():
    for cls in ("Shell_TrayWnd","Shell_SecondaryTrayWnd"):
        h=None
        while (h:=user.FindWindowExW(None,h,cls,None)):
            m=Monitor()
            m.size=c.sizeof(m)
            bar=bounds(h)
            if bar and user.GetMonitorInfoW(user.MonitorFromWindow(h,2),c.byref(m)):
                tray=user.FindWindowExW(h,None,"TrayNotifyWnd",None)
                area=bounds(tray) if tray else None
                left=(area[0]+area[2]<bar[0]+bar[2] if area else
                      user.GetWindowLongW(w.HWND(h),-20) & 0x00400000)
                yield h,rect(m.bounds),rect(m.work),bar,bool(left)

def position(work,bar,left,width,height):
    l,t,r,b=work
    x,y,u,v=bar
    if u-x>v-y:
        px=l+5 if left else r-width-5
        py=max(t,v)+4 if y+v<t+b else min(b,y)-height-4
    else:
        px=max(l,u)+4 if x+u<l+r else min(r,x)-width-4
        py=b-height-5
    return max(l,min(px,r-width)),max(t,min(py,b-height))

def slot(bar, tray, tasks, left, width, height):
    """Use only an observed gap between the notification and task button areas."""
    l,t,r,b=bar
    if not tray or not tasks or b-t>=r-l or height+2>b-t:
        return None
    if any(not (l<=box[0]<box[2]<=r and box[1]<b and box[3]>t) for box in (tray,tasks)):
        return None
    start,end=(tray[2],tasks[0]) if left else (tasks[2],tray[0])
    if end-start<width+12:
        return None
    return (start+6 if left else end-width-6, t+(b-t-height)//2)


def tray_slot(info,width,height):
    h,screen,work,bar,left=info
    tray=user.FindWindowExW(h,None,"TrayNotifyWnd",None)
    container=user.FindWindowExW(h,None,"ReBarWindow32",None)
    switcher=user.FindWindowExW(container or h,None,"MSTaskSwWClass",None)
    tasks=user.FindWindowExW(switcher or h,None,"MSTaskListWClass",None)
    if tray and covers(screen,bar) and user.IsWindowVisible(w.HWND(tray)):
        for candidate in (tasks, switcher, container):
            if candidate and user.IsWindowVisible(w.HWND(candidate)):
                xy=slot(bar,bounds(tray),bounds(candidate),left,width,height)
                if xy:
                    return xy
    return None


def anchor(info, width, height):
    return tray_slot(info, width, height)


def card_size(info, scale, root=None, card=None):
    """Preserve the old tray-side anchor if the observed gap is sufficient."""
    width = round(CARD_WIDTH * scale)
    bar = info[3]
    height = min(round(CARD_HEIGHT * scale), bar[3] - bar[1] - 4)
    if card:
        height = min(height, round(46 * scale))
        width = measured_width(root, scale, *card[1:4], compact=True)
    if height >= round(38 * scale) and tray_slot(info, width, height):
        return width, height
    if card:
        width = measured_width(root, scale, *card[1:4])
    return width, round(CARD_HEIGHT * scale)


def flyout_position(info,button,width,height):
    _,_,work,bar,left=info
    l,t,r,b=work
    x,y=position(work,bar,left,width,height)
    if bar[2]-bar[0]>bar[3]-bar[1]:
        x=button[0] if left else button[2]-width
        y=button[3]+8 if bar[1]+bar[3]<t+b else button[1]-height-8
    else:
        x=button[2]+8 if bar[0]+bar[2]<l+r else button[0]-width-8
        y=button[3]-height
    return max(l+4,min(x,r-width-4)),max(t+4,min(y,b-height-4))


gdi=c.WinDLL("gdi32")
gdi.CreateRoundRectRgn.restype=w.HANDLE
gdi.DeleteObject.argtypes=[w.HANDLE]
user.SetWindowRgn.argtypes=[w.HWND,w.HANDLE,w.BOOL]
user.WindowFromPoint.argtypes=[w.POINT]
user.WindowFromPoint.restype=w.HWND
user.GetAncestor.argtypes=[w.HWND,w.UINT]
user.GetAncestor.restype=w.HWND


def rounded_window(hwnd,width,height,radius):
    region=gdi.CreateRoundRectRgn(0,0,width+1,height+1,radius*2,radius*2)
    # Ownership transfers to Windows only on success.
    if region and not user.SetWindowRgn(hwnd,region,True):
        gdi.DeleteObject(region)


CARD_WIDTH = 316
CARD_HEIGHT = 70


def palette(theme="dark"):
    """The card and popup follow the selected Miqat theme on every monitor."""
    if theme == "light":
        return "#f4f6fa", "#172231", "#097467"
    return "#191919", "#f5f7fa", "#82e6cc"


def duration(seconds):
    hours, rest = divmod(max(0, seconds), 3600)
    return f"{hours:02}:{rest//60:02}:{rest%60:02}"


def caption(name, seconds, lang, remaining):
    if not remaining:
        return name
    span = duration(seconds)
    label = tr(lang, f"{span} left", f"متبقي {span}", f"Dans {span}", f"Noch {span}")
    return f"{name}  |  {label}"


def card_detail(label, lang, tomorrow):
    subtitle = label.partition("  |  ")[2]
    if tomorrow:
        day = tr(lang, "Tomorrow", "غدًا", "Demain", "Morgen")
        subtitle = day + (" · " + subtitle if subtitle else "")
    return subtitle


def measure(root, scale, value, size, weight="bold"):
    face = font.Font(root=root, family="Segoe UI", size=-round(size*scale), weight=weight)
    # Reserve tabular slots even on machines using proportional fallback digits.
    sample = "".join("8" if ch.isdecimal() else ch for ch in value)
    return math.ceil(face.measure(sample)/scale) + 4


def measured_width(root, scale, name, clock, subtitle, compact=False):
    title = measure(root, scale, name, 16 if compact else 19)
    time = measure(root, scale, clock, 19 if compact else 21)
    detail = measure(root, scale, subtitle, 13 if compact else 15, "normal")
    width = (45 + max(title, detail) + 10 + time + 12 if compact else
             68 + max(title + 10 + time, detail) + 16)
    return round(scale * min(300, max(160, width)))


def panel_scale(info, fallback):
    handle, _, work, _, _ = info
    get_dpi = getattr(user, "GetDpiForWindow", None)
    dpi = get_dpi(w.HWND(handle)) if get_dpi else 0
    return min((work[2]-work[0]-12)/360, (work[3]-work[1]-12)/350,
               max(.85, (dpi or fallback)/96))


def draw_panel(cv, scale, lang, colors, name, clock, subtitle, code,
               rows=None, selected=False, tomorrow=False, dock_height=None, card_width=CARD_WIDTH):
    """Mirror positions, keeping each clock and translated label in its own box."""
    cv.delete("all")
    bg, fg, accent = colors
    light = bg == "#f4f6fa"
    tint = "#d7eee9" if light else "#303532"
    muted = "#465866" if light else "#c5c5c5"
    gold = "#805516" if light else "#edcb8d"
    face = "Segoe UI"
    rtl = lang == "ar"
    expanded = rows is not None
    width = 360 if expanded else card_width
    surface = tint if selected else bg
    cv.configure(bg=surface)

    def px(n):
        return round(n*scale)

    def x(n):
        return px(width-n if rtl else n)

    def text(pos, y, value, size, limit, color, tag, end=False, bold=True):
        weight = "bold" if bold else "normal"
        f = font.Font(root=cv, family=face, size=-px(size), weight=weight)
        max_height = 18 if dock_height and dock_height < CARD_HEIGHT and tag in ("name", "countdown") else 40
        while (f.measure(value) > px(limit)-3 or f.metrics("linespace") > px(max_height)) and size > 9:
            size -= 1
            f.configure(size=-px(size))
        cv.create_text(x(pos), px(y), text=value, anchor="e" if rtl != end else "w",
                       font=(face, -px(size), weight), fill=color, tags=tag)

    def glyph(pos, y, prayer, color, fill):
        cx, cy = x(pos), px(y)
        def disc(r, dx, dy, ink):
            cv.create_oval(cx+px(dx-r), cy+px(dy-r), cx+px(dx+r), cy+px(dy+r),
                           fill=ink, outline="")
        if prayer in ("Fajr", "Isha", "Maghrib"):
            disc(10, 0, 0, color)
            disc(9, 4, -4, fill)
            disc(1.7, 7, -6, color)
        else:
            disc(5, 0, 0, color)
            for n in range(8):
                dx, dy = math.cos(n*math.pi/4), math.sin(n*math.pi/4)
                cv.create_line(cx+px(8*dx), cy+px(8*dy), cx+px(11*dx), cy+px(11*dy),
                               fill=color, width=px(2), capstyle=tk.ROUND)

    if not expanded and dock_height and dock_height < CARD_HEIGHT:
        cy = dock_height / 2
        space = measure(cv, scale, clock, 19)
        cv.create_oval(x(7), px(cy-15), x(37), px(cy+15), fill=bg if selected else tint, outline="")
        glyph(22, cy, code, gold, bg if selected else tint)
        text(45, cy-9 if subtitle else cy, name, 16, width-67-space, fg, "name")
        text(width-12, cy, clock, 19, space, accent, "time", True)
        if subtitle:
            text(45, cy+9, subtitle, 13, width-67-space, muted, "countdown", bold=False)
        return
    cy = 42 if expanded else CARD_HEIGHT // 2
    fill = bg if selected else tint
    # A crescent or solar medallion, followed by separate name and time
    # columns so Windows bidi handling never rearranges the two values.
    cv.create_oval(x(12), px(cy-22), x(56), px(cy+22), fill=fill, outline="")
    cv.create_arc(x(12), px(cy-22), x(56), px(cy+22), start=40, extent=100,
                  style=tk.ARC, outline=gold, width=px(2))
    glyph(34, cy, code, gold, fill)
    label_y = cy-13 if subtitle else cy
    clock_space = measure(cv, scale, clock, 21)
    text(68, label_y, name, 21 if expanded else 19, width-94-clock_space, fg, "name")
    text(width-16, label_y, clock, 21, clock_space, accent, "time", True)
    if subtitle:
        text(68, cy+15, subtitle, 15, width-82, muted, "countdown", bold=False)
    if not expanded:
        return
    cv.create_line(px(20), px(79), px(340), px(79), fill=tint, width=px(2))
    text(20, 96, tr(lang, "Today’s prayers", "مواقيت اليوم", "Prières du jour",
                     "Heutige Gebete"), 14, 315, muted, "heading")
    for i, (key, title, value) in enumerate(rows):
        y = 132 + 48*i
        active = key == code and not tomorrow
        color = accent if active else fg
        if active:
            cv.create_line(px(32), px(y), px(328), px(y), fill=tint, width=px(42), capstyle=tk.ROUND)
        glyph(34, y, key, color if active else muted, tint if active else bg)
        text(60, y, title, 18, 167, color, ("prayer", key), bold=active)
        text(336, y, value, 18, 104, color, ("clock", key), True, active)


class Counter:
    def __init__(self,app):
        self.app=app
        self.windows={}
        self.popup=None
        self.key=None

    def dismiss(self):
        if self.popup:
            self.popup.destroy()
            self.popup=None
            self.paint_button(self.open_bar)

    def stop(self):
        self.dismiss()
        for win in self.windows.values():
            win.destroy()
        self.windows.clear()
        self.text = ""
        self.key=None

    def refresh(self):
        self.key=None
        self.tick()

    def tick(self):
        try:
            self.sync()
        except (tk.TclError,OSError,ValueError,KeyError):
            self.stop()

    def sync(self):
        a=self.app
        prefs=a.committed
        if not prefs["counter"] or not a.timings:
            self.stop()
            return
        now=a.now_for_location()
        lang = a.language.get()
        item = a.next_prayer(now)
        if not item:
            self.stop()
            return
        code, name, target = item
        seconds = max(0, math.ceil(target.timestamp()-now.timestamp()))
        self.next_code = code
        self.text = caption(name, seconds, lang, prefs["remaining"])
        self.tomorrow = target.date() != now.date()
        subtitle = card_detail(self.text, lang, self.tomorrow)
        self.card = (lang, name, a.target_clock(target), subtitle, code)
        self.key = (self.card, tuple(a.counter_rows()), self.tomorrow)
        front=foreground() if prefs["hide_full"] else None
        colors=palette(a.theme.get())
        active=set()
        for info in bars():
            h,screen,work,bar,left=info
            if covers(front,screen):
                continue
            if work[2]-work[0] < 200 or work[3]-work[1] < 200:
                continue
            scale = panel_scale(info, a.root.winfo_fpixels("1i"))
            size = card_size(info, scale, a.root, self.card)
            xy = anchor(info, *size)
            if xy is None:
                continue
            active.add(h)
            if h not in self.windows:
                win=tk.Toplevel(a.root)
                win.withdraw()
                win.overrideredirect(True)
                win.attributes("-toolwindow",True)
                win.attributes("-topmost",True)
                win.label=tk.Canvas(win,bd=0,highlightthickness=0,cursor="hand2")
                win.label.pack(fill="both",expand=True)
                win.label.bind("<Button-1>",lambda e,k=h:self.show(k))
                win.label.bind("<Enter>",lambda e,k=h:self.paint_button(k,True))
                win.label.bind("<Leave>",lambda e,k=h:self.paint_button(k))
                win.last=None
                self.windows[h]=win
            win=self.windows[h]
            state = (info, colors, scale, self.key)
            changed = win.last != state or getattr(win, "size", None) != size
            if changed:
                win.size = size
                win.last = state
                self.paint_button(h)
            if getattr(win,"placed",None)!=(xy,win.size):
                self.place(win,xy,win.size,round(17*scale))
                changed = True
                win.placed=(xy,win.size)
            else:
                # Explorer can raise its topmost taskbar after a tray interaction.
                point=w.POINT(xy[0]+win.size[0]//2,xy[1]+win.size[1]//2)
                if user.GetAncestor(user.WindowFromPoint(point),2)==h:
                    user.SetWindowPos(user.GetParent(win.winfo_id()),-1,0,0,0,0,0x13)
            if changed and self.popup and self.open_bar == h:
                self.paint_popup(h)
        for h in set(self.windows)-active:
            if self.popup and self.open_bar==h:
                self.dismiss()
            self.windows.pop(h).destroy()

    def paint_button(self,h,hover=False):
        win=self.windows.get(h)
        if not win or not win.last:
            return
        _, colors, scale, _ = win.last
        lang, name, clock, subtitle, code = self.card
        selected = self.popup is not None and self.open_bar == h
        draw_panel(win.label, scale, lang, colors, name, clock, subtitle, code,
                   selected=selected or hover, dock_height=win.size[1]/scale,
                   card_width=win.size[0]/scale)

    def paint_popup(self, h):
        win = self.windows[h]
        info, colors, scale, _ = win.last
        lang, name, clock, subtitle, code = self.card
        p = self.popup
        size = round(360*scale), round(350*scale)
        draw_panel(p.canvas, scale, lang, colors, name, clock, subtitle, code,
                   self.key[1], tomorrow=self.tomorrow)
        button = bounds(user.GetParent(win.winfo_id()))
        self.place(p, flyout_position(info, button, *size), size, round(18*scale))

    def place(self,win,xy,size,radius):
        width,height=size
        x,y=xy
        win.geometry(f"{width}x{height}")  # SetWindowPos takes signed screen coordinates.
        win.update_idletasks()
        if win.state()=="withdrawn":
            user.SetWindowPos(user.GetParent(win.winfo_id()), -1, x, y, width, height, 0x10)
            if hasattr(win,"label") or hasattr(win,"canvas"):
                handle=w.HWND(user.GetParent(win.winfo_id()))
                style=user.GetWindowLongW(handle,-20)
                user.SetWindowLongW(handle,-20,style | 0x08000000)
            win.deiconify()
        win.update_idletasks()
        hwnd=user.GetParent(win.winfo_id())
        user.SetWindowPos(hwnd,-1,x,y,width,height,0x10)
        rounded_window(hwnd,width,height,radius)

    def show(self,h):
        if self.popup:
            previous=self.open_bar
            self.dismiss()
            if previous==h:
                return
        win=self.windows.get(h)
        if not win or not self.app.timings:
            return
        bg=win.last[1][0]
        self.open_bar=h
        p=self.popup=tk.Toplevel(self.app.root,bg=bg)
        p.withdraw()
        p.overrideredirect(True)
        p.attributes("-toolwindow",True)
        p.attributes("-topmost",True)
        self.paint_button(h)
        p.canvas = tk.Canvas(p, bd=0, highlightthickness=0)
        p.canvas.pack(fill="both", expand=True)
        p.bind("<Escape>",lambda e:self.dismiss())
        self.paint_popup(h)
        # Do not activate the flyout over a game or take focus from other apps.
        def outside_click():
            if self.popup is not p:
                return
            point = w.POINT()
            if user.GetCursorPos(c.byref(point)) and any(
                    user.GetAsyncKeyState(key) & 0x8000 for key in (1, 2)):
                for surface in (win, p):
                    l, t, r, b = bounds(user.GetParent(surface.winfo_id()))
                    if l <= point.x < r and t <= point.y < b:
                        break
                else:
                    self.dismiss()
                    return
            p.after(50, outside_click)
        p.after(50, outside_click)
