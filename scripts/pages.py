"""The other screens of the desktop app: the long lists behind "See all", the page of one title, search results and the profile."""
from __future__ import annotations

import re
import time
import urllib.parse
from datetime import date, timedelta

import catalog
import covers
import feats
import lookup
import me
import people
import prefs
import radar
import shelves as S
import tunes
import world as W
from core import LIBRARY, SYNC_LOG, load_config, load_json

PAGE = 150
STATUS = {"movie": {"planned": "Plan to watch", "in_progress": "Watching", "completed": "Watched", "paused": "On hold", "dropped": "Dropped"},
          "manga": {"planned": "Plan to read", "in_progress": "Reading", "completed": "Read", "paused": "On hold", "dropped": "Dropped"},
          "game": {"planned": "Wishlist", "in_progress": "Playing", "completed": "Finished", "paused": "On hold", "dropped": "Dropped"}, "music": {"saved": "Saved"}}
STATUS["tv"] = STATUS["anime"] = STATUS["movie"]
STATUS["book"] = STATUS["manga"]
STATUS["learning"] = {"in_progress": "Learning", "completed": "Finished", "paused": "On hold"}


def tmdb_key():
    return (load_config().get("tmdb") or {}).get("api_key")


def library():
    return load_json(LIBRARY, {}) or {"items": []}


def _tile(c, by_id, taste, extra=None):
    """A catalogue card, or your own copy of it when you have one."""
    mine = by_id.get(c.get("in"))
    if mine:
        t = S.from_item(mine)
        t["sub"] = STATUS.get(mine["medium"], {}).get(mine["status"]) or "In your library"
        t["mine"] = True
    else:
        t = S.from_card(c, sub=extra or S.short(c))
    return S.slim(t)


# ------------------------------------------------------------------ long lists

def listing(q, cards, limit=PAGE):
    """One page of a list. `src` is mine (your library), find (matched to you) or all (the whole catalogue, live)."""
    kind, src, page = q.get("kind"), q.get("src") or "mine", max(1, int(q.get("page") or 1))
    till = page - 1 + max(1, min(200, int(q.get("pages") or 1)))          # several pages in one answer, for a list that is brought up to date
    if kind not in W.KINDS:
        raise ValueError("unknown list")
    lib, genre, text = library(), q.get("genre") or "", W.norm_title(q.get("q") or "")
    many, label = S.MANY[kind], S.NAMES[kind]
    groups = []

    def pick(key, title, options, value):
        groups.append({"key": key, "title": title, "value": value or "", "options": [{"value": a, "label": b} for a, b in options]})
    if src == "mine":
        items = [i for i in lib["items"] if i["medium"] == kind and not i.get("hidden")]
        status, sort = q.get("status") or "", q.get("sort") or "recent"
        title = f"Your {many}"
        if q.get("list"):
            items, title = [i for i in items if q["list"] in ((i.get("extra") or {}).get("lists") or [])], q["list"].split(": ", 1)[-1]
        if q.get("artist"):
            items, title = [i for i in items if q["artist"] in (i.get("creator") or "").split(", ")], q["artist"]
        if q.get("fav"):
            items, title = [i for i in items if (i.get("rating") or 0) >= 9 or i.get("favorite")], f"Your favourite {many}"
        names = STATUS.get(kind, {})
        have = {s: sum(1 for i in items if i["status"] == s) for s in names}
        idle = sum(1 for i in items if kind == "game" and not S._hours(i) and S.playable(i))
        if kind != "music":
            pick("status", "Show", [("", "Everything")] + [(s, f"{n} ({have[s]})") for s, n in names.items() if have[s]] + ([("idle", f"Never launched ({idle})")] if idle else []), status)
        if status == "idle":
            items = [i for i in items if not S._hours(i) and S.playable(i)]
        elif status:
            items = [i for i in items if i["status"] == status]
        found, songs = {}, tunes.shelves() if kind == "music" else {}

        def kinds_of(i):
            return tunes.of(i, songs) if kind == "music" else W.canon(i.get("genres"))
        for i in items:
            for g in kinds_of(i):
                found[g] = found.get(g, 0) + 1
        if len(found) > 1:
            pick("genre", "Genre", [("", "Any genre")] + [(g, f"{g} ({found[g]})") for g in sorted(found, key=lambda g: -found[g])], genre)
        if genre:
            items = [i for i in items if genre in kinds_of(i)]
        if text:
            items = [i for i in items if text in W.norm_title(i["title"]) or text in W.norm_title(i.get("creator") or "")]
        orders = {"recent": ("Latest first", lambda i: S.last(i), True), "rating": ("Your rating", lambda i: (i.get("rating") or 0, S.last(i)), True), "title": ("A to Z", lambda i: W.norm_title(i["title"]), False),
                  "year": ("Newest release", lambda i: i.get("year") or 0, True)}
        if kind == "game":
            orders = {"recent": orders["recent"], "time": ("Most played", S._hours, True), "title": orders["title"], "year": orders["year"]}
        if kind == "music":
            orders = {"recent": orders["recent"], "title": orders["title"], "artist": ("By artist", lambda i: W.norm_title(i.get("creator") or "~"), False)}
        sort = sort if sort in orders else "recent"
        pick("sort", "Order", [(k, v[0]) for k, v in orders.items()], sort)
        items.sort(key=orders[sort][1], reverse=orders[sort][2])
        aired = (load_json(radar.FILE, {}) or {}).get("aired") or {}
        cut = items[(page - 1) * limit:till * limit]

        def line(i):
            if kind == "music":
                return i.get("creator") or ""
            if i["status"] in ("in_progress",):
                return None
            hours = S._hours(i)
            return S._line(f"{hours:,.0f} h" if hours >= 1 else None, i.get("rating") and f"You gave it {i['rating']:g}") or STATUS.get(kind, {}).get(i["status"]) or S._line((i.get("extra") or {}).get("what"), i.get("year"), ", ".join(W.canon(i.get("genres"))[:1])) or (i.get("extra") or {}).get("platform") or ""
        return {"title": title, "note": f"{len(items):,} {'title' if len(items) == 1 else 'titles' if kind != 'music' else 'songs'}", "shape": "square" if kind == "music" else "tall", "groups": groups, "search": True,
                "tiles": [S.slim(S.from_item(i, aired.get(i["id"]), **({"sub": line(i)} if line(i) else {}))) for i in cut], "more": len(items) > till * limit}
    # ---- things to find
    by_id, have, taste = {i["id"]: i for i in lib["items"]}, W.Have(lib), W.taste(lib, me.load())
    shape = "square" if kind == "music" else "tall"
    mine = [c for c in cards if c["medium"] == kind]
    genres = [g["name"] for g in catalog.music_genres()] if kind == "music" else S.Page(lib, cards, {}, {}).genres(kind)
    pick("genre", "Genre", [("", "Any genre")] + [(g, g) for g in sorted(genres)], genre)
    if src == "find":
        got = sorted((c for c in mine if not genre or genre in (c.get("genres") or [])), key=lambda c: -c["s"])
        cut = got[(page - 1) * limit:till * limit]
        return {"title": f"{label} picked for you", "note": "best match first, only what you don't have", "shape": shape, "groups": groups if kind != "music" else [], "tiles": [S.slim(S.from_card(c, sub=S.short(c))) for c in cut], "more": len(got) > till * limit}
    sort, decade = q.get("sort") if q.get("sort") in catalog.SORTS else "popular", int(q.get("decade") or 0) or None
    if kind != "music":
        pick("sort", "Order", list(catalog.SORTS.items()), sort)
    if kind not in ("music", "game"):
        pick("decade", "From", [("", "Any year")] + [(str(d), f"{d}s") for d in catalog.DECADES], str(decade or ""))
    where = {"movie": "TMDB" if tmdb_key() else "Simkl", "tv": "TMDB" if tmdb_key() else "Simkl", "anime": "AniList", "manga": "AniList", "game": "Steam", "book": "Open Library", "music": "Deezer"}[kind]
    lang = q.get("lang") if kind in ("movie", "tv") and q.get("lang") in catalog.TONGUES else ""
    if kind in ("movie", "tv"):
        pick("lang", "Language", [("", "Any language"), *catalog.tongues()], lang)
        many = f"{many} in {catalog.TONGUES[lang][0]}" if lang else many
    head = {"title": (f"{genre} {many}" if genre else many[0].upper() + many[1:]) if lang else f"{genre} {many}" if genre else f"All {'TV' if kind == 'tv' else label.lower()}", "note": f"the whole {where} catalogue", "shape": shape, "groups": groups}
    if q.get("head"):                                     # what the page can show while the catalogue is still being asked
        return {**head, "tiles": [], "more": False}
    got, more = catalog.browse(kind, genre or None, sort, decade, page, tmdb_key(), lang or None)
    no = me.turned_down()
    tiles = [_tile({**W.dress(c, taste), "in": have.find(c)}, by_id, taste) for c in got if c["key"] not in no or have.find(c)]
    return {**head, "tiles": tiles, "more": more}


def first(q):
    """Titles to choose from on the first evening: what nearly everybody knows, and of each story only one, so a row is no list of seasons."""
    kind = q.get("kind")
    if kind not in W.KINDS:
        raise ValueError("unknown list")
    if kind == "game":
        cards = catalog.played()
    else:
        cards, more = catalog.browse(kind, None, ("known" if tmdb_key() else "best") if kind in ("movie", "tv") else "popular", None, 1, tmdb_key())
        if kind == "anime" and more:                # a third of the first page are later seasons
            cards = cards + (lookup._quiet(catalog.browse, kind, None, "popular", None, 2, tmdb_key()) or ([], 0))[0]
    if kind in ("movie", "tv"):                     # and what is known where you are
        for n, lang in enumerate(catalog.spoken()[:2]):
            near = (lookup._quiet(catalog.browse, kind, None, "known", None, 1, tmdb_key(), lang) or ([], 0))[0]
            late = [c for c in near if (c.get("year") or 0) >= 2005]
            near = list({c["key"]: c for two in zip(late, near) for c in two}.values()) if late else near
            for i, c in enumerate(near[:6]):        # one from lately, one of all time, and so on
                cards.insert(3 + n + i * 5, c)
        cards = [c for c in cards if not (c.get("lang") == "ja" and "Animation" in (c.get("genres") or []))]        # those are asked about as anime
    cards = W.one_each({c["key"]: c for c in cards}.values())
    return {"title": "", "shape": "square" if kind == "music" else "tall", "tiles": [{**S.slim(S.from_card(c)), "saga": W.saga(c["title"])} for c in cards[:44]], "more": False}


# ------------------------------------------------------------------ search

ORDER = ("movie", "tv", "anime", "game", "manga", "book", "music")


KNOWN = {"person": 5000000, "album": 700000, "music": 1500000, "movie": 12000, "tv": 6000, "anime": 300000, "manga": 120000, "game": 80000, "book": 400}      # what a famous title of each kind collects in votes


def fame(c):
    """How likely it is the one you mean, when several kinds have the same name: how well known it is, and whether you have it.
    Wikipedia counts no votes. What has an article of its own there is not something that nobody knows."""
    if c["key"].startswith("igdb-"):               # its votes are few, but so are those of everything there
        return 0.1 + min(1.5, (c.get("fame") or 0) / 600) + (2 if c.get("in") else 0)
    known = 0.1 if not c.get("votes") and c["key"].startswith("wiki-") else min(3, (c.get("votes") or 0) / KNOWN.get(c["medium"], 1e9))
    return known + (2 if c.get("in") else 0) - (0.5 if c.get("dupe") else 0)


def later(c, near):
    """A numbered part of what was typed: "Grand Theft Auto V" for "grand theft auto"."""
    return bool(re.match(re.escape(near) + r" (\d+|[ivx]+)\b", W.norm_title(c["title"])))


def meant(c, words):
    text = f" {W.norm_title(c['title'])} {W.norm_title(c.get('creator') or '')} "
    return bool(words) and all(f" {w}" in text for w in words)


def _face(c):
    return S._clean({"key": c["key"], "kind": c["medium"], "title": c["title"], "sub": c["sub"], "poster": S.images.small(c.get("poster"))})


def search(q, cards=lambda: []):
    """What you have first, then every catalogue, a row for each kind. Asked again while `more` is true."""
    text, kind = (q.get("q") or "").strip()[:80], q.get("kind") if q.get("kind") in (*W.KINDS, "person") else None
    lib = library()
    if len(text) < 2:           # nothing typed yet: every genre of every kind, one tap from its list
        if kind == "person":
            return {"q": text, "rows": [{"title": name, "shape": "round", "tiles": [_face(c) for c in who]} for name, who in catalog.faces(tmdb_key()) if who], "more": False}
        p = S.Page(lib, cards(), {}, {})
        rows = [S.row(f"{S.NAMES[k]} by genre", "", "chip", p.chips(k), n=30) for k in ([kind] if kind else ORDER)]
        return {"q": text, "rows": [r for r in rows if r], "more": False}
    by_id, taste, words = {i["id"]: i for i in lib["items"]}, None, W.norm_title(text).split()
    own = [i for i in lib["items"] if not i.get("hidden") and (kind is None or i["medium"] == kind) and all(w in W.norm_title(i["title"]) + " " + W.norm_title(i.get("creator") or "") for w in words)] if words else []
    own.sort(key=lambda i: (not W.norm_title(i["title"]).startswith(W.norm_title(text)), i["medium"] == "music", i["title"]))
    got = catalog.search(text, tmdb_key(), W.Have(lib), kind, patience=float(q.get("wait") or 2.5))
    rows = [S.row("In your library", "", "tall", [S.from_item(i, sub=S._line(S.one(i), i.get("year") if i["medium"] != "music" else i.get("creator"))) for i in own], n=40)]
    near = W.norm_title(text)
    for m, name, shape in (("person", "People and artists", "round"), ("album", "Albums", "square")):
        who = sorted((c for c in got.get("who") or [] if c["medium"] == m), key=lambda c: (W.norm_title(c["title"]) != near, not c.get("poster"), -(c.get("votes") or 0) if m == "person" else 0))
        if m == "person":            # a common name brings a crowd: the ones somebody has heard of
            top = max((c.get("votes") or 0 for c in who), default=0)
            who = [c for n, c in enumerate(who) if n < 2 or (c.get("poster") and (c.get("votes") or 0) >= top / 200)]
        else:
            who = list({(W.norm_title(c["title"]), c["sub"]): c for c in reversed(who)}.values())[::-1]
        if who:
            exact = W.norm_title(who[0]["title"]) == near and fame(who[0]) >= 0.05
            rows.append({"at": (0 if exact else 1.5, False, 1 if exact else 99), "kind": m, "row": {"title": name, "shape": shape, "tiles": [_face(c) for c in who[:24]]}})
    for k in ORDER:
        cards = [c for c in got["items"] if c["medium"] == k]
        if cards:
            exact = min((n for n, c in enumerate(cards) if W.norm_title(c["title"]) == near), default=99)
            fits = 0 if exact < 3 else 1 if any(meant(c, words) for c in cards[:5]) else 2
            rows.append({"at": (fits, k == "music", exact), "kind": k, "row": {"title": S.NAMES[k], "shape": "square" if k == "music" else "tall", "tiles": [_tile(c, by_id, taste) for c in cards[:60]]}})
    found = sorted((r for r in rows if r and "at" in r), key=lambda r: r["at"])        # the kind with the exact name comes first
    names = {"screen": "films and series", "anime": "anime and manga", "games": "games", "books": "books", "songs": "songs"}
    who = [c for c in got.get("who") or [] if not c.get("sub", "").startswith(("Single", "EP"))]          # the song itself is meant, not the record it came on
    best = max((c for c in got["items"] + who if W.norm_title(c["title"]) == near and c["medium"] != "music"), key=fame, default=None)
    if best and fame(best) < 0.15 and any(fame(c) >= (1 if later(c, near) else 0.15 if fame(best) < 0.05 else 99) for c in got["items"] + who if meant(c, words)):
        best = None                                         # hardly anybody knows this one, and a famous title has the same words in it or is a later part of it
    if best and got["more"] and fame(best) < 0.15:          # something better known may still be on its way
        best = None
    if not best and not got["more"]:                        # no name fits exactly: whatever has every word, in its name or its maker's
        best = max((c for c in got["items"] + who if meant(c, words)), key=fame, default=None)
    if best:                                     # its own kind leads
        found.sort(key=lambda r: r["kind"] != best["medium"])
    if best and best["medium"] in ("person", "album"):
        best = {**_face(best), "poster": best.get("poster"), "meta": best["sub"].replace(", ", "  ·  ", 1)}
    elif best:                                     # the one you most likely mean, drawn large
        it = by_id.get(best.get("in"))
        best = {**(S.from_item(it) if it else S.from_card(best)), "mine": bool(it), "key": best["key"]}
        best["meta"] = S._line(S.ONE.get(best["kind"]), best.get("meta"))
    return {"q": text, "best": S._clean(best) if best else None, "rows": [r for r in rows if r and "at" not in r] + [r["row"] for r in found], "more": got["more"], "missing": [] if got["more"] else [names[m] for m in got["missing"] if m in names]}


# ------------------------------------------------------------------ one title

SITE = {"simkl": "Simkl", "imdb": "IMDb", "letterboxd": "Letterboxd", "mal": "MyAnimeList", "anilist": "AniList", "steam": "Steam", "steam_local": "Steam", "steam_wishlist": "Steam", "epic": "Epic Games", "riot": "Riot Games", "spotify": "Spotify",
        "spotify_top": "Spotify", "duolingo": "Duolingo", "manual": "Added here"}


def _find(key):
    return S.find(key, radar.FILE) or next((c for k in W.KINDS for _, _, cards in catalog.tops(k) for c in cards if c["key"] == key), None) or (load_json(lookup.DETAILS / f"{key}.json", {}) or {}).get("card") or next((c for a in list(catalog.ASKED.values()) for j in a["jobs"].values() if j.done() and not j.exception() for c in j.result() if c and c["key"] == key), None)


def card(key):
    """The full card behind any tile on any screen; read from its catalogue when no list on disk has it."""
    if not key:
        return None
    got = _find(key)
    if got or not lookup.KEY.match(key):
        return got
    try:
        return lookup.title(key, tmdb_key())["card"]
    except (RuntimeError, ValueError, KeyError, TypeError):
        return None


def _faces(rows):
    return [{"title": c["name"], "sub": c.get("as") or "", "poster": c.get("img"), "key": c.get("key")} for c in rows or [] if c.get("name")]


def _shots(rows):
    return [S._clean({"poster": s["s"], "url": s["l"], "full": s.get("f"), "w": s.get("w"), "h": s.get("h")}) for s in rows or [] if s.get("s")]


def _songs(rows, have, by_id):
    out = []
    for t in rows or []:
        mine = by_id.get(have.find({"medium": "music", "title": t["title"], "ids": {"deezer": t["key"][7:]}, "creator": t.get("by")}))
        out.append(S._clean({"key": t["key"], "title": t["title"], "sub": t["sub"], "next": t["n"], "hear": t["key"][7:], "mine": bool(mine), "kind": "music"}))
    return out


def person(q):
    """An actor, a voice, a writer, an artist or an album: the same page as a title, without the buttons of one."""
    key = q["key"]
    try:
        d = people.read(key, tmdb_key())
    except (RuntimeError, ValueError, KeyError, TypeError, IndexError):
        return {"error": "This page could not be read just now. Check your connection and try again."}
    lib = library()
    have, taste, by_id = W.Have(lib), W.taste(lib, me.load()), {i["id"]: i for i in lib["items"]}
    rows, yours = [], {}
    for name, cards in d["rows"]:
        tiles = []
        for c in cards[:40]:
            at = have.find(c)
            t = _tile({**W.dress(c, taste), "in": at}, by_id, taste)
            tiles.append({**t, "sub": c.get("as") or t.get("sub")})
            if at in by_id:
                yours[at] = {**S.slim(S.from_item(by_id[at])), "sub": c.get("as") or "", "mine": True}
        rows.append({"title": name, "shape": "tall", "tiles": tiles})
    if yours:
        rows.insert(0, {"title": "In your library", "shape": "tall", "tiles": list(yours.values())})
    if d.get("albums"):
        rows.append({"title": "Albums", "shape": "square", "tiles": [S._clean({**a, "kind": "album"}) for a in d["albums"]]})
    return S._clean({"key": key, "kind": "person" if key.startswith("person") else "album", "title": d["name"], "sub": d.get("job"), "meta": d.get("born"), "text": d.get("text") or "", "poster": d.get("img"), "url": d.get("url"), "posters": _shots(d.get("pics")), "postersTitle": "Pictures",
                     "songs": _songs(d.get("tracks"), have, by_id), "songsTitle": d.get("tracks_title"), "cast": _faces(d.get("faces")), "castTitle": d.get("faces_title") or ("Voiced by" if key.startswith("person-character") else "By"), "rows": [r for r in rows if r["tiles"]],
                     "statuses": [], "mine": False, "status": "", "notes": ""})


def known(q):
    """Faces you know: people in this title you have already seen in something else of yours."""
    out = []
    for p, items in people.known(q["key"], library(), tmdb_key())[:14]:
        names = [i["title"] for i in items]
        out.append({"title": p["name"], "sub": names[0] + (f" and {names[1]}" if len(names) == 2 else f" and {len(names) - 1} more" if len(names) > 2 else ""), "poster": p.get("img"), "key": p["key"]})
    return {"title": "Faces you know" if q["key"].startswith("tmdb") else "Voices you know", "note": "from titles you have seen", "shape": "round", "tiles": [S._clean(x) for x in out]}


def also(q):
    """More from the people who made it, or who are in it."""
    lib = library()
    have, taste, by_id = W.Have(lib), W.taste(lib, me.load()), {i["id"]: i for i in lib["items"]}
    no = me.turned_down()
    return {"rows": [{"title": name, "shape": "tall", "tiles": [_tile({**W.dress(c, taste), "in": have.find(c)}, by_id, taste, c.get("as")) for c in cards if c["key"] not in no or have.find(c)]} for name, cards in people.also(q["key"], tmdb_key())]}


def _back(it, card, whole, tile):
    """The big picture a title usually has."""
    ex, kind = (it or {}).get("extra") or {}, (it or card)["medium"]
    seen = next((s["l"] for s in whole.get("shots") or [] if s.get("l") and (s.get("w") or 16) > (s.get("h") or 9)), None)       # a still of it, before nothing but a blur of its cover
    return (ex.get("backdrop") or (card or {}).get("bd") if kind == "game" else tile.get("back") or (card or {}).get("bd")) or seen or tile.get("back")


def _both(q):
    """What is behind a tile: its place in your library, its catalogue page and that page's key."""
    lib, key = library(), q.get("key")
    it = next((i for i in lib["items"] if i["id"] == q.get("id")), None)
    if it:
        key = lookup.key_for(it, tmdb_key()) or lookup.found(it)[0] or key
    whole = lookup._quiet(lookup.title, key, tmdb_key()) if key and lookup.KEY.match(key) else None
    card = {**(_find(key) or {}), **{k: v for k, v in ((whole or {}).get("card") or {}).items() if v not in (None, "", [])}} if key else None
    if not it and card:
        at = W.Have(lib).find(card)
        it = next((i for i in lib["items"] if i["id"] == at), None)
    return it, card or None, key, whole or {}


def cover_page(q):
    """Everything one title could wear, by source, and what it wears now."""
    it, card, key, whole = _both(q)
    if not it and not card:
        return {"error": "This title could not be read just now. Check your connection and try again."}
    x, tile = it or card, S.usual_item(it) if it else S.usual_card(card)
    usual = {"poster": tile.get("poster") or (card or {}).get("poster"), "back": None if x["medium"] == "music" else _back(it, card, whole, tile)}
    mine = covers.wear({}, ([*covers._item_names(it)] if it else []) + (covers._card_names(card) if card else []) + ([key] if key else []))
    posters, backs = covers.offers(it, card, key, whole, tmdb_key())
    return S._clean({"id": (it or {}).get("id"), "key": key, "title": x["title"], "kind": x["medium"], "meta": tile.get("meta"), "usualPoster": usual["poster"], "usualBack": usual["back"],
                     "poster": mine.get("poster"), "back": mine.get("back"), "covers": posters, "backs": backs,
                     "hint": "With a free TMDB key there are dozens more for films, series and anime. You can add one under Accounts." if x["medium"] in ("movie", "tv", "anime") and not tmdb_key() else None})


def choose_cover(b):
    it, card, key, _ = _both({"id": b.get("id"), "key": b.get("key")})
    try:
        return {"ok": True, "url": covers.choose(it, card, key, b.get("op"), b.get("value") or "")}
    except ValueError as e:
        return {"error": str(e)}


def title(q, places=None):
    """The page of one title. Without `full` it answers at once from disk; with it, the catalogue's own page is read too."""
    if people.KEY.match(q.get("key") or ""):
        return person(q) if q.get("full") else {"wait": True}
    lib, mine = library(), me.load()
    have, taste = W.Have(lib), W.taste(lib, mine)
    by_id = {i["id"]: i for i in lib["items"]}
    it, key, card, full, tried = by_id.get(q.get("id")), q.get("key"), None, None, True
    if not it and key:
        card = _find(key)
    if it:
        key, tried = lookup.key_for(it, tmdb_key()), True
        if not key and lookup.seekable(it):              # it came without a number: found by its name, once
            key, tried = lookup.found(it)
            if not tried and q.get("full"):
                key, tried = lookup._quiet(lookup.seek, it, tmdb_key()), True
    known_page = bool(key and lookup.KEY.match(key))
    kept = load_json(lookup.DETAILS / f"{key}.json", None) if known_page else None
    if q.get("full") and known_page or kept and kept.get("form") == lookup.FORM and not kept.get("part") and time.time() - kept["at"] < lookup.KEEP:         # read lately: whole at the first look
        try:
            full = lookup.title(key, tmdb_key())
        except (RuntimeError, ValueError, KeyError, TypeError, IndexError):
            full = lookup._quiet(lookup.spare, it or card)
            key = full["card"]["key"] if full else key      # the episodes and what is similar come from there too
        if full:
            card = {**(card or {}), **{k: v for k, v in full["card"].items() if v not in (None, "", []) and k != "ids"}}
    if q.get("full"):                                    # reading a catalogue takes seconds: what you did meanwhile counts
        lib, mine = library(), me.load()
        have, taste, by_id = W.Have(lib), W.taste(lib, mine), {i["id"]: i for i in lib["items"]}
        it = by_id.get(it["id"]) if it else None
    if not it and card:
        it = by_id.get(have.find(card))
    if not it and not card:
        return {"error": "This title could not be read just now. Check your connection and try again."} if q.get("full") else {"wait": True}
    kind, whole = (it or card)["medium"], full or {}
    ex = (it or {}).get("extra") or {}
    t = S.from_item(it, ((load_json(radar.FILE, {}) or {}).get("aired") or {}).get(it["id"])) if it else S.from_card(W.dress(card, taste))
    out = {**{k: v for k, v in t.items() if k not in ("eyebrow", "act", "sub")}, "key": key, "text": S.html.unescape(ex.get("overview") if ex.get("overview") and (card or {}).get("source") == "Wikipedia" else (card or {}).get("overview") or ex.get("overview") or ""), "status": it["status"] if it else "", "sub": t.get("sub")}
    genres = (card or {}).get("genres") or W.canon((it or {}).get("genres"))
    if it and (card or {}).get("source") == "Wikipedia":          # read out of a sentence there: what your sites say is better
        genres = W.canon(it.get("genres")) or genres
    year = (it or {}).get("year") or (card or {}).get("year")
    out["meta"] = S._line(S.one(it) if it else S.ONE.get(kind), year, (card or it).get("creator") if kind in ("music", "book") else None, *(whole.get("bits") or []))
    out["url"] = t.get("url") or (card or {}).get("url")
    out["genres"] = [{"label": g, "value": S.ask(kind=kind, src="all", genre=g)} for g in genres[:5]] if kind != "music" else []
    out["back"] = _back(it, card, whole, t)
    out["poster"] = t.get("poster") or (card or {}).get("poster")
    if kind == "music":
        out["find"] = " ".join(x for x in (out["title"], (card or it).get("creator")) if x).replace(",", "")          # what to look up in Spotify
        out["back"] = None                       # a record sleeve, not a view: the page takes its colours from the cover
    covers.wear(out, (covers._item_names(it) if it else []) + (covers._card_names(card) if card else []) + ([key] if key else []))
    out["tagline"] = whole.get("tagline") or ex.get("tagline")
    out["statuses"] = [{"value": a, "label": b} for a, b in STATUS.get(kind, {}).items()]
    if it:
        p = it.get("progress") or {}
        out.update(mine=True, myRating=it.get("rating") or 0, favorite=bool(it.get("favorite")), notes=it.get("notes") or "", manual=any(s["name"] == "manual" for s in it["sources"]))
        if p.get("unit") in ("episodes", "chapters"):
            aired = ((load_json(radar.FILE, {}) or {}).get("aired") or {}).get(it["id"]) or {}
            done, total = p.get("done") or 0, (aired.get("n") if aired.get("ended") else None) or p.get("total") or 0       # the same count the shelves use
            out.update(done=done, total=total if total >= done else 0, unit=p["unit"])
        out["ratings"] = [{"label": SITE.get(r["source"], r["source"]), "value": r.get("raw") or f"{r['value']:g}/10"} for r in it["ratings"]]
        out["from"] = ", ".join(dict.fromkeys(SITE[s["name"]] for s in it["sources"] if s["name"] in SITE))
        when = it.get("dates") or {}
        out["dates"] = [{"label": a, "value": S._when(when[k]) if when[k] >= date.today().isoformat() else f"{int(when[k][8:10])} {date.fromisoformat(when[k][:10]):%B %Y}"} for k, a in (("added", "Added"), ("started", "Started"), ("last", "Last time"), ("finished", "Finished")) if len(when.get(k) or "") >= 10]
        app = feats.app_of(it)
        if app:
            out["play"], out["hasFeats"] = f"steam://run/{app}", True
        elif kind == "game" and ex.get("epic_app"):
            out["play"] = f"com.epicgames.launcher://apps/{urllib.parse.quote(ex['epic_app'], safe='')}?action=launch&silent=true"
    facts = [[a, b] for a, b in whole.get("facts") or []]
    scores = [dict(x) for x in whole.get("scores") or []]
    score = (card or {}).get("score") or ex.get("tmdb_score") or ex.get("steam_score")
    if score and kind != "music" and not scores:
        scores = [{"label": (card or {}).get("source") or ("Steam" if kind == "game" else "TMDB"), "value": f"{round(score * 10)}%" if kind == "game" else f"{score:.1f}"}]
    out["scores"] = [{"label": x["label"], "value": x["value"], "text": x.get("sub") or "", "url": x.get("url") or ""} for x in scores]
    if kind == "game" and S._hours(it or {}) and not out.get("hasFeats"):       # a game on Steam has a part of its own for that
        facts.insert(0, ["Your time", f"{S._hours(it):,.0f} hours" if S._hours(it) >= 10 else f"{S._hours(it):g} hours"])
    out["facts"] = [{"label": a, "value": str(b)} for a, b in facts if b]
    out["needs"], out["needsTitle"] = [{"label": a, "value": b} for a, b in whole.get("needs") or []], whole.get("needs_title")
    out["themes"] = ", ".join(t for t in whole.get("themes") or [] if not {t.casefold(), *(g.casefold() for g in W.canon([t]))} & {g.casefold() for g in genres[:5]})        # the kinds stand right above it already
    out["story"], out["storyTitle"] = whole.get("story"), whole.get("story_title")
    out["cast"], out["makers"] = _faces(whole.get("cast")), _faces(whole.get("makers"))
    out["castTitle"] = whole.get("cast_title") or {"anime": "Characters", "manga": "Characters", "book": "Written by", "music": "Artists"}.get(kind, "Cast")
    out["badges"] = [{"title": b["name"], "poster": b["img"]} for b in whole.get("badges") or []]
    out["videos"] = [S._clean({"title": v["title"], "sub": v.get("sub"), "wide": v.get("img"), "tube": v.get("tube"), "stream": v.get("stream")}) for v in whole.get("videos") or []]
    out["reviews"] = [S._clean({"title": r["who"], "meta": r.get("score"), "blurb": r["text"], "url": r.get("url"), "sub": r.get("site")}) for r in whole.get("reviews") or []]
    out["songs"], out["songsTitle"] = _songs(whole.get("tracks"), have, by_id), whole.get("tracks_title")
    out["top"], out["topTitle"] = _songs(whole.get("top"), have, by_id), whole.get("top_title")
    w = whole.get("where") or {}
    if w.get("names"):
        out["where"] = f"In {w['region']}: " + ", ".join(w["names"])
        out["whereLink"] = w.get("link")
    elif w.get("links"):
        out["where"], out["whereLink"] = "Streams on " + ", ".join(a for a, _ in w["links"]), w["links"][0][1]
    if whole.get("trailer"):
        out["trailer"] = "https://www.youtube.com/watch?v=" + whole["trailer"]
    out["shots"], out["posters"], out["postersTitle"] = _shots(whole.get("shots")), _shots(whole.get("posters")) if len(whole.get("posters") or []) > 1 else [], whole.get("posters_title") or "Posters"
    out["hasEpisodes"] = known_page and (kind in ("tv", "anime", "manga"))
    rows, sq = [], "square" if kind == "music" else "tall"

    def tiles(cards, line=lambda c: None):
        return [_tile({**W.dress(c, taste), "in": have.find(c)}, by_id, taste, line(c)) for c in cards]
    if whole.get("related"):
        near = [{**x, "sub": "This one" if c["key"] == key else c.get("rel") or ""} for x, c in zip(tiles(whole["related"]), whole["related"])]
        seen = sum(1 for x in near if x.get("mine"))
        rows.append({"title": whole.get("related_title") or "Before, after and around it", "note": f"{seen} of {len(near)} in your library" if kind == "movie" else "", "shape": sq, "tiles": near, "near": True})
    if whole.get("albums"):
        rows.append({"title": "Albums", "shape": "square", "tiles": [S._clean({**a, "kind": "album"}) for a in whole["albums"]]})
    if whole.get("similar"):
        no = me.turned_down(mine)
        rows.append({"title": whole.get("similar_title") or "More like this", "shape": sq, "tiles": tiles([c for c in whole["similar"] if c["key"] not in no or have.find(c)])})
    out["rows"] = [r for r in rows if r["tiles"]]
    if kind == "music" and (key or "").startswith("deezer-"):
        out["hear"] = key[7:]
    out["feedback"] = (mine["feedback"].get(key) or {}).get("v")
    out["places"] = places(it, card) if places else []
    out["loading"] = not full and (known_page or not tried)
    if full and (whole or {}).get("part"):
        out["part"] = True
    return S._clean(out)


# ------------------------------------------------------------------ you

def _ago(iso):
    try:
        n = (date.today() - date.fromisoformat(iso[:10])).days
    except ValueError:
        return ""
    return "Today" if n <= 0 else "Yesterday" if n == 1 else f"{n} days ago" if n < 7 else f"{date.fromisoformat(iso[:10]):%d %B}".lstrip("0")


def profile(accounts):
    lib, mine = library(), me.load()
    items, t, y = [i for i in lib["items"] if not i.get("hidden")], W.taste(lib, mine), date.today().year
    of = {k: [i for i in items if i["medium"] == k] for k in (*W.KINDS, "learning")}
    rated = [i for i in items if i.get("rating") is not None and i["medium"] in ("movie", "tv", "anime", "manga", "book", "game")]
    hours = sum(S._hours(i) for i in of["game"])
    screen = of["movie"] + of["tv"] + of["anime"]
    done = [i for i in screen if i["status"] == "completed"]
    eps = sum((i.get("progress") or {}).get("done") or 0 for i in of["tv"] + of["anime"] if (i.get("progress") or {}).get("unit") == "episodes")
    stats = [("Films watched", len([i for i in of["movie"] if i["status"] == "completed"])), ("Series and anime finished", len([i for i in of["tv"] + of["anime"] if i["status"] == "completed"])), ("Episodes", eps),
             ("Hours in games", round(hours)), ("Songs kept", len(of["music"])), ("Books and manga read", len([i for i in of["book"] + of["manga"] if i["status"] == "completed"]))]
    avg = sorted(((g, a, n) for g, (a, n) in t["avg"].items() if n >= 6), key=lambda x: -x[1])
    share: dict = {}
    for i in done:
        for g in W.canon(i.get("genres")):
            share[g] = share.get(g, 0) + 1
    top = sorted(share, key=lambda g: -share[g])[:8]
    hist = [0] * 10
    for i in rated:
        hist[max(1, min(10, round(i["rating"]))) - 1] += 1
    fav = sorted((i for i in items if (i.get("rating") or 0) >= 9.5 or i.get("favorite")), key=lambda i: (i.get("rating") or 0, S.last(i)), reverse=True)
    played = sorted((i for i in of["game"] if S._hours(i)), key=lambda i: -S._hours(i))
    who: dict = {}
    for i in of["music"]:
        for a in filter(None, (i.get("creator") or "").split(", ")):
            who[a] = who.get(a, 0) + 1
    duo = [i for i in of["learning"] if i["ids"].get("duolingo")]
    lately = [{"title": e["title"] or e.get("note"), "sub": {"finished": "Finished", "episodes": f"{e.get('n') or 1} episode{'s' if (e.get('n') or 1) != 1 else ''}", "chapters": f"{e.get('n') or 1} chapter{'s' if (e.get('n') or 1) != 1 else ''}"}.get(e["what"], "Note") + ", " + _ago(e["date"]).lower(),
               "poster": covers.chosen([e["ref"]] if e.get("ref") else []).get("poster") or e.get("poster"), "id": e.get("ref"), "kind": e.get("medium")} for e in mine["diary"][:20]]
    if not lately:                                # nothing logged here yet: what the sites say you did last
        lately = [{"title": i["title"], "sub": _ago(S.last(i)), "poster": S.from_item(i).get("poster"), "id": i["id"], "kind": i["medium"]} for i in sorted((i for i in items if i["medium"] != "music" and S.last(i)), key=S.last, reverse=True)[:20]]
    goals = []
    for k, label in (("movie", "Films"), ("tv", "Series and anime"), ("book", "Books and manga"), ("game", "Games")):
        g = mine["goals"].get(k)
        n = g["n"] if g and g.get("year") == y else 0
        kinds = {"tv": ("tv", "anime"), "book": ("book", "manga")}.get(k, (k,))
        got = sum(1 for i in items if i["medium"] in kinds and i["status"] == "completed" and ((i.get("dates") or {}).get("finished") or "").startswith(str(y)))
        goals.append({"kind": k, "label": label, "n": n, "done": got})
    log = (load_json(SYNC_LOG, []) or [{}])[0].get("at")
    line = []
    if avg:
        line.append(f"You rate {avg[0][0]} highest")
    if played:
        line.append(f"{played[0]['title']} has had most of your time")
    if who:
        line.append(f"{max(who, key=who.get)} is the artist you keep most")
    rows = [S.row("Your favourites", "", "tall", [S.from_item(i, sub=f"You gave it {i['rating']:g}" if i.get("rating") else S.ONE[i["medium"]]) for i in fav if i["medium"] != "music"], n=30),
            {"title": "Lately", "shape": "tall", "tiles": [S._clean(x) for x in lately]} if lately else None,
            S.row("Most of your hours", "", "tall", [S.from_item(i) for i in played], n=20)]
    wide = [i for i in fav or sorted(done, key=S.last, reverse=True) if i["medium"] in ("movie", "tv", "anime", "game") and (i.get("extra") or {}).get("backdrop")][:14]
    own = prefs.who()
    return {**own, "art": S.from_item(wide[date.today().toordinal() % len(wide)])["back"] if wide and own["banner"] == "auto" else "", "line": ". ".join(line) + "." if line else "", "stats": [{"label": a, "n": b} for a, b in stats if b],
            "genres": [{"label": g, "n": share[g], "share": round(share[g] / max(share.values()), 3), "note": f"{t['avg'][g][0]:.1f}" if g in t["avg"] and t["avg"][g][1] >= 5 else ""} for g in top],
            "hist": hist, "average": round(sum(i["rating"] for i in rated) / len(rated), 1) if rated else 0, "rated": len(rated), "goals": goals, "year": y,
            "courses": sorted(({"label": i["title"], "n": (i.get("progress") or {}).get("done") or 0} for i in duo), key=lambda c: -c["n"])[:6], "xp": next((i["extra"].get("total_xp") for i in duo if i["extra"].get("total_xp")), 0),
            "rows": [r for r in rows if r], "accounts": [a for a in accounts if a["state"] in ("ok", "bad")], "updated": _ago(log) if log else "", "total": len(items)}
