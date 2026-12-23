"""Non-activating Windows companion windows, driven by PrayerDesk's existing tick."""
import ctypes as c
from ctypes import wintypes as w
import math
import tkinter as tk
import winreg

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


def anchor(info,width,height):
    h,screen,work,bar,left=info
    tray=user.FindWindowExW(h,None,"TrayNotifyWnd",None)
    tasks=user.FindWindowExW(h,None,"ReBarWindow32",None)
    if tray and tasks and covers(screen,bar) and user.IsWindowVisible(w.HWND(tray)) and user.IsWindowVisible(w.HWND(tasks)):
        xy=slot(bar,bounds(tray),bounds(tasks),left,width,height)
        if xy:
            return xy
    return position(work,bar,left,width,height)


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


def palette():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            if winreg.QueryValueEx(k,"SystemUsesLightTheme")[0]:
                return "#f4f6fa","#172231","#097467"
    except OSError:
        pass
    return "#202429","#f5f7fa","#72dfc1"

def caption(name,minutes,ar,remaining):
    if not remaining:
        return name
    h,m=divmod(minutes,60)
    if ar:
        span=f"{h}:{m:02d}" if h else f"{m} د"
        return f"{name}  |  باقي {span}"
    return f"{name}  |  {h}h {m:02d}m left" if h else f"{name}  |  {m} min left"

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
            if self.windows:
                self.stop()
            return
        now=a.now_for_location()
        ar=a.language.get()=="ar"
        key=(now.date(),now.hour,now.minute,now.fold,ar,tuple(a.timings.items()),id(a.tomorrow),prefs["remaining"])
        if key!=self.key:
            if self.popup and (not self.key or key[0]!=self.key[0] or key[4:6]!=self.key[4:6]):
                self.dismiss()
            item=a.next_prayer()
            if not item:
                self.stop()
                return
            code,name,target=item
            mins=max(1,math.ceil((target.timestamp()-now.timestamp())/60))
            if self.popup and self.next_code!=code:
                self.dismiss()
            self.next_code=code
            self.text=caption(name,mins,ar,prefs["remaining"])
            self.key=key
        front=foreground() if prefs["hide_full"] else None
        colors=palette()
        active=set()
        for info in bars():
            h,screen,work,bar,left=info
            if covers(front,screen):
                continue
            active.add(h)
            if h not in self.windows:
                win=tk.Toplevel(a.root)
                win.withdraw()
                win.overrideredirect(True)
                win.attributes("-toolwindow",True)
                win.attributes("-topmost",True)
                win.label=tk.Label(win,font=("Segoe UI",10,"bold"),padx=12,pady=7,cursor="hand2")
                win.label.pack(fill="both",expand=True)
                win.label.bind("<Button-1>",lambda e,k=h:self.show(k))
                win.label.bind("<Enter>",lambda e,k=h:self.paint_button(k,True))
                win.label.bind("<Leave>",lambda e,k=h:self.paint_button(k))
                win.last=None
                self.windows[h]=win
            win=self.windows[h]
            state=(info,colors,self.text)
            if win.last!=state:
                if win.last and win.last[:2]!=state[:2]:
                    self.dismiss()
                win.label.configure(text="☾  "+self.text,bg=colors[0],fg=colors[1],
                                    highlightthickness=0,bd=0)
                win.label.update_idletasks()
                win.size=(win.label.winfo_reqwidth(),win.label.winfo_reqheight())
                win.last=state
                self.paint_button(h)
            xy=anchor(info,*win.size)
            if getattr(win,"placed",None)!=(xy,win.size):
                if self.popup and self.open_bar==h:
                    self.dismiss()
                self.place(win,xy,win.size,8)
                win.placed=(xy,win.size)
            else:
                # Explorer can raise its topmost taskbar after a tray interaction.
                point=w.POINT(xy[0]+win.size[0]//2,xy[1]+win.size[1]//2)
                if user.GetAncestor(user.WindowFromPoint(point),2)==h:
                    user.SetWindowPos(user.GetParent(win.winfo_id()),-1,0,0,0,0,0x13)
        for h in set(self.windows)-active:
            if self.popup and self.open_bar==h:
                self.dismiss()
            self.windows.pop(h).destroy()

    def paint_button(self,h,hover=False):
        win=self.windows.get(h)
        if not win or not win.last:
            return
        bg,fg,accent=win.last[1]
        selected=self.popup is not None and self.open_bar==h
        tint="#d1eee8" if bg=="#f4f6fa" else "#174543"
        win.label.configure(bg=tint if hover or selected else bg,fg=accent if selected else fg)

    def place(self,win,xy,size,radius):
        width,height=size
        x,y=xy
        win.geometry(f"{width}x{height}+{x}+{y}")
        win.update_idletasks()
        if win.state()=="withdrawn":
            if hasattr(win,"label"):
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
        info,(bg,fg,accent),_=win.last
        self.open_bar=h
        p=self.popup=tk.Toplevel(self.app.root,bg=bg)
        p.withdraw()
        p.overrideredirect(True)
        p.attributes("-toolwindow",True)
        p.attributes("-topmost",True)
        self.paint_button(h)
        ar=self.app.language.get()=="ar"
        scale=max(.85,self.app.root.winfo_fpixels("1i")/96)
        def px(n):
            return round(scale*n)
        width,height=px(278),px(260)
        cv=tk.Canvas(p,width=width,height=height,bg=bg,bd=0,highlightthickness=0)
        cv.pack()
        border="#c8d1d6" if bg=="#f4f6fa" else "#48555d"
        tint="#d1eee8" if bg=="#f4f6fa" else "#194340"
        cv.create_text(px(259 if ar else 19),px(25),anchor="e" if ar else "w",
                       text="مواقيت اليوم" if ar else "Today's prayers",fill=fg,
                       font=("Segoe UI",-px(17),"bold"))
        cv.create_line(px(17),px(49),px(261),px(49),fill=border)
        for i,(code,name,clock) in enumerate(self.app.counter_rows()):
            y=px(76+39*i)
            active=code==self.next_code
            color=accent if active else fg
            if active:
                cv.create_line(px(26),y,px(252),y,fill=tint,width=px(35),capstyle=tk.ROUND)
            face=("Segoe UI",-px(15),"bold" if active else "normal")
            cv.create_text(px(226 if ar else 52),y,anchor="e" if ar else "w",
                           text=name,fill=color,font=face,tags=("prayer",code))
            cv.create_text(px(23 if ar else 255),y,anchor="w" if ar else "e",
                           text=clock,fill=color,font=face,tags=("clock",code))
            x=px(249 if ar else 29)
            moon=i in (0,3,4)
            r=px(8 if moon else 5)
            cv.create_oval(x-r,y-r,x+r,y+r,outline=color,width=px(2),fill=color if moon else "")
            if moon:
                cv.create_oval(x-r+px(4),y-r-px(3),x+r+px(4),y+r-px(3),
                               fill=tint if active else bg,outline="")
            else:
                for n in range(8):
                    dx,dy=math.cos(n*math.pi/4),math.sin(n*math.pi/4)
                    cv.create_line(x+dx*px(8),y+dy*px(8),x+dx*px(11),y+dy*px(11),
                                   fill=color,width=px(2))
        p.canvas=cv
        p.bind("<Escape>",lambda e:self.dismiss())
        button=bounds(user.GetParent(win.winfo_id()))
        self.place(p,flyout_position(info,button,width,height),(width,height),px(13))
        p.focus_force()
        p.bind("<FocusOut>",lambda e:self.dismiss() if self.popup is p else None)
