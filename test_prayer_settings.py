from datetime import datetime, timedelta
from itertools import product
from unittest.mock import patch

import main as m
from test_language import WindowTest


class PrayerSettingsTest(WindowTest):
    def test_offset_results_render_after_timings_load_without_click(self):
        a = self.app
        a.base_timings = {"Fajr": "06:00", "Sunrise": "07:15", "Dhuhr": "12:00",
                          "Asr": "15:00", "Maghrib": "18:00", "Isha": "19:30"}
        a.timings = dict(a.base_timings)
        a.draw_schedule()
        self.assertEqual(a.offset_adjusted["Fajr"]["text"], m.format_clock("06:00", a.language.get()))
        self.assertEqual(a.offset_adjusted["Sunrise"]["text"], m.format_clock("07:15", a.language.get()))
        a.adjust_offset("Fajr", 2)
        self.assertEqual(a.offset_vars["Fajr"].get(), "2")
        self.assertEqual(a.offset_adjusted["Fajr"]["text"], m.format_clock("06:02", a.language.get()))

    def test_defaults_and_legacy(self):
        self.assertEqual(self.app.lead_minutes, 5)
        m.save_settings({"enabled": False, "lead_minutes": 10})
        saved = m.load_settings()
        self.assertFalse(saved["enabled"])
        self.assertTrue(saved["reminder_enabled"])
        self.assertTrue(saved["adhan_enabled"])
        self.assertEqual(saved["lead_minutes"], 10)

    def test_save_and_discard(self):
        a = self.app
        a.reminder_enabled_box.invoke()
        a.save_button.invoke()
        saved = m.load_settings()
        self.assertFalse(saved["reminder_enabled"])
        self.assertTrue(saved["adhan_enabled"])
        a.reminder_enabled_box.invoke()
        a.adhan_enabled_box.invoke()
        a.navigate()
        self.assertFalse(a.reminder_enabled.get())
        self.assertTrue(a.adhan_enabled.get())
        a.navigate()
        a.adhan_enabled_box.invoke()
        a.save_button.invoke()
        self.assertFalse(m.load_settings()["adhan_enabled"])

    def test_schedule(self):
        a = self.app
        a.timings = {code: "12:00" if code == "Dhuhr" else "06:00" for code, _ in m.PRAYERS}
        a.now_for_location = lambda: now
        for friday, master, before, exact in product((False, True), repeat=4):
            target = datetime(2026, 12, 18 if friday else 19, 12)
            a.fetch_date = target.date()
            a.last_alerts.clear()
            a.committed.update(enabled=master, reminder_enabled=before, adhan_enabled=exact,
                               lead_minutes=15, iq_enabled=False)
            with self.subTest(friday=friday, master=master, before=before, exact=exact), patch.object(a, "show_alert") as show:
                for minutes in (30, 15, 5, 0):
                    now = target - timedelta(minutes=minutes)
                    show.reset_mock()
                    a.tick()
                    a.tick()
                    due = master and (exact if not minutes else before and minutes == (30 if friday else 15))
                    self.assertEqual(show.call_count, int(due))
                    if due:
                        self.assertEqual(show.call_args.args[0], minutes == 0)
                        self.assertEqual("friday_stage" in show.call_args.kwargs, friday)

    def test_iqama_without_adhan(self):
        a = self.app
        a.timings = {"Asr": "15:00"}
        a.committed.update(adhan_enabled=False, iq_auto=False)
        a.committed["iq_minutes"]["Asr"] = 5
        now = datetime(2026, 12, 19, 15)
        with patch.object(a, "show_alert") as show:
            a.check_iqama(now)
            show.assert_called_once()
            self.assertFalse(show.call_args.args[0])
            self.assertEqual(show.call_args.kwargs["iqama"], now + timedelta(minutes=5))

    def test_minimum_window(self):
        a = self.app
        self.root.after(160, self.root.quit)
        self.root.mainloop()
        self.root.state("normal")
        self.root.geometry("820x600")
        for lang in ("ar", "en", "de", "fr"):
            a.language.set(lang)
            a.apply_language()
            a.destinations["reminders"].invoke()
            self.root.update()
            self.assertTrue(a.save_button.winfo_ismapped())
            self.assertFalse(a.settings_scrollbar.winfo_ismapped())
            for box in (a.reminder_enabled_box, a.adhan_enabled_box, a.at_label):
                self.assertEqual(box["anchor"], "e" if lang == "ar" else "w")
                self.assertLessEqual(box.winfo_reqwidth(), box.winfo_width())
            a.settings_canvas.yview_moveto(1)
            self.root.update()
            self.assertAlmostEqual(a.settings_canvas.yview()[1], 1)
