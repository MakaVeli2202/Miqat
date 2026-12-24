"""Offline Windows/Tk regression checks using temporary settings."""
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import main as m


class WindowTest(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.multiple(m, APP_DIR=folder, SETTINGS_FILE=folder / "test.json", winsound=None))
        self.enterContext(patch.object(m.prayer_calendar, "toast"))
        self.enterContext(patch.object(m.PrayerDesk, "_fetch_timings", lambda self,*args: None))
        self.root = m.Tk()
        self.root.attributes("-alpha", 0)
        self.errors = []
        self.root.report_callback_exception = lambda *exc: self.errors.append(exc)
        self.addCleanup(self.root.destroy)
        self.app = m.PrayerDesk(self.root)
        self.app.language.set("ar")
        self.app.apply_language()
        self.app.nav_button.invoke()
        self.root.update()
        self.app.loading = False

    def tearDown(self):
        for task in self.root.tk.splitlist(self.root.tk.call("after", "info")):
            self.root.after_cancel(task)
        self.assertFalse(self.errors)

    def choose(self, box, index):
        box.current(index)
        box.event_generate("<<ComboboxSelected>>")
        self.root.update()
        self.assertFalse(self.errors)


class LanguageTest(WindowTest):
    def test_navigation(self):
        a = self.app
        for lang in (0, 1):
            self.choose(a.language_box, lang)
            for page, key in [('settings','home'), ('main','settings')]*2:
                self.assertEqual(a.current_page, page)
                self.assertTrue(a.nav_button['text'].endswith(m.TEXT[a.language.get()][key]))
                self.assertEqual(len(a.nav_button.master.winfo_children()), 1)
                a.nav_button.invoke()
                self.root.update()

    def test_options(self):
        app = self.app
        self.assertIn("English", tuple(app.language_box["values"]))
        self.assertIn("العربية", tuple(app.language_box["values"]))
        self.assertEqual(app.language_box.get(), "العربية")
        english = tuple(app.language_box["values"]).index("English")
        arabic = tuple(app.language_box["values"]).index("العربية")
        self.choose(app.language_box, english)
        self.assertEqual(app.status.get(), "Updating prayer times…")
        self.assertEqual(tuple(app.theme_box["values"]), ("Midnight", "Light"))
        for i, location in enumerate(list(m.COUNTRY_OPTIONS.values())[:10]):
            self.choose(app.country_box, i)
            self.assertEqual(app.country.get(), location["api"])
            self.assertEqual(tuple(app.city_box["values"]), tuple(m.directory(location["code"])[1]))
        self.choose(app.country_box, 0)
        self.choose(app.city_box, 1)
        self.choose(app.lead_box, 2)
        self.choose(app.theme_box, 1)
        self.assertEqual(app.theme.get(), "light")
        self.choose(app.language_box, arabic)
        self.assertEqual((app.country.get(), app.city.get(), app.theme_box.get(), app.lead_box.get()),
                         ("السعودية", "جدة", "نهاري", "15 دقيقة"))
        self.choose(app.language_box, english)
        self.assertEqual((app.city.get(), app.lead_box.get()), ("Jeddah", "15 minutes"))
        app.save_button.invoke()
        settings = m.load_settings()
        self.assertEqual(settings["city"], "Jeddah")
        self.assertEqual(settings["language"], "en")
        self.assertEqual(settings["method"], m.CALCULATION_METHOD)
        self.assertEqual(settings["lead_minutes"], 15)
        app.city.set("Custom town")
        self.choose(app.language_box, arabic)
        self.assertEqual(app.city.get(), "Custom town")

    def test_home_and_scroll(self):
        app = self.app
        english = tuple(app.language_box["values"]).index("English")
        arabic = tuple(app.language_box["values"]).index("العربية")
        self.root.after(160, self.root.quit)
        self.root.mainloop()
        self.root.state("normal")
        self.root.geometry("980x680")
        self.root.update()
        # Exercise wheel routing on the section with the full audio controls.
        app.destinations["reminders"].invoke()
        self.root.update()
        for box in (app.theme_box, app.country_box, app.city_box,
                    app.language_box, app.lead_box):
            box.focus_set()
            before = box.get()
            app.settings_canvas.yview_moveto(0)
            for delta in (-120, 120, -30, 30):
                box.event_generate("<MouseWheel>", delta=delta)
                self.root.update()
                self.assertEqual(box.get(), before)
                # Preferences is section-scoped; wheel input must not turn
                # the entire page into a long scrolling document.
                self.assertEqual(app.settings_canvas.yview()[0], 0)
        self.assertEqual(app.method_key(), m.CALCULATION_METHOD)
        app._data_failed("offline")
        self.choose(app.language_box, english)
        self.assertEqual(app.status.get(), "Could not fetch prayer times")
        app.date_info = {"hijri": {"month": {"number": 7}, "day": 9, "year": 1448},
                         "gregorian": {"month": {"number": 12}, "day": 18, "year": 2026}}
        app.timings = dict(zip(dict(m.DISPLAY_PRAYERS), ["05:00", "07:30", "12:15", "15:00", "18:00", "19:30"]))
        app.now_for_location = lambda: datetime(2026, 12, 18, 10)
        app.fetch_date = app.now_for_location().date()
        app._data_ready()
        app.save_button.invoke()
        app.nav_button.invoke()
        self.root.update()
        self.assertEqual(app.next_name.get(), "Jumu'ah")
        self.assertEqual(app.display_dates(), ("9 Rajab 1448", "18 December 2026"))
        self.assertEqual(app.next_time.get(), "12:15 PM")
        canvas = app.main_canvas
        for item in canvas.find_all():
            if canvas.type(item) == "text":
                self.assertNotRegex(canvas.itemcget(item, "text"), r"[\u0600-\u06ff]")
        app.nav_button.invoke()
        self.choose(app.language_box, arabic)
        self.assertEqual(app.display_dates(), ("9 رجب 1448", "18 ديسمبر 2026"))
        self.assertEqual(app.next_name.get(), "الجمعة")
        self.assertEqual(app.next_time.get(), "12:15 م")


if __name__ == "__main__":
    unittest.main()


