from test_language import WindowTest
from datetime import datetime
import main as m
class Countdown(WindowTest):
    def test_sequence(self):
        a=self.app
        a.timings=dict(zip(dict(m.PRAYERS),['05:00','12:00','15:00','18:00','19:30']))
        for h,minute,sec,code,iq in [(14,59,59,'Asr',False),(15,0,0,'Asr',True),(15,14,59,'Asr',True),(15,20,0,'Asr',True)]:
            now=datetime(2026,12,19,h,minute,sec)
            a.now_for_location=lambda:now
            event,start=a.home_event(now)
            self.assertEqual((event[0],bool(start)),(code,iq))
        self.assertTrue(a.iq_auto.get())
        a.auto_toggle.invoke()
        a.settings['iq_minutes']['Asr']=17
        a.translate_iqama()
        a.auto_toggle.invoke()
        self.assertEqual(a.iq_delay('Asr'),20)
        self.assertTrue(m.load_settings()['iq_auto'])
        self.assertEqual(a.iq_delay('Friday'),0)
        a.auto_toggle.invoke()
        self.assertEqual(a.iq_delay('Asr'),17)
        self.assertEqual(a.iq_clock('Asr',now),'3:17 م')
        a.previous_times=(now.date(),{'Isha':'23:55'})
        event,start=a.home_event(datetime(2026,12,20,0,2))
        self.assertEqual(event[2],datetime(2026,12,19,23,55))
