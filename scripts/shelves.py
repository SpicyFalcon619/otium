"""Ready-made screens for the desktop app: one page per kind of thing, made of rows of small tiles, so the window never has to
hold the whole library.

A tile is flat text and numbers. A row's `shape` says how it is drawn: wide (16:9), tall (a cover), square (a record) or chip (a
genre). `more` is what "See all" opens: the question pages.listing() answers.
"""
from __future__ import annotations

import html
import json
import random
import re
import threading
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timezone

import art
import catalog
import covers
import images
import prefs
import world as W
from core import DATA, clean_title, load_json, save_json

MODES = ("home", *W.KINDS)
NAMES = {"movie": "Movies", "tv": "TV", "anime": "Anime", "game": "Games", "manga": "Manga", "book": "Books", "music": "Music", "learning": "Courses"}
ONE = {"movie": "Film", "tv": "Series", "anime": "Anime", "manga": "Manga", "game": "Game", "book": "Book", "music": "Track", "learning": "Course"}
MANY = {"movie": "films", "tv": "series", "anime": "anime", "manga": "manga", "game": "games", "book": "books", "music": "songs"}
DONE = {"movie": "Watched", "tv": "Watched", "anime": "Watched", "manga": "Read", "book": "Read", "game": "Finished"}
LOGOS = DATA / "cache" / "logos.json"
LOCK = threading.Lock()


def _cut(text, n=260):
    text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text or ""))).strip()
    return text if len(text) <= n else re.sub(r"\s+\S*$", "", text[:n - 1]) + "…"


def _line(*parts):
    return "  ·  ".join(str(p) for p in parts if p)


def one(it):
    """What to call it in a line: Film, Series, Game, or App and Add-on for what a shop files under games."""
    return (it.get("extra") or {}).get("what") or ONE.get(it["medium"], "")


def _app(ids, extra=None):
    return ids.get("steam") or (extra or {}).get("steam_app")


def _logo_key(medium, ids, extra=None):
    if medium == "game" and _app(ids, extra):
        return f"steam-{_app(ids, extra)}"
    if medium in ("movie", "tv") and ids.get("tmdb"):
        return f"tmdb-{medium}-{ids['tmdb']}"
    return None


def _steam_hero(app):
    return f"https://cdn.cloudflare.steamstatic.com/steam/apps/{app}/library_hero.jpg" if app else None


def _clean(t):
    return {k: v for k, v in t.items() if v not in (None, "", [], False) and not (isinstance(v, str) and W.BLANK in v)}


def from_card(c, **more):
    """Something you do not have, with the cover you chose for it."""
    return covers.wear_card(usual_card(c, **more), c)


def from_item(it, aired=None, **more):
    """Something in your library, with the cover you chose for it."""
    return covers.wear_item(usual_item(it, aired, **more), it)


def usual_card(c, **more):
    score = c.get("score") and (f"{round(c['score'] * 10)}% on Steam" if c.get("source") == "Steam" else f"{c['score']:.1f} on {c.get('source')}")
    ids, poster = c.get("ids") or {}, c.get("poster") or c.get("alt_poster")
    if c["medium"] == "game" and art.weak(poster):
        poster = art.cover(c["key"]) or c.get("alt_poster") or poster
    return _clean({"key": c["key"], "kind": c["medium"], "title": clean_title(c["title"]), "eyebrow": f"{ONE[c['medium']]} you don't have",
                   "meta": _line(c.get("year"), c.get("creator") if c["medium"] in ("music", "book") else ", ".join((c.get("genres") or [])[:2]), score),
                   "why": c.get("why"), "blurb": _cut(c.get("overview")), "poster": poster,
                   "wide": c.get("bd"), "back": c.get("bd"), "logo": _logo_key(c["medium"], ids) or (c["key"] if c["key"].startswith(("tmdb-", "steam-")) else None),
                   "hear": c["key"].split("-", 1)[1] if c["key"].startswith("deezer-") else None, "act": "plan", **more})


def usual_item(it, aired=None, **more):
    ex, ids, p = it.get("extra") or {}, it.get("ids") or {}, it.get("progress") or {}
    app = _app(ids, ex)
    counts = p.get("unit") in ("episodes", "chapters")
    total = ((aired or {}).get("n") if (aired or {}).get("ended") else None) or p.get("total") or (aired or {}).get("n")
    total = total if (total or 0) >= (p.get("done") or 0) else None          # a site that counts fewer than you have seen is no help
    out, act = {}, None
    hours = ex.get("playtime_hours")
    if counts and it["status"] in ("in_progress", "planned", "paused"):
        done, unit = p.get("done") or 0, "episode" if p["unit"] == "episodes" else "chapter"
        left = max(0, total - done) if total else None
        out = {"progress": round(done / total, 3) if total else 0, "next": done + 1,
               "sub": "Up to date" if left == 0 else f"{unit.capitalize()} {done + 1} of {total}" if total else f"{unit.capitalize()} {done + 1}"}
        act = "step" if left != 0 else None
    elif it["medium"] == "game" and hours:
        out = {"sub": f"{hours:g} h played" if hours < 10 else f"{hours:,.0f} h played"}
    rating = it.get("rating")
    return _clean({"id": it["id"], "kind": it["medium"], "title": it["title"], "eyebrow": f"{one(it)} in your library",
                   "meta": _line(ex.get("what"), it.get("year"), it.get("creator") if it["medium"] in ("music", "book") else ", ".join((it.get("genres") or [])[:2]), rating and f"You gave it {rating:g}"),
                   "blurb": _cut(ex.get("overview")), "poster": it.get("poster"), "wide": ex.get("backdrop") or ex.get("header"),
                   "back": ex.get("backdrop") or _steam_hero(app), "logo": _logo_key(it["medium"], ids, ex), "act": act,
                   "url": it.get("url"), "rated": rating, **out, **more})


def _going(t):
    return {**t, "eyebrow": t.get("sub") or "Carry on"}


HEAVY = ("blurb", "back", "logo", "meta", "why", "eyebrow", "act", "next", "url", "hear", "rated")      # only the big picture needs these


def slim(t, line=None):
    """What a tile on a shelf shows: a picture, a name and one line. The rest is read when it is opened."""
    out = {k: v for k, v in t.items() if k not in HEAVY}
    out["sub"] = t.get("sub") or line or t.get("meta") or ""
    out["poster"], out["wide"] = images.small(t.get("poster")), images.small(t.get("wide"), wide=True)
    return _clean(out)


def ask(**q):
    return urllib.parse.urlencode({k: v for k, v in q.items() if v})


def row(title, note, shape, tiles, n=24, more=None, least=1):
    tiles = tiles[:n]
    return _clean({"title": title, "note": note, "shape": shape, "tiles": [slim(t) for t in tiles], "more": more}) if len(tiles) >= least else None


def _spread(cards, n):
    """Best matches first, but not five of the same thing in a row."""
    out, seeds, by = [], {}, set()
    for c in sorted(cards, key=lambda c: -c["s"]):
        s = (c.get("because") or [None])[0]
        if (s and seeds.get(s, 0) >= 2) or (c["medium"] in ("music", "book") and c.get("creator") in by):
            continue
        seeds[s] = seeds.get(s, 0) + 1
        by.add(c.get("creator"))
        out.append(c)
        if len(out) >= n:
            break
    return out


def _when(iso):
    d = date.fromisoformat(iso)
    n = (d - date.today()).days
    return "Today" if n <= 0 else "Tomorrow" if n == 1 else d.strftime("%A") if n < 7 else f"{d.day} {d:%B}" + (f" {d.year}" if d.year != date.today().year else "")


def short(c):
    """The one line under a suggestion: the year and what others gave it."""
    if c["medium"] in ("music", "book"):
        return c.get("creator") or ""
    s = c.get("score")
    return _line(c.get("year"), s and (f"{round(s * 10)}%" if c.get("source") == "Steam" else f"{s:.1f}"))


def _hours(i):
    return (i.get("extra") or {}).get("playtime_hours") or 0


APPS = re.compile(r"^(?:wallpaper engine|discord|spotify|twinmotion|unreal engine|opera gx|n0va desktop|rpg maker|game ?maker|soundpad|3dmark|steamvr|blender|krita|aseprite|obs studio|lossless scaling|borderless gaming)\b", re.I)


def playable(i):
    """Epic files apps, gift packs and outfits under games as well. They stay in the full list, but nobody wants one of them suggested for tonight."""
    return i["medium"] != "game" or bool(_hours(i) or i.get("rating") or i["status"] == "planned" or ((i.get("genres") or i.get("year") or i.get("ids")) and not APPS.match(i["title"])))


def solid(c, prior=1500):
    """A rating that a handful of fans cannot push to the top."""
    v = c.get("votes") or 0
    return ((c.get("score") or 6) * v + 6.8 * prior) / (v + prior)


def last(i):
    return max((v for v in (i.get("dates") or {}).values() if v), default="")


class Page:
    """Everything one screen is made of. Rows are asked for in order, and a suggestion that was used is not used again below."""

    def __init__(self, lib, cards, daily, radar, no=(), on=None):
        self.no = no                            # what you turned down: in no row, also not in the general ones
        self.on = tuple(on or W.KINDS)          # the sections you use
        self.items = [i for i in lib.get("items") or [] if not i.get("hidden")]
        self.by_id, self.cards, self.daily = {i["id"]: i for i in self.items}, cards, daily
        self.radar = {**radar, "events": [e for e in radar.get("events") or [] if e.get("kind") and e.get("date")]}
        self.aired, self.meta, self.used, self.rows = radar.get("aired") or {}, lib.get("meta") or {}, set(), []

    def add(self, *a, **kw):
        r = row(*a, **kw)
        if r:
            self.rows.append(r)
        return bool(r)

    # ---- yours
    def known(self, words, *kinds):
        """Where suggestions come from, said only to somebody who has given them something to go by."""
        return words if sum(1 for i in self.items if i["medium"] in kinds and (_hours(i) if i["medium"] == "game" else i.get("rating") or i.get("favorite") or i["status"] == "completed")) >= 3 else ""

    def mine(self, kind, *status):
        kinds = (kind,) if isinstance(kind, str) else kind
        return sorted((i for i in self.items if i["medium"] in kinds and (not status or i["status"] in status)), key=last, reverse=True)

    def tile(self, i, **more):
        return from_item(i, self.aired.get(i["id"]), **more)

    def going(self, kind):
        return [_going(self.tile(i)) for i in self.mine(kind, "in_progress") if i["medium"] != "game"]

    def loved(self, kind):
        got = [i for i in self.mine(kind) if (i.get("rating") or 0) >= 9 or i.get("favorite")]
        return [self.tile(i, sub=f"You gave it {i['rating']:g}" if i.get("rating") else "One of your favourites") for i in sorted(got, key=lambda i: (i.get("rating") or 9, last(i)), reverse=True)]

    # ---- not yours yet
    def pool(self, kind, keep=lambda c: True, order=lambda c: -c["s"], n=24, spread=False, mark=True):
        got = [c for c in self.cards if c["medium"] == kind and c["key"] not in self.used and keep(c)]
        got = _spread(got, n) if spread else sorted(got, key=order)[:n]
        if mark:
            self.used |= {c["key"] for c in got}
        return got

    def new(self, title, note, kind, more=None, least=6, shape="tall", **kw):
        got = self.pool(kind, mark=False, **kw)
        if len(got) < least:
            return False
        self.used |= {c["key"] for c in got}
        return self.add(title, note, shape, [from_card(c, sub=short(c)) for c in got], more=more, n=40)

    def because(self, kind, n):
        """One row for each title you liked that led to enough others."""
        seeds: dict = {}
        for c in self.cards:
            if c["medium"] == kind and c["key"] not in self.used:
                for b in W.distinct(c.get("because"))[:3]:
                    seeds.setdefault(b, []).append(c)
        best = sorted((b for b in seeds if len(seeds[b]) >= 6), key=lambda b: -sum(c["s"] for c in sorted(seeds[b], key=lambda c: -c["s"])[:8]))[:n * 4]
        random.Random(date.today().isoformat() + kind).shuffle(best)       # another pair of favourites every day
        for b in best:
            if n and self.new(f"Because you {'listen to' if kind == 'music' else 'liked'} {b}", "", kind, keep=lambda c, b=b: b in (c.get("because") or []), shape="square" if kind == "music" else "tall"):
                n -= 1

    def genres(self, kind):
        """Genres that have enough in them, yours first."""
        n: dict = {}
        for c in self.cards:
            if c["medium"] == kind:
                for g in c.get("genres") or []:
                    n[g] = n.get(g, 0) + 1
        for i in self.items:
            if i["medium"] == kind and i["status"] != "dropped":
                for g in W.canon(i.get("genres")):
                    if g in n:
                        n[g] += 2
        return [g for g in sorted(n, key=lambda g: -n[g]) if n[g] >= 10]

    def chips(self, kind):
        if kind == "music":
            try:
                return [{"title": g["name"], "kind": kind, "wide": g["img"], "key": "genre-" + g["name"], "more": ask(kind=kind, src="all", genre=g["name"])} for g in catalog.music_genres()]
            except (RuntimeError, ValueError, KeyError):
                return []
        out, taken = [], set()
        for g in self.genres(kind)[:18]:
            face = next((c for c in sorted((c for c in self.cards if c["medium"] == kind and g in (c.get("genres") or [])[:2]), key=lambda c: -(c.get("votes") or 0)) if (c.get("bd") or c.get("poster")) and c["key"] not in taken), None)
            if face:
                taken.add(face["key"])
            out.append(_clean({"title": g, "kind": kind, "wide": face and (face.get("bd") or face.get("poster")), "key": "genre-" + g, "more": ask(kind=kind, src="all", genre=g)}))
        return out

    def tongues(self, kind):
        """Browse by language, that of where you are first."""
        out, taken = [], set()
        for l in list(dict.fromkeys([*catalog.spoken()[:3], *LANGS]))[:14]:
            name = catalog.TONGUES[l][0]
            face = next((c for c in sorted((c for c in self.cards if c["medium"] == kind and c.get("lang") == l and c["key"] not in taken), key=lambda c: -(c.get("votes") or 0)) if c.get("bd") or c.get("poster")), None)
            if face:
                taken.add(face["key"])
            out.append(_clean({"title": name, "kind": kind, "wide": face and (face.get("bd") or face.get("poster")), "key": "lang-" + l, "more": ask(kind=kind, src="all", lang=l)}))
        return out

    def top(self, kind, which, n=30):
        """What everyone is into. Yours are in it too, with a tick: this is the general list, not a suggestion."""
        name, cards = next(((name, cards) for w, name, cards in catalog.tops(kind) if w == which), (None, []))
        if which == "best" and kind in ("anime", "manga"):                         # five seasons of one show are not five of the best shows
            cards = W.one_each(cards)
        if not cards:
            return False
        self.have = getattr(self, "have", None) or W.Have({"items": self.items})
        tiles = []
        for at, c in enumerate(cards[:10 if which == "hot" else n], 1):
            mine = self.by_id.get(self.have.find(c))
            if not mine and c["key"] in self.no:
                continue                        # the others keep their true place
            t = {**from_item(mine), "mine": True} if mine else from_card(c)
            t.pop("progress", None)
            tiles.append({**t, "sub": short(c), **({"rank": at} if which == "hot" else {})})
        square = kind == "music"
        return self.add(name, "", "square" if square else "rank" if which == "hot" else "tall", tiles, n=n, more=ask(kind=kind, src="all", sort={"best": "best", "now": "new"}.get(which)))

    # ---- dates
    def soon(self, kinds):
        out, today = [], date.today().isoformat()
        for e in self.radar.get("events") or []:
            if e["kind"] not in kinds or e["date"] < today:
                continue
            if e.get("id") in self.by_id:
                t = from_item(self.by_id[e["id"]])
            elif (e.get("card") or {}).get("key") and e["card"]["key"] not in self.no:
                t = from_card(e["card"])
            else:
                continue
            t.pop("progress", None)
            out.append({**t, "sub": _line(_when(e["date"]), e.get("sub") if e.get("yours") and len(e.get("sub") or "") < 26 else None)})
        return out

    def next_parts(self, kinds):
        return [from_card(c, sub=f"After {c['after']}") for c in self.radar.get("unfinished") or [] if c.get("after") and c["medium"] in kinds and c.get("key") not in self.no]

    def free(self):
        now = datetime.now(timezone.utc).isoformat()
        return [_clean({"key": "free-" + f["title"], "kind": "game", "title": f["title"], "sub": "Free now" if f["when"] == "now" or f["from"] <= now else "Free from " + _when(f["from"][:10]).replace("Today", "today").replace("Tomorrow", "tomorrow"),
                        "poster": f.get("poster"), "wide": f.get("wide"), "link": f.get("url")}) for f in self.radar.get("free") or [] if "free-" + f["title"] not in self.no and f["until"] > now and not f.get("extra")]

    def deals(self):
        return [_clean({"id": d["id"], "kind": "game", "title": d["title"], "sub": f"{d['off']}% off, {d['price']}", "poster": from_item(self.by_id[d["id"]]).get("poster") if d["id"] in self.by_id else d.get("poster")}) for d in self.radar.get("deals") or []]


LANGS = ("hi", "ko", "ja", "es", "fr", "bn", "ta", "te", "zh", "it", "de", "tr", "ml", "pt", "fa", "th", "sv", "da")


def _screen_page(p, kind):
    many = MANY[kind]
    p.add("Carry on", "", "wide", p.going(kind), more=ask(kind=kind, src="mine", status="in_progress"))
    p.top(kind, "hot")
    p.new("Picked for you", p.known("from what you rate highly", kind), kind, spread=True, n=30, more=ask(kind=kind, src="find"))
    p.top(kind, "now")
    p.because(kind, 2)
    p.add("Browse by genre", "", "chip", p.chips(kind), least=4)
    if kind != "anime":
        for l in catalog.spoken()[:2]:
            p.new(f"{'Films' if kind == 'movie' else 'Series'} in {catalog.TONGUES[l][0]}", "", kind, keep=lambda c, l=l: c.get("lang") == l, order=lambda c: -solid(c, 60), more=ask(kind=kind, src="all", lang=l))
        p.add("Browse by language", "", "chip", p.tongues(kind), least=4)
    p.add("On your plan", "", "tall", [p.tile(i) for i in p.mine(kind, "planned")], n=30, more=ask(kind=kind, src="mine", status="planned"))
    gs = p.genres(kind)
    for g in gs[:3]:
        p.new(g, "", kind, keep=lambda c, g=g: g in (c.get("genres") or [])[:3], more=ask(kind=kind, src="all", genre=g))
    p.add("Coming up", "", "tall", p.soon((kind,)), n=30)
    p.top(kind, "best")
    p.new("Highest rated you haven't seen", "", kind, keep=lambda c: (c.get("votes") or 0) >= 800, order=lambda c: -solid(c), more=ask(kind=kind, src="all", sort="best"))
    p.add("Your favourites", "", "tall", p.loved(kind), more=ask(kind=kind, src="mine", fav=1))
    p.add("Never went on with", "the next part of something you finished", "tall", p.next_parts((kind,)))
    p.new({"movie": "Under a hundred minutes", "tv": "Short episodes and miniseries", "anime": "Done in a weekend"}[kind], "", kind, keep=lambda c: "short" in (c.get("tags") or []))
    for g in gs[3:7]:
        p.new(g, "", kind, keep=lambda c, g=g: g in (c.get("genres") or [])[:3], more=ask(kind=kind, src="all", genre=g))
    if kind != "anime":
        p.new("From other countries", "", kind, keep=lambda c: c.get("lang") not in (None, "en"))
        p.new("Before 2000", "", kind, keep=lambda c: (c.get("year") or 9999) < 2000, order=lambda c: -solid(c), more=ask(kind=kind, src="all", sort="best", decade=1990))
    p.new("Loved by the few who found them", "", kind, keep=lambda c: "gem" in (c.get("tags") or []))
    p.add("Lately finished", "", "tall", [p.tile(i, sub=f"You gave it {i['rating']:g}" if i.get("rating") else "Not rated yet") for i in p.mine(kind, "completed")], more=ask(kind=kind, src="mine", status="completed"))
    p.new("Something else entirely", f"{many} far from your usual", kind, keep=lambda c: "wild" in (c.get("tags") or []))


def _game_page(p):
    games = p.mine("game")
    played = sorted((i for i in games if _hours(i)), key=lambda i: -_hours(i))
    p.add("Lately played", "", "wide", [p.tile(i) for i in sorted((i for i in played if (i.get("dates") or {}).get("last")), key=lambda i: i["dates"]["last"], reverse=True)], n=12)
    p.top("game", "hot")
    p.new("Picked for you", p.known("from what you put hours into", "game"), "game", spread=True, n=30, more=ask(kind="game", src="find"))
    p.top("game", "now")
    p.add("Free to keep", "", "wide", p.free())
    p.add("Browse by genre", "", "chip", p.chips("game"), least=4)
    p.add("Most played", "", "tall", [p.tile(i) for i in played], more=ask(kind="game", src="mine", sort="time"))
    p.add("On your wishlist", "", "tall", [p.tile(i) for i in p.mine("game", "planned")], more=ask(kind="game", src="mine", status="planned"))
    p.add("On sale", "from your wishlist, US prices", "tall", p.deals())
    gs = [g for g in p.genres("game") if g not in ("Action", "Adventure")]
    for g in gs[:3]:
        p.new(g, "", "game", keep=lambda c, g=g: g in (c.get("genres") or [])[:4], more=ask(kind="game", src="all", genre=g))
    p.add("Coming up", "", "tall", p.soon(("game",)))
    idle = [i for i in games if not _hours(i) and i.get("poster") and i["status"] == "unknown" and playable(i)]
    random.Random(date.today().isoformat()).shuffle(idle)
    p.add("You own these", "and never launched them", "tall", [p.tile(i, sub=(i.get("extra") or {}).get("platform") or "Never launched") for i in idle], more=ask(kind="game", src="mine", status="idle"))
    p.top("game", "best")
    p.new("Best reviewed you don't have", "", "game", keep=lambda c: (c.get("votes") or 0) >= 5000, order=lambda c: -solid(c), more=ask(kind="game", src="all", sort="best"))
    for g in gs[3:7]:
        p.new(g, "", "game", keep=lambda c, g=g: g in (c.get("genres") or [])[:4], more=ask(kind="game", src="all", genre=g))
    p.new("Loved by the few who found them", "", "game", keep=lambda c: "gem" in (c.get("tags") or []))
    p.new("Something else entirely", "games far from your usual", "game", keep=lambda c: "wild" in (c.get("tags") or []))


def _read_page(p, kind):
    p.add("Carry on", "", "tall", p.going(kind), more=ask(kind=kind, src="mine", status="in_progress"))
    p.top(kind, "hot")
    p.new("Picked for you", p.known("from what you watch and rate", "anime", "manga") if kind == "manga" else "", kind, spread=True, n=30, more=ask(kind=kind, src="find"))
    p.because(kind, 2)
    p.add("Browse by genre", "", "chip", p.chips(kind), least=4)
    p.add("On your plan", "", "tall", [p.tile(i) for i in p.mine(kind, "planned")], more=ask(kind=kind, src="mine", status="planned"))
    if kind == "manga":
        p.new("Behind the anime you watched", "", kind, keep=lambda c: "source" in (c.get("tags") or []))
    gs = p.genres(kind)
    for g in gs[:4]:
        p.new(g, "", kind, keep=lambda c, g=g: g in (c.get("genres") or [])[:3], more=ask(kind=kind, src="all", genre=g))
    p.top(kind, "best")
    p.new("Highest rated you haven't read", "", kind, keep=lambda c: (c.get("votes") or 0) >= (100 if kind == "book" else 3000), order=lambda c: -solid(c), more=ask(kind=kind, src="all", sort="best"))
    p.add("Your favourites", "", "tall", p.loved(kind), more=ask(kind=kind, src="mine", fav=1))
    p.new("Short reads" if kind == "book" else "One evening", "", kind, keep=lambda c: "short" in (c.get("tags") or []))
    if kind == "manga":
        p.new("From Korea and China", "", kind, keep=lambda c: c.get("lang") in ("ko", "zh"))
    else:
        p.new("Written before 1980", "", kind, keep=lambda c: (c.get("year") or 9999) < 1980)
    for g in gs[4:8]:
        p.new(g, "", kind, keep=lambda c, g=g: g in (c.get("genres") or [])[:3], more=ask(kind=kind, src="all", genre=g))
    p.add("Read", "", "tall", [p.tile(i) for i in p.mine(kind, "completed")], more=ask(kind=kind, src="mine", status="completed"))
    p.new("Something else entirely", "", kind, keep=lambda c: "wild" in (c.get("tags") or []) or "gem" in (c.get("tags") or []))


def lists_of(p):
    """Your playlists: [(name without the site, the list name songs carry, cover, how many)]."""
    out = {}
    for group in ("spotify-made-for-you", "spotify-playlists"):
        for m in p.meta.get(group) or []:
            if m.get("list") and m["name"] != "Liked Songs":
                out.setdefault(m["list"], (m["name"], m["list"], m.get("cover"), m.get("tracks") or 0))
    return list(out.values())


def _music_page(p):
    songs = p.mine("music")
    rnd = random.Random(date.today().isoformat())
    named = lists_of(p)
    p.new("Songs for you", "from artists you don't have", "music", shape="square", spread=True, n=36, more=ask(kind="music", src="find"))
    for name, key, _, _ in [x for x in named if "Top Songs" in x[0] or x[0].startswith("Your Top")][:2]:
        got = [i for i in songs if key in ((i.get("extra") or {}).get("lists") or [])]
        p.add(name, "", "square", [p.tile(i) for i in got], n=30, more=ask(kind="music", src="mine", list=key))
    p.top("music", "hot")
    p.because("music", 3)
    p.add("Your playlists", "", "square", [_clean({"key": "list-" + key, "kind": "music", "title": name, "sub": f"{n} songs" if n else None, "poster": cover, "more": ask(kind="music", src="mine", list=key)}) for name, key, cover, n in named])
    p.add("Browse by genre", "", "chip", p.chips("music"), least=4)
    who: dict = {}
    for i in songs:
        for a in filter(None, (i.get("creator") or "").split(", ")):
            who.setdefault(a, []).append(i)
    p.add("Artists you keep most", "", "square", [_clean({"key": "artist-" + a, "kind": "music", "title": a, "sub": f"{len(who[a])} songs", "poster": next((i["poster"] for i in who[a] if i.get("poster")), None), "more": ask(kind="music", src="mine", artist=a)})
                                                  for a in sorted(who, key=lambda a: -len(who[a]))[:24] if len(who[a]) >= 3])
    liked = [i for i in songs if (i.get("extra") or {}).get("liked")]
    rnd.shuffle(liked)
    p.add("From your liked songs", "a new mix every day", "square", [p.tile(i) for i in liked], n=30, more=ask(kind="music", src="mine"))
    p.new("Loved by the few who found them", "", "music", shape="square", keep=lambda c: "gem" in (c.get("tags") or []))
    p.new("Music nobody near you listens to", "", "music", shape="square", keep=lambda c: "wild" in (c.get("tags") or []))
    p.new("Around your scenes", "from playlists that share your artists", "music", shape="square", keep=lambda c: "scene" in (c.get("tags") or []))


def _home_page(p, rows=None, off=()):
    """Your Home: the rows in your order, without the ones you switched off and without the sections you do not use."""
    everything = tuple(k for k in ("movie", "tv", "anime", "manga", "book") if k in p.on)

    def seven():
        cards = [c for c in p.daily.get("cards") or [] if c["key"] not in p.no and c["medium"] in p.on]
        p.add("Today's seven" if len(cards) == 7 else "Today's picks", "one of each kind, new every morning", "tall", [from_card(c, sub=ONE[c["medium"]]) for c in cards])
        p.used |= {c["key"] for c in cards}

    def yours(title, status, n):
        p.add(title, "", "tall", [p.tile(i, sub=_line(one(i), i.get("year"))) for i in p.mine(everything, status)], n=n)
    make = {"going": lambda: p.add("Carry on", "", "wide", p.going(everything)), "seven": seven, "tv-top": lambda: p.top("tv", "hot"), "movie-top": lambda: p.top("movie", "hot"),
            "soon": lambda: p.add("Coming up", "", "tall", p.soon(tuple(k for k in ("movie", "tv", "anime", "game") if k in p.on)), n=24),
            "plan": lambda: yours("On your plan", "planned", 30), "done": lambda: yours("Lately finished", "completed", 24), "free": lambda: p.add("Free to keep", "", "wide", p.free()),
            "next": lambda: p.add("Never went on with", "the next part of something you finished", "tall", p.next_parts(everything)),
            "sale": lambda: p.add("On sale", "from your wishlist, US prices", "tall", p.deals())}
    for key, title, kind in prefs.HOME:
        if key == kind:                         # "Films for you" and its sisters
            make[key] = lambda title=title, kind=kind: p.new(title, "", kind, spread=True, n=24, shape="square" if kind == "music" else "tall", more=ask(kind=kind, src="find"))
    needs = {key: kind for key, _, kind in prefs.HOME}
    for key in rows or prefs.ROWS:
        if key not in off and (not needs[key] or needs[key] in p.on):
            try:
                make[key]()
            except (KeyError, TypeError, ValueError, AttributeError) as e:         # one odd entry costs its own row, never the whole Home
                print(f"  home: the row {key} was left out ({type(e).__name__}: {e})")


def features(p, mode):
    """A few titles for the big picture at the top: what you are in the middle of first, then the strongest suggestions with wide art."""
    kinds = tuple(k for k in ("movie", "tv", "anime", "game") if k in p.on) or p.on[:1] if mode == "home" else (mode,)
    rnd, out = random.Random(date.today().isoformat() + mode), []
    for i in p.mine(kinds, "in_progress"):
        t = _going(p.tile(i))
        if t.get("back") and t.get("act") == "step" and len(out) < 2:
            out.append(t)
    if mode == "music":
        songs = _spread([c for c in p.cards if c["medium"] == "music" and W.BLANK not in (c.get("poster") or W.BLANK) and not images.missing(c["poster"])], 20)        # no empty stage
        rnd.shuffle(songs)
        return [from_card(c, eyebrow="A song for you") for c in songs[:5]]
    each = {k: [c for c in _spread([c for c in p.cards if c["medium"] == k], 24) if c.get("bd") or k in ("book", "manga") and c.get("poster") and not images.missing(c["poster"])] for k in kinds}
    for k in each:
        rnd.shuffle(each[k])
    while len(out) < 6 and any(each.values()):
        for k in kinds:
            if each[k] and len(out) < 6:
                out.append(from_card(each[k].pop(), eyebrow={"movie": "A film for you", "tv": "A series for you", "game": "A game for you", "book": "A book for you"}.get(k, f"{ONE[k]} for you")))
    return out


def counts(p, mode):
    """The shortcuts under the big picture: yours, in its parts, and everything there is."""
    if mode == "home":
        return []
    got = p.mine(mode)
    n = {s: sum(1 for i in got if i["status"] == s) for s in ("planned", "completed", "in_progress")}
    out = [("All " + NAMES[mode].lower() if mode != "tv" else "All TV", None, ask(kind=mode, src="all"))]
    if got:
        out.append(("Your " + MANY[mode], len(got), ask(kind=mode, src="mine")))
    if n["planned"]:
        out.append(("Wishlist" if mode == "game" else "On your plan", n["planned"], ask(kind=mode, src="mine", status="planned")))
    if n["completed"] and mode in DONE:
        out.append((DONE[mode], n["completed"], ask(kind=mode, src="mine", status="completed")))
    fav = len(p.loved(mode)) if mode != "music" else 0
    if fav:
        out.append(("Favourites", fav, ask(kind=mode, src="mine", fav=1)))
    return [_clean({"label": a, "n": b, "more": c}) for a, b, c in out]


def build(mode, lib, cards, daily, radar, no=(), on=None, rows=None, off=()):
    p = Page(lib, cards, daily, radar, no, on)
    {"home": lambda: _home_page(p, rows, off), "game": lambda: _game_page(p), "music": lambda: _music_page(p), "manga": lambda: _read_page(p, "manga"), "book": lambda: _read_page(p, "book")}.get(mode, lambda: _screen_page(p, mode))()
    big = [_clean({**t, "wide": images.small(t.get("wide") or t.get("back"), wide=True)}) for t in features(p, mode)]       # the little pictures under the big one
    return {"features": big, "counts": counts(p, mode), "rows": p.rows}


def find(key, radar_file):
    """The full card behind a tile's key, from the suggestion lists, today's picks or the calendar."""
    if not key:
        return None
    for kind in W.KINDS:
        c = ((load_json(W.pool_path(kind), {}) or {}).get("cards") or {}).get(key)
        if c:
            return c
    import me
    radar = load_json(radar_file, {}) or {}
    rest = (me.load().get("daily") or {}).get("cards", []) + (radar.get("unfinished") or []) + [e.get("card") or {} for e in radar.get("events") or []]
    return next((c for c in rest if c.get("key") == key), None)


def logo(key, tmdb_key):
    """The title drawn as its own artwork, when the catalogue has one. The answer is remembered, a missing one too."""
    known = load_json(LOGOS, {}) or {}
    if key in known:
        return known[key]
    url = None
    if key.startswith("steam-"):
        url = f"https://cdn.cloudflare.steamstatic.com/steam/apps/{int(key[6:])}/logo.png"
        try:
            with urllib.request.urlopen(urllib.request.Request(url, method="HEAD", headers={"User-Agent": "Mozilla/5.0 (personal tracker)"}), timeout=10):
                pass
        except urllib.error.HTTPError:
            url = None
    elif key.startswith("tmdb-") and tmdb_key:
        _, kind, tid = key.split("-", 2)
        art = [a for a in W.tmdb_get(f"{kind}/{int(tid)}/images", tmdb_key, include_image_language="en").get("logos") or [] if a["file_path"].endswith(".png")]
        best = max(art, key=lambda a: (a.get("vote_average") or 0, a.get("width") or 0), default=None)
        url = best and "https://image.tmdb.org/t/p/w500" + best["file_path"]
    else:
        return None
    with LOCK:
        known = load_json(LOGOS, {}) or {}
        known[key] = url
        save_json(LOGOS, known)
    return url
