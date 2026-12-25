"""Settings dependency and localized live card regression coverage."""
from datetime import datetime
from unittest.mock import patch
from zoneinfo import ZoneInfo

import main as m
import taskbar as tb
from test_language import WindowTest


class CompactTest(WindowTest):
    def disabled(self, *widgets):
        for widget in widgets:
            self.assertEqual(str(widget["state"]), "disabled")
            self.assertFalse(widget.tk.getboolean(widget["takefocus"]))

    def test_scoped_dependencies(self):
        a = self.app
        for theme in ("light", "dark"):
            a.theme.set(theme)
            a.rebuild_ui()
            for lang in m.LANGUAGES:
                a.language.set(lang)
                a.apply_language()
                a.reminder_enabled_box.invoke()
                self.disabled(a.lead_box)
                self.assertEqual(str(a.notification_box["state"]), "readonly")
                a.adhan_enabled_box.invoke()
                self.disabled(a.notification_box)
                a.adhan_enabled_box.invoke()
                a.reminder_enabled_box.invoke()
                a.sound_toggle.invoke()
                self.disabled(a.sound_box, a.seconds_box, a.volume_slider)
                self.assertEqual(str(a.notification_box["state"]), "readonly")
                a.sound_toggle.invoke()
                a.iq_toggle.invoke()
                self.disabled(a.auto_toggle, *[field[2] for field in a.iq_fields.values()])
                a.iq_toggle.invoke()
                self.disabled(a.iq_fields["Asr"][2])
                self.assertEqual(str(a.iq_fields["Friday"][2]["state"]), "readonly")
                a.enabled_box.invoke()
                self.disabled(a.lead_box, a.reminder_enabled_box, a.adhan_enabled_box,
                              a.iq_toggle, a.sound_toggle, a.per_prayer_button)
                self.assertEqual(a.dhikr_toggle["state"], "normal")
                a.enabled_box.invoke()

    def test_disabled_input_restore_and_save(self):
        a = self.app
        a.open_banner_settings()
        self.choose(a.lead_box, 1)
        value = a.lead_box.get()
        a.reminder_enabled_box.invoke()
        for event in ("<Button-1>", "<ButtonRelease-1>", "<Down>", "<space>", "<F4>"):
            a.lead_box.event_generate(event)
            self.root.update()
            self.assertFalse(a.lead_box.instate(["pressed"]))
            self.assertEqual(a.lead_box.get(), value)
        a.save_button.invoke()
        saved = m.load_settings()
        self.assertFalse(saved["reminder_enabled"])
        self.assertEqual(saved["lead_minutes"], a.lead_minutes)
        self.disabled(a.lead_box)
        a.reminder_enabled_box.invoke()
        self.assertEqual(str(a.lead_box["state"]), "readonly")
        self.assertEqual(a.lead_box.get(), value)

    def test_independent_desktop_and_dhikr(self):
        a = self.app
        self.disabled(a.interval_box, a.duration_box, a.dhikr_sound_box)
        a.dhikr_toggle.invoke()
        a.dhikr_sound_box.invoke()
        a.dhikr_interval.set("17")
        a.dhikr_toggle.invoke()
        a.dhikr_sound_box.invoke()
        self.assertTrue(a.dhikr_sound.get())
        a.dhikr_toggle.invoke()
        self.assertEqual(a.interval_box.get(), "17")
        a.flag_boxes["counter"].invoke()
        self.disabled(a.flag_boxes["remaining"], a.flag_boxes["hide_full"])
        a.flag_boxes["remaining"].invoke()
        self.assertTrue(a.flags["remaining"].get())
        self.assertFalse(m.load_settings()["counter"])
        a.flag_boxes["counter"].invoke()
        self.assertEqual(a.flag_boxes["remaining"]["state"], "normal")

    def test_width_stability_and_mirrored_bounds(self):
        cv = m.Canvas(self.root)
        for lang in m.LANGUAGES:
            for scale in (1, 1.25, 1.5, 2):
                for code, arabic in m.PRAYERS:
                    name = self.app.display_prayer_name(code, arabic, lang, datetime(2026, 12, 25))
                    clock = m.format_clock("12:45", lang)
                    for compact in (True, False):
                        widths = set()
                        for seconds in (1, 59, 60, 3599, 3600, 36000):
                            detail = tb.caption(name, seconds, lang, True).split("  |  ")[1]
                            width = tb.measured_width(cv, scale, name, clock, detail, compact)
                            widths.add(width)
                        self.assertEqual(len(widths), 1)
                        self.assertLess(width, 316*scale)
                        height = 44 if compact else 70
                        tb.draw_panel(cv, scale, lang, tb.palette(), name, clock, detail, code,
                                      dock_height=height, card_width=width/scale)
                        for tag in ("name", "countdown"):
                            left, right = sorted((cv.bbox(tag), cv.bbox("time")))
                            self.assertTrue(left[2] < right[0] or left[1] >= right[3] or right[1] >= left[3],
                                            (lang, scale, tag, left, right))
                        x, y, r, b = cv.bbox("all")
                        self.assertTrue(x >= 0 and y >= 0 and r <= width and b <= height*scale,
                                        (lang, scale, cv.bbox("all"), width))
        self.assertLess(tb.measured_width(cv, 1, "Asr", "15:00", "", True),
                        tb.measured_width(cv, 1, "Asr", "15:00", "Noch 01:00:00", True))

    def test_second_rollover_dst_and_no_data(self):
        a = self.app
        a.language.set("en")
        c = tb.Counter(a)
        a.timings = {"Fajr": "03:00", "Dhuhr": "12:00"}
        zone = ZoneInfo("Europe/Vienna")
        with patch.object(tb, "bars", return_value=[]):
            for now, expected in (
                (datetime(2026, 3, 29, 1, 59, 59, 400000, tzinfo=zone), "00:00:01"),
                (datetime(2026, 3, 29, 3, tzinfo=zone), "09:00:00"),
                (datetime(2026, 10, 25, 2, 59, 59, tzinfo=zone, fold=0), "01:00:01"),
                (datetime(2026, 10, 25, 2, 59, 59, tzinfo=zone, fold=1), "00:00:01"),
            ):
                a.now_for_location = lambda: now
                c.sync()
                self.assertIn(expected, c.text)
            a.timings = {}
            c.sync()
            self.assertEqual(c.text, "")
            a.update_next()
            self.assertEqual(a.next_countdown.get(), m.TEXT["en"]["no_data"])
            self.assertEqual(tb.duration(-1), "00:00:00")
