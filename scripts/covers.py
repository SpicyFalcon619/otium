"""A cover or a big picture of your own choice, for anything the app shows, whether it is in your library or not.

What you chose is kept in data/covers.json. A title goes by several names there (its place in the library, its page in a catalogue, its numbers on
the sites), so a cover chosen on a suggestion is still on it once you have added it. Pictures from this PC lie in data/covers and are called
"otium:<file>"; the window reads those itself. Nothing is sent anywhere, and the cover every site shows stays what it is.
"""
from __future__ import annotations

import re
import threading
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

import images
import world as W
from core import DATA, clean_title, load_side, norm_title, save_json

FILE = DATA / "covers.json"
OWN = DATA / "covers"
MARK = "otium:"
FORM = re.compile(r"(?:cover|back)-\d{6,20}\.(?:jpg|png)")
SHARED = ("tmdb", "tvdb", "imdb", "letterboxd")         # on these sites all seasons of an anime are one title
LOCK = threading.Lock()
BOOK: dict = {"all": None, "by": {}}
SIZE = re.compile(r"/t/p/\w+/|/\d+x\d+(?:bb)?(?=[-./])|/(?:extraLarge|large|medium|small|original_untouched|medium_portrait)/|-[SML](?=\.jpg)|\.(?:256|512)(?=\.jpg)|0000(?:b273|1e02)|\?.*", re.I)


def same(a, b):
    """The same picture, whatever its size."""
    return bool(a and b) and SIZE.sub("/", a) == SIZE.sub("/", b)


def names(medium, ids, *more):
    """Everything one title is called."""
    skip = SHARED if medium in ("anime", "manga") else ()
    return [n for n in more if n] + [f"{medium}:{k}:{v}" for k, v in (ids or {}).items() if v and k not in skip]


def _item_names(it):
    ex = it.get("extra") or {}
    return names(it["medium"], {**({"steam": ex["steam_app"]} if ex.get("steam_app") else {}), **(it.get("ids") or {})}, it["id"])


def _card_names(c):
    return names(c.get("medium"), c.get("ids"), c.get("key"))


def _book():
    if BOOK["all"] is None:
        with LOCK:
            if BOOK["all"] is None:
                _fill(load_side(FILE, []) or [])
    return BOOK["by"]


def _fill(rows):
    rows = [r for r in rows if isinstance(r, dict) and r.get("names")]
    BOOK.update(all=rows, by={n: r for r in rows for n in r["names"]})


def _good(url):
    """Can it be shown? A picture from this PC may have been deleted, one on the web may be gone."""
    if not isinstance(url, str) or not url:
        return False
    if url.startswith(MARK):
        return bool(FORM.fullmatch(url[len(MARK):])) and (OWN / url[len(MARK):]).is_file()
    return images.allowed(url) and not images.missing(url)


def chosen(all_names):
    by = _book()
    return next((by[n] for n in all_names if n in by), {}) if by else {}


def wear(tile, all_names):
    """A tile, or the page of a title, with what you chose for it."""
    if not _book():
        return tile
    c = chosen(all_names)
    if _good(c.get("poster")):
        tile["poster"] = c["poster"]
    if _good(c.get("back")):
        tile["wide"] = tile["back"] = c["back"]
    return tile


def wear_item(tile, it):
    return wear(tile, _item_names(it)) if _book() else tile


def wear_card(tile, c):
    return wear(tile, _card_names(c)) if _book() else tile


def choose(it, card, key, what, value):
    """Keep a choice; an empty value takes it back. Returns what it was before, for the way back."""
    if what not in ("poster", "back"):
        raise ValueError("Neither a cover nor a big picture.")
    if value and FORM.fullmatch(value):
        value = MARK + value
    if value and not _good(value):
        raise ValueError("That picture cannot be used.")
    mine = dict.fromkeys((_item_names(it) if it else []) + (_card_names(card) if card else []) + ([key] if key else []))
    if not mine:
        raise ValueError("This title is not known any more.")
    _book()
    with LOCK:
        hit = [r for r in BOOK["all"] if any(n in mine for n in r["names"])]
        now = {"names": list(dict.fromkeys([*mine, *(n for r in hit for n in r["names"])])), "title": (it or card or {}).get("title") or "", "poster": None, "back": None}
        for r in hit:
            now.update({k: r[k] for k in ("poster", "back") if r.get(k)})
        was, now[what] = now[what], value or None
        now = {k: v for k, v in now.items() if v}
        rows = [r for r in BOOK["all"] if r not in hit] + ([now] if now.get("poster") or now.get("back") else [])
        save_json(FILE, rows)
        _fill(rows)
    return was or ""


def tidy():
    """At the start: pictures from this PC that no title wears any more. Only names this app gives are touched."""
    _book()
    worn = {v[len(MARK):] for r in BOOK["all"] for v in (r.get("poster"), r.get("back")) if v and v.startswith(MARK)}
    for p in OWN.glob("*") if OWN.is_dir() else []:
        if FORM.fullmatch(p.name) and p.name not in worn:
            p.unlink(missing_ok=True)


# ------------------------------------------------------------------ what there is to choose from

def _pic(path, size):
    return f"{W.TIMG}{size}{path}" if path else None


def _one(small, large, title=None):
    return {"poster": small, "url": large, "title": title or ""}


def _group(title, note, tiles, n=40):
    seen, out = set(), []
    for t in tiles:
        k = SIZE.sub("/", t["url"] or "")
        if t["poster"] and k not in seen and images.allowed(t["url"]) and not images.missing(t["url"]):
            seen.add(k)
            out.append(t)
    return {"title": title, "note": note, "tiles": out[:n]} if out else None


def _best(rows):
    return sorted(rows, key=lambda x: (-(x.get("vote_average") or 0), -(x.get("vote_count") or 0)))


def _tmdb(kind, tid, key, name="", lang=None):
    """Every poster and still people have put on TMDB, by whether there is lettering on it."""
    with ThreadPoolExecutor(2) as pool:
        head = pool.submit(W.tmdb_get, f"{kind}/{tid}", key)
        pics = W.tmdb_get(f"{kind}/{tid}/images", key)
        head = head.result()
    lang = head.get("original_language") or lang
    posters, scenes = _best(pics.get("posters") or []), _best(pics.get("backdrops") or [])

    def few(rows, want, small, large):
        return [_one(_pic(x["file_path"], small), _pic(x["file_path"], large)) for x in rows if want(x.get("iso_639_1"))]

    def mute(code):
        return code in (None, "", "xx")
    out = [_group("With its name", "from TMDB", few(posters, lambda code: code == "en", "w342", "w500")), _group("Without words", "from TMDB", few(posters, mute, "w342", "w500"), 24)]
    if lang != "en":
        out.append(_group("In its own language", "from TMDB", few(posters, lambda code: code == lang, "w342", "w500"), 24))
    if kind == "tv":
        out.append(_group("One for each season", "from TMDB", [_one(_pic(s["poster_path"], "w342"), _pic(s["poster_path"], "w500"), s.get("name")) for s in head.get("seasons") or [] if s.get("poster_path")]))
    whole = head.get("belongs_to_collection") or {}
    if whole.get("poster_path"):
        out.append(_group("The whole series of films", "from TMDB", [_one(_pic(whole["poster_path"], "w342"), _pic(whole["poster_path"], "w500"), whole.get("name"))]))
    return out, [_group("Scenes", "from TMDB", few(scenes, mute, "w500", "w1280")), _group("With its name on it", "from TMDB", few(scenes, lambda code: code in ("en", lang), "w500", "w1280"), 16)]


def _find_tmdb(it, card, key):
    """An anime on TMDB: the number its sites gave it, or else the same name among the animated ones."""
    ex, ids, kind = (it or {}).get("extra") or {}, (it or {}).get("ids") or {}, "movie" if str(((it or {}).get("extra") or {}).get("format") or (card or {}).get("fmt") or "").lower() == "movie" else "tv"
    if ids.get("tmdb"):
        return kind, ids["tmdb"]
    want = {norm_title(t) for t in ((it or card)["title"], ex.get("alt_title"), (card or {}).get("alt"), (card or {}).get("title")) if t}
    for t in dict.fromkeys(filter(None, ((card or it)["title"], ex.get("alt_title"), (card or {}).get("alt")))):
        rows = W.tmdb_get(f"search/{kind}", key, query=t).get("results") or []
        hit = next((r for r in rows if 16 in (r.get("genre_ids") or []) and {norm_title(r.get(k) or "") for k in ("name", "original_name", "title", "original_title")} & want), None)
        if hit:
            return kind, hit["id"]
    return None


def _maze(ids):
    import catalog
    rows = catalog.maze_show(mid=ids.get("tvmaze"), imdb=ids.get("imdb"), tvdb=ids.get("tvdb")).get("_embedded", {}).get("images") or []

    def of(kind):
        return [_one((x["resolutions"].get("medium") or x["resolutions"]["original"])["url"], x["resolutions"]["original"]["url"]) for x in rows if x.get("type") == kind and (x.get("resolutions") or {}).get("original")]
    return [_group("More posters", "from TVmaze", of("poster"), 24)], [_group("More scenes", "from TVmaze", of("background"), 24)]


def _kitsu(aid, kind):
    import episodes
    a = episodes._kitsu_entry(aid, kind).get("attributes") or {}
    p, c = a.get("posterImage") or {}, a.get("coverImage") or {}
    return ([_group("From Kitsu", "", [_one(p.get("medium") or p.get("original"), p.get("large") or p.get("original"))])] if p.get("original") else []), \
        ([_group("From Kitsu", "", [_one(c.get("small") or c.get("original"), c.get("original"))])] if c.get("original") else [])


DEX = "https://api.mangadex.org/"


def _dex(aid, titles):
    """The cover of every volume, from MangaDex. Its page for the manga is only taken when it says the same AniList number."""
    for t in dict.fromkeys(filter(None, titles)):
        rows = W._get(DEX + "manga?" + urllib.parse.urlencode({"title": t, "limit": 12, "contentRating[]": ["safe", "suggestive"]}, doseq=True)).get("data") or []
        hit = next((m["id"] for m in rows if str((m["attributes"].get("links") or {}).get("al")) == str(aid)), None)
        if hit:
            break
    else:
        return [], []
    got = W._get(DEX + "cover?" + urllib.parse.urlencode({"manga[]": hit, "limit": 100, "order[volume]": "asc"})).get("data") or []

    def nth(v):
        return float(v) if re.fullmatch(r"\d+(\.\d+)?", v or "") else 1e6
    rows = sorted((x["attributes"] for x in got if x["attributes"].get("fileName")), key=lambda a: nth(a.get("volume")))
    at = f"https://uploads.mangadex.org/covers/{hit}/"
    return [_group("Volume by volume", "from MangaDex", [_one(f"{at}{a['fileName']}.256.jpg", f"{at}{a['fileName']}.512.jpg", f"Volume {a['volume']}" if a.get("volume") else None) for a in rows], 100)], []


def _steam(app, title):
    """The shop's own art, and that of other editions of the same game."""
    import art
    x = next(iter(W.steam_items([app])), None) if app else None
    tall, wide, name = [], [], title
    if x:
        a, form = x.get("assets") or {}, (x.get("assets") or {}).get("asset_url_format") or ""
        name = clean_title(x["name"])

        def at(k):
            return W.ASSET + form.replace("${FILENAME}", a[k]) if form and a.get(k) else None
        if not (a.get("library_capsule") or W.STAND_IN).endswith(W.STAND_IN):
            tall.append(_one(at("library_capsule"), at("library_capsule"), name))
        wide = [_one(at(k), at(k)) for k in ("library_hero", "raw_page_background", "header") if at(k)]
    try:
        cards = art._steam(re.sub(r"\s*\([^)]*\)", "", title).strip(), {}).get("cards") or []
        tall += [_one(c["poster"], c["poster"], c["title"]) for c in cards if not art.weak(c["poster"])]
    except (RuntimeError, ValueError, KeyError, TypeError):
        pass
    return [_group("Cover art", "from Steam", tall, 12)], [_group("Art", "from Steam", wide)]


def _gog(title):
    import art
    from connectors import http
    p = art._gog_find(title, http) or {}
    c, h = p.get("coverVertical"), p.get("coverHorizontal")
    return ([_group("From GOG", "", [_one(c, c)])] if c else []), ([_group("From GOG", "", [_one(h, h)])] if h else [])


def _wiki(it):
    """The lead picture of its article: for a game mostly the box. Only when Wikipedia need not be asked to wait."""
    import art
    from connectors import http
    if time.time() < art.SHUT["until"] or sum(time.time() - t < 60 for t in art.ASKED) >= art.A_MINUTE:
        return [], []
    spots = art._spots(it, [re.sub(r"\s*\([^)]*\)", "", it["title"]).strip()])
    pages = art._articles(spots, http)[0]
    u = next((u for s in spots if (p := pages.get(s)) and art._fits(p, it["medium"], it.get("year")) and (u := art._picture(p))), None)
    return ([_group("The box" if it["medium"] == "game" else "The first poster", "from Wikipedia", [_one(u, u)])] if u else []), []


def _apple_books(title, by):
    rows = W._get("https://itunes.apple.com/search?" + urllib.parse.urlencode({"term": f"{title} {by}".strip(), "entity": "ebook", "limit": 25})).get("results") or []
    who = norm_title(by.split(",")[0]) if by else ""
    good = [c for c in map(W.apple_card, rows) if c and c.get("poster") and norm_title(c["title"]).startswith(norm_title(title)) and (not who or who in norm_title(c.get("creator") or ""))]
    return [_group("From Apple Books", "", [_one(images.small(c["poster"]), c["poster"], c["title"]) for c in good], 16)], []


def _bare(t):
    return norm_title(re.sub(r"\s*[(\[].*|\s+-\s.*", "", t or "")) or norm_title(t or "")


def _records(title, by):
    """The records a song came out on, on Deezer and on Apple Music. The names there may be written in another script: then whatever that artist
    has under this name is offered, best match first."""
    first = (by or "").split(",")[0].strip()
    who, want = [norm_title(a) for a in re.split(r",|;| & ", by or "") if a.strip()], _bare(title)
    words = re.sub(r"[(\[].*|\s-\s.*", "", title).replace('"', "").strip() or title

    def fits(rows, name, artist):
        near = [x for x in rows if norm_title(artist(x)) in who]
        return [x for x in near if _bare(name(x)) == want] or near[:4]

    def deezer():
        rows = [x for x in W.dz("search?" + urllib.parse.urlencode({"q": f"{first} {words}", "limit": 60})).get("data") or [] if (x.get("album") or {}).get("cover_medium")]
        return [_one(x["album"]["cover_medium"], x["album"].get("cover_xl") or x["album"].get("cover_big"), x["album"].get("title")) for x in fits(rows, lambda x: x["title"], lambda x: x["artist"]["name"])]

    def apple():
        rows = [x for x in W._get("https://itunes.apple.com/search?" + urllib.parse.urlencode({"term": f"{first} {words}", "entity": "song", "limit": 60})).get("results") or [] if x.get("artworkUrl100")]

        def big(u, n):
            return re.sub(r"/\d+x\d+bb", f"/{n}x{n}bb", u)
        return [_one(big(x["artworkUrl100"], 300), big(x["artworkUrl100"], 1000), x.get("collectionName")) for x in fits(rows, lambda x: x.get("trackName") or "", lambda x: x.get("artistName") or "")]
    with ThreadPoolExecutor(2) as pool:
        a, b = pool.submit(_calm, deezer), pool.submit(_calm, apple)
        return [_group("The records it is on", "from Deezer", a.result() or []), _group("From Apple Music", "", b.result() or [], 24)], []


def _calm(fn, *a):
    try:
        return fn(*a)
    except Exception:                                   # one site that fails must not take the others with it
        return None


KEPT: dict = {}


def offers(it, card, key, whole, tmdb_key):
    """(covers, big pictures): rows of pictures from every source that knows this title, asked at the same time. Kept for ten minutes."""
    ask = (it or {}).get("id") or key
    if ask in KEPT and time.time() - KEPT[ask][0] < 600:
        return KEPT[ask][1]
    x, kind = it or card, (it or card)["medium"]
    ids, ex, by = {**((card or {}).get("ids") or {}), **(x.get("ids") or {})}, x.get("extra") or {}, x.get("creator") or (card or {}).get("creator") or ""
    jobs = []
    if kind in ("movie", "tv"):
        if tmdb_key and ids.get("tmdb"):
            jobs.append((_tmdb, kind, ids["tmdb"], tmdb_key))
        if kind == "tv" and (ids.get("tvmaze") or ids.get("imdb") or ids.get("tvdb")):
            jobs.append((_maze, ids))
        if kind == "movie" and not tmdb_key:
            jobs.append((_wiki, x))
    elif kind in ("anime", "manga"):
        if kind == "anime" and tmdb_key:
            jobs.append((lambda: (lambda at: _tmdb(at[0], at[1], tmdb_key) if at else ([], []))(_find_tmdb(it, card, tmdb_key)),))
        if ids.get("anilist"):
            jobs.append((_kitsu, ids["anilist"], kind))
        if kind == "manga" and ids.get("anilist"):
            jobs.append((_dex, ids["anilist"], [x["title"], (card or {}).get("title"), (card or {}).get("alt"), ex.get("alt_title")]))
    elif kind == "game":
        jobs += [(_steam, ids.get("steam") or ex.get("steam_app"), x["title"]), (_gog, re.sub(r"\s*\([^)]*\)", "", x["title"]).strip()), (_wiki, x)]
    elif kind == "book":
        jobs.append((_apple_books, re.sub(r"\s*[(\[:].*", "", x["title"]), by))
    elif kind == "music":
        jobs.append((_records, x["title"], by))
    with ThreadPoolExecutor(max(1, len(jobs))) as pool:
        got = [f.result() for f in [pool.submit(_calm, *j) for j in jobs]]
    whole = whole or {}
    posters, shots = [_one(s["s"], s["l"]) for s in whole.get("posters") or []], [_one(s["s"], s["l"]) for s in whole.get("shots") or [] if (s.get("w") or 16) >= (s.get("h") or 9)]
    first, last = [], []
    if kind == "book":
        first = [_group("Covers over the years", "from Open Library", posters, 60)]
    elif kind == "anime" and card and card.get("poster"):
        first = [_group("From AniList", "", [_one(images.small(card["poster"]), card["poster"])])]
    elif kind == "manga" and card and card.get("poster"):
        first = [_group("From AniList", "", [_one(images.small(card["poster"]), card["poster"])])]
    elif not any(g for r in got if r for g in r[0] if g):
        first = [_group("Covers", "", posters)]
    if kind == "game":
        last = [_group("Screenshots", "from Steam", shots)]
    elif kind != "music" and not any(g for r in got if r for g in r[1] if g):
        last = [_group("Scenes", "", shots)]
    out = ([g for g in first if g] + [g for r in got if r for g in r[0] if g], [g for r in got if r for g in r[1] if g] + [g for g in last if g])
    if all(r is not None for r in got):                 # a source that did not answer gets another chance the next time
        KEPT[ask] = (time.time(), out)
        for k in sorted(KEPT, key=lambda k: KEPT[k][0])[:-12]:
            KEPT.pop(k, None)
    return out
