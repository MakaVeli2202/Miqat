import hashlib
import io
import json
import tempfile
import threading
import unittest
from unittest.mock import patch, Mock
from pathlib import Path

import github_updates as gh
import main as m
from test_language import WindowTest


REPO = "example-user/Salati"
PAYLOAD = b"test data - never executed"
TAG = "v20.1.1"


def latest():
    asset = {"name": gh.ASSET, "state": "uploaded",
             "size": len(PAYLOAD), "digest": "sha256:"+hashlib.sha256(PAYLOAD).hexdigest(),
             "browser_download_url": f"https://github.com/{REPO}/releases/download/{TAG}/{gh.ASSET}"}
    return {"tag_name": TAG, "assets": [asset]}


class ReleaseTests(unittest.TestCase):
    def test_versions_and_channels(self):
        self.assertEqual(gh.repository("https://github.com/example-user/Salati/"), REPO)
        self.assertLess(gh.version("v1.4.9"), gh.version("v1.4.10"))
        for bad in ("http://example.org/x", "a/../b", "a/..", "a/b?version=1", "bad", "a/b#"):
            with self.assertRaises(ValueError):
                gh.repository(bad)
        for key in ("prerelease", "draft"):
            self.assertIsNone(gh.parse_release(REPO,dict(latest(),**{key:True}),"1.4.0"))
        self.assertIsNone(gh.parse_release(REPO,latest(),TAG))
        self.assertIsNone(gh.parse_release(REPO,latest(),"20.1.2"))
        self.assertEqual(gh.parse_release(REPO,latest(),"1.4.0").tag, TAG)

    def test_refuse_missing_or_wrong_artifact(self):
        for key,val in (("name","other.exe"),("state","failed"),("digest",""),("size",0),
                        ("size",gh.MAX_SIZE+1),("browser_download_url","https://example.com/fake")):
            data=latest()
            data["assets"][0][key]=val
            with self.assertRaises(ValueError):
                gh.parse_release(REPO,data,"1.4.0")

    def test_check_and_download(self):
        with patch.object(gh,"VERSION","1.4.0"),patch.object(gh,"_get",return_value=io.BytesIO(json.dumps(latest()).encode())) as get:
            r=gh.check(REPO)
        self.assertIn(f"/{REPO}/releases/latest", get.call_args.args[0])
        with tempfile.TemporaryDirectory() as td:
            for data in (b"",PAYLOAD+b"!",b"!"*len(PAYLOAD)):
                with patch.object(gh,"_get",return_value=io.BytesIO(data)), self.assertRaises(ValueError):
                    gh.download(r,td,threading.Event(),Mock())
                self.assertFalse(list(Path(td).iterdir()))
            event=threading.Event()
            event.set()
            with patch.object(gh,"_get",return_value=io.BytesIO(PAYLOAD)),self.assertRaises(InterruptedError):
                gh.download(r,td,event,Mock())
            callback=Mock()
            with patch.object(gh,"_get",return_value=io.BytesIO(PAYLOAD)):
                dest=gh.download(r,td,threading.Event(),callback)
            callback.assert_called_with(100)
            self.assertEqual(dest.read_bytes(),PAYLOAD)

    def test_redirect_allowlist(self):
        for url in ("http://github.com/file","https://example.org/file","https://github.com.example.org/path"):
            with self.assertRaises(ValueError):
                gh.GitHubRedirect().redirect_request(None,None,302,None,None,url)


class UpdateWindowTest(WindowTest):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(m.desktop,"REPOSITORY",REPO))
        self.d=self.app.desktop=m.desktop.Desktop(self.app,False)

    def tearDown(self):
        self.d.stop()
        super().tearDown()

    def test_local_build_has_no_repository_form(self):
        a=self.app
        with patch.object(m.desktop,"REPOSITORY",""):
            a.committed["github_repo"]="ignored/legacy"
            self.d.render()
            self.assertEqual(self.d.repo,"")
            self.assertFalse(hasattr(a,"repo_entry"))
            self.assertFalse(a.update_button.winfo_manager())
            self.assertFalse(a.auto_box.winfo_manager())
            self.assertNotIn("رابط",a.update_info["text"])

    def test_footer_channels_and_consent(self):
        a, d = self.app, self.d
        d.plan(None)
        button = a.footer_update_button
        for lang in m.LANGUAGES:
            a.language.set(lang)
            a.apply_language()
            d.store = False
            d.done(0, True)
            idle = button["text"]
            if lang == "en":
                self.assertEqual(idle, "Check for updates")
            with patch.object(d, "run") as run:
                button.invoke()
                run.assert_called_once_with(False)
                d.busy = True
                d.render()
                self.assertEqual(button["state"], "disabled")
                self.assertNotEqual(button["text"], idle)
                button.invoke()
                run.assert_called_once()
                d.done(10, True)
                github = button["text"]
                button.invoke()
                run.assert_called_with(True)
                d.store = True
                d.render()
                self.assertIn("Microsoft Store", button["text"])
                self.assertNotEqual(button["text"], github)
                if lang == "en":
                    self.assertEqual(github, "Install update")
                    self.assertEqual(button["text"], "Update in Microsoft Store")
                d.failed(False)
                self.assertEqual(button["text"], idle)
                self.assertEqual(button["state"], "normal")
        d.done(10, True)
        with patch.object(m.desktop.messagebox, "askyesno", side_effect=[False, True]), \
             patch.object(m.desktop.threading, "Thread", side_effect=lambda **kw: Mock(start=kw["target"])), \
             patch.object(m.desktop.subprocess, "run", return_value=Mock(returncode=11)) as store:
            button.invoke()
            store.assert_not_called()
            button.invoke()
            self.assertEqual(store.call_args.args[0][-1], "install")
            d.pump()
            self.assertFalse(d.available)

    def test_manual_save_auto_opt_out(self):
        a=self.app
        self.assertEqual(a.update_button.winfo_manager(),"pack")
        self.assertNotIn(REPO,a.update_info["text"])
        self.assertFalse(hasattr(a,"repo_entry"))
        a.auto_box.invoke()
        a.save_button.invoke()
        self.assertEqual(self.d.repo,REPO)
        self.assertTrue(m.load_settings()["auto_updates"])
        with patch.object(self.d,"run") as run:
            self.d.auto_check()
            run.assert_called_once()
        self.assertEqual(a.update_button["state"],"normal")

    def test_notify_once_and_confirm(self):
        d=self.d
        a=self.app
        d.icon=Mock()
        d.ready=True
        self.root.withdraw()
        release=gh.parse_release(REPO,latest(),"1.4.0")
        d.checked(release,True)
        d.checked(release,True)
        self.assertTrue(d.available)
        d.icon.notify.assert_called_once()
        self.assertIn(TAG,a.update_info["text"])
        with patch.object(m.desktop.messagebox,"askyesno",return_value=False),patch.object(gh,"download") as dl:
            a.download_button.invoke()
            dl.assert_not_called()
        with patch.object(m.desktop.subprocess,"Popen",side_effect=OSError),patch.object(a,"close") as close:
            d.launch_installer('dummy.exe')
            close.assert_not_called()
        with patch.object(m.desktop.subprocess,"Popen") as spawn,patch.object(a,"close") as close:
            d.launch_installer('dummy.exe')
            self.assertIn("/SALATIUPDATE=1",spawn.call_args.args[0])
            close.assert_called_once()

    def test_background_check_and_approved_install(self):
        a,d=self.app,self.d
        d.plan(None)
        # Run only the update worker inline and drain its normal UI queue.
        def worker(*, target, **kwargs):
            return Mock(start=target)

        with tempfile.TemporaryDirectory() as folder, patch.object(Path, "home", return_value=Path(folder)), \
             patch.object(gh, "_get",side_effect=[io.BytesIO(json.dumps(latest()).encode()),io.BytesIO(PAYLOAD)]), \
             patch.object(m.desktop.threading, "Thread", side_effect=worker), \
             patch.object(m.desktop.messagebox, "askyesno", side_effect=[False, True]), \
             patch.object(m.desktop.subprocess, "Popen") as spawn, patch.object(a,"close") as close:
            d.auto_check()
            d.pump()
            self.assertTrue(d.available)
            a.download_button.invoke()
            spawn.assert_not_called()
            a.download_button.invoke()
            d.pump()
            spawn.assert_called_once()
            self.assertEqual(Path(spawn.call_args.args[0][0]).read_bytes(),PAYLOAD)
            close.assert_called_once()

    def test_tray_exit_during_banner_even_on_cleanup_failure(self):
        from pystray._util import win32
        a=self.app
        d=self.d
        self.root.withdraw()
        self.root.after(1100,self.root.quit)
        self.root.mainloop()
        self.assertTrue(d.ready)
        a.test_now_button.invoke()
        self.assertIsNotNone(a.active_banner)
        with (patch.object(win32,"SetForegroundWindow"), patch.object(win32,"GetCursorPos"),
              patch.object(win32,"TrackPopupMenuEx",return_value=4)):
            d.icon._on_notify(0,win32.WM_RBUTTONUP)
        self.assertTrue(d.exit_requested.is_set())
        with patch.object(self.root,"destroy") as destroy, patch.object(a.audio_folder,"cleanup",side_effect=PermissionError):
            d.pump()
            destroy.assert_called_once()
        d.tray_thread.join(2)
        self.assertFalse(d.tray_thread.is_alive())
        self.assertTrue(d.cancelled.is_set())
        self.assertIsNone(a.active_banner)
