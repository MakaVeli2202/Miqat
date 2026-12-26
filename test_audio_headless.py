"""Headless audio fallback checks: no Tk window or sound output."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import main

class HeadlessAudioFallback(unittest.TestCase):
    def test_bad_wave_falls_back_to_now_chime(self):
        with TemporaryDirectory() as folder:
            path=Path(folder)/"broken.wav"
            path.write_bytes(b"not a wave file, safely invalid")
            app=SimpleNamespace(audio_folder=SimpleNamespace(name=folder), adhan_job=None,
                                scheduled_alert=False, stop_adhan=lambda: None)
            prefs={"prayer_audio":{"Maghrib":"athan"}, "prayer_sound":True,
                   "at_sound":"adhan", "adhan_volume":50,
                   "full_adhan_file":str(path), "prayer_seconds":6}
            with (patch.object(main, "winsound") as sound, patch.object(main.threading, "Thread") as thread,
                  patch.object(main.reminder_audio, "play", return_value=True) as play):
                self.assertTrue(main.PrayerDesk._play_prayer_audio(app, prefs, True, "Maghrib"))
                thread.call_args.kwargs["target"]()
                play.assert_called_once_with(sound, "now")
