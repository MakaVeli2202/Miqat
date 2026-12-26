"""Glass prayer banner checks in an isolated Windows profile."""
from datetime import datetime
from unittest.mock import patch

import main as m
from test_language import WindowTest


class BannerTest(WindowTest):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(m.Toplevel, "deiconify", lambda window: None))
        self.app.timings = dict(zip(dict(m.PRAYERS), ["05:00", "12:15", "15:00", "17:42", "19:30"]))
        self.app.now_for_location = lambda: datetime(2026, 12, 17, 17, 32)
        self.app.fetch_date = self.app.now_for_location().date()
        self.app.open_banner_settings()
        self.root.update()

    def tearDown(self):
        self.app._close_banner()
        super().tearDown()

    def canvas(self):
        return self.app.active_banner.winfo_children()[0]

    def test_glass_only(self):
        app = self.app
        self.assertNotIn("banner_style", m.load_settings())
        languages = ((tuple(app.language_box["values"]).index("العربية"), "المغرب"),
                     (tuple(app.language_box["values"]).index("English"), "Maghrib"))
        for lang, expected_name in languages:
            self.choose(app.language_box, lang)
            for now, button in enumerate((app.test_soon_button, app.test_now_button)):
                button.invoke()
                canvas = self.canvas()
                self.assertEqual(app.banner_kind, "prayer")
                self.assertTrue(canvas.find_withtag("headline"))
                headline = canvas.itemcget("headline", "text")
                self.assertIn(expected_name, headline)
                if not now:
                    self.assertIn("5", headline)
                self.assertIn("5:42", canvas.itemcget("subline", "text"))
                self.assertEqual(canvas.itemcget("subline", "fill"), m.glass_banner.ACCENTS[bool(now)])
                x1, y1, x2, y2 = canvas.bbox("headline")
                self.assertGreaterEqual(x1, 130)
                self.assertLessEqual(x2, 426)
                self.assertLess(y2, canvas.bbox("subline")[1])
        app._close_banner()
        app.dhikr_preview.invoke()
        self.assertEqual(app.banner_kind, "preview")

    def test_audio(self):
        app = self.app
        with patch.object(m, "winsound", object()) as sound, patch.object(m.threading, "Thread") as thread, patch.object(m.reminder_audio, "play") as play:
            app.test_soon_button.invoke()
            thread.call_args.kwargs["target"]()
            play.assert_called_with(sound, "soon")
            app.test_now_button.invoke()
            thread.call_args.kwargs["target"]()
            play.assert_called_with(sound, "now")
            app.sound_toggle.invoke()
            self.assertTrue(m.load_settings()["prayer_sound"])
            app.save_button.invoke()
            self.assertFalse(m.load_settings()["prayer_sound"])
            app.test_now_button.invoke()
            self.assertEqual(thread.call_count, 2)
        self.assertEqual(len({m.reminder_audio.cue_bytes(k) for k in ("soon", "now", "adhkar")}), 3)

    def test_adhan(self):
        app = self.app
        self.choose(app.sound_box, 1)
        app.save_button.invoke()
        self.assertEqual(m.load_settings()["at_sound"], "adhan")
        with patch.object(m, "winsound") as sound, patch.object(m.threading, "Thread") as thread, patch.object(m.reminder_audio, "play") as play:
            app.test_soon_button.invoke()
            thread.call_args.kwargs["target"]()
            play.assert_called_with(sound, "soon")
            app.test_now_button.invoke()
            self.assertTrue(sound.PlaySound.call_args.args[0].endswith("6.wav"))
            app.stop_audio.invoke()
            sound.PlaySound.assert_called_with(None, 0)
            self.assertIsNone(app.adhan_job)

    def test_friday(self):
        app = self.app
        app.now_for_location = lambda: datetime(2026, 12, 18, 11, 15)
        app.test_soon_button.invoke()
        self.assertIn("الأذان الأول", self.canvas().itemcget("headline", "text"))
        self.assertIn("11:45", self.canvas().itemcget("subline", "text"))
        app.test_now_button.invoke()
        self.assertIn("الأذان الثاني", self.canvas().itemcget("headline", "text"))
        self.assertIn("12:15", self.canvas().itemcget("subline", "text"))

    def test_visibility(self):
        self.root.after(200, self.root.quit)
        self.root.mainloop()
        self.root.state("normal")
        for size in ("820x600", "980x680", "2543x1350"):
            self.root.geometry(size)
            self.root.update()
            app = self.app
            app.open_banner_settings()
            self.root.update()
            viewport = app.settings_page
            position = app.preview_strip.winfo_rooty()
            app.settings_canvas.yview_moveto(1)
            self.root.update()
            self.assertEqual(position, app.preview_strip.winfo_rooty())
            for widget in (app.test_soon_button, app.test_now_button):
                top = widget.winfo_rooty() - viewport.winfo_rooty()
                self.assertGreaterEqual(top, 0)
                self.assertLessEqual(top + widget.winfo_height(), viewport.winfo_height())
