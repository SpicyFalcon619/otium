"""The same library on every PC, through the person's own Google Drive.

Otium has no server. Signing in with Google gives it one hidden folder in that person's Drive, which only Otium can open. Every PC writes
three files there, and only its own: `state-<pc>` (what you changed here: ratings, notes, plans, diary, settings), `lists-<pc>` (what it
read from your sites) and `facts-<pc>` (covers, years and texts it looked up). It reads the files of the others and puts everything together, so no PC can ever write over the work of another.

Every single thing you can change is one entry with the time it was changed. The newer one wins, on every PC alike. Something taken away
stays as an entry without a value, so that it does not come back from a PC that has not heard of it yet.

Never part of it: sign-ins, keys, passwords, names of accounts, and the files you handed over.
"""
from __future__ import annotations

import base64
import gzip
import hashlib
import io
import json
import os
import platform
import re
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import accounts
import actions
import connectors as C
import covers
import fun
import me
import outbox
import prefs
from core import CONFIG, DATA, MANUAL, OVERRIDES, SOURCES, UNSURE, VERSION, build_library, load_config, load_json, load_side, make_item, patient, save_json, stable_id

OWN = load_side(Path(__file__).with_name("google-app.json"), {}) or {}          # Otium's registration at Google. Never in the public code (Google's rule): native/google_app.py puts it here, the installer brings it along.
APP_ID = OWN.get("id") or ""            # empty: online sync is not offered
APP_WORD = OWN.get("word") or ""        # the "client secret" of a desktop app. Google asks for it and says itself that an installed app cannot keep it secret
SCOPE = "https://www.googleapis.com/auth/drive.appdata"
TEST = os.environ.get("OTIUM_DRIVE")    # tests bring a Google of their own, on this PC
GOOGLE = {"door": "https://accounts.google.com/o/oauth2/v2/auth", "token": "https://oauth2.googleapis.com/token", "revoke": "https://oauth2.googleapis.com/revoke", "drive": "https://www.googleapis.com"}
if TEST:
    GOOGLE = {"door": TEST + "/auth", "token": TEST + "/token", "revoke": TEST + "/revoke", "drive": TEST}
API, UPLOAD = GOOGLE["drive"] + "/drive/v3/files", GOOGLE["drive"] + "/upload/drive/v3/files"
TOKEN = C.SECRETS / "google-token.json"
FILE = DATA / "cloud" / "state.json"    # what this PC knows: every entry with its time, and how things stood after the last round
FORM = 1                                # of the files in the Drive. A PC that finds a higher number waits until it is updated.
FOUND = ("steam_local", "steam_wishlist", "epic", "history")       # found on a PC, not in an account: those of all PCs count together
LOOKED = ("tmdb", "steam", "art", "facts")       # files in data/cache
PICTURE = re.compile(r"pic-(me|covers)-((?:face|banner|cover|back)-\d{6,20}\.(?:jpg|png))")
MOST = 60_000_000
LOCK = threading.RLock()                # one round at a time
NOW = {"busy": False, "problem": "", "rev": 0, "mark": None, "next": 0.0, "again": False, "open": None}


def app_id():
    return (load_config().get("google") or {}).get("app_id") or APP_ID


def signed_in():
    return bool((load_json(TOKEN, {}) or {}).get("refresh_token"))


# ------------------------------------------------------------------ signing in

class Out(RuntimeError):
    """Google no longer accepts the permission: the person has to sign in again."""


def begin(port):
    if not app_id():
        raise ValueError("online sync is not available yet")
    verifier = secrets.token_urlsafe(64)[:96]
    mark = NOW["mark"] = {"at": time.time(), "state": secrets.token_urlsafe(24), "verifier": verifier, "back": f"http://127.0.0.1:{port}/signin/google"}
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    mark["url"] = GOOGLE["door"] + "?" + urllib.parse.urlencode({
        "client_id": app_id(), "redirect_uri": mark["back"], "response_type": "code", "scope": f"openid email profile {SCOPE}", "state": mark["state"],
        "code_challenge": challenge, "code_challenge_method": "S256", "access_type": "offline", "prompt": "consent select_account"})
    return {"ok": True, "url": mark["url"]}


def end(q):
    """Google sent the person back. Only accepted while a sign-in that was started here is waiting."""
    mark = NOW["mark"]
    if not mark or time.time() - mark["at"] > accounts.WAIT or not secrets.compare_digest(str(q.get("state") or ""), mark["state"]):
        raise ValueError("this sign-in was not started from the app")
    NOW["mark"] = None
    if not q.get("code"):
        raise ValueError("Google gave no permission")
    t = _token({"grant_type": "authorization_code", "code": q["code"], "code_verifier": mark["verifier"], "redirect_uri": mark["back"]})
    if SCOPE not in (t.get("scope") or "").split():
        raise ValueError("the box for Otium's own folder in Google Drive was not ticked. Sign in again and tick it")
    if not t.get("refresh_token"):
        raise ValueError("Google gave no lasting permission. Try again")
    who = _who(t.get("id_token"))
    save_json(TOKEN, {"access_token": t["access_token"], "refresh_token": t["refresh_token"], "expires_at": time.time() + int(t.get("expires_in") or 0), "email": who.get("email") or "", "sub": who.get("sub") or "",
                      "hello": {k: v for k in ("name", "picture") if isinstance(v := who.get(k), str) and v}})
    NOW.update(problem="", next=0.0, again=True)
    return {"ok": True}


def _who(id_token):
    """The address is only shown to the person, so they see which account it is. It came straight from Google, over a line of our own."""
    try:
        part = id_token.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))
    except (AttributeError, IndexError, ValueError):
        return {}


def _portrait(url):
    """The photo of the Google account, at a size that is sharp on the profile page. Only from Google's own place for them."""
    u = urllib.parse.urlsplit(url)
    if u.scheme != "https" or not (u.hostname or "").endswith(".googleusercontent.com"):
        return ""
    data = _ask("GET", re.sub(r"=s\d+(-c)?$", "=s640-c", url))
    kind = "jpg" if data[:3] == b"\xff\xd8\xff" else "png" if data[:8] == b"\x89PNG\r\n\x1a\n" else ""
    if not kind or len(data) > 4_000_000:
        return ""
    name = f"face-{int(time.time() * 1000)}.{kind}"
    prefs.PICTURES.mkdir(parents=True, exist_ok=True)
    (prefs.PICTURES / name).write_bytes(data)
    return name


def _greet():
    """After the first round of a new sign-in: whoever has no name or picture in Otium gets those of the Google account. What was chosen here or came
    from another PC stays, and so does a picture that was taken away on purpose. True: something was filled in."""
    t = load_json(TOKEN, {}) or {}
    hello = t.get("hello")
    if not hello:
        return False
    mine = load_config().get("profile") or {}
    new = {"name": hello["name"]} if hello.get("name") and not mine.get("name") else {}
    if hello.get("picture") and "pic" not in mine:
        try:
            if face := _portrait(hello["picture"]):
                new["pic"] = face
        except (OSError, RuntimeError):
            pass                                    # a photo is not worth a word about it: the next sign-in brings it
    if new:
        accounts._config(prefs.set_who(new))
    t = load_json(TOKEN, {}) or {}                  # a new key may have come meanwhile
    t.pop("hello", None)
    save_json(TOKEN, t)
    return bool(new)


def _token(form):
    word = (load_config().get("google") or {}).get("app_word") or APP_WORD
    body = urllib.parse.urlencode({"client_id": app_id(), **({"client_secret": word} if word else {}), **form}).encode()
    try:
        return json.loads(_ask("POST", GOOGLE["token"], body, {"Content-Type": "application/x-www-form-urlencoded"}))
    except urllib.error.HTTPError as e:
        why = _why(e)
        raise (Out if "invalid_grant" in why else RuntimeError)("Google ended the sign-in. Sign in again." if "invalid_grant" in why else f"Google refused the sign-in ({why or e.code})") from None


def _key():
    t = load_json(TOKEN, {}) or {}
    if not t.get("refresh_token"):
        raise Out("Sign in first.")
    if time.time() > (t.get("expires_at") or 0) - 120:
        new = _token({"grant_type": "refresh_token", "refresh_token": t["refresh_token"]})
        t.update(access_token=new["access_token"], expires_at=time.time() + int(new.get("expires_in") or 0))
        save_json(TOKEN, t)
    return t["access_token"]


# ------------------------------------------------------------------ talking to the Drive

class _Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):        # the permission is never carried to another address
        return None


OPEN = urllib.request.build_opener(C._Https, _Stay)


def _ask(method, url, body=None, headers=None):
    req = urllib.request.Request(url, data=body, method=method, headers={"User-Agent": C.UA, **(headers or {})})
    with OPEN.open(req, timeout=60) as r:
        data = r.read(MOST + 1)
    if len(data) > MOST:
        raise RuntimeError("a file in the Drive is far larger than it should be")
    return data


def _why(e):
    try:
        d = json.loads(e.read())
        err = d.get("error")
        return err if isinstance(err, str) else " ".join([str((err.get("errors") or [{}])[0].get("reason") or ""), str(err.get("status") or "")]).strip()
    except (ValueError, AttributeError, OSError):
        return ""


def drive(method, url, body=None, headers=None):
    for again in (True, False):
        try:
            return _ask(method, url, body, {**(headers or {}), "Authorization": f"Bearer {_key()}"})
        except urllib.error.HTTPError as e:
            if e.code == 401 and again:
                save_json(TOKEN, {**(load_json(TOKEN, {}) or {}), "expires_at": 0})
                continue
            why = _why(e)
            if "storageQuota" in why:
                raise RuntimeError("Your Google Drive is full.") from None
            if e.code == 401:
                raise Out("Google ended the sign-in. Sign in again.") from None
            raise RuntimeError(f"Google Drive answered {e.code} {why}".strip()) from None


def listing():
    out, page = [], ""
    for _ in range(20):
        d = json.loads(drive("GET", API + "?" + urllib.parse.urlencode({"spaces": "appDataFolder", "pageSize": 1000, "fields": "nextPageToken,files(id,name,modifiedTime,createdTime,size)", **({"pageToken": page} if page else {})})))
        out += d.get("files") or []
        page = d.get("nextPageToken")
        if not page:
            break
    return sorted(out, key=lambda f: f.get("modifiedTime") or "", reverse=True)        # of two with one name the newer comes first


def fetch(fid):
    return drive("GET", f"{API}/{urllib.parse.quote(fid)}?alt=media")


def put(name, data, fid=None):
    """Write one file. Returns its id and the time Google gave it."""
    if fid:
        return json.loads(drive("PATCH", f"{UPLOAD}/{urllib.parse.quote(fid)}?uploadType=media&fields=id,modifiedTime", data, {"Content-Type": "application/octet-stream"}))
    cut = "otium" + secrets.token_hex(12)
    head = json.dumps({"name": name, "parents": ["appDataFolder"]})
    body = f"--{cut}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{head}\r\n--{cut}\r\nContent-Type: application/octet-stream\r\n\r\n".encode() + data + f"\r\n--{cut}--".encode()
    return json.loads(drive("POST", f"{UPLOAD}?uploadType=multipart&fields=id,modifiedTime", body, {"Content-Type": f"multipart/related; boundary={cut}"}))


def _pack(d):
    return gzip.compress(json.dumps(d, ensure_ascii=False, separators=(",", ":")).encode(), mtime=0)


def _unpack(raw):
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as z:
        data = z.read(MOST * 4 + 1)
    if len(data) > MOST * 4:
        raise RuntimeError("a file in the Drive is far larger than it should be")
    d = json.loads(data)
    if not isinstance(d, dict):
        raise RuntimeError("a file in the Drive cannot be read")
    if (d.get("v") or 0) > FORM:
        raise RuntimeError("Another PC has a newer Otium. Update this one, and it goes on.")
    return d


# ------------------------------------------------------------------ everything you can change, as entries
#
# A key is a letter for the kind and then what it is about, with tabs between. Values are what the files hold.

MINE = {"w": ("name", "bio", "kinds", "ordered", "pic", "banner", "welcomed"), "t": ("night", "late", "early", "cut", *(k for k, *_ in prefs.TELL))}
# "on" and "closed" of the notifications stay with each PC: they put something into Windows there.


def _ms(iso):
    try:
        t = datetime.fromisoformat(iso)
        return int((t if t.tzinfo else t.replace(tzinfo=timezone.utc)).timestamp() * 1000)
    except (TypeError, ValueError):
        return 0


def _iso(ms):
    return datetime.fromtimestamp(ms / 1000, timezone.utc).replace(microsecond=0).isoformat()


def flat():
    """How things stand on this PC: key -> (value, when it was changed as far as the files say, else 0)."""
    out = {}

    def put_(value, at, *key):
        out["\t".join(str(k) for k in key)] = (value, at)
    for oid, o in (load_json(OVERRIDES, {}) or {}).items():
        at = _ms(o.get("updated"))
        put_(sorted(o.get("keys") or []), at, "k", oid)
        for f, v in (o.get("fields") or {}).items():
            put_(v, at, "o", oid, f)
    for it in (load_json(MANUAL, None) or {}).get("items") or []:
        put_(it, _ms((it.get("dates") or {}).get("added")), "m", it.get("uid") or _uid(it))
    p = me.load()
    for k, v in p["feedback"].items():
        put_(v, _ms(v.get("at")), "f", k)
    for e in p["diary"]:
        put_(e, _ms(e.get("date")), "d", e["id"])
    for k, v in p["goals"].items():
        put_(v, 0, "g", k)
    for k, v in p["prefs"].items():
        put_(v, 0, "p", k)
    if p["queue"]:
        put_(p["queue"], 0, "q")
    for r in load_side(covers.FILE, []) or []:
        if isinstance(r, dict) and r.get("names"):
            for n in r["names"]:
                put_([min(r["names"]), r.get("title") or "", r.get("poster"), r.get("back")], 0, "c", n)
    g = fun._load()
    for k, v in (g.get("best") or {}).items():
        put_(v, 0, "b", k)
    for c in g.get("champions") or []:
        if c.get("id"):
            put_(c, _ms(c.get("at")), "h", c["id"])
    for site, names in outbox._load()["done"].items():
        for n, v in names.items():
            put_(v, _ms(v.get("at")) if isinstance(v, dict) else 0, "x", site, n)
    cfg = load_config()
    for k, v in ((cfg.get("look") or {}).items() if isinstance(cfg.get("look"), dict) else ()):
        put_(v, 0, "l", k)
    for kind, part in (("w", "profile"), ("t", "tell")):
        d = cfg.get(part) if isinstance(cfg.get(part), dict) else {}
        for k in MINE[kind]:
            if k in d:
                put_(d[k], 0, kind, k)
    return out


def _uid(it):
    return "s" + hashlib.sha1(stable_id(it).encode()).hexdigest()[:11]


def _give_uids():
    """Titles added long ago have no number of their own yet."""
    doc = load_json(MANUAL, None) or {}
    new = [it for it in doc.get("items") or [] if not it.get("uid")]
    taken = {it.get("uid") for it in doc.get("items") or []}
    for it in new:
        uid, n = _uid(it), 0
        while uid in taken:
            n += 1
            uid = _uid(it)[:-2] + f"{n:02d}"
        it["uid"] = uid
        taken.add(uid)
    if new:
        save_json(MANUAL, doc)


def _same(a, b):
    return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def newer(key, a, b):
    """Which of two entries counts. The same answer on every PC, whichever of them comes first."""
    if key[0] == "b" and "v" in a and "v" in b:                 # a best score is the best, not the last
        return max(a, b, key=lambda e: (e["v"] if isinstance(e["v"], (int, float)) else 0, e["t"]))
    return max(a, b, key=lambda e: (e["t"], "v" in e, json.dumps(e.get("v"), sort_keys=True)))


def stamp(now, last, entries, others, clock):
    """Give a time to what was changed here since the last round. Changes `entries`."""
    first = last is None                                        # the first round of this PC: nobody knows when these were chosen
    for k, (v, at) in now.items():
        if first:
            entries[k] = {"t": at or (0 if others else 1), "v": v}      # so what the other PCs have wins over what was never dated here
        elif k not in last or not _same(last[k], v):
            entries[k] = {"t": max(clock, (entries.get(k) or {"t": 0})["t"] + 1), "v": v}
    for k in [] if first else last:
        if k not in now:
            entries[k] = {"t": max(clock, (entries.get(k) or {"t": 0})["t"] + 1)}


def good(entries):
    """Only what has the shape of an entry is taken from a file."""
    return {k: e for k, e in (entries or {}).items() if isinstance(k, str) and k[:1] and isinstance(e, dict) and isinstance(e.get("t"), (int, float)) and 0 <= e["t"] < 4e12 and set(e) <= {"t", "v"}} if isinstance(entries, dict) else {}


def _keep(path, new, old):
    if not _same(new, old):
        save_json(path, new)


def write(entries, now):
    """Bring the files of this PC to what the entries say. Only files with a difference are touched. What this version does not
    know, because a newer one wrote it, stays among the entries and is passed on."""
    live = {k: e["v"] for k, e in entries.items() if "v" in e}
    diff = {k[0] for k in {*live, *now} if (k in live) != (k in now) or k in live and not _same(live[k], now[k][0])}
    parts = {}
    for k, v in live.items():
        parts.setdefault(k[0], {})["\t".join(k.split("\t")[1:])] = v

    def of(kind, shape):
        return {k: v for k, v in (parts.get(kind) or {}).items() if isinstance(v, shape)}
    if diff & {"o", "k"}:
        old, new = load_json(OVERRIDES, {}) or {}, {}
        for oid, keys in of("k", list).items():
            new[oid] = {"keys": keys, "fields": {}}
        for k, v in (parts.get("o") or {}).items():
            oid, _, field = k.rpartition("\t")
            new.setdefault(oid, {"keys": [], "fields": {}})["fields"][field] = v
        when = {}
        for k, e in entries.items():
            if k[0] == "o" and "v" in e:
                oid = k[2:].rpartition("\t")[0]
                when[oid] = max(when.get(oid, 0), e["t"])
        for oid, o in new.items():
            o["updated"] = _iso(when[oid]) if when.get(oid, 0) > 1e9 else (old.get(oid) or {}).get("updated")
        _keep(OVERRIDES, new, old)
    if "m" in diff:
        doc = load_json(MANUAL, None) or {"source": "manual", "items": []}
        want = {uid: {**it, "uid": uid} for uid, it in of("m", dict).items() if _whole(it)}
        have = {it.get("uid") for it in doc["items"]}
        doc["items"] = [want[it["uid"]] for it in doc["items"] if it.get("uid") in want] + [it for uid, it in want.items() if uid not in have]
        doc.update(source="manual", count=len(doc["items"]))
        if not _same(doc["items"], ((load_json(MANUAL, None) or {}).get("items") or [])):
            save_json(MANUAL, {**doc, "retrieved": _iso(time.time() * 1000)})
    if diff & {"f", "d", "g", "p", "q"}:
        p = me.load()
        p["feedback"], p["goals"], p["prefs"] = of("f", dict), of("g", dict), dict(parts.get("p") or {})
        p["diary"] = sorted((e for e in of("d", dict).values() if e.get("id") and e.get("date") and e.get("what")), key=lambda e: str(e["date"]), reverse=True)
        p["queue"] = live["q"] if isinstance(live.get("q"), list) else []
        _keep(me.FILE, p, me.load())
    if "c" in diff:
        rows = {}
        for n, v in of("c", list).items():
            if len(v) == 4 and (v[2] or v[3]):
                r = rows.setdefault(v[0], {"names": [], "title": v[1]})
                r["names"].append(n)
                r.update({k: x for k, x in (("poster", v[2]), ("back", v[3])) if isinstance(x, str) and x})
        rows = list(rows.values())
        _keep(covers.FILE, rows, load_side(covers.FILE, []) or [])
        covers._fill(rows)
    if diff & {"b", "h"}:
        g = fun._load()
        g["best"] = of("b", int)
        g["champions"] = sorted(of("h", dict).values(), key=lambda c: str(c.get("at") or ""), reverse=True)[:60]
        _keep(fun.FILE, g, fun._load())
    if "x" in diff:
        d = outbox._load()
        d["done"] = {}
        for k, v in of("x", dict).items():
            site, _, n = k.partition("\t")
            d["done"].setdefault(site, {})[n] = v
        _keep(outbox.FILE, d, outbox._load())
    if diff & {"l", "w", "t"}:
        cfg = load_json(CONFIG, {}) or {}
        prefs.set_look(parts.get("l") or {})(cfg)               # these take only values they know
        prefs.set_tell({k: v for k, v in (parts.get("t") or {}).items() if k in MINE["t"]})(cfg)
        shape = {"name": str, "bio": str, "kinds": list, "ordered": bool, "pic": str, "banner": str, "welcomed": bool}
        who = {k: v for k, v in (parts.get("w") or {}).items() if k in shape and isinstance(v, shape[k])}
        for k in ("pic", "banner"):
            if who.get(k) and not re.fullmatch(r"(?:face|banner)-\d{6,20}\.(?:jpg|png)|auto|off", who[k]):
                who.pop(k)
        cfg.setdefault("profile", {}).update(who)
        _keep(CONFIG, cfg, load_json(CONFIG, {}) or {})


def _whole(it):
    """A title as this version knows titles; one of another shape could keep the library from being built."""
    return isinstance(it, dict) and SHAPE <= set(it) and isinstance(it["title"], str) and all(isinstance(it[k], dict) for k in ("ids", "dates", "extra")) and isinstance(it["genres"], list) and all(isinstance(v, str) for v in it["ids"].values())


SHAPE = set(make_item("x")) - {"source"}


# ------------------------------------------------------------------ the lists of your sites

def own_lists():
    """What this PC read itself. Never what it has from another one, so nothing goes round in circles."""
    out = {}
    for p in SOURCES.glob("*.json"):
        if "~" not in p.stem and p.stem != "manual":
            d = load_json(p, {}) or {}
            if d.get("items"):
                out[p.stem] = {k: d.get(k) for k in ("source", "retrieved", "count", "items")}      # not the name of the account, nor what was noted about it
    return out


def place_facts(theirs):
    """Numbers, covers and texts another PC has looked up already. They fill what this one does not know yet (`core.looked_up`)."""
    changed = False
    for name in LOOKED:
        all_ = {}
        for _, doc in sorted(theirs.items(), key=lambda x: str(x[1].get("at") or "")):
            part = (doc.get("facts") or {}).get(name) if isinstance(doc.get("facts"), dict) else None
            all_.update({k: v for k, v in (part or {}).items() if isinstance(v, dict)} if isinstance(part, dict) else {})
        p = DATA / "cloud" / "known" / f"{name}.json"
        if not _same(load_side(p, {}) or {}, all_):
            save_json(p, all_)
            changed = True
    return changed


def place_lists(theirs):
    """`theirs`: pc -> its lists. A site this PC reads itself is left alone; for the rest the freshest list of another PC is used."""
    mine, off = set(own_lists()), {x for s in accounts.off() for x in accounts._srcs(s)}
    want = {}
    for pc, doc in theirs.items():
        for name, d in (doc.get("sources") or {}).items():
            if not re.fullmatch(r"[a-z_]{2,24}", name) or name == "manual" or name in off or not isinstance(d, dict) or name in mine and name not in FOUND:
                continue
            items = [it for it in d.get("items") or [] if _whole(it) and isinstance(it.get("source"), str)]      # "spotify_top" holds titles that say "spotify"
            if items:
                want.setdefault(name, []).append((str(d.get("retrieved") or ""), pc, {"source": name, "account": None, "retrieved": d.get("retrieved"), "count": len(items), "notes": [], "from": doc.get("name") or "", "items": items}))
    files = {f"{name}~{pc[:12]}": d for name, all_ in want.items() for _, pc, d in (all_ if name in FOUND else [max(all_, key=lambda x: x[:2])])}
    changed = False
    for p in SOURCES.glob("*~*.json"):
        if p.stem not in files:
            p.unlink(missing_ok=True)
            changed = True
    for stem, d in files.items():
        p = SOURCES / f"{stem}.json"
        if not _same(load_json(p, None), d):
            save_json(p, d)
            changed = True
    return changed


def from_afar(service):
    """(how many titles, name of the PC) for an account that is only connected on another PC. For the list of accounts."""
    n, pc = 0, ""
    for s in accounts._srcs(service):
        for p in SOURCES.glob(f"{s}~*.json"):
            d = load_json(p, {}) or {}
            n, pc = n + (d.get("count") or 0), d.get("from") or pc
    return n, pc


# ------------------------------------------------------------------ pictures of your own

def _worn(entries):
    """The names, in the Drive, of every picture from a PC that is in use."""
    out = set()
    for k, e in entries.items():
        v = e.get("v")
        if k in ("w\tpic", "w\tbanner") and isinstance(v, str):
            out.add(f"pic-me-{v}")
        elif k[0] == "c" and isinstance(v, list):
            out |= {f"pic-covers-{x[len(covers.MARK):]}" for x in v[2:4] if isinstance(x, str) and x.startswith(covers.MARK)}
    return {n for n in out if PICTURE.fullmatch(n)}


def _here(name):
    kind, file = PICTURE.fullmatch(name).groups()
    return (prefs.PICTURES if kind == "me" else covers.OWN) / file


def _pictures(entries, there):
    worn = _worn(entries)
    for n in worn:
        p = _here(n)
        if p.is_file() and n not in there and p.stat().st_size < 25_000_000:
            put(n, p.read_bytes())
        elif not p.is_file() and n in there:
            data = fetch(there[n]["id"])
            if data[:3] == b"\xff\xd8\xff" or data[:8] == b"\x89PNG\r\n\x1a\n":
                p.parent.mkdir(parents=True, exist_ok=True)
                part = p.with_suffix(".part")
                part.write_bytes(data)
                patient(lambda: part.replace(p))
    for n, f in there.items():                                  # one nobody wears any more goes, but not one that has only just arrived
        if PICTURE.fullmatch(n) and n not in worn and time.time() * 1000 - _ms((f.get("createdTime") or "").replace("Z", "+00:00")) > 7 * 86400_000:
            drive("DELETE", f"{API}/{urllib.parse.quote(f['id'])}")


# ------------------------------------------------------------------ one round

def _state():
    d = load_side(FILE, {}) or {}
    who = (load_json(TOKEN, {}) or {}).get("sub") or ""
    if not d.get("pc") or d.get("sub") != who:                  # another Google account is another library: nothing of the first one's past goes there
        d = {"pc": d.get("pc") or secrets.token_hex(8), "sub": who, "entries": {}, "last": None, "sent": {}, "seen": {}}
    return d


def _trust_entries(st, now):
    """After a damaged file was mended: what it lacks was not deleted by you, and an older copy of it is no change of yours. So everything
    online sync knows wins this once and comes back, and only what it has never seen is new."""
    if st["last"] is not None:
        st["last"] = {k: v for k, (v, _) in now.items() if k in st["entries"]}


def after_mending():
    """At the start, before anybody can click: from here on every change is yours again."""
    if not UNSURE.exists():
        return
    with LOCK:
        st = _state()
        _trust_entries(st, flat())
        if st["last"] is not None:
            save_json(FILE, st)
        UNSURE.unlink(missing_ok=True)


def _mine():
    """Every file a click can change, so a round is only made when one did."""
    out = []
    for p in (OVERRIDES, MANUAL, me.FILE, covers.FILE, fun.FILE, outbox.FILE, CONFIG, *sorted(SOURCES.glob("*.json"))):
        try:
            out.append((p.name, p.stat().st_mtime_ns))
        except OSError:
            pass
    return out


def round_():
    """Fetch what the others have, put it together with what changed here, and hand over the result. True: something on this PC is different now."""
    with LOCK:
        st, files = _state(), {}
        for f in listing():
            files.setdefault(f["name"], f)                      # newest first, so of two with one name the newer counts
        got = {"state": {}, "lists": {}, "facts": {}}
        for name, f in files.items():
            m = re.fullmatch(r"(state|lists|facts)-([0-9a-f]{16})", name)
            if not m or m[2] == st["pc"]:
                continue
            kept, seen = FILE.parent / f"{name}.gz", st["seen"].get(name)
            if seen != f["modifiedTime"] or not kept.is_file():
                raw = fetch(f["id"])
                _unpack(raw)                                    # one that cannot be read stops the round here, before anything is changed
                kept.parent.mkdir(parents=True, exist_ok=True)
                kept.write_bytes(raw)
                st["seen"][name] = f["modifiedTime"]
            got[m[1]][m[2]] = _unpack(kept.read_bytes())
        others = got["state"]
        for p in FILE.parent.glob("*-*.gz"):
            if p.stem not in files:
                p.unlink(missing_ok=True)
        with actions.LOCK, me.LOCK, outbox.LOCK, accounts.LOCK:
            covers._book()
            with covers.LOCK, fun.LOCK:
                _give_uids()
                now, entries = flat(), dict(st["entries"])
                if UNSURE.exists():
                    _trust_entries(st, now)
                stamp(now, st["last"], entries, others, int(time.time() * 1000))
                for doc in others.values():
                    for k, e in good(doc.get("entries")).items():
                        entries[k] = newer(k, entries[k], e) if k in entries else e
                write(entries, now)
                then = flat()
                diff = {k[0] for k in {*now, *then} if (k in now) != (k in then) or k in now and not _same(now[k][0], then[k][0])}
                st["entries"], st["last"] = entries, {k: v for k, (v, _) in then.items()}
                save_json(FILE, st)                             # known before it is handed over: a line that drops here loses nothing
                UNSURE.unlink(missing_ok=True)
        moved = any([place_lists(got["lists"]), place_facts(got["facts"])])
        if moved or diff & {"o", "k", "m"}:
            build_library()
        _pictures(entries, files)
        who = platform.node()[:40] or "A PC"
        for kind, what in (("state", {"entries": entries}), ("lists", {"sources": own_lists()}), ("facts", {"facts": {n: load_side(DATA / "cache" / f"{n}.json", {}) or {} for n in LOOKED}})):
            name, sum_ = f"{kind}-{st['pc']}", hashlib.sha256(json.dumps(what, sort_keys=True).encode()).hexdigest()
            sent, there = st["sent"].get(kind) or {}, files.get(name)
            if not there or sent.get("sum") != sum_ or sent.get("at") != there["modifiedTime"]:
                new = put(name, _pack({"v": FORM, "pc": st["pc"], "name": who, "app": VERSION, "at": _iso(time.time() * 1000), **what}), there and there["id"])
                st["sent"][kind] = {"sum": sum_, "at": new.get("modifiedTime")}
        st["pcs"] = [{"name": who, "at": _iso(time.time() * 1000), "here": True}] + [{"name": d.get("name") or "A PC", "at": files[f"state-{pc}"]["modifiedTime"]} for pc, d in others.items()]
        st["at"] = _iso(time.time() * 1000)
        save_json(FILE, st)
        return bool(diff or moved)


def go():
    """A round with everything that can go wrong caught and said in plain words. Nothing here ever stops the app."""
    if NOW["busy"] or not signed_in():
        return False
    NOW.update(busy=True, again=False)
    try:
        new = round_()
        if _greet():
            new = NOW["again"] = True               # the other PCs get it too
        if new:
            NOW["rev"] += 1
        NOW["problem"] = ""
        NOW["next"] = time.time() + 300
        return True
    except Out as e:
        NOW.update(problem=str(e), next=time.time() + 86400)
    except (urllib.error.URLError, OSError) as e:
        NOW.update(problem="Google Drive cannot be reached just now. It is tried again by itself.", next=time.time() + 120)
        print(f"online sync: {e}")
    except Exception as e:
        NOW.update(problem=str(e)[:160] if isinstance(e, RuntimeError) else f"Something in the online copy could not be read ({type(e).__name__}).", next=time.time() + 600)
        print(f"online sync: {type(e).__name__} {e}")
    finally:
        NOW["busy"] = False
    return False


def keep_up(leaving, quiet=12):
    """While the app is open: soon after a change here, and every five minutes for what changed elsewhere."""
    known, since = None, 0.0
    while not leaving.wait(4):
        if not signed_in():
            known = None
            continue
        now = _mine()
        if now != known:
            known, since = now, time.time() if known is not None else 0.0
        if NOW["again"] or time.time() > NOW["next"] or since and time.time() - since > quiet and "Sign in" not in NOW["problem"]:
            since = 0.0
            if go():
                NOW["open"] = now               # as it stood before the round: a click made meanwhile gets a round of its own


def owed():
    """Was something changed here that has not been handed over yet?"""
    return signed_in() and NOW["open"] is not None and NOW["open"] != _mine()


# ------------------------------------------------------------------ what the window shows and asks

def page(q=None):
    t, st = load_json(TOKEN, {}) or {}, load_side(FILE, {}) or {}
    mark = NOW["mark"]
    if mark and time.time() - mark["at"] > accounts.WAIT:
        mark = NOW["mark"] = None
    on = signed_in()
    return {"offered": bool(app_id()), "on": on, "email": t.get("email") or "", "waiting": mark["url"] if mark else "", "busy": NOW["busy"] or on and NOW["again"], "problem": NOW["problem"] if on else "", "rev": NOW["rev"],
            "when": accounts._ago(st.get("at")) if on else "", "pcs": [{"label": p["name"], "text": "This PC" if p.get("here") else f"Brought something {accounts._ago(p['at'].replace('Z', '+00:00')) or 'a while ago'}"} for p in st.get("pcs") or []] if on else []}


def act(b, port):
    op = b.get("op")
    if op == "signin":
        return begin(port)
    if op == "cancel":
        NOW["mark"] = None
    elif op == "now":
        NOW.update(again=True, problem="")
    elif op == "out":
        # Only this PC. Taking the permission back at Google would sign out every other PC as well.
        TOKEN.unlink(missing_ok=True)
        NOW.update(problem="", again=False)
    elif op == "erase":
        with LOCK:
            for f in listing():
                drive("DELETE", f"{API}/{urllib.parse.quote(f['id'])}")
            t = load_json(TOKEN, {}) or {}
            try:                                                # with this, every PC is signed out and none can put the copy back
                _ask("POST", GOOGLE["revoke"], urllib.parse.urlencode({"token": t.get("refresh_token") or ""}).encode(), {"Content-Type": "application/x-www-form-urlencoded"})
            except (urllib.error.URLError, OSError) as e:
                raise RuntimeError("The online copy is deleted, but Google did not answer when the permission was given back. Take it back on your Google account's page for connected apps.") from e
            finally:
                TOKEN.unlink(missing_ok=True)
                FILE.unlink(missing_ok=True)
            NOW.update(problem="", again=False)
    else:
        raise ValueError("unknown")
    return {"ok": True}
