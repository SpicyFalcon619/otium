"""Otium's engine. The window starts it hidden; on its own, `python tracker.py` opens the browser page at http://127.0.0.1:8765

Runs only on this PC (bound to 127.0.0.1). Reads and writes the files in the data folder, see core.HOME.
"""
from __future__ import annotations

import io
import os
import re
import json
import sys
import threading
import time
import webbrowser
from contextlib import redirect_stdout
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "scripts"))

import accounts  # noqa: E402
import actions  # noqa: E402
import art  # noqa: E402
import catalog  # noqa: E402
import cloud  # noqa: E402
import covers  # noqa: E402
import facts  # noqa: E402
import feats  # noqa: E402
import fun  # noqa: E402
import images  # noqa: E402
import connectors as C  # noqa: E402
import crosssync  # noqa: E402
import episodes  # noqa: E402
import lookup  # noqa: E402
import me  # noqa: E402
import notices  # noqa: E402
import outbox  # noqa: E402
import pages  # noqa: E402
import prefs  # noqa: E402
import radar  # noqa: E402
import shelves  # noqa: E402
import sync  # noqa: E402
import updates  # noqa: E402
import world  # noqa: E402
from core import (CONFIG, DATA, EXPORTS, HOME, LIBRARY, SYNC_LOG, VERSION, build_library, load_config,  # noqa: E402
                  keep_copies, load_json, look_over, mended, now_iso, save_config, save_json)

PORT = int(os.environ.get("EH_PORT", "8765"))
APP = ROOT / "app"
LOCK = threading.Lock()
JOB = {"running": False, "lines": [], "result": None, "started": None}

# Which config fields the Sources page may set, and whether each is a secret (never sent back to the page)
CONFIG_FIELDS = {
    ("simkl", "client_id"): True, ("letterboxd", "username"): False, ("myanimelist", "username"): False,
    ("anilist", "username"): False, ("steam", "api_key"): True, ("steam", "vanity"): False,
    ("duolingo", "username"): False, ("tmdb", "api_key"): True, ("imdb", "user_id"): False,
    ("profile", "name"): False, ("spotify", "user_id"): False, ("simkl", "write_through"): False,
}


def library():
    lib = load_json(LIBRARY, None)
    return lib if lib else build_library()


def service_status():
    cfg = load_config()
    out = {}
    for (svc, field), secret in CONFIG_FIELDS.items():
        v = (cfg.get(svc) or {}).get(field)
        out.setdefault(svc, {})[field] = ("set" if v else "") if secret else (v or "")
    out["simkl"]["connected"] = bool(C.simkl_token())
    out["spotify"] = {"playlists": (cfg.get("spotify") or {}).get("playlists") or []}
    out["version"] = VERSION
    out["profile"] = {"name": (cfg.get("profile") or {}).get("name") or ""}
    out["detected"] = {"steam": [a["persona"] for a in C.steam_accounts()],
                       "epic": any(Path(r"C:\ProgramData\Epic\EpicGamesLauncher\Data\Manifests").glob("*.item"))
                       if Path(r"C:\ProgramData\Epic\EpicGamesLauncher\Data\Manifests").exists() else False}
    out["spotify"]["user_id"] = (cfg.get("spotify") or {}).get("user_id") or ""
    out["steam"]["local_account_ids"] = (cfg.get("steam") or {}).get("local_account_ids") or []
    out["steam"]["persona"] = (cfg.get("steam") or {}).get("persona") or ""
    exp = EXPORTS
    out["exports"] = {d: sorted(p.name for p in (exp / d).glob("*") if p.is_file())
                      for d in ("imdb", "letterboxd", "mal", "epic") if (exp / d).exists()}
    return out


def world_page():
    """Everything that could be suggested, today's picks and your own layer, in one answer."""
    lib, mine, due = library(), me.load(), world.stale()
    if due:
        world.refresh_async()
    cards = world.read(lib, mine)
    today, new = world.daily(cards, mine)
    if new and not world.STATE["running"]:
        me.set_daily(today)
    return {"cards": cards, "daily": today, "me": {k: v for k, v in mine.items() if k not in ("daily", "shown")}, "building": bool(world.STATE["running"]),
            "errors": world.STATE["errors"], "missing": [k for k in world.KINDS if not world.pool_path(k).exists()]}


TOPS = {"at": 0.0}


def shelf_page(q):
    """One section of the desktop app, ready to draw."""
    mode = q.get("mode") if q.get("mode") in shelves.MODES else "home"
    w = world_page()
    if radar.stale():
        radar.refresh_async()
    if not catalog.BUSY["on"] and time.time() - TOPS["at"] > 600:
        TOPS["at"] = time.time()
        threading.Thread(target=catalog.refresh_tops, args=(pages.tmdb_key(),), daemon=True).start()
    cfg = load_config()
    mine = prefs.look(cfg)
    return {"mode": mode, **shelves.build(mode, library(), w["cards"], w["daily"], load_json(radar.FILE, {}) or {}, me.turned_down(w["me"]), prefs.kinds(cfg), mine["rows"], mine["off"]), "building": w["building"]}


FOUND_ALONE = ("manual", "history", "steam_local", "steam_wishlist", "epic")      # there without anybody connecting anything


def app_state(q=None):
    """The few things the window itself needs: who you are, how you like it, and whether something is being updated."""
    cfg, lib = load_config(), library()
    log = (load_json(SYNC_LOG, []) or [{}])[0]
    return {**prefs.who(cfg), "kinds": prefs.kinds(cfg), "look": prefs.look(cfg), "rows": [{"key": k, "label": t, "kind": kind} for k, t, kind in prefs.HOME], "img": str(images.DIR), "cloud": bool(cloud.app_id()), "home": str(HOME), "version": VERSION, "count": len(lib["items"]),
            "fresh": not (cfg.get("profile") or {}).get("welcomed") and not any(s["count"] for s in lib["sources"] if s["name"] not in FOUND_ALONE),
            "busy": JOB["running"] or bool(accounts.BUSY), "building": bool(world.STATE["running"]), "bad": sum(1 for a in accounts.overview() if a["state"] == "bad") if q and q.get("full") else 0, "todo": outbox.count(lib) if q and q.get("full") else 0, "news": notices.unread() if q and q.get("full") else 0, "at": log.get("at") or "", "mended": mended() if q and q.get("said") else ""}


def list_page(q):
    lib = library()
    return pages.listing(q, world.read(lib, me.load()) if q.get("src") in ("find", "all") else [])


def full_card(key):
    return pages.card(key)


def fun_spin(q):
    return fun.spin(q, library(), lambda: world.read(library(), me.load()), prefs.kinds(), load_json(radar.FILE, {}) or {}, list_page)


AFTER = {"wanted": False, "running": False}


def first_update(service):
    """Read a newly connected account at once. Each account has its own thread, so a slow site never holds up the others."""
    accounts.BUSY[service] = "Checking the key" if service == "tmdb" else "Reading your list"

    def go():
        before = len(library()["items"])
        try:
            if service != "tmdb":
                sync.read(list(accounts._srcs(service)), say=lambda s: None)
            if service != "tmdb" and service in accounts.off():      # disconnected while it was being read
                accounts.disconnect(service)
        finally:
            accounts.BUSY.pop(service, None)
        grown = len(library()["items"]) - before > 10
        after_reading()
        if service == "tmdb" or grown:
            world.refresh(kinds=["movie", "tv"] if service == "tmdb" else None, force=True)
    threading.Thread(target=go, daemon=True).start()


def after_reading():
    """Covers and details for everything that came in. One round at a time; accounts added meanwhile get one more round at the end."""
    AFTER["wanted"] = True
    if AFTER["running"]:
        return
    AFTER["running"] = True

    def go():
        try:
            while AFTER["wanted"]:
                AFTER["wanted"] = False
                while not run_job(sync.finish):
                    time.sleep(1)
                while JOB["running"]:
                    time.sleep(0.5)
        finally:
            AFTER["running"] = False
        prewarm_images()
    threading.Thread(target=go, daemon=True).start()


def do_title(b):
    return actions.do(b, full_card, accounts.spread)


def send_again(b):
    if b.get("service"):
        accounts.set_sending(b["service"], True)
    accounts.spread(b.get("id"))
    return {"ok": True}


def love(b):
    """The first evening: a few titles you already love, so suggestions have something to go by."""
    for key in (b.get("keys") or [])[:40]:
        actions.do({"op": "set", "key": key, "favorite": True}, full_card)
    if b.get("keys"):
        world.refresh_async(force=True)
    return {"ok": True}


def set_profile(b):
    accounts._config(prefs.set_who(b))
    if "pic" in b or "banner" in b:
        prefs.tidy()
    return {"ok": True}


def set_look(b):
    accounts._config(prefs.set_look(b))
    return {"ok": True}


READ = {"/api/shelves": shelf_page, "/api/state": app_state, "/api/list": list_page, "/api/first": pages.first, "/api/page": lambda q: pages.title(q, accounts.places), "/api/find": lambda q: pages.search(q, lambda: world.read(library(), me.load())), "/api/profile": lambda q: pages.profile(accounts.overview()),
        "/api/accounts": lambda q: {"accounts": accounts.overview()}, "/api/preview": lambda q: {"url": lookup.preview(q["id"])}, "/api/episodes": lambda q: episodes.page(q, pages.tmdb_key()), "/api/feats": lambda q: feats.page(q, library()), "/api/known": pages.known, "/api/covers": pages.cover_page, "/api/also": pages.also, "/api/fun": lambda q: fun.front(library(), prefs.kinds()), "/api/spin": fun_spin, "/api/duel": lambda q: fun.duel(q, library(), prefs.kinds()),
        "/api/quiz": lambda q: fun.quiz(q, library(), prefs.kinds(), pages.tmdb_key()), "/api/songs": lambda q: fun.songs(q, library()), "/api/update": updates.page, "/api/outbox": outbox.page, "/api/notices": notices.page, "/api/cloud": cloud.page,
        "/api/logo": lambda q: {"url": shelves.logo(q["key"], (load_config().get("tmdb") or {}).get("api_key"))}}
WRITE = {"/api/do": do_title, "/api/love": love, "/api/profile": set_profile, "/api/look": set_look, "/api/send": send_again, "/api/cover": pages.choose_cover, "/api/fun": fun.keep, "/api/outbox": outbox.act, "/api/notices": notices.act, "/api/cloud": lambda b: cloud.act(b, PORT),
         "/api/connect": lambda b: accounts.connect(b.get("service"), b.get("value"), first_update), "/api/disconnect": lambda b: accounts.disconnect(b.get("service")),
         "/api/file": lambda b: accounts.take_file(b.get("service"), b.get("path") or "", first_update), "/api/signin": lambda b: accounts.signin_begin(b.get("service"), PORT),
         "/api/signin-end": lambda b: cloud.end(b) if b.get("service") == "google" else accounts.signin_end(b.get("service"), b, first_update), "/api/fetch": lambda b: accounts.fetch(b.get("service"), first_update), "/api/cancel": lambda b: accounts.cancel(b.get("service")), "/api/refresh": lambda b: accounts.refresh(b.get("service"), first_update), "/api/sending": lambda b: accounts.set_sending(b.get("service"), bool(b.get("on"))),
         "/api/opened": lambda b: accounts.opened(b.get("id"), b.get("service")), "/api/update": lambda b: updates.act(b, accounts._config)}
PLAY = """<!doctype html><meta charset="utf-8"><title>Otium</title><style>html,body{margin:0;height:100%;background:#000;overflow:hidden}iframe{border:0;width:100%;height:100%;display:block}</style>
<iframe src="https://www.youtube-nocookie.com/embed/@@?autoplay=1&rel=0&playsinline=1&enablejsapi=1&origin=http://127.0.0.1:##" allow="autoplay; encrypted-media; fullscreen; picture-in-picture" allowfullscreen referrerpolicy="strict-origin-when-cross-origin"></iframe>
<script>const site="https://www.youtube-nocookie.com",f=document.querySelector("iframe"),tell=t=>window.chrome&&chrome.webview&&chrome.webview.postMessage(t);
addEventListener("keydown",e=>{if(e.key==="Escape")tell("close")});f.onload=()=>f.contentWindow.postMessage('{"event":"listening","id":1,"channel":"widget"}',site);
addEventListener("message",e=>{if(e.origin===site)try{if(JSON.parse(e.data).event==="onError")tell("blocked")}catch{}})</script>"""
SIGNED = """<!doctype html><meta charset="utf-8"><title>Otium</title><style>body{background:#0b0b0e;color:#fff;font:17px/1.5 "Segoe UI",sans-serif;display:grid;place-items:center;height:100vh;margin:0}</style><p id="t">One moment.</p>
<script>const q=Object.fromEntries(new URLSearchParams(location.hash.slice(1)||location.search));history.replaceState(null,"",location.pathname);
fetch("/api/signin-end",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({...q,service:location.pathname.split("/").pop()})}).then(r=>r.json()).then(d=>{t.textContent=d.ok?"You are signed in. Close this tab and go back to the app.":"That did not work: "+d.error}).catch(()=>{t.textContent="The app is not open. Open it and sign in again."})</script>"""


def find_anywhere(q):
    text = (q.get("q") or "").strip()[:80]
    if len(text) < 2:
        return {"q": text, "items": [], "missing": []}
    return catalog.search(text, (load_config().get("tmdb") or {}).get("api_key"), world.Have(library()))


def title_page(q):
    """The full page for a catalogue key, or for a library id (then: its trailer, where to watch and what is similar)."""
    lib, mine = library(), me.load()
    key = q.get("key")
    if q.get("id"):
        it = next((i for i in lib["items"] if i["id"] == q["id"]), None)
        key = it and lookup.key_for(it)
        if not key:
            return {"none": True}
    d = lookup.title(key, (load_config().get("tmdb") or {}).get("api_key"))
    have, taste = world.Have(lib), world.taste(lib, mine)

    def put(c):
        return {**world.dress(c, taste), "in": have.find(c)}
    pooled = ((load_json(world.pool_path(d["card"]["medium"]), {}) or {}).get("cards") or {}).get(key) or {}
    card = {**d["card"], "because": pooled.get("because") or [], "tags": pooled.get("tags") or d["card"].get("tags") or []}
    return {**d, "card": put(card), "known": bool(pooled), "similar": [put(c) for c in d.get("similar") or []], "related": [{**put(c), "rel": c["rel"]} for c in d.get("related") or []],
            "feedback": (mine["feedback"].get(key) or {}).get("v")}


def run_job(fn, *args):
    def target():
        buf = []
        say = lambda s="": (buf.append(str(s)), JOB["lines"].append(str(s)))
        try:
            JOB["result"] = fn(*args, say=say)
        except SystemExit as e:
            say(str(e))
        except Exception as e:  # report, never crash the server
            say(f"Error: {e}")
        finally:
            JOB["running"] = False
    with LOCK:
        if JOB["running"]:
            return False
        JOB.update(running=True, lines=[], result=None, started=now_iso())
    threading.Thread(target=target, daemon=True).start()
    return True


CHANGING, DOING = threading.Lock(), [0]         # how many changes are being made right now


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(APP), **kw)

    def log_message(self, fmt, *args):
        pass

    def send_response(self, code, message=None):
        super().send_response(code, message)
        self.send_header("Connection", "close")         # said out loud, or a client may send its next question into a line that is just closing

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}") if n else {}

    def _local_only(self):
        """Block other websites from posting to this server through your browser."""
        host = (self.headers.get("Host") or "").split(":")[0]
        origin = self.headers.get("Origin")
        ok_hosts = ("127.0.0.1", "localhost")
        if host not in ok_hosts or (origin and origin.split("//")[-1].split(":")[0] not in ok_hosts):
            self._json({"error": "forbidden"}, 403)
            return False
        if self.command == "POST" and "application/json" not in (self.headers.get("Content-Type") or ""):
            self._json({"error": "json only"}, 415)
            return False
        return True

    # ---- capture from your own Spotify tab: the only route another site may call, and only with the key
    CAPTURE_ORIGIN = "https://open.spotify.com"

    def _capture_headers(self):
        self.send_header("Access-Control-Allow-Origin", self.CAPTURE_ORIGIN)
        self.send_header("Access-Control-Allow-Methods", "POST")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-EH-Key")
        self.send_header("Access-Control-Allow-Private-Network", "true")

    def _img(self):
        url = (parse_qs(urlsplit(self.path).query).get("u") or [""])[0]
        if not images.allowed(url):
            self.send_response(404)
            self.end_headers()
            return
        try:
            data, ctype = images.fetch(url)
        except Exception:
            self.send_response(502)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "public, max-age=2592000, immutable")
        SimpleHTTPRequestHandler.end_headers(self)  # skip our no-store header: images never change
        self.wfile.write(data)

    def do_OPTIONS(self):
        if self.path == "/capture/spotify" and self.headers.get("Origin") == self.CAPTURE_ORIGIN:
            self.send_response(204)
            self._capture_headers()
            self.end_headers()
        else:
            self.send_response(403)
            self.end_headers()

    def _capture(self):
        key = (load_json(DATA / "secrets" / "capture-key.json", {}) or {}).get("key")
        if not key or self.headers.get("X-EH-Key") != key or self.headers.get("Origin") != self.CAPTURE_ORIGIN:
            self.send_response(403)
            self.end_headers()
            return
        doc = self._body()
        name = re.sub(r"[^a-z0-9-]+", "-", str(doc.get("slug") or "capture").lower())[:60]
        save_json(DATA / "captures" / f"spotify-{name}.json", {"playlist": doc.get("playlist"), "captured": now_iso(),
                                                               "tracks": doc.get("tracks") or []})
        body = json.dumps({"ok": True, "saved": len(doc.get("tracks") or [])}).encode()
        self.send_response(200)
        self._capture_headers()
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith("/img?"):
            return self._img()
        if self.path.split("?")[0] in ("/signin/anilist", "/signin/mal", "/signin/google"):
            body = SIGNED.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            return self.wfile.write(body)
        if self.path.startswith("/play?"):           # a trailer, shown inside the app's own window
            v = (parse_qs(urlsplit(self.path).query).get("v") or [""])[0]
            if not re.fullmatch(r"[A-Za-z0-9_-]{6,20}", v):
                return self._json({"error": "not a video"}, 404)
            body = PLAY.replace("@@", v).replace("##", str(PORT)).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
            self.send_header("Content-Security-Policy", "default-src 'none'; frame-src https://www.youtube-nocookie.com; style-src 'unsafe-inline'; script-src 'unsafe-inline'")
            self.end_headers()
            return self.wfile.write(body)
        if LEAVING.is_set():
            return self._json({"error": "closing"}, 503)
        if not self.path.startswith("/api/"):
            return super().do_GET()
        if not self._local_only():
            return
        p = self.path.split("?")[0]
        if p == "/api/library":
            self._json(library())
        elif p == "/api/world":
            self._json(world_page())
        elif p == "/api/radar":
            if radar.stale():
                radar.refresh_async()
            self._json({**(load_json(radar.FILE, {}) or {}), "building": radar.STATE["running"]})
        elif p == "/api/me":
            self._json(me.load())
        elif p in READ or p in ("/api/search", "/api/title"):
            q = {k: v[0] for k, v in parse_qs(urlsplit(self.path).query).items()}
            try:
                self._json((READ.get(p) or {"/api/search": find_anywhere, "/api/title": title_page}[p])(q))
            except Exception as e:  # a catalogue being down is an answer, not a crash
                self._json({"error": str(e) if isinstance(e, (RuntimeError, ValueError)) else f"that could not be read ({type(e).__name__})"}, 502)
        elif p == "/api/gaps":
            self._json(load_json(DATA / "gaps.json", {"gaps": {}, "files": []}))
        elif p == "/api/status":
            self._json({"services": service_status(), "log": (load_json(SYNC_LOG, []) or [])[:10],
                        "job": {k: JOB[k] for k in ("running", "lines", "started")}})
        elif p == "/api/job":
            self._json({k: JOB[k] for k in ("running", "lines", "result", "started")})
        else:
            self._json({"error": "not found"}, 404)

    def _upload(self):
        """Drop an export file into exports/<site>/ (IMDb CSV, Letterboxd ZIP, MyAnimeList XML ...)."""
        host = (self.headers.get("Host") or "").split(":")[0]
        origin = self.headers.get("Origin")
        if host not in ("127.0.0.1", "localhost") or (origin and origin.split("//")[-1].split(":")[0] not in ("127.0.0.1", "localhost")):
            return self._json({"error": "forbidden"}, 403)
        q = parse_qs(urlsplit(self.path).query)
        folder, name = (q.get("folder") or [""])[0], re.sub(r"[^A-Za-z0-9._ -]+", "_", (q.get("name") or ["export"])[0])[:120]
        if folder not in ("imdb", "letterboxd", "mal", "epic") or not name.lower().endswith((".csv", ".zip", ".xml", ".gz", ".json", ".txt")):
            return self._json({"error": "that file type does not belong here"}, 400)
        n = int(self.headers.get("Content-Length") or 0)
        if not 0 < n <= 60_000_000:
            return self._json({"error": "file is empty or too large"}, 400)
        dest = EXPORTS / folder
        dest.mkdir(parents=True, exist_ok=True)
        (dest / name).write_bytes(self.rfile.read(n))
        self._json({"ok": True, "saved": name})

    def do_POST(self):
        with CHANGING:
            DOING[0] += 1
        try:
            self._post()
        finally:
            with CHANGING:
                DOING[0] -= 1

    def _post(self):
        if self.path.startswith("/api/upload?"):
            return self._upload()
        if self.path == "/capture/spotify":
            return self._capture()
        if not self._local_only():
            return
        p = self.path.split("?")[0]
        try:
            b = self._body()
        except json.JSONDecodeError:
            return self._json({"error": "bad json"}, 400)

        if p in WRITE:
            try:
                out = WRITE[p](b)
                self._json(out, 400 if out.get("error") else 200)
            except (ValueError, RuntimeError, KeyError, TypeError) as e:
                self._json({"error": str(e)}, 400)

        elif p == "/api/edit":
            self._json({"ok": True, "item": actions.change(b["id"], b.get("fields") or {}, b.get("keys") or [])})

        elif p == "/api/add":
            self._json(*actions.add(b))

        elif p == "/api/unadd":
            self._json({"ok": actions.take_back(b.get("uid"))})

        elif p == "/api/me":
            try:
                self._json(me.act(b))
            except (KeyError, ValueError, TypeError) as e:
                self._json({"error": str(e)}, 400)

        elif p == "/api/step":
            self._json(actions.step(b.get("id"), int(b.get("by") or 1)))

        elif p == "/api/sync":
            names = b.get("services") or None

            def job(say):
                res = sync.run(names, say=say)
                threading.Thread(target=prewarm_images, daemon=True).start()
                return res
            started = run_job(job)
            self._json({"started": started})

        elif p == "/api/push-item":
            try:
                self._json(crosssync.push_item(b.get("id") or ""))
            except Exception as e:  # report, never crash the server
                self._json({"ok": False, "why": str(e)})

        elif p == "/api/open-folder":
            folder = EXPORTS / "to-import"
            folder.mkdir(parents=True, exist_ok=True)
            if os.name == "nt":
                os.startfile(str(folder))  # noqa: S606 - opens the user's own folder in Explorer
            self._json({"ok": True})

        elif p == "/api/world/refresh":
            world.refresh_async(kinds=b.get("kinds"), force=True)
            self._json({"started": True})

        elif p == "/api/push-simkl":
            started = run_job(lambda say: crosssync.push_simkl(apply=bool(b.get("apply")), say=say))
            self._json({"started": started})

        elif p == "/api/simkl-login":
            cid = C.simkl_cid()
            self._json({"started": run_job(lambda say: C.simkl_login(cid, say=say, write=bool(b.get("write"))))})

        elif p == "/api/config":
            svc, field, value = b.get("service"), b.get("field"), (b.get("value") or "").strip()
            if (svc, field) not in CONFIG_FIELDS:
                return self._json({"error": "that setting cannot be changed here"}, 400)
            cfg = load_json(CONFIG, {}) or {}
            if svc == "spotify" and field == "user_id":      # accept a profile link as well as the bare id
                m = re.search(r"/user/([A-Za-z0-9._-]+)", value)
                value = m.group(1) if m else value
            if svc == "letterboxd" and "letterboxd.com/" in value:
                value = value.rstrip("/").rsplit("/", 1)[-1]
            cfg.setdefault(svc, {})[field] = value
            save_config(cfg)
            self._json({"ok": True, "services": service_status()})
        else:
            self._json({"error": "not found"}, 404)


def prewarm_images():
    images.sweep()
    covers.tidy()
    images.prewarm((load_json(LIBRARY, {}) or {}).get("items") or [])


def sync_age():
    """Hours since your lists were last read."""
    from datetime import datetime, timezone
    last = (load_json(SYNC_LOG, []) or [{}])[0].get("at")
    try:
        return (datetime.now(timezone.utc) - datetime.fromisoformat(last)).total_seconds() / 3600 if last else 999
    except ValueError:
        return 999


def auto_sync(again=()):
    """Sync by itself when the tracker starts and the last sync is over 12 hours old (Spotify captures excepted).
    Sooner than that, only covers and missing facts are looked for, and only if some are waiting: after an update with a better search, say."""
    age = sync_age()
    if age < 12:
        if not again and (art.waiting() or facts.waiting()):
            run_job(sync.finish)
        if not again:
            return
    names = list(again) if age < 12 else None               # lists that were damaged are read again at once, the others when it is time

    def job(say):
        res = sync.run(names, say=say)
        threading.Thread(target=prewarm_images, daemon=True).start()
        return res
    run_job(job)


def look_again(rounds=(30, art.PAUSE + 60, art.PAUSE + 60)):
    """The titles that need a search, which is slow: in a thread of their own, so that a sync can be started meanwhile."""
    for pause in rounds:
        time.sleep(pause)
        while JOB["running"]:
            time.sleep(2)
        if art.waiting() or facts.waiting():
            try:
                sync.leftovers()
            except Exception as e:          # nobody is waiting for it; the next start tries again
                print(f"looking again: {e}")


def sort_songs(first=50, pause=25, rounds=10):
    """What kind of music your artists make, a part at a time, until all of them have been asked about."""
    time.sleep(first)
    for _ in range(rounds):
        while JOB["running"]:
            time.sleep(2)
        if not sync.songs():
            return
        time.sleep(pause)


def bring_over(first=40, every=600):
    """Changes that a site could not take because it was out of reach: tried again soon after the start, then every ten minutes."""
    time.sleep(first)
    while True:
        try:
            accounts.retry_sends()
        except Exception as e:              # the next round tries again
            print(f"sending again: {e}")
        time.sleep(every)


def sound():
    """Before anything is shown: damaged files are mended, sign-ins are locked, and today's copies are made. Returns the sites to read again."""
    again = []
    for step in (look_over, cloud.after_mending, keep_copies):
        try:
            again = step() or again
        except (Exception, SystemExit) as e:    # a full disk, say, or something nobody thought of: the other steps still happen and the library still opens
            print(f"at the start: {e!r}")
    return again


def stay_fresh(every=3600):
    """An app that stays open for days: what happens at the start happens again when it is time."""
    while not LEAVING.wait(every):
        try:
            keep_copies()
            if sync_age() >= 12:
                auto_sync()
        except Exception as e:              # the next hour tries again
            print(f"staying fresh: {e}")


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128            # a page full of covers asks for dozens at once; the default of 5 refuses some

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):      # a page that was closed mid-answer is not an error
            super().handle_error(request, client_address)


def finish_changes(most=8.0):
    """A click just before closing still counts: wait for changes being saved or sent, but never for long."""
    end = time.time() + most
    while (DOING[0] or accounts.SENDING) and time.time() < end:
        time.sleep(0.05)
    while cloud.NOW["busy"] and time.time() < end:
        time.sleep(0.05)
    if cloud.owed():                            # what was changed in the last seconds goes to your other PCs now, not at the next start
        t = threading.Thread(target=cloud.go, daemon=True)
        t.start()
        t.join(max(0.5, end - time.time()))


LEAVING = threading.Event()


def follow_parent(srv):
    """Started by the desktop app with --parent <pid>: leave as soon as it does, so nothing stays behind in memory."""
    if "--parent" not in sys.argv or os.name != "nt":
        return
    import ctypes
    k = ctypes.windll.kernel32
    k.OpenProcess.restype = ctypes.c_void_p
    handle = k.OpenProcess(0x00100000, False, int(sys.argv[sys.argv.index("--parent") + 1]))     # SYNCHRONIZE

    def wait():
        if handle:
            k.WaitForSingleObject(ctypes.c_void_p(handle), 0xFFFFFFFF)
        LEAVING.set()
        time.sleep(0.3)                         # a click made while closing is still on its way in
        srv.shutdown()                          # the address is free again at once, for a window opened right after this one
        srv.server_close()
        finish_changes()
        os._exit(0)
    threading.Thread(target=wait, daemon=True).start()


def main():
    again = [] if notices.CLOSED else sound()
    if not LIBRARY.exists():
        with redirect_stdout(io.StringIO()):
            build_library()
    import mimetypes
    mimetypes.add_type("application/manifest+json", ".webmanifest")
    if not notices.CLOSED:                      # started for a moment to look for news: nothing else is done then
        threading.Thread(target=prewarm_images, daemon=True).start()
    if not os.environ.get("EH_NO_AUTOSYNC") and not notices.CLOSED:
        threading.Timer(3, auto_sync, (again,)).start()
        threading.Thread(target=look_again, daemon=True).start()
        threading.Thread(target=bring_over, daemon=True).start()
        threading.Thread(target=sort_songs, daemon=True).start()
        threading.Thread(target=stay_fresh, daemon=True).start()
    if not notices.CLOSED and (cloud.TEST or not os.environ.get("EH_NO_AUTOSYNC")):
        threading.Thread(target=cloud.keep_up, args=(LEAVING,), daemon=True).start()
    if not notices.CLOSED:
        threading.Timer(4, lambda: (world.stale() and world.refresh_async(), radar.stale() and radar.refresh_async())).start()
    srv = Server(("127.0.0.1", PORT), Handler)
    follow_parent(srv)
    url = f"http://127.0.0.1:{PORT}"
    print(f"Otium is running at {url}  (close this window to stop it)")
    if "--no-browser" not in sys.argv:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
        if LEAVING.is_set():
            time.sleep(60)                      # follow_parent ends the program once the last change is saved
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass
    main()
