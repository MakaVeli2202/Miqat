"""Responsive Miqat home view."""
from PIL import Image, ImageDraw, ImageTk
from scenes import panel
from datetime import timedelta
import math
from ui_text import tr


def icon(d, x, y, r, i, gold, fill):
    pen=max(2,round(r*.10))
    def line(*coords):
        d.line([(x+a*r,y+b*r) for a,b in zip(coords[::2],coords[1::2])],fill=gold,width=pen)
    def box(a,b,size):
        return (x+(a-size)*r,y+(b-size)*r,x+(a+size)*r,y+(b+size)*r)
    if i==4:
        d.ellipse(box(-.1,0,.88),fill=gold)
        d.ellipse(box(.2,-.25,.83),fill=fill)
        for a,b in ((.35,-.75),(.83,-.25)):
            line(a-.14,b,a+.14,b)
            line(a,b-.14,a,b+.14)
        return
    a,b=(.3,-.22) if i==2 else (0,.3 if i in (0,3) else 0)
    size=.47 if i in (1,2) else .63
    d.arc(box(a,b,size),180,360 if i in (0,3) else 540,fill=gold,width=pen)
    for j in range(12):
        if i in (0,3) and j not in range(7,12):continue
        u,v=math.cos(j*math.pi/6),math.sin(j*math.pi/6)
        line(a+u*(size+.16),b+v*(size+.16),a+u*(size+.39),b+v*(size+.39))
    if i in (0,3):
        line(-1.23,.3,1.23,.3)
        if i==3:
            line(-.85,.54,.85,.54)
            line(-.4,.78,.4,.78)
    if i==2:
        d.rounded_rectangle((x-r,y,x+.54*r,y+.72*r),radius=.36*r,fill=fill,outline=gold,width=pen)
        d.ellipse(box(-.25,.04,.43),fill=fill,outline=gold,width=pen)
        d.rectangle((x-.63*r,y+.08*r,x+.13*r,y+.5*r),fill=fill)

def paint(app,prayers,strings):
    canvas=app.main_canvas
    w,h=canvas.winfo_width(),canvas.winfo_height()
    if w<200 or h<150:return
    lang=app.language.get()
    rtl=lang=='ar'
    c = app.colors
    ink, gold = c["text"], c["accent2"]
    scale = min(w / 1120, h / 660)
    gap = max(14, round(w * .018))
    outer = max(18, round(w * .025))
    top, bottom = round(h * .14), h - outer
    hero = bottom - top
    photo_width = round((w - 2 * outer) * .44)
    photo_x = w - outer - photo_width if rtl else outer
    mid = photo_x + photo_width / 2
    column = outer if rtl else photo_x + photo_width + gap
    cw = w - 2 * outer - photo_width - gap
    stride = (hero + gap / 2) / len(prayers)
    row_height = stride - gap / 2
    now=app.now_for_location()
    item,iq_start=app.home_event(now)
    active=item[0] if item else None
    # Select the most recent prayer scene, including the previous day after midnight.
    recent_scenes = [(target.timestamp(), code) for _, code, _, target in app.prayer_events(now)
                     if target.timestamp() <= now.timestamp()]
    hero_code = max(recent_scenes, default=(0, "Isha"))[1]
    light = app.theme.get() == "light"
    hero_text = c["text"] if light else "white"
    hero_accent = c["selection"] if light else "#FFE6BB"
    key=(w,h,app.theme.get(),rtl,active,hero_code)
    if getattr(app,'_main_canvas_cache_key',None)!=key:
        im=Image.new('RGB',(w,h),c['bg'])
        d=ImageDraw.Draw(im)
        photo = panel(hero_code, (photo_width, hero), light)
        mask = Image.new("L", (photo_width, hero))
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, photo_width-1, hero-1), 18, fill=255)
        im.paste(photo, (photo_x, top), mask)
        for i, (code, _) in enumerate(prayers):
            y = top + stride * i
            on = active == code
            fill = c["selection"] if on else c["panel"]
            card_image = panel(code, (round(cw), round(row_height)), light, row=True, active=on)
            card_mask = Image.new("L", card_image.size, 0)
            ImageDraw.Draw(card_mask).rounded_rectangle(
                (0, 0, card_image.width - 1, card_image.height - 1), 12, fill=255)
            im.paste(card_image, (round(column), round(y)), card_mask)
            d.rounded_rectangle((column, y, column+cw-1, y+row_height), 12,
                                outline="#F9D57B" if on else c["border"], width=2 if on else 1)
            x = column + cw * (.89 if rtl else .11)
            icon(d, x, y+row_height/2, round(min(cw*.053, row_height*.28)), i,
                 "#F9D57B" if on else gold, fill)
        app._main_canvas_photo=ImageTk.PhotoImage(im,master=canvas)
        app._main_canvas_cache_key=key
    canvas.delete('all')
    canvas.create_image(0,0,anchor='nw',image=app._main_canvas_photo)
    canvas.configure(scrollregion=(0,0,w,h))
    app.main_scrollbar.place_forget()
    def label(x,y,value,size,bold=False,color=ink,anchor='center',limit=None,family='Aptos'):
        px=max(12,round(size*scale))
        ident=canvas.create_text(x,y,text=value,fill=color,anchor=anchor,font=(family,-px,'bold' if bold else 'normal'))
        if limit:
            bounds=canvas.bbox(ident)
            if bounds and bounds[2]-bounds[0]>limit:
                px=max(10,int(px*limit/(bounds[2]-bounds[0])))
                canvas.itemconfigure(ident,font=(family,-px,'bold' if bold else 'normal'))
        return canvas.bbox(ident)
    txt = strings[lang]
    heading = txt["current"] if iq_start else txt['next']
    label(mid, top+hero*.21, heading, 23, True, hero_accent, limit=photo_width*.9)
    if item:
        code,name,target=item
        remaining=max(0,math.ceil(target.timestamp()-now.timestamp()))
        if iq_start:
            remaining = max(0, int(now.timestamp()-iq_start.timestamp()))
        start=iq_start
        if not start:
            prev=prayers[[p[0] for p in prayers].index(code)-1][0]
            hh,mm=map(int,app.timings.get(prev,'00:00').split(':'))
            start=target.replace(hour=hh,minute=mm,second=0,microsecond=0)
            if start>=target:start-=timedelta(days=1)
            kind='Friday' if prev=='Dhuhr' and start.weekday()==4 else prev
            after=start+timedelta(minutes=app.iq_delay(kind))
            if after<=now and after<target:start=after
        fraction=max(0,min(1,1-remaining/max(1,target.timestamp()-start.timestamp())))
        label(mid, top+hero*.37, name, 58, True, hero_text, limit=photo_width*.88)
        label(mid, top+hero*.49, app.target_clock(target), 26, True, hero_accent)
        timer = app.format_elapsed(remaining, lang) if iq_start else f'{remaining//3600:02}:{remaining//60%60:02}:{remaining%60:02}'
        label(mid, top+hero*.65, timer,
              52, True, hero_text, limit=photo_width*.86)
        if iq_start:
            fraction = min(1, remaining / 1800)
        y = top + hero*.77
        span = photo_width*.68
        start_x = mid + span/2 if rtl else mid - span/2
        x = start_x + (-span if rtl else span)*fraction
        canvas.create_line(mid-span/2, y, mid+span/2, y, width=4, fill="#647583")
        canvas.create_line(start_x, y, x, y, width=4, fill=hero_accent)
        canvas.create_oval(x-5, y-5, x+5, y+5, fill=hero_text, outline="")
        if getattr(app, "estimated", False):
            label(mid, top+hero*.9, tr(lang, "Estimated at latitude 48.5°", "مواقيت تقديرية عند خط عرض ٤٨٫٥°", "Estimation à 48,5° de latitude", "Schätzung bei 48,5° Breite"),
                  18, True, hero_text, limit=photo_width*.92)
    else:
        label(mid, top+hero*.5, app.status.get(), 25, True, hero_text, limit=photo_width*.9)
    hijri, greg = app.display_dates()
    leading, trailing = ("e", "w") if rtl else ("w", "e")
    overview = tr(lang, "Prayer overview", "نظرة عامة", "Aperçu des prières", "Gebetsübersicht")
    label(w / 2, top * .5, overview, 28, True, ink, limit=w*.34, family="Aptos Display")
    label(outer if rtl else w-outer, top*.32, greg, 22, True, anchor=trailing, limit=w*.29)
    label(outer if rtl else w-outer, top*.68, hijri + (" هـ" if rtl and hijri != "—" else ""),
          19, False, c["muted"], trailing, w*.29)
    for i, (code, ar) in enumerate(prayers):
        y = top + stride*i
        fg = "white" if active == code else ink
        x = column + cw*(.78 if rtl else .21)
        label(x, y+row_height*.34, app.display_prayer_name(code, ar, lang), 25, True, fg, leading, cw*.42)
        iq = app.iq_clock(code, now)
        label(x, y+row_height*.69, tr(lang, "Iqamah  ", "الإقامة  ", "Iqama  ", "Iqama  ")+iq, 17, False,
              "#FFE6BB" if active == code else ("#384038" if light else "#edeae6"), leading, cw*.46)
        label(column+cw*(.05 if rtl else .95), y+row_height*.5, app.clock_label(code, lang),
              27, True, fg, trailing, cw*.32)
