import os

from test_language import WindowTest
import main as m
from unittest.mock import patch
class WinTest(WindowTest):
 def test_tray(self):
  # GitHub-hosted Windows runners do not provide a reliable interactive tray
  # session. Keep this integration test active locally, but do not make a
  # release build depend on runner-specific shell/tray timing.
  if os.environ.get('CI'):
   self.skipTest('Windows tray visibility requires an interactive desktop session')
  a=self.app
  d=a.desktop=m.desktop.Desktop(a,False)
  def run(ms):
   self.root.after(ms,self.root.quit)
   self.root.mainloop()
  try:
   run(1300)
   self.assertTrue(d.ready)
   d.tip=True
   self.root.tk.call(self.root.protocol('WM_DELETE_WINDOW'))
   self.assertEqual(self.root.state(),'withdrawn')
   self.assertTrue(d.icon.visible)
   a.test_soon_button.invoke()
   run(400)
   self.assertTrue(a.active_banner.winfo_ismapped())
   a._close_banner()
   d.icon()
   run(500)
   self.assertNotEqual(self.root.state(),'withdrawn')
   self.assertFalse(d.store)
   self.assertEqual(a.update_button['state'],'normal' if d.repo else 'disabled')
   with patch.object(m.desktop.messagebox,'askyesno',return_value=False),patch.object(d.icon,'notify'):
    d.store=True
    d.done(10,False)
    self.assertTrue(d.available)
    self.assertEqual(a.update_button['state'],'normal')
  finally:
   d.stop()

class StartupTest(WindowTest):
 def test_background_and_activation(self):
  # Start a separate hidden window with a private activation event.
  root=m.Toplevel(self.root)
  seen=[]
  root.bind("<Map>",lambda e:seen.append(True) if e.widget==root else None)
  mod=m.desktop
  import uuid
  token="Local\\Salati.Test."+uuid.uuid4().hex
  create=mod.kernel.CreateEventW
  with patch.object(mod.kernel,"CreateEventW",side_effect=lambda *a:create(*a[:3],token)):
   event=mod.instance(activate=False)
   self.assertTrue(event)
   try:
    app=m.PrayerDesk(root,start_hidden=True)
    app.desktop=d=mod.Desktop(app,event)
    d.tip=True
    def run(ms):
     self.root.after(ms,self.root.quit)
     self.root.mainloop()
    run(1250)
    self.assertTrue(d.ready)
    self.assertTrue(d.icon.visible)
    self.assertFalse(seen)
    self.assertEqual(root.state(),'withdrawn')
    self.assertIsNone(mod.instance(activate=False))
    run(300)
    self.assertEqual(root.state(),'withdrawn')
    app.test_soon_button.invoke()
    run(420)
    self.assertTrue(app.active_banner.winfo_ismapped())
    self.assertEqual(root.state(),'withdrawn')
    app._close_banner()
    self.assertIsNone(mod.instance())
    run(340)
    self.assertTrue(root.winfo_ismapped())
    self.root.tk.call(root.protocol('WM_DELETE_WINDOW'))
    self.assertEqual(root.state(),'withdrawn')
   finally:
    for job in root.tk.splitlist(root.tk.call('after','info')):
     if any(cmd in str(root.tk.call('after','info',job)) for cmd in root._tclCommands or []):
      root.after_cancel(job)
    app.close()
    mod.kernel.CloseHandle(event)
class BackgroundSettingsTest(WindowTest):
 def setUp(self):
  # Keep the Windows startup key untouched even when testing failures.
  self.read_startup=self.enterContext(patch.object(m.desktop,"startup_value",return_value=None))
  self.write_startup=self.enterContext(patch.object(m.desktop,"set_startup_value"))
  super().setUp()

 def test_save_and_cancel(self):
  a=self.app
  a._toggle_card('background',True)
  self.assertTrue(a.keep_running.get())
  self.assertFalse(a.autostart.get())
  a.startup_box.invoke()
  a.keep_running_box.invoke()
  self.choose(a.theme_box,1)
  self.assertTrue(a.autostart.get())
  self.assertFalse(a.keep_running.get())
  self.write_startup.assert_not_called()
  a.nav_button.invoke()
  a.nav_button.invoke()
  self.assertTrue(a.keep_running.get())
  self.assertFalse(a.autostart.get())
  a.startup_box.invoke()
  a.keep_running_box.invoke()
  a.save_button.invoke()
  self.write_startup.assert_called_once_with(m.desktop.startup_command())
  self.assertFalse(m.load_settings()['keep_running'])
  a.startup_box.invoke()
  a.save_button.invoke()
  self.write_startup.assert_called_with(None)
  self.assertEqual(self.write_startup.call_count,2)

 def test_save_failure(self):
  a=self.app
  a.startup_box.invoke()
  a.keep_running_box.invoke()
  with patch.object(m.messagebox,'showerror') as alert, patch.object(m,'save_settings',side_effect=OSError('denied')):
   a.save_button.invoke()
   alert.assert_called_once()
  self.write_startup.assert_called_with(None)
  self.assertTrue(a.committed['keep_running'])
  self.assertIsNone(a.startup_original)

 def test_close_uses_saved_preference(self):
  a=self.app
  d=m.desktop.Desktop(a,False)
  with patch.object(d,'hide') as hide, patch.object(a,'close') as close:
   a.keep_running_box.invoke()
   d.close_window()
   hide.assert_called_once()
   close.assert_not_called()
   a.save_button.invoke()
   d.close_window()
   self.assertEqual(hide.call_count, 2)
   close.assert_not_called()

 def test_installer_and_reopen(self):
  a=self.app
  self.read_startup.return_value='"C:\\Program Files\\Salati\\Salati.exe" --background'
  a.load_startup_state()
  self.assertTrue(a.autostart.get())
  a.save_button.invoke()
  self.write_startup.assert_not_called()
  self.assertTrue(m.desktop.startup_command().endswith(' --background'))
  with patch.object(m.desktop.sys,'frozen',True,create=True):
   self.assertEqual(m.desktop.startup_command(),'"'+m.sys.executable+'" --background')
