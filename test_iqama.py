from test_language import WindowTest
from datetime import datetime,timedelta
from unittest.mock import patch
import main as m

class IqamaTest(WindowTest):
    def test_due(self):
        a=self.app
        a.timings={'Asr':'15:00'}
        now=datetime(2026,12,19,15,15)
        with patch.object(a,'show_alert') as show:
            a.check_iqama(now-timedelta(seconds=1))
            show.assert_not_called()
            a.check_iqama(now)
            a.check_iqama(now+timedelta(seconds=1))
            show.assert_called_once_with(False,'العصر','Asr',iqama=now+timedelta(minutes=5),prayer_target=now-timedelta(minutes=15),late=False)
            a.iq_toggle.invoke()
            a.save_button.invoke()
            a.check_iqama(now+timedelta(days=1))
            self.assertEqual(show.call_count,1)
    def test_options(self):
        a=self.app
        a._toggle_card('iqama',True)
        a.timings={'Dhuhr':'12:00'}
        now=datetime(2026,12,18,12,20)
        with patch.object(a,'show_alert') as show:
            a.check_iqama(now)
            show.assert_not_called()
            self.choose(a.iq_fields['Friday'][2],m.IQ_VALUES.index(25))
            a.save_button.invoke()
            self.assertEqual(m.load_settings()['iq_minutes']['Friday'],25)
            a.check_iqama(now)
            self.assertEqual(show.call_count,1)
        a.previous_times=(now.date(),{'Isha':'23:55'})
        a.check_iqama(datetime(2026,12,19,0,10))
        c=a.active_banner.winfo_children()[0]
        self.assertIn('إقامة',c.itemcget('headline','text'))
        self.assertIn('12:15',c.itemcget('subline','text'))
        a._close_banner()
    def test_combined(self):
        a=self.app
        now=datetime(2026,12,19,15,0)
        a.fetch_date=now.date()
        a.now_for_location=lambda:now
        a.timings=dict(zip(dict(m.PRAYERS),['05:00','12:00','15:00','18:00','19:30']))
        a.auto_toggle.invoke()
        self.choose(a.iq_fields['Asr'][2],1)
        a.save_button.invoke()
        with patch.object(a,'show_alert') as show:
            a.tick()
            a.tick()
            show.assert_called_once_with(True,'العصر','Asr',iqama=now+timedelta(minutes=5),prayer_target=now,late=False)
