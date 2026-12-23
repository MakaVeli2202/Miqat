from test_language import WindowTest
import main as m
class ThemeImageTest(WindowTest):
    def test_switch(self):
        a=self.app
        for index in (2, 0, 2):
            self.choose(a.theme_box,index)
            a.show_page('main')
            self.root.update()
            self.assertEqual(a._main_canvas_cache_key[2],a.theme.get())
            self.assertEqual(a.main_canvas.itemcget(a.main_canvas.find_all()[0], 'image'),
                             str(a._main_canvas_photo))
            a.show_page('settings')
            self.root.update()
