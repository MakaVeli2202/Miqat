"""Windows notification area, activation and Microsoft Store lifecycle."""
import ctypes as ct
from ctypes import wintypes as wt
from pathlib import Path
import os
import queue, subprocess,sys,threading
import winreg
from tkinter import messagebox
from PIL import Image

import github_updates
from datetime import datetime
from urllib.error import HTTPError
import tkinter as tk
from tkinter.scrolledtext import ScrolledText
from taskbar import Counter
from ui_text import tr
from release_config import VERSION, REPOSITORY
ASSETS=Path(__file__).resolve().parent
kernel=ct.WinDLL("kernel32",use_last_error=True)
kernel.CreateEventW.restype=wt.HANDLE
kernel.CreateEventW.argtypes=(ct.c_void_p,wt.BOOL,wt.BOOL,wt.LPCWSTR)
kernel.SetEvent.argtypes=(wt.HANDLE,)
kernel.CloseHandle.argtypes=(wt.HANDLE,)
kernel.WaitForSingleObject.argtypes=(wt.HANDLE,wt.DWORD)
def packaged():
    size=wt.UINT()
    return kernel.GetCurrentPackageFullName(ct.byref(size),None)==122

def instance(*, activate=True):
    event=kernel.CreateEventW(None,False,False,"Local\\Salati.Activate.v1")
    if event and ct.get_last_error()==183:
        if activate:
            kernel.SetEvent(event)
        kernel.CloseHandle(event)
        return None
    return event or False

STARTUP_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"

def startup_command():
    # In one-file builds __file__ is temporary. Always target the installed exe.
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --background'
    return subprocess.list2cmdline([str(Path(sys.executable).with_name("pythonw.exe")),
                                    str(ASSETS / "main.py"), "--background"])

def startup_value():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, STARTUP_KEY) as key:
            return winreg.QueryValueEx(key, "Salati")[0]
    except FileNotFoundError:
        return None

def set_startup_value(command):
    if command is not None and len(command) > 260:
        raise OSError("The Windows startup command exceeds 260 characters.")
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, STARTUP_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if command is None:
            try:
                winreg.DeleteValue(key, "Salati")
            except FileNotFoundError:
                pass
        else:
            winreg.SetValueEx(key, "Salati", 0, winreg.REG_SZ, command)

class Desktop:
    def __init__(self,app,event):
        self.app=app
        self.root=app.root
        self.event=event
        self.store=packaged()
        self.closing = False
        self.exit_requested = threading.Event()
        self.cancelled = threading.Event()
        self.release = None
        self._status = ("",)*4
        self._suffix = ""
        self._save_failed = False
        self.notified = None
        self.busy=False
        self.installing = False
        self.check_failed = False
        self.available=False
        self.ready=False
        self.tip=False
        self.q=queue.SimpleQueue()
        self.icon=None
        self.root.protocol("WM_DELETE_WINDOW",app._close_window)
        self.root.after(200,self.pump)
        self.root.after(500,self.start_icon)
        self.counter=Counter(app)
        self.schedule=None
        # Start the automatic check as soon as the shell is visible.
        self.plan(250)
        self.render()

    def text(self, ar, en, fr, de):
        return tr(self.lang, en, ar, fr, de)

    @property
    def status(self):
        result = self.text(*self._status) + self._suffix
        if self._save_failed:
            result += self.text(' · تعذر حفظ الحالة', ' · Could not save status', ' · Échec de l’enregistrement', ' · Status konnte nicht gespeichert werden')
        return result

    def set_status(self, options, suffix=""):
        self._status = options
        self._suffix = suffix

    def start_icon(self):
        if self.closing:
            return
        import pystray
        def setup(icon):
            if self.closing:
                icon.stop()
                return
            icon.visible=True
            self.ready=True
        def click(icon,item):
            self.q.put(self.restore)
        def quit_app(icon,item):
            self.exit_requested.set()
        def check(icon,item):
            self.q.put(self.open_update)
        class Icon(pystray.Icon):
            def _on_notify(icon,wparam,lparam):
                if lparam==0x405:
                    self.q.put(self.open_update if self.available else self.restore)
                    return
                return super()._on_notify(wparam,lparam)
        self.icon=Icon("Miqat",Image.open(ASSETS/'Miqat-mark.png').convert('RGBA'),self.title,
            pystray.Menu(pystray.MenuItem(lambda item:self.text('فتح ميقات', 'Open Miqat', 'Ouvrir Miqat', 'Miqat öffnen'),click,default=True),
                         pystray.MenuItem(lambda item:self.text('التحديثات', 'Updates', 'Mises à jour', 'Updates'),check),
                         pystray.Menu.SEPARATOR,
                         pystray.MenuItem(lambda item:self.text('خروج كامل', 'Exit Miqat', 'Quitter Miqat', 'Miqat beenden'),quit_app)))
        # Both the tray loop and its setup worker must be unable to hold Python open.
        self.tray_thread = threading.Thread(target=self.icon.run, args=(setup,),
                                            name="MiqatTray", daemon=True)
        self.tray_thread.start()

    def close_window(self):
        # Closing the window hides Miqat to the tray. The tray's explicit
        # Exit command remains the full shutdown path.
        self.hide()

    def hide(self):
        if not self.ready:
            self.app._minimize_window()
            return
        self.root.withdraw()
        if not self.tip:
            self.tip=True
            self.icon.notify(self.text('ميقات يعمل بالخلفية. اضغط الأيقونة لفتحه، أو انقر باليمين للخروج.', 'Miqat is running. Click to restore or right-click to exit.', 'Miqat fonctionne en arrière-plan. Cliquez pour ouvrir ou faites un clic droit pour quitter.', 'Miqat läuft im Hintergrund. Klicken zum Öffnen, Rechtsklick zum Beenden.'),self.title)
    def restore(self):
        self.app.update_next()
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()
    def stop(self):
        self.closing = True
        self.counter.stop()
        self.plan(None)
        self.cancelled.set()
        self.ready = False
        if self.icon:
            try:
                self.icon.visible = False
            except (OSError, RuntimeError):
                pass
            try:
                self.icon.stop()
            except (OSError, RuntimeError):
                pass

    def pump(self):
        if self.closing:
            return
        if self.exit_requested.is_set():
            self.app.close()
            return
        if self.event and kernel.WaitForSingleObject(self.event,0)==0:
            self.restore()
        self.root.after(250,self.pump)
        while not self.closing and not self.q.empty():
            self.q.get_nowait()()

    @property
    def repo(self):
        return REPOSITORY

    def preferences_changed(self, old):
        self.counter.refresh()
        if self.app.committed["auto_updates"]!=old["auto_updates"]:
            self.plan(250)

    def plan(self,delay):
        if self.schedule:
            self.root.after_cancel(self.schedule)
            self.schedule=None
        if delay and self.app.committed["auto_updates"] and (self.store or self.repo):
            self.schedule=self.root.after(delay,self.periodic)

    def auto_check(self):
        if self.app.committed["auto_updates"] and not self.busy and not self.closing:
            self.run(False,True)

    def periodic(self):
        self.schedule=None
        self.plan(86400000)
        self.auto_check()

    def remember(self,**fields):
        try:
            self.app.persist_fields(**fields)
            self._save_failed = False
        except OSError:
            self._save_failed = True

    def notes(self):
        if not self.release:
            return
        w=tk.Toplevel(self.root)
        w.title(self.title+" "+self.release.tag)
        box=ScrolledText(w,width=56,height=16,wrap="word",padx=14,pady=14,
            font=("Segoe UI",11),bg=self.app.colors["panel"],fg=self.app.colors["text"])
        box.pack(fill="both",expand=True)
        box.tag_configure("body",justify="right" if self.ar else "left")
        box.insert("end",self.release.notes or self.text('لم يضف الناشر تفاصيل.', 'No release notes supplied.', 'Aucune note de version.', 'Keine Versionshinweise vorhanden.'),"body")
        box.configure(state="disabled")

    def open_update(self):
        self.restore()
        if self.available:
            self.app.update_toast_dismissed = False
            self.app.show_update_toast()
        elif not self.busy:
            self.run()

    def render(self):
        a = self.app
        self.lang = a.language.get()
        self.ar = self.lang == "ar"
        self.title = "ميقات" if self.ar else "Miqat"
        if self.icon and self.ready:
            self.icon.title = self.title
            self.icon.update_menu()
        if self.store or self.repo:
            if not a.update_button.winfo_manager():
                a.auto_box.pack(before=a.update_info,fill="x",padx=18,pady=4)
                a.update_button.pack(before=a.exit_button,fill="x",padx=18,pady=6,ipady=6)
        else:
            a.auto_box.pack_forget()
            a.update_button.pack_forget()
        lines=[self.text('الإصدار الحالي  ', 'Current version  ', 'Version actuelle  ', 'Aktuelle Version  ')+VERSION]
        if not self.store:
            lines.append(self.text('آخر إصدار معروف  ', 'Latest known version  ', 'Dernière version connue  ', 'Letzte bekannte Version  ')+a.committed.get("latest_tag","—"))
        lines.append(self.text('آخر تحقق ناجح  ', 'Last successful check  ', 'Dernière vérification réussie  ', 'Letzte erfolgreiche Prüfung  ')+a.committed.get("checked_at","—"))
        if self.status:
            lines.append(self.status)
        if self.available and self.release:
            lines.append(self.release.notes[:180])
        a.update_info.configure(text="\n".join(lines))
        for button,visible,title in [
            (a.notes_button,self.available and self.release,self.text('تفاصيل الإصدار', 'Release notes', 'Notes de version', 'Versionshinweise')),
            (a.download_button,self.available,self.text('تحديث الآن', 'Update now', 'Mettre à jour', 'Jetzt aktualisieren') if self.store else self.text('تحميل التحديث وتثبيته', 'Download and install update', 'Télécharger et installer', 'Update herunterladen und installieren'))]:
            button.configure(text=title,state="disabled" if self.busy else "normal")
            if visible:
                button.pack(before=a.exit_button,fill="x",padx=18,pady=5,ipady=5)
            else:
                button.pack_forget()
        a.update_button.configure(text=self.text('التحقق من التحديثات', 'Check for updates', 'Rechercher des mises à jour', 'Nach Updates suchen'),
            state="normal" if (self.store or self.repo) and not self.busy else "disabled")
        checked_at = a.committed.get("checked_at", "—")
        if self.busy:
            footer_text = (self.text("جارٍ التحديث…", "Updating…", "Mise à jour…", "Aktualisierung…")
                           if self.installing else self.text("جارٍ التحقق…", "Checking for updates…", "Recherche en cours…", "Suche nach Updates…"))
        elif self.available and self.store:
            footer_text = self.text("التحديث في Microsoft Store", "Update in Microsoft Store",
                                    "Mettre à jour dans Microsoft Store", "Im Microsoft Store aktualisieren")
        elif self.available:
            footer_text = self.text("تثبيت التحديث", "Install update", "Installer la mise à jour", "Update installieren")
        else:
            footer_text = self.text("التحقق من التحديثات", "Check for updates", "Rechercher des mises à jour", "Nach Updates suchen")
        enabled = (self.store or self.repo) and not self.busy
        a.footer_update_button.configure(text=footer_text, state="normal" if enabled else "disabled")
        a.footer_update_slot.paint(a.colors["selection"], a.colors["accent"])
        if self.check_failed:
            detail = self.text("تعذّر التحقق، حاول مجددًا", "Check failed. Try again.",
                               "Échec de la recherche. Réessayez.", "Prüfung fehlgeschlagen. Erneut versuchen.")
        else:
            detail = self.text(f"آخر تحقق: {checked_at}", f"Last checked: {checked_at}",
                               f"Dernière vérification : {checked_at}", f"Letzte Prüfung: {checked_at}")
        a.footer_update_checked.configure(text=detail, fg=a.colors["danger" if self.check_failed else "muted"])
        a.exit_button.configure(text=self.text('خروج كامل', 'Exit Miqat', 'Quitter Miqat', 'Miqat beenden'))
        # This button discards staged preferences and returns to Overview.
        # Its localized label and command are owned by PrayerDesk.
        if a.current_page == "settings":
            a._size_settings()
        a._render_card("updates")
        if self.available:
            a.cards["updates"][1].configure(text=self.text('التحديثات · متوفر تحديث', 'Updates · Update available', 'Mise à jour disponible', 'Update verfügbar'))

    def run(self,install=False,silent=False):
        if self.closing or self.busy or not (self.store or self.repo):
            return
        if install and not self.available:
            return
        if self.store and install:
            prompt = self.text("هل تريد التحديث عبر Microsoft Store؟", "Update Miqat through Microsoft Store?",
                               "Mettre à jour Miqat via Microsoft Store ?", "Miqat über Microsoft Store aktualisieren?")
            if not messagebox.askyesno(self.title, prompt, parent=self.root) or self.closing or self.busy or not self.available:
                return
        if self.store:
            self.installing = install
            self.check_failed = False
            self.busy=True
            self.set_status(('جارٍ الاتصال بالمتجر…', 'Connecting to Microsoft Store…', 'Connexion au Microsoft Store…', 'Verbindung mit dem Microsoft Store…'))
            self.render()
            def store_work():
                try:
                    rc=subprocess.run([str(Path(sys.executable).with_name("StoreUpdate.exe")),
                        "install" if install else "check"], timeout=1800 if install else 90).returncode
                except (OSError,subprocess.TimeoutExpired):
                    rc=3
                self.q.put(lambda:self.done(rc,silent))
            threading.Thread(target=store_work,daemon=True).start()
            return
        repo, release, token = self.repo, self.release, self.cancelled
        if install:
            if not release or release.repo != repo:
                return
            prompt=self.text('سيُعاد تشغيل ميقات بعد التحديث. احفظ تغييراتك أولًا. هل تريد التحديث الآن؟', 'Miqat will restart after the update. Save your changes first. Update now?', 'Miqat redémarrera après la mise à jour. Enregistrez vos modifications. Mettre à jour maintenant ?', 'Miqat wird nach dem Update neu gestartet. Speichere zuerst deine Änderungen. Jetzt aktualisieren?')
            if not messagebox.askyesno(self.title,prompt,parent=self.root):
                return
            if token.is_set() or self.busy or self.release!=release:
                return
        self.installing = install
        self.check_failed = False
        self.busy = True
        self.set_status(('جارٍ تنزيل التحديث…', 'Downloading update…', 'Téléchargement…', 'Update wird heruntergeladen…') if install else ('جارٍ التحقق من التحديثات…', 'Checking for updates…', 'Recherche en cours…', 'Suche nach Updates…'))
        self.render()
        def post(fn):
            self.q.put(lambda: None if token.is_set() else fn())
        def work():
            try:
                if install:
                    dest=github_updates.download(release,Path.home()/"AppData"/"Local"/"PrayerDesk"/"Updates",
                            token,lambda p: post(lambda: self.progress(p)))
                    post(lambda: self.launch_installer(dest))
                else:
                    found,tag=github_updates.check(repo, metadata=True)
                    post(lambda: self.checked(found,silent,tag))
            except HTTPError as error:
                code=error.code
                post(lambda: self.failed(install,code))
            except ValueError:
                post(lambda: self.failed(install,"invalid"))
            except Exception:
                post(lambda: self.failed(install))
        threading.Thread(target=work,name="MiqatUpdates",daemon=True).start()

    def progress(self, value):
        self.set_status(('تنزيل التحديث', 'Downloading update', 'Téléchargement', 'Download'), f"  {value}%")
        self.app.update_info.configure(text=self.status)

    def checked(self, release, silent, tag=None):
        self.remember(latest_tag=tag or (release.tag if release else VERSION),
                      checked_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        self.release = release
        self.done(10 if release else 0,silent)

    def failed(self, install, code=None):
        self.busy=False
        self.installing = False
        self.check_failed = not install
        if not install:
            self.release = None
            self.available = False
            self.app.dismiss_update_toast()
        self.set_status(('تعذّر تنزيل التحديث أو التحقق منه. لم تُثبّت أي ملفات.', 'Download or verification failed. Nothing installed.', 'Échec du téléchargement ou de la vérification. Aucune installation.', 'Download oder Prüfung fehlgeschlagen. Nichts installiert.')
                       if install else ('تعذّر الاتصال بـ GitHub. تحقق من الإنترنت وحاول لاحقاً.', 'Cannot reach GitHub. Check your internet connection and retry.', 'GitHub est inaccessible. Vérifiez votre connexion et réessayez.', 'GitHub nicht erreichbar. Internetverbindung prüfen und erneut versuchen.'))
        if not install:
            if code==404:
                self.set_status(('لم يُعثر على إصدار مستقر منشور أو تعذّر الوصول للمستودع.', 'No published stable release found or repository unavailable.', 'Aucune version stable publiée ou dépôt inaccessible.', 'Keine stabile Version veröffentlicht oder Repository nicht erreichbar.'))
            elif code=="invalid":
                self.set_status(('بيانات الإصدار أو ملف التثبيت غير مكتملة.', 'Invalid release data or missing verified installer.', 'Données de version incorrectes ou programme d’installation vérifié manquant.', 'Ungültige Versionsdaten oder geprüftes Installationsprogramm fehlt.'))
            elif code:
                self._suffix = f" (HTTP {code})"
        self.render()

    def launch_installer(self, path):
        if self.closing or self.exit_requested.is_set():
            return
        args = [str(path), "/SP-", "/SILENT", "/NORESTART", "/NORESTARTAPPLICATIONS", "/SALATIUPDATE=1"]
        try:
            subprocess.Popen(args, env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"})
        except OSError:
            self.failed(True)
            return
        self.app.close()

    def done(self,rc,silent):
        self.busy=False
        self.check_failed = rc not in (0, 10, 11, 4)
        self.installing = False
        self.available=rc==10
        if not self.available:
            self.app.dismiss_update_toast()
        elif not silent:
            self.app.update_toast_dismissed = False
        tag = " "+self.release.tag if self.release else ""
        self.set_status({0:('أنت تستخدم أحدث إصدار', 'Up to date', 'À jour', 'Auf dem neuesten Stand'),
                     10:('يتوفر تحديث جديد', 'Miqat update available', 'Mise à jour de Miqat disponible', 'Miqat-Update verfügbar'),
                     11:('اكتمل التحديث، أعد فتح التطبيق', 'Update complete. Reopen Miqat.', 'Mise à jour terminée. Rouvrez Miqat.', 'Update abgeschlossen. Miqat erneut öffnen.'),
                     4:('لم يكتمل التحديث', 'Update cancelled or incomplete', 'Mise à jour annulée ou incomplète', 'Update abgebrochen oder unvollständig')}.get(
                        rc,('تعذّر الاتصال بالمتجر. حاول لاحقًا.', 'Store unavailable. Try again later.', 'Boutique indisponible. Réessayez plus tard.', 'Store nicht verfügbar. Später erneut versuchen.')), tag if rc == 10 else "")
        self.render()
        if self.store and rc in (0,10):
            self.remember(checked_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
            self.render()
        if not self.available:
            return
        if not silent:
            self.app.show_update_toast()
        identity=self.repo+"@"+tag.strip().lstrip("v")
        seen=self.notified==identity or (not self.store and self.app.committed.get("notified_release")==identity)
        if seen and (silent or not self.store):
            return
        self.notified=identity
        if self.ready and not seen:
            try:
                self.icon.notify(self.status+" · "+VERSION+" →"+tag if tag else self.status,self.title)
                if not self.store:
                    self.remember(notified_release=identity)
            except (RuntimeError,OSError):
                pass
