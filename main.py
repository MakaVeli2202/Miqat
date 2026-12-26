from __future__ import annotations

import ctypes
import json
from copy import deepcopy
import asyncio
import math
import prayer_calendar
import os
import sys
import time
import tempfile
import threading
import urllib.parse
import urllib.request
import wave
from datetime import datetime, timedelta
from pathlib import Path
from tkinter import BOTH, LEFT, RIGHT, X, Y, BooleanVar, StringVar, Tk, Toplevel, Canvas, Frame, Label, Button, Entry, Listbox, Checkbutton, messagebox
from tkinter import TclError, filedialog, ttk
from zoneinfo import ZoneInfo
import adhkar
import home_view
import scenes
import preferences_ui as pref
from preferences_ui import RoundedPanel
from ui_text import tr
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


APP_DIR = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "PrayerDesk"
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
CLIP_SECONDS = tuple(range(5, 16))
NOTIFICATION_SECONDS = CLIP_SECONDS + (20, 30, 45, 60)


def seconds_text(n, lang):
    return f"{n} " + tr(lang, "seconds", "ثوانٍ" if n <= 10 else "ثانية", "secondes", "Sekunden")


LEAD_OPTIONS = (5, 10, 15, 20, 30)
THEME_NAMES = {lang: {"dark": tr(lang, "Midnight", "ليلي", "Nuit", "Dunkel"),
                      "light": tr(lang, "Light", "نهاري", "Clair", "Hell")} for lang in LANGUAGES}
METHOD_LABELS = {
    3: ("رابطة العالم الإسلامي", "Ligue islamique mondiale", "Islamische Weltliga"),
    4: ("جامعة أم القرى، مكة", "Université Oumm al-Qoura, La Mecque", "Umm-al-Qura-Universität, Mekka"),
    1: ("جامعة العلوم الإسلامية، كراتشي", "Université des sciences islamiques, Karachi", "Universität für islamische Wissenschaften, Karatschi"),
    2: ("الجمعية الإسلامية لأمريكا الشمالية", "Société islamique d’Amérique du Nord", "Islamische Gesellschaft Nordamerikas"),
    5: ("الهيئة المصرية العامة للمساحة", "Autorité égyptienne de topographie", "Ägyptische Vermessungsbehörde"),
    7: ("معهد الجيوفيزياء، جامعة طهران", "Institut de géophysique de Téhéran", "Institut für Geophysik, Universität Teheran"),
    8: ("منطقة الخليج", "Région du Golfe", "Golfregion"),
    9: ("الكويت", "Koweït", "Kuwait"),
    10: ("قطر", "Qatar", "Katar"),
    11: ("سنغافورة", "Singapour", "Singapur"),
    13: ("ديانت، تركيا", "Diyanet, Turquie", "Diyanet, Türkei"),
}

PRAYERS = [
    ("Fajr", "الفجر"),
    ("Dhuhr", "الظهر"),
    ("Asr", "العصر"),
    ("Maghrib", "المغرب"),
    ("Isha", "العشاء"),
]
DISPLAY_PRAYERS = [PRAYERS[0], ("Sunrise", "الشروق"), *PRAYERS[1:]]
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
        "current": "الصلاة الحالية",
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
        "api_note": "Times depend on the selected calculation method and can be adjusted.",
    },
}

TEXT["fr"] = {**TEXT["en"], "title": "Miqat", "subtitle": "Rappels discrets avant et pendant la prière", "home": "Aperçu",
               "location": "Emplacement", "city": "Ville", "country": "Pays",
               "city_hint": "Ville · saisir pour rechercher", "country_hint": "Pays · saisir pour rechercher", "method": "Méthode de calcul",
               "language": "Langue", "theme": "Apparence", "save_refresh": "Enregistrer et actualiser",
               "next": "Prochaine prière", "schedule": "Programme du jour", "settings": "Paramètres",
               "lead": "Délai du rappel",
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
               "lead": "Vorlaufzeit",
               "reminder_enabled": "Erinnerung vor dem Gebet", "adhan_enabled": "Zur Gebetszeit",
               "at_sound": "Adhan / Benachrichtigungston", "prayer_sound": "Gebetstöne abspielen",
                "enabled": "Gebetsbenachrichtigungen aktiviert",
               "ready": "Bereit", "loading": "Gebetszeiten werden aktualisiert…", "error": "Gebetszeiten konnten nicht geladen werden",
               "no_data": "Stadt und Land eingeben und speichern.", "api_note": "Die Zeiten hängen von der gewählten Berechnungsmethode ab und können angepasst werden.",
               "test_soon": "Nächste Erinnerung testen", "test_now": "Gebetserinnerung testen"}

TEXT["fr"].update(
    current="Prière en cours", settings_location_section="Recherche manuelle ou localisation Windows ▾",
    settings_notifications_section="Apparence et rappels", today="Date du jour", hijri="Hégirien",
    gregorian="Grégorien", dhikr_title="Rappels de dhikr", dhikr_enabled="Activer les rappels automatiques",
    dhikr_sound="Son doux", dhikr_interval="Intervalle en minutes · choisir ou saisir une valeur",
    dhikr_duration="Durée d’affichage", dhikr_preview="Tester le rappel de dhikr",
    dhikr_saved="Enregistrez pour appliquer les modifications", dhikr_invalid="Saisissez un entier de 1 à 1 440 minutes",
    dhikr_wait="Réessayez après l’alerte de prière", sounds=("Carillon", "Adhan court", "Silencieux"),
    volume="Volume de l’adhan", stop_audio="Arrêter l’adhan", remaining="Temps restant",
    at="Heure", soon_title="La prière approche", now_title="Alerte de prière")
TEXT["de"].update(
    current="Aktuelles Gebet", settings_location_section="Manuell suchen oder Windows-Standort anfragen ▾",
    settings_notifications_section="Darstellung und Erinnerungen", today="Heutiges Datum", hijri="Hidschri",
    gregorian="Gregorianisch", dhikr_title="Dhikr-Erinnerungen", dhikr_enabled="Automatische Erinnerungen aktivieren",
    dhikr_sound="Sanfter Klang", dhikr_interval="Abstand in Minuten auswählen oder eingeben",
    dhikr_duration="Anzeigedauer", dhikr_preview="Dhikr-Erinnerung testen",
    dhikr_saved="Zum Übernehmen speichern", dhikr_invalid="Ganze Zahl von 1 bis 1440 Minuten eingeben",
    dhikr_wait="Nach dem Gebetshinweis erneut versuchen", sounds=("Hinweiston", "Kurzer Adhan", "Stumm"),
    volume="Adhan-Lautstärke", stop_audio="Adhan stoppen", remaining="Verbleibende Zeit",
    at="Uhrzeit", soon_title="Die Gebetszeit naht", now_title="Gebetshinweis")

SECTIONS = {
    "reminders": ("prayers", "iqama", "adhkar"),
    "desktop": ("taskbar", "background"),
    "settings": ("location", "offsets", "appearance"),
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
    "dark": {
        "switch": "#96703D", "switch_off": "#696969",
        "rail": "#141414", "page": "#0B0B0B", "card": "#1C1C1C", "row": "#242424",
        "row_border": "#414141", "footer": "#101010",
        "bg": "#0B0B0B", "panel": "#141414", "panel2": "#262626",
        "field": "#101010", "border": "#484848", "text": "#F5F5F5",
        "muted": "#BABABA", "accent": "#E4C493", "on_accent": "#101010",
        "accent2": "#D8BA82", "selection": "#584834", "highlight": "#373737",
        "warning": "#D8BA82", "danger": "#D98F91",
    },
    "light": {
        "rail": "#FFFFFF", "page": "#F6F4F0", "card": "#FFFFFF", "row": "#F6F4F1",
        "row_border": "#E3DDD5", "footer": "#FFFFFF", "switch": "#79552F", "switch_off": "#708493",
        "bg": "#F6F4F0", "panel": "#FFFFFF", "panel2": "#EFEAE4",
        "field": "#FAFBFC", "border": "#D3D9E1", "text": "#1E2936",
        "muted": "#625E59", "accent": "#79552F", "on_accent": "#FFFFFF",
        "accent2": "#815B23", "selection": "#66492D", "highlight": "#E9EFF5",
        "warning": "#8A6A31", "danger": "#A85F5F",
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
        "calculation_auto": True,
        "school": 0,
        "latitudeAdjustmentMethod": 3,
        "tune": dict.fromkeys(prayer_calendar.TUNE, 0),
        "prayer_audio": dict.fromkeys(prayer_calendar.PRAYERS, "default"),
        "prayer_reminders": dict.fromkeys(prayer_calendar.PRAYERS),
        "full_adhan_file": "",
        "windows_toasts": True,
        "coordinates": {},
        "language": "en",
        "theme": "dark",
        "ui_scale": "1",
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
        "prayer_notification_seconds": 6,
        "adhkar_enabled": False,
        "adhkar_sound": False,
        "adhkar_minutes": 30,
        "adhkar_seconds": 8,
    }
    try:
        saved = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        if not isinstance(saved, dict):
            return defaults
        settings = {**defaults, **saved}
        for key, default in defaults.items():
            if not isinstance(settings[key], type(default)) or (type(default) is int and type(settings[key]) is bool):
                settings[key] = default
        for key in ("iq_minutes", "prayer_offsets"):
            settings[key] = {**defaults[key], **settings[key]}
        for code, value in settings["iq_minutes"].items():
            if type(value) is not int or value not in IQ_VALUES:
                settings["iq_minutes"][code] = defaults["iq_minutes"].get(code, 0)
        for key, choices in (("language", LANGUAGES), ("method", CALCULATION_METHODS),
                             ("lead_minutes", LEAD_OPTIONS), ("at_sound", ("notes", "adhan", "silent"))):
            if settings[key] not in choices:
                settings[key] = defaults[key]
        for key, low, high in (("prayer_seconds", 5, 15), ("adhkar_seconds", 5, 15),
                               ("adhkar_minutes", 1, 1440), ("adhan_volume", 0, 100)):
            settings[key] = max(low, min(high, settings[key]))
        hold = saved.get("prayer_notification_seconds", settings["prayer_seconds"])
        if type(hold) is not int:
            hold = settings["prayer_seconds"]
        settings["prayer_notification_seconds"] = min(NOTIFICATION_SECONDS, key=lambda n: abs(n-hold))
        for field in ("checked_at", "latest_tag", "notified_release"):
            if field in settings and not isinstance(settings[field], str):
                settings.pop(field)
        if not isinstance(settings.get("zones", {}), dict):
            settings["zones"] = {}
        settings["ui_scale"] = "1"
        # Update checks are part of the application lifecycle, not a user
        # preference. Older files may contain a disabled value; migrate it.
        settings["auto_updates"] = True
        if settings.get("theme") not in {"dark", "light"}:
            settings["theme"] = "dark"
        for code in settings["prayer_offsets"]:
            try:
                settings["prayer_offsets"][code] = max(-PRAYER_OFFSET_LIMIT, min(PRAYER_OFFSET_LIMIT, int(settings["prayer_offsets"][code])))
            except (TypeError, ValueError, OverflowError):
                settings["prayer_offsets"][code] = 0
        for key, allowed in (("school", (0, 1)), ("latitudeAdjustmentMethod", (1, 2, 3))):
            if settings[key] not in allowed:
                settings[key] = defaults[key]
        for field in ("tune", "prayer_audio", "prayer_reminders"):
            raw = settings[field]
            settings[field] = {
                key: value if (
                    field == "tune" and type(value) is int and -60 <= value <= 60
                    or field == "prayer_audio" and value in ("default", "mute", "chime", "athan")
                    or field == "prayer_reminders" and type(value) is int and 0 <= value <= 60
                ) else default
                for key, default in defaults[field].items()
                for value in [raw.get(key)]
            }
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
    if lang in ("fr", "de"):
        return clock.strftime("%H:%M")
    suffix = ("ص", "م") if lang == "ar" else ("AM", "PM")
    return f"{clock.hour % 12 or 12}:{clock.minute:02d} {suffix[clock.hour >= 12]}"


def minute_text(minutes: int, lang: str) -> str:
    if lang == "de":
        return f"{minutes} Minute" + ("" if minutes == 1 else "n")
    if lang == "fr":
        return f"{minutes} minute" + ("s" if minutes > 1 else "")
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
        self.update_toast_dismissed = False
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
        if selected_theme not in {"dark", "light"}:
            selected_theme = "dark"
            self.settings["theme"] = selected_theme
        self.theme = StringVar(value=selected_theme if selected_theme in THEMES else "dark")
        self.ui_scale = "1"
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
        self._main_canvas_cache_key = None
        self._load_theme_icons()
        self._build_ui()
        self.settings["method"] = self.method_key()
        self.committed = deepcopy(self.settings)
        for parent in (self.enabled, self.reminder_enabled, self.adhan_enabled, self.prayer_sound,
                       self.iq_enabled, self.iq_auto, self.dhikr_enabled, self.flags["counter"]):
            parent.trace_add("write", self.sync_dependencies)
        self.apply_language()
        self.fetch_today()
        self.root.after(1000, self.tick)

    def _font(self, size: int, bold: bool = False):
        # Segoe UI Variable is the native Windows UI family and falls back
        # gracefully on older Windows installations.
        return ("Segoe UI Variable", size, "bold" if bold else "normal")

    def _apply_ui_scale(self):
        self.ui_scale = "1"
        self.root.tk.call("tk", "scaling", 1.0)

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
            ("—", self._minimize_window, 42, c["muted"]),
            ("□", self._toggle_maximize, 42, c["muted"]),
            ("×", self._close_window, 48, c["accent2"]),
        ):
            button = Button(controls, text=text, command=command, width=width // 8,
                            bg=rail, fg=color, activebackground=c["selection"],
                            activeforeground="white", relief="flat", bd=0,
                            highlightthickness=0, font=self._ui_font(15), cursor="hand2")
            button.pack(side=LEFT, fill=Y)
            button.bind("<Enter>", lambda e, symbol=text: self._window_tip(e.widget, symbol))
            button.bind("<Leave>", lambda e: self._hide_window_tip())
            button.bind("<ButtonPress-1>", lambda e: self._hide_window_tip())
        self.window_bar.bind("<ButtonPress-1>", self._start_window_drag)
        self.window_bar.bind("<B1-Motion>", self._drag_window)
        if not getattr(self, "_chrome_bound", False):
            self.root.bind("<Configure>", lambda _event: self._round_window(), add="+")
            self.root.bind("<Map>", self._restore_chrome, add="+")
            self._chrome_bound = True
        self.root.after_idle(self._round_window)

    def _restore_chrome(self, event):
        if event.widget is self.root and not self.root.overrideredirect():
            self.root.overrideredirect(True)

    def _hide_window_tip(self):
        tip = getattr(self, "_title_tip", None)
        if tip and tip.winfo_exists():
            tip.destroy()
        self._title_tip = None

    def _window_tip(self, widget, symbol):
        self._hide_window_tip()
        lang = self.language.get()
        labels = {
            "—": tr(lang, "Minimize", "تصغير", "Réduire", "Minimieren"),
            "□": tr(lang, "Restore" if self._window_maximized else "Maximize",
                    "استعادة" if self._window_maximized else "تكبير",
                    "Restaurer" if self._window_maximized else "Agrandir",
                    "Wiederherstellen" if self._window_maximized else "Maximieren"),
            "×": tr(lang, "Close", "إغلاق", "Fermer", "Schließen"),
        }
        self._title_tip = Label(self.root, text=labels[symbol], bg=self.colors["text"],
                                fg=self.colors["bg"], font=self._ui_font(12), padx=8, pady=4)
        self._title_tip.place(x=widget.winfo_rootx()-self.root.winfo_rootx()+widget.winfo_width()-4,
                              y=widget.winfo_height()+2, anchor="ne")

    def _close_window(self):
        if hasattr(self, "desktop") and self.committed["keep_running"]:
            self.desktop.close_window()
        else:
            self.close()

    def _minimize_window(self):
        # Tk cannot iconify an override-redirect window directly.
        if hasattr(self, "desktop") and self.desktop.ready:
            self.desktop.hide()
        else:
            self.root.overrideredirect(False)
            self.root.iconify()

    def show_update_toast(self):
        """Show an update prompt anchored to the bottom corner of the navigation rail."""
        if getattr(self, "update_toast_dismissed", False):
            return
        lang = self.language.get()
        rtl = lang == "ar"
        anchor = "e" if rtl else "w"
        toast = getattr(self, "update_toast", None)
        if toast is None or not toast.winfo_exists():
            c = self.colors
            toast = Frame(self.root, bg=c["panel2"], highlightbackground=c["border"], highlightthickness=1)
            Label(toast, text=tr(lang,"Miqat update available","يتوفر تحديث لميقات","Mise à jour de Miqat","Miqat-Update verfügbar"), bg=c["panel2"], fg=c["text"],
                  font=self._ui_font(16, True), anchor=anchor, wraplength=310, justify=RIGHT if rtl else LEFT).pack(fill=X, padx=14, pady=(12, 2))
            self.update_toast_detail = Label(toast, bg=c["panel2"], fg=c["muted"],
                                             font=self._ui_font(14), anchor=anchor, wraplength=310, justify=RIGHT if rtl else LEFT)
            self.update_toast_detail.pack(fill=X, padx=14, pady=(0, 9))
            controls = Frame(toast, bg=c["panel2"])
            controls.pack(fill=X, padx=10, pady=(0, 10))
            install = (tr(lang, "Update in Microsoft Store", "التحديث في Microsoft Store",
                          "Mettre à jour dans Microsoft Store", "Im Microsoft Store aktualisieren")
                       if getattr(getattr(self, "desktop", None), "store", False)
                       else tr(lang,"Install update","تثبيت التحديث","Installer","Installieren"))
            Button(controls, text=install, command=lambda: self.desktop.run(True), wraplength=205,
                   bg=c["accent"], fg=c["on_accent"], relief="flat", bd=0,
                   font=self._ui_font(14, True), cursor="hand2").pack(side=RIGHT if rtl else LEFT, fill=X, expand=True, padx=(0, 6), ipady=5)
            Button(controls, text=tr(lang,"Ignore","تجاهل","Ignorer","Ignorieren"), command=self.dismiss_update_toast, bg=c["panel"], fg=c["text"],
                   activebackground=c["selection"], activeforeground="white", relief="flat", bd=0,
                   font=self._ui_font(14), cursor="hand2").pack(side=RIGHT if rtl else LEFT, fill=X, expand=True, ipady=5)
            self.update_toast = toast
        release = getattr(getattr(self, "desktop", None), "release", None)
        version = getattr(release, "tag", None) or "—"
        self.update_toast_detail.configure(text=tr(lang, "Installed {}  ·  Available {}", "المثبت {}  ·  المتاح {}", "Installée {}  ·  Disponible {}", "Installiert {}  ·  Verfügbar {}").format(desktop.VERSION, version))
        self.update_toast.place(relx=int(rtl), x=-18 if rtl else 18, rely=1, y=-18,
                                anchor="se" if rtl else "sw", width=348)
        self.update_toast.lift()

    def dismiss_update_toast(self):
        self.update_toast_dismissed = True
        toast = getattr(self, "update_toast", None)
        if toast and toast.winfo_exists():
            toast.destroy()
        self.update_toast = None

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
        monitor = taskbar.Monitor()
        monitor.size = ctypes.sizeof(monitor)
        hwnd = taskbar.user.GetParent(self.root.winfo_id())
        if not taskbar.user.GetMonitorInfoW(taskbar.user.MonitorFromWindow(hwnd, 2), ctypes.byref(monitor)):
            return
        x, y, right, bottom = taskbar.rect(monitor.work)
        self.root.geometry(f"{right-x}x{bottom-y}+{x}+{y}")
        self._window_maximized = True

    def _ui_font(self, pixels, bold=False):
        return self._font(-round(pixels), bold)

    def _load_theme_icons(self):
        self.selected_icons = self._load_ui_icons()
        self.ui_icons = self._load_ui_icons(self.colors["accent"]) if self.theme.get() == "light" else self.selected_icons

        self.tab_icons = {}
        for selected, atlas in ((True, self.selected_icons), (False, self.ui_icons)):
            for key, source in pref.ICONS.items():
                if source in atlas:
                    self.tab_icons[selected, key] = atlas[source].small

    def _load_ui_icons(self, tint=None):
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
                if tint:
                    alpha = icon.getchannel("A")
                    icon = Image.new("RGBA", icon.size, tint)
                    icon.putalpha(alpha)
                icons[name] = ImageTk.PhotoImage(icon, master=self.root)
                icons[name].small = ImageTk.PhotoImage(icon.resize((22, 22), Image.Resampling.LANCZOS), master=self.root)
            return icons

    def display_dates(self) -> tuple[str, str]:
        lang = self.language.get()
        months = tr(lang, GREGORIAN_MONTHS_EN, GREGORIAN_MONTHS_AR,
                    "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split(),
                    "Januar Februar März April Mai Juni Juli August September Oktober November Dezember".split())
        gregorian = calendar_text(self.date_info.get("gregorian") or {}, months)
        if not gregorian:
            now = self.now_for_location()
            gregorian = f"{now.day} {months[now.month - 1]} {now.year}"
        hijri = calendar_text(self.date_info.get("hijri") or {}, tr(lang, HIJRI_MONTHS_EN, HIJRI_MONTHS_AR,
            "Mouharram|Safar|Rabi al-awwal|Rabi ath-thani|Joumada al-oula|Joumada ath-thania|Rajab|Chaabane|Ramadan|Chawwal|Dhou al-qi‘da|Dhou al-hijja".split("|"),
            "Muharram|Safar|Rabi al-Awwal|Rabi ath-Thani|Dschumada al-Ula|Dschumada ath-Thaniya|Radschab|Schaʿban|Ramadan|Schawwal|Dhu al-Qaʿda|Dhu al-Hiddscha".split("|")))
        if lang == "de":
            gregorian = gregorian.replace(" ", ". ", 1)
            hijri = hijri.replace(" ", ". ", 1)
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
                        relief="flat", bd=0, highlightthickness=1, highlightbackground=fill, highlightcolor=c["accent2"], takefocus=True, padx=6 if nav else 10,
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
                if self.theme.get() == "light":
                    sidebar = ImageOps.colorize(sidebar.convert("L"), "#ecf4f1", "#b7d6cd")
                else:
                    sidebar = ImageOps.colorize(sidebar.convert("L"), "#111111", "#333333")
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
        self.footer_updates = Frame(self.footer, bg=bg)
        self.footer_messages = Frame(self.footer, bg=bg)
        self.save_hint = Label(self.footer_messages, bg=bg, fg=c["muted"], font=self._ui_font(12))
        self.footer_update_checked = Label(self.footer_updates, bg=bg, fg=c["muted"],
                                           font=self._ui_font(10))
        self.status_label = Label(self.footer_messages, textvariable=self.status, bg=bg,
                                  fg=c["muted"], font=self._ui_font(12))
        self.footer_update_slot = RoundedPanel(self.footer_updates, bg, c["selection"], c["accent"], radius=12)
        self.footer_update_slot.pack(pady=(0, 3))
        self.footer_update_button = Button(
            self.footer_update_slot, command=self.footer_update_action, takefocus=True, cursor="hand2",
            bg=c["selection"], fg="white", disabledforeground="#D1E4E5",
            highlightthickness=1, highlightcolor=c["accent2"], highlightbackground=c["selection"],
            activebackground=c["accent"], activeforeground=c["on_accent"], relief="flat", bd=0)
        self.footer_update_button.pack(padx=7, pady=3)
        self.footer_update_slot.bind("<Button-1>", lambda _: self.footer_update_button.invoke())
        self.footer_update_checked.pack()
        self.status_label.pack()
        self.save_hint.pack()

    def footer_update_action(self):
        if hasattr(self, "desktop"):
            if not self.desktop.busy:
                self.desktop.run(bool(self.desktop.available))

    def _build_ui(self):
        c = self.colors
        self.root.configure(bg=c["bg"])
        self._switch_images = pref.switch_images(self.root, c)
        self.switches = []
        self.form_rows = []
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
                               font=self._ui_font(14), selectBorderWidth=0).items():
            self.root.option_add("*TCombobox*Listbox." + key, value)
        self.root.option_add("*TCombobox.font", self._ui_font(14, True))
        edge = [("disabled", c["row_border"]), ("focus", c["accent2"]), ("active", c["accent2"]), ("!focus", border)]
        style.configure("Prayer.TCombobox", fieldbackground=field, background=field,
                        foreground=c["text"], arrowcolor=c["accent2"], insertcolor=c["text"],
                        bordercolor=border, lightcolor=border, darkcolor=border,
                        borderwidth=1, relief="flat", padding=(SPACE["md"], CONTROL_PAD_Y), arrowsize=16)
        style.map("Prayer.TCombobox", fieldbackground=[("disabled", c["row"]), ("!disabled", field)],
                  arrowcolor=[("disabled", c["muted"])],
                  background=[("disabled", c["row"]), ("active", c["panel2"]), ("!disabled", field)],
                  foreground=[("disabled", c["muted"]), ("!disabled", c["text"])],
                  selectbackground=[("disabled", c["row"]), ("readonly", field), ("focus", c["selection"]), ("!focus", field)],
                  selectforeground=[("disabled", c["muted"]), ("readonly", c["text"]), ("focus", "white"), ("!focus", c["text"])],
                  bordercolor=edge, lightcolor=edge, darkcolor=edge)
        style.configure("Horizontal.TScale", background=c["switch"], troughcolor=c["row_border"], sliderlength=22,
                        bordercolor=border, lightcolor=c["accent"], darkcolor=c["accent"])

        style.configure("Vertical.TScrollbar", background=c["border"], troughcolor=c["panel"],
                        bordercolor=c["panel"], arrowcolor=c["text"], lightcolor=c["border"], darkcolor=c["border"])
        style.map("Vertical.TScrollbar", background=[("active", c["accent"])], arrowcolor=[("active", c["on_accent"])])
        style.map("Horizontal.TScale", background=[("disabled", c["muted"]), ("active", c["accent2"])])
        self.open_cards = getattr(self, "open_cards", set())
        self.cards = {}
        right = self.card_slot
        self._build_location(right)

        offsets_card = self._settings_card(right, "offsets", "ضبط أوقات الصلاة", "Prayer time adjustments")
        self.offset_bg = self.colors.get("card", self.colors["panel2"])
        self.offset_note = Label(offsets_card, bg=self.offset_bg, fg=self.colors["muted"],
                                 font=self._font(9), anchor="e", justify="right", wraplength=620)
        self.offset_note.configure(font=self._ui_font(14))
        self.offset_note.pack(fill=X, padx=18, pady=(0, 12))
        self.schedule_preview = Canvas(offsets_card, bg=self.offset_bg, highlightthickness=0, bd=0, height=392)
        self.schedule_preview.pack(fill=X, padx=12, pady=(0, 12))
        self.schedule_preview.bind("<Configure>", lambda _event: self.paint_schedule_preview())
        self._schedule_preview_photos = []
        self.offset_vars = {}
        self.offset_entries = {}
        self.offset_calculated = {}
        self.offset_adjusted = {}
        self.offset_controls = {}
        self._schedule_control_windows = {}
        self._schedule_result_windows = {}
        for code, _ in DISPLAY_PRAYERS:
            var = StringVar(value=str(self.settings.get("prayer_offsets", {}).get(code, 0)))
            control = Frame(self.schedule_preview, bg=self.colors["panel2"], bd=0)
            minus = Button(control, text="−", command=lambda key=code: self.adjust_offset(key, -1),
                           bg=self.colors["panel"], fg=self.colors["text"], activebackground=self.colors["selection"],
                           activeforeground="white", relief="flat", bd=0, width=3,
                           font=self._ui_font(13, True), cursor="hand2")
            control.grid_rowconfigure(0, minsize=48)
            minus.grid(row=0, column=0, padx=(4, 1), pady=3, sticky="nsew")
            value = Entry(control, relief="flat", bd=0, insertbackground=self.colors["text"], textvariable=var, bg=self.colors["field"], fg=self.colors["text"],
                          font=self._ui_font(12, True), width=5, justify="center")
            value.grid(row=0, column=1, padx=1, pady=3, sticky="nsew")
            plus = Button(control, text="+", command=lambda key=code: self.adjust_offset(key, 1),
                          bg=self.colors["panel"], fg=self.colors["text"], activebackground=self.colors["selection"],
                          activeforeground="white", relief="flat", bd=0, width=3,
                          font=self._ui_font(13, True), cursor="hand2")
            plus.grid(row=0, column=2, padx=(1, 4), pady=3, sticky="nsew")
            control.grid_columnconfigure(0, weight=1, minsize=42)
            control.grid_columnconfigure(1, weight=1, minsize=42)
            control.grid_columnconfigure(2, weight=1, minsize=42)
            adjusted = Label(self.schedule_preview, bg=self.colors["panel2"], fg=self.colors["text"],
                             font=self._ui_font(17, True), anchor="w")
            self.offset_vars[code] = var
            self.offset_entries[code] = value
            self.offset_calculated[code] = Label(self.schedule_preview, font=self._ui_font(13))
            self.offset_adjusted[code] = adjusted
            self.offset_controls[code] = (control, minus, value, plus)
            var.trace_add("write", lambda *_args: self.refresh_offset_preview())
        self.offset_reset = Button(offsets_card, command=lambda: [var.set("0") for var in self.offset_vars.values()],
                                   bg=self.colors["panel"], fg=self.colors["text"], relief="flat",
                                   activebackground=self.colors["selection"], activeforeground="white",
                                   font=self._font(9), cursor="hand2")
        self.offset_reset.configure(bg=c["row"], font=self._ui_font(14, True), fg=c["text"])
        self.offset_reset.pack(fill=X, padx=16, pady=(0, 8), ipady=5)

        appearance_card = self._settings_card(right,"appearance","المظهر واللغة","Appearance & language")
        prayer_card = self._settings_card(right,"prayers","تنبيهات الصلاة والأذان","Prayer alerts & adhan")
        appearance_form = Frame(appearance_card, bg=appearance_card["bg"])
        appearance_form.pack(fill=X, padx=16)
        self.language_label, self.language_box = self._selection(
            appearance_form, description=True, values=list(LANGUAGES.values()), state="readonly")
        self.theme_label, self.theme_box = self._selection(appearance_form, description=True, state="readonly")
        self.language_box.bind("<<ComboboxSelected>>", self.change_language)
        self.theme_box.bind("<<ComboboxSelected>>", self.change_theme)
        self.theme_tiles = pref.preview_tiles(appearance_form, THEMES, self.theme.get(), self._ui_font, self.choose_tile)
        self.alert_controls = Frame(prayer_card, bg=prayer_card["bg"])
        self.alert_heading = Label(self.alert_controls, bg=prayer_card["bg"], fg=c["accent2"],
                                   font=self._ui_font(16, True))
        self.alert_heading.pack(fill=X, pady=(0, 8))
        lead_block = Frame(self.alert_controls, bg=prayer_card["bg"])
        lead_block.pack(fill=X, pady=(4, 0))
        self.lead_label = Label(lead_block, bg=lead_block["bg"], fg=c["text"], font=self._ui_font(14, True))
        self.lead_label.pack(fill=X, pady=(0, 5))
        self.lead_box = ttk.Combobox(lead_block, state="readonly", justify="right", style="Prayer.TCombobox")
        self.lead_box.pack(fill=X)
        self.lead_box.bind("<<ComboboxSelected>>", self.change_lead)
        self.per_prayer_button = pref.action(lead_block, c, self._ui_font, self.edit_prayer_alerts)
        self.per_prayer_button.pack(fill=X, pady=(8, 0))
        # Stop the default combobox wheel binding from changing a saved choice.
        for box in (self.city_box, self.country_box,
                    self.language_box, self.theme_box, self.lead_box):
            box.bind("<MouseWheel>", self._settings_wheel)

        self._settings_layout_mode = None
        self.enabled_box = self._switch(self.alert_controls, self.enabled, inset=0, before=lead_block)
        self.reminder_enabled_box = self._switch(self.alert_controls, self.reminder_enabled, inset=0, before=lead_block)
        self.adhan_enabled_box = self._switch(self.alert_controls, self.adhan_enabled, inset=0, before=lead_block)
        self.banner_controls = Frame(prayer_card, bg=prayer_card["bg"])
        self.audio_heading = Label(self.banner_controls, bg=prayer_card["bg"], fg=c["accent2"],
                                   font=self._ui_font(16, True))
        self.audio_heading.pack(fill=X, pady=(0, 8))
        for col in (0, 1):
            prayer_card.columnconfigure(col, weight=1, uniform="alerts")
        self.notification_label = Label(self.alert_controls, bg=prayer_card["bg"], fg=c["text"])
        self.notification_label.pack(fill=X, pady=(12, 4))
        self.notification_box = ttk.Combobox(self.alert_controls, state="readonly", style="Prayer.TCombobox")
        self.notification_box.pack(fill=X)
        self.notification_box.bind("<MouseWheel>", self._settings_wheel)
        self.notification_box.bind("<<ComboboxSelected>>", self.choose_seconds)
        self.sound_toggle = self._switch(self.banner_controls, self.prayer_sound, self.save_prayer_sound, inset=0)
        self.at_label = Label(self.banner_controls, bg=c["card"], fg=self.colors["text"], font=self._font(10, True))
        self.at_label.configure(font=self._font(11, True))
        self.at_label.pack(fill=X, pady=(10, 5))
        sound_row = Frame(self.banner_controls, bg=c["card"])
        sound_row.pack(fill=X)
        self.stop_audio = pref.action(sound_row, c, self._ui_font, self.stop_adhan)
        self.stop_audio.pack(side=LEFT)
        self.sound_box = ttk.Combobox(sound_row, state="readonly", style="Prayer.TCombobox")
        self.sound_box.pack(fill=X, expand=True)
        self.sound_box.bind("<MouseWheel>", self._settings_wheel)
        self.sound_box.bind("<<ComboboxSelected>>", self.choose_audio)
        volume_row = Frame(self.banner_controls, bg=c["card"])
        volume_row.pack(fill=X, pady=6)
        self.volume_label = Label(volume_row, bg=c["card"], fg=c["accent2"], font=self._ui_font(14, True))
        self.volume_label.pack(fill=X)
        self.volume_slider = ttk.Scale(volume_row, from_=0, to=100, value=self.settings["adhan_volume"], command=self.adjust_volume)
        self.volume_slider.pack(fill=X, expand=True, pady=4)
        self.volume_slider.bind("<MouseWheel>", self._settings_wheel)
        self.volume_slider.bind("<ButtonRelease-1>", self.persist_volume)
        self.volume_slider.bind("<KeyRelease>", self.persist_volume)
        self.seconds_label = Label(self.banner_controls, bg=c["card"], fg=self.colors["text"], font=self._font(10, True))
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
        self.test_soon_button = pref.rounded_action(tests, c, self._ui_font, self.test_upcoming_alert)
        self.test_now_button = pref.rounded_action(tests, c, self._ui_font, self.test_now_alert)
        self.build_iqama(right)
        self._build_adhkar_card(right)
        self.build_background_settings(right)
        panel=self._settings_card(right,"taskbar","عداد شريط المهام","Taskbar countdown")
        preview_frame = RoundedPanel(panel, c["card"], c["row"], c["row_border"], radius=16)
        preview_frame.pack(fill=X, padx=16, pady=(0, 12))
        self.counter_preview = Canvas(preview_frame, width=taskbar.CARD_WIDTH, height=taskbar.CARD_HEIGHT,
                                      bd=0, highlightthickness=0, bg=c["card"])
        self.counter_preview.pack(pady=(12, 6))
        self.counter_hint = Label(preview_frame, bg=c["row"], fg=c["muted"], font=self._ui_font(13))
        self.counter_hint.pack(fill=X, padx=16, pady=(0, 10))
        self.flag_boxes = {key: self._switch(panel, var, lambda k=key: self.toggle_flag(k))
                           for key, var in self.flags.items()}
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
        self.offset_reset.configure(font=self._ui_font(14, True), pady=6)
        self.lead_label.configure(font=self._ui_font(14, True))
        self.background_hint.configure(font=self._ui_font(14))
        self.update_info.configure(font=self._ui_font(14))
        self.footer_update_button.configure(font=self._ui_font(14, True), padx=6, pady=4)
        self.footer_update_checked.configure(font=self._ui_font(12))
        self.section = getattr(self, "section", "location")

        self.root.bind("<ButtonPress-1>", self._dismiss_search)
        # Keep every settings and home control reachable when the window is short.
        if not getattr(self, "_wheel_bound", False):
            self.root.bind_all("<MouseWheel>", self._settings_wheel)
            self._wheel_bound = True
        self._bind_settings_focus(self.settings_panel)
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
            row, copy, label, desc = pref.setting_row(body, c, self._ui_font, description=True)
            row.pack(fill=X, padx=16, pady=(0 if not i else 10, 0))
            if i < 2:
                field = SearchField(row, variable=self.country if i == 0 else self.city,
                                    colors=c, font=self._ui_font(15),
                                    on_filter=self.filter_countries if i == 0 else self.filter_cities)
            else:
                field = Frame(row, bg=row.fill, height=46)
                field.pack_propagate(False)
                self.profile_box = ttk.Combobox(field, state="readonly", values=list(CALCULATION_METHODS),
                                                style="Prayer.TCombobox", justify="center")
                self.profile_box.pack(fill=BOTH, expand=True)
                self.profile_box.bind("<MouseWheel>", self._settings_wheel)
                self.profile_box.current(tuple(CALCULATION_METHODS).index(self.method_key()))
                self.profile_box.bind("<<ComboboxSelected>>", lambda _event: self.settings.update(method=tuple(CALCULATION_METHODS)[self.profile_box.current()]))
                self.profile_label = self.profile_box
                if self.settings["calculation_auto"]:
                    row.pack_forget()
            self.location_rows.append((row, copy, label, desc, field))

        self.country_label, self.country_box = self.location_rows[0][2::2]
        self.city_label, self.city_box = self.location_rows[1][2::2]
        self.country_box.bind("<<ComboboxSelected>>", self.update_city_options)
        self.country_box.entry.bind("<FocusOut>", self._country_blur, add="+")
        self.city_box.bind("<<ComboboxSelected>>", self.update_zone)
        self.city_box.entry.bind("<FocusOut>", self.update_zone, add="+")
        self.zone_form = Frame(body, bg=body["bg"])
        self.zone_label, self.zone_box = self._selection(self.zone_form, state="readonly")
        self.zone_key = None

        page = body["bg"]
        self.location_tools = Frame(body, bg=page)
        self.location_button = pref.rounded_action(self.location_tools, c, self._ui_font, self.request_location)
        self.location_credit = Label(self.location_tools, text="GeoNames · CC BY 4.0   /   AlAdhan",
                                     bg=page, fg=c["muted"], font=self._ui_font(12))
        self._location_state = ""
        self.location_status = Label(self.location_tools, bg=page, fg=c["muted"], font=self._ui_font(13))
        self.location_status.pack(side="bottom", fill=X)
        self.calculation_button = pref.action(body, c, self._ui_font, self.toggle_calculation)
        self.calculation_button.pack(fill=X, padx=16, pady=(8, 0))

    def toggle_calculation(self):
        self.settings["calculation_auto"] = not self.settings["calculation_auto"]
        self.sync_calculation()

    def sync_calculation(self):
        row = self.location_rows[2][0]
        lang = self.language.get()
        if self.settings["calculation_auto"]:
            row.pack_forget()
            title = tr(lang, "Use a manual calculation profile", "استخدام طريقة حساب يدوية",
                       "Choisir une méthode manuelle", "Berechnungsmethode manuell wählen")
        else:
            row.pack(fill=X, padx=16, pady=(10, 0), after=self.location_rows[1][0])
            title = tr(lang, "Use regional calculation", "استخدام طريقة الحساب الإقليمية",
                       "Utiliser la méthode régionale", "Regionale Berechnung verwenden")
        self.calculation_button.configure(text=title)

    def _country_blur(self, event):
        if self.country_info() and self.country_api() != self._chosen_country:
            self.update_city_options(event)

    def _dismiss_search(self, event=None):
        for field in (self.country_box, self.city_box):
            if event is None or event.widget not in (field.entry, field.search_button, field.listbox):
                field.dismiss()

    def _settings_card(self, parent, key, ar, en):
        frame, title, sign, body = pref.card(parent, key, self.colors, self.ui_icons, self._ui_font)
        if key == "location":
            self.location_section = Label(title.master, bg=body["bg"], fg=self.colors["muted"],
                                          font=self._ui_font(14), bd=0, padx=0, pady=0)
        self.cards[key] = frame, title, sign, body, ar, en
        return body

    def _switch(self, parent, variable, command=None, *, inset=16, before=None, visible=True):
        box = pref.switch(parent, self.colors, self._ui_font, variable, command)
        if visible:
            box.master.pack(fill=X, padx=inset, pady=(0, 8), before=before)
        self.switches.append(box)
        return box

    def _selection(self, parent, *, description=False, **options):
        parts, box = pref.select_row(parent, self.colors, self._ui_font,
                                     description=description, **options)
        self.form_rows.append(parts)
        box.bind("<MouseWheel>", self._settings_wheel)
        return parts[2], box

    def _render_card(self, key):
        frame, title, sign, body, ar, en = self.cards[key]
        rtl = self.language.get() == "ar"
        side = RIGHT if rtl else LEFT
        title.configure(text=tr(self.language.get(), en, ar, *NAV_LABELS[key][2:]), anchor="e" if rtl else "w", justify=side)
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
        # The legacy update card is retained for migration/tests, but updates
        # are no longer part of the Preferences navigation; they live in the
        # global footer.
        if key == "updates":
            return "settings"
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
            button.configure(text=labels[key], image=(self.selected_icons if selected else self.ui_icons).get(key), compound=side, bg=fill, highlightbackground=fill,
                             fg="white" if selected else c["text"], anchor=anchor)
        self.nav_button = self.destinations["home" if editing else "settings"]
        self.page_title.configure(anchor=anchor, text=labels[active] if active == "offsets" else labels[group])
        subtitle = PAGE_SUBTITLES[group][index]
        if self.section == "offsets":
            subtitle = tr(lang, "Adjust each prayer time in minutes.", "عدّل وقت كل صلاة بالدقائق.",
                          "Ajustez chaque horaire en minutes.", "Passe die Gebetszeiten in Minuten an.")
        self.settings_subtitle.configure(anchor=anchor, justify=side, text=subtitle)
        self.settings_quickbar.pack(fill=X, before=self.settings_body)
        for slot in self.settings_quickbar.pack_slaves():
            slot.pack_forget()
        for key in SECTIONS[group]:
            if key == "offsets" or self.section == "offsets":
                continue
            button = self.settings_quick_buttons[key]
            button.configure(text=labels[key], image=self.tab_icons.get((key == self.section, key)), compound=LEFT,
                             bg=self.settings_panel["bg"],
                             fg="white" if key == self.section else c["muted"])
            slot = self.settings_quick_slots[key]
            slot.configure(width=176)
            slot.paint(c["selection"] if key == self.section else c["panel2"],
                       c["accent"] if key == self.section else c["border"])
            button.configure(bg=slot.fill, highlightbackground=slot.fill, compound=side)
            slot.pack(side=side, padx=(0, 14) if not rtl else (14, 0), pady=3)

        if self.section == "offsets":
            self.settings_quickbar.pack_forget()
        for key, (frame, *_) in self.cards.items():
            if editing and key == self.section:
                frame.pack(fill=X)
            else:
                frame.pack_forget()
        self.location_tools.pack_forget()
        if editing and self.section == "location":
            self.location_tools.pack(fill=X, padx=16, pady=(12, 0))
        self.preview_strip.pack_forget()
        if editing and self.section == "prayers":
            self.preview_strip.pack(side="bottom", before=self.settings_body, fill=X, pady=(0, 6))
        if editing:
            self.footer.pack(side="bottom", before=self.header, fill=X)
        else:
            self.footer.pack_forget()
        self._settings_layout_mode = None
        self._size_settings()
        if editing and self.section == "taskbar":
            self._preview_counter()
        if editing:
            self.reset_save_hint()
            if self.artwork.winfo_ismapped():
                self._paint_artwork(self.artwork)

    def sync_dependencies(self, *_):
        """Reflect draft values without changing saved preferences or preview actions."""
        def gate(active, *widgets):
            for widget in widgets:
                combo = isinstance(widget, ttk.Combobox)
                normal = "readonly" if combo and widget is not self.interval_box else "normal"
                widget.configure(state=normal if active else "disabled", takefocus=active)
                if hasattr(widget, "track"):
                    cursor = "hand2" if active else "arrow"
                    widget.configure(cursor=cursor)
                    widget.track.configure(cursor=cursor)
                    widget.refresh_track()

        alerts = self.enabled.get()
        gate(alerts, self.reminder_enabled_box, self.adhan_enabled_box, self.iq_toggle)
        lead = alerts and self.reminder_enabled.get()
        self.lead_label.configure(fg=self.colors["text" if lead else "muted"])
        gate(lead, self.lead_box)
        gate(alerts and self.adhan_enabled.get(), self.notification_box)
        gate(alerts, self.sound_toggle, self.per_prayer_button)
        audio = alerts and self.prayer_sound.get()
        gate(audio and not desktop.packaged(), self.sound_box)
        gate(audio, self.volume_slider, self.seconds_box)
        self.volume_label.configure(fg=self.colors["accent2" if audio else "muted"])
        self.at_label.configure(fg=self.colors["text" if audio else "muted"])
        self.seconds_label.configure(fg=self.colors["text" if audio else "muted"])
        self.notification_label.configure(fg=self.colors["text" if alerts and self.adhan_enabled.get() else "muted"])
        iq = alerts and self.iq_enabled.get()
        gate(iq, self.auto_toggle)
        for code, (_, _, box) in self.iq_fields.items():
            gate(iq and not (self.iq_auto.get() and code in IQ_AUTO), box)
        gate(self.dhikr_enabled.get(), self.interval_box, self.duration_box, self.dhikr_sound_box)
        gate(self.flags["counter"].get(), self.flag_boxes["remaining"], self.flag_boxes["hide_full"])

    def _preview_counter(self):
        lang = self.language.get()
        colors = taskbar.palette(self.theme.get())
        now = self.now_for_location()
        sample = self.next_prayer(now) if self.timings else None
        if sample:
            code, name, target = sample
            seconds = math.ceil(target.timestamp()-now.timestamp())
            clock = self.target_clock(target)
        else:
            code, name, seconds, clock = "Fajr", TEXT[lang]["no_data"], 0, "—"
        subtitle = taskbar.caption(name, seconds, lang, self.flags["remaining"].get() and sample is not None)
        detail = taskbar.card_detail(subtitle, lang, sample and target.date() != now.date())
        width = taskbar.measured_width(self.root, 1, name, clock, detail)
        self.counter_preview.configure(width=width)
        taskbar.draw_panel(self.counter_preview, 1, lang, colors, name, clock,
                           detail, code, card_width=width)
        self.counter_hint.configure(text=pref.preview_label(lang))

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
                raise ValueError(self.display_prayer_name(code, dict(DISPLAY_PRAYERS)[code]) + ": " + tr(self.language.get(), "enter a whole number", "أدخل عددًا صحيحًا", "saisissez un entier", "ganze Zahl eingeben"))
            if not -PRAYER_OFFSET_LIMIT <= value <= PRAYER_OFFSET_LIMIT:
                raise ValueError(self.display_prayer_name(code, dict(DISPLAY_PRAYERS)[code]) + ": " + tr(self.language.get(), "Allowed range", "النطاق المسموح", "Plage autorisée", "Zulässiger Bereich") + f" ±{PRAYER_OFFSET_LIMIT}")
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
        self.offset_note.configure(
            text=tr(self.language.get(),
                    "Use −/+ or enter minutes (±180). The original time appears above the adjusted time.",
                    "استخدم زري الزيادة والنقصان أو أدخل الدقائق (±١٨٠). يظهر الوقت الأصلي فوق الوقت المعدّل.",
                    "Utilisez −/+ ou saisissez les minutes (±180). L’heure initiale figure au-dessus de l’heure ajustée.",
                    "Mit −/+ ändern oder Minuten eingeben (±180). Oben steht die ursprüngliche Zeit, darunter die angepasste."),
            anchor=side, justify="right" if rtl else "left")
        self.offset_reset.configure(text=tr(self.language.get(), "Reset all adjustments", "إعادة الأصفار", "Réinitialiser les horaires", "Anpassungen zurücksetzen"))
        for entry in self.offset_entries.values():
            entry.configure(justify="center")
        self.refresh_offset_preview()

    def refresh_offset_preview(self):
        if not hasattr(self, "offset_calculated"):
            return
        base = self.base_timings or self.timings
        preview = self._apply_prayer_offsets(base, {"prayer_offsets": {
            code: variable.get() or 0 for code, variable in self.offset_vars.items()
        }})
        lang = self.language.get()
        rtl = lang == "ar"
        for code in self.offset_vars:
            calculated = base.get(code, "—")
            adjusted = preview.get(code, calculated)
            calculated_text = format_clock(calculated, lang) if calculated != "—" else calculated
            adjusted_text = format_clock(adjusted, lang) if adjusted != "—" else adjusted
            if self.offset_calculated[code] is not None:
                self.offset_calculated[code].configure(text=calculated_text)
            self.offset_adjusted[code].configure(text=adjusted_text)

    def paint_schedule_preview(self):
        canvas = self.schedule_preview
        width = min(850, canvas.winfo_width() - 2)
        if width < 240:
            return
        rtl = self.language.get() == "ar"
        now = self.now_for_location()
        event = self.home_event(now)[0]
        active = event[0] if event else None
        colors = self.colors
        names = {key: self.display_prayer_name(key, name) for key, name in DISPLAY_PRAYERS}
        from tkinter.font import Font
        font = Font(root=canvas, font=self._ui_font(16, True))
        name_width = max(105, max(map(font.measure, names.values())))
        controls = max(group[0].winfo_reqwidth() for group in self.offset_controls.values())
        stacked = width < name_width + controls + 210
        height = 112 if stacked else 70
        canvas.configure(height=len(names) * (height + 8))
        canvas.delete("all")
        self._schedule_preview_photos = []
        left = (canvas.winfo_width() - width) // 2
        def x(distance):
            return left + (width - distance if rtl else distance)

        for index, code in enumerate(names):
            y = index * (height + 8)
            selected = code == active
            fill = colors["selection"] if selected else colors["panel"]
            ink = "white" if selected else colors["text"]
            muted = "#FFE6BB" if selected else colors["muted"]
            surface = pref.schedule_surface(code, width, height, fill, rtl,
                                            "#F9D57B" if selected else colors["accent2"],
                                            "#F9D57B" if selected else colors["border"])
            photo = ImageTk.PhotoImage(surface, master=canvas)
            self._schedule_preview_photos.append(photo)
            canvas.create_image(left, y, anchor="nw", image=photo)
            anchor = "e" if rtl else "w"
            center = y + (30 if stacked else 35)
            canvas.create_text(x(57), center if code == "Sunrise" else center-10,
                               text=names[code], anchor=anchor, fill=ink, font=font, tags=("name-"+code,))
            if code != "Sunrise":
                iq = tr(self.language.get(), "Iqamah", "الإقامة", "Iqama", "Iqama")
                canvas.create_text(x(57), center+12, text=f"{iq}  {self.iq_clock(code, now)}",
                                   anchor=anchor, fill=muted, font=self._ui_font(12))
            for label, dy, color in ((self.offset_calculated[code], -11, muted),
                                     (self.offset_adjusted[code], 10, ink)):
                label.configure(bg=fill, fg=color)
                item = canvas.create_window(x(width-17), center+dy, anchor="w" if rtl else "e", window=label)
            self._schedule_result_windows[code] = item
            control = self.offset_controls[code][0]
            control.configure(bg=fill)
            cx = width//2 if stacked else (width + name_width - 50)//2
            self._schedule_control_windows[code] = canvas.create_window(
                x(cx), y+83 if stacked else center, window=control)

    def adjust_offset(self, code, delta):
        variable = self.offset_vars.get(code)
        if variable is None:
            return
        try:
            value = int(variable.get() or 0)
        except ValueError:
            value = 0
        variable.set(str(max(-PRAYER_OFFSET_LIMIT, min(PRAYER_OFFSET_LIMIT, value + delta))))
        self.refresh_offset_preview()

    def toggle_flag(self,key):
        var=self.auto_updates if key=="auto_updates" else self.flags[key]
        old=self.committed.copy()
        try:
            self.persist_fields(**{key:var.get()})
        except OSError as error:
            var.set(old[key])
            messagebox.showerror(self.root.title(),str(error))
            return
        if key in self.flags:
            self._preview_counter()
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
        self.startup_box = self._switch(body, self.autostart, visible=not desktop.packaged())
        self.keep_running_box = self._switch(body, self.keep_running)
        self.background_hint = Label(body, bg=c["card"], fg=c["muted"],
                                     font=self._font(9), wraplength=540)
        self.background_hint.pack(fill=X, padx=18, pady=(3, 8))

    def translate_background(self, rtl):
        anchor = "e" if rtl else "w"
        self.startup_box.configure(anchor=anchor, state="normal" if self.startup_available else "disabled",
            text=tr(self.language.get(), "Start Miqat in the background when I sign in", "تشغيل ميقات في الخلفية مع ويندوز", "Lancer Miqat en arrière-plan à la connexion", "Miqat bei der Anmeldung im Hintergrund starten"))
        self.keep_running_box.configure(anchor=anchor,
            text=tr(self.language.get(), "Keep Miqat running when I close the window", "إبقاء ميقات في الخلفية عند إغلاق النافذة", "Garder Miqat actif à la fermeture de la fenêtre", "Miqat beim Schließen im Hintergrund weiter ausführen"))
        hint = (tr(self.language.get(), "Open Miqat from its tray icon. Choose Exit Miqat to stop reminders.", "افتح ميقات من أيقونته بجانب الساعة. لإيقاف التنبيهات، اختر «خروج كامل».", "Ouvrez Miqat depuis la zone de notification. Quittez Miqat pour arrêter les rappels.", "Öffne Miqat im Infobereich. Beende Miqat, um Erinnerungen zu stoppen."))
        if not self.startup_available and not desktop.packaged():
            hint = tr(self.language.get(), "Unable to read Windows startup settings.", "تعذّرت قراءة إعداد بدء التشغيل في ويندوز.", "Impossible de lire les paramètres de démarrage de Windows.", "Windows-Autostart konnte nicht gelesen werden.")
        self.background_hint.configure(text=hint, anchor=anchor, justify="right" if rtl else "left")

    def build_iqama(self, parent):
        card = self._settings_card(parent, "iqama", "تنبيه الإقامة", "Iqamah reminder")
        c=self.colors
        bg = card["bg"]
        self.iq_toggle = self._switch(card, self.iq_enabled, self.save_iqama)
        self.auto_toggle = self._switch(card, self.iq_auto, self.change_iq_mode)
        self.iq_note=Label(card,bg=bg,fg=c["muted"],font=self._ui_font(14),wraplength=620)
        self.iq_note.pack(fill=X,padx=20,pady=(4,12))
        grid=Frame(card,bg=bg)
        grid.pack(fill=X,padx=18)
        self.iq_fields={}
        for i,(code,name) in enumerate(IQ_PRAYERS):
            grid.columnconfigure(i%3,weight=1,uniform="iq")
            cell=Frame(grid,bg=bg)
            label=Label(cell,bg=bg,fg=c["text"],font=self._ui_font(15,True))
            label.pack(fill=X,pady=(4,3))
            box=ttk.Combobox(cell,state="readonly",style="Prayer.TCombobox",width=9)
            box.pack(fill=X,pady=(0,6))
            box.bind("<<ComboboxSelected>>",self.save_iqama)
            box.bind("<MouseWheel>",self._settings_wheel)
            self.iq_fields[code]=(cell,label,box)
        self.iq_preview = pref.rounded_action(card, c, self._ui_font, self.preview_iqama)
        self.iq_preview.master.pack(fill=X, padx=16, pady=(12, 0))

    def translate_iqama(self):
        ar=self.language.get()=="ar"
        side="e" if ar else "w"
        self.iq_toggle.configure(anchor=side,text=tr(self.language.get(), "Remind me five minutes before iqamah", "نبّهني قبل الإقامة بخمس دقائق", "Me prévenir cinq minutes avant l’iqama", "Fünf Minuten vor der Iqama erinnern"))
        self.auto_toggle.configure(anchor=side,text=tr(self.language.get(), "Automatic · suggested Saudi intervals", "تلقائي · مدد مقترحة للمساجد السعودية", "Automatique · délais suggérés en Arabie saoudite", "Automatisch · Richtwerte für Saudi-Arabien"))
        self.iq_note.configure(anchor=side,justify="right" if ar else "left",text=(
            tr(self.language.get(), "Set minutes from adhan to iqamah for your mosque. Defaults are estimates. Press Save to apply. Friday uses the second adhan.", "اختر عدد الدقائق بين الأذان والإقامة حسب مسجدك. المدد المبدئية تقديرية وتُعتمد عند الحفظ. الجمعة تُحسب من الأذان الثاني.", "Réglez le délai entre l’adhan et l’iqama de votre mosquée. Enregistrez pour valider. Le vendredi, le délai part du second adhan.", "Stelle die Minuten zwischen Adhan und Iqama deiner Moschee ein und speichere. Freitags zählt der zweite Adhan.")))
        if self.iq_auto.get():
            self.iq_note.configure(text=tr(self.language.get(), "Fajr 25 min, Maghrib 10, others 20. Friday uses your own delay from the second adhan. Turn off automatic intervals to restore yours.", "الفجر ٢٥ دقيقة، المغرب ١٠، والبقية ٢٠. الجمعة حسب ضبطك من الأذان الثاني. ألغِ التلقائي لاستعادة مددك الخاصة.", "Fajr 25 min, Maghrib 10, autres 20. Vendredi : délai personnalisé après le second adhan. Désactivez pour rétablir vos délais.", "Fajr 25 Min., Maghrib 10, sonst 20. Freitags gilt dein eigener Wert ab dem zweiten Adhan. Zum Wiederherstellen der eigenen Werte deaktivieren."))
        self.iq_preview.configure(text=tr(self.language.get(), "Preview iqamah reminder", "تجربة تنبيه الإقامة", "Tester le rappel d’iqama", "Iqama-Erinnerung testen"))
        for i,(code,name) in enumerate(IQ_PRAYERS):
            cell,label,box=self.iq_fields[code]
            cell.grid(row=i//3,column=2-i%3 if ar else i%3,sticky="ew",padx=4)
            label.configure(text=tr(self.language.get(), code, name, "Vendredi" if code == "Friday" else code, "Freitag" if code == "Friday" else code),anchor=side)
            box.configure(values=[tr(self.language.get(), "Off", "متوقف", "Désactivé", "Aus")]+[minute_text(n,self.language.get()) for n in IQ_VALUES[1:]],justify="right" if ar else "left")
            box.current(IQ_VALUES.index(self.iq_delay(code)))
        self.sync_dependencies()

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

    def _dispatch_prayer_alert(self, key, *args, **kwargs):
        if key in self.last_alerts or self.banner_kind == "prayer":
            return
        accepted = self.show_alert(*args, **kwargs)
        if accepted is False:
            return
        self.last_alerts.add(key)
        if getattr(self, "alert_location", None):
            try:
                prayer_calendar.write_alerts(APP_DIR / "alerts.json", self.alert_location, self.last_alerts)
            except OSError:
                self._delivery(key[1], "history", "Could not save deduplication history")

    def _delivery(self, prayer, channel, result):
        prayer_calendar.record_delivery(APP_DIR / "delivery.json", prayer, channel, result)

    def check_iqama(self,now):
        if not self.committed["enabled"] or not self.committed["iq_enabled"]:
            return
        for day, code, name, adhan in self.prayer_events(now):
            kind = "Friday" if day.weekday() == 4 and code == "Dhuhr" else code
            delay = self.active_delay(kind)
            if not delay:
                continue
            iq = datetime.fromtimestamp(adhan.timestamp() + delay * 60, now.tzinfo)
            elapsed = now.timestamp() - (iq.timestamp() - 300)
            key = (day, code, "iqama")
            combined = delay == 5 and self.committed["adhan_enabled"]
            if 0 <= elapsed < (600 if combined else 300):
                self._dispatch_prayer_alert(key, combined, name, code, iqama=iq,
                                            prayer_target=adhan, late=combined and elapsed >= 30)

    def _build_adhkar_card(self, parent):
        c = self.colors
        card = self.dhikr_card = self._settings_card(parent, "adhkar", "التذكير بالأذكار", "Dhikr reminders")
        self.dhikr_title = self.cards["adhkar"][1]
        self.dhikr_toggle = self._switch(card, self.dhikr_enabled, self.save_adhkar)
        self.dhikr_sound_box = self._switch(card, self.dhikr_sound, self.save_adhkar)
        form = Frame(card, bg=card["bg"])
        form.pack(fill=X, padx=16)
        self.dhikr_interval_label, self.interval_box = self._selection(
            form, textvariable=self.dhikr_interval, values=(*range(2, 21), 30, 60))
        self.dhikr_duration_label, self.duration_box = self._selection(form, state="readonly")
        for box in (self.interval_box, self.duration_box):
            box.bind("<MouseWheel>", self._settings_wheel)
            box.bind("<<ComboboxSelected>>", self.save_adhkar)
        self.interval_box.bind("<Return>", self.save_adhkar)
        self.interval_box.bind("<FocusOut>", self.save_adhkar)
        self.interval_box.bind("<KeyRelease>", self._interval_edited)
        self.dhikr_preview = pref.rounded_action(card, c, self._ui_font, self.preview_adhkar)
        self.dhikr_preview.master.pack(fill=X, padx=16)
        self.dhikr_note = Label(card, bg=card["bg"], fg=c["muted"], font=self._ui_font(13))
        self.dhikr_note.pack(fill=X, padx=16, pady=(6, 0))

    def choose_seconds(self, _event=None):
        for box, key, choices in ((self.notification_box, "prayer_notification_seconds", NOTIFICATION_SECONDS),
                                  (self.seconds_box, "prayer_seconds", CLIP_SECONDS)):
            if box.current() >= 0:
                self.settings[key] = choices[box.current()]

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

    def edit_prayer_alerts(self):
        lang = self.language.get()
        rtl = lang == "ar"
        name_col, minutes_col = (2, 0) if rtl else (0, 2)
        side = "e" if rtl else "w"
        window = Toplevel(self.root)
        window.title(self.per_prayer_button["text"])
        window.transient(self.root)
        window.configure(bg=self.colors["card"])
        window.grab_set()
        style = ttk.Style(window)
        palette = self.colors
        style.configure("PrayerAlerts.TFrame", background=palette["card"])
        for component in ("TLabel", "TCheckbutton", "TButton"):
            style.configure(f"PrayerAlerts.{component}", background=palette["card"],
                            foreground=palette["text"], font=self._ui_font(13))
        style.map("PrayerAlerts.TButton", background=[("active", palette["selection"])])
        content = ttk.Frame(window, padding=16, style="PrayerAlerts.TFrame")
        content.pack(fill=BOTH, expand=True)
        choices = (
            tr(lang, "Default", "افتراضي", "Par défaut", "Standard"),
            tr(lang, "Mute", "صامت", "Silencieux", "Stumm"),
            tr(lang, "Chime", "نغمة", "Carillon", "Klang"),
            tr(lang, "Athan", "الأذان", "Adhan", "Adhan"),
        )
        keys = ("default", "mute", "chime", "athan")
        ttk.Label(content, style="PrayerAlerts.TLabel", text=tr(lang, "Sound", "الصوت", "Son", "Klang")).grid(row=0, column=1)
        ttk.Label(content, style="PrayerAlerts.TLabel", text=tr(lang, "Minutes before", "دقائق قبل الصلاة",
                                    "Minutes avant", "Minuten vorher")).grid(row=0, column=minutes_col)
        controls = {}
        for row, (code, arabic) in enumerate(PRAYERS, 1):
            ttk.Label(content, style="PrayerAlerts.TLabel", text=self.display_prayer_name(code, arabic, lang)).grid(
                row=row, column=name_col, sticky=side, padx=8, pady=4)
            mode = ttk.Combobox(content, values=choices, state="readonly", width=16,
                               style="Prayer.TCombobox", justify="right" if rtl else "left")
            mode.current(keys.index(self.settings["prayer_audio"][code]))
            mode.grid(row=row, column=1, padx=4)
            minutes = ttk.Spinbox(content, from_=0, to=60, width=8)
            current = self.settings["prayer_reminders"][code]
            minutes.set("" if current is None else str(current))
            minutes.grid(row=row, column=minutes_col, padx=4)
            if not self.reminder_enabled.get():
                minutes.configure(state="disabled", takefocus=False)
            if not self.prayer_sound.get():
                mode.configure(state="disabled", takefocus=False)
            controls[code] = mode, minutes
        file_path = StringVar(window, value=self.settings["full_adhan_file"])
        native = BooleanVar(window, value=self.settings["windows_toasts"])

        def choose_file():
            path = filedialog.askopenfilename(parent=window, filetypes=[("WAV", "*.wav")])
            if path:
                file_path.set(path)

        ttk.Label(content, style="PrayerAlerts.TLabel", text=tr(lang, "Blank uses the default reminder. 0 turns it off.",
                  "اتركه فارغًا لاستخدام الافتراضي. ٠ للإيقاف.",
                  "Vide : rappel par défaut. 0 : désactivé.",
                  "Leer: Standard. 0: aus.")).grid(row=6, column=0, columnspan=3, sticky=side, pady=6)
        audio_state = "normal" if self.prayer_sound.get() else "disabled"
        ttk.Button(content, state=audio_state, style="PrayerAlerts.TButton", text=tr(lang, "Choose full Athan WAV", "اختر ملف الأذان",
                   "Choisir le WAV de l’adhan", "Adhan-WAV wählen"), command=choose_file).grid(row=7, column=name_col)
        ttk.Entry(content, state=audio_state, textvariable=file_path, justify="right" if rtl else "left").grid(row=7, column=0 if rtl else 1, columnspan=2, sticky="ew")
        ttk.Checkbutton(content, style="PrayerAlerts.TCheckbutton", text=tr(lang, "Windows notifications", "إشعارات ويندوز",
                        "Notifications Windows", "Windows-Benachrichtigungen"),
                        variable=native).grid(row=8, column=0, columnspan=3, sticky=side, pady=6)

        def apply():
            levels = {}
            reminders = {}
            try:
                for code, (mode, minutes) in controls.items():
                    raw = minutes.get().strip()
                    value = int(raw) if raw else None
                    if value is not None and not 0 <= value <= 60:
                        raise ValueError
                    levels[code] = keys[mode.current()]
                    reminders[code] = value
            except ValueError:
                messagebox.showerror(window.title(), tr(lang, "Enter minutes from 0 to 60.", "أدخل من ٠ إلى ٦٠ دقيقة.",
                                     "Entrez de 0 à 60 minutes.", "0 bis 60 Minuten eingeben."), parent=window)
                return
            self.settings.update(prayer_audio=levels, prayer_reminders=reminders,
                                 full_adhan_file=file_path.get().strip(), windows_toasts=bool(native.get()))
            window.destroy()

        ttk.Button(content, style="PrayerAlerts.TButton", text=tr(lang, "Apply", "تطبيق", "Appliquer", "Übernehmen"),
                   command=apply).grid(row=9, column=minutes_col, sticky=side)
        window.bind("<Escape>", lambda _event: window.destroy())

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
        self.dhikr_interval_label.configure(text=tr(self.language.get(), "Interval (minutes)", "الفاصل بالدقائق",
                                                    "Intervalle (minutes)", "Intervall (Minuten)"))
        self.dhikr_preview.configure(text=t["dhikr_preview"])
        self.interval_box.configure(justify=side)
        seconds = [seconds_text(n, self.language.get()) for n in CLIP_SECONDS]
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
        if not minutes and not self.dhikr_enabled.get():
            self.dhikr_interval.set(str(self.settings["adhkar_minutes"]))
        values = dict(adhkar_minutes=minutes or self.settings["adhkar_minutes"],
                      adhkar_enabled=bool(self.dhikr_enabled.get()),
                      adhkar_seconds=5 + self.duration_box.current(),
                      adhkar_sound=bool(self.dhikr_sound.get()))
        self._adhkar_note()
        changed = {key for key, value in values.items() if self.settings[key] != value}
        if not changed:
            return
        self.settings.update(values)


    def _bind_settings_focus(self, parent):
        for widget in parent.winfo_children():
            if isinstance(widget, (Button, Checkbutton, Entry, ttk.Combobox, ttk.Scale)):
                widget.bind("<FocusIn>", self._reveal_setting, add="+")
            self._bind_settings_focus(widget)

    def _reveal_setting(self, event):
        canvas = self.settings_canvas
        if self.current_page != "settings" or not canvas.winfo_ismapped() or not event.widget.winfo_ismapped():
            return
        top = event.widget.winfo_rooty() - canvas.winfo_rooty()
        bottom = top + event.widget.winfo_height()
        height = canvas.winfo_height()
        delta = top-6 if top < 0 else bottom-height+6 if bottom > height else 0
        if delta:
            canvas.yview_moveto((canvas.canvasy(0)+delta)/max(1, self.settings_panel.winfo_height()))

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
                                tr(self.language.get(), "Automatic location is not available in this build. Enter your city and country manually.",
                                   "الموقع التلقائي غير متاح. أدخل المدينة والدولة يدويًا.", "Localisation indisponible. Saisissez votre ville et votre pays.", "Standort nicht verfügbar. Stadt und Land manuell eingeben."))
            return
        if not messagebox.askyesno(self.root.title(),
                                   tr(self.language.get(), "Allow Miqat to request your Windows location? You can change this later in Windows Settings.",
                                      "هل تسمح لميقات بطلب موقعك من ويندوز؟ يمكن تغيير الإذن لاحقًا.", "Autoriser Miqat à demander votre position à Windows ? Ce choix peut être modifié dans les paramètres.", "Darf Miqat deinen Standort bei Windows anfragen? Du kannst dies später in den Einstellungen ändern.")):
            return
        try:
            os.startfile("ms-settings:privacy-location")
        except OSError:
            pass
        self.location_button.configure(state="disabled")
        self._location_state = "pending"
        self._location_message()
        snapshot = (self.location_button, self.city.get(), self.country.get())
        threading.Thread(target=self._detect_location, args=(snapshot,), daemon=True).start()

    def _location_message(self):
        lang = self.language.get()
        state = getattr(self, "_location_state", "")
        messages = {
            "invalid": TEXT[lang]["no_data"],
            "pending": tr(lang, "Requesting your location…", "جارٍ تحديد الموقع…", "Localisation en cours…", "Standort wird ermittelt…"),
            "failed": tr(lang, "Location unavailable — enter a city and country manually.", "تعذر تحديد الموقع. أدخل المدينة والدولة يدويًا.", "Localisation indisponible. Saisissez la ville et le pays.", "Standort nicht verfügbar. Stadt und Land manuell eingeben."),
            "found": tr(lang, "Location found: {}. Save to use it.", "تم تحديد الموقع: {}. احفظ لاستخدامه.", "Lieu détecté : {}. Enregistrez pour l’utiliser.", "Standort gefunden: {}. Zum Übernehmen speichern.").format(self.city.get()+", "+self.country.get()),
        }
        self.location_status.configure(text=messages.get(state, ""))

    async def _windows_position(self):
        access = await Geolocator.request_access_async()
        access_name = getattr(access, "name", str(access)).lower()
        if "allowed" not in access_name:
            raise PermissionError("Windows location access was not allowed")
        locator = Geolocator()
        position = await locator.get_geoposition_async()
        point = position.coordinate.point.position
        return float(point.latitude), float(point.longitude)

    def _detect_location(self, snapshot):
        try:
            latitude, longitude = asyncio.run(self._windows_position())
            result = self._nearest_city(latitude, longitude)
            if not result:
                raise LookupError("No nearby city was found in the bundled city directory")
            error = None
        except Exception as exc:
            result, error = None, str(exc)

        def finish():
            if self.closing or snapshot[0] is not self.location_button:
                return
            if snapshot[1:] != (self.city.get(), self.country.get()):
                self.location_button.configure(state="normal")
                self._location_state = ""
                self._location_message()
            elif error is None:
                self._apply_detected_location(*result)
            else:
                self._location_failed(error)
        if not self.closing:
            self.root.after(0, finish)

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
        self._location_state = "found"
        self._location_message()
        self.location_button.configure(state="normal")

    def _location_failed(self, error):
        self._location_state = "failed"
        self._location_message()
        self.location_button.configure(state="normal")
        messagebox.showwarning(self.root.title(), self.location_status["text"] + "\n\n" + error)

    def update_zone(self, event=None):
        key = (self.country_info().get("code") or "") + "|" + self.city_api()
        opts = REVIEW.get(key)
        self.zone_label.configure(text=tr(self.language.get(), "Time zone · recommended first", "المنطقة الزمنية · الخيار الأول مقترح", "Fuseau horaire · premier choix recommandé", "Zeitzone · erste Option empfohlen"))
        if self.zone_key == key:
            return
        self.zone_key = key
        self.zone_form.pack_forget()
        self.zone_box.pack_forget()
        if opts:
            self.zone_box.pack(fill=BOTH, expand=True)
            self.zone_form.pack(fill=X, padx=16, pady=(10, 0))
            self.zone_box.configure(values=opts)
            saved = self.settings.get("zones", {}).get(key)
            self.zone_box.set(saved if saved in opts else opts[0])


    def is_friday(self) -> bool:
        return self.now_for_location().weekday() == 4

    def display_prayer_name(self, code: str, arabic_name: str, lang: str | None = None, day=None) -> str:
        lang = lang or self.language.get()
        if code == "Sunrise":
            return tr(lang, "Sunrise", "الشروق", "Lever du soleil", "Sonnenaufgang")
        if code == "Dhuhr" and (day.weekday() == 4 if day else self.is_friday()):
            return tr(lang, "Jumu'ah", "الجمعة", "Prière du vendredi", "Freitagsgebet")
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
            friday_stage = "الأذان الأول" if _target.weekday() == 4 and code == "Dhuhr" else None
            self.show_alert(False, ar_name, code, friday_stage=friday_stage, preview_minutes=self.lead_minutes, prayer_target=_target)
        else:
            self.show_alert(False, preview_minutes=self.lead_minutes)

    def test_now_alert(self):
        item = self.next_prayer()
        if item:
            code, ar_name, _target = item
            friday_stage = "الأذان الثاني" if _target.weekday() == 4 and code == "Dhuhr" else None
            self.show_alert(True, ar_name, code, friday_stage=friday_stage, prayer_target=_target)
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
        toast = getattr(self, "update_toast", None)
        if toast is not None and toast.winfo_exists():
            toast.destroy()
            self.show_update_toast()
        self.language_box.set(LANGUAGES[lang])
        self.theme_box.configure(values=list(THEME_NAMES[lang].values()))
        self.theme_box.set(THEME_NAMES[lang][self.theme.get()])
        for i, (key, tile) in enumerate(self.theme_tiles.items()):
            tile.master.grid_configure(column=1-i if rtl else i, padx=(6, 0) if i != rtl else (0, 6))
            tile.configure(text=("✓  " if key == self.theme.get() else "") + THEME_NAMES[lang][key])
        self.profile_box.configure(values=[tr(lang, k, *METHOD_LABELS[v]) for k,v in CALCULATION_METHODS.items()])
        self.profile_box.current(tuple(CALCULATION_METHODS).index(self.method_key()))
        self.sync_calculation()
        self.per_prayer_button.configure(text=tr(lang, "Per-prayer alerts", "تنبيهات كل صلاة",
                                                "Alertes par prière", "Hinweise je Gebet"))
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
        self.city_box.placeholder.configure(text=tr(self.language.get(), "Search city", "ابحث عن المدينة", "Rechercher une ville", "Stadt suchen"))
        self.country_box.placeholder.configure(text=tr(self.language.get(), "Search country", "ابحث عن الدولة", "Rechercher un pays", "Land suchen"))
        for widget, words in (
            (self.alert_heading, ("Alert timing", "توقيت التنبيهات", "Horaires des alertes", "Zeitpunkt der Hinweise")),
            (self.audio_heading, ("Sound & adhan", "الصوت والأذان", "Son et adhan", "Ton und Adhan"))):
            widget.configure(text=tr(lang, *words), anchor="e" if rtl else "w")
        for row, _, label, detail, field in self.form_rows:
            if label is self.language_label:
                detail.configure(text=tr(lang, "Updates all pages immediately.", "تتغير لغة الصفحات فورًا.",
                    "La langue change immédiatement.", "Ändert die Sprache sofort."))
            elif label is self.theme_label:
                detail.configure(text=tr(lang, "Preview the light or dark theme.", "عاين المظهر النهاري أو الليلي.",
                    "Essayez le thème clair ou sombre.", "Helles oder dunkles Design testen."))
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
        self.volume_label.configure(anchor="e" if rtl else "w")
        self.adjust_volume(self.settings["adhan_volume"])
        self.notification_label.config(text=tr(lang, "Show prayer-time notification for",
            "مدة ظهور إشعار دخول وقت الصلاة", "Durée de l’alerte à l’heure de la prière",
            "Anzeigedauer der Gebetsbenachrichtigung"), anchor="e" if rtl else "w")
        self.seconds_label.config(text=tr(lang, "Adhan clip length", "مدة مقطع الأذان",
            "Durée de l’extrait de l’adhan", "Länge des Adhan-Ausschnitts"), anchor="e" if rtl else "w")
        for box, key, choices in ((self.notification_box, "prayer_notification_seconds", NOTIFICATION_SECONDS),
                                  (self.seconds_box, "prayer_seconds", CLIP_SECONDS)):
            box.configure(values=[seconds_text(n, lang) for n in choices], justify="right" if rtl else "left")
            box.current(choices.index(self.settings[key]))
        self.stop_audio.configure(text="■  " + t["stop_audio"], disabledforeground=self.colors["muted"], pady=2, state="normal" if self.adhan_job else "disabled")
        self.stop_audio.pack_configure(side="bottom", fill=X, pady=(4, 0))
        self.test_now_button.config(text=t["test_now"])
        for i, test in enumerate((self.test_soon_button, self.test_now_button)):
            col = 1-i if rtl else i
            test.master.grid(row=0, column=col, sticky="ew", ipady=3, padx=(4, 0) if col else (0, 4))
        self.location_section.config(text=tr(self.language.get(), "Choose your country and city and see prayer times calculated accordingly.", "اختر دولتك ومدينتك لحساب أوقات الصلاة.", "Sélectionnez votre pays et votre ville pour calculer les horaires.", "Wähle Land und Stadt für die Berechnung der Gebetszeiten."))
        self.location_button.configure(text=tr(self.language.get(), "Use my location automatically", "استخدام موقعي تلقائياً", "Détecter ma position", "Standort automatisch ermitteln"))
        self._location_message()
        self.location_button.configure(wraplength=245)
        self.location_button.master.pack(side=RIGHT if rtl else LEFT)
        self.location_credit.pack(side=LEFT if rtl else RIGHT)
        self.location_rows[2][2].config(text=t["method"] if lang != "en" else "Calculation profile")
        descriptions = tr(lang,
            ("Search and select your country.", "Search and select your city.", "Method used to calculate prayer times."),
            ("ابحث عن دولتك واخترها.", "ابحث عن مدينتك واخترها.", "الطريقة المستخدمة لحساب أوقات الصلاة."),
            ("Recherchez votre pays.", "Recherchez votre ville.", "Méthode de calcul des horaires."),
            ("Land suchen und auswählen.", "Stadt suchen und auswählen.", "Berechnungsgrundlage für die Gebetszeiten."))
        for (_, _, label, desc, _), text in zip(self.location_rows, descriptions):
            label.configure(anchor="e" if rtl else "w")
            desc.configure(text=text, anchor="e" if rtl else "w", justify=RIGHT if rtl else LEFT)
        self.translate_offsets()
        for key in self.cards:
            self._render_card(key)
        self.note_label.config(text=t["api_note"])
        if hasattr(self, "desktop"):
            self.desktop.render()
            self.desktop.counter.refresh()
        for key,ar,en,fr,de in [
            ("counter","عرض الصلاة القادمة في شريط المهام","Show next prayer by the taskbar","Afficher la prochaine prière près de la barre des tâches","Nächstes Gebet an der Taskleiste anzeigen"),
            ("remaining","عرض الوقت المتبقي للصلاة القادمة","Show time remaining","Afficher le temps restant","Verbleibende Zeit anzeigen"),
            ("hide_full","إخفاء العداد عند ملء الشاشة","Hide during full-screen games and apps","Masquer en plein écran","Im Vollbildmodus ausblenden")]:
            self.flag_boxes[key].configure(text=tr(lang,en,ar,fr,de),anchor="e" if rtl else "w")
        self.auto_box.configure(anchor="e" if rtl else "w",
            text=tr(self.language.get(), "Check for updates automatically and notify me", "البحث تلقائيًا عن التحديثات وإشعاري عند توفرها", "Rechercher les mises à jour et me prévenir", "Automatisch nach Updates suchen und mich benachrichtigen"))
        self.translate_background(rtl)
        self.translate_iqama()
        self._translate_adhkar(t, rtl)
        anchor, side = ("e", RIGHT) if rtl else ("w", LEFT)


        for label in (self.location_section,
                       self.city_label, self.country_label, self.language_label,
                       self.theme_label, self.lead_label, self.enabled_box,
                       self.reminder_enabled_box, self.adhan_enabled_box, self.status_label, self.note_label,
                       self.location_button, self.location_status):
            label.configure(anchor=anchor, justify=side)
        for box in (self.city_box, self.country_box,
                    self.language_box, self.theme_box, self.lead_box, self.profile_box):
            box.configure(justify=side)
        if not hasattr(self, "desktop"):
            self.footer_update_button.configure(text=tr(lang, "Check for updates", "التحقق من التحديثات",
                "Rechercher des mises à jour", "Nach Updates suchen"), state="disabled")
        self.sync_dependencies()
        self._render_navigation()
        self.root.after_idle(self._layout_settings)

    def _size_settings(self, _event=None):
        if self.current_page != "settings":
            return
        rtl = self.language.get() == "ar"
        side = LEFT if rtl else RIGHT
        width = self.settings_page.winfo_width()
        if self.preview_strip.winfo_manager():
            # Keep previews pinned within reach even when the alert form scrolls.
            bottom = max(6, self.settings_page.winfo_height() - 714)
            self.preview_strip.pack_configure(pady=(0, bottom))
        art = 390 if width >= 1050 else 280 if width >= 760 else 0
        if width - art < 700:
            art = 0
        if art:
            self.settings_visual.configure(width=art)
            self.settings_visual.pack(side=side, fill=Y, before=self.settings_content)
        else:
            self.settings_visual.pack_forget()
        compact = self.root.winfo_width() < 1000
        lang = self.language.get()
        self.save_button.configure(text=("⟳   " + (tr(lang, "Save", "حفظ", "Enregistrer", "Speichern")
                                                   if compact else TEXT[lang]["save_refresh"])))
        self.minimize_button.configure(text=tr(lang, "←   Overview", "نظرة عامة   →", "←   Aperçu", "←   Übersicht"))
        for button, gap in ((self.save_button, 18), (self.minimize_button, 10)):
            button.master.configure(width=button.winfo_reqwidth()+18)
            button.master.pack(side=side, padx=(gap, 0) if rtl else (0, gap))
        self.footer_updates.pack(side=RIGHT if rtl else LEFT, padx=18)
        self.footer_messages.pack(side=side, fill=X, expand=True, padx=4)
        available = (self.root.winfo_width() - self.footer_updates.winfo_reqwidth()
                     - self.save_button.master.winfo_reqwidth() - self.minimize_button.master.winfo_reqwidth() - 84)
        for label in (self.save_hint, self.status_label):
            label.configure(wraplength=max(100, available))
        if available < 185:
            self.status_label.pack_forget()
        elif not self.status_label.winfo_manager():
            self.status_label.pack(before=self.save_hint)
        self._layout_settings()

    def _paint_artwork(self, event):
        size = (self.artwork.winfo_width(), self.artwork.winfo_height()) if event is self.artwork else (event.width, event.height)
        if min(size) < 2:
            return
        key = size, self.section, self.theme.get(), self.language.get() == "ar"
        if getattr(self, "_art_key", None) == key and self._settings_visual_photo:
            return
        self._art_key = key
        code = {"prayers": "Maghrib", "iqama": "Asr", "adhkar": "Fajr",
                "location": "Dhuhr", "offsets": "Asr", "appearance": "Fajr",
                "background": "Maghrib"}.get(self.section, "Isha")
        art = ImageOps.fit(scenes.landscape(code), size, Image.Resampling.LANCZOS, centering=(.91, .5))
        fade = Image.linear_gradient("L").rotate(90).resize(size).point(
            lambda v: 255 - (160 if key[2] == "dark" else 135) * (v/255)**.65)
        art.paste(self.colors["page"], (0, 0, *size), fade)
        if key[3]:
            art = ImageOps.mirror(art)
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
        mode = (width, compact, h < 450, self.language.get(), self.section)
        if self._settings_layout_mode != mode:
            self._settings_layout_mode = mode
            dense = h < 450 or (compact and self.section in ("adhkar", "prayers"))
            self.settings_quickbar.configure(padx=pad, pady=4 if dense else 10)
            for _, title, _, body, *_ in self.cards.values():
                title.master.pack_configure(pady=(6, 5) if dense else (14, 12))
                body.pack_configure(pady=(6, 7) if dense else (14, 16))
            self.page_title.configure(font=self._ui_font(28 if compact else 34, True))
            self.at_label.pack_configure(pady=(2, 2) if compact else (10, 5))
            short = dense and h < 450
            self.notification_label.pack_configure(pady=(3, 1) if short else (12, 4))
            for heading in (self.alert_heading, self.audio_heading):
                heading.pack_configure(pady=(0, 2 if short else 8))
            for label in (self.at_label, self.seconds_label, self.notification_label):
                label.configure(font=self._ui_font(14 if compact else 15, True))
            if dense and h < 450:
                self.page_title.pack_forget()
            else:
                self.page_title.pack(before=self.card_slot, fill=X, padx=pad, pady=(0 if compact else 6, 0))
            self.settings_subtitle.configure(wraplength=width)
            if dense:
                self.settings_subtitle.pack_forget()
            else:
                self.settings_subtitle.pack(before=self.card_slot, fill=X, padx=pad, pady=(4, 12 if compact else 22))
            self.card_slot.pack_configure(padx=pad)
            self.location_section.configure(wraplength=max(100, width-104))
            for label in (self.location_status, self.offset_note, self.note_label, self.iq_note, self.background_hint):
                label.configure(wraplength=max(100, width-48))
            for _, title, *_ in self.cards.values():
                title.configure(wraplength=max(120, width-106))
            for parts in self.location_rows + self.form_rows:
                pref.layout_row(parts, width, rtl, compact)
            slots = self.settings_quickbar.pack_slaves()
            for i, slot in enumerate(slots):
                gap = 8 if i < len(slots)-1 else 0
                slot_width = (width-8*(len(slots)-1))//len(slots)
                slot.configure(width=slot_width)
                slot.winfo_children()[0].configure(wraplength=max(90, slot_width-45))
                slot.pack_configure(padx=(gap, 0) if rtl else (0, gap))
            self.preview_strip.configure(padx=pad)
            for button in (self.test_soon_button, self.test_now_button):
                button.configure(wraplength=width//2-36)
            self.dhikr_note.configure(wraplength=width-52)
            self.counter_hint.configure(wraplength=width-82)
            paired = width >= 530
            for i, controls in enumerate((self.alert_controls, self.banner_controls)):
                col = (1-i if rtl else i) if paired else 0
                controls.grid(row=0 if paired else i, column=col, columnspan=1 if paired else 2,
                              sticky="new", padx=((6, 18) if col else (18, 6)) if paired else 18, pady=3)
            for box in self.switches:
                narrow = paired and box.master.master in (self.alert_controls, self.banner_controls)
                pref.layout_switch(box, self._switch_images, rtl, width//2-38 if narrow else width-46)
                if narrow:
                    box.pack_configure(pady=3 if short else 5 if dense else 7)
                    box.master.pack_configure(pady=(0, 3 if short else 5 if dense else 8))
            for label in (self.lead_label, self.at_label, self.seconds_label, self.notification_label):
                label.configure(wraplength=max(100, (width//2 if paired else width)-42),
                                justify=RIGHT if rtl else LEFT)
        start, end = canvas.yview()
        at_bottom = start > 0 and end >= 1
        height = max(h, panel.winfo_reqheight())
        canvas.itemconfigure(self.settings_window, width=w, height=height)
        canvas.configure(scrollregion=(0, 0, w, height))
        # Keep the canvas clean like the Miqat design prototype. Scrolling
        # remains available through the canvas/wheel, but a default ttk bar
        # should not compete with the custom controls or artwork.
        self.settings_scrollbar.pack_forget()
        if height <= h:
            canvas.yview_moveto(0)
        elif at_bottom and canvas.yview()[1] < 1:
            canvas.yview_moveto(1)

    def choose_tile(self, index):
        if self.theme_box.current() != index:
            self.theme_box.current(index)
            self.change_theme()

    def change_theme(self, _event=None):
        """Rebuild the compact UI with the selected light/dark palette."""
        names = THEME_NAMES[self.language.get()]
        theme_key = next(key for key, value in names.items() if value == self.theme_box.get())
        self.theme.set(theme_key)
        self.settings["theme"] = theme_key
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
        self.ui_scale = "1"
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
        self._load_theme_icons()
        self.stop_adhan()
        self._close_banner()
        for child in list(self.root.winfo_children()):
            child.destroy()
        self._main_canvas_cache_key = None
        self._build_ui()
        self.apply_language()
        if getattr(getattr(self, "desktop", None), "release", None):
            self.show_update_toast()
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
            self.status_key = "no_data"
            self.status.set(TEXT[self.language.get()]["no_data"])
            self._toggle_card("location", True)
            self._location_state = "invalid"
            self._location_message()
            return
        self.update_zone()
        if self.zone_key in REVIEW:
            self.settings.setdefault("zones", {})[self.zone_key] = self.zone_box.get()
        self.settings.update({
            "keep_running": bool(self.keep_running.get()),
            "auto_updates": True,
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
        if any(self.settings.get(key) != self.committed.get(key) for key in ("city", "country")):
            self.settings["coordinates"] = {}
        change_startup = self.startup_available and self.autostart.get() != bool(self.startup_original)
        if change_startup:
            command = desktop.startup_command() if self.autostart.get() else None
            try:
                desktop.set_startup_value(command)
            except OSError as exc:
                self._toggle_card("background", True)
                msg = tr(self.language.get(), "Unable to change Windows startup", "تعذّر تغيير التشغيل مع ويندوز", "Impossible de modifier le démarrage de Windows", "Windows-Autostart konnte nicht geändert werden")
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
        changed=any(old.get(k)!=self.committed.get(k) for k in ("city","country","method","zones","prayer_offsets","calculation_auto","school","latitudeAdjustmentMethod","tune","coordinates"))
        self._location_state = ""
        self.apply_language()
        self.save_hint.configure(text=tr(self.language.get(), "Settings saved ✓", "تم حفظ الإعدادات ✓", "Paramètres enregistrés ✓", "Einstellungen gespeichert ✓"))
        if getattr(self, "_save_hint_job", None):
            self.root.after_cancel(self._save_hint_job)
        self._save_hint_job = self.root.after(2000, self.reset_save_hint)
        if self.status_key == "no_data" and self.timings:
            self.status_key = "ready"
            self.status.set(TEXT[self.language.get()]["ready"])
        if any(old.get(k) != self.committed.get(k) for k in ("city", "country", "zones")):
            self.last_alerts.clear()
        if changed or not self.timings:
            self.tomorrow = self.previous_times = None
            self.timings, self.date_info, self.base_timings = {}, {}, {}
            self.draw_schedule()
            if hasattr(self,"desktop"):
                self.desktop.counter.refresh()
            self.status_key="loading"
            self.status.set(TEXT[self.language.get()]["loading"])
            self.fetch_today()
        else:
            self.update_next()

    def reset_save_hint(self):
        if self.section == "taskbar":
            self.save_hint.configure(text=tr(self.language.get(), "Taskbar changes apply immediately.",
                "تُطبّق تغييرات شريط المهام فورًا.", "Les modifications s’appliquent immédiatement.",
                "Änderungen gelten sofort."))
            return
        self.save_hint.configure(text=tr(self.language.get(), "Changes are applied when you save.", "تُطبّق التغييرات عند الحفظ.", "Enregistrez pour appliquer les modifications.", "Änderungen werden beim Speichern übernommen."))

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
            custom = settings.get("coordinates")
            if custom:
                lat, lon = prayer_calendar.coordinates(custom.get("latitude"), custom.get("longitude"))
                code, zone = prayer_calendar.nearest_region(lat, lon, COUNTRY_OPTIONS, directory)
                point = (lat, lon, zone)
            elif point:
                lat, lon, zone = point
                key = code + "|" + city
                saved = settings.get("zones", {}).get(key)
                if saved in REVIEW.get(key, []):
                    point = (lat, lon, saved)
            spec = prayer_calendar.request_for(settings, code, point, CALCULATION_METHODS)
            calendar = prayer_calendar.Calendar(APP_DIR / "calendars", spec, validated_times, polar_day)
            day, tz, month = calendar.current()
            previous_day = day - timedelta(days=1)
            future_day = day + timedelta(days=1)

            previous = month.get(previous_day)
            if not previous:
                _, old = calendar.month(previous_day, cached_only=True)
                previous = old.get(previous_day)

            def accept():
                if request_id != self.request_id:
                    return
                data, values, self.estimated = month[day]
                self.timezone, self.fetch_date = tz, day
                alert_location = prayer_calendar.digest(spec)
                if getattr(self, "alert_location", None) != alert_location:
                    self.alert_location = alert_location
                    self.last_alerts = prayer_calendar.read_alerts(APP_DIR / "alerts.json", alert_location, day)
                self.date_info = data["date"]
                self.base_timings = values
                self.timings = self._apply_prayer_offsets(values, settings)
                before = previous
                self.previous_times = (
                    (previous_day, self._apply_prayer_offsets(before[1], settings)) if before else None)
                self.tomorrow = next_schedule(month.get(future_day))
                self._data_ready()

            def next_schedule(row):
                if row:
                    data, values, estimated = row
                    return future_day, (data, self._apply_prayer_offsets(values, settings), estimated)
                return None

            if not self.closing:
                self.root.after(0, accept)
            try:
                _, following = calendar.month(prayer_calendar.shift(day, 1))
            except (OSError, ValueError, KeyError, TypeError):
                return
            if future_day in following and not self.closing:
                def accept_following():
                    if request_id == self.request_id:
                        self.tomorrow = next_schedule(following[future_day])
                        self.update_next()
                self.root.after(0, accept_following)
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
        if self.current_page == "settings" and self.section == "taskbar":
            self._preview_counter()
        self.update_next()

    def _data_failed(self, _error: str):
        self.retry_at = None if _error == "Invalid coordinates" else time.monotonic() + 60
        if self.timings and self.fetch_date==self.now_for_location().date():
            self._data_ready()
            return
        self.loading = False
        self.timings = {}
        self.status_key = "error"
        self.status.set(_error if _error in ("Invalid coordinates", "Missing city or country")
                        else TEXT[self.language.get()]["error"])
        self.next_name.set("—")
        self.next_time.set("—")
        self.next_countdown.set(TEXT[self.language.get()]["no_data"])
        self.date_info = {}
        self.draw_schedule()

    def draw_schedule(self):
        if hasattr(self, "main_canvas"):
            self.draw_main_canvas()
        if hasattr(self, "schedule_preview"):
            self.refresh_offset_preview()
            self.paint_schedule_preview()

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
        # Sunrise is part of the visible schedule but has no iqamah interval.
        if code not in self.timings or code not in dict(PRAYERS):
            return "—"
        key="Friday" if code=="Dhuhr" and now.weekday()==4 else code
        delay=self.iq_delay(key)
        if not delay:
            return "—"
        h,m=map(int,self.timings[code].split(":"))
        target=now.replace(hour=h,minute=m,second=0,microsecond=0)+timedelta(minutes=delay)
        return format_clock(target.strftime("%H:%M"),self.language.get())

    def prayer_events(self, now, *, forecast=False):
        """Keep the schedule date for deduplication, even across midnight."""
        today = now.date()
        tomorrow = today + timedelta(days=1)
        schedules = [(today, self.timings)]
        if self.previous_times and self.previous_times[0] == today - timedelta(days=1):
            schedules.append(self.previous_times)
        if self.tomorrow and self.tomorrow[0] == tomorrow:
            schedules.append((tomorrow, self.tomorrow[1][1]))
        offsets = self.committed["prayer_offsets"]
        for day, times in schedules:
            previous = None
            rollover = 0
            for code, name in PRAYERS:
                if code not in times:
                    continue
                h, m = map(int, times[code].split(":")[:2])
                offset = offsets.get(code, 0)
                original = (60*h + m - offset) % 1440
                # At high latitudes the unadjusted Isha can follow midnight.
                if code == "Isha" and previous is not None and original < previous:
                    rollover = 1440
                previous = original
                midnight = datetime.combine(day, datetime.min.time(), tzinfo=now.tzinfo)
                target = midnight + timedelta(minutes=rollover + original + offset)
                # Normalize nonexistent local wall times at a DST transition.
                if now.tzinfo:
                    target = datetime.fromtimestamp(target.timestamp(), now.tzinfo)
                yield day, code, name, target

    def home_event(self, now):
        recent = [(target.timestamp(), code, name, target, day)
                  for day, code, name, target in self.prayer_events(now)
                  if 0 <= now.timestamp() - target.timestamp() < 1800]
        if recent:
            _, code, name, target, day = max(recent)
            return (code, self.display_prayer_name(code, name, day=day), target), target
        return self.next_prayer(now), None

    def counter_rows(self):
        return [(k,self.display_prayer_name(k,n),format_clock(self.timings[k],self.language.get()))
                for k,n in PRAYERS if k in self.timings]

    def next_prayer(self, now=None):
        now = now or self.now_for_location()
        upcoming = ((target.timestamp(), code, name, target, day)
                    for day, code, name, target in self.prayer_events(now, forecast=True)
                    if target.timestamp() > now.timestamp())
        item = min(upcoming, default=None)
        if item:
            _, code, name, target, day = item
            return code, self.display_prayer_name(code, name, day=day), target

    def update_next(self):
        now = self.now_for_location()
        item, iq_start = self.home_event(now)
        if not item:
            self.next_name.set("-")
            self.next_time.set("-")
            self.next_countdown.set(TEXT[self.language.get()]["no_data"])
            self.draw_main_canvas()
            return
        code, ar_name, target = item
        lang = self.language.get()
        if iq_start is not None:
            self.next_name.set(ar_name)
            self.next_time.set(format_clock(target.strftime("%H:%M"), lang))
            elapsed = max(0, int(now.timestamp() - iq_start.timestamp()))
            self.next_countdown.set(self.format_elapsed(elapsed, lang))
        else:
            self.next_name.set(ar_name)
            self.next_time.set(format_clock(target.strftime("%H:%M"), lang))
            self.next_countdown.set(self.format_remaining(math.ceil(target.timestamp()-now.timestamp()), lang))
        if hasattr(self, "main_canvas"):
            self.draw_main_canvas()

    @staticmethod
    def format_elapsed(total_seconds: int, lang: str) -> str:
        minutes = max(0, total_seconds) // 60
        span = minute_text(minutes, lang)
        return tr(lang, f"{span} ago", f"منذ {span}", f"Il y a {span}", f"Vor {span}")

    @staticmethod
    def format_remaining(total_seconds: int, lang: str) -> str:
        return f"{TEXT[lang]['remaining']}: {taskbar.duration(total_seconds)}"

    def check_prayers(self, now):
        prefs = self.committed
        if not prefs["enabled"]:
            return
        for day, code, name, target in sorted(self.prayer_events(now), key=lambda event: abs(event[3].timestamp() - now.timestamp())):
            friday = day.weekday() == 4 and code == "Dhuhr"
            kind = "Friday" if friday else code
            combined = prefs["iq_enabled"] and self.active_delay(kind) == 5
            minutes = prefs.get("prayer_reminders", {}).get(code)
            lead = (FRIDAY_FIRST_ADHAN_MINUTES if friday else prefs["lead_minutes"]) if minutes is None else minutes
            for actual, enabled, advance in ((True, prefs["adhan_enabled"] and not combined, 0),
                                              (False, prefs["reminder_enabled"] and lead > 0, lead)):
                remaining = target.timestamp() - now.timestamp()
                due = -600 < remaining <= 0 if actual else 0 < remaining <= advance * 60
                if not enabled or not due:
                    continue
                key = (day, code, "now" if actual else "soon")
                options = {"prayer_target": target, "late": actual and remaining <= -30}
                if friday and (actual or lead == FRIDAY_FIRST_ADHAN_MINUTES):
                    options["friday_stage"] = "الأذان الثاني" if actual else "الأذان الأول"
                if not actual:
                    options["preview_minutes"] = max(1, math.ceil(remaining / 60))
                if key not in self.last_alerts:
                    self._dispatch_prayer_alert(key, actual,
                        self.display_prayer_name(code, name, day=day), code, **options)
                    return

    def tick(self):
        try:
            self._tick()
        except (OSError, RuntimeError, ValueError, TclError) as exc:
            self._delivery("-", "timer", type(exc).__name__)
        finally:
            if not self.closing:
                self.root.after(1000, self.tick)

    def _tick(self):
        today = self.now_for_location().date()
        if not self.loading and (today != self.fetch_date or
                                 (self.retry_at is not None and time.monotonic() >= self.retry_at)):
            if today != self.fetch_date:
                self.previous_times = (self.fetch_date, self.timings.copy())
                self.timings = {}
                self.base_timings = {}
                self.date_info = {}
                self.last_alerts = {key for key in self.last_alerts
                                    if key[0] >= today - timedelta(days=1)}
                if self.tomorrow and self.tomorrow[0]==today:
                    data,self.timings,self.estimated=self.tomorrow[1]
                    self.date_info=data.get("date") or {}
                    self.tomorrow=None
                    self.draw_schedule()
            self.fetch_today()
        now = self.now_for_location()
        self.scheduled_alert = True
        try:
            self.check_prayers(now)
            self.check_iqama(now)
        finally:
            self.scheduled_alert = False
        if self.root.state() not in ("withdrawn","iconic") and self.current_page=="main":
            self.update_next()
        if self.counter_preview.winfo_ismapped():
            self._preview_counter()
        if hasattr(self,"desktop") and self.committed["counter"]:
            self.desktop.counter.tick()
        if self.dhikr_schedule.ready() and self.active_banner is None and self.adhan_job is None:
            self._show_adhkar()
            self.dhikr_schedule.restart(self.committed)

    def preview_adhkar(self):
        if self.banner_kind == "prayer" or self.adhan_job is not None:
            self._adhkar_note(waiting=True)
            return
        self._show_adhkar(preview=True)

    def _show_adhkar(self, preview=False):
        lang = self.language.get()
        overlay, canvas = self._new_banner("preview" if preview else "adhkar", adhkar.WIDTH, adhkar.HEIGHT)
        prefs=self.settings if preview else self.committed
        adhkar.draw_banner(canvas, self.dhikr_schedule.phrase(lang), lang, self.theme.get())
        self._slide_banner(overlay, adhkar.WIDTH, adhkar.HEIGHT, prefs["adhkar_seconds"] * 1000)
        if prefs["adhkar_sound"] and winsound and self.adhan_job is None:
            threading.Thread(target=reminder_audio.play, args=(winsound, "adhkar"), daemon=True).start()

    def _close_banner(self, *, finished=False):
        overlay = self.active_banner
        if overlay is None:
            return
        self.active_banner = None
        self.banner_kind = None
        if overlay.slide_job:
            overlay.after_cancel(overlay.slide_job)
        if not finished and self.adhan_job is not None:
            self.stop_adhan()
        overlay.destroy()
        self._adhkar_note()

    def _new_banner(self, kind, width, height):
        self._close_banner(finished=True)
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
            canvas_bg = self.colors["panel"]
        overlay.configure(bg=canvas_bg)
        canvas = Canvas(overlay, width=width, height=height, bg=canvas_bg, highlightthickness=0, bd=0)
        canvas.pack(fill=BOTH, expand=True)
        return overlay, canvas

    def show_alert(self, is_now: bool, prayer_ar: str | None = None, prayer_en: str | None = None,
                   friday_stage: str | None = None, preview_minutes: int | None = None, iqama=None, prayer_target=None, late=False):
        """Show a polished top banner that slides down and retracts upward."""
        lang = self.language.get()
        if not prayer_ar:
            prayer_ar = "الصلاة" if lang == "ar" else "Prayer"
            prayer_en = "Prayer"
        prefs = self.committed if getattr(self, "scheduled_alert", False) else self.settings
        duration = minute_text(preview_minutes or int(prefs["lead_minutes"]), lang)
        prayer = self.display_prayer_name(prayer_en, prayer_ar, lang, prayer_target) if prayer_en else prayer_ar
        if prayer_en == "Prayer":
            prayer = tr(lang, "Prayer", "الصلاة", "la prière", "Gebet")
        hhmm = prayer_target.strftime("%H:%M") if prayer_target else self.timings.get(prayer_en)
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
        if lang in ("fr", "de"):
            if iqama is not None:
                headline = (f"{prayer} · Iqama dans 5 min" if lang == "fr" else f"{prayer} · Iqama in 5 Min.")
                if is_now:
                    headline = ("Adhan · " + headline)
            elif friday_stage:
                first_call = friday_stage == "الأذان الأول"
                headline = ("Vendredi · " + ("Premier adhan" if first_call else "Second adhan") if lang == "fr"
                            else "Freitag · " + ("Erster Adhan" if first_call else "Zweiter Adhan"))
            elif lang == "fr":
                headline = f"Heure de {prayer}" if is_now else f"{prayer} dans {duration}"
            else:
                headline = f"Jetzt: {prayer}" if is_now else f"{prayer} in {duration}"
        subline = format_clock(hhmm, lang) if hhmm else (tr(self.language.get(), "Preview", "معاينة", "Aperçu", "Vorschau"))
        if iqama is not None:
            subline=(tr(self.language.get(), "Iqamah ", "الإقامة ", "Iqama ", "Iqama "))+subline
            if preview_minutes:
                subline+= tr(self.language.get(), " · Preview", " · تجربة", " · Aperçu", " · Vorschau")
        if getattr(self, "estimated", False) and self.timings:
            subline += tr(self.language.get(), " · Estimated", " · تقديري", " · Estimation", " · Geschätzt")
        scheduled = getattr(self, "scheduled_alert", False)
        if late and is_now:
            prayer_clock = format_clock(prayer_target.strftime("%H:%M"), lang) if prayer_target else subline
            headline = tr(lang, f"{prayer} was at {prayer_clock}", f"كان وقت {prayer} الساعة {prayer_clock}",
                          f"{prayer} était à {prayer_clock}", f"{prayer} war um {prayer_clock}")
        toast = False
        if scheduled and prefs.get("windows_toasts", True):
            try:
                toast = prayer_calendar.toast(headline, subline,
                    lambda result: self._delivery(prayer_en or "Prayer", "toast", result))
            except (OSError, RuntimeError, ValueError):
                self._delivery(prayer_en or "Prayer", "toast", "Submission failed")
        try:
            overlay, canvas = self._new_banner("prayer", glass_banner.WIDTH, glass_banner.HEIGHT)
            overlay.attributes("-alpha", 0.96)
            progress = glass_banner.draw(canvas, is_now, lang, headline, subline,
                                         hhmm or self.now_for_location().strftime("%H:%M"), self.theme.get())
            self._start_prayer_banner(overlay, is_now, glass_banner.WIDTH, glass_banner.HEIGHT, progress, prayer_en)
        except (OSError, RuntimeError, ValueError, TclError):
            try:
                self._close_banner(finished=True)
            except TclError:
                pass
            if scheduled:
                self._delivery(prayer_en or "Prayer", "banner", "Display failed")
            audio = False if self.adhan_job is not None else self._try_prayer_audio(prefs, is_now, prayer_en)
            return bool(toast or audio)
        if scheduled:
            self._delivery(prayer_en or "Prayer", "banner", "shown")
        return True

    def _start_prayer_banner(self, overlay, is_now, width, height, progress=None, code=None):
        prefs = self.committed if getattr(self, "scheduled_alert", False) else self.settings
        hold_ms = (prefs["prayer_notification_seconds"] if is_now else 5) * 1000
        self._slide_banner(overlay, width, height, hold_ms, progress)
        self._try_prayer_audio(prefs, is_now, code)

    def _try_prayer_audio(self, prefs, is_now, code):
        try:
            return self._play_prayer_audio(prefs, is_now, code)
        except (OSError, RuntimeError, ValueError, TclError):
            if getattr(self, "scheduled_alert", False):
                self._delivery(code or "Prayer", "audio", "Playback failed")
            return False

    def _play_prayer_audio(self, prefs, is_now, code):
        choice = prefs.get("prayer_audio", {}).get(code, "default")
        mode = {"mute": "silent", "chime": "notes", "athan": "adhan"}.get(choice, prefs.get("at_sound"))
        if not winsound or not prefs["prayer_sound"] or mode == "silent":
            return False
        scheduled = getattr(self, "scheduled_alert", False)
        if not is_now and self.adhan_job is not None:
            return False
        self.stop_adhan()
        if is_now and mode == "adhan":
            level = prefs["adhan_volume"]
            if level == 0:
                return False
            try:
                supplied = prefs.get("full_adhan_file") if choice == "athan" else ""
                seconds = prefs["prayer_seconds"]
                source = Path(supplied) if supplied else glass_banner.ASSETS / "adhan_audio" / f"{seconds}.wav"
                clip = Path(self.audio_folder.name) / ("full-adhan.wav" if supplied else f"{seconds}.wav")
                duration = reminder_audio.scale_clip(source, clip, level) or seconds
                winsound.PlaySound(str(clip), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
                self.adhan_job = self.root.after(round(duration * 1000), self.stop_adhan)
                self.stop_audio.configure(state="normal")
                if scheduled:
                    self._delivery(code or "Prayer", "audio", "Athan submitted")
                return True
            except (OSError, RuntimeError, ValueError, EOFError, TypeError, wave.Error):
                if scheduled:
                    self._delivery(code or "Prayer", "audio", "Athan unavailable. Trying chime.")
        cue = "now" if is_now else "soon"

        def play():
            played = reminder_audio.play(winsound, cue)
            if scheduled:
                self._delivery(code or "Prayer", "audio", "chime played" if played else "audio output failed")
        threading.Thread(target=play, name="Miqat prayer chime", daemon=True).start()
        return True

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
                self._close_banner(finished=True)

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


