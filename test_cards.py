from test_language import WindowTest
class CardsTest(WindowTest):
    def test_preferences_shows_one_section_at_a_time(self):
        a = self.app
        for destination, expected in (
            ("reminders", ("prayers", "iqama", "adhkar")),
            ("desktop", ("taskbar", "background")),
            ("settings", ("location", "offsets", "appearance", "updates")),
        ):
            a.destinations[destination].invoke()
            self.root.update()
            self.assertEqual(a.current_page, "settings")
            self.assertTrue(a.destinations["settings"].winfo_ismapped())
            self.assertTrue(a.save_button.winfo_ismapped())
            self.assertEqual([k for k, card in a.cards.items() if card[0].winfo_ismapped()], [expected[0]])
            for key in expected:
                a.settings_quick_buttons[key].invoke()
                self.root.update()
                self.assertEqual([k for k, card in a.cards.items() if card[0].winfo_ismapped()], [key])

    def test_live_settings_viewport(self):
        a = self.app
        self.root.state("normal")
        self.root.geometry("1500x856")
        a.language.set("en")
        a.apply_language()
        for destination, title in (("reminders", "Reminders"), ("desktop", "Desktop"),
                                   ("settings", "Preferences")):
            a.destinations[destination].invoke()
            self.root.update()
            self.assertEqual(a.page_title["text"], title)
            self.assertTrue(a.settings_canvas.winfo_viewable())
            self.assertTrue(a.settings_quickbar.winfo_viewable())
            self.assertEqual(a.card_slot.pack_slaves(), [a.cards[a.section][0]])
            self.assertTrue(a.cards[a.section][3].winfo_viewable())
        self.assertEqual(a.header.winfo_width(), 210)
        self.assertEqual(a.settings_visual.winfo_width(), 390)
        for field in (a.country_box, a.city_box):
            self.assertTrue(field.entry.winfo_viewable())
            self.assertEqual(field.winfo_width(), 310)
            self.assertLess(field.winfo_rooty() + field.winfo_height(), a.footer.winfo_rooty())
        a.country_box.toggle_suggestions()
        self.root.update()
        self.assertTrue(a.country_box.listbox.winfo_viewable())
        self.assertIs(a.country_box.listbox.master, self.root)
        self.root.geometry("820x600")
        self.root.update()
        footer_y = a.footer.winfo_rooty()
        a.settings_canvas.yview_moveto(1)
        self.root.update()
        self.assertEqual(a.footer.winfo_rooty(), footer_y)
        self.assertEqual(footer_y + a.footer.winfo_height(), self.root.winfo_rooty() + self.root.winfo_height())

    def test_mirrored_rail_and_preview(self):
        a = self.app
        for lang, side in (("en", "left"), ("ar", "right")):
            a.language.set(lang)
            a.apply_language()
            a.destinations["reminders"].invoke()
            self.root.update()
            self.assertEqual(a.header.pack_info()["side"], side)
            self.assertTrue(a.preview_strip.winfo_ismapped())
            a.settings_quick_buttons["iqama"].invoke()
            self.root.update()
            self.assertFalse(a.preview_strip.winfo_ismapped())

    def test_cards(self):
        a=self.app
        self.assertEqual(len(a.cards),9)
        self.assertIn("taskbar",a.cards)
        self.assertIn("offsets",a.cards)
        for key, (_,title,_,body,*_) in a.cards.items():
            self.assertFalse(hasattr(title, "invoke"))
            a._toggle_card(key)
            self.root.update()
            self.assertTrue(body.winfo_ismapped())
            self.assertTrue(a.save_button.winfo_ismapped())
        self.assertEqual(len(a.open_cards),9)
        self.assertIn("taskbar",a.cards)
        self.assertTrue(a.save_button.winfo_ismapped())

