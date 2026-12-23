"""Stable public GitHub releases for the standalone Windows build."""
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
from urllib.parse import urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, Request

from release_config import VERSION

MAX_SIZE = 192 * 1024 * 1024
ASSET = "Miqat-Setup.exe"


def repository(value):
    value = value.strip().removeprefix("https://github.com/").rstrip("/").removesuffix(".git")
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9-]{0,38}/[a-zA-Z0-9_.-]{1,100}", value):
        raise ValueError("Expected owner/repo")
    if value.split("/")[1] in (".", ".."):
        raise ValueError("Invalid repository name")
    return value


def version(tag):
    if not re.fullmatch(r"v?(0|[1-9][0-9]{0,4})(\.(0|[1-9][0-9]{0,4})){2}", tag):
        raise ValueError("Expected vMajor.Minor.Patch")
    parts = tuple(int(x) for x in tag.lstrip("v").split("."))
    if max(parts) > 65535:
        raise ValueError("Version out of range")
    return parts


@dataclass(frozen=True)
class Release:
    repo: str
    tag: str
    size: int
    digest: str
    notes: str = ""

    @property
    def url(self):
        return f"https://github.com/{self.repo}/releases/download/{self.tag}/{ASSET}"


def parse_release(repo, data, current=VERSION):
    repo = repository(repo)
    if not isinstance(data, dict):
        raise ValueError("Bad response")
    if data.get("draft") or data.get("prerelease"):
        return None
    tag = data.get("tag_name")
    if not isinstance(tag, str):
        raise ValueError("Missing tag")
    if version(tag) <= version(current):
        return None
    assets = [a for a in data.get("assets", []) if isinstance(a, dict) and a.get("name") == ASSET]
    if len(assets) != 1 or assets[0].get("state") != "uploaded":
        raise ValueError("Release not ready")
    item = assets[0]
    size = item.get("size")
    digest = item.get("digest")
    if type(size) is not int or not 0 < size <= MAX_SIZE:
        raise ValueError("Bad installer size")
    if not isinstance(digest, str) or not re.fullmatch("sha256:[0-9a-f]{64}", digest):
        raise ValueError("Missing SHA-256")
    release = Release(repo, tag, size, digest[7:], str(data.get("body") or "")[:65536])
    if str(item.get("browser_download_url")).casefold() != release.url.casefold():
        raise ValueError("Unexpected release URL")
    return release


class GitHubRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        url = urlsplit(newurl)
        if url.scheme != "https" or url.netloc.lower() not in {
            "github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"
        }:
            raise ValueError("Unexpected redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _get(url, accept):
    req = Request(url, headers={"User-Agent": "Miqat-Windows/" + VERSION, "Accept": accept})
    return build_opener(GitHubRedirect).open(req, timeout=18)


def check(repo, *, metadata=False):
    repo = repository(repo)
    with _get(f"https://api.github.com/repos/{repo}/releases/latest", "application/vnd.github+json") as data:
        raw = data.read(2_000_001)
    if len(raw) > 2_000_000:
        raise ValueError("Response too large")
    data = json.loads(raw)
    release = parse_release(repo, data)
    if not metadata:
        return release
    if data.get("draft") or data.get("prerelease"):
        raise ValueError("No stable release")
    return release, data["tag_name"]


def download(release, directory, cancelled, progress):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    dest = directory / f"Miqat-Setup-{release.tag}.exe"
    digest = hashlib.sha256()
    size = 0
    last = -1
    with tempfile.NamedTemporaryFile(dir=directory, suffix=".part", delete=False) as out:
        temp = Path(out.name)
        try:
            with _get(release.url, "application/octet-stream") as data:
                while not cancelled.is_set():
                    chunk = data.read(256 * 1024)
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > release.size:
                        raise ValueError("Excess data")
                    out.write(chunk)
                    digest.update(chunk)
                    percent = (100 * size) // release.size
                    if percent != last:
                        progress(percent)
                        last = percent
            if cancelled.is_set():
                raise InterruptedError()
            if size != release.size or digest.hexdigest() != release.digest:
                raise ValueError("Installer integrity check failed")
            out.close()
            os.replace(temp, dest)
            return dest
        finally:
            out.close()
            temp.unlink(missing_ok=True)
