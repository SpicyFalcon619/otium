"""Covers and backdrops: kept on disk after the first look, asked for in the size they are shown, over connections that stay open.

On a slow line this is most of what you wait for. A cover in full size is 200 to 600 KB, the one a shelf needs is 20 to 80 KB.
"""
from __future__ import annotations

import hashlib
import http.client
import json
import re
import ssl
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from core import DATA, agent

DIR = DATA / "cache" / "img"
HOSTS = ("steamstatic.com", "store-images.s-microsoft.com", "scdn.co", "spotifycdn.com", "simkl.in", "anilist.co", "myanimelist.net", "image.tmdb.org", "wikimedia.org", "wikipedia.org", "akamaihd.net", "steampowered.com",
         "covers.openlibrary.org", "archive.org", "dzcdn.net", "mzstatic.com", "epicgames.com", "ytimg.com", "tvmaze.com", "kitsu.app", "kitsu.io", "crunchyroll.com", "gog-statics.com", "mangadex.org", "igdb.com")
AGENT = "Mozilla/5.0 (Otium/3.5)"
PLAIN = AGENT[13:-1] + " (desktop app)"           # MangaDex asks whatever is not a browser not to begin like one, and shows it a bot test otherwise
ONE = {h: threading.Semaphore(2) for h in ("upload.wikimedia.org", "thumb.wikimedia.org")}     # these turn away whoever fetches many pictures at once
LOCKS: dict = {}
IDLE: dict = {}                       # host -> connections that are open and free
MOVED: dict = {}                      # a host that always sends you to another one: go there at once
POOL = threading.Lock()
SECURE = ssl.create_default_context()
FRONT = {"at": 0.0}                   # when somebody last waited for a picture
SMALLER = [(re.compile(a), b) for a, b in (
    (r"(anilistcdn/.*?/cover)/large/", r"\1/medium/"), (r"(dzcdn\.net/.*)/(?:1000x1000|500x500)-", r"\1/264x264-"), (r"(i\.scdn\.co/image/ab67616d0000)b273", r"\g<1>1e02"),
    (r"(covers\.openlibrary\.org/.*)-L\.jpg", r"\1-M.jpg"), (r"(myanimelist\.net/images/(?:anime|manga)/\d+/\d+)l\.(jpg|webp)", r"\1.\2"), (r"(static\.tvmaze\.com/uploads/images)/original_untouched/", r"\1/medium_portrait/"))]


def allowed(url):
    host = urlsplit(url or "").netloc
    return (url or "").startswith("https://") and any(host == h or host.endswith("." + h) for h in HOSTS)


def path(url) -> Path:
    return DIR / (hashlib.sha1(url.encode()).hexdigest() + ".img")


def small(url, wide=False):
    """The same picture in the size a shelf shows. One that is already on disk is used as it is."""
    if not url or path(url).exists():
        return url
    if "image.tmdb.org" in url:
        return re.sub(r"/t/p/(?:original|w1280|w780|w500)/", "/t/p/w500/" if wide else "/t/p/w342/", url)
    if "mzstatic.com" in url:
        return re.sub(r"/(\d+)x(\d+)(bb)", lambda m: f"/300x{round(300 * int(m[2]) / int(m[1]))}{m[3]}" if int(m[1]) > 300 else m[0], url)
    for a, b in SMALLER:
        got = a.sub(b, url)
        if got != url:
            return got
    return url


FRESH = 12                            # seconds a free connection is trusted; after that the other side may be gone without a word
SILENT = 7                            # seconds to wait for the first word of an answer before asking again


def _free(host):
    with POOL:
        lines = IDLE.get(host) or []
        while lines:
            line, since = lines.pop()
            if time.monotonic() - since < FRESH:
                return line
            line.close()
    return None


def _ask(host, target):
    """One request over a free connection, or a new one. A line that stays silent is dropped and the question asked again."""
    tries = 0
    while True:
        line = _free(host)
        old = line is not None
        line = line or http.client.HTTPSConnection(host, timeout=SILENT, context=SECURE)
        try:
            line.request("GET", target, headers={"User-Agent": PLAIN if host.endswith("mangadex.org") else agent(host, AGENT), "Accept": "image/*"})
            sock = line.sock
            r = line.getresponse()
            sock.settimeout(25)
            data = r.read()
            if not r.will_close:                # otherwise the socket is gone by now, and that is fine
                sock.settimeout(SILENT)
        except (OSError, http.client.HTTPException):
            line.close()
            tries += not old
            if tries < 2:
                continue
            raise
        if r.will_close:
            line.close()
        else:
            with POOL:
                free = IDLE.setdefault(host, [])
                if len(free) < 6:
                    free.append((line, time.monotonic()))
                    line = None
            if line:
                line.close()
        return r, data


class Missing(ValueError):
    """The site has no such picture. Asking again tomorrow would give the same answer."""


STEAM = re.compile(r"steamstatic\.com/steam/apps/(\d+)/")


NOTHING: dict = {}                    # Deezer's own "no cover" picture, by size
EMPTY = "d41d8cd98f00b204e9800998ecf8427e"               # where Deezer sends everybody who asks for a cover it does not have
# The forms of that picture seen so far, by length: what earlier versions kept is known by these
KNOWN = {2858: "a79624f4e2d095240d7f1d0d621cbf57", 6602: "c435ceb5d9a2c8f7e02f0ec947a020f3",
         17986: "f75ba0ba49d9cd2604be97e7b6964817", 3836: "7fbac1efc8ad44d5ec6fa1e3e989bc50",
         10154: "49f43c59b4b479c3a477dc7a1fec2bc9", 32906: "7b6c4073e2b00ce7606c3c217f70e46d"}


def _pixels(data):
    """How many pixels a JPEG has, read from its header."""
    n = 2
    while n + 9 < len(data) and data[n] == 0xFF:
        if 0xC0 <= data[n + 1] <= 0xCF and data[n + 1] not in (0xC4, 0xC8, 0xCC):
            return int.from_bytes(data[n + 5:n + 7], "big") * int.from_bytes(data[n + 7:n + 9], "big")
        n += 2 + int.from_bytes(data[n + 2:n + 4], "big")
    return 0


def flat(data):
    """One plain colour. Steam sends that for games whose cover has moved, and calls it a success. Even a very dark real cover has several times the bytes."""
    return len(data) < 12000 and data[:2] == b"\xff\xd8" and (size := _pixels(data)) > 30000 and len(data) / size < 0.02


def _stand_in(url, data):
    """The grey note Deezer sends for songs without a cover."""
    m = re.match(r"(https://[^/]*dzcdn\.net/images/\w+/)\w+(/.+)", url)
    if not m or len(data) > 50000:
        return False
    if m[2] not in NOTHING:
        try:
            NOTHING[m[2]] = _download(m[1] + EMPTY + m[2])[0]          # the cover of nothing
        except (OSError, ValueError, http.client.HTTPException):
            return False
    return data == NOTHING[m[2]]


def _real(url):
    data, kind = _download(url)
    if flat(data) or _stand_in(url, data):
        raise Missing("an empty picture")
    return data, kind


def sweep():
    """Empty pictures that earlier versions kept, thrown out once. The window reads the files itself, so they must not be there."""
    done = DIR / "swept-2"                # 2: the large notes too
    if done.exists() or not DIR.exists():
        return
    sizes = {p: p.stat().st_size for p in DIR.glob("*.img")}
    if sizes:
        for size in ("264x264", "500x500", "1000x1000"):
            _stand_in(f"https://cdn-images.dzcdn.net/images/cover/x/{size}-000000-80-0-0.jpg", b"")
    notes = {len(d) for d in NOTHING.values()} | set(KNOWN)
    for p, size in sizes.items():
        if size < 12000 or size in notes:
            data = p.read_bytes()
            if flat(data) or data in NOTHING.values() or hashlib.md5(data, usedforsecurity=False).hexdigest() == KNOWN.get(size):
                p.unlink(missing_ok=True)
    done.touch()


def _elsewhere(url):
    """Newer Steam games keep their pictures at an address only Steam knows, so ask it."""
    m = STEAM.search(url)
    if not m:
        return None
    r, data = _ask("store.steampowered.com", f"/api/appdetails?appids={m[1]}&filters=basic")
    try:
        found = ((json.loads(data).get(m[1]) or {}).get("data") or {}).get("header_image") if r.status == 200 else None
    except (ValueError, AttributeError):
        return None
    return found if allowed(found) else None


def _download(url):
    if urllib.request.getproxies().get("https"):          # behind a company proxy only the standard way knows the road
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": agent(urlsplit(url).netloc, AGENT)}), timeout=40) as r:
            return r.read(), r.headers.get("Content-Type", "")
    for n in range(1, 7):
        u = urlsplit(url)
        host = MOVED.get(u.netloc, u.netloc)
        with ONE.get(host) or nullcontext():
            r, data = _ask(host, u.path + (f"?{u.query}" if u.query else ""))
            if r.status == 429:                       # "too many": wait as long as it says, longer each time, and keep the place in the line meanwhile
                wait = r.headers.get("Retry-After") or ""
                time.sleep((min(float(wait) * n, 15) if wait.isdigit() else min(2 * n, 8)) + 0.3)
                continue
        if r.status in (301, 302, 303, 307, 308):
            to = urljoin(url, r.headers.get("Location") or "")
            if EMPTY in to and EMPTY not in url:
                raise Missing("Deezer has no cover for it")
            if not allowed(to):
                raise ValueError("sent to an unknown place")
            t = urlsplit(to)
            if r.status == 301 and t.path == u.path and t.netloc != host:
                MOVED[u.netloc] = t.netloc
            url = to
            continue
        if r.status in (404, 410):
            raise Missing(f"HTTP {r.status}")
        if r.status != 200:
            raise ValueError(f"HTTP {r.status}")
        return data, r.headers.get("Content-Type", "")
    raise ValueError("sent around in circles")


def missing(url):
    """It was asked for lately, in one of its sizes, and the site has none."""
    return any(path(u).with_suffix(".none").exists() for u in {url, small(url), small(url, wide=True)} if u)


def fetch(url, front=True):
    """(bytes, content type), from disk when it is there, otherwise from the web and then kept."""
    if front:
        FRONT["at"] = time.monotonic()
    p = path(url)
    meta = p.with_suffix(".type")
    with LOCKS.setdefault(url, threading.Lock()):
        if p.exists():
            return p.read_bytes(), meta.read_text() if meta.exists() else "image/jpeg"
        none = p.with_suffix(".none")
        if none.exists() and time.time() - none.stat().st_mtime < 7 * 86400:
            raise Missing("no such picture")
        try:
            data, kind = _real(url)
        except Missing:
            other = _elsewhere(url)
            if not other:
                DIR.mkdir(parents=True, exist_ok=True)
                none.touch()
                raise
            data, kind = _real(other)
        kind = kind.split(";")[0] or "image/jpeg"
        if not kind.startswith("image/"):
            raise ValueError("not an image")
        DIR.mkdir(parents=True, exist_ok=True)
        part = p.with_suffix(f".{threading.get_ident()}.part")
        part.write_bytes(data)
        meta.write_text(kind)
        part.replace(p)                                   # whole or not at all: a broken line never leaves half a picture
    LOCKS.pop(url, None)
    if front:
        FRONT["at"] = time.monotonic()
    return data, kind


def prewarm(items):
    """Covers of your library that are not on disk yet, three at a time, and only while nobody is waiting for a picture."""
    todo = sorted({u for u in (small(i.get("poster")) for i in items) if allowed(u) and not path(u).exists() and not path(u).with_suffix(".none").exists()})

    def one(u):
        while time.monotonic() - FRONT["at"] < 2:
            time.sleep(0.5)
        try:
            fetch(u, front=False)
        except (OSError, ValueError, http.client.HTTPException):
            pass
    if todo:
        with ThreadPoolExecutor(max_workers=3) as pool:
            list(pool.map(one, todo))
