"""Exercise the previous stable installer and candidate only on hosted Windows CI."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import threading
import time
import winreg

import github_updates as updates
from release_config import REPOSITORY, VERSION


def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def installed_version():
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                        r"Software\Microsoft\Windows\CurrentVersion\Uninstall\Miqat.Local_is1") as key:
        return winreg.QueryValueEx(key, "DisplayVersion")[0]


def verify():
    require(os.getenv("GITHUB_ACTIONS") == "true" and os.getenv("RUNNER_ENVIRONMENT") == "github-hosted"
            and os.getenv("RUNNER_OS") == "Windows", "Disposable Windows runner required")
    require(REPOSITORY == os.environ["GITHUB_REPOSITORY"] == "MakaVeli2202/Miqat"
            and os.environ["RELEASE_TAG"] == "v" + VERSION, "Unexpected target")
    root = Path(os.environ["LOCALAPPDATA"])
    settings = root / "PrayerDesk/settings.json"
    app = root / "Programs/Miqat/Miqat.exe"
    require(not app.exists() and not settings.exists(), "Clean profile required")
    with updates._get(f"https://api.github.com/repos/{REPOSITORY}/releases/latest",
                      "application/vnd.github+json") as response:
        previous = updates.parse_release(REPOSITORY, json.load(response), "0.0.0")
    require(previous and updates.version(previous.tag) < updates.version(VERSION), "Expected older stable")
    old = updates.download(previous, Path(os.environ["RUNNER_TEMP"]), threading.Event(), lambda _: None)
    flags = ["/SP-", "/VERYSILENT", "/NORESTART", "/NORESTARTAPPLICATIONS", "/SUPPRESSMSGBOXES"]
    subprocess.run([old, *flags], check=True, timeout=120)
    require(app.exists() and installed_version() == previous.tag.lstrip("v"), "Baseline failed")
    settings.parent.mkdir(exist_ok=True)
    fixture = dict(language="de", theme="light", enabled=False, iq_enabled=False, prayer_sound=False,
                   windows_toasts=False, adhkar_enabled=False, adhkar_sound=False, counter=False,
                   auto_updates=True, prayer_notification_seconds=45)
    settings.write_text(json.dumps(fixture), encoding="utf8")
    subprocess.run(["dist/Miqat-Setup.exe", *flags, "/SALATIUPDATE=1"], check=True, timeout=120)
    require(installed_version() == VERSION, "Wrong installed version")
    require(hashlib.sha256(app.read_bytes()).digest() == hashlib.sha256(Path("dist/Miqat.exe").read_bytes()).digest(),
            "Installed executable mismatch")
    time.sleep(12)
    subprocess.run(["pwsh", "-NoProfile", "-Command",
                    "if (!(Get-Process Miqat -ErrorAction SilentlyContinue | Where-Object MainWindowHandle -ne 0)) {exit 1}"],
                   check=True, timeout=20)
    saved = json.loads(settings.read_text(encoding="utf8"))
    require(all(saved.get(k) == v for k, v in fixture.items()), "Preferences changed during upgrade")
    print(f"Verified {previous.tag} -> v{VERSION}, installed bytes, window and settings")


if __name__ == "__main__":
    verify()
