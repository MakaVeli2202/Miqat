from datetime import date, datetime, timedelta
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock
from zoneinfo import ZoneInfo

from main import CALCULATION_METHODS, polar_day, validated_times
from prayer_calendar import Calendar, InvalidLocation, TUNE, coordinates, regional, request_for


class CalendarTest(unittest.TestCase):
    def setUp(self):
        self.month = date(2026, 3, 1)
        self.zone = "Europe/London"
        prefs = {"city": "London", "country": "United Kingdom", "calculation_auto": True,
                 "tune": dict.fromkeys(TUNE, 0)}
        self.spec = request_for(prefs, "GB", (51.5, -0.12, self.zone), CALCULATION_METHODS)
        self.folder = self.enterContext(TemporaryDirectory())

    def rows(self):
        meta = {"timezone": self.zone, "method": {"id": 3}, "school": "STANDARD",
                "latitude": 51.5, "longitude": -0.12, "latitudeAdjustmentMethod": "ANGLE_BASED",
                "offset": dict.fromkeys(TUNE, 0)}
        return [{"date": {"gregorian": {"date": (self.month + timedelta(days=index)).strftime("%d-%m-%Y")}},
                 "timings": dict(Fajr="05:00", Sunrise="06:45", Dhuhr="12:00", Asr="15:00",
                                 Maghrib="18:00", Isha="20:00"), "meta": meta}
                for index in range(31)]

    def test_cache_survives_offline_restart_and_respects_dst(self):
        fetch = Mock(return_value=self.rows())
        online = Calendar(self.folder, self.spec, validated_times, polar_day, fetch)
        online.month(self.month)
        fetch.assert_called_once()
        offline_fetch = Mock(side_effect=OSError("Offline"))
        offline = Calendar(self.folder, self.spec, validated_times, polar_day, offline_fetch)
        zone, days = offline.month(self.month)
        self.assertEqual(len(days), 31)
        self.assertEqual(zone, ZoneInfo("Europe/London"))
        self.assertEqual(datetime(2026, 3, 28, 5, tzinfo=zone).utcoffset(), timedelta())
        self.assertEqual(datetime(2026, 3, 29, 5, tzinfo=zone).utcoffset(), timedelta(hours=1))
        offline_fetch.assert_not_called()

    def test_location_and_tuning_have_separate_caches(self):
        Calendar(self.folder, self.spec, validated_times, polar_day, lambda *_: self.rows()).month(self.month)
        changed = dict(self.spec, params=dict(self.spec["params"], tune="0,1,0,0,0,0,0,0,0"))
        cache = Calendar(self.folder, changed, validated_times, polar_day)
        self.assertEqual(cache.month(self.month, cached_only=True), (None, {}))

    def test_partial_or_mismatched_response_rejected(self):
        for rows in (self.rows()[:-1], [dict(row, meta=dict(row["meta"], timezone="UTC")) for row in self.rows()]):
            cache = Calendar(self.folder, self.spec, validated_times, polar_day, lambda *_: rows)
            with self.assertRaises(ValueError):
                cache.month(self.month)

    def test_regions_and_bad_coordinates(self):
        self.assertEqual(regional("SA"), (4, 0, 3))
        self.assertEqual(regional("TR"), (13, 1, 3))
        self.assertEqual(regional("DE"), (3, 0, 3))
        for point in [(91, 0), (0, 181), (float("nan"), 0), (None, 0)]:
            with self.assertRaises(InvalidLocation):
                coordinates(*point)
