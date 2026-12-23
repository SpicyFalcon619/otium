"""The Lounge: the shuffle that picks something for you, and three small games.

The shuffle draws from your plan, from what you do not have yet, or from what you loved before, by kind, genre and mood, and does not come back with the same title for a while.
"This or that" lets sixteen of your titles meet until one is left. "Guess it" shows a scene that gets clearer each time you ask, "Guess the song" plays a
second of one, then more. Both ask about titles you know, about ones you have not seen or heard, or about any.
Best scores and winners are kept in data/fun.json. Nothing here changes your library or is sent anywhere.
"""
from __future__ import annotations

import math
import random
import re
import threading
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import catalog
import covers
import lookup
import pages
import shelves as S
import tunes
import world as W
from core import DATA, load_side, norm_title, save_json

FILE = DATA / "fun.json"
LOCK = threading.Lock()
REEL = 30                       # covers on the reel, the picked one near its end
STOP = 25                       # where the reel stops
FROM = ("plan", "new", "again")
ROUNDS = 10
SCREEN = ("movie", "tv", "anime", "game")          # what has scenes to guess from
WORTH = 5                       # points for an answer given at once
WHOSE = ("known", "new", "all")                    # what the games ask about: titles you know, ones you do not, or any
FAMOUS = 140                    # so many of the best known titles of a kind can be asked about when you have not seen them
COPY = re.compile(r"instrumental|karaoke|lo-?fi|slowed|sped up|reverb|remix|jhankar|unwind|tribute|\bcover\b|\blive\b|\d+ ?d audio", re.I)        # another take of a song is no fair question

# A mood is a few genres. A title has it when one of its first three genres is among them and none of those that spoil it.
MOODS = {
    "light": ("Light", {"Comedy", "Family", "Slice of Life", "Relaxing", "Sports", "Puzzle"}, {"Horror", "Thriller", "Crime", "War"}),
    "tense": ("Tense", {"Thriller", "Crime", "Horror", "Mystery", "Stealth", "Survival"}, set()),
    "big": ("Big", {"Action", "Adventure", "Sci-Fi", "Fantasy", "Open World", "RPG"}, set()),
    "moving": ("Moving", {"Drama", "Romance", "Story Rich"}, {"Horror"}),
    "strange": ("Strange", {"Psychological", "Supernatural", "Atmospheric", "Roguelike", "Mystery"}, set()),
    "real": ("Real", {"Documentary", "History", "War", "Biography", "Ideas"}, set()),
}


def _load():
    d = load_side(FILE, {})
    return d if isinstance(d, dict) else {}


def _change(fn):
    with LOCK:
        d = _load()
        out = fn(d)
        save_json(FILE, d)
        return out


def fits(genres, mood):
    if mood not in MOODS:
        return True
    _, good, bad = MOODS[mood]
    first = set(W.canon(genres)[:3])
    return bool(first & good) and not first & bad


def _genres(x, songs):
    """What a title of any kind is, as the shuffle's list of genres counts it. Songs have the kinds of their artist."""
    return tunes.of(x, songs) if x["medium"] == "music" else W.canon(x.get("genres"))[:4]


def _items(lib, kinds):
    return [i for i in lib["items"] if i["medium"] in kinds and not i.get("hidden") and S.playable(i)]


def _day(iso):
    d = date.fromisoformat(iso[:10])
    return f"{d.day} {d:%B} {d.year}"


# ------------------------------------------------------------------ the shuffle

def _why(i, source):
    """One true sentence about why this is in the draw."""
    d, hours = i.get("dates") or {}, S._hours(i)
    if source == "again":
        gave = f"You gave it {i['rating']:g}" if i.get("rating") else "One of your favourites" if i.get("favorite") else f"{hours:,.0f} hours well spent" if hours else "One of yours"
        return gave + (f" in {d['finished'][:4]}" if d.get("finished") and i.get("rating") and d["finished"][:4] != str(date.today().year) else "")
    if i["medium"] == "game" and i["status"] != "planned":
        return f"Yours since {_day(d['added'])}, never started" if d.get("added") else "Yours, never started"
    return ("On your wishlist" if i["medium"] == "game" else "On your plan") + (f" since {_day(d['added'])}" if d.get("added") else "")


def _coming(radar):
    """Library titles that are not out yet, so they are no answer for tonight."""
    today = date.today().isoformat()
    return {e.get("id") for e in (radar or {}).get("events") or [] if e.get("kind") in ("movie", "game") and (e.get("date") or "") > today}


def _draw(source, kinds, mood, lib, cards, radar=None):
    """Everything that could come out: (name, kind, weight, make the tile, genres)."""
    out, songs = [], tunes.shelves() if "music" in kinds else {}
    if source == "new":
        for c in cards():
            if c["medium"] in kinds and (c.get("poster") or c.get("alt_poster")) and not c.get("soon") and (c.get("date") or "")[:10] <= date.today().isoformat() and fits(c.get("genres"), mood):
                out.append((c["key"], c["medium"], math.exp(0.9 * max(-2.0, min(4.0, c.get("s") or 0))), lambda c=c, **m: S.from_card(c, **m), _genres(c, songs)))
        return out
    late, year = _coming(radar), date.today().year
    for i in _items(lib, kinds):
        if not fits(i.get("genres"), mood):
            continue
        if source == "plan":
            idle = i["medium"] == "game" and i["status"] in ("unknown", "planned") and not S._hours(i)
            if not (idle or i["status"] == "planned") or i["id"] in late or int(i.get("year") or 0) > year:
                continue
            weight = 1.0
        else:
            if not (i["status"] == "saved" or (i.get("rating") or 0) >= 8 or i.get("favorite") or S._hours(i) >= 10) or i["status"] == "planned":
                continue
            weight = 1 + max(0, (i.get("rating") or 8) - 8)
        out.append((i["id"], i["medium"], weight, lambda i=i, **m: S.from_item(i, why=_why(i, source), **m), _genres(i, songs)))
    return out


def _choices(pool):
    """The genres in the draw, the most common first, each with how many titles it would leave."""
    many: dict = {}
    for p in pool:
        for g in p[4]:
            many[g] = many.get(g, 0) + 1
    return [{"value": g, "label": f"{g} ({many[g]:,})"} for g in sorted(many, key=lambda g: (-many[g], g))]


def _fair(pool, n):
    """n different ones. Every section gets its turn: 400 games must not drown 40 films."""
    many: dict = {}
    for p in pool:
        many[p[1]] = many.get(p[1], 0) + p[2]
    left = [(p, p[2] / many[p[1]] ** 0.7) for p in pool]
    # Drawing without putting back, by weight (Efraimidis and Spirakis)
    return [p for p, _ in sorted(left, key=lambda x: -math.log(max(random.random(), 1e-12)) / x[1])[:n]]


def _nothing(source, kind, mood, genre=""):
    many = S.MANY.get(kind, "titles")
    if genre:
        return f"There is no {genre} among these {many}. Choose another genre."
    if mood:
        return f"None of these {many} fit that mood. Try another one."
    if source == "plan":
        return f"There are no {many} on your plan yet." if kind else "Your plan is empty. Add a few titles, or let it pick something new."
    if source == "again":
        return f"You have not rated any {many} 8 or higher yet." if kind != "music" else "There are no songs in your library yet."
    return "Suggestions are still being gathered. Try again in a minute."


def spin(q, lib, cards, on, radar=None, listing=None):
    """One draw: the covers that fly past, and the one it stops at."""
    source, mood = q.get("from") if q.get("from") in FROM else "plan", q.get("mood") if q.get("mood") in MOODS else ""
    kind = q.get("kind") if q.get("kind") in on else ""
    kinds = (kind,) if kind else tuple(k for k in on if k != "music")          # songs have square covers, so they get a reel of their own
    if q.get("list") and listing:
        return _from_list(q["list"], lib, listing)
    pool, genre = _draw(source, kinds, mood, lib, cards, radar), q.get("genre") or ""
    genres = _choices(pool)
    pool = [p for p in pool if not genre or genre in p[4]]
    if not pool:
        return {"tiles": [], "count": 0, "genres": genres, "empty": _nothing(source, kind, mood, genre)}
    old = _load().get("spun") or []
    skip = set(old[-min(40, len(pool) * 2 // 3):]) if len(pool) > 2 else set()
    fresh = [p for p in pool if p[0] not in skip] or pool
    pick = _fair(fresh, 1)[0]
    _change(lambda d: d.update(spun=([x for x in d.get("spun") or [] if x != pick[0]] + [pick[0]])[-60:]))
    others, tile = [p for p in _fair(pool, REEL) if p[0] != pick[0]], pick[3]()
    if tile.get("why", "").startswith("You gave it"):                # said once, not twice
        tile["meta"] = S._line(*(part for part in tile["meta"].split("  ·  ") if not part.startswith("You gave it")))
    return {**_reel([p[3]() for p in others], tile, len(pool), "square" if kind == "music" else "tall"), "genres": genres}


def _reel(others, pick, count, shape):
    """The picked one at its place, the rest around it. With few titles they come round again."""
    row, bare = [], S.slim(pick)
    for n in range(REEL):
        row.append(bare if n == STOP or not others else S.slim(others[n % len(others)]))
    return {"tiles": row, "at": STOP, "pick": pick, "count": count, "shape": shape}


def _from_list(ask, lib, listing):
    """Out of exactly the list on the screen, with its filters."""
    q = dict(urllib.parse.parse_qsl(ask))
    q.update(page="1", pages="40" if (q.get("src") or "mine") == "mine" else "1")
    got = listing(q)
    tiles = [t for t in got["tiles"] if t.get("id") or t.get("key")]
    if not tiles:
        return {"tiles": [], "count": 0, "empty": "This list is empty."}
    pick, by_id, why = random.choice(tiles), {i["id"]: i for i in lib["items"]}, f"Out of {len(tiles)} in “{got['title']}”"
    if pick.get("id") in by_id:
        whole = S.from_item(by_id[pick["id"]], why=why)
    else:
        whole = {**pick, "why": why}
        try:
            c = pages.card(pick["key"])
            whole = S.from_card(c, why=why) if c else whole
        except (RuntimeError, ValueError, KeyError, TypeError):
            pass
    rest = [t for t in random.sample(tiles, min(REEL, len(tiles))) if (t.get("id"), t.get("key")) != (pick.get("id"), pick.get("key"))]
    return _reel(rest, whole, len(tiles), got["shape"])


# ------------------------------------------------------------------ this or that

def _loved(lib, kind):
    """Titles you know well enough to choose between, the best liked first."""
    def know(i):
        return i["status"] in ("completed", "saved", "in_progress") or i.get("rating") or i.get("favorite") or S._hours(i) >= 1
    got = [i for i in _items(lib, (kind,)) if i.get("poster") and know(i)]
    return sorted(got, key=lambda i: ((i.get("rating") or 7) + (1 if i.get("favorite") else 0) + min(2.0, S._hours(i) / 40), random.random()), reverse=True)


def duel(q, lib, on):
    kind = q.get("kind") if q.get("kind") in on else next((k for k in on if len(_loved(lib, k)) >= 8), "")
    known = _loved(lib, kind) if kind else []
    n = 16 if len(known) >= 16 else 8 if len(known) >= 8 else 4 if len(known) >= 4 else 0
    if not n:
        return {"tiles": [], "count": 0, "empty": f"This needs at least four {S.MANY.get(kind, 'titles')} you know. Rate or finish a few more."}
    some = random.sample(known[:max(n, 60)], n)
    return {"tiles": [{**S.slim(S.from_item(i)), "sub": S._line(i.get("year"), i.get("rating") and f"You gave it {i['rating']:g}") or i.get("creator") or ""} for i in some], "count": len(known), "shape": "square" if kind == "music" else "tall", "kind": kind}


# ------------------------------------------------------------------ guess it, guess the song

def _known(lib, kind):
    return [i for i in _items(lib, (kind,)) if i["status"] in ("completed", "in_progress", "paused", "saved") or i.get("rating") or S._hours(i) >= 0.5]


def _famous(kind):
    """The titles most people have heard of, from the charts and from what was gathered for the suggestions."""
    if kind == "music":                              # what is suggested to you is what few know, so it is no help here
        songs = [c for c in covers._calm(catalog.hits) or [] if not COPY.search(c["title"])]
        if len(songs) >= 40:
            return songs
    pool = ((lookup.load_json(W.pool_path(kind), {}) or {}).get("cards") or {}).values()
    all_ = {c["key"]: c for c in [*pool, *(c for _, _, cards in catalog.tops(kind) for c in cards)] if not c.get("soon") and (c.get("date") or "")[:10] <= date.today().isoformat() and not (kind == "music" and COPY.search(c["title"]))}
    return sorted(all_.values(), key=lambda c: -(c.get("votes") or 0))[:FAMOUS]


def _of_card(c, kind):
    return {"key": c["key"], "it": None, "card": c, "kind": kind, "title": c["title"], "genres": c.get("genres") or [], "year": c.get("year"), "by": c.get("creator") or "", "bd": c.get("bd"), "poster": c.get("poster")}


def _of_item(i, kind):
    return {"key": lookup.key_for(i), "it": i, "kind": kind, "title": i["title"], "genres": W.canon(i.get("genres")), "year": i.get("year"), "by": i.get("creator") or "", "bd": (i.get("extra") or {}).get("backdrop"), "poster": i.get("poster")}


def _asked(kinds, lib, whose="known", most=0):
    """What can be asked about. Titles you know are filled up with the best known ones of all when they are few. New ones are the
    charts, and what you plan to see, without everything you know. With songs, `most` holds back a library that would drown the charts."""
    out = []
    for k in kinds:
        known = _known(lib, k)
        mine = [_of_item(i, k) for i in known]
        if whose != "known" or len(mine) < 24:
            sure = {norm_title(m["title"]) for m in mine}
            have, fresh = set(sure), []
            for i in _items(lib, (k,)) if whose != "known" else ():
                if i["status"] == "planned" and i.get("poster") and norm_title(i["title"]) not in have:
                    have.add(norm_title(i["title"]))
                    fresh.append(_of_item(i, k))
            for c in _famous(k):
                if norm_title(c["title"]) not in have:
                    have.add(norm_title(c["title"]))
                    fresh.append(_of_card(c, k))
            if whose == "all" and most and len(mine) > most:
                mine = random.sample(mine, most)
            mine = fresh if whose == "new" else mine + fresh
        out += mine
    return out


def _whose(q):
    return q.get("whose") if q.get("whose") in WHOSE else "known"


def _alike(a, b):
    """Parts of one series, or one song twice: no fair choice next to each other."""
    x, y = (norm_title(t["title"]) or t["title"].lower() for t in (a, b))            # a name in another script has no plain form
    long = [{w for w in t.split() if len(w) > 4} for t in (x, y)]
    if len(min(x, y, key=len)) > 4 and (f" {x} " in f" {y} " or f" {y} " in f" {x} ") or len(long[0] & long[1]) > 1:          # "Haikyuu!!" and the films of it
        return True
    x, y = (re.sub(r"\s*(?:\d+|season|part|[ivx]+)\b.*", "", t).strip() or t for t in (x, y))
    return x == y or len(min(x, y, key=len)) > 4 and (x.startswith(y) or y.startswith(x)) or min(len(x), len(y)) > 8 and x.split()[:2] == y.split()[:2] and len(x.split()) > 2


def _answers(right, all_):
    """Four names: the right one and three that could be it."""
    def near(o):
        return len(set(o["genres"]) & set(right["genres"])) * 0.6 - abs(int(o.get("year") or 2015) - int(right.get("year") or 2015)) / 15 + random.random() * 2
    out = [right]
    for o in sorted((o for o in all_ if o is not right and o["kind"] == right["kind"]), key=near, reverse=True):
        if not any(_alike(o, a) for a in out):
            out.append(o)
        if len(out) == 4:
            break
    random.shuffle(out)
    return out if len(out) == 4 else []


def _still(x, tmdb_key, shop):
    """A scene without a name in it."""
    ids = ((x["it"] or x.get("card") or {}).get("ids") or {})
    if x["kind"] == "game":
        shots = shop.get(str((x["key"] or "").removeprefix("steam-")))
        if shots:
            return random.choice(shots[:8])
        return None if "header" in (x["bd"] or "header") else x["bd"]
    if tmdb_key:
        at = covers._calm(covers._find_tmdb, x["it"], x.get("card"), tmdb_key) if x["kind"] == "anime" else (x["kind"], ids["tmdb"]) if ids.get("tmdb") else None
        got = covers._calm(W.tmdb_get, f"{at[0]}/{at[1]}/images", tmdb_key) if at else None
        pics = [p for p in (got or {}).get("backdrops") or [] if not p.get("iso_639_1")]
        if pics:
            return W.TIMG + "w1280" + random.choice(sorted(pics, key=lambda p: -(p.get("vote_average") or 0))[:8])["file_path"]
    return re.sub(r"/t/p/\w+/", "/t/p/w1280/", x["bd"]) if x["bd"] else None


def _banners(rows):
    """The wide drawing AniList has for an anime, for all of them in one question."""
    ids = [int(x["key"].split("-")[1]) for x in rows if (x["key"] or "").startswith("anilist-") and not x["bd"]]
    got = covers._calm(W.al_query, "query($i:[Int]){Page(perPage:50){media(id_in:$i,type:ANIME){id bannerImage}}}", {"i": ids[:50]}) if ids else None
    return {f"anilist-{m['id']}": m["bannerImage"] for m in ((got or {}).get("Page") or {}).get("media") or [] if m.get("bannerImage")}


def _shop(rows):
    """Scenes of all the games at once. Only what the shop shows to everybody."""
    apps = [x["key"].removeprefix("steam-") for x in rows if (x["key"] or "").startswith("steam-")]
    if not apps:
        return {}
    got = covers._calm(W.steam_items, apps) or []
    return {str(x["appid"]): [W.ASSET + re.sub(r"\.jpg(?=\?|$)", ".1920x1080.jpg", s["filename"]) for s in sorted((x.get("screenshots") or {}).get("all_ages_screenshots") or [], key=lambda s: s.get("ordinal") or 0) if s.get("filename")] for x in got}


def _tile(x):
    return S.slim(S.from_item(x["it"]) if x["it"] else S.from_card(x["card"]))


def _name(a):
    """A song without "(2007 Remastered Version)" behind it, which is no help and hardly fits."""
    return a["title"] if a["kind"] != "music" else re.sub(r"\s*[(\[][^)\]]*[)\]]\s*$|\s+-\s.*$", "", a["title"]).strip() or a["title"]


def _pair(names):
    return [{"title": _name(a), "sub": a["by"] if a["kind"] == "music" else str(a.get("year") or "")} for a in names]


def quiz(q, lib, on, tmdb_key):
    kinds = tuple(k for k in ((q["kind"],) if q.get("kind") in SCREEN else SCREEN) if k in on)
    whose = _whose(q)
    pool = [x for x in _asked(kinds, lib, whose) if x["key"] or x["bd"]]
    if len(pool) < 8:
        return {"rounds": [], "empty": "The charts are still being gathered. Try again in a minute." if whose == "new" else "This needs a few films, series, anime or games you know. Mark some as watched or finished first."}
    old = set((_load().get("asked") or [])[-min(60, len(pool) // 2):])
    many: dict = {}
    for x in pool:
        many[x["kind"]] = many.get(x["kind"], 0) + 1
    # A few more than needed, because not everything has a scene. What was asked lately comes last.
    some = sorted(pool, key=lambda x: (x["title"] in old, -math.log(max(random.random(), 1e-12)) * many[x["kind"]] ** 0.7))[:ROUNDS + 8]
    with ThreadPoolExecutor(6) as at_once:
        shop, wide = (at_once.submit(fn, [x for x in some if x["kind"] == k]) for fn, k in ((_shop, "game"), (_banners, "anime")))
        shop, wide = shop.result(), wide.result()
        for x in some:
            x["bd"] = x["bd"] or wide.get(x["key"])
        scenes = list(at_once.map(lambda x: _still(x, tmdb_key, shop), some))
    out = []
    for x, scene in zip(some, scenes):
        names = _answers(x, pool) if scene and len(out) < ROUNDS else []
        if names:
            out.append({"picture": scene, "answers": _pair(names), "right": names.index(x), "tile": _tile(x)})
    return _handed(out, some, "No scenes could be found just now. Check your connection and try again.")


def _handed(rounds, some, empty):
    if len(rounds) < 3:
        return {"rounds": [], "empty": empty}
    names = [r["tile"]["title"] for r in rounds]
    _change(lambda d: d.update(asked=((d.get("asked") or []) + names)[-120:]))
    return {"rounds": rounds}


def _hear(x):
    """The number of a song on Deezer, when thirty seconds of it can be heard there."""
    key = x["key"]
    if not key and x["it"]:
        key, asked = lookup.found(x["it"])
        if not key and not asked:
            key = covers._calm(lookup.seek, x["it"], None)
    n = key.removeprefix("deezer-") if key and key.startswith("deezer-") else None
    return n if n and covers._calm(lookup.preview, n) else None


def songs(q, lib):
    whose, mine = _whose(q), _known(lib, "music")
    liked = [i for i in mine if (i.get("extra") or {}).get("liked")]
    pool = _asked(("music",), {"items": liked if whose == "known" and len(liked) >= 60 else mine}, whose, 120)
    if len(pool) < 8:
        return {"rounds": [], "empty": "The charts are still being gathered. Try again in a minute." if whose == "new" else "This needs a few songs. Connect Spotify first, or add some songs you like."}
    old = set((_load().get("asked") or [])[-min(60, len(pool) // 2):])
    some, who = [], set()
    for x in sorted(pool, key=lambda x: (x["title"] in old, random.random())):      # ten different artists
        first = norm_title(x["by"].split(",")[0])
        if first not in who:
            who.add(first)
            some.append(x)
        if len(some) == ROUNDS + 6:
            break
    with ThreadPoolExecutor(8) as at_once:
        heard = list(at_once.map(_hear, some))
    out = []
    for x, n in zip(some, heard):
        names = _answers(x, pool) if n and len(out) < ROUNDS else []
        if names:
            out.append({"hear": n, "answers": _pair(names), "right": names.index(x), "tile": _tile(x)})
    return _handed(out, some, "The songs could not be fetched just now. Check your connection and try again.")


# ------------------------------------------------------------------ what is kept

def _faces(lib, on):
    """What the three cards show: two of your favourites, a scene, and a record. Others every day."""
    luck = random.Random(date.today().toordinal())
    kind = next((k for k in on if k != "music" and len(_loved(lib, k)) >= 4), None)
    two = luck.sample(sorted(_loved(lib, kind)[:20], key=lambda i: i["id"]), 2) if kind else []
    scenes = sorted((i for k in on if k in ("movie", "tv") for i in _loved(lib, k)[:30] if (i.get("extra") or {}).get("backdrop")), key=lambda i: i["id"])
    songs_ = sorted((i for i in _items(lib, ("music",)) if i.get("poster")), key=lambda i: i["id"])
    return {"two": [S.images.small(S.from_item(i)["poster"]) for i in two], "scene": luck.choice(scenes)["extra"]["backdrop"] if scenes else "", "record": luck.choice(songs_)["poster"] if songs_ else ""}


def front(lib, on):
    """The section itself: what can be played with, the best scores, and the winners so far."""
    d, by_id = _load(), {i["id"]: i for i in lib["items"] if not i.get("hidden")}
    won = [{**S.slim(S.from_item(by_id[c["id"]])), "sub": S._line(S.NAMES.get(c.get("kind"), ""), f"{date.fromisoformat(c['at']).day} {date.fromisoformat(c['at']):%B}")} for c in d.get("champions") or [] if c.get("id") in by_id]
    best = d.get("best") or {}
    return {"kinds": [{"value": k, "label": S.NAMES[k]} for k in on], "moods": [{"value": k, "label": v[0]} for k, v in MOODS.items()],
            "duel": [{"value": k, "label": S.NAMES[k]} for k in on if len(_loved(lib, k)) >= 4],
            "guess": [{"value": k, "label": S.NAMES[k]} for k in on if k in SCREEN and (len(_known(lib, k)) >= 8 or catalog.tops(k))],
            "best": best.get("guess") or 0, "best_song": best.get("song") or 0, "songs": len(_known(lib, "music")) >= 8 or bool(catalog.tops("music")), "winners": won[:24], **_faces(lib, on)}


def keep(b):
    """A finished game. A score is only kept when it is better than the best so far."""
    def go(d):
        if b.get("op") == "score" and b.get("game") in ("guess", "song"):
            n, best = max(0, min(ROUNDS * WORTH, int(b.get("n") or 0))), d.setdefault("best", {})
            was = best.get(b["game"]) or 0
            best[b["game"]] = max(n, was)
            return {"ok": True, "best": best[b["game"]], "record": n > was}
        if b.get("op") == "winner" and b.get("id"):
            old = [c for c in d.get("champions") or [] if c.get("id") != b["id"]]
            d["champions"] = [{"id": b["id"], "kind": b.get("kind"), "at": date.today().isoformat()}, *old][:60]
            return {"ok": True}
        return {"error": "unknown"}
    return _change(go)
