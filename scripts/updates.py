"""New versions of the app, from its public releases on GitHub.

Stable gets finished versions. Beta also gets the ones marked "pre-release" there. A download is only ever used when its size and its
SHA-256 are the ones GitHub states for that file, and it is checked again right before it is started. Nothing about you is sent.
The copy from the Microsoft Store never looks: the Store updates it.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

from core import CONFIG, DATA, ROOT, STORE, VERSION, load_config, load_json, save_json

REPO = "SpicyFalcon619/otium"
TEST = os.environ.get("OTIUM_FEED")                       # tests bring their own feed
FEED = TEST or f"https://api.github.com/repos/{REPO}/releases?per_page=20"
HOSTS = ("github.com", "githubusercontent.com")
DIR = DATA / "cache" / "update"
STUCK = DIR / "problem.txt"                               # why the last installer gave up, in its own words
EVERY = 4 * 3600
LOCK = threading.Lock()
STATE = {"state": "idle", "version": "", "notes": "", "done": 0, "size": 0, "problem": "", "at": 0.0}


def order(v):
    """3.1.0-beta.2 comes after 3.1.0-beta.1 and before 3.1.0, as semver.org has it. None for anything that is not a version."""
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?(?:\+.*)?", (v or "").strip())
    if not m:
        return None
    pre = tuple((0, int(p), "") if p.isdigit() else (1, 0, p) for p in m[4].split(".")) if m[4] else ()
    return int(m[1]), int(m[2]), int(m[3]), not pre, pre


def prefs():
    p = load_config().get("updates") or {}
    return {"auto": p.get("auto", True) is not False, "channel": "beta" if p.get("channel") == "beta" else "stable"}


def pick(releases, channel, now=VERSION):
    """The newest release this channel may have that is newer than what is installed: (version, notes, asset), or None."""
    best = None
    for r in releases or []:
        v = order(r.get("tag_name"))
        if not v or r.get("draft") or (channel != "beta" and (r.get("prerelease") or not v[3])) or v <= order(now):
            continue
        file = next((a for a in r.get("assets") or [] if re.fullmatch(r"Otium-Setup-[\w.-]+\.exe", a.get("name") or "")), None)
        if file and (best is None or v > best[0]):
            best = v, r["tag_name"].lstrip("v"), r.get("body") or "", file
    return best and best[1:]


def _trusted(url):
    u = urlsplit(url or "")
    if TEST:
        return u.hostname == "127.0.0.1"
    return u.scheme == "https" and any(u.hostname == h or (u.hostname or "").endswith("." + h) for h in HOSTS)


class _Stay(urllib.request.HTTPRedirectHandler):
    """GitHub hands downloads over to its own file servers. Anywhere else is refused."""

    def redirect_request(self, req, fp, code, msg, headers, url):
        if not _trusted(url):
            raise ValueError("the download was sent to an unknown place")
        return super().redirect_request(req, fp, code, msg, headers, url)


def _open(url, timeout=30):
    if not _trusted(url):
        raise ValueError("the download is not on GitHub")
    return urllib.request.build_opener(_Stay).open(urllib.request.Request(url, headers={"User-Agent": "Otium", "Accept": "application/vnd.github+json" if "api.github.com" in url else "*/*"}), timeout=timeout)


def _sum(path: Path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        while part := f.read(1 << 20):
            h.update(part)
    return h.hexdigest()


def _kept():
    """A finished download that is still newer than this version, and still the file it was."""
    d = load_json(DIR / "ready.json", {}) or {}
    p = DIR / (d.get("file") or "-")
    if not d or not p.is_file() or order(d["version"]) <= order(VERSION) or (prefs()["channel"] == "stable" and not order(d["version"])[3]):
        return None
    return {**d, "path": p}


def _sweep():
    """The installer of the version that is running now, or of an older one, has done its work."""
    d = load_json(DIR / "ready.json", {}) or {}
    if d.get("version") and order(d["version"]) and order(d["version"]) <= order(VERSION):
        for f in (DIR / Path(d.get("file") or "-").name, DIR / "ready.json", STUCK):
            f.unlink(missing_ok=True)


def check(get=False):
    """Look for a newer version and, if wanted, bring it here. Runs once at a time."""
    if STORE:
        return
    if not LOCK.acquire(blocking=False):
        return
    try:
        STATE.update(state="checking", problem="")
        try:
            with _open(FEED) as r:
                found = pick(json.loads(r.read()), prefs()["channel"], VERSION)
        except urllib.error.HTTPError as e:
            if e.code != 404:                             # 404: there is no public release yet
                raise
            found = None
        STATE["at"] = time.time()
        if not found:
            _sweep()
            STATE.update(state="none", version="", notes="", done=0, size=0)
            return
        version, notes, file = found
        STATE.update(version=version, notes=notes, size=file.get("size") or 0, done=0)
        old = _kept()
        if old and old["version"] == version:
            STATE.update(state="ready", done=STATE["size"])
            return
        if not get:
            STATE["state"] = "found"
            return
        _fetch(version, notes, file)
        STATE["state"] = "ready"
    except (OSError, ValueError, KeyError, TypeError) as e:
        STATE.update(state="failed", at=0.0, problem=str(e) if isinstance(e, ValueError) and "JSON" not in type(e).__name__ else "GitHub could not be reached. It will be tried again later.")
    finally:
        LOCK.release()


def _fetch(version, notes, file):
    want = re.fullmatch(r"sha256:([0-9a-f]{64})", file.get("digest") or "")
    if not want:
        raise ValueError("the release has no checksum, so it was not downloaded")
    DIR.mkdir(parents=True, exist_ok=True)
    for f in DIR.iterdir():                               # only ever our own earlier downloads
        if f.name.startswith("Otium-Setup-") or f.name in ("ready.json", STUCK.name):
            f.unlink(missing_ok=True)
    part, h = DIR / (file["name"] + ".part"), hashlib.sha256()
    STATE["state"] = "downloading"
    with _open(file["browser_download_url"], timeout=60) as r, part.open("wb") as out:
        while data := r.read(1 << 17):
            out.write(data)
            h.update(data)
            STATE["done"] += len(data)
            if STATE["done"] > (file.get("size") or 0):
                break
    if STATE["done"] != file.get("size") or h.hexdigest() != want[1]:
        part.unlink(missing_ok=True)
        raise ValueError("the download did not arrive whole, so it was thrown away")
    part.replace(DIR / file["name"])
    save_json(DIR / "ready.json", {"version": version, "notes": notes, "file": file["name"], "sha256": want[1]})


def news(version=VERSION):
    """What changed in this version, from the changelog that comes with it."""
    path = ROOT / "CHANGELOG.md"
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    whole = version.split("-")[0]                       # a beta has the part of the version it leads to
    m = next((m for v in (version, whole) if (m := re.search(rf"^## \[?{re.escape(v)}(?![\w.-])\]?[^\n]*\n(.*?)(?=^## |\Z)", text, re.S | re.M))), None)
    return [re.sub(r"\*\*|`|\[([^\]]+)\]\([^)]+\)", lambda x: x[1] or "", line).strip() for line in (m[1] if m else "").strip().splitlines() if line.strip()]


def page(q=None):
    p, old = prefs(), None if STORE else _kept()
    out = {**{k: v for k, v in STATE.items() if k != "at"}, **p, "now": VERSION, "notes": STATE["notes"][:4000]}
    if old and STATE["state"] in ("idle", "none", "failed"):
        out.update(state="ready", version=old["version"], notes=old["notes"][:4000])
    if out["state"] == "ready" and STUCK.is_file():
        out["stuck"] = STUCK.read_text(encoding="utf-8", errors="replace").strip()[:300] or "Windows gave no reason"
    cfg = load_config()
    seen = (cfg.get("updates") or {}).get("seen")
    if seen and seen != VERSION and order(VERSION) > (order(seen) or order(VERSION)):
        out["fresh"] = True                               # the first start after an update
    out["news"] = news()
    return out


def act(b, config):
    """check: look now. get: look and download. set: channel or automatic. seen: the news was shown. take: the installer, checked again."""
    op = b.get("op")
    if STORE and op not in ("seen", "auto"):
        return {"error": "The Microsoft Store updates this copy."}
    if op == "take":
        old = _kept()
        if not old or _sum(old["path"]) != old["sha256"]:
            if old:
                old["path"].unlink(missing_ok=True)
                (DIR / "ready.json").unlink(missing_ok=True)
            STATE.update(state="idle", at=0.0)            # so the next look brings it again
            return {"error": "The download is no longer whole. It will be fetched again."}
        STUCK.unlink(missing_ok=True)
        return {"ok": True, "url": str(old["path"])}
    if op == "set":
        def put(cfg):
            p = cfg.setdefault("updates", {})
            if b.get("on") is not None:
                p["auto"] = bool(b["on"])
            if b.get("value") in ("stable", "beta"):
                p["channel"] = b["value"]
        config(put)
        if b.get("value") in ("stable", "beta"):
            threading.Thread(target=check, kwargs={"get": prefs()["auto"]}, daemon=True).start()
        return {"ok": True}
    if op == "seen":
        if (load_config().get("updates") or {}).get("seen") == VERSION:
            return {"ok": True}
        config(lambda cfg: cfg.setdefault("updates", {}).update(seen=VERSION))
        return {"ok": True}
    if op == "auto" and not (load_config().get("updates") or {}).get("seen"):
        config(lambda cfg: cfg.setdefault("updates", {}).update(seen=VERSION))      # the first version here: what the next one is compared with
    if op == "auto" and (STORE or not prefs()["auto"] or time.time() - STATE["at"] < EVERY):
        return {"ok": True}
    if op in ("check", "get", "auto"):
        STATE["state"] = "checking" if STATE["state"] not in ("downloading",) else STATE["state"]
        threading.Thread(target=check, kwargs={"get": op == "get" or prefs()["auto"]}, daemon=True).start()
        return {"ok": True}
    return {"error": "unknown"}
