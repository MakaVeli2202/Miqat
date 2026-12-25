"""Responsive Miqat home view."""
from PIL import Image, ImageDraw, ImageTk, ImageOps
from pathlib import Path
from datetime import timedelta
import math
from ui_text import tr


FOOTER_SECONDS = 12
FOOTER_PHRASES = {
    "en": (
        "Glory and praise be to Allah, glory to Allah the Magnificent",
        "Send blessings upon the Prophet",
        "Glory and praise be to Allah",
        "I seek Allah’s forgiveness and repent to Him",
        "There is no power or strength except through Allah",
        "Glory to Allah, praise to Allah, Allah is greatest",
        "There is no god but Allah",
        "Glory be to Allah, the Magnificent",
        "All praise belongs to Allah",
        "My Lord, increase me in knowledge",
        "Allah is sufficient for me",
        "My Lord, forgive me and have mercy on me",
        "I put my trust in Allah",
        "Allah is the Greatest",
    ),
    "ar": (
        "سبحان الله وبحمده، سبحان الله العظيم",
        "صلِّ على النبي ﷺ",
        "سبحان الله وبحمده",
        "أستغفر الله وأتوب إليه",
        "لا حول ولا قوة إلا بالله",
        "سبحان الله، والحمد لله، والله أكبر",
        "لا إله إلا الله",
        "سبحان الله العظيم",
        "الحمد لله",
        "ربِّ زدني علمًا",
        "حسبي الله",
        "ربِّ اغفر لي وارحمني",
        "توكلت على الله",
        "الله أكبر",
    ),
    "fr": (
        "Gloire et louange à Allah, gloire à Allah le Magnifique",
        "Prie pour que la bénédiction d’Allah soit sur le Prophète",
        "Gloire et louange à Allah",
        "Je demande pardon à Allah et me repens auprès de Lui",
        "Il n’y a de force ni de puissance qu’en Allah",
        "Gloire à Allah, louange à Allah, Allah est le plus grand",
        "Il n’y a de divinité qu’Allah",
        "Gloire à Allah le Magnifique",
        "Toute louange revient à Allah",
        "Seigneur, accrois mon savoir",
        "Allah me suffit",
        "Seigneur, pardonne-moi et fais-moi miséricorde",
        "Je place ma confiance en Allah",
        "Allah est le plus grand",
    ),
    "de": (
        "Gepriesen und gelobt sei Allah, gepriesen sei Allah, der Erhabene",
        "Bitte Allah um Segen für den Propheten",
        "Gepriesen und gelobt sei Allah",
        "Ich bitte Allah um Vergebung und wende mich Ihm reumütig zu",
        "Es gibt keine Macht und keine Kraft außer durch Allah",
        "Gepriesen sei Allah, Lob sei Allah, Allah ist am größten",
        "Es gibt keinen Gott außer Allah",
        "Gepriesen sei Allah, der Erhabene",
        "Alles Lob gebührt Allah",
        "Mein Herr, mehre mein Wissen",
        "Allah genügt mir",
        "Mein Herr, vergib mir und erbarme Dich meiner",
        "Ich vertraue auf Allah",
        "Allah ist am größten",
    ),
}


def footer_phrase(lang, timestamp):
    phrases = FOOTER_PHRASES[lang]
    return phrases[int(timestamp // FOOTER_SECONDS) % len(phrases)]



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
    top, bottom = round(h * .14), round(h * .89)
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
    # Keep the scene aligned with the current part of the day.  In
    # particular, the next event after Isha is tomorrow's Fajr, but the
    # current scene is still night/Isha until that new day begins.
    next_code = item[0] if item else None
    next_target = item[2] if item else None
    current_code = active if iq_start is not None else None
    hero_code = current_code or (next_code if next_target and next_target.date() == now.date() else 'Isha')
    light = app.theme.get() == "light"
    hero_text = c["text"] if light else "white"
    hero_accent = c["selection"] if light else "#FFE6BB"
    key=(w,h,app.theme.get(),rtl,active,hero_code)
    if getattr(app,'_main_canvas_cache_key',None)!=key:
        im=Image.new('RGB',(w,h),c['bg'])
        d=ImageDraw.Draw(im)
        asset = Path(__file__).with_name(f'hero_{hero_code.lower()}.png')
        if not asset.exists():
            asset = Path(__file__).with_name("prayer_hero.png")
        size = photo_width, hero
        photo = Image.new("RGB", size, c["panel"])
        if asset.exists():
            with Image.open(asset) as src:
                scene = ImageOps.fit(src.convert("RGB"), size, method=Image.Resampling.LANCZOS)
            # Darken the countdown region without obscuring the skyline.
            shade = Image.linear_gradient("L").resize(size).point(lambda v: 84 + abs(v - 135) * .75)
            if light:
                shade = shade.point(lambda v: v * .45)
            else:
                scene = ImageOps.colorize(scene.convert("L"), "#111111", "#B6AE9F")
            photo = Image.composite(scene, photo, shade)
        mask = Image.new("L", size)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, photo_width-1, hero-1), 18, fill=255)
        im.paste(photo, (photo_x, top), mask)
        # Use the same atmospheric artwork family as a full-card surface so
        # each prayer communicates dawn/day/sunset/night at a glance.
        scene_assets = {
            "Fajr": "hero_fajr.png", "Sunrise": "hero_fajr.png",
            "Dhuhr": "hero_dhuhr.png", "Asr": "hero_asr.png",
            "Maghrib": "hero_maghrib.png", "Isha": "hero_isha.png",
        }
        for i, (code, _) in enumerate(prayers):
            y = top + stride * i
            on = active == code
            fill = c["selection"] if on else c["panel"]
            thumb_asset = Path(__file__).with_name(scene_assets.get(code, "prayer_hero.png"))
            if thumb_asset.exists():
                with Image.open(thumb_asset) as src:
                    card_image = ImageOps.fit(src.convert("RGB"), (round(cw), round(row_height)),
                                              method=Image.Resampling.LANCZOS, centering=(.5, .45))
                # Preserve the scene while keeping text and the prayer icon
                # readable over the image.
                if not light:
                    card_image = ImageOps.colorize(card_image.convert("L"), "#111111", "#AAA59C")
                card_image = Image.blend(card_image, Image.new("RGB", card_image.size, fill),
                                         .42 if on else .70)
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
    def rule(x1,x2,y):
        if x2>x1:canvas.create_line(x1,y,x2,y,fill=c["border"])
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
    label(w / 2, top * .22, overview, 28, True, ink, limit=w*.34, family="Aptos Display")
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
              "#FFE6BB" if active == code else c["muted"], leading, cw*.46)
        label(column+cw*(.05 if rtl else .95), y+row_height*.5, app.clock_label(code, lang),
              27, True, fg, trailing, cw*.32)
    mid = w/2
    y=h*.956
    phrase = footer_phrase(lang, now.timestamp())
    box=label(mid,y,phrase,25,True,limit=w*.63)
    for x in (box[0]-28*scale,box[2]+28*scale):
        for angle in (0,math.pi/4):
            canvas.create_polygon(*[v for i in range(4) for v in (x+11*scale*math.cos(angle+i*math.pi/2),y+11*scale*math.sin(angle+i*math.pi/2))],outline=gold,width=2,fill='')
    rule(box[0]-155*scale,box[0]-50*scale,y)
    rule(box[2]+50*scale,box[2]+155*scale,y)

