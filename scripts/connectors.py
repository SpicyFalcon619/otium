"""One function per service. Each returns (items, notes, account) and never raises on a
missing username or export: it says what is missing in notes instead.

Network rules: public endpoints or your own API keys only, no scraping behind logins,
no CAPTCHA tricks, no cookies or passwords.
"""
from __future__ import annotations

import base64
import csv
import gzip
import http.client
import io
import json
import os
import re
import socket
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from core import DATA, EXPORTS, SOURCES, agent, load_json, make_item, save_json

UA = "Otium/3.5 (desktop app)"
SECRETS = DATA / "secrets"
# Simkl app id of "Otium". Client ids are public by design (safe to ship), and every user signs in with their own account.
SIMKL_DEFAULT_CLIENT_ID = "03b137e8365850064d5d7efbc87135141597a7e2a85fee69fa0df8bf3172a59a"


def simkl_cid(cfg=None):
    from core import load_config
    return ((cfg or load_config()).get("simkl") or {}).get("client_id") or SIMKL_DEFAULT_CLIENT_ID


class Closed(RuntimeError):
    """The site only answers a person in a browser. That is its choice: nothing here tries to pass for one."""


class Skip(Exception):
    """Raised when a connector has nothing to do (no username, no export)."""


REACH = 6                   # seconds to reach a site; once it is there it may take its time to answer
DOWN: dict = {}             # sites that could not be reached at all, and until when they are left alone


def _reach(address, timeout=None, source=None):
    """A site can have many addresses. Python would wait the full time for each of them; here they share those seconds."""
    end, last = time.monotonic() + REACH, TimeoutError("timed out")
    for family, kind, proto, _, to in socket.getaddrinfo(*address, 0, socket.SOCK_STREAM):
        left = end - time.monotonic()
        if left <= 0:
            break
        line = socket.socket(family, kind, proto)
        try:
            line.settimeout(min(left, REACH / 2))
            line.connect(to)
            line.settimeout(timeout)
            return line
        except OSError as e:
            line.close()
            last = e
    raise last


class _Line(http.client.HTTPSConnection):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._create_connection = _reach


class _Https(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_Line, req, context=SECURE)


SECURE = ssl.create_default_context()
urllib.request.install_opener(urllib.request.build_opener(_Https))


def http(url, *, data=None, headers=None, timeout=30, retries=2):
    host = urllib.parse.urlsplit(url).netloc
    if DOWN.get(host, 0) > time.monotonic():        # nobody waits twice for a site that is not there
        raise RuntimeError(f"could not reach {host}")
    h = {"User-Agent": agent(host, UA), "Accept": "application/json, text/xml, text/html;q=0.8", "Accept-Encoding": "gzip"}      # lists shrink to a tenth: 7 s instead of 75 on a slow line
    h.update(headers or {})
    body = None
    if data is not None:
        body = json.dumps(data).encode()
        h["Content-Type"] = "application/json"
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, data=body, headers=h)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                if r.headers.get("x-amzn-waf-action"):
                    raise Closed(f"{host} only answers a browser")
                raw = r.read()
                if r.headers.get("Content-Encoding") == "gzip":
                    raw = gzip.decompress(raw)
                return raw.decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            said = (e.headers.get("Retry-After") or "") if e.headers else ""
            if e.code == 429 and attempt < retries and not (said.isdigit() and int(said) > 30):       # as long as the site asks for, unless that is too long for somebody who waits
                time.sleep(max(3 * (attempt + 1), int(said) + 1 if said.isdigit() else 0))
                continue
            raise RuntimeError(f"HTTP {e.code} from {urllib.parse.urlsplit(url).netloc}") from None
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            gone = isinstance(e, urllib.error.URLError) and isinstance(e.reason, TimeoutError)
            if attempt < retries - gone:
                time.sleep(1 if gone else 2)
                continue
            if gone:
                DOWN[host] = time.monotonic() + 60
            raise RuntimeError(f"could not reach {urllib.parse.urlsplit(url).netloc} ({getattr(e, 'reason', e)})") from None


def export_files(folder: str, *patterns: str):
    """Yield (name, text) for every matching file in exports/<folder>/, looking inside zips too."""
    base = EXPORTS / folder
    if not base.exists():
        return
    for p in sorted(base.rglob("*")):
        if p.is_file() and p.suffix.lower() == ".zip":
            with zipfile.ZipFile(p) as z:
                for n in z.namelist():
                    if any(Path(n).match(pt) for pt in patterns):
                        yield f"{p.name}/{n}", z.read(n).decode("utf-8-sig", "replace")
        elif p.is_file() and any(p.match(pt) for pt in patterns):
            raw = p.read_bytes()
            if p.suffix.lower() == ".gz":
                raw = gzip.decompress(raw)
            yield p.name, raw.decode("utf-8-sig", "replace")


def _date(v):
    return v[:10] if v else None


# ------------------------------------------------------------------ AniList (public GraphQL)

ANILIST_Q = """
query ($name: String, $type: MediaType) {
  MediaListCollection(userName: $name, type: $type) {
    lists { isCustomList entries {
      status score(format: POINT_10_DECIMAL) progress repeat updatedAt
      startedAt { year month day } completedAt { year month day }
      media { id idMal format episodes chapters averageScore siteUrl genres
              title { romaji english } startDate { year } coverImage { large }
              description(asHtml: false) }
    } }
  }
}"""
ANILIST_STATUS = {"CURRENT": "in_progress", "REPEATING": "in_progress", "PLANNING": "planned",
                  "COMPLETED": "completed", "DROPPED": "dropped", "PAUSED": "paused"}


def _fuzzy(d):
    if not d or not d.get("year"):
        return None
    return f"{d['year']:04d}-{d.get('month') or 1:02d}-{d.get('day') or 1:02d}"


def _permission(service):
    """The permission from signing in on the site, or None. A permission that has run out is the same as none; the site not answering is not."""
    import accounts
    try:
        return accounts.token(service)
    except urllib.error.HTTPError:
        return None


def anilist_name(key):
    """Whose permission this is: the list that belongs to the person who signed in, whatever name was typed before."""
    doc = json.loads(http("https://graphql.anilist.co", data={"query": "{Viewer{name}}"}, headers={"Authorization": f"Bearer {key}"}))
    return ((doc.get("data") or {}).get("Viewer") or {}).get("name")


def anilist(cfg):
    user, key, notes = (cfg.get("anilist") or {}).get("username"), _permission("anilist"), []
    if key:
        try:
            user = anilist_name(key) or user
        except RuntimeError as e:
            if not user or not re.search(r"HTTP 40[013]", str(e)):
                raise
            key, notes = None, ["the sign-in has run out; read as a public list"]
    if not user:
        raise Skip("no AniList username yet")
    items = []
    for mtype in ("ANIME", "MANGA"):
        doc = json.loads(http("https://graphql.anilist.co", data={"query": ANILIST_Q, "variables": {"name": user, "type": mtype}},
                              headers={"Authorization": f"Bearer {key}"} if key else None))
        if doc.get("errors"):
            raise RuntimeError("AniList: " + "; ".join(e.get("message", "?") for e in doc["errors"]))
        seen = set()
        for lst in doc["data"]["MediaListCollection"]["lists"]:
            if lst["isCustomList"]:
                continue
            for e in lst["entries"]:
                m = e["media"]
                if m["id"] in seen:
                    continue
                seen.add(m["id"])
                anime = mtype == "ANIME"
                desc = re.sub(r"<[^>]+>", "", m.get("description") or "").strip()
                items.append(make_item(
                    "anilist", medium="anime" if anime else "manga",
                    title=m["title"]["english"] or m["title"]["romaji"], year=(m["startDate"] or {}).get("year"),
                    status=ANILIST_STATUS.get(e["status"], "unknown"), rating=e["score"],
                    rating_raw=f"{e['score']}/10" if e["score"] else None,
                    ids={"anilist": m["id"], "mal": m.get("idMal")}, genres=m["genres"],
                    poster=(m["coverImage"] or {}).get("large"), url=m["siteUrl"],
                    progress={"done": e["progress"] or 0, "total": m["episodes"] if anime else m["chapters"],
                              "unit": "episodes" if anime else "chapters"},
                    dates={"started": _fuzzy(e["startedAt"]), "finished": _fuzzy(e["completedAt"]),
                           "last": time.strftime("%Y-%m-%d", time.gmtime(e["updatedAt"])) if e["updatedAt"] else None},
                    extra={"format": m["format"], "public_score": m["averageScore"],
                           "alt_title": m["title"]["romaji"] if m["title"]["english"] else None,
                           "overview": desc[:700], "rewatches": e["repeat"]}))
    return items, notes, user


# ------------------------------------------------------------------ MyAnimeList (public list JSON, or XML export)

MAL_STATUS = {1: "in_progress", 2: "completed", 3: "paused", 4: "dropped", 6: "planned"}
MAL_XML_STATUS = {"watching": "in_progress", "reading": "in_progress", "completed": "completed",
                  "on-hold": "paused", "dropped": "dropped", "plan to watch": "planned", "plan to read": "planned"}


MAL_API_STATUS = {"watching": "in_progress", "reading": "in_progress", "completed": "completed", "on_hold": "paused", "dropped": "dropped",
                  "plan_to_watch": "planned", "plan_to_read": "planned"}


def _mal_api(who, headers):
    """Both lists through MyAnimeList's own door for apps. All or nothing: half a list must never replace a whole one."""
    items = []
    for kind in ("anime", "manga"):
        a = kind == "anime"
        total, done = ("num_episodes", "num_episodes_watched") if a else ("num_chapters", "num_chapters_read")
        url = f"https://api.myanimelist.net/v2/users/{urllib.parse.quote(who)}/{kind}list?" + urllib.parse.urlencode(
            {"limit": 1000, "nsfw": "true", "fields": f"list_status{{start_date,finish_date}},{total},media_type,start_date,genres,alternative_titles"})
        for _ in range(50):
            page = json.loads(http(url, headers=headers))
            for row in page.get("data") or []:
                n, st = row.get("node") or {}, row.get("list_status") or {}
                if not n.get("id") or not n.get("title"):
                    continue
                english, score, year = (n.get("alternative_titles") or {}).get("en"), st.get("score") or None, re.match(r"\d{4}", n.get("start_date") or "")
                pic = n.get("main_picture") or {}
                items.append(make_item(
                    "mal", medium=kind, title=english or n["title"], year=int(year.group()) if year else None, status=MAL_API_STATUS.get(st.get("status"), "unknown"),
                    rating=score, rating_raw=f"{score}/10" if score else None, ids={"mal": n["id"]}, poster=pic.get("large") or pic.get("medium"),
                    url=f"https://myanimelist.net/{kind}/{n['id']}", genres=[g.get("name") for g in n.get("genres") or [] if g.get("name")],
                    progress={"done": st.get(done) or 0, "total": n.get(total) or None, "unit": "episodes" if a else "chapters"},
                    dates={"started": st.get("start_date"), "finished": st.get("finish_date"), "last": _date(st.get("updated_at"))},
                    extra={"format": n.get("media_type"), "alt_title": n["title"] if english and english != n["title"] else None}))
            url = (page.get("paging") or {}).get("next")
            if not url:
                break
            if urllib.parse.urlsplit(url)[:2] != ("https", "api.myanimelist.net"):       # the permission goes nowhere else
                raise RuntimeError("MyAnimeList named another address for the next page")
            time.sleep(0.5)
    return items


def mal(cfg):
    import accounts
    user, key, app = (cfg.get("myanimelist") or {}).get("username"), _permission("mal"), accounts.app_id("mal")
    if key:
        return _mal_api("@me", {"Authorization": f"Bearer {key}"}), [], user
    if app and user and not any(True for _ in export_files("mal", "*.xml", "*.xml.gz")):
        return _mal_api(user, {"X-MAL-CLIENT-ID": app}), [], user
    items, notes, lists = [], [], {}
    for name, text in export_files("mal", "*.xml", "*.xml.gz"):        # anime and manga come as two files; the names carry the date, so the newest of each comes last
        got = _mal_xml(text)
        lists.update({kind: [i for i in got if i["medium"] == kind] for kind in {i["medium"] for i in got}})
        notes.append(f"read export {name}")
    if lists:
        for kind in {"anime", "manga"} - set(lists):                   # only one of the two so far: the other stays as it was last read
            lists[kind] = [i for i in (load_json(SOURCES / "mal.json", {}) or {}).get("items") or [] if i.get("medium") == kind]
        return [i for kind in sorted(lists) for i in lists[kind]], notes, user
    if not user:
        raise Skip("no MyAnimeList username or export yet")
    for kind in ("anime", "manga"):
        offset = 0
        while True:
            url = f"https://myanimelist.net/{kind}list/{urllib.parse.quote(user)}/load.json?status=7&offset={offset}"
            try:
                page = json.loads(http(url))
            except Closed:
                raise                           # an empty answer here must never replace the list you already have
            except RuntimeError as e:
                notes.append(f"{kind} list: {e} (is the list public? You can also drop the XML export in exports/mal/)")
                break
            if not isinstance(page, list) or not page:
                break
            for e in page:
                a = kind == "anime"
                title = e.get(f"{kind}_title_eng") or e.get(f"{kind}_title")
                img = e.get(f"{kind}_image_path") or ""
                img = re.sub(r"/r/\d+x\d+", "", img).split("?")[0] or None
                year = None
                ds = e.get(f"{kind}_start_date_string") or ""
                mm = re.search(r"(\d{2})$", ds)
                if mm:
                    yy = int(mm.group(1))
                    year = 2000 + yy if yy < 50 else 1900 + yy
                items.append(make_item(
                    "mal", medium=kind, title=title, year=year, status=MAL_STATUS.get(e.get("status"), "unknown"),
                    rating=e.get("score") or None, rating_raw=f"{e['score']}/10" if e.get("score") else None,
                    ids={"mal": e.get(f"{kind}_id")}, poster=img, url=f"https://myanimelist.net{e.get(f'{kind}_url', '')}",
                    genres=[g.get("name") for g in e.get("genres") or []],
                    progress={"done": e.get("num_watched_episodes" if a else "num_read_chapters") or 0,
                              "total": e.get(f"{kind}_num_episodes" if a else f"{kind}_num_chapters") or None,
                              "unit": "episodes" if a else "chapters"},
                    extra={"format": e.get(f"{kind}_media_type_string"), "alt_title": e.get(f"{kind}_title")}))
            if len(page) < 300:
                break
            offset += 300
            time.sleep(1.5)
    return items, notes, user


def _mal_xml(text):
    out = []
    root = ET.fromstring(text)
    for node in list(root):
        kind = node.tag
        if kind not in ("anime", "manga"):
            continue
        g = lambda k: (node.findtext(k) or "").strip()
        a = kind == "anime"
        score = g("my_score")
        out.append(make_item(
            "mal", medium=kind, title=g("series_title") if a else g("manga_title"),
            status=MAL_XML_STATUS.get(g("my_status").lower(), "unknown"),
            rating=score if score not in ("", "0") else None, rating_raw=f"{score}/10" if score not in ("", "0") else None,
            ids={"mal": g("series_animedb_id") if a else g("manga_mangadb_id")},
            progress={"done": int(g("my_watched_episodes" if a else "my_read_chapters") or 0),
                      "total": int(g("series_episodes" if a else "manga_chapters") or 0) or None,
                      "unit": "episodes" if a else "chapters"},
            dates={"started": None if g("my_start_date").startswith("0000") else g("my_start_date"),
                   "finished": None if g("my_finish_date").startswith("0000") else g("my_finish_date")},
            extra={"format": g("series_type")}))
    return out


# ------------------------------------------------------------------ Simkl (API, PIN login once)

SIMKL_STATUS = {"watching": "in_progress", "plantowatch": "planned", "hold": "paused",
                "completed": "completed", "dropped": "dropped", "notinteresting": "dropped"}


SIMKL_TOKEN = SECRETS / "simkl-token.json"


def _simkl_post(path, body):
    """POST that returns the JSON body even on a 4xx (the device flow answers 'pending' with 400)."""
    req = urllib.request.Request(f"https://api.simkl.com{path}", data=json.dumps(body).encode(),
                                 headers={"User-Agent": UA, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read() or b"{}")
        except json.JSONDecodeError:
            return {"error": f"http_{e.code}"}


def _save_simkl(res):
    save_json(SIMKL_TOKEN, {"access_token": res["access_token"], "refresh_token": res.get("refresh_token"),
                            "expires_at": time.time() + int(res.get("expires_in") or 0) if res.get("expires_in") else None})


def simkl_token(client_id=None):
    tok = load_json(SIMKL_TOKEN, {}) or {}
    if tok.get("expires_at") and time.time() > tok["expires_at"] - 300 and tok.get("refresh_token") and client_id:
        res = _simkl_post("/oauth2/token", {"grant_type": "refresh_token", "refresh_token": tok["refresh_token"],
                                            "client_id": client_id})
        if res.get("access_token"):
            _save_simkl(res)
            return res["access_token"]
    return tok.get("access_token")


def simkl_login(client_id, say=print, write=False):
    """Device sign-in (OAuth 2.0): shows a short code, you approve it at simkl.com/pin, the token is saved locally.
    write=True also asks for media:write, which cross-sync needs to add titles and ratings to Simkl."""
    req = {"client_id": client_id}
    if write:
        req["scope"] = "media:read media:write"
    dev = _simkl_post("/oauth2/device", req)
    if not dev.get("device_code"):
        say(f"Simkl refused the sign-in request: {dev.get('message') or dev.get('error')}")
        return False
    say(f"Open {dev.get('verification_uri', 'https://simkl.com/pin')} and enter the code:  {dev['user_code']}")
    deadline = time.time() + int(dev.get("expires_in", 900))
    interval = int(dev.get("interval", 5))
    while time.time() < deadline:
        time.sleep(interval)
        res = _simkl_post("/oauth2/token", {"grant_type": "urn:ietf:params:oauth:grant-type:device_code",
                                            "device_code": dev["device_code"], "client_id": client_id})
        if res.get("access_token"):
            _save_simkl(res)
            say("Simkl connected. The token is saved in data/secrets/ (never committed).")
            return True
        if res.get("error") == "slow_down":
            interval += 5
        elif res.get("error") not in ("authorization_pending", None):
            say(f"Simkl sign-in stopped: {res.get('error')}")
            return False
    say("The code expired before it was approved. Run the sign-in again.")
    return False


def simkl(cfg):
    cid = simkl_cid(cfg)
    token = simkl_token(cid)
    if not token:
        raise Skip("Simkl is not connected yet")
    hdr = {"Authorization": f"Bearer {token}", "simkl-api-key": cid}
    doc = json.loads(http("https://api.simkl.com/sync/all-items/?extended=full&episode_watched_at=no", headers=hdr,
                          timeout=90) or "{}") or {}
    items = []
    for bucket, medium, key in (("movies", "movie", "movie"), ("shows", "tv", "show"), ("anime", "anime", "show")):
        for e in doc.get(bucket) or []:
            m = e.get(key) or {}
            ids = m.get("ids") or {}
            poster = m.get("poster")
            items.append(make_item(
                "simkl", medium=medium, title=m.get("title"), year=m.get("year"),
                status=SIMKL_STATUS.get(e.get("status"), "unknown"), rating=e.get("user_rating"),
                rating_raw=f"{e['user_rating']}/10" if e.get("user_rating") else None,
                ids={"simkl": ids.get("simkl"), "imdb": ids.get("imdb"), "tmdb": ids.get("tmdb"),
                     "tvdb": ids.get("tvdb"), "mal": ids.get("mal"), "anilist": ids.get("anilist")},
                poster=f"https://simkl.in/posters/{poster}_m.jpg" if poster else None,
                url=f"https://simkl.com/{'movies' if medium == 'movie' else medium}/{ids.get('simkl')}" if ids.get("simkl") else None,
                progress=None if medium == "movie" else {"done": e.get("watched_episodes_count") or 0,
                                                          "total": e.get("total_episodes_count") or None,
                                                          "unit": "episodes"},
                dates={"last": _date(e.get("last_watched_at")), "added": _date(e.get("added_to_watchlist_at")),
                       "rated": _date(e.get("user_rated_at"))},
                extra={"anime_type": e.get("anime_type")}))
    return items, [], "connected"


# ------------------------------------------------------------------ IMDb (CSV exports only; IMDb has no public API)

IMDB_TYPES = {"movie": "movie", "tv movie": "movie", "short": "movie", "video": "movie", "tv special": "movie",
              "tv short": "movie", "tv series": "tv", "tv mini series": "tv", "tv mini-series": "tv",
              "video game": "game", "tvmovie": "movie", "tvseries": "tv", "tvminiseries": "tv",
              "tvspecial": "movie", "tvshort": "movie", "videogame": "game"}


def imdb(cfg):
    items, notes, skipped = [], [], 0
    for name, text in export_files("imdb", "*.csv"):
        rows = list(csv.DictReader(io.StringIO(text)))
        if not rows or "Const" not in rows[0]:
            notes.append(f"{name}: not an IMDb export, ignored")
            continue
        lname = Path(name).stem.lower()
        is_watchlist = "watchlist" in lname
        is_ratings = "Your Rating" in rows[0] and "Position" not in rows[0]
        kind = "ratings" if is_ratings else "watchlist" if is_watchlist else f"list '{Path(name).stem}'"
        for r in rows:
            ttype = (r.get("Title Type") or "").strip().lower()
            medium = IMDB_TYPES.get(ttype)
            if medium is None:
                skipped += 1  # episodes, podcasts ...
                continue
            yr = (r.get("Your Rating") or "").strip()
            status = "completed" if yr else ("planned" if is_watchlist else "unknown")
            tags = [] if (is_ratings or is_watchlist) else [f"IMDb list: {Path(name).stem}"]
            items.append(make_item(
                "imdb", medium=medium, title=r.get("Title"), year=r.get("Year"), status=status,
                rating=yr or None, rating_raw=f"{yr}/10" if yr else None, ids={"imdb": r["Const"]},
                genres=[g.strip() for g in (r.get("Genres") or "").split(",")], url=r.get("URL"),
                creator=r.get("Directors") or None,
                dates={"rated": _date(r.get("Date Rated")), "added": _date(r.get("Created"))},
                extra={"imdb_rating": r.get("IMDb Rating"), "runtime_min": r.get("Runtime (mins)"),
                       "votes": r.get("Num Votes"), "release": r.get("Release Date"),
                       "original_title": r.get("Original Title") if r.get("Original Title") != r.get("Title") else None,
                       "lists": tags}))
        notes.append(f"read {kind} from {name} ({len(rows)} rows)")
    if not items:
        raise Skip("no IMDb export added yet")
    if skipped:
        notes.append(f"left out {skipped} episodes or podcasts (only titles are tracked)")
    # Games rated on IMDb have no cover: borrow Steam's when the name matches exactly
    games = [it for it in items if it["medium"] == "game" and not it.get("poster")]
    if games:
        names_cache = load_json(DATA / "cache" / "steam-names.json", {}) or {}
        search_cache = load_json(DATA / "cache" / "steam-search.json", {}) or {}
        for it in games:
            app = _steam_find(it["title"], search_cache)
            if app:
                it["poster"] = _steam_art(app, names_cache)
                it["ids"].setdefault("steam", app)
        save_json(DATA / "cache" / "steam-search.json", search_cache)
        save_json(DATA / "cache" / "steam-names.json", names_cache)
    return items, notes, (cfg.get("imdb") or {}).get("user_id")


# ------------------------------------------------------------------ Letterboxd (ZIP export, plus public RSS)

def letterboxd(cfg):
    user = (cfg.get("letterboxd") or {}).get("username")
    items, notes = [], []
    found = False
    for name, text in export_files("letterboxd", "watched.csv", "ratings.csv", "watchlist.csv", "diary.csv",
                                   "reviews.csv", "films.csv"):
        inner = name.split(".zip/", 1)[-1].lower()
        # deleted/ and orphaned/ hold entries you removed; likes/reviews.csv is other people's reviews you liked
        if inner.startswith(("deleted/", "orphaned/")) or (inner.startswith("likes/") and inner != "likes/films.csv"):
            continue
        found = True
        base = Path(name).name.lower()
        for r in csv.DictReader(io.StringIO(text)):
            rating = r.get("Rating")
            status = "planned" if base == "watchlist.csv" else "completed"
            tags = ["Letterboxd like"] if base == "films.csv" and "likes" in name.lower() else []
            items.append(make_item(
                "letterboxd", medium="movie", title=r.get("Name"), year=r.get("Year"), status=status,
                rating=float(rating) * 2 if rating else None, rating_raw=f"{rating}/5" if rating else None,
                ids={} if base in ("diary.csv", "reviews.csv") else
                    {"letterboxd": (r.get("Letterboxd URI") or "").rstrip("/").rsplit("/", 1)[-1]},
                url=r.get("Letterboxd URI"),
                dates={"finished": r.get("Watched Date") or (r.get("Date") if status == "completed" else None),
                       "added": r.get("Date") if status == "planned" else None},
                extra={"rewatch": r.get("Rewatch") == "Yes" or None, "lists": tags,
                       "review": (r.get("Review") or "")[:1000] or None}))
        notes.append(f"read {name}")
    if not found and user:
        try:
            rss = http(f"https://letterboxd.com/{urllib.parse.quote(user)}/rss/")
            ns = {"lb": "https://letterboxd.com", "tmdb": "https://themoviedb.org"}
            for it in ET.fromstring(rss).iter("item"):
                t = it.findtext("lb:filmTitle", namespaces=ns)
                if not t:
                    continue
                rating = it.findtext("lb:memberRating", namespaces=ns)
                items.append(make_item(
                    "letterboxd", medium="movie", title=t, year=it.findtext("lb:filmYear", namespaces=ns),
                    status="completed", rating=float(rating) * 2 if rating else None,
                    rating_raw=f"{rating}/5" if rating else None,
                    ids={"tmdb": it.findtext("tmdb:movieId", namespaces=ns)}, url=it.findtext("link"),
                    dates={"finished": it.findtext("lb:watchedDate", namespaces=ns)}))
            notes.append("read the public RSS feed (only your latest diary entries; use the ZIP export for everything)")
        except RuntimeError as e:
            notes.append(f"RSS feed: {e}. Use the ZIP export instead.")
    if not items:
        raise Skip("no Letterboxd export added yet")
    return items, notes, user


# ------------------------------------------------------------------ Steam (Web API key, or public profile)

def steam(cfg):
    sc = cfg.get("steam") or {}
    vanity, key, sid = sc.get("vanity"), sc.get("api_key"), sc.get("steamid64")
    if not (vanity or sid):
        raise Skip("no Steam web profile set (the Steam app on this computer is read instead)")
    notes = []
    if not sid:
        prof = http(f"https://steamcommunity.com/id/{urllib.parse.quote(vanity)}/?xml=1")
        m = re.search(r"<steamID64>(\d+)</steamID64>", prof)
        if not m:
            raise RuntimeError(f"Steam profile '{vanity}' not found")
        sid = m.group(1)
        if "<privacyState>public</privacyState>" not in prof:
            notes.append("profile is not public; game details need it public or an API key")
    if not key:
        raise Skip(f"Steam found (id {sid}) but listing games needs a free Web API key in config.json "
                   "(steamcommunity.com/dev/apikey)")
    doc = json.loads(http("https://api.steampowered.com/IPlayerService/GetOwnedGames/v1/?" + urllib.parse.urlencode(
        {"key": key, "steamid": sid, "include_appinfo": 1, "include_played_free_games": 1, "format": "json"})))
    games = (doc.get("response") or {}).get("games") or []
    if not games:
        notes.append("Steam returned no games: set Profile > Privacy > Game details to Public")
    items = []
    for g in games:
        mins = g.get("playtime_forever") or 0
        last = g.get("rtime_last_played") or 0
        items.append(make_item(
            "steam", medium="game", title=g.get("name"), status="unknown" if mins else "planned",
            ids={"steam": g["appid"]}, url=f"https://store.steampowered.com/app/{g['appid']}",
            poster=f"https://cdn.cloudflare.steamstatic.com/steam/apps/{g['appid']}/library_600x900.jpg",
            progress={"done": mins, "total": None, "unit": "minutes"} if mins else None,
            dates={"last": time.strftime("%Y-%m-%d", time.gmtime(last)) if last else None},
            extra={"playtime_hours": round(mins / 60, 1) if mins else None,
                   "played_2_weeks_hours": round((g.get("playtime_2weeks") or 0) / 60, 1) or None,
                   "header": f"https://cdn.cloudflare.steamstatic.com/steam/apps/{g['appid']}/header.jpg"}))
    return items, notes, vanity or sid


# ------------------------------------------------------------------ Steam, local (no key: reads the Steam client's own files)

def _steam_dir():
    """Where Steam really is on this PC, from Windows itself."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
            return Path(winreg.QueryValueEx(k, "SteamPath")[0])
    except (ImportError, OSError):
        return Path(r"C:\Program Files (x86)\Steam")


STEAM_DIR = _steam_dir()


def _steam_names(apps: set) -> dict:
    """Names from installed manifests, then the public store API (cached)."""
    names = {}
    vdf = (STEAM_DIR / "steamapps" / "libraryfolders.vdf")
    libs = [STEAM_DIR] + [Path(p.replace("\\\\", "\\")) for p in re.findall(r'"path"\s+"([^"]+)"',
                                                                            vdf.read_text("utf-8", "replace"))] if vdf.exists() else [STEAM_DIR]
    installed = set()
    for lib in libs:
        for mf in (lib / "steamapps").glob("appmanifest_*.acf"):
            t = mf.read_text("utf-8", "replace")
            a = re.search(r'"appid"\s+"(\d+)"', t)
            n = re.search(r'"name"\s+"([^"]+)"', t)
            if a and n:
                names[a.group(1)] = n.group(1)
                installed.add(a.group(1))
    cache_path = DATA / "cache" / "steam-names.json"
    cache = load_json(cache_path, {}) or {}
    for app in sorted(apps):
        if app not in cache or "header" not in cache[app]:
            try:
                d = json.loads(http(f"https://store.steampowered.com/api/appdetails?appids={app}&filters=basic"))
                info = (d.get(app) or {}).get("data") or {}
                cache[app] = {"name": info.get("name"), "type": info.get("type"), "header": info.get("header_image"),
                              "about": re.sub(r"<[^>]+>", "", info.get("short_description") or "").strip() or None}
            except RuntimeError:
                cache.setdefault(app, {"name": None, "type": None})
            time.sleep(0.4)
        names.setdefault(app, cache[app].get("name"))
    save_json(cache_path, cache)
    return names, installed, cache


def steam_accounts():
    """Steam accounts signed in on this PC (from the client's own login list), most recent first."""
    vdf = STEAM_DIR / "config" / "loginusers.vdf"
    if not vdf.exists():
        return []
    out = []
    for sid, blk in re.findall(r'"(\d{17})"\s*\{(.*?)\}', vdf.read_text("utf-8", "replace"), re.S):
        name = re.search(r'"PersonaName"\s+"([^"]*)"', blk)
        recent = re.search(r'"MostRecent"\s+"(\d)"', blk)
        out.append({"steamid64": sid, "id": str(int(sid) - 76561197960265728), "persona": name.group(1) if name else sid,
                    "recent": bool(recent and recent.group(1) == "1")})
    return sorted(out, key=lambda a: not a["recent"])


def steam_local(cfg):
    sc = cfg.get("steam") or {}
    accounts = sc.get("local_account_ids") or []
    if not accounts and STEAM_DIR.exists():  # nothing chosen: use the account Steam was last signed in with on this PC
        det = steam_accounts()
        accounts = [det[0]["id"]] if det else []
        if det:
            sc = {**sc, "persona": det[0]["persona"]}
    if not accounts or not STEAM_DIR.exists():
        raise Skip("no Steam app found on this PC")
    playtime = {}
    for acc in accounts:
        p = STEAM_DIR / "userdata" / str(acc) / "config" / "localconfig.vdf"
        if not p.exists():
            continue
        t = p.read_text("utf-8", "replace")
        for app, body in re.findall(r'"(\d+)"\s*\{([^{}]*?"Playtime"[^{}]*)\}', t):
            mins = int(re.search(r'"Playtime"\s+"(\d+)"', body).group(1))
            last = re.search(r'"LastPlayed"\s+"(\d+)"', body)
            if mins:
                playtime[app] = (mins, int(last.group(1)) if last else 0)
    names, installed, cache = _steam_names(set(playtime))
    # Newer games have no tall cover at the old address; Steam answers with a small grey placeholder instead.
    for app in playtime:
        c = cache.setdefault(app, {})
        if "tall" not in c:
            try:
                req = urllib.request.Request(f"https://cdn.cloudflare.steamstatic.com/steam/apps/{app}/library_600x900.jpg",
                                             headers={"User-Agent": UA})
                with urllib.request.urlopen(req, timeout=20) as r:
                    c["tall"] = len(r.read()) > 5000
            except (urllib.error.URLError, OSError):
                c["tall"] = False
    save_json(DATA / "cache" / "steam-names.json", cache)
    items, skipped = [], 0
    for app, (mins, last) in playtime.items():
        kind = (cache.get(app) or {}).get("type")
        if not names.get(app) or kind not in (None, "game"):
            skipped += 1  # tools, soundtracks, delisted apps without a name
            continue
        items.append(make_item(
            "steam", medium="game", title=names[app], status="unknown", ids={"steam": app},
            url=f"https://store.steampowered.com/app/{app}",
            poster=f"https://cdn.cloudflare.steamstatic.com/steam/apps/{app}/library_600x900.jpg" if cache[app].get("tall")
            else cache[app].get("header") or f"https://cdn.cloudflare.steamstatic.com/steam/apps/{app}/header.jpg",
            progress={"done": mins, "total": None, "unit": "minutes"},
            dates={"last": time.strftime("%Y-%m-%d", time.gmtime(last)) if last else None},
            extra={"playtime_hours": round(mins / 60, 1), "installed": app in installed or None,
                   "header": (cache.get(app) or {}).get("header") or f"https://cdn.cloudflare.steamstatic.com/steam/apps/{app}/header.jpg",
                   "overview": (cache.get(app) or {}).get("about")}))
    notes = [f"read playtime from the Steam client for account(s) {', '.join(map(str, accounts))}"]
    if skipped:
        notes.append(f"left out {skipped} non-game apps (tools, servers, soundtracks)")
    return items, notes, sc.get("persona") or "local"


def steam_wishlist(cfg):
    """Your Steam wishlist, which Steam shows to anyone for a public profile. No key needed."""
    sc = cfg.get("steam") or {}
    chosen = [str(int(x) + 76561197960265728) for x in sc.get("local_account_ids") or []]
    sid = sc.get("steamid64") or (chosen or [a["steamid64"] for a in steam_accounts()] or [None])[0]
    if not sid:
        raise Skip("no Steam account found on this PC")
    rows = (json.loads(http(f"https://api.steampowered.com/IWishlistService/GetWishlist/v1/?steamid={sid}")).get("response") or {}).get("items") or []
    if not rows:
        return [], ["the wishlist is empty or private"], sid
    import world as W
    added = {str(r["appid"]): r.get("date_added") for r in rows}
    items = []
    for x in W.steam_items(list(added)):
        c = W.steam_card({**x, "content_descriptorids": []})
        if c:
            app = c["ids"]["steam"]
            items.append(make_item("steam_wishlist", medium="game", title=c["title"], year=c["year"], status="planned", ids={"steam": app}, genres=c["genres"], poster=c["poster"], url=c["url"], creator=c["creator"],
                                   dates={"added": time.strftime("%Y-%m-%d", time.gmtime(added[app])) if added.get(app) else None}, extra={"overview": c["overview"], "backdrop": c["bd"], "header": c.get("alt_poster"), "steam_score": c["score"], "platform": "Steam"}))
    return items, [], sid


def _steam_art(app, cache):
    """Tall cover if Steam has one, otherwise the store header. `cache` is the steam-names cache dict."""
    c = cache.setdefault(str(app), {})
    if "tall" not in c:
        try:
            req = urllib.request.Request(f"https://cdn.cloudflare.steamstatic.com/steam/apps/{app}/library_600x900.jpg", headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=20) as r:
                c["tall"] = len(r.read()) > 5000
        except (urllib.error.URLError, OSError):
            c["tall"] = False
    if c["tall"]:
        return f"https://cdn.cloudflare.steamstatic.com/steam/apps/{app}/library_600x900.jpg"
    return c.get("header") or f"https://cdn.cloudflare.steamstatic.com/steam/apps/{app}/header.jpg"


def _steam_find(title, search_cache):
    """Steam app id for a game title, from the public store search; only an exact (normalised) name match counts."""
    from core import norm_title
    key = norm_title(title)
    if key in search_cache:
        return search_cache[key]
    app = None
    try:
        d = json.loads(http("https://store.steampowered.com/api/storesearch/?" + urllib.parse.urlencode({"term": title, "cc": "us", "l": "en"})))
        for it in d.get("items") or []:
            if norm_title(it.get("name", "")) == key:
                app = str(it["id"])
                break
    except RuntimeError:
        return None
    search_cache[key] = app
    time.sleep(0.25)
    return app


# ------------------------------------------------------------------ Riot (Valorant), captured from tracker.gg
# Riot gives no personal API keys, so your public tracker.gg profile is read in your own browser into
# data/captures/riot-valorant.json (only your own numbers, no teammates). This turns it into a library item.

def riot(cfg):
    p = DATA / "captures" / "riot-valorant.json"
    doc = load_json(p, None)
    if not doc:
        raise Skip("no captured Valorant stats yet (needs a browser capture)")
    comp = doc.get("competitive") or {}
    image = None
    try:
        w = json.loads(http("https://en.wikipedia.org/api/rest_v1/page/summary/Valorant_(video_game)"))
        image = (w.get("originalimage") or w.get("thumbnail") or {}).get("source")
    except RuntimeError:
        pass
    mins = int((comp.get("hours") or 0) * 60)
    item = make_item("riot", medium="game", title="VALORANT", status="in_progress", ids={"riot": doc.get("riot_id")},
                     url="https://tracker.gg/valorant/profile/riot/" + urllib.parse.quote(doc.get("riot_id") or ""),
                     poster=image, progress={"done": mins, "total": None, "unit": "minutes"} if mins else None,
                     extra={"playtime_hours": comp.get("hours"), "platform": "Riot Games", "valorant": doc,
                            "overview": f"Competitive: {doc.get('rank')} now, peak {doc.get('peak')}. "
                                        f"{comp.get('matches')} matches, {comp.get('win_pct')}% won, K/D {comp.get('kd')}."})
    return [item], [f"{doc.get('rank')} (peak {doc.get('peak')}), {comp.get('hours')} h competitive, captured {doc.get('captured')}"], doc.get("riot_id")


# ------------------------------------------------------------------ Epic Games (launcher files on this PC, plus a manual list)

EPIC_LIST = Path(r"C:\ProgramData\Epic\EpicGamesLauncher\Data\Catalog\catcache.bin")


def _epic_owned():
    """Everything in your Epic library, from the list the launcher keeps to draw it. It holds names and pictures, no sign-in."""
    try:
        rows = json.loads(base64.b64decode(EPIC_LIST.read_bytes()))
    except (OSError, ValueError):
        return []
    out = []
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict):
            continue
        kinds = {c.get("path") for c in r.get("categories") or [] if isinstance(c, dict)}
        if "games" not in kinds or kinds & {"addons", "digitalextras", "engines", "plugins"} or r.get("mainGameItem") or not r.get("title") or not r.get("id"):
            continue
        app = next((x.get("appId") for x in r.get("releaseInfo") or [] if isinstance(x, dict) and x.get("appId")), None)
        out.append(make_item("epic", medium="game", title=r["title"], status="unknown", ids={"epic": r["id"]}, creator=r.get("developer"),
                             extra={"platform": "Epic Games", "owned": True, "epic_app": f"{r.get('namespace')}:{r['id']}:{app}" if app and r.get("namespace") else None}))
    return out


def epic(cfg):
    items, notes = [], []
    man = Path(r"C:\ProgramData\Epic\EpicGamesLauncher\Data\Manifests")
    for f in sorted(man.glob("*.item")) if man.exists() else []:
        d = load_json(f, {}) or {}
        if "games" not in (d.get("AppCategories") or []):
            continue
        items.append(make_item(
            "epic", medium="game", title=d.get("DisplayName"),
            status="unknown", ids={"epic": d.get("CatalogItemId")},
            extra={"installed": True, "edition": d.get("DisplayName"), "platform": "Epic Games", "epic_app": ":".join(d.get(k) or "" for k in ("CatalogNamespace", "CatalogItemId", "AppName")) if d.get("AppName") else None}))
    if items:
        notes.append(f"found {len(items)} installed game(s) in the Epic launcher folder")
    have = {i["ids"].get("epic") for i in items}
    more = [i for i in _epic_owned() if i["ids"]["epic"] not in have]
    if more:
        notes.append(f"found {len(more)} more in the launcher's own list")
    items += more
    # Library export from Legendary or Heroic, if you ever use them (they log in with your own account)
    for name, text in export_files("epic", "*.json"):
        try:
            doc = json.loads(text)
            games = doc.get("games") if isinstance(doc, dict) else doc  # our captured list, or a Heroic/Legendary export
            for g in games:
                t = g.get("app_title") or g.get("title") or g.get("name")
                if not t:
                    continue
                added = None
                if g.get("date"):
                    try:
                        added = time.strftime("%Y-%m-%d", time.strptime(g["date"], "%b %d, %Y"))
                    except ValueError:
                        added = None
                items.append(make_item("epic", medium="game", title=t, status="unknown",
                                       ids={"epic": g.get("catalog_item_id") or g.get("app_name")} if (g.get("catalog_item_id") or g.get("app_name")) else {},
                                       dates={"added": added},
                                       extra={"platform": "Epic Games", "owned": True, "claimed_free": g.get("free")}))
            notes.append(f"read {name}")
        except (json.JSONDecodeError, AttributeError, TypeError):
            notes.append(f"{name}: not a list of games, ignored")
    for name, text in export_files("epic", "*.csv", "*.txt"):
        for line in text.splitlines():
            t = line.split(",")[0].strip()
            if t and t.lower() not in ("title", "name"):
                items.append(make_item("epic", medium="game", title=t, status="unknown",
                                       extra={"platform": "Epic Games", "owned": True}))
        notes.append(f"read {name}")
    if not items:
        raise Skip("no Epic games found on this computer and no list added")
    # Covers: most Epic games are on Steam too, so borrow Steam's art when the name matches exactly
    names_cache = load_json(DATA / "cache" / "steam-names.json", {}) or {}
    search_cache = load_json(DATA / "cache" / "steam-search.json", {}) or {}
    found = 0
    for n, it in enumerate(items):
        base = re.sub(r"\s*[:\-–]\s*(Premium|Definitive|Deluxe|Game of the Year|GOTY|Complete|Enhanced|Standard|Gold|Ultimate|Director'?s Cut)( Edition)?$", "", it["title"], flags=re.I)
        app = _steam_find(base, search_cache) or (base != it["title"] and _steam_find(it["title"], search_cache))
        if app:
            it["poster"] = _steam_art(app, names_cache)
            it["extra"]["steam_app"] = app
            found += 1
        if n % 25 == 0:
            save_json(DATA / "cache" / "steam-search.json", search_cache)
    save_json(DATA / "cache" / "steam-search.json", search_cache)
    save_json(DATA / "cache" / "steam-names.json", names_cache)
    notes.append(f"covers found for {found} of {len(items)} through Steam's store search")
    return items, notes, "this PC"


# ------------------------------------------------------------------ Duolingo (public profile)

def duolingo(cfg):
    user = (cfg.get("duolingo") or {}).get("username")
    if not user:
        raise Skip("no Duolingo username yet")
    doc = json.loads(http("https://www.duolingo.com/2017-06-30/users?" + urllib.parse.urlencode({"username": user})))
    users = doc.get("users") or []
    if not users:
        raise RuntimeError(f"Duolingo user '{user}' not found or profile is private")
    u = users[0]
    streak = u.get("streak") or ((u.get("streakData") or {}).get("currentStreak") or {}).get("length")
    names = {"en": "English", "es": "Spanish", "bn": "Bengali", "hi": "Hindi", "de": "German", "fr": "French",
             "pt": "Portuguese", "it": "Italian", "ja": "Japanese"}
    joined = time.strftime("%Y-%m-%d", time.gmtime(u["creationDate"])) if u.get("creationDate") else None
    items = []
    for c in u.get("courses") or []:
        title = c.get("title") or c.get("learningLanguage")
        if c.get("fromLanguage") and c.get("fromLanguage") != "en":
            title = f"{title}, from {names.get(c['fromLanguage'], c['fromLanguage'])}"
        xp = c.get("xp") or 0
        items.append(make_item(
            "duolingo", medium="learning", title=title,
            status="in_progress" if xp else "planned", ids={"duolingo": c.get("id")}, url=f"https://www.duolingo.com/profile/{user}",
            progress={"done": xp, "total": None, "unit": "XP"},
            dates={"started": joined if xp else None},
            extra={"learning": c.get("learningLanguage"), "from_language": c.get("fromLanguage"), "crowns": c.get("crowns"),
                   "streak_days": streak, "total_xp": u.get("totalXp"), "joined": joined}))
    _language_facts(items)
    return items, [f"streak {streak} days, {u.get('totalXp')} XP in all"], user


# How to say hello and how each language is written: fixed facts. The description and picture come from Wikipedia.
LANG_FACTS = {
    "es": ("Hola", None, "Latin alphabet", "Spanish_language"), "de": ("Hallo", None, "Latin alphabet", "German_language"),
    "en": ("Hello", None, "Latin alphabet", "English_language"),
    "ja": ("こんにちは", "Konnichiwa", "Kanji, hiragana and katakana", "Japanese_language"),
    "ca": ("Hola", None, "Latin alphabet", "Catalan_language"),
    "hv": ("Rytsas", None, "Latin alphabet (a constructed language by David J. Peterson)", "Valyrian_languages"),
    "yi": ("שלום־עליכם", "Sholem aleykhem", "Hebrew alphabet, written right to left", "Yiddish"),
    "it": ("Ciao", None, "Latin alphabet", "Italian_language"), "ko": ("안녕하세요", "Annyeonghaseyo", "Hangul", "Korean_language"),
    "ga": ("Dia duit", None, "Latin alphabet", "Irish_language"), "fr": ("Bonjour", None, "Latin alphabet", "French_language"),
    "pt": ("Olá", None, "Latin alphabet", "Portuguese_language"), "hi": ("नमस्ते", "Namaste", "Devanagari", "Hindi"),
    "bn": ("নমস্কার", "Nomoskar", "Bengali script", "Bengali_language"), "zh": ("你好", "Nǐ hǎo", "Chinese characters", "Chinese_language"),
    "ru": ("Привет", "Privet", "Cyrillic", "Russian_language"),
}


def _language_facts(items):
    cache_path = DATA / "cache" / "wikipedia.json"
    cache = load_json(cache_path, {}) or {}
    for it in items:
        code = it["extra"].get("learning")
        if code not in LANG_FACTS:
            continue
        hello, roman, script, page = LANG_FACTS[code]
        it["extra"].update({"hello": hello, "hello_roman": roman, "script": script})
        if page not in cache:
            try:
                d = json.loads(http(f"https://en.wikipedia.org/api/rest_v1/page/summary/{page}"))
                cache[page] = {"extract": d.get("extract"), "image": (d.get("originalimage") or d.get("thumbnail") or {}).get("source"),
                               "url": ((d.get("content_urls") or {}).get("desktop") or {}).get("page")}
            except RuntimeError:
                continue
        w = cache[page]
        if w.get("extract"):
            it["extra"]["overview"] = w["extract"]
        if w.get("image"):
            it["extra"]["image"] = w["image"]
        if w.get("url"):
            it["extra"]["wiki"] = w["url"]
    save_json(cache_path, cache)


# ------------------------------------------------------------------ Spotify (your public playlists)

_ART = {}


def _album_art(track_id):
    """Each track's own album cover, from Spotify's public oEmbed lookup (cached)."""
    path = DATA / "cache" / "spotify-art.json"
    if not _ART:
        _ART.update(load_json(path, {}) or {})
        _ART.setdefault("_", 0)
    if track_id not in _ART:
        try:
            d = json.loads(http(f"https://open.spotify.com/oembed?url=https://open.spotify.com/track/{track_id}"))
            _ART[track_id] = d.get("thumbnail_url")
        except RuntimeError:
            return None
        _ART["_"] += 1
        if _ART["_"] % 20 == 0:
            save_json(path, _ART)
        time.sleep(0.15)
    return _ART.get(track_id)


def spotify_user():
    """The public name of the profile that is signed in to Spotify's app here: its folder is called after it. Nothing inside is opened."""
    roots = [Path(os.environ.get("APPDATA") or "") / "Spotify" / "Users", *(Path(os.environ.get("LOCALAPPDATA") or "") / "Packages").glob("SpotifyAB.SpotifyMusic_*/LocalState/Spotify/Users")]
    try:
        all_ = [(p.stat().st_mtime, p.name[:-5]) for r in roots if r.is_dir() for p in r.iterdir() if p.name.endswith("-user") and len(p.name) > 5]
    except OSError:
        return None
    return max(all_)[1] if all_ else None


def spotify(cfg):
    sc = cfg.get("spotify") or {}
    pls = list(sc.get("playlists") or [])
    owner = None
    if sc.get("user_id"):
        # Every public playlist on your profile, so new ones are picked up without editing the config
        prof = http(f"https://open.spotify.com/user/{urllib.parse.quote(sc['user_id'])}")
        t = re.search(r"<title>(.*?) on Spotify</title>", prof)
        owner = t.group(1) if t else None
        for pid in re.findall(r"/playlist/([A-Za-z0-9]{22})", prof):
            if pid not in pls:
                pls.append(pid)
    if not pls:
        raise Skip("no Spotify profile link yet")
    items, notes, meta = [], [], []
    for pid in pls:
        html = http(f"https://open.spotify.com/embed/playlist/{pid}")
        m = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.+?)</script>', html, re.S)
        if not m:
            notes.append(f"playlist {pid}: page layout changed, skipped")
            continue
        ent = json.loads(m.group(1))["props"]["pageProps"]["state"]["data"]["entity"]
        name = ent.get("name") or ent.get("title") or pid
        by = ent.get("subtitle")
        if owner and by and by != owner:
            continue  # made by Spotify or someone else, only shown on your profile
        time.sleep(0.3)
        cover = None
        for img in (ent.get("coverArt") or {}).get("sources") or []:
            cover = img.get("url")
        tracks = ent.get("trackList") or []
        for i, t in enumerate(tracks, 1):
            tid = (t.get("uri") or "").split(":")[-1]
            items.append(make_item(
                "spotify", medium="music", title=t.get("title"), status="saved",
                creator=(t.get("subtitle") or "").replace(" ", " ").replace(" ,", ","),
                ids={"spotify": tid}, url=f"https://open.spotify.com/track/{tid}", poster=_album_art(tid) or cover,
                extra={"duration_ms": t.get("duration"), "lists": [f"Spotify: {name}"], "position": i}))
        notes.append(f"'{name}' {len(tracks)}" + (" (the public page shows at most 100)" if len(tracks) >= 100 else ""))
        meta.append({"id": pid, "name": name, "list": f"Spotify: {name}", "cover": cover, "tracks": len(tracks),
                     "minutes": round(sum((t.get("duration") or 0) for t in tracks) / 60000), "kind": "yours",
                     "url": f"https://open.spotify.com/playlist/{pid}"})
    if _ART:
        save_json(DATA / "cache" / "spotify-art.json", _ART)
    save_json(DATA / "meta" / "spotify-playlists.json", meta)
    return items, notes, owner or sc.get("user_id")


# ------------------------------------------------------------------ Spotify, captured lists (most played)
# Spotify's own personal lists ("Your All-Time Top Songs", "Your Top Songs 2026" ...) carry play counts but are
# only visible while you are logged in. They are captured from your own Spotify tab (see AI-CONTEXT.md) into
# data/captures/, and this connector turns those files into library items.

def _big_art(url):
    return (url or "").replace("ab67616d00004851", "ab67616d00001e02") or None


def spotify_top(cfg):
    files = sorted((DATA / "captures").glob("spotify-*.json"))
    if not files:
        raise Skip("no captured Spotify lists yet (private lists need a browser capture)")
    items, notes, meta = [], [], []
    for f in files:
        doc = load_json(f, {}) or {}
        name = doc.get("playlist") or f.stem
        slug = f.stem.replace("spotify-", "")
        tracks = doc.get("tracks") or []
        kind = doc.get("kind") or ("yours" if name == "Liked Songs" else "made-for-you")
        for t in tracks:
            extra = {"lists": [f"Spotify: {name}"], "album": t.get("album"), f"rank:{slug}": t.get("rank")}
            if name == "Liked Songs":
                extra["liked"] = True
                extra["liked_added"] = t.get("added") or None
            if t.get("listens"):
                extra["listens"] = t["listens"]
            items.append(make_item(
                "spotify", medium="music", title=t.get("title"), status="saved", creator=t.get("artists"),
                ids={"spotify": t.get("id")} if t.get("id") else {}, poster=_big_art(t.get("img")),
                url=f"https://open.spotify.com/track/{t['id']}" if t.get("id") else None, extra=extra))
        meta.append({"name": name, "list": f"Spotify: {name}", "slug": slug, "tracks": len(tracks), "kind": kind,
                     "captured": doc.get("captured"), "cover": doc.get("cover") or _big_art((tracks[0] if tracks else {}).get("img")),
                     "listens": sum(t.get("listens") or 0 for t in tracks) or None})
        notes.append(f"'{name}' {len(tracks)} (captured {str(doc.get('captured'))[:10]})")
    save_json(DATA / "meta" / "spotify-made-for-you.json", meta)
    return items, notes, "captured"


# ------------------------------------------------------------------ Optional poster and overview lookup (TMDB key)

def tmdb_enrich(cfg, say=print):
    """Posters, summaries, genres and wide backdrops from TMDB for films, series and anime (needs a free key).
    Results are cached per title in data/cache/tmdb.json and laid over the library by build_library()."""
    key = (cfg.get("tmdb") or {}).get("api_key")
    if not key:
        return 0
    from concurrent.futures import ThreadPoolExecutor
    from core import LIBRARY
    cache_path = DATA / "cache" / "tmdb.json"
    cache = load_json(cache_path, {}) or {}
    lib = load_json(LIBRARY, {}) or {}
    todo = [it for it in lib.get("items", []) if it["medium"] in ("movie", "tv", "anime") and (it["id"] not in cache or (cache[it["id"]] == {} and not it.get("poster")))]
    if not todo:
        return 0
    api = "https://api.themoviedb.org/3"
    img = "https://image.tmdb.org/t/p/"

    def get(path, **q):
        q["api_key"] = key
        return json.loads(http(f"{api}{path}?{urllib.parse.urlencode(q)}", timeout=25, retries=1))

    def look(it):
        kind = "movie" if it["medium"] == "movie" else "tv"
        hit = None
        try:
            if it["ids"].get("tmdb"):
                hit = get(f"/{kind}/{it['ids']['tmdb']}")
            elif it["ids"].get("imdb"):
                d = get(f"/find/{it['ids']['imdb']}", external_source="imdb_id")
                r = (d.get("movie_results") or []) + (d.get("tv_results") or [])
                if r:
                    kind = "movie" if d.get("movie_results") else "tv"
                    hit = get(f"/{kind}/{r[0]['id']}")
            if hit is None and it["medium"] != "anime":
                # Letterboxd files some series as films, and has no ids to go by: search both kinds by name and year
                from core import norm_title
                for kd in (kind, "tv" if kind == "movie" else "movie"):
                    q = {"query": it["title"]}
                    if it.get("year"):
                        q["year" if kd == "movie" else "first_air_date_year"] = it["year"]
                    r = [x for x in (get(f"/search/{kd}", **q).get("results") or [])
                         if norm_title(x.get("title") or x.get("name") or "") == norm_title(it["title"])]
                    if r:
                        kind = kd
                        hit = get(f"/{kd}/{r[0]['id']}")
                        break
        except RuntimeError:
            return it["id"], None  # try again next sync
        if not hit:
            return it["id"], {}
        return it["id"], {
            "tmdb": hit.get("id"), "kind": kind,
            "poster": img + "w500" + hit["poster_path"] if hit.get("poster_path") else None,
            "backdrop": img + "w1280" + hit["backdrop_path"] if hit.get("backdrop_path") else None,
            "overview": hit.get("overview") or None, "tagline": hit.get("tagline") or None,
            "genres": [g["name"] for g in hit.get("genres") or []],
            "runtime": hit.get("runtime") or ((hit.get("episode_run_time") or [None])[0]),
            "seasons": hit.get("number_of_seasons"), "episodes": hit.get("number_of_episodes"),
            "score": hit.get("vote_average"), "released": hit.get("release_date") or hit.get("first_air_date"),
        }

    done = 0
    with ThreadPoolExecutor(max_workers=8) as pool:
        for n, (iid, res) in enumerate(pool.map(look, todo), 1):
            if res is not None:
                cache[iid] = res
                done += 1
            if n % 50 == 0:
                save_json(cache_path, cache)
                say(f"  TMDB: {n} of {len(todo)} looked up")
    save_json(cache_path, cache)
    say(f"  TMDB: details for {sum(1 for i in todo if cache.get(i['id']))} of {len(todo)} titles")
    return done


CONNECTORS = {"simkl": simkl, "imdb": imdb, "letterboxd": letterboxd, "mal": mal, "anilist": anilist,
              "steam": steam, "steam_local": steam_local, "steam_wishlist": steam_wishlist, "epic": epic, "spotify": spotify, "spotify_top": spotify_top, "riot": riot,
              "duolingo": duolingo}
