"""Build a versioned Windows release from an isolated source tree."""
import argparse
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

import github_updates
from release_config import VERSION, REPOSITORY

ROOT = Path(__file__).resolve().parent
SOURCES = ("*.py", "settings.schema.json", "*.spec", "*.iss", "*.txt", "*.md", "*.bat", "*.ps1", "*.ico",
           "Miqat-brand-mark.png", "Miqat-mark.png", "Miqat-notification-bg.png",
           "Miqat-preferences-bg.png", "Miqat-preferences-bg-v2.png", "Miqat-sidebar-bg.png",
           "Miqat-ui-icons.png", "hero_asr.png", "hero_dhuhr.png",
           "hero_fajr.png", "hero_isha.png", "hero_maghrib.png", "prayer_background.png",
           "prayer_hero.png",
           "*.ttf", "places.zip", "LICENSE", ".gitignore", ".github/workflows/*.yml",
           "build/notices/*", "build/store/*.xml", "build/store/*.cs", "build/store/Assets/*.png",
           "adhan_audio/*.wav")


def files(base):
    return sorted({p.relative_to(base) for pattern in SOURCES for p in base.glob(pattern) if p.is_file()})


def stamp(tree, tag, repo):
    github_updates.version(tag)
    if not tag.startswith("v"):
        raise ValueError("Use a release tag like v1.4.0")
    number = tag[1:]
    if repo:
        repo = github_updates.repository(repo)
    if tag == "v"+VERSION and repo == REPOSITORY:
        return
    (tree / "release_config.py").write_text(
        f'"""Build version and public GitHub repository."""\nVERSION = "{number}"\nREPOSITORY = "{repo}"\n',
        encoding="utf-8")
    for name in ("setup.iss", "build/store/AppxManifest.xml", "Readme-AR.txt", "START-AR.txt"):
        path = tree / name
        content = path.read_text(encoding="utf-8-sig")
        if name == "setup.iss":
            content = re.sub(r"(?m)^AppVersion=.*$", "AppVersion="+number, content)
            content = re.sub(r"(?m)^VersionInfoVersion=.*$", "VersionInfoVersion="+number+".0", content)
        elif name.endswith(".xml"):
            content = re.sub(r'(<Identity [^>]*?Version=")[^"]+', lambda m: m[1]+number+".0", content)
        else:
            content = content.replace(VERSION,number)
        path.write_text(content, encoding="utf-8-sig")


def build(tag, repo, iscc):
    dest = ROOT/"dist"
    dest.mkdir(exist_ok=True)
    compiler = shutil.which(iscc)
    if not compiler:
        raise FileNotFoundError("Provide --iscc with the path to Inno Setup ISCC.exe")
    with tempfile.TemporaryDirectory(prefix="SalatiBuild-") as tmp:
        work = Path(tmp)
        paths = files(ROOT)
        for file in paths:
            (work/file).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT/file, work/file)
        stamp(work, tag, repo)
        for args in ([sys.executable, "-m", "unittest", "discover", "-v"],
                     [sys.executable, "-m", "PyInstaller", "--noconfirm", "--workpath", "build/standalone", "PrayerDesk.spec"],
                     [str(Path(compiler).resolve()), "/Q", "setup.iss"]):
            subprocess.run(args, cwd=work, check=True)
        exe = work/"dist/Miqat-Setup.exe"
        with zipfile.ZipFile(dest/"Miqat-Source.zip","w",zipfile.ZIP_DEFLATED) as source, \
             zipfile.ZipFile(dest/"Miqat-Windows.zip","w",zipfile.ZIP_DEFLATED) as full:
            for file in paths:
                source.write(work/file, file.as_posix())
                full.write(work/file, "Source/"+file.as_posix())
                if file.as_posix().startswith("build/notices/"):
                    full.write(work/file, "notices/"+file.name)
            full.write(exe,exe.name,zipfile.ZIP_STORED)
            full.write(work/"Readme-AR.txt","Readme-AR.txt")
        for name in ("Miqat-Source.zip","Miqat-Windows.zip"):
            with zipfile.ZipFile(dest/name) as z:
                if z.testzip():
                    raise RuntimeError("Failed ZIP verification")
        shutil.copyfile(exe, dest/exe.name)
        # Keep the local standalone executable aligned with the tested installer.
        shutil.copyfile(work/"dist/Miqat.exe", dest/"Miqat.exe")
        print("Release ready:", tag, repo, dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--tag", default="v"+VERSION)
    parser.add_argument("--repo", default=REPOSITORY)
    parser.add_argument("--iscc", default="ISCC.exe")
    args = parser.parse_args()
    build(args.tag, args.repo, args.iscc)
