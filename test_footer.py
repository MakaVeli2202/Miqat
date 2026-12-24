"""Overview footer translations and refresh behavior."""
from datetime import datetime
from unittest.mock import patch

import home_view
import main
from test_language import WindowTest


class FooterTest(WindowTest):
    def test_rotation(self):
        catalog = home_view.FOOTER_PHRASES
        self.assertEqual(set(catalog), set(main.LANGUAGES))
        count = len(catalog["en"])
        self.assertGreater(count, 8)
        for lang, phrases in catalog.items():
            self.assertEqual(len(phrases), count)
            self.assertEqual(len(set(phrases)), count)
            for i, phrase in enumerate(phrases):
                self.assertTrue(phrase.strip())
                self.assertEqual(home_view.footer_phrase(lang, 12*i), phrase)
                self.assertEqual(home_view.footer_phrase(lang, 12*i + 11.9), phrase)
                if lang != "en":
                    self.assertNotIn(phrase, catalog["en"])
            self.assertEqual(home_view.footer_phrase(lang, 12*count), phrases[0])

    def test_language_change_and_refresh_without_timings(self):
        app = self.app
        app.timings = {}
        app.show_page("main")
        self.root.update()
        canvas = app.main_canvas

        def footer():
            return [canvas.itemcget(i, "text") for i in canvas.find_all()
                    if canvas.type(i) == "text"][-1]

        with patch.object(app, "now_for_location") as clock:
            clock.return_value = datetime.fromtimestamp(12*10)
            for lang, expected in (("fr", "Allah me suffit"), ("de", "Allah genügt mir"),
                                   ("ar", "حسبي الله"), ("en", "Allah is sufficient for me")):
                app.language_box.set(main.LANGUAGES[lang])
                app.change_language()
                self.assertEqual(footer(), expected)
            clock.return_value = datetime.fromtimestamp(12*11)
            app.update_next()
            self.assertEqual(footer(), "My Lord, forgive me and have mercy on me")
