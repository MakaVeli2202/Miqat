from datetime import datetime,timedelta
from unittest.mock import patch,Mock
from urllib.error import HTTPError
from test_language import WindowTest
from test_updates import latest,REPO
import taskbar as tb
import main as m
import github_updates as gh

class Integration(WindowTest):
    def setUp(self):
        super().setUp()
        a=self.app
        self.root.withdraw()
        self.enterContext(patch.object(m.desktop,"REPOSITORY",REPO))
        self.d=a.desktop=m.desktop.Desktop(a,False)
        self.addCleanup(self.d.stop)
        self.c=self.d.counter
        self.now=datetime(2026,12,20,17,30,0)
        a.now_for_location=lambda:self.now
        a.timings=dict(zip(dict(m.PRAYERS),['05:00','12:00','15:00','18:00','19:30']))

    def test_clock(self):
        a=self.app
        self.c.tick()
        self.assertIn("30",self.c.text)
        self.now=self.now.replace(hour=18,minute=0)
        self.c.tick()
        self.assertIn("العشاء",self.c.text)
        self.assertIn("1:30",self.c.text)
        a.tomorrow=(self.now.date()+timedelta(days=1),({},dict(a.timings,Fajr="05:02"),False))
        self.now=self.now.replace(hour=23,minute=59)
        self.c.tick()
        self.assertIn("5:03",self.c.text)
        self.now+=timedelta(minutes=1)
        a.fetch_date=self.now.date()-timedelta(days=1)
        a.committed["enabled"]=False
        a.tick()
        self.assertIn("5:02",self.c.text)
        a.language.set("en")
        a.timings["Fajr"]="05:11"
        self.c.tick()
        self.assertEqual(self.c.text,"Fajr  |  05:11:00 left")

    def test_monitors(self):
        a=self.app
        displays=list(tb.bars())
        if not displays:
            self.skipTest("Windows shell not running")
        with patch.object(tb,"foreground",return_value=None):
            self.c.tick()
            self.root.update()
            for h,screen,work,bar,left in displays:
                if h not in self.c.windows:
                    info = (h,screen,work,bar,left)
                    scale = tb.panel_scale(info, self.root.winfo_fpixels("1i"))
                    self.assertIsNone(tb.anchor(info, *tb.card_size(info, scale)))
                    continue
                win=self.c.windows[h]
                self.assertTrue(win.winfo_ismapped())
                r=tb.bounds(tb.user.GetParent(win.winfo_id()))
                self.assertTrue(tb.covers(bar,r),(bar,r))
                self.assertEqual(r[:2],tb.anchor((h,screen,work,bar,left),r[2]-r[0],r[3]-r[1]))
            if not self.c.windows:
                self.skipTest("Explorer exposes no free taskbar slot")
            h,win=next(iter(self.c.windows.items()))
            h,screen,work,bar,left=next(info for info in displays if info[0]==h)
            win.label.event_generate("<Button-1>")
            self.root.update()
            panel=self.c.popup
            cv=panel.canvas
            self.assertEqual(len(cv.find_withtag("prayer")),5)
            self.assertEqual(len(cv.find_withtag("clock")),5)
            for theme in ("light", "dark"):
                a.theme.set(theme)
                self.c.tick()
                self.assertIs(self.c.popup, panel)
                self.assertEqual(cv.itemcget("Maghrib","fill"), tb.palette(theme)[2])
                self.assertEqual(cv["bg"], tb.palette(theme)[0])
                self.assertEqual(win.label.itemcget("time", "fill"), tb.palette(theme)[2])
                # Opening the flyout tints the selected card.
                self.assertNotEqual(win.label["bg"], cv["bg"])
            self.assertTrue(tb.covers(work,tb.bounds(tb.user.GetParent(panel.winfo_id()))))
            win.label.event_generate("<Button-1>")
            self.root.update()
            self.assertIsNone(self.c.popup)
            a.flag_boxes["remaining"].invoke()
            self.assertEqual(self.c.text,"المغرب")
            a.flag_boxes["counter"].invoke()
            self.assertFalse(self.c.windows)
            self.assertFalse(m.load_settings()["counter"])
            a.flag_boxes["counter"].invoke()
            self.assertTrue(self.c.windows)
        with patch.object(tb,"foreground",return_value=screen):
            self.c.tick()
            self.assertNotIn(h,self.c.windows)
            a.flag_boxes["hide_full"].invoke()
            self.assertIn(h,self.c.windows)

    def test_gap(self):
        bar=(0,900,1600,948)
        left=(0,900,250,948)
        right=(1300,900,1600,948)
        tasks=(500,900,1100,948)
        self.assertEqual(tb.slot(bar,left,tasks,True,170,32),(256,908))
        self.assertEqual(tb.slot(bar,right,tasks,False,170,32),(1124,908))
        for task in (None,(250,900,1200,948),(360,900,1290,948)):
            self.assertIsNone(tb.slot(bar,left,task,True,170,32))
        self.assertIsNone(tb.slot(bar,left,tasks,True,170,50))

    def test_edges(self):
        for bar in [(0,0,800,40),(0,560,800,600),(0,0,40,600),(760,0,800,600)]:
            x,y=tb.position((0,0,800,600),bar,False,160,32)
            self.assertTrue(x>=bar[2] or x+160<=bar[0] or y>=bar[3] or y+32<=bar[1])

    def test_manual(self):
        a=self.app
        a.auto_box.invoke()
        self.assertIsNone(self.d.schedule)
        for result,msg in [((None,"v1.5.0"),"أحدث إصدار"),(OSError(),"الإنترنت"),
                (HTTPError("",404,"",{},None),"مستقر"),(HTTPError("",403,"",{},None),"403")]:
            with patch.object(gh,"check",side_effect=[result]) as check:
                a.update_button.invoke()
                self.assertTrue(self.d.busy)
                a.update_button.invoke()
                self.root.after(350,self.root.quit)
                self.root.mainloop()
                check.assert_called_once()
                self.assertIn(msg,self.d.status)
        self.assertTrue(m.load_settings()["checked_at"])
        a.auto_box.invoke()
        self.assertTrue(self.d.schedule)

    def test_announcement(self):
        self.d.icon=Mock()
        self.d.ready=True
        release=gh.parse_release(REPO,dict(latest(),body="Notes"),"1.0.0")
        self.d.checked(release,True)
        self.d.notified=None
        self.app.committed=m.load_settings()
        self.d.checked(release,True)
        self.d.icon.notify.assert_called_once()
        self.assertIn("Notes",self.app.update_info["text"])
        self.assertTrue(self.app.download_button.winfo_manager())

