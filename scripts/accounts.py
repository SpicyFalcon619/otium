"""Your accounts: what is connected and how to connect the rest, and where a change you make here is sent.

Three rules. Nothing is ever deleted on a site. A site only receives changes after you switched that on for it. No password is
ever asked for: you sign in on the site itself, or give a public name, or hand over the file the site lets you download.
"""
from __future__ import annotations

import base64
import csv
import hashlib
import json
import os
import re
import secrets
import shutil
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime

import connectors as C
import crosssync
from core import CONFIG, DATA, EXPORTS, SOURCES, STORE, SYNC_LOG, build_library, load_config, load_json, now_iso, save_config, save_json

SENT = DATA / "sent.json"
BUSY: dict = {}                       # service -> what is happening now
CODES: dict = {}                      # a sign-in that is waiting for you: service -> {code, url, at, ...}
LOCK = threading.RLock()

# Ids of this app on the two sites that need one for signing in. They are public by design, like Simkl's. Empty: signing in is not offered.
APP_IDS = {"anilist": "61254", "mal": ""}
STORE_IDS = {"anilist": "61393", "mal": ""}    # the Store's copy listens on a port of its own (8766), which AniList wants registered separately
# MyAnimeList gives an app a secret that must not be inside a program people install. A small service of ours keeps it (see service/). Empty: signing in is not offered, only the files.
DOOR = os.environ.get("OTIUM_DOOR", "https://otium-library.vercel.app").rstrip("/")
WAIT = 900                                     # how long a sign-in or a download is waited for, in seconds

FIRST = [("simkl", "Films, TV and anime"), ("anilist", "Anime and manga"), ("mal", "Anime and manga"), ("imdb", "Films and TV"), ("letterboxd", "Films"), ("steam", "Games"), ("epic", "Games"), ("spotify", "Music"), ("duolingo", "Languages"), ("tmdb", "Extra")]
NAME = {"simkl": "Simkl", "anilist": "AniList", "mal": "MyAnimeList", "imdb": "IMDb", "letterboxd": "Letterboxd", "steam": "Steam", "epic": "Epic Games", "spotify": "Spotify", "duolingo": "Duolingo", "tmdb": "TMDB"}
SRCS = {"steam": ("steam", "steam_local", "steam_wishlist"), "spotify": ("spotify", "spotify_top")}
FIELD = {"anilist": ("anilist", "username"), "mal": ("myanimelist", "username"), "spotify": ("spotify", "user_id"), "duolingo": ("duolingo", "username"), "tmdb": ("tmdb", "api_key")}
GIVES = {"simkl": "Your films, series and anime, with ratings and episodes. The best one to start with: it can also receive what you add here.",
         "anilist": "Your anime and manga lists with scores and progress.", "mal": "Your anime and manga lists with scores and progress.",
         "imdb": "Your ratings and your watchlist.", "letterboxd": "Every film you logged, with ratings, dates, likes and your watchlist.",
         "steam": "Your games, the hours in them and your wishlist, read from Steam on this PC.", "epic": "Your Epic games, read from the Epic launcher on this PC.",
         "spotify": "The public playlists on your profile, with covers.", "duolingo": "Your courses and XP.", "tmdb": "Optional. More films and series to find, where to stream them, and trailers."}
STEPS = {"imdb": [("Open your ratings, choose the three dots, then Export.", "Your ratings", "https://www.imdb.com/list/ratings"),
                  ("Do the same on your watchlist.", "Your watchlist", "https://www.imdb.com/list/watchlist"), ("Download both files here. Otium takes them from your Downloads folder by itself.", "Your exports", "https://www.imdb.com/exports/")],
         "letterboxd": [("Choose Export your data. Otium takes the file from your Downloads folder by itself.", "Letterboxd settings", "https://letterboxd.com/settings/data/")],
         "simkl": [("Press Connect. Simkl opens in your browser and asks whether Otium may see your lists. Accept, and you are done.", "", "")],
         "anilist": [("Type your AniList name. Your lists are public unless you changed that.", "", "")],
         "mal": [("Export your anime and your manga there. Otium takes the two files from your Downloads folder by itself.", "Export page", "https://myanimelist.net/panel.php?go=export"), ("Or type your name. MyAnimeList turns apps away at the moment, so this may not work. Your lists need to be public.", "", "")],
         "steam": [("Nothing to do if Steam is installed here: it is read by itself.", "", ""), ("To add games you own but never launched, paste a free Steam key.", "Get a Steam key", "https://steamcommunity.com/dev/apikey")],
         "epic": [("Your games come from the Epic launcher on this PC, by themselves.", "", ""), ("Is something missing? Copy the game names from your purchases into a text file, one on each line, and choose it below.", "Your Epic purchases", "https://www.epicgames.com/account/transactions")],
         "spotify": [("In Spotify open your profile, choose the three dots, then Share, then Copy link to profile.", "", ""), ("Paste it here. Liked Songs and play counts are private, so they are not included.", "", "")],
         "duolingo": [("Type your Duolingo name, the one on your profile page.", "", "")],
         "tmdb": [("Without this, films and series come from Simkl's charts. With it, from TMDB's whole catalogue.", "", ""), ("Make a free account, then ask for a key for personal use.", "TMDB key page", "https://www.themoviedb.org/settings/api"), ("Paste the key here. It stays on this PC.", "", "")]}
FILES = {"imdb": ("imdb", ".csv,.zip"), "letterboxd": ("letterboxd", ".zip,.csv"), "mal": ("mal", ".xml,.gz"), "epic": ("epic", ".txt,.csv,.json")}
ASKS = {"anilist": "Your AniList name", "mal": "Your MyAnimeList name", "spotify": "Link to your Spotify profile", "duolingo": "Your Duolingo name", "tmdb": "TMDB key", "steam": "Steam key (optional)"}


def _srcs(s):
    return SRCS.get(s, (s,))


def off():
    return set(load_config().get("off") or [])


def _config(change):
    with LOCK:
        cfg = load_json(CONFIG, {}) or {}
        change(cfg)
        save_config(cfg)


def plain(service, why):
    """What went wrong, in words a person can act on."""
    name, w = NAME.get(service, service), (why or "").lower()
    if "only answers a browser" in w:
        return f"{name} no longer gives lists to apps by itself." + (" Export your list there and choose the file here." if service in FILES else "") + " What you already have is kept."
    if "404" in w or "not found" in w or "invalid user" in w:
        return f"{name} has no account with that name. Check the spelling."
    if "private" in w or "403" in w or "401" in w or "public" in w:
        return f"{name} would not show this list. Make it public, or sign in again."
    if "could not reach" in w or "timed out" in w or "http 5" in w or "10054" in w:
        return f"{name} did not answer. It will be tried again by itself."
    if "expecting value" in w:
        return f"{name} answered with a page that is not a list. This is often a short outage; your old data is kept."
    return why[:160] if why else ""


def _reports():
    """The latest word from each connector, whichever update it came from."""
    out = {}
    for run in load_json(SYNC_LOG, []) or []:
        for r in run.get("report") or []:
            out.setdefault(r["service"], {**r, "at": run.get("at")})
    return out


def signed_in(service):
    if service == "simkl":
        return bool(C.simkl_token())
    return bool((load_json(C.SECRETS / f"{service}-token.json", {}) or {}).get("access_token"))


def sends(service):
    return service in SENDERS and signed_in(service) and bool((load_config().get(service) or {}).get("write_through")) and service not in off()


def app_id(service):
    return (load_config().get(service) or {}).get("app_id") or (STORE_IDS if STORE else APP_IDS).get(service)


def by_click(service):
    """Connected by accepting it on the site itself, without typing anything here."""
    return service == "simkl" or service == "mal" and bool(DOOR) or service in ("anilist", "mal") and bool(app_id(service))


def at_hand(service):
    """What an app on this PC already knows about you, so that nothing has to be typed: the public name of your Spotify profile."""
    return C.spotify_user() if service == "spotify" else None


def _ago(iso):
    try:
        m = (datetime.now().astimezone() - datetime.fromisoformat(iso)).total_seconds() / 60
    except (TypeError, ValueError):
        return ""
    return "just now" if m < 2 else f"{m:.0f} minutes ago" if m < 60 else "an hour ago" if m < 90 else f"{m / 60:.0f} hours ago" if m < 1440 else "yesterday" if m < 2160 else f"{m / 1440:.0f} days ago" if m < 2880 * 30 else ""


def overview():
    """Every account as the screen draws it."""
    cfg, reports, gone = load_config(), _reports(), off()
    counts = {p.stem: (load_json(p, {}) or {}) for p in SOURCES.glob("*.json")}
    gaps = (load_json(DATA / "gaps.json", {}) or {}).get("gaps") or {}
    out = []
    for s, group in FIRST:
        srcs = _srcs(s)
        n = sum(counts.get(x, {}).get("count") or 0 for x in srcs) if s not in gone else 0
        svc, field = FIELD.get(s, (None, None))
        saved = (cfg.get(svc) or {}).get(field) if svc else None
        bad = next((reports[x] for x in srcs if x in reports and reports[x]["ok"] is False), None)
        when = max((counts[x].get("retrieved") or "" for x in srcs if x in counts), default="")
        busy, code, watch = BUSY.get(s), CODES.get(s), WATCH.get(s)
        if code and time.time() - code["at"] > WAIT:
            CODES.pop(s, None)
            code = None
        a = {"key": s, "name": NAME[s], "group": group, "gives": GIVES[s], "count": n, "steps": [{"text": t, "label": l, "url": u} for t, l, u in ([(f"Press Connect. {NAME[s]} opens in your browser and asks whether Otium may see your lists. Accept, and you are done.", "", "")] if by_click(s) and s != "simkl" else STEPS[s])], "ask": ASKS.get(s) if not (s == "mal" and DOOR) else None, "secret": s in ("tmdb", "steam"),
             "value": "" if s in ("tmdb", "steam") else saved or "", "file": bool(s in FILES), "folder": FILES.get(s, ("", ""))[0], "accept": FILES.get(s, ("", ""))[1], "button": "Connect"}
        if s == "tmdb":
            a.update(state="ok" if saved else "extra", line="Key saved" if saved else "Optional")
        elif s in gone:
            a.update(state="todo", line="Not connected")
        elif n and not (bad and s in ("anilist", "mal", "duolingo", "spotify") and not when):
            a.update(state="bad" if bad else "ok", line=f"{n:,} {'course' if s == 'duolingo' else 'song' if s == 'spotify' else 'title'}{'' if n == 1 else 's'}" + (f", updated {_ago(when)}" if _ago(when) else ""), problem=plain(s, "; ".join(bad.get("notes") or [])) if bad else "")
        elif bad and (saved or s in ("simkl", "imdb", "letterboxd")):
            a.update(state="bad", line="Needs attention", problem=plain(s, "; ".join(bad.get("notes") or [])))
        elif s in ("simkl", "anilist", "mal") and signed_in(s):
            a.update(state="ok", line="Connected. Your list there is still empty")
        else:
            import cloud
            far, pc = cloud.from_afar(s)
            a.update(state="todo", line=f"{far:,} title{'' if far == 1 else 's'} from {pc or 'your other PC'}" if far else "Not connected")
        if s in WANTS and not by_click(s):
            a["fetch"] = next(u for _, _, u in STEPS[s] if u)
        near = a["state"] != "ok" and at_hand(s)
        if near:
            a.update(found=near, steps=[{"text": f"{NAME[s]} is on this PC, so one click is enough. The public playlists on your profile come here. Liked Songs and play counts are private, so they are not included."}])
        a["easy"] = by_click(s) or bool(near) or s in ("steam", "epic") or s == "spotify" and a["state"] == "ok"
        if by_click(s):
            a["mode"] = "code" if s == "simkl" else "signin"
        else:
            a["mode"] = "file" if s in ("imdb", "letterboxd") else "auto" if s in ("steam", "epic") else "name"
        if s == "steam":
            found, chosen = C.steam_accounts(), [str(x) for x in (cfg.get("steam") or {}).get("local_account_ids") or []]
            chosen = chosen or [x["id"] for x in found[:1]]
            a["options"] = [{"value": x["id"], "label": x["persona"], "on": x["id"] in chosen} for x in found]
            if not found and not n:
                a["line"] = "Steam is not installed on this PC"
        if s in SENDERS:
            can = signed_in(s)
            a.update(canSend=can or s == "simkl" and a["state"] == "ok", sends=sends(s), signIn=not can and by_click(s) and a["state"] == "ok" and s != "simkl")
        if s in gaps and gaps[s] and a["state"] == "ok":
            a["waiting"] = len(gaps[s])
        if watch:
            a.update(watching=True, got=watch["got"], left=[w for w in WANTS[s] if w not in watch["got"]])
        if busy:
            a.update(state="busy", line=busy)
        elif watch:
            a.update(state="busy", line="Waiting for your file")
        if code:
            a.update(state="busy", line="Waiting for you in the browser", code=code.get("code") or "", codeUrl=code.get("url") or "")
        out.append({k: v for k, v in a.items() if v not in (None, "", [])})
    return out


# ------------------------------------------------------------------ connecting

def connect(service, value, start):
    """`start(service)` runs the first update in the background."""
    value = (value or "").strip()
    if service not in NAME:
        raise ValueError("unknown account")
    if service == "simkl":
        return simkl_begin(start)
    if service in FIELD:
        svc, field = FIELD[service]
        if not value:
            raise ValueError("Type the name first." if service != "tmdb" else "Paste the key first.")
        if service == "spotify":
            m = re.search(r"/user/([^/?#\s]+)", value)
            value = m.group(1) if m else value
        elif "/" in value:                       # a link to the profile works as well as the name
            value = value.rstrip("/").rsplit("/", 1)[-1]
        if service == "tmdb":
            try:
                import world
                world.tmdb_get("configuration", value)
            except RuntimeError as e:
                raise ValueError("TMDB does not accept this key. Copy it again from the key page." if "401" in str(e) else "TMDB did not answer. Try again in a moment.") from None
        _config(lambda c: c.setdefault(svc, {}).update({field: value}))
    elif service == "steam" and value:
        if value.isdigit() and len(value) < 12:
            _config(lambda c: c.setdefault("steam", {}).update({"local_account_ids": [value], "steamid64": str(int(value) + 76561197960265728), "persona": next((a["persona"] for a in C.steam_accounts() if a["id"] == value), "")}))
        else:
            def keep(c):
                st = c.setdefault("steam", {})
                st["api_key"] = value
                if not st.get("steamid64") and C.steam_accounts():
                    st["steamid64"] = C.steam_accounts()[0]["steamid64"]
            _config(keep)
    _config(lambda c: c.update(off=[x for x in c.get("off") or [] if x != service]))
    start(service)
    return {"ok": True}


def refresh(service, start):
    """Read a connected account again, with the permission, name or file it already has."""
    if service not in NAME or service in off():
        raise ValueError("this account is not connected")
    start(service)
    return {"ok": True}


def disconnect(service):
    """Forget an account: its name or token and what was read from it. Your own ratings and notes stay, and the site itself is not touched."""
    if service not in NAME:
        raise ValueError("unknown account")
    cancel(service)
    if service in FIELD:
        svc, field = FIELD[service]
        _config(lambda c: (c.get(svc) or {}).pop(field, None))
    if service == "steam":
        _config(lambda c: (c.get("steam") or {}).pop("api_key", None))
    if service in SENDERS:
        _config(lambda c: (c.get(service) or {}).pop("write_through", None))
        (C.SECRETS / f"{service}-token.json").unlink(missing_ok=True)
    if service != "tmdb":
        _config(lambda c: c.update(off=sorted({*(c.get("off") or []), service})))
        for n in _srcs(service):
            for p in (SOURCES / f"{n}.json", *SOURCES.glob(f"{n}~*.json")):      # the second: read on another PC of yours
                p.unlink(missing_ok=True)
        build_library()
    return {"ok": True}


def take_file(service, path, start):
    """Copy an export you chose into the app's own folder and read it. The file itself stays where it was."""
    from pathlib import Path
    src = Path(path)
    if service not in FILES or not src.is_file():
        raise ValueError("that file could not be read")
    folder, accept = FILES[service]
    if src.suffix.lower() not in accept.split(","):
        raise ValueError(f"{NAME[service]} gives a {accept.replace(',', ' or ')} file. This one is {src.suffix or 'something else'}.")
    if src.stat().st_size > 60_000_000:
        raise ValueError("that file is far larger than a list should be")
    dest = EXPORTS / folder
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest / re.sub(r"[^A-Za-z0-9._ -]+", "_", src.name)[:120])
    _config(lambda c: c.update(off=[x for x in c.get("off") or [] if x != service]))
    start(service)
    return {"ok": True}


def cancel(service):
    """Stop waiting for a sign-in or a file. What was connected before stays as it is."""
    CODES.pop(service, None)
    WATCH.pop(service, None)
    return {"ok": True}


# ------------------------------------------------------------------ files that arrive by themselves
#
# Three sites only let you download your lists. After you press the button for one of them, the Downloads folder is watched for that one
# file: new since then, with the name or the first line that site gives it. Nothing else in the folder is opened, and nothing is moved.

WATCH: dict = {}                      # service -> {at, got}
WANTS = {"letterboxd": ["your films"], "imdb": ["your ratings", "your watchlist"], "mal": ["your anime", "your manga"]}
PACE = 2


def downloads():
    """Where this person's browser puts files. Windows knows, also when the folder was moved."""
    from pathlib import Path
    if os.environ.get("OTIUM_DOWNLOADS"):
        return Path(os.environ["OTIUM_DOWNLOADS"])
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
            return Path(os.path.expandvars(winreg.QueryValueEx(k, "{374DE290-123F-4565-9164-39C4925E467B}")[0]))
    except (ImportError, OSError):
        return Path.home() / "Downloads"


def which(service, path):
    """What a downloaded file is, in the words of WANTS, or None when it is something else."""
    name = path.name.lower()
    if service == "letterboxd":
        return "your films" if re.match(r"letterboxd-.+\.zip$", name) else None
    if service == "mal":
        m = re.match(r"(anime|manga)list_.+\.xml(\.gz)?$", name)
        return f"your {m.group(1)}" if m else None
    if service == "imdb" and name.endswith(".csv"):
        try:
            with open(path, encoding="utf-8-sig", errors="replace") as f:
                head = next(csv.reader([f.readline(4000)]), [])
        except OSError:
            return None
        return None if "Const" not in head else "your watchlist" if "Position" in head else "your ratings" if "Your Rating" in head else None
    return None


def fetch(service, start):
    """Wait for the file a site lets you download, and take it as soon as it is there."""
    if service not in WANTS:
        raise ValueError("this site is connected in another way")
    folder = downloads()
    if not folder.is_dir():
        raise ValueError("Your Downloads folder was not found. Choose the file yourself instead.")
    mark = WATCH[service] = {"at": time.time(), "got": []}
    seen = {}

    def look():
        for p in folder.iterdir():
            try:
                if p.suffix.lower() not in FILES[service][1].split(",") or not p.is_file():
                    continue
                st = p.stat()
            except OSError:
                continue
            stamp = (st.st_size, st.st_mtime_ns)
            if max(st.st_mtime, st.st_ctime) < mark["at"] - 2 or not st.st_size or seen.get(p) == "read":
                continue
            if seen.get(p) != stamp:            # still arriving: it has to look the same twice
                seen[p] = stamp
                continue
            what = which(service, p)
            seen[p] = "read"
            if what and WATCH.get(service) is mark:
                take_file(service, str(p), start)
                if what not in mark["got"]:
                    mark["got"].append(what)

    def wait():
        while time.time() < mark["at"] + WAIT and WATCH.get(service) is mark and len(mark["got"]) < len(WANTS[service]):
            try:
                look()
            except (OSError, ValueError):
                pass                            # a file that is held by the browser, or one too large: the next look decides
            time.sleep(PACE)
        if WATCH.get(service) is mark:
            WATCH.pop(service, None)
    threading.Thread(target=wait, daemon=True).start()
    return {"ok": True}


def simkl_begin(start):
    """Simkl's own sign-in: it gives a short code, you type it on their site, and the token stays on this PC."""
    dev = C._simkl_post("/oauth2/device", {"client_id": C.simkl_cid(), "scope": "media:read media:write"})
    if not dev.get("device_code"):
        raise ValueError("Simkl did not answer. Try again in a moment.")
    url = dev.get("verification_uri_complete") or dev.get("verification_uri") or "https://simkl.com/pin"      # the first has the code filled in
    if not url.startswith("https://simkl.com/"):
        url = "https://simkl.com/pin"
    mark = {"code": dev["user_code"], "url": url, "at": time.time()}
    CODES["simkl"] = mark

    def wait():
        gap, end = int(dev.get("interval") or 5), time.time() + int(dev.get("expires_in") or 900)
        while time.time() < end and CODES.get("simkl") is mark:
            time.sleep(gap)
            if CODES.get("simkl") is not mark:        # cancelled meanwhile
                return
            try:
                res = C._simkl_post("/oauth2/token", {"grant_type": "urn:ietf:params:oauth:grant-type:device_code", "device_code": dev["device_code"], "client_id": C.simkl_cid()})
            except (urllib.error.URLError, OSError):
                continue                          # the line dropped for a moment: keep waiting
            if res.get("access_token"):
                C._save_simkl(res)
                _config(lambda c: c.update(off=[x for x in c.get("off") or [] if x != "simkl"]))
                CODES.pop("simkl", None)
                return start("simkl")
            if res.get("error") == "slow_down":
                gap += 5
            elif res.get("error") not in ("authorization_pending", None):
                break
        if CODES.get("simkl") is mark:
            CODES.pop("simkl", None)
    threading.Thread(target=wait, daemon=True).start()
    return {"ok": True, "code": dev["user_code"], "url": url}


# ------------------------------------------------------------------ signing in to AniList and MyAnimeList
#
# Signing in lets the app read your lists, private ones too. Sending changes there is a second question, asked on its own (`set_sending`).

def signin_begin(service, port):
    cid = app_id(service)
    if service not in ("anilist", "mal") or not by_click(service):
        raise ValueError("signing in is not available for this site yet")
    mark = {"at": time.time(), "state": secrets.token_urlsafe(24), "verifier": secrets.token_urlsafe(64)[:96], "back": f"http://127.0.0.1:{port}/signin/{service}"}
    if service == "anilist":
        mark["url"] = "https://anilist.co/api/v2/oauth/authorize?" + urllib.parse.urlencode({"client_id": cid, "response_type": "token"})
    elif not cid:                                       # through the service that keeps the secret. The proof stays here until the end, so nobody else can use the answer
        proof = base64.urlsafe_b64encode(hashlib.sha256(mark["verifier"].encode()).digest()).decode().rstrip("=")
        mark["url"] = f"{DOOR}/api/mal/begin?" + urllib.parse.urlencode({"port": port, "state": mark["state"], "challenge": proof})
    else:
        mark["url"] = "https://myanimelist.net/v1/oauth2/authorize?" + urllib.parse.urlencode({"response_type": "code", "client_id": cid, "state": mark["state"], "redirect_uri": mark["back"], "code_challenge": mark["verifier"], "code_challenge_method": "plain"})
    CODES[service] = mark
    return {"ok": True, "url": mark["url"]}


def signin_end(service, q, start=None):
    """The site sent you back with the answer. Only accepted while a sign-in you started here is waiting."""
    mark = CODES.get(service)
    if not mark or time.time() - mark["at"] > WAIT:
        raise ValueError("this sign-in was not started from the app")
    if service == "anilist":
        token = {"access_token": q.get("access_token"), "expires_at": time.time() + int(q.get("expires_in") or 31536000)}
    else:
        if q.get("state") != mark["state"]:
            raise ValueError("the sign-in did not match")
        if not q.get("code") and not q.get("box"):
            CODES.pop(service, None)
            raise ValueError("the site gave no permission")
        token = _door("token", {"box": q["box"], "proof": mark["verifier"]}) if q.get("box") else _mal_token({"grant_type": "authorization_code", "code": q["code"], "code_verifier": mark["verifier"], "redirect_uri": mark["back"]})
    if not token.get("access_token"):
        CODES.pop(service, None)
        raise ValueError("the site gave no permission")
    save_json(C.SECRETS / f"{service}-token.json", token)
    CODES.pop(service, None)
    _config(lambda c: c.update(off=[x for x in c.get("off") or [] if x != service]))
    if start:
        start(service)
    return {"ok": True}


def _keep(d):
    return {"access_token": d.get("access_token"), "refresh_token": d.get("refresh_token"), "expires_at": time.time() + int(d.get("expires_in") or 0)}


def _door(what, body):
    req = urllib.request.Request(f"{DOOR}/api/mal/{what}", data=json.dumps(body).encode(), headers={"User-Agent": C.UA, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return _keep(json.loads(r.read()))
    except urllib.error.HTTPError as e:
        e.close()
        if e.code == 400:                               # no longer allowed: sign in again
            return {}
        raise RuntimeError("MyAnimeList did not answer") from None
    except (OSError, ValueError):
        raise RuntimeError("could not reach the sign-in for MyAnimeList") from None


def _mal_token(form):
    body = urllib.parse.urlencode({"client_id": app_id("mal"), **form}).encode()
    with urllib.request.urlopen(urllib.request.Request("https://myanimelist.net/v1/oauth2/token", data=body, headers={"User-Agent": C.UA}), timeout=30) as r:
        return _keep(json.loads(r.read()))


def token(service):
    path = C.SECRETS / f"{service}-token.json"
    t = load_json(path, {}) or {}
    if service == "mal" and t.get("refresh_token") and time.time() > (t.get("expires_at") or 0) - 300:
        t = _mal_token({"grant_type": "refresh_token", "refresh_token": t["refresh_token"]}) if app_id("mal") else _door("renew", {"refresh_token": t["refresh_token"]})
        if t:
            save_json(path, t)
    return t.get("access_token")


# ------------------------------------------------------------------ sending one title

def _whole(v):
    return max(1, min(10, int(round(v))))


def _to_simkl(it):
    return crosssync.push_item(it["id"])


def _to_anilist(it):
    if not it["ids"].get("anilist"):
        return {"ok": False, "why": "AniList has no page for this title."}
    p, status = it.get("progress") or {}, {"completed": "COMPLETED", "in_progress": "CURRENT", "planned": "PLANNING", "paused": "PAUSED", "dropped": "DROPPED"}.get(it["status"])
    v = {"m": int(it["ids"]["anilist"]), **({"s": status} if status else {}), **({"r": round(it["my_rating"] * 10)} if it.get("my_rating") else {}), **({"p": p["done"]} if p.get("done") and it["status"] != "planned" else {})}
    q = "mutation($m:Int,$s:MediaListStatus,$r:Int,$p:Int){SaveMediaListEntry(mediaId:$m,status:$s,scoreRaw:$r,progress:$p){id status}}"
    d = json.loads(C.http("https://graphql.anilist.co", data={"query": q, "variables": v}, headers={"Authorization": f"Bearer {token('anilist')}"}))
    return {"ok": bool((d.get("data") or {}).get("SaveMediaListEntry")), "why": "; ".join(e.get("message", "") for e in d.get("errors") or [])}


def _to_mal(it):
    if not it["ids"].get("mal"):
        return {"ok": False, "why": "MyAnimeList has no page for this title."}
    manga, p = it["medium"] == "manga", it.get("progress") or {}
    status = {"completed": "completed", "in_progress": "reading" if manga else "watching", "planned": "plan_to_read" if manga else "plan_to_watch", "paused": "on_hold", "dropped": "dropped"}.get(it["status"])
    form = {**({"status": status} if status else {}), **({"score": _whole(it["my_rating"])} if it.get("my_rating") else {}), **({"num_chapters_read" if manga else "num_watched_episodes": p["done"]} if p.get("done") else {})}
    req = urllib.request.Request(f"https://api.myanimelist.net/v2/{'manga' if manga else 'anime'}/{int(it['ids']['mal'])}/my_list_status", data=urllib.parse.urlencode(form).encode(), method="PUT",
                                 headers={"User-Agent": C.UA, "Authorization": f"Bearer {token('mal')}", "Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return {"ok": r.status == 200}


SENDERS = {"simkl": (_to_simkl, ("movie", "tv", "anime")), "anilist": (_to_anilist, ("anime", "manga")), "mal": (_to_mal, ("anime", "manga"))}


def set_sending(service, on):
    if service not in SENDERS:
        raise ValueError("this site takes no changes from other apps")
    if on and not signed_in(service):
        raise ValueError(f"sign in to {NAME[service]} first")
    _config(lambda c: c.setdefault(service, {}).update(write_through="on" if on else ""))
    return {"ok": True}


def _note(ref, site, **what):
    with LOCK:
        d = load_json(SENT, {}) or {}
        d.setdefault(ref, {})[site] = {"at": now_iso(), **what}
        save_json(SENT, dict(list(d.items())[-3000:]))


SENDING = set()                                 # closing the window waits a moment for these


def _send(ref, s, it):
    """One title to one site. A site that cannot be reached keeps it waiting: `retry_sends` brings it there later."""
    try:
        r = SENDERS[s][0](it)
    except Exception as e:                      # one site failing never stops the others
        r = {"ok": False, "why": str(e)}
    away = not r.get("ok") and _away(r.get("why"))
    _note(ref, s, state="sent" if r.get("ok") else "waiting" if away else "failed", why=f"{NAME[s]} cannot be reached just now. It is sent by itself as soon as it can be." if away else plain(s, r.get("why") or ""))
    return not away


def _away(why):
    w = (why or "").lower()
    return any(x in w for x in ("could not reach", "timed out", "http 5", "10054", "did not answer", "urlopen error"))


def waiting():
    """(title, site) of everything that has not arrived because the site could not be reached, or because the app was closed while it was on its way."""
    return [(ref, s) for ref, sites in (load_json(SENT, {}) or {}).items() for s, d in sites.items() if s in SENDERS and (d.get("state") in ("waiting", "sending") or d.get("state") == "failed" and _away(d.get("why")))]


def retry_sends():
    """What is still waiting, as it stands in your library now. Only to sites you switched on. A site that does not answer the first time is left alone until the next round."""
    from actions import item
    gone, done = set(), 0
    for ref, s in waiting():
        if s in gone or not sends(s):
            continue
        it = item(ref)
        if not it:                              # it has left the library meanwhile
            _note(ref, s, state="dropped")
        elif _send(ref, s, it):
            done += 1
        else:
            gone.add(s)
    return done


def spread(ref):
    """Send one title to every site you switched on that takes its kind. Runs behind the screen; the title's page shows how it went."""
    from actions import item
    it = item(ref)
    todo = [s for s, (_, kinds) in SENDERS.items() if it and it["medium"] in kinds and sends(s)]
    if not todo:
        return []
    for s in todo:
        _note(ref, s, state="sending")

    def go():
        try:
            for s in todo:
                _send(ref, s, it)
        finally:
            SENDING.discard(me)
    me = threading.Thread(target=go, daemon=True)
    SENDING.add(me)
    me.start()
    return todo


def opened(ref, site):
    _note(ref, site, state="opened")
    return {"ok": True}


def places(it, card=None):
    """Where this title is, and what is left to do for the rest. Only sites you use are listed."""
    if not it:
        return []
    kind, ids, there = it["medium"], it["ids"], {s["name"] for s in it["sources"]}
    sent, gone = (load_json(SENT, {}) or {}).get(it["id"]) or {}, off()
    used = {p.stem.split("~")[0] for p in SOURCES.glob("*.json")}
    out = []

    def put(site, text, state, button="", url=""):
        out.append({k: v for k, v in {"key": site, "site": NAME[site], "text": text, "state": state, "button": button, "url": url}.items() if v})

    def by_hand(site, url, verb):
        """The site takes nothing from other apps: open the exact page, one click there does it."""
        if set(_srcs(site)) & there:
            put(site, "It's there", "there", url=url)
        elif url and site not in gone and (set(_srcs(site)) & used):
            seen = (sent.get(site) or {}).get("state") == "opened"
            put(site, "Opened. It is ticked off here at the next update." if seen else f"Takes one click from you: {verb}", "open", f"Open {NAME[site]}", url)
    for s, (_, kinds) in SENDERS.items():
        if kind not in kinds:
            continue
        page = {"simkl": f"https://simkl.com/{'movies' if kind == 'movie' else kind}/{ids['simkl']}" if ids.get("simkl") else "", "anilist": f"https://anilist.co/{kind}/{ids['anilist']}" if ids.get("anilist") else "", "mal": f"https://myanimelist.net/{kind}/{ids['mal']}" if ids.get("mal") else ""}[s]
        last = sent.get(s) or {}
        if last.get("state") == "waiting" and sends(s):
            put(s, last["why"], "waiting", "Try now")
        elif last.get("state") == "failed" and sends(s):
            put(s, last.get("why") or "It did not arrive", "failed", "Try again")
        elif last.get("state") == "sending" and sends(s):
            put(s, "Sending", "sending")
        elif last.get("state") == "sent":
            put(s, "Sent", "there", url=page)
        elif s in there:
            put(s, "It's there", "there", url=page)
        elif sends(s):
            put(s, "Not sent yet", "open", "Send")
        elif signed_in(s) and s not in gone:
            put(s, "Sending is off", "off", "Turn on")
        elif s in used and page and s not in gone:
            by_hand(s, page, "add it to your list")
    if kind == "movie":
        by_hand("letterboxd", f"https://letterboxd.com/tmdb/{ids['tmdb']}" if ids.get("tmdb") else f"https://letterboxd.com/imdb/{ids['imdb']}" if ids.get("imdb") else "", "add it to your watchlist" if it["status"] == "planned" else "log it")
    if kind in ("movie", "tv"):
        by_hand("imdb", f"https://www.imdb.com/title/{ids['imdb']}/" if ids.get("imdb") else "https://www.imdb.com/find/?" + urllib.parse.urlencode({"q": f"{it['title']} {it.get('year') or ''}".strip()}), "add it to your watchlist" if it["status"] == "planned" else "rate it")
    if kind == "game":
        app = ids.get("steam") or it["extra"].get("steam_app")
        if app and (C.STEAM_DIR.exists() or set(_srcs("steam")) & there):
            if set(_srcs("steam")) & there:
                put("steam", "On your wishlist" if there & {"steam_wishlist"} and it["status"] == "planned" else "In your Steam library", "there", url=f"steam://store/{app}")
            elif "steam" not in gone:
                put("steam", "Opened. It is ticked off here at the next update." if (sent.get("steam") or {}).get("state") == "opened" else "Takes one click from you: Add to your wishlist", "open", "Open in Steam", f"steam://store/{app}")
        by_hand("epic", "https://store.epicgames.com/en-US/browse?" + urllib.parse.urlencode({"q": it["title"]}), "the plus sign on its page")
    return out
