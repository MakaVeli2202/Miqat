from __future__ import annotations

import ctypes
import json
from copy import deepcopy
import asyncio
import math
import os
import sys
import time
import tempfile
import threading
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from tkinter import BOTH, LEFT, RIGHT, X, Y, BooleanVar, StringVar, Tk, Toplevel, Canvas, Frame, Label, Button, Entry, Listbox, Checkbutton, messagebox
from tkinter import TclError, ttk
from zoneinfo import ZoneInfo
import adhkar
import home_view
import taskbar
import salati_windows as desktop
import glass_banner
import reminder_audio

try:
    from PIL import Image, ImageDraw, ImageTk, ImageOps
except ImportError:  # pragma: no cover - the bundled EXE includes Pillow
    Image = None
    ImageDraw = None
    ImageTk = None
    ImageOps = None

try:
    import winsound
except ImportError:  # pragma: no cover - Windows is the target platform
    winsound = None

try:
    from winrt.windows.devices.geolocation import Geolocator
except ImportError:  # pragma: no cover - optional on non-Windows environments
    Geolocator = None


APP_DIR = Path.home() / "AppData" / "Local" / "PrayerDesk"
SETTINGS_FILE = APP_DIR / "settings.json"
API_ROOT = "https://api.aladhan.com/v1/timingsByCity"
# Keep one stable calculation profile. Location and prayer offsets are the
# user-facing controls; switching algorithms made the desktop result drift
# from the phone without explaining why.
CALCULATION_METHOD = "Muslim World League"
CALCULATION_METHOD_ID = 3
# Aladhan exposes these established calculation profiles.  Keep the user
# choice as a readable key in settings and translate it to the API id only at
# request time.
CALCULATION_METHODS = {
    "Muslim World League": 3,
    "Umm al-Qura University, Makkah": 4,
    "University of Islamic Sciences, Karachi": 1,
    "Islamic Society of North America": 2,
    "Egyptian General Authority of Survey": 5,
    "Institute of Geophysics, University of Tehran": 7,
    "Gulf Region": 8,
    "Kuwait": 9,
    "Qatar": 10,
    "Singapore": 11,
    "Diyanet, Turkey": 13,
}
SPACE = {"xs": 4, "sm": 8, "md": 12, "lg": 16, "xl": 24, "xxl": 32}
PAGE_MAX_WIDTH = 1080
CONTROL_PAD_Y = 9

import zipfile,unicodedata
from functools import lru_cache

def read_places(key):
    with zipfile.ZipFile(Path(__file__).with_name("places.zip")) as archive:
        return json.loads(archive.read(key))

REVIEW = read_places("review")
COUNTRY_OPTIONS = {ar: {"api": en, "code": code} for code, ar, en in read_places("index")}
COUNTRY_BY_API = {v["api"]: k for k,v in COUNTRY_OPTIONS.items()}

def normalized(name):
    return "".join(ch for ch in unicodedata.normalize("NFKD", name.casefold()) if ch.isalnum()).replace("ى","ي").replace("ة","ه")

@lru_cache(maxsize=5)
def directory(code):
    rows = read_places(code) if code else {}
    cities = {ar: en for en,(ar,point) in rows.items()}
    return cities, rows, [(normalized(ar), normalized(en),ar,en) for ar,en in cities.items()]

def matches(entries, query, arabic):
    q = normalized(query)
    return [a if arabic else e for x,y,a,e in entries if q in x or q in y]


LANGUAGES = {"en": "English", "ar": "العربية", "fr": "Français", "de": "Deutsch"}
LEAD_OPTIONS = (5, 10, 15, 20, 30)
THEME_NAMES = {lang: ({"blue": "أزرق", "dark": "ليلي", "light": "نهاري", "violet": "بنفسجي"} if lang == "ar" else
                      {"blue": "Blue", "dark": "Midnight", "light": "Light", "violet": "Violet"}) for lang in LANGUAGES}

PRAYERS = [
    ("Fajr", "الفجر"),
    ("Dhuhr", "الظهر"),
    ("Asr", "العصر"),
    ("Maghrib", "المغرب"),
    ("Isha", "العشاء"),
]
DISPLAY_PRAYERS = [PRAYERS[0], ("Sunrise", "Sunrise"), *PRAYERS[1:]]
IQ_PRAYERS = PRAYERS + [("Friday","الجمعة")]
IQ_AUTO = dict(Fajr=25,Dhuhr=20,Asr=20,Maghrib=10,Isha=20)
IQ_VALUES = (0, *range(5, 61))
PRAYER_OFFSET_LIMIT = 180
FRIDAY_FIRST_ADHAN_MINUTES = 30
HIJRI_MONTHS_AR = [
    "محرّم", "صفر", "ربيع الأول", "ربيع الآخر", "جمادى الأولى", "جمادى الآخرة",
    "رجب", "شعبان", "رمضان", "شوّال", "ذو القعدة", "ذو الحجة",
]
GREGORIAN_MONTHS_AR = [
    "يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو",
    "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر",
]
GREGORIAN_MONTHS_EN = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]
HIJRI_MONTHS_EN = [
    "Muharram", "Safar", "Rabi' al-Awwal", "Rabi' al-Thani", "Jumada al-Ula", "Jumada al-Thani",
    "Rajab", "Sha'ban", "Ramadan", "Shawwal", "Dhu al-Qi'dah", "Dhu al-Hijjah",
]

TEXT = {
    "ar": {
        "title": "ميقات",
        "subtitle": "تنبيهات هادئة فوق اللعبة قبل الصلاة وعند دخول وقتها",
        "location": "الموقع",
        "city": "المدينة",
        "country": "الدولة",
        "city_hint": "المدينة · اكتب للبحث",
        "country_hint": "الدولة · اكتب للبحث",
        "method": "طريقة الحساب",
        "language": "اللغة",
        "theme": "المظهر",
        "save_refresh": "حفظ وتحديث",
        "next": "الصلاة القادمة",
        "schedule": "مواقيت اليوم",
        "settings": "التفضيلات",
        "settings_location_section": "اكتب للبحث ثم افتح القائمة ▾",
        "settings_notifications_section": "المظهر والتنبيهات",
        "home": "نظرة عامة",
        "today": "تاريخ اليوم",
        "hijri": "هجري",
        "gregorian": "ميلادي",
        "lead": "مدة التذكير قبل الصلاة",
        "reminder_enabled": "التذكير قبل الصلاة", "adhan_enabled": "عند دخول وقت الصلاة",
        "at_sound": "صوت الأذان / صوت الإشعار", "prayer_sound": "تشغيل أصوات تنبيهات الصلاة",
        "enabled": "تنبيهات الصلاة مفعّلة",
        "dhikr_title": "التذكير بالأذكار",
        "dhikr_enabled": "تفعيل التذكير التلقائي",
        "dhikr_sound": "صوت خفيف مع الذكر",
        "dhikr_interval": "التكرار بالدقائق · اختر أو اكتب مدة مخصصة",
        "dhikr_duration": "مدة ظهور التذكير",
        "dhikr_preview": "تجربة تذكير الأذكار",
        "dhikr_saved": "اضغط حفظ وتحديث لاعتماد التغييرات",
        "dhikr_invalid": "أدخل عددًا صحيحًا من 1 إلى 1440 دقيقة",
        "dhikr_wait": "جرّب بعد انتهاء تنبيه الصلاة",
        "test_soon": "تجربة تنبيه قبل الصلاة",
        "sounds": ("نغمة إشعار", "أذان قصير", "صامت"),
        "volume": "مستوى صوت الأذان",
        "stop_audio": "إيقاف الأذان",
        "test_now": "تجربة تنبيه دخول الوقت",
        "loading": "جارٍ تحديث المواقيت…",
        "ready": "جاهز",
        "error": "تعذر جلب المواقيت",
        "no_data": "أدخل المدينة والدولة ثم اضغط حفظ وتحديث.",
        "remaining": "متبقي",
        "at": "الوقت",
        "soon_title": "اقترب وقت الصلاة",
        "now_title": "تنبيه الصلاة",
        "api_note": "المواقيت تقديرية حسب طريقة الحساب المختارة؛ يمكنك تعديلها من الإعدادات.",
    },
    "en": {
        "title": "Miqat",
        "subtitle": "Quiet reminders above your game before and at prayer time",
        "location": "Location",
        "city": "City",
        "country": "Country",
        "city_hint": "City · type to search",
        "country_hint": "Country · type to search",
        "method": "Calculation method",
        "language": "Language",
        "theme": "Appearance",
        "save_refresh": "Save & refresh",
        "next": "Next prayer",
        "current": "Current prayer",
        "schedule": "Today's schedule",
        "settings": "Preferences",
        "settings_location_section": "Search manually or request Windows location access ▾",
        "settings_notifications_section": "Appearance & reminders",
        "home": "Overview",
        "today": "Today's date",
        "hijri": "Hijri",
        "gregorian": "Gregorian",
        "lead": "Reminder lead time",
        "reminder_enabled": "Reminder before prayer", "adhan_enabled": "At prayer time",
        "at_sound": "Adhan sound / notification sound", "prayer_sound": "Play prayer alert sounds",
        "enabled": "Prayer notifications enabled",
        "dhikr_title": "Dhikr reminders",
        "dhikr_enabled": "Enable automatic reminders",
        "dhikr_sound": "Soft chime",
        "dhikr_interval": "Interval in minutes · choose or type a value",
        "dhikr_duration": "Display duration",
        "dhikr_preview": "Preview dhikr reminder",
        "dhikr_saved": "Press Save & refresh to apply changes",
        "dhikr_invalid": "Enter a whole number from 1 to 1440 minutes",
        "dhikr_wait": "Try again after the prayer alert ends",
        "test_soon": "Test upcoming reminder",
        "sounds": ("Notification chime", "Short adhan", "Muted"),
        "volume": "Adhan volume",
        "stop_audio": "Stop adhan",
        "test_now": "Test prayer-time reminder",
        "loading": "Updating prayer times…",
        "ready": "Ready",
        "error": "Could not fetch prayer times",
        "no_data": "Enter a city and country, then press Save & refresh.",
        "remaining": "Time left",
        "at": "Time",
        "soon_title": "Prayer time is approaching",
        "now_title": "Prayer alert",
        "api_note": "Source: Aladhan API · Muslim World League (method 3). Prayer adjustments are currently 00:00.",
    },
}

# Keep the translation catalog extensible. The full Arabic/English UI is retained;
# French and German start with translated navigation and settings essentials and
# safely fall back to English for advanced legacy controls.
TEXT["fr"] = {**TEXT["en"], "title": "Miqat", "subtitle": "Rappels discrets avant et pendant la prière", "home": "Aperçu",
               "location": "Emplacement", "city": "Ville", "country": "Pays",
               "city_hint": "Ville · saisir pour rechercher", "country_hint": "Pays · saisir pour rechercher", "method": "Méthode de calcul",
               "language": "Langue", "theme": "Apparence", "save_refresh": "Enregistrer et actualiser",
               "next": "Prochaine prière", "schedule": "Programme du jour", "settings": "Paramètres",
               "home": "Aujourd’hui", "lead": "Délai du rappel",
               "reminder_enabled": "Rappel avant la prière", "adhan_enabled": "À l’heure de la prière",
               "at_sound": "Adhan / son de notification", "prayer_sound": "Activer les sons de prière",
                "enabled": "Notifications activées",
               "ready": "Prêt", "loading": "Mise à jour des horaires…", "error": "Impossible de récupérer les horaires",
               "no_data": "Saisissez une ville et un pays, puis enregistrez.", "api_note": "Les horaires dépendent de la méthode choisie et peuvent être ajustés.",
               "test_soon": "Tester le rappel à venir", "test_now": "Tester le rappel de prière"}
TEXT["de"] = {**TEXT["en"], "title": "Miqat", "subtitle": "Ruhige Erinnerungen vor und zur Gebetszeit", "home": "Übersicht",
               "location": "Standort", "city": "Stadt", "country": "Land",
               "city_hint": "Stadt · zum Suchen tippen", "country_hint": "Land · zum Suchen tippen", "method": "Berechnungsmethode",
               "language": "Sprache", "theme": "Darstellung", "save_refresh": "Speichern und aktualisieren",
               "next": "Nächstes Gebet", "schedule": "Heutiger Zeitplan", "settings": "Einstellungen",
               "home": "Heute", "lead": "Vorlaufzeit",
               "reminder_enabled": "Erinnerung vor dem Gebet", "adhan_enabled": "Zur Gebetszeit",
               "at_sound": "Adhan / Benachrichtigungston", "prayer_sound": "Gebetstöne abspielen",
                "enabled": "Gebetsbenachrichtigungen aktiviert",
               "ready": "Bereit", "loading": "Gebetszeiten werden aktualisiert…", "error": "Gebetszeiten konnten nicht geladen werden",
               "no_data": "Stadt und Land eingeben und speichern.", "api_note": "Die Zeiten hängen von der gewählten Berechnungsmethode ab und können angepasst werden.",
               "test_soon": "Nächste Erinnerung testen", "test_now": "Gebetserinnerung testen"}

SECTIONS = {
    "reminders": ("prayers", "iqama", "adhkar"),
    "desktop": ("taskbar", "background"),
    "settings": ("location", "offsets", "appearance", "updates"),
}
# English, Arabic, French, German
NAV_LABELS = {
    "reminders": ("Reminders", "التنبيهات", "Rappels", "Erinnerungen"),
    "desktop": ("Desktop", "سطح المكتب", "Bureau", "Desktop"),
    "location": ("Location", "الموقع", "Lieu", "Standort"),
    "offsets": ("Prayer times", "أوقات الصلاة", "Horaires", "Gebetszeiten"),
    "appearance": ("Appearance", "المظهر", "Apparence", "Darstellung"),
    "updates": ("Updates", "التحديثات", "Mises à jour", "Updates"),
    "prayers": ("Prayer alerts", "تنبيهات الصلاة", "Prières", "Gebete"),
    "iqama": ("Iqamah", "الإقامة", "Iqama", "Iqama"),
    "adhkar": ("Dhikr", "الأذكار", "Dhikr", "Dhikr"),
    "taskbar": ("Taskbar", "شريط المهام", "Barre des tâches", "Taskleiste"),
    "background": ("Startup & background", "التشغيل والخلفية", "Démarrage", "Autostart"),
}
PAGE_SUBTITLES = {
    "settings": ("Set your location, calculation profile, and prayer time settings for Miqat.",
                 "اضبط موقعك وطريقة الحساب وأوقات الصلاة في ميقات.",
                 "Réglez votre position, la méthode de calcul et les horaires de prière.",
                 "Stelle Standort, Berechnungsprofil und Gebetszeiten für Miqat ein."),
    "reminders": ("Set prayer alerts, adhan sounds, iqamah and dhikr reminders.",
                  "اضبط تنبيهات الصلاة والأذان والإقامة والأذكار.",
                  "Réglez les alertes, l’adhan et les rappels d’iqama et de dhikr.",
                  "Passe Gebetshinweise, Adhan, Iqama und Dhikr an."),
    "desktop": ("Manage the taskbar countdown, startup and background behavior.",
                "اضبط عداد شريط المهام والتشغيل في الخلفية مع ويندوز.",
                "Gérez le compte à rebours, le démarrage et le mode arrière-plan.",
                "Verwalte Taskleiste, Autostart und Hintergrundbetrieb."),
}
NAV_ICONS = {"home": "⌂", "offsets": "◷", "reminders": "◔", "desktop": "▣", "settings": "⚙"}

THEMES = {
    "blue": {
        "rail": "#142638", "page": "#102235", "card": "#1B3348", "row": "#203E54",
        "row_border": "#3B5A6D", "footer": "#132638",
        "bg": "#0D1D2D", "panel": "#172D42", "panel2": "#1D374B",
        "field": "#13283B", "border": "#3A586A", "text": "#F1F1EC",
        "muted": "#B2C0C5", "accent": "#A8C6BE", "on_accent": "#172A32",
        "accent2": "#E4C99A", "selection": "#3C5D5C", "highlight": "#314B56",
        "warning": "#D8B66F", "danger": "#D58B8B",
    },
    "dark": {
        "rail": "#0B111A", "page": "#111A27", "card": "#182638", "row": "#1D3045",
        "row_border": "#2D4860", "footer": "#0D1622",
        "bg": "#0C1420", "panel": "#152437", "panel2": "#1A2C40",
        "field": "#101D2D", "border": "#304A63", "text": "#F1F4F7",
        "muted": "#AAB8C6", "accent": "#9AB7C9", "on_accent": "#102031",
        "accent2": "#D8BA82", "selection": "#29455C", "highlight": "#263D54",
        "warning": "#D8BA82", "danger": "#D98F91",
    },
    "light": {
        "bg": "#F2F5F1", "panel": "#FFFFFF", "panel2": "#E7EFEA",
        "field": "#FAFBFC", "border": "#D3D9E1", "text": "#1E2936",
        "muted": "#526560", "accent": "#12665C", "on_accent": "#FFFFFF",
        "accent2": "#815B23", "selection": "#175D57", "highlight": "#E9EFF5",
        "warning": "#8A6A31", "danger": "#A85F5F",
    },
    "violet": {
        "bg": "#17151D", "panel": "#211F2A", "panel2": "#2B2936",
        "field": "#1D1B25", "border": "#494655", "text": "#EAE7EF",
        "muted": "#AAA5B5", "accent": "#A89CBF", "on_accent": "#1D1B25",
        "accent2": "#D0B879", "selection": "#474252", "highlight": "#3A3644",
        "warning": "#D8B66F", "danger": "#D58B8B",
    },
}


def polar_day(day, latitude):
    # Solar declination estimate at noon, including the standard horizon correction.
    angle = 2 * math.pi * (day.timetuple().tm_yday - 1) / 365.2422
    dec = (0.006918 - 0.399912*math.cos(angle) + 0.070257*math.sin(angle)
           - 0.006758*math.cos(2*angle) + 0.000907*math.sin(2*angle)
           - 0.002697*math.cos(3*angle) + 0.00148*math.sin(3*angle))
    lat = math.radians(latitude)
    horizon = math.sin(math.radians(-0.833))
    return abs(horizon - math.sin(lat)*math.sin(dec)) >= math.cos(lat)*math.cos(dec)


def validated_times(data, day):
    if data["date"]["gregorian"]["date"] != day.strftime("%d-%m-%Y"):
        raise ValueError("Unexpected local date")
    values = {key: data["timings"][key].split(" ")[0] for key, _ in PRAYERS}
    if data["timings"].get("Sunrise"):
        values["Sunrise"] = data["timings"]["Sunrise"].split(" ")[0]
    clocks = [datetime.strptime(values[key], "%H:%M") for key, _ in PRAYERS]
    minutes = [v.hour * 60 + v.minute for v in clocks]
    if len(set(minutes)) != 5 or sum((b-a)%1440 for a,b in zip(minutes,minutes[1:])) >= 1440:
        raise ValueError("Invalid prayer sequence")
    return values


def fetch_day(endpoint, params, day):
    lat = params.get("latitude", 0)
    high = abs(lat) >= 60
    for estimate in ([True] if high and polar_day(day, lat) else [False, True] if high else [False]):
        query = dict(params)
        if estimate:
            query["latitude"] = math.copysign(48.5, lat)
        url = f"{endpoint}/{day:%d-%m-%Y}?{urllib.parse.urlencode(query)}"
        with urllib.request.urlopen(url, timeout=12) as response:
            data = json.load(response)["data"]
        try:
            values = validated_times(data, day)
            if high and not estimate:
                sunrise, sunset = (datetime.strptime(data["timings"][k].split()[0], "%H:%M") for k in ("Sunrise","Sunset"))
                span = (sunset-sunrise).seconds // 60
                if min(span, 1440-span) < 5:
                    raise ValueError("Unresolved solar events")
            return data, values, estimate
        except (ValueError, KeyError, IndexError, AttributeError):
            if not high or estimate:
                raise


def load_settings() -> dict:
    defaults = {
        "city": "Riyadh",
        "country": "Saudi Arabia",
        "method": CALCULATION_METHOD,
        "language": "en",
        "theme": "dark",
        "ui_scale": "auto",
        "lead_minutes": 5,
        "keep_running": True,
        "auto_updates": True,
        "counter": True, "remaining": True, "hide_full": True,
        "reminder_enabled": True,
        "adhan_enabled": True,
        "enabled": True,
        "iq_auto": True,
        "iq_enabled": True,
        "iq_minutes": dict(Fajr=20,Dhuhr=15,Asr=15,Maghrib=10,Isha=15,Friday=0),
        "prayer_offsets": dict(Fajr=0,Dhuhr=0,Asr=0,Maghrib=0,Isha=0,Sunrise=0),
        "prayer_sound": True,
        "at_sound": "notes",
        "adhan_volume": 30,
        "prayer_seconds": 6,
        "adhkar_enabled": False,
        "adhkar_sound": False,
        "adhkar_minutes": 30,
        "adhkar_seconds": 8,
    }
    try:
        saved = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        settings = {**defaults, **saved}
        settings["iq_minutes"] = {**defaults["iq_minutes"], **(saved.get("iq_minutes") or {})}
        settings["prayer_offsets"] = {**defaults["prayer_offsets"], **(saved.get("prayer_offsets") or {})}
        for code in settings["prayer_offsets"]:
            try:
                settings["prayer_offsets"][code] = max(-PRAYER_OFFSET_LIMIT, min(PRAYER_OFFSET_LIMIT, int(settings["prayer_offsets"][code])))
            except (TypeError, ValueError):
                settings["prayer_offsets"][code] = 0
        return settings
    except (OSError, ValueError):
        return defaults


def save_settings(settings: dict) -> None:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    temp = SETTINGS_FILE.with_suffix(".tmp")
    try:
        temp.write_text(json.dumps(settings, ensure_ascii=False, indent=2), encoding="utf-8")
        temp.replace(SETTINGS_FILE)
    finally:
        temp.unlink(missing_ok=True)


def format_clock(value: str, lang: str) -> str:
    try:
        clock = datetime.strptime(value, "%H:%M")
    except ValueError:
        return value
    suffix = ("ص", "م") if lang == "ar" else ("AM", "PM")
    return f"{clock.hour % 12 or 12}:{clock.minute:02d} {suffix[clock.hour >= 12]}"


def minute_text(minutes: int, lang: str) -> str:
    if lang == "en":
        return f"{minutes} minute" if minutes == 1 else f"{minutes} minutes"
    if minutes == 1:
        return "دقيقة"
    if minutes == 2:
        return "دقيقتان"
    return f"{minutes} دقائق" if 3 <= minutes <= 10 else f"{minutes} دقيقة"


def calendar_text(date_info: dict, months: list[str]) -> str:
    month = int(date_info.get("month", {}).get("number") or 0)
    if not 1 <= month <= 12 or not date_info.get("day") or not date_info.get("year"):
        return ""
    return f"{date_info['day']} {months[month - 1]} {date_info['year']}"


class RoundedPanel(Canvas):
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


class SearchField(RoundedPanel):
    """Editable location with an overlay list and a Combobox-compatible API."""

    def __init__(self, parent, *, variable, colors, font, on_filter):
        super().__init__(parent, parent.fill, colors["field"], "#6A879D", height=46)
        self.pack_propagate(False)
        self.variable = variable
        self.colors = colors
        self._values = []
        self._on_filter = on_filter
        self.entry = Entry(self, textvariable=variable, bg=self.fill, fg=colors["text"],
                           insertbackground=colors["accent"], relief="flat", bd=0,
                           highlightthickness=0, width=1, font=font)
        self.search_button = Canvas(self, width=20, height=20, bg=self.fill, cursor="hand2",
                                    bd=0, highlightthickness=0)
        self.search_button.create_oval(2, 2, 13, 13, outline=colors["accent"], width=2)
        self.search_button.create_line(12, 12, 18, 18, fill=colors["accent"], width=2)
        self.search_button.pack(side=LEFT, padx=(14, 10))
        self.search_button.bind("<Button-1>", self.toggle_suggestions)
        self.entry.pack(fill=BOTH, expand=True, padx=(0, 14), pady=4)
        self.placeholder = Label(self.entry, bg=self.fill, fg=colors["muted"], font=font, bd=0)
        self.placeholder.bind("<Button-1>", lambda _: self.focus_set())
        self.variable_trace = variable.trace_add("write", self._placeholder)
        # A child of the 46px field would be clipped at its lower edge.
        self.listbox = Listbox(self.winfo_toplevel(), bg=colors["panel"], fg=colors["text"],
                               selectbackground=colors["selection"], selectforeground="white",
                               relief="flat", bd=0, highlightthickness=1, exportselection=False,
                               highlightbackground=colors["accent"], highlightcolor=colors["accent"],
                               font=font, activestyle="none")
        self.entry.bind("<KeyRelease>", self._typed)
        self.entry.bind("<Down>", self._down)
        self.entry.bind("<Return>", self._choose_first)
        self.entry.bind("<FocusIn>", self._focus)
        self.listbox.bind("<ButtonRelease-1>", self._choose)
        self.listbox.bind("<Return>", self._choose)
        for widget in (self.entry, self.listbox):
            widget.bind("<Escape>", self.dismiss)
            widget.bind("<FocusOut>", lambda _: self.after_idle(self._focus))
        self.bind("<Unmap>", self.dismiss)

    def destroy(self):
        self.variable.trace_remove("write", self.variable_trace)
        self.listbox.destroy()
        super().destroy()

    def _placeholder(self, *_):
        if self.variable.get() or self.focus_get() == self.entry:
            self.placeholder.place_forget()
        else:
            self.placeholder.place(relwidth=1, relheight=1)

    def _focus(self, _event=None):
        self._placeholder()
        focused = self.focus_get() in (self.entry, self.listbox)
        self.paint(self.fill, self.colors["accent"] if focused else "#6A879D")
        if not focused:
            self.dismiss()

    def dismiss(self, _event=None):
        self.listbox.place_forget()
        if self.focus_get() == self.listbox:
            self.entry.focus_set()
        return "break"

    def _typed(self, event):
        if event.keysym not in ("Return", "Escape", "Down", "Tab", "Up"):
            self._show_suggestions()

    def _show_suggestions(self):
        self._on_filter()
        if not self._values:
            self.dismiss()
            return
        box = self.listbox
        box.delete(0, "end")
        box.insert("end", *self._values[:8])
        box.configure(height=min(8, len(self._values)))
        root = self.winfo_toplevel()
        below = root.winfo_rooty() + root.winfo_height() - self.winfo_rooty() - self.winfo_height()
        above = below < box.winfo_reqheight() + 2
        box.place(in_=self, rely=0 if above else 1, relwidth=1,
                  anchor="sw" if above else "nw", y=-2 if above else 2)
        box.lift()

    def toggle_suggestions(self, _event=None):
        if self.listbox.winfo_ismapped():
            self.dismiss()
        else:
            self.entry.focus_set()
            self._show_suggestions()

    def _down(self, _event):
        self._show_suggestions()
        if self._values:
            self.listbox.focus_set()
            self.listbox.selection_set(0)
            self.listbox.activate(0)
        return "break"

    def _choose_first(self, _event=None):
        if self.listbox.winfo_ismapped() and self._values:
            self.variable.set(self._values[0])
        self.dismiss()
        self.event_generate("<<ComboboxSelected>>")
        return "break"

    def _choose(self, _event=None):
        selection = self.listbox.curselection()
        if selection:
            self.variable.set(self.listbox.get(selection[0]))
            self.dismiss()
            self.event_generate("<<ComboboxSelected>>")
        return "break"

    def configure(self, cnf=None, **kwargs):
        cnf = dict(cnf or {})
        values = cnf.pop("values", kwargs.pop("values", None))
        if values is not None:
            self._values = list(values)
        if "justify" in kwargs:
            side = kwargs.pop("justify")
            self.entry.configure(justify=side)
            self.placeholder.configure(anchor="e" if side == RIGHT else "w")
            self.search_button.pack_configure(side=side, padx=(10, 14) if side == RIGHT else (14, 10))
            self.entry.pack_configure(padx=(14, 0) if side == RIGHT else (0, 14))
        if "state" in kwargs:
            self.entry.configure(state=kwargs.pop("state"))
        if kwargs.get("postcommand"):
            kwargs.pop("postcommand")
        return super().configure(cnf, **kwargs)

    config = configure

    def __getitem__(self, key):
        if key == "values":
            return tuple(self._values)
        return super().__getitem__(key)

    def get(self):
        return self.variable.get()

    def set(self, value):
        self.variable.set(value)

    def current(self, index=None):
        """Combobox-compatible selection helper retained for keyboard/tests."""
        if index is None:
            try:
                return self._values.index(self.variable.get())
            except ValueError:
                return -1
        if 0 <= index < len(self._values):
            self.variable.set(self._values[index])
        return index

    def focus_set(self):
        self.entry.focus_set()


class PrayerDesk:
    def __init__(self, root: Tk, *, start_hidden=False):
        self.root = root
        if start_hidden:
            root.withdraw()
        self._size_window()
        self._window_maximized = False
        self._window_drag = None
        root.overrideredirect(True)
        with Image.open(Path(__file__).with_name("Miqat-mark.png")) as mark:
            self.mark = ImageTk.PhotoImage(mark.resize((52, 52), Image.Resampling.LANCZOS), master=root)
        brand_asset = Path(__file__).with_name("Miqat-brand-mark.png")
        if brand_asset.exists():
            with Image.open(brand_asset) as brand:
                fitted = ImageOps.contain(brand.convert("RGBA"), (52, 52), Image.Resampling.LANCZOS)
                canvas = Image.new("RGBA", (52, 52), (0, 0, 0, 0))
                canvas.alpha_composite(fitted, ((52 - fitted.width) // 2, (52 - fitted.height) // 2))
                self.brand_mark = ImageTk.PhotoImage(canvas, master=root)
        else:
            self.brand_mark = self.mark
        root.iconphoto(False, self.mark)
        self.root.protocol("WM_DELETE_WINDOW", self.close)

        self.settings = load_settings()
        self.closing = False
        self.tomorrow = None
        self.flags = {k:BooleanVar(value=self.settings[k]) for k in ("counter","remaining","hide_full")}
        self.auto_updates = BooleanVar(value=self.settings["auto_updates"])
        self.keep_running = BooleanVar(value=self.settings["keep_running"])
        self.autostart = BooleanVar()
        self.load_startup_state()
        self.previous_times = None
        self.iq_auto = BooleanVar(value=self.settings["iq_auto"])
        self.iq_enabled = BooleanVar(value=self.settings["iq_enabled"])
        self.timings: dict[str, str] = {}
        self.base_timings: dict[str, str] = {}
        self.timezone = datetime.now().astimezone().tzinfo
        self.last_alerts: set[str] = set()
        self.loading = False

        self.city = StringVar(value=self.settings["city"])
        self.country = StringVar(value=self.settings["country"])
        saved_method = self.settings.get("method", CALCULATION_METHOD)
        self.settings["method"] = saved_method if saved_method in CALCULATION_METHODS else CALCULATION_METHOD
        self.language = StringVar(value=self.settings["language"] if self.settings["language"] in LANGUAGES else "en")
        selected_theme = self.settings.get("theme", "dark")
        # Move the previous bright blue default to the new professional dark
        # palette on upgrade; explicit dark/light/violet choices are preserved.
        if selected_theme == "blue":
            selected_theme = "dark"
            self.settings["theme"] = selected_theme
        self.theme = StringVar(value=selected_theme if selected_theme in THEMES else "dark")
        self.ui_scale = self.settings.get("ui_scale", "auto")
        self._apply_ui_scale()
        self.lead_minutes = int(self.settings["lead_minutes"])
        self.reminder_enabled = BooleanVar(value=self.settings["reminder_enabled"])
        self.adhan_enabled = BooleanVar(value=self.settings["adhan_enabled"])
        self.enabled = BooleanVar(value=self.settings["enabled"])
        self.settings.pop("banner_style", None)
        self.prayer_sound = BooleanVar(value=self.settings["prayer_sound"])
        self.adhan_job = None
        self.audio_folder = tempfile.TemporaryDirectory(prefix="PrayerDesk-", ignore_cleanup_errors=True)
        self.fetch_date = self.now_for_location().date()
        self.retry_at = None
        self.dhikr_enabled = BooleanVar(value=self.settings["adhkar_enabled"])
        self.dhikr_sound = BooleanVar(value=self.settings["adhkar_sound"])
        self.dhikr_interval = StringVar(value=str(self.settings["adhkar_minutes"]))
        self.dhikr_schedule = adhkar.Schedule(self.settings)
        self.active_banner = None
        self.banner_kind = None
        self.status_key = "loading"
        self.status = StringVar(value="")
        self.next_name = StringVar(value="—")
        self.next_time = StringVar(value="—")
        self.next_countdown = StringVar(value="—")
        self.date_info = {}

        self.colors = dict(THEMES[self.theme.get()])
        self.ui_icons = self._load_ui_icons()
        self._main_canvas_cache_key = None
        self._build_ui()
        self.settings["method"] = self.method_key()
        self.committed = deepcopy(self.settings)
        self.apply_language()
        self.fetch_today()
        self.root.after(1000, self.tick)

    def _font(self, size: int, bold: bool = False):
        # Segoe UI Variable is the native Windows UI family and falls back
        # gracefully on older Windows installations.
        return ("Segoe UI Variable", size, "bold" if bold else "normal")

    def _apply_ui_scale(self):
        value = self.ui_scale if self.ui_scale in {"auto", "0.9", "1", "1.15", "1.3"} else "auto"
        if value == "auto":
            factor = min(1.2, max(1.05, self.root.winfo_screenwidth() / 1500))
        else:
            factor = float(value)
        self.root.tk.call("tk", "scaling", factor)

    def _size_window(self):
        """Keep the restored window, including native chrome, inside the work area."""
        root = self.root
        user = taskbar.user
        info = taskbar.Monitor()
        info.size = ctypes.sizeof(info)
        if user.GetMonitorInfoW(user.MonitorFromWindow(root.winfo_id(), 2), ctypes.byref(info)):
            x, y, right, bottom = taskbar.rect(info.work)
        else:
            x, y, right, bottom = 0, 0, root.winfo_screenwidth(), root.winfo_screenheight()
        width, height = right - x, bottom - y
        # SM_CXSIZEFRAME, SM_CXPADDEDBORDER and SM_CYCAPTION.
        frame = user.GetSystemMetrics(32) + user.GetSystemMetrics(92)
        chrome = 2 * frame + user.GetSystemMetrics(4)
        w = min(1500, round(width * .96) - 2 * frame)
        h = min(900, round(height * .94))
        root.minsize(min(640, w), min(480, h))
        root.geometry(f"{w}x{h}+{x + (width-w)//2 - frame}+{y + (height-h-chrome)//2}")

    def _build_window_bar(self):
        """Build the branded title/control bar used by the desktop window."""
        c = self.colors
        rail = c.get("rail", c["panel"])
        self.window_bar = Frame(self.root, bg=rail, height=42)
        self.window_bar.pack(side="top", fill=X)
        self.window_bar.pack_propagate(False)
        controls = Frame(self.window_bar, bg=rail)
        controls.pack(side="right", fill=Y)
        for text, command, width, color in (
            ("—", self.root.iconify, 42, c["muted"]),
            ("□", self._toggle_maximize, 42, c["muted"]),
            ("×", self.close, 48, c["accent2"]),
        ):
            button = Button(controls, text=text, command=command, width=width // 8,
                            bg=rail, fg=color, activebackground=c["selection"],
                            activeforeground=c["text"], relief="flat", bd=0,
                            highlightthickness=0, font=self._ui_font(15), cursor="hand2")
            button.pack(side=LEFT, fill=Y)
        self.window_bar.bind("<ButtonPress-1>", self._start_window_drag)
        self.window_bar.bind("<B1-Motion>", self._drag_window)
        self.root.bind("<Configure>", lambda _event: self._round_window(), add="+")
        self.root.after_idle(self._round_window)

    def _round_window(self):
        """Apply Windows-level rounded clipping to the borderless shell."""
        try:
            hwnd = self.root.winfo_id()
            width, height = self.root.winfo_width(), self.root.winfo_height()
            if width > 1 and height > 1:
                region = ctypes.windll.gdi32.CreateRoundRectRgn(0, 0, width + 1, height + 1, 24, 24)
                ctypes.windll.user32.SetWindowRgn(hwnd, region, True)
        except (AttributeError, OSError):
            pass

    def _start_window_drag(self, event):
        self._window_drag = (event.x_root - self.root.winfo_x(), event.y_root - self.root.winfo_y())

    def _drag_window(self, event):
        if self._window_drag and not self._window_maximized:
            dx, dy = self._window_drag
            self.root.geometry(f"+{event.x_root - dx}+{event.y_root - dy}")

    def _toggle_maximize(self):
        if self._window_maximized:
            self.root.geometry(self._window_restore_geometry)
            self._window_maximized = False
            return
        self._window_restore_geometry = self.root.geometry()
        self.root.geometry(f"{self.root.winfo_screenwidth()}x{self.root.winfo_screenheight()}+0+0")
        self._window_maximized = True

    def _ui_font(self, pixels, bold=False):
        # Tk negative sizes are pixels, as in the HTML reference. Honor explicit zoom.
        scale = float(self.ui_scale) if self.ui_scale in {"0.9", "1", "1.15", "1.3"} else 1
        return self._font(-round(pixels * scale), bold)

    def _load_ui_icons(self):
        """Load the generated atlas as crisp, consistently-sized Tk icons."""
        if Image is None or ImageTk is None:
            return {}
        asset = Path(__file__).with_name("Miqat-ui-icons.png")
        if not asset.exists():
            return {}
        names = ("home", "offsets", "reminders", "desktop", "settings",
                 "location", "calculation", "appearance", "prayers", "updates")
        with Image.open(asset) as source:
            atlas = source.convert("RGBA")
            width, height = atlas.size
            icons = {}
            for index, name in enumerate(names):
                col, row = index % 5, index // 5
                left, right = round(col * width / 5), round((col + 1) * width / 5)
                top, bottom = round(row * height / 2), round((row + 1) * height / 2)
                cell = atlas.crop((left, top, right, bottom))
                bbox = cell.getbbox()
                if bbox:
                    cell = cell.crop(bbox)
                fitted = ImageOps.contain(cell, (36, 36), Image.Resampling.LANCZOS)
                icon = Image.new("RGBA", (40, 40), (0, 0, 0, 0))
                icon.alpha_composite(fitted, ((40 - fitted.width) // 2, (40 - fitted.height) // 2))
                icons[name] = ImageTk.PhotoImage(icon, master=self.root)
            return icons

    def display_dates(self) -> tuple[str, str]:
        ar = self.language.get() == "ar"
        months = GREGORIAN_MONTHS_AR if ar else GREGORIAN_MONTHS_EN
        gregorian = calendar_text(self.date_info.get("gregorian") or {}, months)
        if not gregorian:
            now = self.now_for_location()
            gregorian = f"{now.day} {months[now.month - 1]} {now.year}"
        hijri = calendar_text(self.date_info.get("hijri") or {}, HIJRI_MONTHS_AR if ar else HIJRI_MONTHS_EN)
        return hijri or "—", gregorian

    def _action(self, parent, command, *, primary=False, nav=False):
        c = self.colors
        bg = parent["bg"]
        fill = bg if nav else c["accent"] if primary else c["panel"]
        edge = fill if nav or primary else c["border"]
        slot = RoundedPanel(parent, bg, fill, edge, height=58 if nav else 46, cursor="hand2")
        slot.pack_propagate(False)
        button = Button(slot, command=command, bg=fill, fg=c["on_accent"] if primary else c["text"],
                        activebackground=c["selection"], activeforeground="white",
                        relief="flat", bd=0, highlightthickness=0, padx=10 if nav else 14,
                        font=self._ui_font(16 if nav else 15, True), cursor="hand2")
        button.pack(fill=BOTH, expand=True, padx=9, pady=2)
        slot.bind("<Button-1>", lambda _: button.invoke())
        return button

    def _build_rail(self):
        c = self.colors
        bg = c.get("rail", c["panel"])
        self.header = Frame(self.root, bg=bg, width=210)
        self.header.pack(side=LEFT, fill=Y)
        self.header.pack_propagate(False)
        sidebar_asset = Path(__file__).with_name("Miqat-sidebar-bg.png")
        self.sidebar_photo = None
        if sidebar_asset.exists() and Image is not None:
            with Image.open(sidebar_asset) as source:
                sidebar = ImageOps.fit(source.convert("RGB"), (210, 1100),
                                       method=Image.Resampling.LANCZOS, centering=(.5, .15))
                self.sidebar_photo = ImageTk.PhotoImage(sidebar, master=self.root)
        self.sidebar_art = Label(self.header, bg=bg, image=self.sidebar_photo, bd=0)
        self.sidebar_art.place(x=0, y=0, relwidth=1, relheight=1)
        self.sidebar_art.lower()
        self.rail_border = Frame(self.header, bg=c["border"], width=1)
        self.brand = Frame(self.header, bg=bg, height=56)
        self.brand.pack(fill=X, padx=20, pady=(28, 38))
        self.brand.pack_propagate(False)
        self.crescent = Label(self.brand, bg=bg, image=self.brand_mark, bd=0,
                              width=52, height=52)
        self.title_label = Label(self.brand, bg=bg, fg=c["accent2"], font=self._ui_font(23, True))
        self.destinations = {}
        for key in ("home", "offsets", "settings", "reminders", "desktop"):
            button = self._action(self.header, lambda dest=key: self._destination(dest), nav=True)
            button.master.pack(fill=X, padx=14, pady=(0, 10))
            button.configure(image=self.ui_icons.get(key), compound=LEFT)
            self.destinations[key] = button

        self.subtitle_label = Label(self.header, bg=bg, fg=c["muted"], font=self._ui_font(13),
                                    wraplength=176, cursor="hand2")
        self.subtitle_label.bind("<Button-1>", lambda _: self._destination("settings"))

    def _build_footer(self):
        c = self.colors
        bg = c.get("footer", c["panel"])
        self.footer = Frame(self.root, bg=bg, height=76)
        self.footer.pack_propagate(False)
        Frame(self.footer, bg=c["border"], height=1).pack(fill=X)
        self.save_button = self._action(self.footer, self.refresh, primary=True)
        self.minimize_button = self._action(self.footer, self.navigate)
        self.save_hint = Label(self.footer, bg=bg, fg=c["muted"], font=self._ui_font(12))
        self.status_label = Label(self.footer, textvariable=self.status, bg=bg,
                                  fg=c["muted"], font=self._ui_font(12))

    def _build_ui(self):
        c = self.colors
        self.root.configure(bg=c["bg"])
        self._build_window_bar()
        self._build_rail()
        self._build_footer()
        self.body = Frame(self.root, bg=c["bg"])
        self.body.pack(fill=BOTH, expand=True)
        left = self.left_page = Frame(self.body, bg=c["bg"])
        self.settings_page = Frame(self.body, bg=c["bg"])
        self.settings_page.bind("<Configure>", self._size_settings)
        # This frame reserves pixels even before the image loads. A text Label's
        # width is in characters, which can otherwise consume the entire page.
        self.settings_visual = Frame(self.settings_page, bg=c.get("row_border", c["border"]), width=390)
        self.artwork = Label(self.settings_visual, bg=c["bg"], bd=0)
        self.artwork.place(x=1, y=0, relwidth=1, width=-1, relheight=1)
        self.artwork.bind("<Configure>", self._paint_artwork)
        self._settings_visual_photo = None
        self.settings_content = Frame(self.settings_page, bg=c["bg"])
        self.settings_content.pack(fill=BOTH, expand=True)
        page = c.get("page", c["bg"])
        self.settings_body = Frame(self.settings_content, bg=page)
        self.settings_body.pack(fill=BOTH, expand=True)
        self.settings_quickbar = Frame(self.settings_content, bg=page)
        self.settings_quick_buttons = {"offsets": self.destinations["offsets"]}
        self.settings_quick_slots = {}
        for keys in SECTIONS.values():
            for key in keys:
                if key != "offsets":
                    slot = RoundedPanel(self.settings_quickbar, page, c["panel2"], c["border"],
                                        radius=10, height=42, cursor="hand2")
                    slot.pack_propagate(False)
                    button = Button(slot, command=lambda k=key: self._toggle_card(k),
                        activebackground=c["selection"], activeforeground="white",
                        relief="flat", bd=0, font=self._ui_font(14, True), cursor="hand2",
                        image=self.ui_icons.get(key), compound=LEFT, padx=8,
                        bg=c["panel2"], fg=c["muted"])
                    button.pack(fill=BOTH, expand=True, padx=2, pady=2)
                    slot.bind("<Button-1>", lambda _event, b=button: b.invoke())
                    self.settings_quick_buttons[key] = button
                    self.settings_quick_slots[key] = slot
        self.settings_canvas = Canvas(self.settings_body, bg=c["bg"], highlightthickness=0, bd=0)
        self.settings_scrollbar = ttk.Scrollbar(self.settings_body, orient="vertical",
                                               command=self.settings_canvas.yview)
        self.settings_canvas.configure(yscrollcommand=self.settings_scrollbar.set)
        self.settings_canvas.pack(fill=BOTH, expand=True)
        right = self.settings_panel = Frame(self.settings_canvas, bg=page)
        self.settings_window = self.settings_canvas.create_window(0, 0, window=right, anchor="nw")
        self.settings_canvas.bind("<Configure>", self._layout_settings)
        right.bind("<Configure>", self._layout_settings)
        self.page_title = Label(right, bg=page, fg=c["text"], bd=0, padx=0, pady=0,
                                font=self._ui_font(40, True))
        self.page_title.pack(fill=X)
        self.settings_subtitle = Label(right, bg=page, fg=c["muted"], bd=0, padx=0, pady=0,
                                       font=self._ui_font(16))
        self.settings_subtitle.pack(fill=X)
        self.card_slot = Frame(right, bg=page)
        self.card_slot.pack(fill=X)
        self.card_slot.bind("<Configure>", self._layout_settings)

        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except Exception:
            pass
        c = self.colors
        field, border = c["field"], c["border"]
        for key, value in dict(background=field, foreground=c["text"],
                               selectBackground=c["selection"], selectForeground="white",
                               font=self._font(11), selectBorderWidth=0).items():
            self.root.option_add("*TCombobox*Listbox." + key, value)
        self.root.option_add("*TCombobox.font", self._font(12, True))
        edge = [("focus", c["accent2"]), ("active", c["accent2"]), ("!focus", border)]
        style.configure("Prayer.TCombobox", fieldbackground=field, background=field,
                        foreground=c["text"], arrowcolor=c["accent2"], insertcolor=c["text"],
                        bordercolor=border, lightcolor=border, darkcolor=border,
                        borderwidth=1, relief="flat", padding=(SPACE["md"], CONTROL_PAD_Y), arrowsize=16)
        style.map("Prayer.TCombobox", fieldbackground=[("!disabled", field)],
                  background=[("active", c["panel2"]), ("!disabled", field)],
                  foreground=[("!disabled", c["text"])],
                  selectbackground=[("readonly", field), ("focus", c["selection"]), ("!focus", field)],
                  selectforeground=[("readonly", c["text"]), ("focus", "white"), ("!focus", c["text"])],
                  bordercolor=edge, lightcolor=edge, darkcolor=edge)
        style.configure("Prayer.Profile.TCombobox", fieldbackground=c["accent2"], background=c["accent2"],
                        foreground=c["panel"], arrowcolor=c["panel"], insertcolor=c["panel"],
                        bordercolor=c["accent2"], lightcolor=c["accent2"], darkcolor=c["accent2"],
                        borderwidth=0, relief="flat", padding=(8, 5), arrowsize=14)
        style.map("Prayer.Profile.TCombobox", fieldbackground=[("!disabled", c["accent2"])],
                  background=[("!disabled", c["accent2"])],
                  foreground=[("!disabled", c["panel"])])
        style.configure("Prayer.TSpinbox", fieldbackground=field, background=field,
                        foreground=c["text"], arrowcolor=c["accent2"], insertcolor=c["text"],
                        bordercolor=border, lightcolor=border, darkcolor=border,
                        borderwidth=1, relief="flat", padding=(SPACE["md"], CONTROL_PAD_Y), arrowsize=14)
        style.map("Prayer.TSpinbox", fieldbackground=[("!disabled", field)],
                  foreground=[("!disabled", c["text"])], bordercolor=edge,
                  lightcolor=edge, darkcolor=edge)
        style.configure("Horizontal.TScale", background=c["accent"], troughcolor=field,
                        bordercolor=border, lightcolor=c["accent"], darkcolor=c["accent"])

        style.configure("Vertical.TScrollbar", background=c["border"], troughcolor=c["panel"],
                        bordercolor=c["panel"], arrowcolor=c["text"], lightcolor=c["border"], darkcolor=c["border"])
        style.map("Vertical.TScrollbar", background=[("active", c["accent"])], arrowcolor=[("active", c["on_accent"])])
        style.map("Horizontal.TScale", background=[("active", c["accent2"])])
        self.open_cards = getattr(self, "open_cards", set())
        self.cards = {}
        right = self.card_slot
        self._build_location(right)

        offsets_card = self._settings_card(right, "offsets", "ضبط أوقات الصلاة", "Prayer time adjustments")
        self.offset_bg = self.colors.get("card", self.colors["panel2"])
        self.offset_title = Label(offsets_card, bg=self.offset_bg, fg=self.colors["accent2"],
                                  font=self._font(11, True), anchor="e")
        self.offset_title.pack(fill=X, padx=18, pady=(12, 3))
        self.offset_note = Label(offsets_card, bg=self.offset_bg, fg=self.colors["muted"],
                                 font=self._font(9), anchor="e", justify="right", wraplength=620)
        self.offset_note.pack(fill=X, padx=18, pady=(0, 8))
        offset_grid = Frame(offsets_card, bg=self.offset_bg)
        offset_grid.pack(fill=X, padx=12, pady=(0, 10))
        for column, weight in enumerate((2, 1, 1, 1)):
            offset_grid.grid_columnconfigure(column, weight=weight)
        self.offset_header = []
        for column in range(4):
            header = Label(offset_grid, bg=self.offset_bg, fg=self.colors["muted"], font=self._font(9, True))
            header.grid(row=0, column=column, sticky="ew", padx=4, pady=(0, 3))
            self.offset_header.append(header)
        self.offset_vars = {}
        self.offset_labels = {}
        self.offset_entries = {}
        self.offset_calculated = {}
        self.offset_adjusted = {}
        for i, (code, arabic_name) in enumerate(DISPLAY_PRAYERS):
            cell = RoundedPanel(offset_grid, self.offset_bg, self.colors.get("row", self.offset_bg),
                                self.colors.get("row_border", self.colors["border"]), radius=10,
                                height=40)
            cell.grid(row=i + 1, column=0, sticky="ew", padx=4, pady=2)
            cell.pack_propagate(False)
            label = Label(cell, bg=cell.fill, fg=self.colors["text"], font=self._font(10, True))
            label.pack(side=LEFT, fill=BOTH, expand=True, padx=8)
            icon_key = {"Fajr": "prayers", "Sunrise": "appearance", "Dhuhr": "appearance",
                        "Asr": "updates", "Maghrib": "location", "Isha": "prayers"}.get(code, "prayers")
            icon = Label(cell, bg=cell.fill, image=self.ui_icons.get(icon_key), bd=0,
                         width=32, height=32)
            icon.pack(side=LEFT if self.language.get() == "ar" else RIGHT, padx=2)
            var = StringVar(value=str(self.settings.get("prayer_offsets", {}).get(code, 0)))
            calculated = Label(offset_grid, bg=self.offset_bg, fg=self.colors["muted"], font=self._font(9), anchor="center")
            calculated.grid(row=i + 1, column=1, sticky="ew", padx=4, pady=2)
            entry = ttk.Spinbox(offset_grid, from_=-PRAYER_OFFSET_LIMIT, to=PRAYER_OFFSET_LIMIT,
                                textvariable=var, width=7, justify="center", style="Prayer.TSpinbox")
            entry.grid(row=i + 1, column=2, sticky="ew", padx=4, pady=2)
            adjusted = Label(offset_grid, bg=self.offset_bg, fg=self.colors["accent"], font=self._font(9, True), anchor="center")
            adjusted.grid(row=i + 1, column=3, sticky="ew", padx=4, pady=2)
            self.offset_vars[code] = var
            self.offset_labels[code] = (label, arabic_name, icon)
            self.offset_entries[code] = entry
            self.offset_calculated[code] = calculated
            self.offset_adjusted[code] = adjusted
            var.trace_add("write", lambda *_args: self.refresh_offset_preview())
        self.offset_reset = Button(offsets_card, command=lambda: [var.set("0") for var in self.offset_vars.values()],
                                   bg=self.colors["panel"], fg=self.colors["text"], relief="flat",
                                   activebackground=self.colors["selection"], activeforeground="white",
                                   font=self._font(9), cursor="hand2")
        self.offset_reset.pack(fill=X, padx=16, pady=(0, 8), ipady=3)

        appearance_card = self._settings_card(right,"appearance","المظهر واللغة","Appearance & language")
        prayer_card = self._settings_card(right,"prayers","تنبيهات الصلاة والأذان","Prayer alerts & adhan")
        appearance_form = Frame(appearance_card, bg=self.colors["panel2"])
        appearance_form.pack(fill=BOTH, expand=True, padx=18, pady=(0, 8))
        appearance_form.grid_columnconfigure(0, weight=1, uniform="appearance_fields")
        appearance_form.grid_columnconfigure(1, weight=1, uniform="appearance_fields")

        def make_field(parent):
            row = self.colors.get("row", self.colors["panel2"])
            block = RoundedPanel(parent, parent["bg"], row,
                                 self.colors.get("row_border", self.colors["border"]),
                                 radius=12, height=56)
            block.pack_propagate(False)
            label = Label(block, text="", bg=row, fg=self.colors["text"],
                          font=self._font(13, True), anchor="e")
            label.pack(side=LEFT, fill=X, expand=True, padx=(14, SPACE["md"]))
            return block, label

        language_block, self.language_label = make_field(appearance_form)
        self.language_box = ttk.Combobox(language_block, values=list(LANGUAGES.values()), state="readonly", width=24, justify="right", style="Prayer.TCombobox")
        self.language_box.pack(side=RIGHT, fill=X)
        theme_block, self.theme_label = make_field(appearance_form)
        self.theme_box = ttk.Combobox(theme_block, state="readonly", width=24, justify="right", style="Prayer.TCombobox")
        self.theme_box.pack(side=RIGHT, fill=X)
        self.theme_box.bind("<<ComboboxSelected>>", self.change_theme)
        scale_block, self.scale_label = make_field(appearance_form)
        self.scale_box = ttk.Combobox(scale_block, state="readonly", width=24, justify="right", style="Prayer.TCombobox")
        self.scale_box.pack(side=RIGHT, fill=X)
        self.scale_box.bind("<<ComboboxSelected>>", self.change_scale)
        self.alert_controls = Frame(prayer_card, bg=c["panel2"])
        lead_block, self.lead_label = make_field(self.alert_controls)
        self.lead_label.pack_configure(side="top", padx=0, pady=(0, 5))
        lead_block.pack(fill=X, pady=(6, 0))
        self.lead_box = ttk.Combobox(lead_block, state="readonly", justify="right", style="Prayer.TCombobox")
        self.lead_box.pack(fill=X)
        self.lead_box.bind("<<ComboboxSelected>>", self.change_lead)
        # Stop the default combobox wheel binding from changing a saved choice.
        for box in (self.city_box, self.country_box,
                    self.language_box, self.theme_box, self.lead_box):
            box.bind("<MouseWheel>", self._settings_wheel)

        self.settings_field_groups = [
            (appearance_form, [language_block, theme_block, scale_block]),
        ]
        self._settings_layout_mode = None
        self.language_box.bind("<<ComboboxSelected>>", self.change_language)
        def alert_option(variable):
            box = Checkbutton(self.alert_controls, variable=variable, fg=c["text"], activeforeground=c["text"])
            box.pack(fill=X, before=lead_block, pady=(0, 8))
            return box

        self.enabled_box = alert_option(self.enabled)
        self.reminder_enabled_box = alert_option(self.reminder_enabled)
        self.adhan_enabled_box = alert_option(self.adhan_enabled)
        self.banner_controls = Frame(prayer_card, bg=self.colors["panel2"])
        for col in (0, 1):
            prayer_card.columnconfigure(col, weight=1, uniform="alerts")
        self.sound_toggle = Checkbutton(self.banner_controls, variable=self.prayer_sound,
                                        command=self.save_prayer_sound, font=self._font(10), cursor="hand2",
                                        bg=self.colors["panel2"], fg=self.colors["text"],
                                        activebackground=self.colors["panel2"], activeforeground=self.colors["text"],
                                        selectcolor=self.colors["panel"])
        self.sound_toggle.pack(fill=X, pady=(0, 4))
        self.at_label = Label(self.banner_controls, bg=self.colors["panel2"], fg=self.colors["text"], font=self._font(10, True))
        self.at_label.configure(font=self._font(11, True))
        self.at_label.pack(fill=X, pady=(10, 5))
        sound_row = Frame(self.banner_controls, bg=self.colors["panel2"])
        sound_row.pack(fill=X)
        self.stop_audio = Button(sound_row, command=self.stop_adhan, bg=self.colors["panel"],
                                 fg=self.colors["text"], relief="flat", font=self._font(10), cursor="hand2")
        self.stop_audio.pack(side=LEFT, ipadx=14, ipady=6)
        self.sound_box = ttk.Combobox(sound_row, state="readonly", style="Prayer.TCombobox")
        self.sound_box.pack(fill=X, expand=True, padx=8)
        self.sound_box.bind("<MouseWheel>", self._settings_wheel)
        self.sound_box.bind("<<ComboboxSelected>>", self.choose_audio)
        volume_row = Frame(self.banner_controls, bg=self.colors["panel2"])
        volume_row.pack(fill=X, pady=6)
        self.volume_label = Label(volume_row, bg=self.colors["panel2"], fg=self.colors["text"], font=self._font(10))
        self.volume_label.pack(side=RIGHT)
        self.volume_slider = ttk.Scale(volume_row, from_=0, to=100, value=self.settings["adhan_volume"], command=self.adjust_volume)
        self.volume_slider.pack(fill=X, expand=True, padx=10)
        self.volume_slider.bind("<MouseWheel>", self._settings_wheel)
        self.volume_slider.bind("<ButtonRelease-1>", self.persist_volume)
        self.volume_slider.bind("<KeyRelease>", self.persist_volume)
        self.seconds_label = Label(self.banner_controls, bg=self.colors["panel2"], fg=self.colors["text"], font=self._font(10, True))
        self.seconds_label.pack(fill=X, pady=4)
        self.seconds_box = ttk.Combobox(self.banner_controls, state="readonly", style="Prayer.TCombobox")
        self.seconds_box.pack(fill=X)
        self.seconds_box.bind("<MouseWheel>", self._settings_wheel)
        self.seconds_box.bind("<<ComboboxSelected>>", self.choose_seconds)
        tests = self.preview_strip = Frame(self.settings_content, bg=page)

        for col in (0, 1):
            tests.grid_columnconfigure(col, weight=1, uniform="preview")
        button_style = dict(bg=self.colors["panel"], fg=self.colors["text"], relief="flat",
                            activebackground=self.colors["panel2"], activeforeground=self.colors["accent2"],
                            font=self._font(10), cursor="hand2")
        self.test_soon_button = Button(tests, command=self.test_upcoming_alert, **button_style)
        self.test_now_button = Button(tests, command=self.test_now_alert, **button_style)
        self.build_iqama(right)
        self._build_adhkar_card(right, make_field)
        self.build_background_settings(right)
        panel=self._settings_card(right,"taskbar","عداد شريط المهام","Taskbar countdown")
        self.flag_boxes={}
        for key,var in self.flags.items():
            box=Checkbutton(panel, variable=var, command=lambda k=key:self.toggle_flag(k),
                bg=c["panel2"],fg=c["text"],selectcolor=c["panel"],activebackground=c["panel2"],
                activeforeground=c["text"],cursor="hand2",font=self._font(10))
            box.pack(fill=X,padx=18,pady=5)
            self.flag_boxes[key]=box
        updates=self._settings_card(right,"updates","التحديثات والخروج","Updates & exit")
        self.auto_box = Checkbutton(updates, variable=self.auto_updates, command=lambda:self.toggle_flag("auto_updates"),
            bg=c["panel2"], fg=c["text"], selectcolor=c["panel"],
            activebackground=c["panel2"], activeforeground=c["text"],
            cursor="hand2", font=self._font(10))
        self.update_info=Label(updates,bg=c["panel2"],fg=c["text"],wraplength=580,font=self._font(10))
        self.update_info.pack(fill=X,pady=8)
        self.update_info.bind("<Configure>",lambda e:self.update_info.configure(wraplength=max(160,e.width-16)) if int(self.update_info["wraplength"])!=max(160,e.width-16) else None)
        self.notes_button=Button(updates,command=lambda:self.desktop.notes(),**button_style)
        self.download_button=Button(updates,command=lambda:self.desktop.run(True),**button_style)
        self.update_button=Button(updates,command=lambda:self.desktop.run(),**button_style)
        self.exit_button=Button(updates,command=self.close,**button_style)
        self.exit_button.pack(fill=X,padx=18,pady=6,ipady=6)
        self.note_label = Label(offsets_card, bg=c["panel2"], fg=c["muted"], font=self._ui_font(12))
        self.note_label.pack(fill=X, padx=18, pady=(2, 8))
        for option in (self.enabled_box, self.reminder_enabled_box, self.adhan_enabled_box,
                       self.sound_toggle, self.auto_box, self.startup_box,
                       self.iq_toggle, self.auto_toggle,
                       self.keep_running_box, *self.flag_boxes.values()):
            option.configure(bg=c.get("row", c["panel"]), activebackground=c.get("row", c["panel"]), selectcolor=c["accent"],
                             padx=10, pady=6, bd=0, borderwidth=0, indicatoron=True,
                             offrelief="flat", overrelief="flat", cursor="hand2", font=self._font(12, True))
        for option in (self.enabled_box, self.reminder_enabled_box, self.adhan_enabled_box, self.sound_toggle):
            option.configure(font=self._ui_font(11, True), padx=8, pady=5)
        for label in (self.lead_label, self.at_label, self.seconds_label):
            label.configure(font=self._ui_font(11, True))
        for preview in (self.test_soon_button, self.test_now_button, self.iq_preview, self.dhikr_preview):
            preview.configure(bg=c["selection"], fg="white", activebackground=c["accent"],
                              activeforeground=c["on_accent"], bd=0, font=self._font(10, True))

        self.section = getattr(self, "section", "location")

        self.root.bind("<ButtonPress-1>", self._dismiss_search)
        # Keep every settings and home control reachable when the window is short.
        self.root.bind_all("<MouseWheel>", self._settings_wheel)
        self.main_canvas = Canvas(left, bg=self.colors["bg"], highlightthickness=0, bd=0)
        self.main_scrollbar = ttk.Scrollbar(left, orient="vertical", command=self.main_canvas.yview)
        self.main_canvas.configure(yscrollcommand=self.main_scrollbar.set)
        self.main_canvas.place(x=0, y=0, relwidth=1, relheight=1)
        self.main_canvas.bind("<Configure>", lambda _event: self.draw_main_canvas())
        self.show_page(getattr(self, "current_page", "main"))
        self.root.after_idle(self.draw_main_canvas)

    def _build_location(self, parent):
        c = self.colors
        body = self._settings_card(parent, "location", "الموقع وأوقات الصلاة", "Location & prayer times")
        self.location_rows = []
        for i in range(3):
            row = RoundedPanel(body, body["bg"], c.get("row", c["panel2"]),
                               c.get("row_border", c["border"]), radius=11)
            row.pack(fill=X, padx=18, pady=(0 if not i else 12, 0))
            copy = Frame(row, bg=row.fill)
            label = Label(copy, bg=row.fill, fg=c["text"], font=self._ui_font(17, True), bd=0, padx=0, pady=0)
            label.pack(fill=X)
            desc = Label(copy, bg=row.fill, fg=c["muted"], font=self._ui_font(13), bd=0, padx=0, pady=0)
            desc.pack(fill=X, pady=(4, 0))
            if i < 2:
                field = SearchField(row, variable=self.country if i == 0 else self.city,
                                    colors=c, font=self._ui_font(15),
                                    on_filter=self.filter_countries if i == 0 else self.filter_cities)
            else:
                field = RoundedPanel(row, row.fill, c["accent2"], c["accent2"], height=46)
                field.pack_propagate(False)
                self.profile_box = ttk.Combobox(field, state="readonly", values=list(CALCULATION_METHODS),
                                                style="Prayer.Profile.TCombobox", justify="center")
                self.profile_box.pack(fill=BOTH, expand=True, padx=8, pady=4)
                self.profile_box.set(self.settings.get("method", CALCULATION_METHOD))
                self.profile_box.bind("<<ComboboxSelected>>", lambda _event: self.settings.update(method=self.profile_box.get()))
                self.profile_label = self.profile_box
            self.location_rows.append((row, copy, label, desc, field))

        self.country_label, self.country_box = self.location_rows[0][2::2]
        self.city_label, self.city_box = self.location_rows[1][2::2]
        self.country_box.bind("<<ComboboxSelected>>", self.update_city_options)
        self.country_box.entry.bind("<FocusOut>", self._country_blur, add="+")
        self.city_box.bind("<<ComboboxSelected>>", self.update_zone)
        self.city_box.entry.bind("<FocusOut>", self.update_zone, add="+")
        self.zone_label = Label(body, bg=body["bg"], fg=c["muted"], font=self._ui_font(14))
        self.zone_box = ttk.Combobox(body, state="readonly", style="Prayer.TCombobox")
        self.zone_box.bind("<MouseWheel>", self._settings_wheel)
        self.zone_key = None

        page = self.settings_panel["bg"]
        self.location_tools = Frame(self.settings_panel, bg=page)
        self.location_button = Button(self.location_tools, command=self.request_location,
                                      bg=page, fg=c["accent"], activebackground=c["selection"],
                                      activeforeground="white", bd=0, relief="flat",
                                      font=self._ui_font(14, True), cursor="hand2")
        self.location_credit = Label(self.location_tools, text="GeoNames · CC BY 4.0   /   AlAdhan",
                                     bg=page, fg=c["muted"], font=self._ui_font(12))
        self.location_status = Label(self.location_tools, bg=page, fg=c["muted"], font=self._ui_font(13))
        self.location_status.pack(side="bottom", fill=X)

    def _country_blur(self, event):
        if self.country_info() and self.country_api() != self._chosen_country:
            self.update_city_options(event)

    def _dismiss_search(self, event=None):
        for field in (self.country_box, self.city_box):
            if event is None or event.widget not in (field.entry, field.search_button, field.listbox):
                field.dismiss()

    def _settings_card(self, parent, key, ar, en):
        c = self.colors
        icons = {"location": "location", "offsets": "offsets", "appearance": "appearance", "prayers": "prayers",
                 "iqama": "reminders", "adhkar": "appearance", "background": "desktop", "taskbar": "desktop", "updates": "updates"}
        bg = c.get("card", c["panel2"])
        frame = RoundedPanel(parent, parent["bg"], bg, c["border"], radius=14)
        header = Frame(frame, bg=bg)
        header.pack(fill=X, padx=26, pady=(24, 20) if key == "location" else (14, 14))
        title = Label(header, bg=bg, fg=c["text"], bd=0, padx=0, pady=0,
                      font=self._ui_font(25, True))
        sign = Label(header, bg=bg, fg=c["accent2"], image=self.ui_icons.get(icons[key]),
                     bd=0, padx=0, pady=0)
        if key == "location":
            self.location_section = Label(header, bg=bg, fg=c["muted"], font=self._ui_font(15),
                                          bd=0, padx=0, pady=0)
        Frame(frame, bg=c["border"], height=1).pack(fill=X, padx=1)
        body = Frame(frame, bg=bg)
        body.pack(fill=X, padx=1, pady=18 if key == "location" else 12)
        self.cards[key] = frame, title, sign, body, ar, en
        return body

    def _render_card(self, key):
        frame, title, sign, body, ar, en = self.cards[key]
        rtl = self.language.get() == "ar"
        side = RIGHT if rtl else LEFT
        title.configure(text=ar if rtl else en, anchor="e" if rtl else "w", justify=side)
        if key == "location":
            self.location_section.pack(side="bottom", fill=X, pady=(8, 0),
                                       padx=(0, 46) if rtl else (46, 0))
        sign.pack(side=side, padx=(14, 0) if rtl else (0, 14))
        title.pack(side=side, fill=X, expand=True)

    def _toggle_card(self, key, show=None):
        self.section = key
        self.open_cards.add(key)
        self._render_navigation()
        self.settings_canvas.yview_moveto(0)
        self.root.after_idle(self._layout_settings)

    def _settings_group_for(self, key):
        return next(group for group, keys in SECTIONS.items() if key in keys)

    def _destination(self, dest):
        if dest == "home":
            if self.current_page == "settings":
                self.navigate()
            return
        self.section = "offsets" if dest == "offsets" else SECTIONS[dest][0]
        self.open_cards.add(self.section)
        self.show_page("settings")

    def _render_navigation(self):
        self._dismiss_search()
        lang = self.language.get()
        index = tuple(LANGUAGES).index(lang)
        rtl = lang == "ar"
        side, other = (RIGHT, LEFT) if rtl else (LEFT, RIGHT)
        anchor = "e" if rtl else "w"
        c = self.colors
        group = self._settings_group_for(self.section)
        editing = self.current_page == "settings"
        active = ("offsets" if self.section == "offsets" else group) if editing else "home"
        labels = {key: values[index] for key, values in NAV_LABELS.items()}
        labels.update(home=TEXT[lang]["home"], settings=TEXT[lang]["settings"])
        self.header.pack_configure(side=side)
        self.rail_border.pack(side=other, fill=Y, before=self.brand)
        self.crescent.pack(side=side)
        self.title_label.pack(side=side, padx=12)
        self.subtitle_label.pack_forget()
        for key, button in self.destinations.items():
            selected = key == active
            fill = c["selection"] if selected else self.header["bg"]
            button.master.paint(fill, c["accent"] if selected else fill)
            button.configure(text=labels[key], image=self.ui_icons.get(key), compound=LEFT, bg=fill,
                             fg="white" if selected else c["text"], anchor=anchor)
        self.nav_button = self.destinations["home" if editing else "settings"]
        self.page_title.configure(anchor=anchor, text=labels[group])
        self.settings_subtitle.configure(anchor=anchor, justify=side, text=PAGE_SUBTITLES[group][index])
        self.settings_quickbar.pack(fill=X, before=self.settings_body)
        for slot in self.settings_quickbar.pack_slaves():
            slot.pack_forget()
        for key in SECTIONS[group]:
            if key == "offsets":  # Already a primary destination on the rail.
                continue
            button = self.settings_quick_buttons[key]
            button.configure(text=labels[key], image=self.ui_icons.get(key), compound=LEFT,
                             bg=self.settings_panel["bg"],
                             fg=c["accent"] if key == self.section else c["muted"])
            slot = self.settings_quick_slots[key]
            slot.configure(width=176)
            slot.paint(c["selection"] if key == self.section else c["panel2"],
                       c["accent"] if key == self.section else c["border"])
            button.configure(bg=slot.fill)
            slot.pack(side=side, padx=(0, 14) if not rtl else (14, 0), pady=3)

        for key, (frame, *_) in self.cards.items():
            if editing and key == self.section:
                frame.pack(fill=X)
            else:
                frame.pack_forget()
        self.location_tools.pack_forget()
        if editing and self.section == "location":
            self.location_tools.pack(fill=X, pady=(10, 0))
        self.preview_strip.pack_forget()
        if editing and self.section == "prayers":
            self.preview_strip.pack(side="bottom", before=self.settings_body, fill=X, pady=(0, 6))
        if editing:
            self.footer.pack(side="bottom", before=self.header, fill=X)
        else:
            self.footer.pack_forget()
        self._settings_layout_mode = None
        self._size_settings()

    def persist_fields(self, **changes):
        save_settings({**self.committed, **changes})
        self.committed.update(changes)
        self.settings.update(changes)

    def _read_prayer_offsets(self):
        offsets = {}
        for code, variable in self.offset_vars.items():
            raw = variable.get().strip()
            try:
                value = int(raw or 0)
            except ValueError:
                raise ValueError(f"{code}: enter a whole number")
            if not -PRAYER_OFFSET_LIMIT <= value <= PRAYER_OFFSET_LIMIT:
                raise ValueError(f"{code}: use a value from -{PRAYER_OFFSET_LIMIT} to {PRAYER_OFFSET_LIMIT}")
            offsets[code] = value
        return offsets

    @staticmethod
    def _apply_prayer_offsets(values, settings):
        offsets = settings.get("prayer_offsets", {})
        adjusted = {}
        for code, value in values.items():
            try:
                clock = datetime.strptime(value, "%H:%M") + timedelta(minutes=int(offsets.get(code, 0)))
                adjusted[code] = clock.strftime("%H:%M")
            except (TypeError, ValueError):
                adjusted[code] = value
        return adjusted

    def translate_offsets(self):
        rtl = self.language.get() == "ar"
        side = "e" if rtl else "w"
        self.offset_title.configure(text="تعديل وقت الصلاة" if rtl else "Adjust calculated prayer times")
        self.offset_note.configure(
            text=("المحسوب هو وقت الأذان، والتعديل يغيّره بالدقائق، والنتيجة هي الوقت المستخدم فعلياً. "
                  "استخدم السهم أو اكتب من -180 إلى 180." if rtl else
                  "Calculated is the original adhan time. Adjustment moves it by minutes; Result is used everywhere. "
                  "Use the arrows or enter -180 to 180."),
            anchor=side, justify="right" if rtl else "left")
        headers = (("الصلاة", "الحساب" , "التعديل", "النتيجة") if rtl else ("Prayer", "Calculated", "Adjustment", "Result"))
        for header, text in zip(self.offset_header, headers):
            header.configure(text=text, anchor=side)
        self.offset_reset.configure(text="إعادة الأصفار" if rtl else "Reset all adjustments")
        for code, (label, arabic_name, icon) in self.offset_labels.items():
            label.configure(text=arabic_name if rtl else code, anchor=side)
            icon.pack_configure(side=LEFT if rtl else RIGHT)
        for entry in self.offset_entries.values():
            entry.configure(justify="right" if rtl else "center")
        self.refresh_offset_preview()

    def refresh_offset_preview(self):
        if not hasattr(self, "offset_calculated"):
            return
        base = self.base_timings or self.timings
        preview = self._apply_prayer_offsets(base, {"prayer_offsets": {
            code: variable.get() or 0 for code, variable in self.offset_vars.items()
        }})
        lang = self.language.get()
        for code in self.offset_vars:
            calculated = base.get(code, "—")
            adjusted = preview.get(code, calculated)
            self.offset_calculated[code].configure(text=format_clock(calculated, lang) if calculated != "—" else calculated)
            self.offset_adjusted[code].configure(text=format_clock(adjusted, lang) if adjusted != "—" else adjusted)

    def toggle_flag(self,key):
        var=self.auto_updates if key=="auto_updates" else self.flags[key]
        old=self.committed.copy()
        try:
            self.persist_fields(**{key:var.get()})
        except OSError as error:
            var.set(old[key])
            messagebox.showerror(self.root.title(),str(error))
            return
        if hasattr(self,"desktop"):
            self.desktop.preferences_changed(old)

    def load_startup_state(self):
        self.startup_available = not desktop.packaged()
        self.startup_original = None
        if self.startup_available:
            try:
                self.startup_original = desktop.startup_value()
            except OSError:
                self.startup_available = False
        self.autostart.set(bool(self.startup_original))

    def build_background_settings(self, parent):
        body = self._settings_card(parent, "background", "التشغيل في الخلفية", "Background & startup")
        c = self.colors
        style = dict(bg=c["panel2"], fg=c["text"], selectcolor=c["panel"],
                     activebackground=c["panel2"], activeforeground=c["text"],
                     font=self._font(10), cursor="hand2")
        self.startup_box = Checkbutton(body, variable=self.autostart, **style)
        if not desktop.packaged():
            self.startup_box.pack(fill=X, padx=18, pady=5)
        self.keep_running_box = Checkbutton(body, variable=self.keep_running, **style)
        self.keep_running_box.pack(fill=X, padx=18, pady=5)
        self.background_hint = Label(body, bg=c["panel2"], fg=c["muted"],
                                     font=self._font(9), wraplength=540)
        self.background_hint.pack(fill=X, padx=18, pady=(3, 8))

    def translate_background(self, rtl):
        anchor = "e" if rtl else "w"
        self.startup_box.configure(anchor=anchor, state="normal" if self.startup_available else "disabled",
            text="تشغيل ميقات في الخلفية مع ويندوز" if rtl else "Start Miqat in the background when I sign in")
        self.keep_running_box.configure(anchor=anchor,
            text="إبقاء ميقات في الخلفية عند إغلاق النافذة" if rtl else "Keep Miqat running when I close the window")
        hint = ("افتح ميقات من أيقونته بجانب الساعة. لإيقاف التنبيهات، اختر «خروج كامل»." if rtl else
                "Open Miqat from its tray icon. Choose Exit Miqat to stop reminders.")
        if not self.startup_available and not desktop.packaged():
            hint = "تعذّرت قراءة إعداد بدء التشغيل في ويندوز." if rtl else "Unable to read Windows startup settings."
        self.background_hint.configure(text=hint, anchor=anchor, justify="right" if rtl else "left")

    def build_iqama(self, parent):
        card = self._settings_card(parent, "iqama", "تنبيه الإقامة", "Iqamah reminder")
        c=self.colors
        bg=c["panel2"]
        self.iq_toggle=Checkbutton(card,variable=self.iq_enabled,command=self.save_iqama,
            bg=bg,fg=c["text"],selectcolor=c["panel"],activebackground=bg,
            activeforeground=c["text"],font=self._font(11,True))
        self.iq_toggle.pack(fill=X,padx=18)
        self.auto_toggle=Checkbutton(card,variable=self.iq_auto,command=self.change_iq_mode,
            bg=bg,fg=c["text"],selectcolor=c["panel"],activebackground=bg,
            activeforeground=c["text"],font=self._font(11,True))
        self.auto_toggle.pack(fill=X,padx=18)
        self.iq_note=Label(card,bg=bg,fg=c["muted"],font=self._font(10),wraplength=620)
        self.iq_note.pack(fill=X,padx=20,pady=(4,12))
        grid=Frame(card,bg=bg)
        grid.pack(fill=X,padx=18)
        self.iq_fields={}
        for i,(code,name) in enumerate(IQ_PRAYERS):
            grid.columnconfigure(i%3,weight=1,uniform="iq")
            cell=Frame(grid,bg=bg)
            label=Label(cell,bg=bg,fg=c["text"],font=self._font(10,True))
            label.pack(fill=X,pady=(4,3))
            box=ttk.Combobox(cell,state="readonly",style="Prayer.TCombobox",width=9)
            box.pack(fill=X,pady=(0,6))
            box.bind("<<ComboboxSelected>>",self.save_iqama)
            box.bind("<MouseWheel>",self._settings_wheel)
            self.iq_fields[code]=(cell,label,box)
        self.iq_preview=Button(card,command=self.preview_iqama,bg=c["accent"],fg=c["on_accent"],
            relief="flat",font=self._font(10,True),cursor="hand2")
        self.iq_preview.pack(fill=X,padx=20,pady=10,ipady=6)

    def translate_iqama(self):
        ar=self.language.get()=="ar"
        side="e" if ar else "w"
        self.iq_toggle.configure(anchor=side,text="نبّهني قبل الإقامة بخمس دقائق" if ar else "Remind me five minutes before iqamah")
        self.auto_toggle.configure(anchor=side,text="تلقائي · مدد مقترحة للمساجد السعودية" if ar else "Automatic · suggested Saudi intervals")
        self.iq_note.configure(anchor=side,justify="right" if ar else "left",text=(
            "اختر عدد الدقائق بين الأذان والإقامة حسب مسجدك. المدد المبدئية تقديرية وتُعتمد عند الحفظ. الجمعة تُحسب من الأذان الثاني."
            if ar else "Set minutes from adhan to iqamah for your mosque. Defaults are estimates. Press Save to apply. Friday uses the second adhan."))
        if self.iq_auto.get():
            self.iq_note.configure(text="الفجر ٢٥ دقيقة، المغرب ١٠، والبقية ٢٠. الجمعة حسب ضبطك من الأذان الثاني. ألغِ التلقائي لاستعادة مددك الخاصة." if ar else "Fajr 25 min, Maghrib 10, others 20. Friday stays custom. Turn off to restore your intervals.")
        self.iq_preview.configure(text="تجربة تنبيه الإقامة" if ar else "Preview iqamah reminder")
        for i,(code,name) in enumerate(IQ_PRAYERS):
            cell,label,box=self.iq_fields[code]
            cell.grid(row=i//3,column=2-i%3 if ar else i%3,sticky="ew",padx=4)
            label.configure(text=name if ar else code,anchor=side)
            box.configure(values=["متوقف" if ar else "Off"]+[minute_text(n,self.language.get()) for n in IQ_VALUES[1:]],justify="right" if ar else "left")
            box.current(IQ_VALUES.index(self.iq_delay(code)))
            box.configure(state="disabled" if self.iq_auto.get() and code in IQ_AUTO else "readonly")

    def save_iqama(self,event=None):
        self.settings["iq_enabled"]=self.iq_enabled.get()
        for key,(_,_,box) in self.iq_fields.items():
            if not self.iq_auto.get() or key not in IQ_AUTO:
                self.settings["iq_minutes"][key]=IQ_VALUES[box.current()]
        self.update_next()

    def preview_iqama(self):
        now=self.now_for_location()
        options=[]
        for code,name in PRAYERS:
            key="Friday" if code=="Dhuhr" and self.is_friday() else code
            delay=self.iq_delay(key)
            if delay and code in self.timings:
                h,m=map(int,self.timings[code].split(":"))
                iq=now.replace(hour=h,minute=m,second=0,microsecond=0)+timedelta(minutes=delay)
                if iq>now:
                    options.append((iq,code,name))
        if options:
            iq,code,name=min(options)
        else:
            iq,code,name=now+timedelta(minutes=5),"Fajr","الفجر"
        self.show_alert(False,name,code,iqama=iq,preview_minutes=5)

    def check_iqama(self,now):
        if not self.committed["enabled"] or not self.committed["iq_enabled"]:
            return
        schedules=[(now.date(),self.timings)]
        if self.previous_times and self.previous_times[0]==now.date()-timedelta(days=1):
            schedules.append(self.previous_times)
        for day,times in schedules:
            for code,name in PRAYERS:
                if code not in times:
                    continue
                kind="Friday" if day.weekday()==4 and code=="Dhuhr" else code
                delay=self.active_delay(kind)
                if not delay:
                    continue
                h,m=map(int,times[code].split(":"))
                adhan=datetime.combine(day,datetime.min.time(),tzinfo=now.tzinfo).replace(hour=h,minute=m)
                iq=adhan+timedelta(minutes=delay)
                elapsed=(now-(iq-timedelta(minutes=5))).total_seconds()
                key=f"iqama:{day}:{code}"
                if 0<=elapsed<30 and key not in self.last_alerts:
                    self.last_alerts.add(key)
                    self.show_alert(delay == 5 and self.committed["adhan_enabled"], name, code, iqama=iq)


    def _build_adhkar_card(self, parent, make_field):
        bg, fg = self.colors["panel2"], self.colors["text"]
        card = self.dhikr_card = self._settings_card(parent,"adhkar","التذكير بالأذكار","Dhikr reminders")
        self.dhikr_title = self.cards["adhkar"][1]
        options = Frame(card, bg=bg)
        options.pack(fill=X, padx=18, pady=(0, 12))
        check_style = dict(bg=bg, fg=fg, activebackground=bg, activeforeground=fg,
                           selectcolor=bg, font=self._font(10), cursor="hand2", command=self.save_adhkar)
        self.dhikr_toggle = Checkbutton(options, variable=self.dhikr_enabled, **check_style)
        self.dhikr_sound_box = Checkbutton(options, variable=self.dhikr_sound, **check_style)
        self.dhikr_toggle.pack(side=RIGHT)
        self.dhikr_sound_box.pack(side=LEFT)
        form = Frame(card, bg=bg)
        form.pack(fill=X, padx=18)
        for col in (0, 1):
            form.grid_columnconfigure(col, weight=1, uniform="dhikr")
        interval, self.dhikr_interval_label = make_field(form)
        self.interval_box = ttk.Combobox(interval, textvariable=self.dhikr_interval,
                                         values=(*range(2, 21), 30, 60), style="Prayer.TCombobox")
        self.interval_box.pack(fill=X)
        duration, self.dhikr_duration_label = make_field(form)
        self.duration_box = ttk.Combobox(duration, state="readonly", style="Prayer.TCombobox")
        self.duration_box.pack(fill=X)
        self.settings_field_groups.append((form, [interval, duration]))
        for box in (self.interval_box, self.duration_box):
            box.bind("<MouseWheel>", self._settings_wheel)
            box.bind("<<ComboboxSelected>>", self.save_adhkar)
        self.interval_box.bind("<Return>", self.save_adhkar)
        self.interval_box.bind("<FocusOut>", self.save_adhkar)
        self.interval_box.bind("<KeyRelease>", self._interval_edited)
        bottom = Frame(card, bg=bg)
        bottom.pack(fill=X, padx=18, pady=(4, 16))
        self.dhikr_preview = Button(bottom, command=self.preview_adhkar, bg=self.colors["accent"],
                                    activebackground=self.colors["accent"], activeforeground=self.colors["on_accent"], relief="flat", fg=self.colors["on_accent"],
                                    font=self._font(11, True), cursor="hand2")
        self.dhikr_preview.pack(side=RIGHT, ipadx=20, ipady=6)
        self.dhikr_note = Label(bottom, bg=bg, fg=self.colors["muted"], font=self._font(9), wraplength=280)
        self.dhikr_note.pack(side=LEFT, padx=6)

    def choose_seconds(self, _event=None):
        self.settings["prayer_seconds"] = 5 + self.seconds_box.current()

    def adjust_volume(self, value):
        level = round(float(value))
        self.settings["adhan_volume"] = level
        self.volume_label.configure(text=f"{TEXT[self.language.get()]['volume']}  {level}%")
        if level == 0 and self.adhan_job is not None:
            self.stop_adhan()

    def persist_volume(self, _event=None):
        self.adjust_volume(self.volume_slider.get())

    def choose_audio(self, _event=None):
        self.stop_adhan()
        self.settings["at_sound"] = ("notes", "adhan", "silent")[max(0, min(2, self.sound_box.current()))]

    def stop_adhan(self):
        if self.adhan_job is not None:
            self.root.after_cancel(self.adhan_job)
            self.adhan_job = None
            winsound.PlaySound(None, 0)
        self.stop_audio.configure(state="disabled")

    def save_prayer_sound(self):
        if not self.prayer_sound.get():
            self.stop_adhan()
        self.settings["prayer_sound"] = bool(self.prayer_sound.get())

    def open_banner_settings(self):
        self.show_page("settings")
        self._toggle_card("prayers", True)
        self.root.update_idletasks()
        viewport = self.settings_canvas
        top = self.banner_controls.winfo_rooty() - self.settings_panel.winfo_rooty()
        offset = max(0, top - (viewport.winfo_height() - self.banner_controls.winfo_height()) // 2)
        viewport.yview_moveto(offset / max(1, self.settings_panel.winfo_height()))
        self.test_soon_button.focus_set()

    def open_adhkar(self):
        self.show_page("settings")
        self._toggle_card("adhkar", True)
        self.root.update_idletasks()
        self.settings_canvas.yview_moveto(max(0,self.cards["adhkar"][0].winfo_y()-4)/max(1,self.settings_panel.winfo_height()))
        self.dhikr_preview.focus_set()

    def _translate_adhkar(self, t, rtl):
        side, other = (RIGHT, LEFT) if rtl else (LEFT, RIGHT)
        anchor = "e" if rtl else "w"
        for widget, key in ((self.dhikr_title, "dhikr_title"), (self.dhikr_toggle, "dhikr_enabled"),
                            (self.dhikr_sound_box, "dhikr_sound"), (self.dhikr_interval_label, "dhikr_interval"),
                            (self.dhikr_duration_label, "dhikr_duration")):
            widget.configure(text=t[key], anchor=anchor)
        self.dhikr_toggle.pack_configure(side=side)
        self.dhikr_sound_box.pack_configure(side=other)
        self.dhikr_preview.configure(text=t["dhikr_preview"])
        self.dhikr_preview.pack_configure(side=side)
        self.dhikr_note.pack_configure(side=other)
        self.interval_box.configure(justify=side)
        seconds = [f"{n} " + (("ثوانٍ" if n <= 10 else "ثانية") if rtl else "seconds")
                   for n in range(5, 16)]
        self.duration_box.configure(values=seconds, justify=side)
        self.duration_box.current(self.settings["adhkar_seconds"] - 5)
        self._adhkar_note()

    def _interval_value(self):
        raw = self.dhikr_interval.get().strip()
        if raw.isdecimal() and len(raw) <= 4 and 1 <= int(raw) <= 1440:
            return int(raw)
        return None

    def _adhkar_note(self, waiting=False):
        valid = self._interval_value() is not None
        key = "dhikr_wait" if waiting else ("dhikr_saved" if valid else "dhikr_invalid")
        self.dhikr_note.configure(text=TEXT[self.language.get()][key],
                                  fg=self.colors["muted" if valid else "danger"])

    def _interval_edited(self, event):
        if event.keysym not in ("Return", "Tab", "Escape"):
            self.save_adhkar()

    def save_adhkar(self, _event=None):
        minutes = self._interval_value()
        if not minutes and self.dhikr_enabled.get() and not self.settings["adhkar_enabled"]:
            self.dhikr_enabled.set(False)
        values = dict(adhkar_minutes=minutes or self.settings["adhkar_minutes"],
                      adhkar_enabled=bool(self.dhikr_enabled.get()),
                      adhkar_seconds=5 + self.duration_box.current(),
                      adhkar_sound=bool(self.dhikr_sound.get()))
        self._adhkar_note()
        changed = {key for key, value in values.items() if self.settings[key] != value}
        if not changed:
            return
        self.settings.update(values)


    def _settings_wheel(self, event):
        canvas = self.settings_canvas if self.current_page == "settings" else self.main_canvas
        if event.delta:
            steps = max(1, abs(event.delta) // 120)
            canvas.yview_scroll(-steps if event.delta > 0 else steps, "units")
        return "break"

    def show_page(self, page: str):
        """Switch between the clean home screen and the separate settings screen."""
        self.current_page = "settings" if page == "settings" else "main"
        self._render_navigation()
        self.left_page.pack_forget()
        self.settings_page.pack_forget()
        if self.current_page == "settings":
            self.body.pack_configure(pady=0)
            self.settings_page.pack(fill=BOTH, expand=True)
            self.settings_canvas.yview_moveto(0)
            self.root.after_idle(self._layout_settings)
            if hasattr(self, "main_scrollbar"):
                self.main_scrollbar.place_forget()
        else:
            self.body.pack_configure(pady=12)
            self.left_page.pack_configure(side=LEFT, fill=BOTH, expand=True)
            self.left_page.pack(fill=BOTH, expand=True)
            if self.timings:
                self.update_next()
            if hasattr(self, "main_scrollbar"):
                self.main_scrollbar.place_forget()

    def _field(self, parent, key: str, variable: StringVar):
        label = Label(parent, text="", bg=self.colors["panel"], fg=self.colors["muted"], font=self._font(9), anchor="e")
        label.pack(fill=X, padx=22, pady=(0 if key == "city_label" else 12, 4))
        entry = Entry(parent, textvariable=variable, bg=self.colors["field"], fg=self.colors["text"], insertbackground=self.colors["text"], relief="flat", justify="right", font=self._font(10))
        entry.pack(fill=X, padx=22, ipady=7)
        setattr(self, key, label)

    def clock_label(self, code, lang):
        return format_clock(self.timings[code],lang) if code in self.timings else "—"

    def draw_main_canvas(self):
        if hasattr(self,"main_canvas"):
            home_view.paint(self,PRAYERS,TEXT)

    def filter_countries(self):
        ar = self.language.get() == "ar"
        query = "" if self.country_info() else self.country.get()
        entries = [(normalized(k),normalized(v),k,v) for v,k in COUNTRY_BY_API.items()]
        self.country_box["values"] = matches(entries, query, ar)

    def filter_cities(self):
        info = self.country_info()
        cities, rows, entries = directory(info.get("code"))
        query = self.city.get().strip()
        if query in cities or query in rows:
            query = ""
        self.city_box["values"] = matches(entries, query, self.language.get()=="ar")

    def update_city_options(self, event=None):
        info = self.country_info()
        cities, rows, entries = directory(info.get("code"))
        arabic = self.language.get() == "ar"
        current = self.city_api()
        if event is not None and getattr(self, "_chosen_country", None) != self.country_api():
            current = next(iter(rows), "")
        self._chosen_country = self.country_api()
        self.city.set(rows[current][0] if arabic and current in rows else current)
        self.city_box["values"] = list(cities if arabic else rows)
        self.filter_countries()
        self.update_zone()

    def request_location(self):
        """Ask for Windows location access, then populate the manual fields if available."""
        if Geolocator is None:
            messagebox.showinfo(self.root.title(),
                                "Automatic location is not available in this build. Enter your city and country manually.")
            return
        if not messagebox.askyesno(self.root.title(),
                                   "Allow Miqat to request your Windows location? You can change this later in Windows Settings."):
            return
        try:
            os.startfile("ms-settings:privacy-location")
        except OSError:
            pass
        self.location_button.configure(state="disabled")
        self.location_status.configure(text="Requesting your location…")
        threading.Thread(target=self._detect_location, daemon=True).start()

    async def _windows_position(self):
        access = await Geolocator.request_access_async()
        access_name = getattr(access, "name", str(access)).lower()
        if "allowed" not in access_name:
            raise PermissionError("Windows location access was not allowed")
        locator = Geolocator()
        position = await locator.get_geoposition_async()
        point = position.coordinate.point.position
        return float(point.latitude), float(point.longitude)

    def _detect_location(self):
        try:
            latitude, longitude = asyncio.run(self._windows_position())
            result = self._nearest_city(latitude, longitude)
            if not result:
                raise LookupError("No nearby city was found in the bundled city directory")
            self.root.after(0, lambda: self._apply_detected_location(*result))
        except Exception as exc:
            self.root.after(0, lambda: self._location_failed(str(exc)))

    def _nearest_city(self, latitude, longitude):
        best = None
        for info in COUNTRY_OPTIONS.values():
            api_country, code = info["api"], info["code"]
            for city, (_, point) in directory(code)[1].items():
                if not point:
                    continue
                lat, lon, _zone = point
                distance = (float(lat) - latitude) ** 2 + (float(lon) - longitude) ** 2
                if best is None or distance < best[0]:
                    best = distance, api_country, city, code
        return best[1:] if best else None

    def _apply_detected_location(self, country, city, code):
        self.settings["country"], self.settings["city"] = country, city
        self.country.set(COUNTRY_BY_API.get(country, country) if self.language.get() == "ar" else country)
        self.city.set(directory(code)[1].get(city, (city,))[0] if self.language.get() == "ar" else city)
        self._chosen_country = None
        self.update_city_options()
        self.update_zone()
        self.location_status.configure(text=f"Location found: {city}, {country}. Save to use it.")
        self.location_button.configure(state="normal")

    def _location_failed(self, error):
        self.location_status.configure(text="Location unavailable — enter a city and country manually.")
        self.location_button.configure(state="normal")
        messagebox.showwarning(self.root.title(),
                               "Miqat could not access your location. You can enter the city and country manually.\n\n" + error)

    def update_zone(self, event=None):
        key = (self.country_info().get("code") or "") + "|" + self.city_api()
        opts = REVIEW.get(key)
        self.zone_label.configure(text="المنطقة الزمنية · الخيار الأول مقترح" if self.language.get()=="ar" else "Time zone · recommended first")
        if self.zone_key == key:
            return
        self.zone_key = key
        self.zone_label.pack_forget()
        self.zone_box.pack_forget()
        if opts:
            self.zone_label.pack(fill=X, padx=18, pady=(8, 2))
            self.zone_box.configure(values=opts)
            saved = self.settings.get("zones", {}).get(key)
            self.zone_box.set(saved if saved in opts else opts[0])
            self.zone_box.pack(fill=X, padx=18)


    def is_friday(self) -> bool:
        return self.now_for_location().weekday() == 4

    def display_prayer_name(self, code: str, arabic_name: str, lang: str | None = None) -> str:
        lang = lang or self.language.get()
        if code == "Dhuhr" and self.is_friday():
            return "الجمعة" if lang == "ar" else "Jumu'ah"
        return arabic_name if lang == "ar" else code

    def country_info(self) -> dict:
        selected = self.country.get().strip()
        info = COUNTRY_OPTIONS.get(COUNTRY_BY_API.get(selected, selected))
        if info:
            return info
        q = normalized(selected)
        return next((v for k,v in COUNTRY_OPTIONS.items()
                     if q and q in (normalized(k), normalized(v["api"]))), {})

    def country_api(self) -> str:
        return self.country_info().get("api", self.country.get().strip())

    def city_api(self) -> str:
        city = self.city.get().strip()
        cities, rows, entries = directory(self.country_info().get("code"))
        if city in rows:
            return city
        if city in cities:
            return cities[city]
        q = normalized(city)
        # A partial query is only a filter query; it is not a valid API city.
        # The user must choose an exact result before Save & refresh accepts it.
        matches_for_query = [e for x, y, _a, e in entries if q and (q in x or q in y)]
        if matches_for_query:
            return ""
        # Preserve the existing manual-city capability when the entered name
        # is not present in the bundled directory at all.
        return city

    def method_key(self) -> str:
        selected = self.settings.get("method", CALCULATION_METHOD)
        return selected if selected in CALCULATION_METHODS else CALCULATION_METHOD

    def test_upcoming_alert(self):
        item = self.next_prayer()
        if item:
            code, ar_name, _target = item
            friday_stage = "الأذان الأول" if self.is_friday() and code == "Dhuhr" else None
            self.show_alert(False, ar_name, code, friday_stage=friday_stage, preview_minutes=self.lead_minutes)
        else:
            self.show_alert(False, preview_minutes=self.lead_minutes)

    def test_now_alert(self):
        item = self.next_prayer()
        if item:
            code, ar_name, _target = item
            friday_stage = "الأذان الثاني" if self.is_friday() and code == "Dhuhr" else None
            self.show_alert(True, ar_name, code, friday_stage=friday_stage)
        else:
            self.show_alert(True)

    def change_lead(self, _event=None):
        self.lead_minutes = LEAD_OPTIONS[self.lead_box.current()]

    def change_language(self, _event=None):
        lang = next(code for code, name in LANGUAGES.items() if name == self.language_box.get())
        self.language.set(lang)
        self.settings["language"] = lang
        self.apply_language()
        self.update_next()
        self.draw_schedule()

    def apply_language(self):
        lang = self.language.get()
        t = TEXT[lang]
        rtl = lang == "ar"
        self.language_box.set(LANGUAGES[lang])
        self.theme_box.configure(values=list(THEME_NAMES[lang].values()))
        self.theme_box.set(THEME_NAMES[lang][self.theme.get()])
        self.profile_box.configure(values=list(CALCULATION_METHODS))
        self.profile_box.set(self.settings.get("method", CALCULATION_METHOD))
        scale_names = {"auto": "Auto", "0.9": "90%", "1": "100%", "1.15": "115%", "1.3": "130%"}
        self.scale_box.configure(values=list(scale_names.values()))
        self.scale_box.set(scale_names.get(self.ui_scale, "Auto"))
        self.lead_box.configure(values=[minute_text(n, lang) for n in LEAD_OPTIONS])
        self.lead_box.set(minute_text(self.lead_minutes, lang))
        country = self.country_api()
        self.country_box.configure(values=list(COUNTRY_OPTIONS if rtl else COUNTRY_BY_API))
        self.country.set(COUNTRY_BY_API.get(country, country) if rtl else country)
        self.update_city_options()
        self.status.set(t[self.status_key])
        if not self.timings and self.status_key == "error":
            self.next_countdown.set(t["no_data"])
        self.root.title(t["title"])
        self.title_label.config(text=t["title"])
        location=self.settings["country"]
        town=self.settings["city"]
        if rtl:
            location=COUNTRY_BY_API.get(location,location)
            town=directory(COUNTRY_OPTIONS.get(location,{}).get("code"))[1].get(town,[town])[0]
        place=town+("، " if rtl else ", ")+location
        self.subtitle_label.config(text="")
        self.city_label.config(text=t["city"])
        self.country_label.config(text=t["country"])
        self.city_box.placeholder.configure(text="ابحث عن المدينة" if rtl else "Search city")
        self.country_box.placeholder.configure(text="ابحث عن الدولة" if rtl else "Search country")
        self.language_label.config(text=t["language"])
        self.theme_label.config(text=t["theme"])
        self.lead_label.config(text=t["lead"])
        self.reminder_enabled_box.config(text=t["reminder_enabled"])
        self.adhan_enabled_box.config(text=t["adhan_enabled"])
        self.enabled_box.config(text=t["enabled"])
        self.save_button.config(text="⟳   " + t["save_refresh"])
        self.reset_save_hint()
        self.test_soon_button.config(text=t["test_soon"])
        self.sound_toggle.config(text=t["prayer_sound"], anchor="e" if rtl else "w")
        self.at_label.config(text=t["at_sound"], anchor="e" if rtl else "w")
        if desktop.packaged():
            self.settings["at_sound"]="notes"
            self.sound_box.configure(state="disabled")
        self.sound_box.configure(values=t["sounds"], justify="right" if rtl else "left")
        self.sound_box.current({"notes": 0, "adhan": 1, "silent": 2}.get(self.settings["at_sound"], 0))
        self.volume_label.pack_configure(side=RIGHT if rtl else LEFT, before=self.volume_slider)
        self.adjust_volume(self.settings["adhan_volume"])
        self.seconds_label.config(text="مدة تنبيه دخول الوقت ومقطع الأذان" if rtl else "Prayer-time alert and adhan duration", anchor="e" if rtl else "w")
        self.seconds_box.configure(values=[f"{n} " + (("ثوانٍ" if n <= 10 else "ثانية") if rtl else "seconds") for n in range(5, 16)], justify="right" if rtl else "left")
        self.seconds_box.current(self.settings["prayer_seconds"] - 5)
        self.stop_audio.configure(text=t["stop_audio"], state="normal" if self.adhan_job else "disabled")
        self.stop_audio.pack_configure(side=LEFT if rtl else RIGHT)
        self.test_now_button.config(text=t["test_now"])
        for i, test in enumerate((self.test_soon_button, self.test_now_button)):
            col = 1-i if rtl else i
            test.grid(row=0, column=col, sticky="ew", ipady=7, padx=(4, 0) if col else (0, 4))
        self.minimize_button.config(text="العودة إلى النظرة العامة   →" if rtl else "←   Back to Overview")
        self.location_section.config(text="اختر دولتك ومدينتك لحساب أوقات الصلاة." if rtl else
                                     "Choose your country and city and see prayer times calculated accordingly.")
        self.location_button.configure(text="استخدام موقعي تلقائياً" if rtl else "Use my location automatically")
        self.location_button.pack(side=RIGHT if rtl else LEFT)
        self.location_credit.pack(side=LEFT if rtl else RIGHT)
        self.location_rows[2][2].config(text=t["method"] if lang != "en" else "Calculation profile")
        self.profile_box.set(self.settings.get("method", CALCULATION_METHOD))
        descriptions = (("ابحث عن دولتك واخترها.", "ابحث عن مدينتك واخترها.", "الطريقة المستخدمة لحساب أوقات الصلاة.")
                        if rtl else ("Search and select your country.", "Search and select your city.",
                                     "Method used to calculate prayer times."))
        for (_, _, label, desc, _), text in zip(self.location_rows, descriptions):
            label.configure(anchor="e" if rtl else "w")
            desc.configure(text=text, anchor="e" if rtl else "w", justify=RIGHT if rtl else LEFT)
        self.scale_label.config(text=("حجم الواجهة" if rtl else "Interface scale"))
        self.translate_offsets()
        for key in self.cards:
            self._render_card(key)
        self.note_label.config(text=t["api_note"])
        if hasattr(self,"desktop"): self.desktop.render()
        for key,ar,en in [
            ("counter","عرض الصلاة القادمة في شريط المهام","Show next prayer by the taskbar"),
            ("remaining","عرض الوقت المتبقي للصلاة القادمة","Show time remaining"),
            ("hide_full","إخفاء العداد عند ملء الشاشة","Hide during full-screen games and apps")]:
            self.flag_boxes[key].configure(text=ar if rtl else en,anchor="e" if rtl else "w")
        self.auto_box.configure(anchor="e" if rtl else "w",
            text="البحث تلقائيًا عن التحديثات وإشعاري عند توفرها" if rtl else "Check for updates automatically and notify me")
        self.translate_background(rtl)
        self.translate_iqama()
        self._translate_adhkar(t, rtl)
        anchor, side = ("e", RIGHT) if rtl else ("w", LEFT)


        for label in (self.location_section,
                       self.city_label, self.country_label, self.language_label,
                       self.theme_label, self.scale_label, self.lead_label, self.enabled_box,
                       self.reminder_enabled_box, self.adhan_enabled_box, self.status_label, self.note_label,
                       self.location_button, self.location_status):
            label.configure(anchor=anchor, justify=side)
        for box in (self.city_box, self.country_box,
                    self.language_box, self.theme_box, self.scale_box, self.lead_box, self.profile_box):
            box.configure(justify=side)
        self._render_navigation()
        self.root.after_idle(self._layout_settings)

    def _size_settings(self, _event=None):
        if self.current_page != "settings":
            return
        rtl = self.language.get() == "ar"
        side = LEFT if rtl else RIGHT
        width = self.settings_page.winfo_width()
        art = 390 if width >= 1050 else 280 if width >= 760 else 0
        if self.section == "prayers" and width - art < 600:
            art = 0
        if art:
            self.settings_visual.configure(width=art)
            self.settings_visual.pack(side=side, fill=Y, before=self.settings_content)
        else:
            self.settings_visual.pack_forget()
        for button, gap in ((self.save_button, 28), (self.minimize_button, 14)):
            button.master.configure(width=button.winfo_reqwidth()+18)
            button.master.pack(side=side, padx=(gap, 0) if rtl else (0, gap))
        self.save_hint.pack(side=RIGHT if rtl else LEFT, padx=28)
        self.status_label.pack(side=side, padx=10)
        self._layout_settings()

    def _paint_artwork(self, event):
        size = event.width, event.height
        if self._settings_visual_photo and size == (self._settings_visual_photo.width(), self._settings_visual_photo.height()):
            return
        if min(size) < 2:
            return
        if not hasattr(self, "_art_source"):
            asset = Path(__file__).with_name("Miqat-preferences-bg-v2.png")
            if not asset.exists():
                asset = Path(__file__).with_name("Miqat-preferences-bg.png")
            with Image.open(asset) as source:
                self._art_source = source.convert("RGB")
        # The mosque and crescent are on the far right of the landscape asset.
        art = ImageOps.fit(self._art_source, size, method=Image.Resampling.LANCZOS, centering=(1, .5))
        shade = Image.linear_gradient("L").rotate(90).resize(size).point(lambda v: 170 - v * .6)
        art.paste("#0B1D31", (0, 0, *size), shade)
        self._settings_visual_photo = ImageTk.PhotoImage(art, master=self.root)
        self.artwork.configure(image=self._settings_visual_photo)

    def _layout_settings(self, _event=None):
        canvas, panel = self.settings_canvas, self.settings_panel
        w, h = canvas.winfo_width(), canvas.winfo_height()
        if self.current_page != "settings" or w <= 1 or h <= 1:
            return
        rtl = self.language.get() == "ar"
        # Switch to the compact vertical rhythm before the Windows taskbar
        # leaves the page short; this keeps the footer and full card visible
        # on smaller desktop windows without introducing a scrollbar.
        compact = h < 650
        pad = max((w - PAGE_MAX_WIDTH)//2, 46 if w >= 760 else 28 if w >= 600 else 20)
        width = w - pad * 2
        mode = (width, compact, rtl)
        if self._settings_layout_mode != mode:
            self._settings_layout_mode = mode
            self.settings_quickbar.configure(padx=pad, pady=4)
            self.page_title.configure(font=self._ui_font(32 if compact else 40, True))
            self.at_label.pack_configure(pady=(2, 2) if compact else (10, 5))
            for label in (self.at_label, self.seconds_label):
                label.configure(font=self._ui_font(14 if compact else 15, True))
            self.page_title.pack_configure(padx=pad, pady=(0 if compact else 6, 0))
            self.settings_subtitle.configure(wraplength=width)
            self.settings_subtitle.pack_configure(padx=pad, pady=(4, 10 if compact else 30))
            self.card_slot.pack_configure(padx=pad)
            if self.location_tools.winfo_manager():
                self.location_tools.pack_configure(padx=pad)
            self.location_section.configure(wraplength=max(100, width-104))
            for label in (self.location_status, self.offset_note, self.note_label, self.iq_note, self.background_hint):
                label.configure(wraplength=max(100, width-48))
            for _, title, *_ in self.cards.values():
                title.configure(wraplength=max(120, width-106))
            stacked = width < 510
            field_width = 310 if width >= 680 else 240
            for row, copy, label, desc, field in self.location_rows:
                text_width = width - 78 - (0 if stacked else field_width + 22)
                for widget in (label, desc):
                    widget.configure(wraplength=max(80, text_width))
                row.columnconfigure(0, weight=int(stacked or not rtl))
                row.columnconfigure(1, weight=int(not stacked and rtl))
                copy.grid(row=0, column=0 if stacked else int(rtl), sticky="ew", padx=18,
                          pady=(16, 8 if stacked else 16))
                field.configure(width=field_width)
                field.grid(row=int(stacked), column=0 if stacked else int(not rtl), sticky="ew",
                           padx=18 if stacked else (18, 4) if rtl else (4, 18),
                           pady=(0, 16) if stacked else 17)
            paired = width >= 530
            for i, controls in enumerate((self.alert_controls, self.banner_controls)):
                col = (1-i if rtl else i) if paired else 0
                controls.grid(row=0 if paired else i, column=col, columnspan=1 if paired else 2,
                              sticky="new", padx=((6, 18) if col else (18, 6)) if paired else 18, pady=3)
            for box in (self.enabled_box, self.reminder_enabled_box, self.adhan_enabled_box,
                        self.sound_toggle, self.at_label, self.seconds_label):
                inset = 32 if box in (self.at_label, self.seconds_label) else 48
                box.configure(wraplength=max(100, (width//2 if paired else width)-inset))
            for form, blocks in self.settings_field_groups:
                for i, block in enumerate(blocks):
                    block.grid(row=i, column=0, columnspan=2, sticky="ew", pady=(0, 10))
        height = max(h, panel.winfo_reqheight())
        canvas.itemconfigure(self.settings_window, width=w, height=height)
        canvas.configure(scrollregion=(0, 0, w, height))
        # Keep the canvas clean like the Miqat design prototype. Scrolling
        # remains available through the canvas/wheel, but a default ttk bar
        # should not compete with the custom controls or artwork.
        self.settings_scrollbar.pack_forget()
        if height <= h:
            canvas.yview_moveto(0)

    def change_theme(self, _event=None):
        """Rebuild the compact UI with the selected light/dark palette."""
        names = THEME_NAMES[self.language.get()]
        theme_key = next(key for key, value in names.items() if value == self.theme_box.get())
        self.theme.set(theme_key)
        self.settings["theme"] = theme_key
        self.rebuild_ui()

    def change_scale(self, _event=None):
        selected = self.scale_box.get()
        self.ui_scale = {"Auto": "auto", "90%": "0.9", "100%": "1", "115%": "1.15", "130%": "1.3"}.get(selected, "auto")
        self.settings["ui_scale"] = self.ui_scale
        self._apply_ui_scale()
        self.rebuild_ui()

    def navigate(self):
        if self.current_page != "settings":
            self.show_page("settings")
            return
        # Discard edits without disturbing the active schedule.
        s = self.committed
        self.settings = deepcopy(s)
        for variable,key in ((self.city,"city"),(self.country,"country"),
                             (self.language,"language"),(self.theme,"theme"),(self.enabled,"enabled"),
                             (self.reminder_enabled, "reminder_enabled"),
                             (self.adhan_enabled, "adhan_enabled"),
                             (self.iq_auto,"iq_auto"),(self.iq_enabled,"iq_enabled"),
                             (self.prayer_sound,"prayer_sound"),(self.dhikr_enabled,"adhkar_enabled"),
                             (self.dhikr_sound,"adhkar_sound"),(self.dhikr_interval,"adhkar_minutes")):
            variable.set(s[key])
        self.auto_updates.set(s["auto_updates"])
        self.keep_running.set(s["keep_running"])
        self.autostart.set(bool(self.startup_original))
        self.lead_minutes = s["lead_minutes"]
        self.ui_scale = s.get("ui_scale", "auto")
        self._apply_ui_scale()
        for code, variable in self.offset_vars.items():
            variable.set(str(s.get("prayer_offsets", {}).get(code, 0)))
        self.current_page = "main"
        self.section = "location"
        self.rebuild_ui()

    def rebuild_ui(self):
        if hasattr(self,"desktop"):
            self.desktop.counter.stop()
        self.colors = dict(THEMES[self.theme.get()])
        self._close_banner()
        for child in list(self.root.winfo_children()):
            child.destroy()
        self._main_canvas_cache_key = None
        self._build_ui()
        self.apply_language()
        self.draw_schedule()
        self.update_next()

    def refresh(self):
        if self._interval_value() is None:
            self._toggle_card("adhkar",True)
            self.interval_box.focus_set()
            self._adhkar_note()
            return
        self.save_adhkar()
        try:
            prayer_offsets = self._read_prayer_offsets()
        except ValueError as exc:
            messagebox.showerror(self.root.title(), str(exc))
            return
        if self.country_api() != getattr(self, "_chosen_country", self.country_api()) and self.country_info():
            self.update_city_options(True)
        if not self.country_info() or not self.city_api():
            self.status.set(TEXT[self.language.get()]["no_data"])
            return
        if (self.settings["city"], self.settings["country"]) != (self.city_api(), self.country_api()):
            self.last_alerts.clear()
            self.previous_times = None
        self.update_zone()
        if self.zone_key in REVIEW:
            if self.settings.get("zones", {}).get(self.zone_key) != self.zone_box.get():
                self.last_alerts.clear()
            self.settings.setdefault("zones", {})[self.zone_key] = self.zone_box.get()
        self.settings.update({
            "keep_running": bool(self.keep_running.get()),
            "auto_updates": bool(self.auto_updates.get()),
            "city": self.city_api() or "Riyadh",
            "country": self.country_api() or "Saudi Arabia",
            "method": self.method_key(),
            "language": self.language.get(),
            "theme": self.theme.get(),
            "lead_minutes": self.lead_minutes,
            "reminder_enabled": bool(self.reminder_enabled.get()),
            "adhan_enabled": bool(self.adhan_enabled.get()),
            "enabled": bool(self.enabled.get()),
            "prayer_offsets": prayer_offsets,
            "ui_scale": self.ui_scale,
        })
        change_startup = self.startup_available and self.autostart.get() != bool(self.startup_original)
        if change_startup:
            command = desktop.startup_command() if self.autostart.get() else None
            try:
                desktop.set_startup_value(command)
            except OSError as exc:
                self._toggle_card("background", True)
                msg = "تعذّر تغيير التشغيل مع ويندوز" if self.language.get()=="ar" else "Unable to change Windows startup"
                messagebox.showerror(self.root.title(), f"{msg}\n{exc}")
                return
        try:
            save_settings(self.settings)
        except OSError as exc:
            if change_startup:
                try:
                    desktop.set_startup_value(self.startup_original)
                except OSError:
                    self.load_startup_state()
            messagebox.showerror(self.root.title(),str(exc))
            return
        if change_startup:
            self.startup_original = command
        old=self.committed
        self.committed=deepcopy(self.settings)
        if hasattr(self, "desktop"):
            self.desktop.preferences_changed(old)
        if any(old[k]!=self.committed[k] for k in ("adhkar_enabled","adhkar_minutes")):
            self.dhikr_schedule.restart(self.committed)
        if not self.committed["adhkar_enabled"] and self.banner_kind=="adhkar":
            self._close_banner()
        changed=any(old.get(k)!=self.committed.get(k) for k in ("city","country","method","zones","prayer_offsets"))
        self.apply_language()
        self.save_hint.configure(text="تم حفظ الإعدادات ✓" if self.language.get()=="ar" else "Settings saved ✓")
        self.root.after(2000, self.reset_save_hint)
        if changed or not self.timings:
            self.tomorrow = self.previous_times = None
            self.timings, self.date_info = {}, {}
            if hasattr(self,"desktop"):
                self.desktop.counter.refresh()
            self.status_key="loading"
            self.status.set(TEXT[self.language.get()]["loading"])
            self.fetch_today()
        else:
            self.update_next()

    def reset_save_hint(self):
        self.save_hint.configure(text="تُطبّق التغييرات عند الحفظ." if self.language.get()=="ar" else "Changes are applied when you save.")

    def fetch_today(self):
        self.fetch_date = self.now_for_location().date()
        self.retry_at = None
        self.loading = True
        self.request_id=getattr(self,"request_id",0)+1
        threading.Thread(target=self._fetch_timings,args=(self.request_id,self.committed),daemon=True).start()

    def _fetch_timings(self,request_id,settings):
        try:
            country, city = settings["country"], settings["city"]
            code = COUNTRY_OPTIONS.get(COUNTRY_BY_API.get(country), {}).get("code")
            point = directory(code)[1].get(city, (None, None))[1]
            params = {"method": CALCULATION_METHODS.get(settings.get("method"), CALCULATION_METHOD_ID)}
            endpoint = API_ROOT
            day = self.fetch_date
            if point:
                lat, lon, zone = point
                key = code + "|" + city
                saved = settings.get("zones", {}).get(key)
                if saved in REVIEW.get(key, []):
                    zone = saved
                day = datetime.now(ZoneInfo(zone)).date()
                endpoint = API_ROOT.replace("timingsByCity", "timings")
                params.update(latitude=lat, longitude=lon, timezonestring=zone)
            else:
                params.update(city=city, country=country)
            for attempt in range(2):
                data, values, estimated = fetch_day(endpoint, params, day)
                tz = ZoneInfo(zone if point else data["meta"]["timezone"])
                local_day = datetime.now(tz).date()
                if local_day == day:
                    break
                day = local_day
            else:
                raise ValueError("Local date changed twice")
            def accept():
                if request_id != self.request_id:
                    return
                self.estimated=estimated
                self.timezone=tz
                self.fetch_date=day
                self.date_info=data.get("date") or {}
                self.base_timings=values
                self.timings=self._apply_prayer_offsets(values, settings)
                self._data_ready()
            if not self.closing:
                self.root.after(0,accept)
                # Prime the next local day once for both the home view and the counter.
                try:
                    future=day+timedelta(days=1)
                    result=fetch_day(endpoint,params,future)
                    result = (result[0], self._apply_prayer_offsets(result[1], settings), result[2])
                    def cache():
                        if request_id==self.request_id:
                            self.tomorrow=(future,result)
                    if not self.closing:
                        self.root.after(0,cache)
                except Exception:
                    pass
        except Exception as exc:
            if self.closing:
                return
            error_text=str(exc)
            self.root.after(0,lambda: self._data_failed(error_text) if request_id==self.request_id else None)

    def _data_ready(self):
        self.loading = False
        self.status_key = "ready"
        self.status.set(TEXT[self.language.get()]["ready"])
        self.draw_schedule()
        self.update_next()

    def _data_failed(self, _error: str):
        self.retry_at = time.monotonic() + 60
        if self.timings and self.fetch_date==self.now_for_location().date():
            self._data_ready()
            return
        self.loading = False
        self.timings = {}
        self.status_key = "error"
        self.status.set(TEXT[self.language.get()]["error"])
        self.next_name.set("—")
        self.next_time.set("—")
        self.next_countdown.set(TEXT[self.language.get()]["no_data"])
        self.date_info = {}
        self.draw_schedule()

    def draw_schedule(self):
        if hasattr(self, "main_canvas"):
            self.draw_main_canvas()

    def now_for_location(self):
        return datetime.now(self.timezone)

    def active_delay(self,key):
        if self.committed["iq_auto"] and key in IQ_AUTO:
            return IQ_AUTO[key]
        return self.committed["iq_minutes"][key]

    def iq_delay(self, key):
        if self.iq_auto.get() and key in IQ_AUTO:
            return IQ_AUTO[key]
        return self.settings["iq_minutes"][key]

    def change_iq_mode(self):
        self.settings["iq_auto"]=self.iq_auto.get()
        self.translate_iqama()
        self.update_next()

    def target_clock(self, target):
        return format_clock(target.strftime('%H:%M'),self.language.get())

    def iq_clock(self, code, now):
        if code not in self.timings:
            return "—"
        key="Friday" if code=="Dhuhr" and now.weekday()==4 else code
        delay=self.iq_delay(key)
        if not delay:
            return "—"
        h,m=map(int,self.timings[code].split(":"))
        target=now.replace(hour=h,minute=m,second=0,microsecond=0)+timedelta(minutes=delay)
        return format_clock(target.strftime("%H:%M"),self.language.get())

    def home_event(self, now):
        # Keep the adhan schedule separate from the visible countdown.
        candidates=[]
        schedules=[(now.date(),self.timings)]
        if self.previous_times and self.previous_times[0]==now.date()-timedelta(days=1):
            schedules.append(self.previous_times)
        for day,times in schedules:
            for code,ar in PRAYERS:
                if code not in times:
                    continue
                hour,minute=map(int,times[code].split(":"))
                start=datetime.combine(day,datetime.min.time(),tzinfo=now.tzinfo).replace(hour=hour,minute=minute)
                kind="Friday" if code=="Dhuhr" and day.weekday()==4 else code
                # Salatuk keeps the most recent prayer as the active prayer
                # for a short window, so users can see how long ago adhan was.
                if start <= now < start + timedelta(minutes=30):
                    candidates.append((start, code, ar, start))
        if candidates:
            start,code,ar,end=max(candidates)
            return (code,self.display_prayer_name(code,ar),end),start
        return self.next_prayer(),None


    def counter_rows(self):
        return [(k,self.display_prayer_name(k,n),format_clock(self.timings[k],self.language.get()))
                for k,n in PRAYERS if k in self.timings]

    def next_prayer(self):
        if not self.timings:
            return None
        now = self.now_for_location()
        for code, ar_name in PRAYERS:
            if code not in self.timings:
                continue
            hour, minute = map(int, self.timings[code].split(":")[:2])
            candidate = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
            if candidate > now:
                return code, self.display_prayer_name(code, ar_name), candidate
        code, ar_name = next(pair for pair in PRAYERS if pair[0] in self.timings)
        tomorrow = now + timedelta(days=1)
        times=self.tomorrow[1][1] if self.tomorrow and self.tomorrow[0]==tomorrow.date() else self.timings
        hour, minute = map(int, times[code].split(":")[:2])
        return code, self.display_prayer_name(code, ar_name), tomorrow.replace(hour=hour, minute=minute, second=0, microsecond=0)

    def update_next(self):
        item, iq_start = self.home_event(self.now_for_location())
        if not item:
            return
        code, ar_name, target = item
        lang = self.language.get()
        now = self.now_for_location()
        if iq_start is not None:
            self.next_name.set(ar_name)
            self.next_time.set(format_clock(target.strftime("%H:%M"), lang))
            elapsed = max(0, int((now - iq_start).total_seconds()))
            self.next_countdown.set(self.format_elapsed(elapsed, lang))
        else:
            self.next_name.set(ar_name)
            self.next_time.set(format_clock(target.strftime("%H:%M"), lang))
            delta = target - now
            self.next_countdown.set(self.format_remaining(int(delta.total_seconds()), lang))
        if hasattr(self, "main_canvas"):
            self.draw_main_canvas()

    @staticmethod
    def format_elapsed(total_seconds: int, lang: str) -> str:
        minutes = max(0, total_seconds) // 60
        if lang == "ar":
            return f"Ù…Ù†Ø° {minute_text(minutes, lang)}"
        return f"{minutes} minute{'s' if minutes != 1 else ''} ago"

    @staticmethod
    def format_remaining(total_seconds: int, lang: str) -> str:
        """Show the remaining time as hours and minutes, without seconds."""
        total_seconds = max(0, total_seconds)
        hours, remainder = divmod(total_seconds, 3600)
        minutes = remainder // 60
        if lang == "ar":
            parts = []
            if hours:
                if hours == 1:
                    hour_text = "ساعة"
                elif hours == 2:
                    hour_text = "ساعتان"
                elif hours <= 10:
                    hour_text = f"{hours} ساعات"
                else:
                    hour_text = f"{hours} ساعة"
                parts.append(hour_text)
            if minutes or not parts:
                parts.append(minute_text(minutes, lang))
            return f"{TEXT[lang]['remaining']}: " + " و ".join(parts)
        parts = []
        if hours:
            parts.append("1 hour" if hours == 1 else f"{hours} hours")
        if minutes or not parts:
            parts.append(minute_text(minutes, lang))
        return f"{TEXT[lang]['remaining']}: " + " and ".join(parts)

    def tick(self):
        today = self.now_for_location().date()
        if not self.loading and (today != self.fetch_date or
                                 (self.retry_at is not None and time.monotonic() >= self.retry_at)):
            if today != self.fetch_date:
                self.previous_times = (self.fetch_date, self.timings.copy())
                self.timings = {}
                self.date_info = {}
                self.last_alerts.clear()
                if self.tomorrow and self.tomorrow[0]==today:
                    data,self.timings,self.estimated=self.tomorrow[1]
                    self.date_info=data.get("date") or {}
                    self.tomorrow=None
                    self.draw_schedule()
            self.fetch_today()
        if self.root.state() not in ("withdrawn","iconic") and self.current_page=="main":
            self.update_next()
        if hasattr(self,"desktop") and self.committed["counter"]:
            self.desktop.counter.tick()
        self.scheduled_alert=True
        if self.committed["enabled"] and self.timings:
            now = self.now_for_location()
            friday = self.is_friday()
            remind = self.committed["reminder_enabled"]
            at_time = self.committed["adhan_enabled"]
            for code, ar_name in PRAYERS:
                hour, minute = map(int, self.timings[code].split(":")[:2])
                target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
                display_name = self.display_prayer_name(code, ar_name)
                kind = "Friday" if friday and code=="Dhuhr" else code
                combined = self.committed["iq_enabled"] and self.active_delay(kind) == 5
                if friday and code == "Dhuhr":
                    first_target = target - timedelta(minutes=FRIDAY_FIRST_ADHAN_MINUTES)
                    if remind and abs((now - first_target).total_seconds()) <= 1:
                        key = f"friday-first:{now.date()}"
                        if key not in self.last_alerts:
                            self.last_alerts.add(key)
                            self.show_alert(False, display_name, code, friday_stage="الأذان الأول")
                    if at_time and not combined and abs((now - target).total_seconds()) <= 1:
                        key = f"friday-second:{now.date()}"
                        if key not in self.last_alerts:
                            self.last_alerts.add(key)
                            self.show_alert(True, display_name, code, friday_stage="الأذان الثاني")
                    continue
                if at_time and not combined and abs((now - target).total_seconds()) <= 1:
                    key = f"now:{now.date()}:{code}"
                    if key not in self.last_alerts:
                        self.last_alerts.add(key)
                        self.show_alert(True, display_name, code)
                if not remind:
                    continue
                lead_target = target - timedelta(minutes=int(self.committed["lead_minutes"]))
                if abs((now - lead_target).total_seconds()) <= 1:
                    key = f"soon:{now.date()}:{code}"
                    if key not in self.last_alerts:
                        self.last_alerts.add(key)
                        self.show_alert(False, display_name, code)
        self.check_iqama(self.now_for_location())
        self.scheduled_alert=False
        if self.dhikr_schedule.ready() and self.active_banner is None:
            self._show_adhkar()
            self.dhikr_schedule.restart(self.committed)
        self.root.after(1000, self.tick)

    def preview_adhkar(self):
        if self.banner_kind == "prayer":
            self._adhkar_note(waiting=True)
            return
        self._show_adhkar(preview=True)

    def _show_adhkar(self, preview=False):
        lang = self.language.get()
        overlay, canvas = self._new_banner("preview" if preview else "adhkar", adhkar.WIDTH, adhkar.HEIGHT)
        prefs=self.settings if preview else self.committed
        adhkar.draw_banner(canvas, self.dhikr_schedule.phrase(lang), lang)
        self._slide_banner(overlay, adhkar.WIDTH, adhkar.HEIGHT, prefs["adhkar_seconds"] * 1000)
        if prefs["adhkar_sound"] and winsound and self.adhan_job is None:
            threading.Thread(target=reminder_audio.play, args=(winsound, "adhkar"), daemon=True).start()

    @staticmethod
    def _rounded_box(canvas: Canvas, x1: int, y1: int, x2: int, y2: int, radius: int, fill: str, outline: str = "", width: int = 1):
        """Draw a rounded rectangle using Canvas primitives (no extra packages)."""
        radius = min(radius, max(1, (x2 - x1) // 2), max(1, (y2 - y1) // 2))
        canvas.create_rectangle(x1 + radius, y1, x2 - radius, y2, fill=fill, outline=outline, width=width)
        canvas.create_rectangle(x1, y1 + radius, x2, y2 - radius, fill=fill, outline=outline, width=width)
        for box, start in (
            ((x1, y1, x1 + radius * 2, y1 + radius * 2), 90),
            ((x2 - radius * 2, y1, x2, y1 + radius * 2), 0),
            ((x1, y2 - radius * 2, x1 + radius * 2, y2), 180),
            ((x2 - radius * 2, y2 - radius * 2, x2, y2), 270),
        ):
            canvas.create_arc(*box, start=start, extent=90, fill=fill, outline=outline, width=width)

    def _close_banner(self):
        overlay = self.active_banner
        if overlay is None:
            return
        self.active_banner = None
        self.banner_kind = None
        if overlay.slide_job:
            overlay.after_cancel(overlay.slide_job)
        if self.adhan_job is not None:
            self.stop_adhan()
        overlay.destroy()
        self._adhkar_note()

    def _new_banner(self, kind, width, height):
        self._close_banner()
        overlay = Toplevel(self.root)
        overlay.withdraw()
        overlay.overrideredirect(True)
        overlay.attributes("-topmost", True)
        self.active_banner = overlay
        self.banner_kind = kind
        overlay.slide_job = None
        canvas_bg = "#010203"
        try:
            overlay.attributes("-transparentcolor", canvas_bg)
        except Exception:
            canvas_bg = "#09111f"
        overlay.configure(bg=canvas_bg)
        canvas = Canvas(overlay, width=width, height=height, bg=canvas_bg, highlightthickness=0, bd=0)
        canvas.pack(fill=BOTH, expand=True)
        return overlay, canvas

    def show_alert(self, is_now: bool, prayer_ar: str | None = None, prayer_en: str | None = None,
                   friday_stage: str | None = None, preview_minutes: int | None = None, iqama=None):
        """Show a polished top banner that slides down and retracts upward."""
        lang = self.language.get()
        if not prayer_ar:
            prayer_ar = "الصلاة" if lang == "ar" else "Prayer"
            prayer_en = "Prayer"
        duration = minute_text(preview_minutes or int(self.settings["lead_minutes"]), lang)
        prayer = self.display_prayer_name(prayer_en, prayer_ar, lang) if prayer_en else prayer_ar
        overlay, canvas = self._new_banner("prayer", glass_banner.WIDTH, glass_banner.HEIGHT)
        try:
            overlay.attributes("-alpha", 0.96)
            hhmm = self.timings.get(prayer_en)
            if hhmm and friday_stage == "الأذان الأول":
                first = datetime.strptime(hhmm, "%H:%M") - timedelta(minutes=FRIDAY_FIRST_ADHAN_MINUTES)
                hhmm = first.strftime("%H:%M")
            if iqama is not None:
                hhmm=iqama.strftime("%H:%M")
                headline=f"باقي ٥ دقائق على إقامة {prayer}" if lang=="ar" else f"{prayer} iqamah in 5 minutes"
                if is_now:
                    headline=f"أذان {prayer} · الإقامة بعد ٥ دقائق" if lang=="ar" else f"{prayer} now · Iqamah in 5 min"
            elif friday_stage:
                stage = "First adhan" if friday_stage == "الأذان الأول" else "Second adhan"
                headline = f"{friday_stage} لصلاة الجمعة" if lang == "ar" else f"Jumu'ah · {stage}"
            elif lang == "ar":
                name = f"صلاة {prayer}" if prayer_en != "Prayer" else "الصلاة"
                headline = f"حان الآن وقت {name}" if is_now else f"تبقّى على {name} {duration}"
            else:
                headline = f"It's time for {prayer}" if is_now else f"{prayer} in {duration}"
            subline = format_clock(hhmm, lang) if hhmm else ("معاينة" if lang == "ar" else "Preview")
            if iqama is not None:
                subline=("الإقامة " if lang=="ar" else "Iqamah ")+subline
                if preview_minutes:
                    subline+= " · تجربة" if lang=="ar" else " · Preview"
            if getattr(self, "estimated", False) and self.timings:
                subline += " · تقديري" if lang == "ar" else " · Estimated"
            progress = glass_banner.draw(canvas, is_now, lang, headline, subline,
                                         hhmm or self.now_for_location().strftime("%H:%M"))
        except (OSError, ValueError, TclError):
            self._close_banner()
            return
        self._start_prayer_banner(overlay, is_now, glass_banner.WIDTH, glass_banner.HEIGHT, progress)

    def _start_prayer_banner(self, overlay, is_now, width, height, progress=None):
        prefs=self.committed if getattr(self,"scheduled_alert",False) else self.settings
        seconds = prefs["prayer_seconds"] if is_now else 5
        if winsound and prefs["prayer_sound"] and prefs.get("at_sound") != "silent":
            self.stop_adhan()
            cue = "now" if is_now else "soon"
            if is_now and prefs["at_sound"] == "adhan":
                try:
                    level = prefs["adhan_volume"]
                    if level == 0:
                        self._slide_banner(overlay, width, height, seconds * 1000, progress)
                        return
                    clip = Path(self.audio_folder.name) / f"{seconds}.wav"
                    reminder_audio.scale_clip(glass_banner.ASSETS / "adhan_audio" / clip.name, clip, level)
                    winsound.PlaySound(str(clip),
                                       winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
                    self.adhan_job = self.root.after(seconds * 1000, self.stop_adhan)
                    self.stop_audio.configure(state="normal")
                except (OSError, RuntimeError):
                    pass
            if self.adhan_job is None:
                threading.Thread(target=reminder_audio.play, args=(winsound, cue), daemon=True).start()
        self._slide_banner(overlay, width, height, seconds * 1000, progress)

    def _slide_banner(self, overlay, width, height, hold_ms, update_progress=None):
        screen_width = overlay.winfo_screenwidth()
        x = (screen_width - width) // 2
        y_end = 18
        y_start = -height - 14
        overlay.geometry(f"{width}x{height}+{x}+{y_start}")
        overlay.deiconify()

        def move_to(y: int):
            overlay.geometry(f"{width}x{height}+{x}+{y}")

        def ease_out(progress: float) -> float:
            return 1 - (1 - progress) ** 3

        def slide_in(step: int = 0):
            total = 16
            progress = min(1.0, step / total)
            move_to(round(y_start + (y_end - y_start) * ease_out(progress)))
            if step < total:
                overlay.slide_job = overlay.after(16, lambda: slide_in(step + 1))
            elif update_progress:
                hold_until(time.monotonic() + hold_ms / 1000)
            else:
                overlay.slide_job = overlay.after(hold_ms, slide_out)

        def hold_until(deadline):
            remaining_ms = max(0, (deadline - time.monotonic()) * 1000)
            update_progress(min(1.0, remaining_ms / hold_ms))
            if remaining_ms:
                overlay.slide_job = overlay.after(min(32, math.ceil(remaining_ms)), hold_until, deadline)
            else:
                slide_out()

        def slide_out(step: int = 0):
            total = 12
            progress = min(1.0, step / total)
            move_to(round(y_end + (y_start - y_end) * ease_out(progress)))
            if step < total:
                overlay.slide_job = overlay.after(16, lambda: slide_out(step + 1))
            else:
                overlay.slide_job = None
                self._close_banner()

        slide_in()

    def close(self):
        if self.closing:
            return
        self.closing = True
        self.request_id = getattr(self,"request_id",0)+1
        # Exit must end the Tk loop even if a clip is locked or a window is already gone.
        self.root.quit()
        try:
            if hasattr(self,"desktop"):
                self.desktop.stop()
            for cleanup in (self.stop_adhan, self._close_banner, self.audio_folder.cleanup):
                try:
                    cleanup()
                except (OSError, RuntimeError, TclError):
                    pass
        finally:
            try:
                self.root.destroy()
            except TclError:
                pass


if __name__ == "__main__":
    start_hidden = "--background" in sys.argv[1:]
    event = desktop.instance(activate=not start_hidden)
    if event is None:sys.exit(0)
    if not desktop.packaged():
        desktop.ct.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Miqat.Desktop")
    root = Tk()
    app = PrayerDesk(root, start_hidden=start_hidden)
    app.desktop=desktop.Desktop(app,event)
    if "--prayer-style" in sys.argv:
        root.after(300, app.open_banner_settings)
    elif "--iqama" in sys.argv:
        def open_iqama():
            app.show_page("settings")
            app._toggle_card("iqama", True)
        root.after(300, open_iqama)
    elif "--location" in sys.argv:
        root.after(300, lambda: app.show_page("settings"))
    elif "--adhkar" in sys.argv:
        root.after(300, app.open_adhkar)
    root.mainloop()


