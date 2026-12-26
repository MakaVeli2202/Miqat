"""Verified monthly AlAdhan calendars. No network work in the Tk thread."""
import base64
import calendar
import subprocess
import hashlib
import json
import math
import os
import re
import tempfile
import threading
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

TUNE = ("Imsak", "Fajr", "Sunrise", "Dhuhr", "Asr", "Maghrib", "Sunset", "Isha", "Midnight")
PRAYERS = ("Fajr", "Dhuhr", "Asr", "Maghrib", "Isha")
CLOCKS = ("Fajr", "Sunrise", "Dhuhr", "Asr", "Maghrib", "Isha")
METHODS = {"SA": 4, "EG": 5, "US": 2, "CA": 2, "TR": 13, "KW": 9, "QA": 10,
           "SG": 11, "IR": 7, "PK": 1, "IN": 1, "BD": 1, "AF": 1}
HANAFI = {"TR", "PK", "IN", "BD", "AF"}
ZONES = {"Asia/Riyadh": "SA", "Africa/Cairo": "EG", "Europe/Istanbul": "TR",
         "Asia/Karachi": "PK", "Asia/Dhaka": "BD", "Asia/Kolkata": "IN",
         "Asia/Kuwait": "KW", "Asia/Qatar": "QA", "Asia/Singapore": "SG"}
LATITUDE_MODES = {1: "MIDDLE_OF_THE_NIGHT", 2: "ONE_SEVENTH", 3: "ANGLE_BASED"}


class InvalidLocation(ValueError):
    pass


def regional(code, zone=None):
    # Recommendations, not official mosque timetables. The offline gazetteer
    # supplies country and IANA zone for the selected or nearest city.
    region = code or ZONES.get(zone)
    return METHODS.get(region, 3), int(region in HANAFI), 3


def coordinates(lat, lon):
    if any(type(v) not in (int, float) or not math.isfinite(v) or abs(v) > limit
           for v, limit in ((lat, 90), (lon, 180))):
        raise InvalidLocation("Invalid coordinates")
    return lat, lon


def nearest_region(latitude, longitude, countries, directory):
    """Suggest a region using the nearest city in the offline gazetteer."""
    selected = (float("inf"), None, None)
    lat, lon = map(math.radians, (latitude, longitude))
    for country in countries.values():
        code = country["code"]
        for _, point in directory(code)[1].values():
            if not point:
                continue
            city_lat, city_lon, zone = point
            other = math.radians(city_lat)
            distance = (math.sin((other - lat) / 2) ** 2
                        + math.cos(lat) * math.cos(other)
                        * math.sin((math.radians(city_lon) - lon) / 2) ** 2)
            if distance < selected[0]:
                selected = (distance, code, zone)
    return selected[1:]

def request_for(prefs, code, point, methods):
    city, country = prefs["city"], prefs["country"]
    if not city.strip() or not country.strip():
        raise InvalidLocation("Missing city or country")
    zone = None
    if point:
        lat, lon, zone = point
        coordinates(lat, lon)
        try:
            ZoneInfo(zone)
        except (ZoneInfoNotFoundError, TypeError, ValueError):
            zone = None
        params = dict(latitude=lat, longitude=lon)
        if zone:
            params["timezonestring"] = zone
    else:
        params = dict(city=city, country=country)
    method, school, high = regional(code, zone) if prefs["calculation_auto"] else (
        methods[prefs["method"]], prefs["school"], prefs["latitudeAdjustmentMethod"])
    # Local prayer adjustments are applied after reading the *raw* calendar.
    # Only API-level tuning goes to the server. Each is applied exactly once.
    params.update(method=method, school=school, latitudeAdjustmentMethod=high,
                  tune=",".join(str(prefs["tune"][k]) for k in TUNE))
    return dict(version=1, city=city, country=country, code=code, params=params,
                endpoint="calendar" if point else "calendarByCity")


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def atomic(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf8", dir=path.parent, delete=False) as out:
        tmp = Path(out.name)
        try:
            json.dump(value, out, ensure_ascii=False, separators=(",", ":"))
            out.flush()
            os.fsync(out.fileno())
        except BaseException:
            out.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def shift(day, months):
    year, month = divmod(day.year * 12 + day.month - 1 + months, 12)
    return date(year, month + 1, 1)


def download(spec, month):
    params = spec["params"]
    url = "https://api.aladhan.com/v1/{}/{}/{}?{}".format(
        spec["endpoint"], month.year, month.month, urllib.parse.urlencode(params))
    with urllib.request.urlopen(url, timeout=15) as response:
        payload = json.loads(response.read(2_000_000))
    if payload.get("code") != 200 or not isinstance(payload.get("data"), list):
        raise ValueError("Calendar unavailable")
    return payload["data"]


def validate(rows, spec, month, validate_day):
    if not isinstance(rows, list) or len(rows) != calendar.monthrange(month.year, month.month)[1]:
        raise ValueError("Incomplete calendar")
    params = spec["params"]
    zone = params.get("timezonestring")
    result = {}
    for i, row in enumerate(rows):
        day = month + timedelta(days=i)
        meta = row["meta"]
        zone = zone or meta["timezone"]
        if not isinstance(zone, str) or not zone or meta["timezone"] != zone:
            raise ValueError("Inconsistent timezone")
        if meta["method"]["id"] != params["method"]:
            raise ValueError("Wrong calculation method")
        if meta["school"] != ("HANAFI" if params["school"] else "STANDARD"):
            raise ValueError("Wrong school")
        if meta["latitudeAdjustmentMethod"] != LATITUDE_MODES[params["latitudeAdjustmentMethod"]]:
            raise ValueError("Wrong latitude adjustment")
        # Some methods (notably Diyanet) retain built-in adjustments for
        # zero entries. Nonzero overrides may be returned as decimal strings.
        if any(v and int(meta["offset"][k]) != v
               for k, v in zip(TUNE, map(int, params["tune"].split(",")))):
            raise ValueError("Wrong adjustments")
        if "latitude" in params:
            for key in ("latitude", "longitude"):
                if not math.isclose(float(meta[key]), params[key], abs_tol=.001):
                    raise ValueError("Wrong coordinates")
        values = validate_day(row, day)
        if any(not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", values[key]) for key in CLOCKS):
            raise ValueError("Invalid clock")
        result[day] = (row, values)
    return ZoneInfo(zone), result


class Calendar:
    def __init__(self, folder, spec, validate_day, polar, get=download):
        self.folder = Path(folder) / digest(spec)
        self.spec, self.validate_day, self.polar, self.get = spec, validate_day, polar, get
        self.unsaved = False
        self.zone = spec["params"].get("timezonestring")
        if not self.zone:
            try:
                hint = json.loads((self.folder/"zone.json").read_text(encoding="utf8"))
                if isinstance(hint, str):
                    self.zone = ZoneInfo(hint).key
            except (OSError, ValueError, ZoneInfoNotFoundError):
                pass

    def decode(self, rows, month, estimated):
        spec = self.spec
        if estimated:
            params = dict(spec["params"])
            if abs(params["latitude"]) < 60:
                raise ValueError("Unexpected estimate")
            params["latitude"] = math.copysign(48.5, params["latitude"])
            spec = dict(spec, params=params)
        tz, data = validate(rows, spec, month, self.validate_day)
        return tz, {k: (r, v, estimated) for k, (r, v) in data.items()}

    def month(self, day, *, cached_only=False):
        month = day.replace(day=1)
        path = self.folder / f"cache_{month:%Y_%m}.json"
        try:
            box = json.loads(path.read_text(encoding="utf8"))
            if not isinstance(box, dict):
                raise ValueError("Bad calendar")
            checksum = box.pop("checksum")
            if checksum != digest(box) or box["spec"] != self.spec or type(box["estimated"]) is not bool:
                raise ValueError("Bad cache identity")
            tz, data = self.decode(box["rows"], month, box["estimated"])
            if tz.key != box["zone"] or (self.zone and self.zone != tz.key):
                raise ValueError("Wrong timezone")
            self.zone = tz.key
            return tz, data
        except (OSError, ValueError, TypeError, KeyError, AttributeError, ZoneInfoNotFoundError):
            if cached_only:
                return None, {}
        spec = self.spec
        lat = spec["params"].get("latitude", 0)
        estimated = abs(lat) >= 60 and any(self.polar(month.replace(day=i), lat)
                         for i in range(1, calendar.monthrange(month.year, month.month)[1]+1))
        if estimated:
            spec = dict(spec, params=dict(spec["params"], latitude=math.copysign(48.5, lat)))
        rows = self.get(spec, month)
        tz, data = self.decode(rows, month, estimated)
        box = dict(spec=self.spec, zone=tz.key, rows=rows, estimated=estimated)
        self.zone = tz.key
        try:
            atomic(path, dict(box, checksum=digest(box)))
            if "timezonestring" not in self.spec["params"]:
                atomic(self.folder/"zone.json", tz.key)
        except OSError:
            self.unsaved = True
        return tz, data

    def current(self, now=datetime.now):
        day = now(ZoneInfo(self.zone) if self.zone else None).date()
        for _ in range(2):
            tz, data = self.month(day)
            local = now(tz).date()
            if local in data:
                return local, tz, data
            day = local
        raise ValueError("Location changed date during request")


def read_alerts(path, location, today):
    try:
        state = json.loads(path.read_text(encoding="utf8"))
        if state["location"] == location:
            return {(date.fromisoformat(d), code, kind) for d, code, kind in state["alerts"]
                    if abs((date.fromisoformat(d)-today).days) <= 1 and code in PRAYERS
                    and kind in ("soon", "now", "iqama")}
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return set()


def write_alerts(path, location, alerts):
    atomic(path, dict(location=location, alerts=[(d.isoformat(), code, kind)
                                               for d, code, kind in sorted(alerts)]))

_delivery_lock = threading.Lock()


def record_delivery(path, prayer, channel, result):
    """Keep a small local diagnostic history without locations or media paths."""
    with _delivery_lock:
        try:
            try:
                history = json.loads(path.read_text(encoding="utf8"))
            except (OSError, ValueError):
                history = []
            if not isinstance(history, list):
                history = []
            history = history[-49:] + [{
                "at": datetime.now().astimezone().isoformat(timespec="seconds"),
                "prayer": prayer, "channel": channel, "result": result,
            }]
            atomic(path, history)
        except OSError:
            pass

def toast(title, detail, report=None):
    """Send a silent Windows toast under the installer-registered Miqat identity."""
    if os.name != "nt":
        return False
    message = json.dumps([title, detail], ensure_ascii=True)
    literal = message.replace("'", "''")
    script = f"$items = ConvertFrom-Json -InputObject '{literal}'\n" + r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType=WindowsRuntime]
$null = [Windows.UI.Notifications.ToastNotification, Windows.UI.Notifications, ContentType=WindowsRuntime]
$xml = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02)
$nodes = $xml.GetElementsByTagName('text')
for ($i = 0; $i -lt 2; $i++) {
    [void]$nodes.Item($i).AppendChild($xml.CreateTextNode([string]$items[$i]))
}
$audio = $xml.CreateElement('audio')
$audio.SetAttribute('silent', 'true')
[void]$xml.DocumentElement.AppendChild($audio)
$toast = [Windows.UI.Notifications.ToastNotification]::new($xml)
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('Miqat.Desktop').Show($toast)
[Console]::Write('MIQAT_TOAST_SUBMITTED')
"""
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    executable = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    def notify():
        try:
            process = subprocess.run([str(executable), "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
                                     stdin=subprocess.DEVNULL, capture_output=True, timeout=15,
                                     creationflags=subprocess.CREATE_NO_WINDOW)
            ok = process.returncode == 0 and b"MIQAT_TOAST_SUBMITTED" in process.stdout
            if report:
                report("submitted" if ok else "Windows rejected the request")
        except (OSError, subprocess.TimeoutExpired):
            if report:
                report("Windows notification tool unavailable")
    threading.Thread(target=notify, name="Miqat Windows notification", daemon=True).start()
    return True
