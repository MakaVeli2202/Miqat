from datetime import datetime

import main as m
from test_language import WindowTest


class PreferencesTest(WindowTest):
    def test_locale_preserves_drafts(self):
        a = self.app
        self.choose(a.profile_box, 2)
        self.choose(a.notification_box, m.NOTIFICATION_SECONDS.index(45))
        self.choose(a.seconds_box, m.CLIP_SECONDS.index(11))
        self.choose(a.sound_box, 1)
        a.auto_toggle.invoke()
        self.choose(a.iq_fields["Asr"][2], m.IQ_VALUES.index(27))
        self.choose(a.theme_box, 1)
        for index in range(len(m.LANGUAGES)):
            self.choose(a.language_box, index)
            self.assertEqual(a.profile_box.current(), 2)
            self.assertEqual(a.theme_box.current(), 1)
            self.assertEqual(a.sound_box.current(), 1)
            self.assertEqual(m.NOTIFICATION_SECONDS[a.notification_box.current()], 45)
            self.assertEqual(m.CLIP_SECONDS[a.seconds_box.current()], 11)
            self.assertEqual(a.iq_delay("Asr"), 27)
            self.assertFalse(m.SETTINGS_FILE.exists())
        a.save_button.invoke()
        self.root.update()
        saved = m.load_settings()
        self.assertEqual(saved["method"], tuple(m.CALCULATION_METHODS)[2])
        self.assertEqual(saved["iq_minutes"]["Asr"], 27)
        self.assertEqual(saved["prayer_notification_seconds"], 45)
        self.assertEqual(saved["prayer_seconds"], 11)
        self.assertEqual(saved["at_sound"], "adhan")
        self.assertEqual(saved["theme"], "light")

    def test_friday_schedule_bounds(self):
        a = self.app
        a.now_for_location = lambda: datetime(2026, 12, 18, 10, 15)
        a.fetch_date = a.now_for_location().date()
        a.base_timings = dict.fromkeys(dict(m.DISPLAY_PRAYERS), "12:35")
        self.root.geometry("820x600")
        a._toggle_card("offsets")
        for lang in m.LANGUAGES:
            a.language.set(lang)
            a.apply_language()
            self.root.update()
            for code, ctrl in a._schedule_control_windows.items():
                boxes = [a.schedule_preview.bbox(z) for z in
                         ("name-"+code, ctrl, a._schedule_result_windows[code])]
                for p, q in zip(boxes, boxes[1:]):
                    self.assertTrue(min(p[2], q[2]) <= max(p[0], q[0]) or
                                    min(p[3], q[3]) <= max(p[1], q[1]), (lang, code, boxes))
        a.offset_entries["Asr"].delete(0, "end")
        a.offset_entries["Asr"].insert(0, "17")
        self.assertEqual(a.offset_adjusted["Asr"]["text"], m.format_clock("12:52", lang))

    def test_theme_rebuild_keeps_panels_and_icons_in_sync(self):
        a = self.app
        for index, key in ((1, "light"), (0, "dark"), (1, "light")):
            self.choose(a.theme_box, index)
            a._toggle_card("taskbar")
            self.root.update()
            self.assertEqual(a.colors, m.THEMES[key])
            self.assertEqual(a.header["bg"], a.colors["rail"])
            self.assertEqual(a.counter_preview["bg"], m.taskbar.palette(key)[0])
            self.assertEqual(a.selected_icons is a.ui_icons, key == "dark")
            a.show_update_toast()
            self.assertEqual(a.update_toast["bg"], a.colors["panel2"])
            a.update_toast.destroy()

    def test_theme_tiles_and_immediate_taskbar_hint(self):
        a = self.app
        a._toggle_card("appearance")
        for key in ("light", "dark"):
            a.theme_tiles[key].invoke()
            self.root.update()
            self.assertEqual(a.theme.get(), key)
            self.assertIn("✓", a.theme_tiles[key]["text"])
            self.assertEqual(a.theme_box.get(), m.THEME_NAMES[a.language.get()][key])
            self.assertFalse(m.SETTINGS_FILE.exists())
        a.language.set("en")
        a.apply_language()
        a._toggle_card("taskbar")
        self.assertIn("immediately", a.save_hint["text"])
        a._toggle_card("appearance")
        self.assertNotIn("immediately", a.save_hint["text"])
