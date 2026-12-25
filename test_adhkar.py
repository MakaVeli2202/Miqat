"""Exercise the reminder UI without using the real profile or playing audio."""
import io
import wave
from datetime import datetime
from unittest.mock import Mock, patch

import adhkar
import main as m
from test_language import WindowTest


class ReminderTest(WindowTest):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(m.Toplevel, "deiconify", lambda window: None))

    def tearDown(self):
        self.app._close_banner()
        super().tearDown()

    def test_preview_while_disabled(self):
        app = self.app
        self.assertFalse(app.dhikr_enabled.get())
        self.assertFalse(app.dhikr_sound.get())
        app.dhikr_preview.invoke()
        first = app.dhikr_schedule.last
        self.assertEqual(app.banner_kind, "preview")
        app.dhikr_preview.invoke()
        self.assertNotEqual(app.dhikr_schedule.last, first)
        self.assertIsNone(app.dhikr_schedule.due)
        self.assertFalse(m.load_settings()["adhkar_enabled"])
        self.assertEqual(len([w for w in self.root.winfo_children() if isinstance(w,m.Toplevel)]), 1)

    def test_preferences_and_position(self):
        app = self.app
        self.root.after(200, self.root.quit)
        self.root.mainloop()
        self.root.state("normal")
        for geometry, lang in (("820x600", 0), ("980x680", 1), ("2543x1350", 0)):
            self.root.geometry(geometry)
            self.choose(app.language_box, lang)
            app.open_adhkar()
            self.root.update()
            canvas = app.settings_canvas
            for widget in (app.dhikr_title, app.dhikr_preview, app.duration_box, app.interval_box):
                x = widget.winfo_rootx() - canvas.winfo_rootx()
                y = widget.winfo_rooty() - canvas.winfo_rooty()
                self.assertGreaterEqual(min(x,y), 0)
                self.assertLessEqual(x + widget.winfo_width(), canvas.winfo_width())
                self.assertLessEqual(y + widget.winfo_height(), canvas.winfo_height())
        app.dhikr_toggle.invoke()
        for i, minutes in enumerate((*range(2, 21), 30, 60)):
            self.choose(app.interval_box, i)
            self.assertEqual(app.settings["adhkar_minutes"], minutes)
        self.assertEqual(app.settings["adhkar_minutes"], 60)
        self.choose(app.duration_box, 10)
        app.dhikr_interval.set("١٧")
        app.save_adhkar()
        app.dhikr_sound_box.invoke()
        for invalid in ("0", "", "1.5", "1441"):
            app.dhikr_interval.set(invalid)
            app.save_adhkar()
            self.assertEqual(app.settings["adhkar_minutes"],17)
        app.dhikr_interval.set("17")
        app.save_button.invoke()
        saved = m.load_settings()
        self.assertTrue(saved["adhkar_enabled"] and saved["adhkar_sound"])
        self.assertEqual(saved["adhkar_seconds"], 15)
        with patch("adhkar.time.monotonic", return_value=100):
            self.assertEqual(adhkar.Schedule(saved).due, 100 + 17 * 60)

    def test_prayer_priority_and_timer(self):
        app = self.app
        app.timings = dict(zip(dict(m.PRAYERS), ["05:00", "12:15", "15:00", "18:00", "19:30"]))
        app.now_for_location = lambda: datetime(2026, 12, 17, 12, 15)
        app.fetch_date = app.now_for_location().date()
        app.dhikr_toggle.invoke()
        app.save_button.invoke()
        app.dhikr_schedule.due = 0
        app.tick()
        self.assertEqual(app.banner_kind, "prayer")
        app.dhikr_preview.invoke()
        self.assertEqual(app.banner_kind, "prayer")
        self.assertTrue(app.dhikr_schedule.ready())
        app._close_banner()
        app.tick()
        self.assertEqual(app.banner_kind, "adhkar")
        self.assertFalse(app.dhikr_schedule.ready())
        app.test_now_button.invoke()
        self.assertEqual(app.banner_kind, "prayer")
        app._close_banner()
        app.dhikr_toggle.invoke()
        app.save_button.invoke()
        self.assertIsNone(app.dhikr_schedule.due)

    def test_text_bounds_and_sound(self):
        canvas = m.Canvas(self.root, width=adhkar.WIDTH, height=adhkar.HEIGHT)
        for lang, index in (("ar", 0), ("en", 1)):
            for pair in adhkar.PHRASES:
                canvas.delete("all")
                adhkar.draw_banner(canvas, pair[index], lang)
                x1,y1,x2,y2 = canvas.bbox(canvas.find_all()[-1])
                self.assertGreaterEqual(y1, 29, pair)
                self.assertLessEqual(y2, adhkar.HEIGHT-3, pair)
                self.assertGreater(x1, 0)
                self.assertLess(x2, adhkar.WIDTH)
        sound = Mock(SND_MEMORY=4, SND_NODEFAULT=2)
        m.reminder_audio.play(sound, "adhkar")
        with wave.open(io.BytesIO(sound.PlaySound.call_args.args[0])) as wav:
            self.assertAlmostEqual(wav.getnframes()/wav.getframerate(), 0.34, places=2)

