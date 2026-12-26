"""Home scenes follow the actual prayer period without a rotating quote."""
from datetime import datetime
from unittest.mock import patch
import home_view
import main
from test_language import WindowTest

class FooterTest(WindowTest):
    def test_scene_follows_current_period(self):
        app = self.app
        app.timings = dict(zip(dict(main.PRAYERS), ["05:00", "12:00", "15:00", "18:00", "20:00"]))
        app.previous_times = None
        app.show_page("main")
        self.root.update()
        for hour, expected in ((4, "Isha"), (6, "Fajr"), (13, "Dhuhr"),
                               (17, "Asr"), (19, "Maghrib"), (22, "Isha")):
            app.now_for_location = lambda hour=hour: datetime(2026, 12, 19, hour)
            app._main_canvas_cache_key = None
            with patch.object(home_view, "panel", wraps=home_view.panel) as panel:
                app.draw_main_canvas()
            self.assertEqual(panel.call_args_list[0].args[0], expected)

    def test_language_change_and_refresh_without_timings(self):
        app = self.app
        app.timings = {}
        app.show_page("main")
        for lang in ("fr", "de", "ar", "en"):
            app.language_box.set(main.LANGUAGES[lang])
            app.change_language()
            app.update_next()
            self.root.update()
            texts = [app.main_canvas.itemcget(i, "text") for i in app.main_canvas.find_all()
                     if app.main_canvas.type(i) == "text"]
            self.assertNotIn("Allah is sufficient for me", texts)
