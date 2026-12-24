"""Covers for what the main sources left without one, or with only a wide or poor picture.

A cover is taken only when the name is the same (and, for films, the year fits). Order: Steam's own tall cover, GOG's, then the
lead picture of the Wikipedia article about that very game, film or series. Editions, packs and gifts ("Grand Theft Auto V: Premium
Edition") borrow the cover of the game they belong to. What is still without one gets a drawn cover in the app, never a guess.
Results are kept per library item in data/cache/art.json and laid over the library by build_library().
"""
from __future__ import annotations

import json
import re
import threading
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

from core import DATA, LIBRARY, build_library, clean_title, load_json, norm_title, save_json

FORM = 6                    # goes up when the search gets better, so that everything is looked for again
AGAIN = 30 * 86400          # what was not found is looked for again after a month: new games get their cover late
KINDS = ("game", "movie", "tv", "anime")
SMALL = r"(?:the|a|standard|premium|definitive|deluxe|complete|enhanced|ultimate|gold|goty|game of the year|legendary|anniversary|epic|classic|digital|special|founder'?s|collector'?s|director'?s|final|free|open|starter|welcome|desktop|year \d+|\d+ year|season \w+)"
LAST = r"(?:edition|bundle|pack|collection|celebration|beta|access|upgrade|cut|gift|offer|bonus|goty|complete|kit|set|soundtrack|game of the year|redux|enhanced)"
TAIL = re.compile(rf"[\s:–—-]+(?:{SMALL}\s+)*{LAST}\s*$", re.I)
PIECE = re.compile(r"\b(?:bundle|pack|gift|offer|bonus|kit|set|soundtrack)\s*$", re.I)
POOR = re.compile(r"\.svg|logo|icon|screenshot|gameplay|wordmark", re.I)
WIKI = "https://en.wikipedia.org/w/api.php?format=json&action=query&"
WORD = {"game": ["{} (video game)"], "movie": ["{} ({} film)", "{} (film)"], "tv": ["{} (TV series)", "{} ({} TV series)"], "anime": ["{} (TV series)"]}


def weak(url):
    """No cover, or only the wide store picture, which a tall tile has to cut and stretch, or that same one with a smear above and below."""
    return not url or "/header" in url or "capsule_" in url or "/portrait.png" in url


def names(title, owned=()):
    """The names a cover may be filed under, the exact one first. `owned`: other games of yours, for packs without a dash."""
    out = [title, re.sub(r"\s*\([^)]*\)", "", title).strip()]
    cut = TAIL.sub("", out[1]).strip(" :–—-")
    out.append(cut)
    if PIECE.search(title):
        words = title.split()
        out += [" ".join(words[:n]).strip(" :–—-") for n in range(len(words) - 1, 0, -1) if norm_title(" ".join(words[:n])) in owned]
    for t in (out[1], cut):
        head = re.split(r"\s+[-–—]\s+|:\s+", t)[0].strip()
        if len(head) > 2:
            out.append(head)
    return [t for n, t in enumerate(out) if t and norm_title(t) not in {norm_title(x) for x in out[:n]}]


PAUSE = 600
A_MINUTE = 60                # it allows more to a program that says who it is (core.agent), but nobody is waiting for these
ASKED: list = []
SHUT = {"until": 0.0}       # Wikipedia turned us away: leave it alone for a while, what is missing is looked for at the next sync


def _ask(http, **kw):
    if time.time() < SHUT["until"]:
        raise RuntimeError("Wikipedia asked for a pause")
    url = WIKI + urllib.parse.urlencode({"prop": "pageimages|description|extracts", "piprop": "thumbnail|name", "pithumbsize": 500, "pilicense": "any", "exintro": 1, "explaintext": 1, "exlimit": 20, **kw})
    for more in (True, True, False):
        ASKED[:] = [t for t in ASKED if time.time() - t < 60]
        if len(ASKED) >= A_MINUTE:          # nobody is waiting for this, so it goes as slowly as Wikipedia likes it
            time.sleep(max(0, 60.5 - (time.time() - ASKED[-A_MINUTE])))
        ASKED.append(time.time())
        try:
            return json.loads(http(url, retries=0)).get("query") or {}
        except RuntimeError as e:
            if "429" not in str(e) or not more:
                SHUT["until"] = time.time() + PAUSE
                raise
            time.sleep(20)                  # something else on this line asks it too


def _fits(page, medium, year):
    from catalog import wiki_kind
    says = page.get("description") or ""
    kind = wiki_kind(says) or ("movie" if re.search(r"mockumentary|documentary", says, re.I) else None)
    if kind != medium and not (medium == "anime" and kind in ("tv", "movie") and "anime" in says.lower()):
        return False
    when = re.search(r"\b(?:19|20)\d\d\b", says)
    return not (year and when) or abs(int(when[0]) - year) <= 1


def _picture(page, poor=False):
    src = (page.get("thumbnail") or {}).get("source")
    return src.split("?")[0] if src and (poor or not POOR.search(page.get("pageimage") or "")) else None


READ = {"pages": {}, "asked": set(), "searches": {}, "at": 0.0, "search": True}        # what Wikipedia said lately: covers and facts are about the same titles, so it is asked once


def _read():
    if time.time() - READ["at"] > 1800:
        READ.update(pages={}, asked=set(), searches={}, at=time.time())
    return READ


def _articles(wanted, http):
    """{name: page} for exact article names, twenty at a time, following redirects; and the names that were asked for before Wikipedia
    turned us away, if it did. What it answered until then is kept."""
    book = _read()
    todo = [w for w in dict.fromkeys(wanted) if w not in book["asked"]]
    for n in range(0, len(todo), 20):
        part = todo[n:n + 20]
        try:
            q = _ask(http, titles="|".join(part), redirects=1)
        except (RuntimeError, ValueError):
            break
        book["asked"].update(part)
        to = {x["from"]: x["to"] for k in ("normalized", "redirects") for x in q.get(k) or []}
        by = {p["title"]: p for p in (q.get("pages") or {}).values() if "missing" not in p}
        for name in part:
            at = name
            for _ in range(3):
                at = to.get(at, at)
            if at in by:
                book["pages"][name] = by[at]
    return book["pages"], book["asked"]


ROMAN = re.compile(r"[IVXL]+$")


def calm(name):
    """An article is not called "DEATH STRANDING", and Wikipedia minds capitals."""
    return re.sub(r"[A-Z]{3,}", lambda m: m[0] if ROMAN.match(m[0]) else m[0].capitalize(), name)


def _spots(it, tries):
    """Article names that would be about this title."""
    tries = [x for t in tries for x in dict.fromkeys((t, calm(t)))]
    return [w.format(t, it.get("year")) for t in tries for w in ["{}"] + WORD[it["medium"]] if "{} ({}" not in w or it.get("year")]


def base(name):
    return norm_title(TAIL.sub("", re.sub(r"\s*\([^)]*\)", "", name)))


def _wiki_page(it, http, fine=lambda p: True):
    """The article about a title whose name is written another way there: "METRO Last Light" is "Metro: Last Light", and the film
    "Glass Onion" (2022) goes on after its name; then the article has to be of that year."""
    kind, year, want = it["medium"], it.get("year"), norm_title(it["title"])
    if kind != "game" and not year:
        return None
    ask = f"{it['title']} video game" if kind == "game" else f"{it['title']} {year} {'film' if kind == 'movie' else 'television series'}"
    known = _read()["searches"]
    if ask not in known and not http:
        return None
    if ask not in known:                    # searches are what it gets tired of first: they wait for the second round, and are kept too
        if not READ["search"]:
            raise RuntimeError("searches come last")
        known[ask] = _ask(http, generator="search", gsrsearch=ask, gsrlimit=6).get("pages") or {}
    pages = known[ask]
    for p in sorted(pages.values(), key=lambda p: p.get("index", 99)):
        name = norm_title(re.sub(r"\s*\([^)]*\)$", "", p["title"]))
        same = name == want if kind == "game" else (name + " ").startswith(want + " ") and str(year) in (p.get("description") or "")
        if same and _fits(p, kind, year) and fine(p):
            return p
    return None


def sure(it, n, name, owned):
    """May this shorter name stand for the title? "Home - A Unique Horror Adventure" is not every game called Home: one word before a dash proves nothing."""
    return n == 0 or " " in name or norm_title(name) in owned or bool(TAIL.search(it["title"]))


def _steam(name, seen):
    """What Steam has under this name: {"tall", "wide", "near", "sub"}. "near" is another edition of it, "sub" the only game that adds a subtitle to it."""
    import catalog
    import world as W
    key = norm_title(name)
    if key not in seen:
        rows = [c for c in (W.steam_card(x, mine=True) for x in catalog.steam_find(name, 12) if x.get("name")) if c]
        same = sorted((c for c in rows if norm_title(c["title"]) == key), key=lambda c: -c["votes"])
        other = sorted((c for c in rows if base(c["title"]) == base(name) and not c.get("soon")), key=lambda c: -c["votes"])
        longer = [c for c in rows if re.match(re.escape(name) + r"\s*(?::|\s[-–—]\s|\()", c["title"], re.I)]
        only = longer if len(longer) == 1 and len(key) > 5 else []
        whole = sorted(longer, key=lambda c: -c["votes"]) if len(key) > 5 and len({base(c["title"]) for c in longer}) == 1 else []       # "Kamaeru" is "Kamaeru: A Frog Refuge" if no other game begins like that
        seen[key] = {"tall": next((c["poster"] for c in same if not weak(c["poster"])), None), "wide": next((c["alt_poster"] for c in same + other), None),
                     "rows": rows, "cards": same + other + whole, "near": next((c["poster"] for c in other if not weak(c["poster"])), None), "sub": next((c["poster"] for c in only if not weak(c["poster"])), None)}
    return seen[key]


def _gog_find(name, http):
    d = json.loads(http("https://catalog.gog.com/v1/catalog?" + urllib.parse.urlencode({"limit": 8, "query": "like:" + name, "productType": "in:game,pack", "countryCode": "US", "locale": "en-US", "currencyCode": "USD"})))
    return next((p for p in d.get("products") or [] if norm_title(p.get("title") or "") == norm_title(name)), None)


def _gog(name, http):
    return (_gog_find(name, http) or {}).get("coverVertical")


def _shops(it, tries, http, seen, owned, patience=12):
    """What the shops and IGDB have for a game: {"best": its own cover, "base": the cover of the game it belongs to, "near", "wide"}. "away": IGDB could not be asked."""
    import igdb
    out = {}
    for n, t in enumerate(tries):
        try:
            got = _steam(t, seen)
        except (RuntimeError, ValueError, KeyError, TypeError):
            got = {}
        fits = sure(it, n, t, owned)
        tall = got.get("tall") if fits else None
        if fits and not tall:
            try:
                tall = _gog(t, http)
            except (RuntimeError, ValueError, KeyError, TypeError):
                pass
        for k in ("near", "wide") if fits else ():
            out[k] = out.get(k) or got.get(k)
        out["near"] = out.get("near") or got.get("sub")
        if tall and n == 0:
            return {**out, "best": tall}
        if tall:
            out["base"] = tall
            break
    c, own, came = igdb.named(it, tries[:1] if out.get("base") else tries, lambda n, t: sure(it, n, t, owned), patience)
    if c and c["poster"]:
        out["best" if own else "base"] = c["poster"]
    return out if came else {**out, "away": True}


def _game(it, tries, shop, pages, http):
    def article(t, poor=False):
        return next((u for s in _spots(it, [t]) if (p := pages.get(s)) and _fits(p, "game", it.get("year")) and (u := _picture(p, poor))), None)
    good = [t for t in tries if t == tries[0] or " " in t or TAIL.search(it["title"])]
    return article(tries[0]) or shop.get("base") or next(filter(None, map(article, good[1:])), None) or shop.get("near") or \
        _picture(_wiki_page({**it, "title": good[-1]}, http, _picture) or {}) or shop.get("wide") or next(filter(None, (article(t, True) for t in good)), None)


def _logo(it, pages):
    """Better than nothing until the search has had its turn."""
    return next((u for s in _spots(it, [it["title"]]) if (p := pages.get(s)) and _fits(p, it["medium"], it.get("year")) and (u := _picture(p, True))), None)


def _screen(it, pages, http):
    for spot in _spots(it, [it["title"]]):
        p = pages.get(spot)
        if p and _fits(p, it["medium"], it.get("year")) and _picture(p):
            return _picture(p)
    return _picture(_wiki_page(it, http, _picture) or {})


def owns():
    return (load_json(LIBRARY, {}) or {}).get("items", [])


def _load():
    return owns() + shown(), load_json(DATA / "cache" / "art.json", {}) or {}


def shown():
    """Games nobody here owns that are on a shelf without a cover of their own: suggestions and charts."""
    import catalog
    import world as W
    pool = (load_json(W.pool_path("game"), {}) or {}).get("cards") or {}
    tops = [c for w, _ in catalog.TOP["game"] for c in (load_json(catalog.top_path("game", w), {}) or {}).get("v") or []]
    return [{"id": k, "medium": "game", "title": clean_title(c["title"]), "year": c.get("year"), "ids": c.get("ids") or {}, "extra": {}, "poster": None, "shown": True}
            for k, c in {c["key"]: c for c in [*pool.values(), *tops] if weak(c.get("poster"))}.items()]


KNOWN = {"at": None, "all": {}}
KEEPING = threading.Lock()


def cover(key):
    """The cover found for something that is not in the library."""
    try:
        at = (DATA / "cache" / "art.json").stat().st_mtime_ns
    except OSError:
        return None
    if KNOWN["at"] != at:
        KNOWN.update(at=at, all=load_json(DATA / "cache" / "art.json", {}) or {})
    return (KNOWN["all"].get(key) or {}).get("poster")


def _keep(found):
    with KEEPING:                           # a page that is opened may add a cover while the slow search is still going
        path = DATA / "cache" / "art.json"
        save_json(path, {**(load_json(path, {}) or {}), **found})


def one(it):
    """The cover of one title whose page is being opened. Somebody waits for it, so Wikipedia is only asked when that needs no pause."""
    import connectors as C
    if got := cover(it["id"]):
        return got
    tries = names(it["title"])
    shop = _shops(it, tries, C.http, {}, set(), patience=5)
    url = shop.get("best")
    if not url and time.time() >= SHUT["until"] and sum(time.time() - t < 60 for t in ASKED) < A_MINUTE:
        try:
            url = _game(it, tries, shop, _articles(_spots(it, tries[:1]), C.http)[0], None)
        except (RuntimeError, ValueError):
            pass
    if url and not weak(url):
        _keep({it["id"]: {"poster": url, "tried": FORM, "at": time.time()}})
        return url
    return None


def waiting(items=None, cache=None, now=None):
    """The titles whose cover has to be looked for: none or a poor one, and not asked lately by this version of the search."""
    if items is None:
        items, cache = _load()
    now = now or time.time()

    def due(i):
        was = cache.get(i["id"]) or {}
        return was.get("tried") != FORM or not was.get("poster") and now - was.get("at", 0) > AGAIN
    ours = {(cache.get(i["id"]) or {}).get("poster") for i in items} - {None}
    return [i for i in items if i["medium"] in KINDS and (weak(i.get("poster")) or i["poster"] in ours) and due(i)]


def fill(say=print, seen=None):
    """Look for covers of every library item that has none or a poor one. Returns how many were found."""
    return [*steps(say, seen)][-1]


def steps(say, seen=None):
    """The same in two steps, so that the shops can be asked for covers and facts both before slow Wikipedia is asked for either."""
    import connectors as C
    import world as W
    now = time.time()
    items, cache = _load()
    todo = waiting(items, cache, now)
    if not todo:
        yield 0
        return
    owned = {norm_title(i["title"]) for i in items if i["medium"] == "game" and not i.get("shown")}
    app = {i["id"]: str(i["ids"].get("steam") or i["extra"].get("steam_app") or "") for i in todo if i["medium"] == "game"}
    try:
        tall = {str(x["appid"]): c["poster"] for x in W.steam_items([a for a in app.values() if a.isdigit()]) if (c := W.steam_card(x, mine=True)) and not weak(c["poster"])}
    except (RuntimeError, ValueError):
        tall = {}
    for i in todo:
        if app.get(i["id"]) in tall:
            cache[i["id"]] = {"poster": tall[app[i["id"]]], "tried": FORM, "at": now}
    known = [i for i in todo if app.get(i["id"]) in tall]
    todo = [i for i in todo if app.get(i["id"]) not in tall]
    found, seen = len(known), {} if seen is None else seen
    tries = {i["id"]: names(i["title"], owned) if i["medium"] == "game" else [i["title"]] for i in todo}
    say(f"  covers: looking for {len(todo)}")
    with ThreadPoolExecutor(max_workers=8) as pool:         # the shops first: they have the sharp ones, and Wikipedia is asked for the rest in one go
        shops = dict(zip(tries, pool.map(lambda i: _shops(i, tries[i["id"]], C.http, seen, owned) if i["medium"] == "game" else {}, todo)))
    left = [i for i in todo if not shops[i["id"]].get("best")]
    if len(left) < len(todo) and left:                      # what the shops had can be seen while Wikipedia is still being asked
        _keep({k: v for k, v in cache.items() if k in app} | {i["id"]: {"poster": shops[i["id"]]["best"], "tried": FORM, "at": now} for i in todo if shops[i["id"]].get("best")})
        build_library()
    yield 0
    pages, asked = _articles([s for i in left for s in _spots(i, tries[i["id"]])], C.http)
    for it in todo:
        shop, form = shops[it["id"]], FORM
        url = shop.get("best")
        if not url:
            try:
                if not asked.issuperset(_spots(it, tries[it["id"]])):
                    raise ValueError
                url = _game(it, tries[it["id"]], shop, pages, C.http) if it["medium"] == "game" else _screen(it, pages, C.http)
            except (RuntimeError, ValueError):      # Wikipedia is out of reach: use what there is, and ask again next time
                url, form = shop.get("base") or shop.get("near") or shop.get("wide") or _logo(it, pages), 0
        was = cache.get(it["id"]) or {}
        url = url or (was.get("poster") if (was.get("tried") or 0) >= 5 else None)          # the search before this one was right too: a cover it had is not lost
        cache[it["id"]] = {"poster": url, "tried": form, "at": now - AGAIN + 86400 if shop.get("away") else now}        # IGDB did not answer: tomorrow, not in a month
        found += bool(url)
    _keep({i["id"]: cache[i["id"]] for i in known + todo})
    say(f"  covers: found {found}, {sum(not cache[i['id']]['poster'] for i in todo)} still without")
    yield found
