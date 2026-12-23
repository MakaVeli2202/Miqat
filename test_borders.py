from test_language import WindowTest
from unittest.mock import patch
import main as m
class BorderTest(WindowTest):
    def test_saved_theme(self):
        for mode in ('light','dark'):
            settings=m.load_settings()
            settings['theme']=mode
            with patch.object(m,'load_settings',return_value=settings):
                root=m.Toplevel(self.root)
                app=m.PrayerDesk(root)
                root.update_idletasks()
                self.assertEqual(root.cget('bg'), m.THEMES[mode]['bg'])
                self.assertEqual(app.header.cget('bg'), m.THEMES[mode]['panel'])
                for widget in (app.body,app.main_canvas,app.settings_canvas):
                    self.assertEqual(widget.cget('bg'),m.THEMES[mode]['bg'])
                for job in root.tk.splitlist(root.tk.call('after','info')):
                    if any(cmd in str(root.tk.call('after','info',job)) for cmd in root._tclCommands or []):
                        root.after_cancel(job)
                app.close()
