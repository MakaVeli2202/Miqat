"""Headless next-month, time-zone and offline cache checks."""
import calendar as dates
from datetime import date, datetime, timedelta
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock
from zoneinfo import ZoneInfo
from main import CALCULATION_METHODS, polar_day, validated_times
from prayer_calendar import Calendar, TUNE, request_for, shift

class CalendarRolloverTest(TestCase):
 def test_two_months_offline_across_year_and_local_midnight(self):
  prefs={'city':'Vienna','country':'Austria','calculation_auto':True,'tune':dict.fromkeys(TUNE,0)}
  spec=request_for(prefs,'AT',(48.2,16.37,'Europe/Vienna'),CALCULATION_METHODS)
  def fetch(spec,month):
   meta={'timezone':'Europe/Vienna','method':{'id':3},'school':'STANDARD',
         'latitude':48.2,'longitude':16.37,'latitudeAdjustmentMethod':'ANGLE_BASED','offset':dict.fromkeys(TUNE,0)}
   return [{'date':{'gregorian':{'date':(month+timedelta(days=i)).strftime('%d-%m-%Y')}},
            'timings':dict(Fajr='05:00',Sunrise='06:45',Dhuhr='12:00',Asr='15:00',Maghrib='18:00',Isha='20:00'),
            'meta':meta} for i in range(dates.monthrange(month.year,month.month)[1])]
  dec=date(2026,12,1);jan=shift(dec,1)
  self.assertEqual(jan,date(2027,1,1))
  with TemporaryDirectory() as folder:
   online=Calendar(folder,spec,validated_times,polar_day,fetch)
   online.month(dec);online.month(jan)
   unavailable=Mock(side_effect=OSError('offline'))
   offline=Calendar(folder,spec,validated_times,polar_day,unavailable)
   instant=datetime(2026,12,31,23,30,tzinfo=ZoneInfo('UTC'))
   local,tz,days=offline.current(now=lambda zone: instant.astimezone(zone or ZoneInfo('UTC')))
   self.assertEqual((local,tz.key),(date(2027,1,1),'Europe/Vienna'))
   self.assertIn(local,days)
   self.assertEqual(len(offline.month(dec,cached_only=True)[1]),31)
   unavailable.assert_not_called()
