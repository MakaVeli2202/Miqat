from datetime import date
from test_language import WindowTest
import main as m

class RegionalTest(WindowTest):
    def test_timezone_choice(self):
        a=self.app
        a.country.set('United States')
        a.update_city_options(True)
        a.city.set('Vincennes')
        a.update_zone()
        self.assertEqual(a.zone_box.get(),'America/Indiana/Vincennes')
        a.zone_box.current(1)
        a.refresh()
        self.assertEqual(m.load_settings()['zones']['US|Vincennes'],'America/Chicago')
        a.city.set('New York')
        a.update_zone()
        self.assertFalse(a.zone_box.winfo_manager())
        a.city.set('Vincennes')
        a.update_zone()
        self.root.update()
        self.assertEqual(a.zone_box.get(),'America/Chicago')

    def test_polar_seasons(self):
        for lat in (71,-71):
            for month in (6,12):
                self.assertTrue(m.polar_day(date(2026,month,21), lat))
            self.assertFalse(m.polar_day(date(2026,3,21),lat))

    def test_order(self):
        d=date(2026,12,19)
        values=dict(zip([k for k,_ in m.PRAYERS],['06:00','12:00','14:00','12:03','15:00']))
        data={'date':{'gregorian':{'date':'19-12-2026'}},'timings':values}
        with self.assertRaises(ValueError):m.validated_times(data,d)
        values.update(Maghrib='23:10',Isha='00:40')
        self.assertEqual(m.validated_times(data,d),values)

