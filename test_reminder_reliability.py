"""Reminder retry and settings behavior with an isolated Windows profile."""
from datetime import datetime, timedelta
from unittest.mock import patch
from test_language import WindowTest

class ReminderReliabilityTest(WindowTest):
    def setUp(self):
        super().setUp()
        self.app.timings = {"Maghrib": "18:00"}
        self.app.committed.update(enabled=True, adhan_enabled=True, reminder_enabled=True,
                                  iq_enabled=False, lead_minutes=10)
        self.app.committed["prayer_reminders"]["Maghrib"] = None
        self.target = datetime(2026, 12, 19, 18)

    def test_failed_delivery_is_retried_and_success_deduplicated(self):
        with patch.object(self.app, "show_alert", side_effect=[False, True]) as show:
            self.app.check_prayers(self.target)
            self.assertFalse(self.app.last_alerts)
            self.app.check_prayers(self.target + timedelta(seconds=1))
            self.app.check_prayers(self.target + timedelta(seconds=2))
            self.assertEqual(show.call_count, 2)
            self.assertEqual(show.call_args.args[2], "Maghrib")

    def test_late_alert_and_per_prayer_lead(self):
        self.app.committed["prayer_reminders"]["Maghrib"] = 15
        with patch.object(self.app, "show_alert", return_value=True) as show:
            self.app.check_prayers(self.target - timedelta(minutes=16))
            show.assert_not_called()
            self.app.check_prayers(self.target - timedelta(minutes=15))
            self.assertEqual(show.call_args.kwargs["preview_minutes"], 15)
            self.app.check_prayers(self.target + timedelta(minutes=2))
            self.assertTrue(show.call_args.args[0])
            self.assertTrue(show.call_args.kwargs["late"])
            self.assertEqual(show.call_args.kwargs["prayer_target"], self.target)

    def test_banner_failure_uses_audio_fallback_and_retries_if_no_channel(self):
        app = self.app
        app.scheduled_alert = True
        app.committed["windows_toasts"] = False
        with patch.object(app, "_new_banner", side_effect=RuntimeError("unavailable")), \
             patch.object(app, "_play_prayer_audio", side_effect=[False, True]) as audio:
            app.check_prayers(self.target)
            self.assertFalse(app.last_alerts)
            app.check_prayers(self.target + timedelta(seconds=1))
            self.assertEqual(audio.call_count, 2)
            self.assertTrue(app.last_alerts)

    def test_active_banner_defers_instead_of_losing_prayer(self):
        app = self.app
        app.banner_kind = "prayer"
        with patch.object(app, "show_alert", return_value=True) as show:
            app.check_prayers(self.target)
            show.assert_not_called()
            self.assertFalse(app.last_alerts)
            app.banner_kind = None
            app.check_prayers(self.target + timedelta(seconds=5))
            show.assert_called_once()

    def test_invalid_full_athan_falls_back_to_chime(self):
        import main as m
        app = self.app
        source = m.APP_DIR / "invalid.wav"
        source.write_bytes(b"not a wave file, safely invalid")
        app.committed.update(prayer_sound=True, adhan_volume=50, full_adhan_file=str(source))
        app.committed["prayer_audio"]["Maghrib"] = "athan"
        app.scheduled_alert = True
        with patch.object(m, "winsound") as sound, patch.object(m.threading, "Thread") as thread, \
             patch.object(m.reminder_audio, "play", return_value=True) as play:
            self.assertTrue(app._play_prayer_audio(app.committed, True, "Maghrib"))
            thread.call_args.kwargs["target"]()
            play.assert_called_once_with(sound, "now")

    def test_channel_exceptions_preserve_banner_and_deduplication(self):
        import main as m
        app = self.app
        app.committed["windows_toasts"] = True
        app.scheduled_alert = True
        with (patch.object(m.prayer_calendar, "toast", side_effect=OSError) as toast,
              patch.object(app, "_play_prayer_audio", side_effect=RuntimeError) as audio,
              patch.object(app, "_slide_banner") as slide):
            app.check_prayers(self.target)
            self.assertTrue(app.last_alerts)
            self.assertIsNotNone(app.active_banner)
            app._close_banner()
            app.check_prayers(self.target + timedelta(seconds=1))
            toast.assert_called_once()
            audio.assert_called_once()
            slide.assert_called_once()
