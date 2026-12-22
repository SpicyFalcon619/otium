"""Cover art for games and films that the main sources left without one.

Order of tries: Steam's store search (a close name match), then Wikipedia's article image for the game or film.
DLC and bundles ("Apex Legends: Loba Free Unlock Bundle") borrow the art of the game they belong to.
Results are cached per library item in data/cache/art.json and laid over the library by build_library().
"""
from __future__ import annotations

import json
import re
import urllib.parse

from core import DATA, LIBRARY, load_json, norm_title, save_json

TAIL = re.compile(r"\s*[-:–]\s*(?:.*?\b(?:bundle|pack|unlock|gift|status|welcome|starter|founder'?s?|edition|upgrade|dlc|season \w+|"
                  r"premium|definitive|deluxe|complete|collection|legendary|afterlife)\b.*)$", re.I)


def _wiki(title, kind, http):
    q = urllib.parse.urlencode({"action": "query", "format": "json", "generator": "search", "gsrsearch": f"{title} {kind}",
                                "gsrlimit": 4, "prop": "pageimages", "piprop": "thumbnail", "pithumbsize": 600})
    try:
        d = json.loads(http(f"https://en.wikipedia.org/w/api.php?{q}"))
    except RuntimeError:
        return None
    want = norm_title(title)
    pages = sorted((d.get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
    for p in pages:
        name = norm_title(re.sub(r"\s*\(.*?\)\s*$", "", p.get("title", "")))
        if name == want and (p.get("thumbnail") or {}).get("source"):
            return p["thumbnail"]["source"]
    # Many game articles carry their cover as a separate file that the quick lookup leaves out: find it among the page's images
    for p in pages:
        name = norm_title(re.sub(r"\s*\(.*?\)\s*$", "", p.get("title", "")))
        if name != want:
            continue
        try:
            imgs = json.loads(http("https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode(
                {"action": "query", "format": "json", "titles": p["title"], "prop": "images", "imlimit": 40})))
            files = [i["title"] for pg in imgs["query"]["pages"].values() for i in pg.get("images", [])
                     if re.search(r"cover|box|poster|front|art|logo", i["title"], re.I) and not re.search(r"icon|commons-logo|wiki|symbol|flag", i["title"], re.I)]
            if not files:   # plain file names ("Death Stranding.jpg"): the first real picture on a game's page is its cover
                junk = r"icon|logo|wiki|symbol|flag|question|edit|ambox|folder|portal|stub|padlock|protection|commons|screenshot|gameplay"
                files = [i["title"] for pg in imgs["query"]["pages"].values() for i in pg.get("images", [])
                         if re.search(r"\.(jpe?g|png)$", i["title"], re.I) and not re.search(junk, i["title"], re.I)][:1]
            for f in files[:3]:
                info = json.loads(http("https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode(
                    {"action": "query", "format": "json", "titles": f, "prop": "imageinfo", "iiprop": "url", "iiurlwidth": 600})))
                for pg in info["query"]["pages"].values():
                    ii = (pg.get("imageinfo") or [{}])[0]
                    if ii.get("thumburl") or ii.get("url"):
                        return ii.get("thumburl") or ii["url"]
        except (RuntimeError, KeyError, ValueError):
            continue
    return None


def _steam(title, http, search_cache, art):
    from connectors import _steam_find
    app = _steam_find(title, search_cache)
    return art(app) if app else None


def fill(say=print):
    """Look up art for every library item that has none. Returns how many were found."""
    import connectors as C
    lib = load_json(LIBRARY, {}) or {}
    path = DATA / "cache" / "art.json"
    cache = load_json(path, {}) or {}
    names_cache = load_json(DATA / "cache" / "steam-names.json", {}) or {}
    search_cache = load_json(DATA / "cache" / "steam-search.json", {}) or {}
    todo = [i for i in lib.get("items", []) if not i.get("poster") and i["medium"] in ("game", "movie", "tv")
            and cache.get(i["id"], {}).get("tried") != 4]
    found = 0
    for n, it in enumerate(todo, 1):
        title = it["title"]
        base = TAIL.sub("", title).strip() or title
        kind = {"game": "video game", "movie": "film", "tv": "television series"}[it["medium"]]
        url = None
        if it["medium"] == "game":
            url = _steam(title, C.http, search_cache, lambda a: C._steam_art(a, names_cache))
        url = url or _wiki(title, kind, C.http)
        if not url and base != title:
            if it["medium"] == "game":
                url = _steam(base, C.http, search_cache, lambda a: C._steam_art(a, names_cache))
            url = url or _wiki(base, kind, C.http)
        cache[it["id"]] = {"poster": url, "tried": 4}
        found += bool(url)
        if n % 25 == 0:
            save_json(path, cache)
            save_json(DATA / "cache" / "steam-search.json", search_cache)
            say(f"  covers: {n} of {len(todo)} looked up")
    save_json(path, cache)
    save_json(DATA / "cache" / "steam-search.json", search_cache)
    save_json(DATA / "cache" / "steam-names.json", names_cache)
    if todo:
        say(f"  covers: found {found} of {len(todo)} missing")
    return found
