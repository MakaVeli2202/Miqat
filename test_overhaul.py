"""Integration coverage for the desktop card, reminders and all four locales."""
from datetime import datetime, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

import main as m
import taskbar as tb
from test_language import WindowTest


class Overhaul(WindowTest):
    def test_duration_migration_and_validation(self):
        m.save_settings({"prayer_seconds": 11})
        self.assertEqual(m.load_settings()["prayer_notification_seconds"], 11)
        m.save_settings({"prayer_seconds": 120, "prayer_notification_seconds": -5,
                         "language": "unknown", "iq_minutes": 7, "prayer_offsets": "bad",
                         "zones": None, "adhkar_seconds": -10, "lead_minutes": 42})
        prefs = m.load_settings()
        self.assertEqual((prefs["prayer_seconds"], prefs["prayer_notification_seconds"]), (15, 5))
        self.assertEqual(prefs["language"], "en")
        self.assertEqual(prefs["iq_minutes"]["Asr"], 15)
        self.assertEqual(prefs["prayer_offsets"]["Fajr"], 0)
        self.assertEqual(prefs["adhkar_seconds"], 5)
        self.assertEqual(prefs["lead_minutes"], 5)
        m.save_settings({"prayer_notification_seconds": 500})
        self.assertEqual(m.load_settings()["prayer_notification_seconds"], 60)

    def test_staged_duration_audio_and_commit(self):
        a = self.app
        a.open_banner_settings()
        self.choose(a.notification_box, m.NOTIFICATION_SECONDS.index(45))
        self.choose(a.seconds_box, m.CLIP_SECONDS.index(9))
        self.choose(a.sound_box, 1)
        self.assertFalse(m.SETTINGS_FILE.exists())
        with patch.object(a, "_slide_banner") as slide, patch.object(m, "winsound") as sound, \
             patch.object(m.reminder_audio, "scale_clip", return_value=9), patch.object(m.threading, "Thread"):
            def check(actual, ms):
                a.show_alert(actual)
                self.assertEqual(slide.call_args.args[3], ms)
            check(True, 45000)
            self.assertTrue(sound.PlaySound.call_args.args[0].endswith("9.wav"))
            a.scheduled_alert = True
            check(True, 6000)
            a.scheduled_alert = False
            a.save_button.invoke()
            self.assertEqual(m.load_settings()["prayer_notification_seconds"], 45)
            a.scheduled_alert = True
            check(True, 45000)
            check(False, 5000)
            a.scheduled_alert = False
            a.settings["prayer_notification_seconds"] = 5
            check(True, 5000)
            job = a.adhan_job
            self.assertIsNotNone(job)
            a._close_banner(finished=True)
            self.assertEqual(a.adhan_job, job)
            a.stop_adhan()
            self.assertIsNone(a.adhan_job)
            a.settings.update(adhan_volume=0, prayer_notification_seconds=30)
            check(True, 30000)
            self.assertIsNone(a.adhan_job)
            a._close_banner()
        a.navigate()
        self.assertEqual(a.settings["prayer_notification_seconds"], 45)

    def test_midnight_and_late_ticks(self):
        a = self.app
        now = datetime(2026, 12, 19, 23, 58, 12)
        a.fetch_date = now.date()
        a.now_for_location = lambda: now
        a.timings = {"Maghrib": "22:00", "Isha": "00:02"}
        a.tomorrow = (now.date()+timedelta(days=1), ({}, {"Fajr": "00:03"}, False))
        self.assertEqual(a.next_prayer()[2], datetime(2026, 12, 20, 0, 2))
        with patch.object(a, "show_alert") as show:
            a.tick()
            a.tick()
            self.assertEqual(show.call_count, 2)
            self.assertEqual([call.args[2] for call in show.call_args_list], ["Isha", "Fajr"])
            self.assertTrue(all(not call.args[0] for call in show.call_args_list))
            a.tick()
            self.assertEqual(show.call_count, 2)
            now = datetime(2026, 12, 20, 0, 2, 29)
            a.tick()
            self.assertEqual(show.call_count, 3)
            self.assertEqual(show.call_args.args[2], "Isha")
            self.assertTrue(show.call_args.args[0])
            now = now.replace(minute=3, second=30)
            a.tick()
            self.assertEqual(show.call_count, 4)
            self.assertEqual(show.call_args.args[2], "Fajr")
            self.assertTrue(show.call_args.kwargs["late"])
            a.tick()
            self.assertEqual(show.call_count, 4)

    def test_offset_rollover_and_dst(self):
        a = self.app
        now = datetime(2026, 12, 19, 23, 40)
        a.now_for_location = lambda: now
        a.committed["prayer_offsets"].update(Fajr=-15, Isha=20)
        a.timings = a._apply_prayer_offsets({"Isha": "23:55"}, a.committed)
        a.tomorrow = (now.date()+timedelta(days=1), ({}, {"Fajr": "23:50"}, False))
        self.assertEqual(a.next_prayer()[2], now.replace(minute=50))
        now = now.replace(minute=55)
        self.assertEqual(a.next_prayer()[2], datetime(2026, 12, 20, 0, 15))
        a.tomorrow = None
        a.committed["prayer_offsets"].update(Fajr=0, Isha=0)
        now = datetime(2026, 3, 8, 1, 58, tzinfo=ZoneInfo("America/New_York"))
        a.timings = {"Fajr": "03:03"}
        self.assertEqual(a.next_prayer()[2].timestamp()-now.timestamp(), 300)
        with patch.object(a, "show_alert") as show:
            a.check_prayers(now)
            show.assert_called_once()

    def test_open_panel_and_update_status(self):
        a = self.app
        a.timings = dict(zip(dict(m.PRAYERS), ("05:00", "12:10", "15:00", "18:00", "20:00")))
        a.now_for_location = lambda: datetime(2026, 12, 18, 10, 15)
        d = a.desktop = m.desktop.Desktop(a, False)
        self.addCleanup(d.stop)
        d.plan(None)
        d.done(0, True)
        self.enterContext(patch.object(tb, "foreground", return_value=None))
        self.enterContext(patch.object(tb, "bars", return_value=[
            (0, (0,0,1024,768), (0,0,1024,720), (0,720,1024,768), False)]))
        self.enterContext(patch.object(tb, "tray_slot", return_value=(680, 722)))
        d.counter.tick()
        d.counter.show(0)
        p = d.counter.popup
        for lang, title, status in (("en","Today’s prayers","Up to date"),
                                    ("fr","Prières du jour","À jour"),
                                    ("de","Heutige Gebete","Auf dem neuesten Stand"),
                                    ("ar","مواقيت اليوم","أنت تستخدم أحدث إصدار")):
            a.language.set(lang)
            a.apply_language()
            self.assertIs(p, d.counter.popup)
            self.assertEqual(p.canvas.itemcget("heading", "text"), title)
            self.assertIn(status, a.update_info["text"])
            self.assertEqual(len(p.canvas.find_withtag("clock")), 5)
            self.assertEqual(p.canvas.itemcget("time","text"), m.format_clock("12:10",lang))
        with patch.object(tb, "palette", return_value=("#f4f6fa","#172231","#097467")):
            d.counter.tick()
            self.assertEqual(p.canvas["bg"], "#f4f6fa")
        a.timings = {}
        d.counter.tick()
        self.assertFalse(d.counter.windows)
        self.assertIsNone(d.counter.popup)

    def test_panel_bounds(self):
        canvas = m.Canvas(self.root)
        for scale in (1, 1.25, 1.5, 2):
            for lang in m.LANGUAGES:
                name = self.app.display_prayer_name("Dhuhr","الظهر",lang,datetime(2026,12,18))
                for rows in (None, self.app.counter_rows()):
                    width, height = (tb.CARD_WIDTH, tb.CARD_HEIGHT) if rows is None else (360, 350)
                    caption = tb.caption(name, 743, lang, True).split("  |  ")[1]
                    tb.draw_panel(canvas,scale,lang,tb.palette(),name,m.format_clock("12:45",lang),
                                  caption,"Dhuhr",rows)
                    l,t,r,b = canvas.bbox("all")
                    self.assertTrue(0<=l<r<=width*scale and 0<=t<b<=height*scale,(lang,scale,l,t,r,b))
                    first, second = sorted([canvas.bbox("name"),canvas.bbox("time")])
                    self.assertLess(first[2], second[0])
        for work,bar in [((-1440,-1100,0,1400),(-1440,1400,0,1448)),
                         ((-900,-600,-50,0),(-50,-600,0,0)),
                         ((0,0,320,300),(0,298,320,346))]:
            info = (0, work, work, bar, False)
            scale = tb.panel_scale(info, 192)
            size = round(tb.CARD_WIDTH*scale),round(tb.CARD_HEIGHT*scale)
            x,y = tb.position(work,bar,False,*size)
            self.assertTrue(tb.covers(work,(x,y,x+size[0],y+size[1])))
            w,h = round(360*scale),round(350*scale)
            px,py = tb.flyout_position(info,(x,y,x+size[0],y+size[1]),w,h)
            self.assertTrue(tb.covers(work,(px,py,px+w,py+h)))

    def test_locales_and_banner_bounds(self):
        a = self.app
        a.timings = {"Dhuhr":"12:30"}
        now = datetime(2026,12,18,12)
        a.now_for_location = lambda: now
        a.estimated = True
        a.date_info = {}
        self.enterContext(patch.object(a, "_slide_banner"))
        labels = set()
        for lang in m.LANGUAGES:
            a.language.set(lang)
            a.apply_language()
            self.assertEqual(set(m.TEXT[lang]), set(m.TEXT["en"]))
            labels.add(a.notification_label["text"])
            self.assertIn("60", a.notification_box["values"][-1])
            if lang in ("de", "fr"):
                self.assertIn("12:30", m.format_clock("12:30",lang))
                self.assertNotIn("December", a.display_dates()[1])
                for count in (0,1,2,5,11):
                    self.assertNotRegex(m.minute_text(count,lang), r"[\u0600-\u06ff]")
                self.assertNotIn("hour", a.format_remaining(3720,lang))
                self.assertNotIn("ago", a.format_elapsed(3600,lang))
            for opts in (dict(preview_minutes=30), dict(friday_stage="الأذان الأول"),
                         dict(iqama=now,preview_minutes=5)):
                a.show_alert(False,"الظهر","Dhuhr",**opts)
                cv = a.active_banner.winfo_children()[0]
                for tag in ("headline","subline"):
                    x1,_,x2,_ = cv.bbox(tag)
                    self.assertTrue(130<=x1<x2<=426,(lang,tag,x1,x2))
                a._close_banner()
        self.assertEqual(len(labels), 4)

    def test_window_controls_and_toast(self):
        a = self.app
        d = a.desktop = m.desktop.Desktop(a, False)
        self.addCleanup(d.stop)
        d.plan(None)
        with patch.object(d, "hide") as hide, patch.object(a, "close") as close:
            a.keep_running.set(False)
            a._close_window()
            hide.assert_called_once()
            close.assert_not_called()
            a.committed["keep_running"] = False
            a._close_window()
            close.assert_called_once()
        a.show_update_toast()
        for lang, word in (("fr", "Disponible"), ("de", "Verfügbar"), ("ar", "المتاح")):
            a.language.set(lang)
            a.apply_language()
            self.assertIn(word, a.update_toast_detail["text"])
        a.dismiss_update_toast()
        self.assertTrue(a.update_toast_dismissed)

    def test_method_and_location_callbacks(self):
        a = self.app
        self.choose(a.profile_box, 2)
        for lang in m.LANGUAGES:
            a.language.set(lang)
            a.apply_language()
            self.assertEqual(a.profile_box.current(), 2)
            self.assertEqual(a.method_key(), tuple(m.CALCULATION_METHODS)[2])
        snapshot = a.location_button, a.city.get(), a.country.get()
        a.city.set("New choice")
        with patch.object(a, "_windows_position", return_value=(0,0)), \
             patch.object(a, "_nearest_city", return_value=("Saudi Arabia","Riyadh","SA")):
            a._detect_location(snapshot)
            self.root.update()
            self.assertEqual(a.city.get(), "New choice")
        with patch.object(a, "_windows_position", side_effect=PermissionError("blocked")), \
             patch.object(m.messagebox, "showwarning") as warn:
            a._detect_location((a.location_button, a.city.get(), a.country.get()))
            self.root.update()
            warn.assert_called_once()
            self.assertIn("Standort", a.location_status["text"])

    def test_selected_tab_contrast_and_duration_focus(self):
        a = self.app
        self.root.geometry("820x600")
        for theme in ("light", "dark"):
            a.theme.set(theme)
            a.settings["theme"] = theme
            a.rebuild_ui()
            a.language.set("de")
            a.apply_language()
            a.destinations["reminders"].invoke()
            self.root.update()
            button = a.settings_quick_buttons["prayers"]
            self.assertEqual(button["fg"], "white")
            for widget in (a.notification_box, a.seconds_box):
                widget.focus_force()
                self.root.update()
                y = widget.winfo_rooty() - a.settings_canvas.winfo_rooty()
                self.assertGreaterEqual(y, 0)
                self.assertLessEqual(y+widget.winfo_height(), a.settings_canvas.winfo_height())
