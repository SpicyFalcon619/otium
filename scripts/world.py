"""The world outside your library: things you do not have, for every kind, and why each one might suit you.

Seven pools (films, series, anime, manga, games, books, music) are kept in data/cache/world/. Every refresh adds new slices
(your best genres, a random page of a random decade, other languages, little-known but loved, what is trending), so the pools
keep changing instead of returning the same list. Anything already in your library, or that you turned down, is left out
when the pools are read, never when they are built.

Sources: TMDB (needs the user's free key), AniList, Steam and SteamSpy, Open Library, Deezer. Only titles, artists, tags and
public ids are sent to them, never who is asking.
"""
from __future__ import annotations

import html
import json
import math
import random
import re
import threading
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from core import DATA, LIBRARY, clean_title, load_config, load_json, norm_title, now_iso, save_json

KINDS = ["movie", "tv", "anime", "manga", "game", "book", "music"]
POOL_DIR = DATA / "cache" / "world"
STEAM_CACHE = DATA / "cache" / "steam.json"
CAP = 520                     # cards kept per kind; the oldest leave first
FRESH_FOR = 20 * 3600         # seconds before a pool is topped up again
TMDB = "https://api.themoviedb.org/3"
TIMG = "https://image.tmdb.org/t/p/"
STATE = {"running": False, "note": "", "errors": {}}
_LOCK = threading.Lock()

# ------------------------------------------------------------------ one vocabulary for genres
# Every site names genres its own way. Taste, moods and filters all work on these names.
CANON = {
    "action": "Action", "adventure": "Adventure", "animation": "Animation", "comedy": "Comedy", "crime": "Crime", "documentary": "Documentary",
    "drama": "Drama", "family": "Family", "kids": "Family", "fantasy": "Fantasy", "history": "History", "historical": "History", "horror": "Horror",
    "music": "Music", "musical": "Music", "mystery": "Mystery", "detective": "Mystery", "psychological": "Psychological", "romance": "Romance",
    "science fiction": "Sci-Fi", "sci-fi": "Sci-Fi", "sci fi": "Sci-Fi", "space": "Sci-Fi", "cyberpunk": "Sci-Fi", "mecha": "Sci-Fi", "slice of life": "Slice of Life",
    "sports": "Sports", "sport": "Sports", "football (soccer)": "Sports", "supernatural": "Supernatural", "thriller": "Thriller", "suspense": "Thriller",
    "tense": "Thriller", "war": "War", "politics": "War", "military": "War", "western": "Western",
    "rpg": "RPG", "action rpg": "RPG", "jrpg": "RPG", "crpg": "RPG", "role-playing": "RPG", "fps": "Shooter", "shooter": "Shooter", "tactical": "Strategy",
    "third-person shooter": "Shooter", "strategy": "Strategy", "rts": "Strategy", "turn-based strategy": "Strategy", "tower defense": "Strategy",
    "simulation": "Simulation", "building": "Simulation", "management": "Simulation", "city builder": "Simulation", "survival": "Survival",
    "open world": "Open World", "open world survival craft": "Survival", "sandbox": "Open World", "story rich": "Story Rich", "narrative": "Story Rich",
    "choices matter": "Story Rich", "puzzle": "Puzzle", "roguelike": "Roguelike", "roguelite": "Roguelike", "souls-like": "Souls-like", "racing": "Racing",
    "platformer": "Platformer", "metroidvania": "Platformer", "co-op": "Co-op", "online co-op": "Co-op", "local co-op": "Co-op", "multiplayer": "Multiplayer",
    "competitive": "Multiplayer", "pvp": "Multiplayer", "esports": "Multiplayer", "relaxing": "Relaxing", "cozy": "Relaxing", "casual": "Relaxing",
    "fighting": "Fighting", "stealth": "Stealth", "visual novel": "Story Rich", "anime": "Anime style", "atmospheric": "Atmospheric",
    "biography": "Biography", "philosophy": "Ideas", "popular science": "Ideas", "psychology": "Ideas", "self-help": "Ideas", "essays": "Ideas",
    "award winning": None, "tv movie": None, "news": None, "reality": "Reality", "talk": None, "soap": "Drama",
}


def canon(names, limit=6):
    out = []
    for n in names or []:
        for part in re.split(r"\s*&\s*|\s*/\s*|,\s*", n or ""):
            c = CANON.get(part.strip().lower())
            if c and c not in out:
                out.append(c)
    return out[:limit]


def _get(url, data=None, timeout=20, retries=1):
    from connectors import http
    return json.loads(http(url, data=data, timeout=timeout, retries=retries))


def _short(text, n=300):
    """A few lines of a text. It stops where a sentence ends, when one does not too early."""
    t = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text or "")).strip()
    if len(t) <= n:
        return t
    end = max((m.end() for m in re.finditer(r"(?<!\b[A-Z])(?<!\b(?:Mr|Dr|vs|St|Jr))(?<!\bMrs)[.!?][\"”’)]?(?=\s)", t[:n + 1])), default=0)
    return t[:end] if end >= n * 0.45 else re.sub(r"\s+\S*$", "", t[: n - 1]) + "…"


def _pmap(fn, args, workers=8):
    """Run fn over args at once; a slice that fails is dropped (and remembered), the rest still arrive."""
    def safe(a):
        try:
            return fn(a)
        except Exception as e:
            STATE["errors"][str(e)[:80]] = STATE["errors"].get(str(e)[:80], 0) + 1
            return None
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return [r for r in pool.map(safe, args) if r is not None]


# ------------------------------------------------------------------ what you have, and what you like

class Have:
    """Is this thing already in the library? Film and series numbers on TMDB overlap, so they are kept apart."""

    def __init__(self, lib):
        self.ids, self.names, self.artists = {}, {}, set()
        for it in lib.get("items", []):
            m = it["medium"]
            for k, v in it["ids"].items():
                for g in self._groups(k, m):
                    self.ids[f"{g}:{v}"] = it["id"]
            titles = {it["title"], (it.get("extra") or {}).get("alt_title"), (it.get("extra") or {}).get("original_title")}
            titles |= {s.get("title") for s in it.get("sources", [])}
            for t in filter(None, titles):
                n = norm_title(t)
                if not n:
                    continue
                if m == "music":
                    for a in (it.get("creator") or "").split(", "):
                        self.names[("music", n, norm_title(a))] = it["id"]
                else:
                    self.names[(self._fam(m), n, it.get("year"))] = it["id"]
                    if m in ("game", "book", "manga"):
                        self.names[(self._fam(m), n, None)] = it["id"]
            if m == "music":
                self.artists |= {norm_title(a) for a in (it.get("creator") or "").split(", ") if a}

    @staticmethod
    def _fam(m):
        return "screen" if m in ("movie", "tv", "anime") else m

    @staticmethod
    def _groups(k, m):
        if k != "tmdb":
            return [k + ("-manga" if m == "manga" and k in ("mal", "anilist") else "")]
        return {"movie": ["tmdb-movie"], "tv": ["tmdb-tv"]}.get(m, ["tmdb-movie", "tmdb-tv"])

    def find(self, c):
        for k, v in (c.get("ids") or {}).items():
            for g in self._groups(k, c["medium"]):
                hit = self.ids.get(f"{g}:{v}")
                if hit:
                    return hit
        fam, n = self._fam(c["medium"]), norm_title(c["title"])
        if c["medium"] == "music":
            return next((self.names[k] for a in (c.get("creator") or "").split(", ") if (k := ("music", n, norm_title(a))) in self.names), None)
        if not n:
            return None
        y = c.get("year")
        years = [y] if fam == "screen" else [y, None]
        if fam == "screen" and y:
            years += [y - 1, y + 1]          # festival and release years differ by one between sites
        return next((self.names[(fam, n, x)] for x in years if (fam, n, x) in self.names), None)


def liked(i):
    """Rated 8 or more, or marked as a favourite."""
    return (i.get("rating") or 0) >= 8 or bool(i.get("favorite"))


def taste(lib, me=None):
    """How far each genre sits above or below your average, from your ratings, held back when there are few of them.
    Hours in games are only a weak sign of interest (they say what you play, not whether you liked it) and are kept separate."""
    rated = [(i, i["rating"]) for i in lib.get("items", []) if i.get("rating") is not None and i["medium"] in ("movie", "tv", "anime", "game")]
    mean = sum(r for _, r in rated) / len(rated) if rated else 7.5
    sums, seen = {}, {}
    for it, r in rated:
        for g in canon(it.get("genres")):
            sums.setdefault(g, []).append(r)
    for it in lib.get("items", []):
        if it["medium"] in ("movie", "tv", "anime", "manga", "book") and it["status"] in ("completed", "in_progress", "planned"):
            for g in canon(it.get("genres")):
                seen[g] = seen.get(g, 0) + 1
    top = max(seen.values(), default=1)
    aff = {g: sum(r - mean for r in rs) / (len(rs) + 8) for g, rs in sums.items()}
    for g, n in seen.items():
        aff[g] = aff.get(g, 0) + 0.35 * math.sqrt(n / top)
    play = {}
    for it in lib.get("items", []):
        p = it.get("progress") or {}
        if it["medium"] == "game" and p.get("unit") == "minutes" and p.get("done"):
            for g in canon(it.get("genres"), 8):
                play[g] = play.get(g, 0) + math.log1p(p["done"] / 60)
    pt = max(play.values(), default=1)
    play = {g: v / pt for g, v in play.items()}
    for f in ((me or {}).get("feedback") or {}).values():      # what you turn down or take teaches it, gently
        step = {"no": -0.06, "yes": 0.05}.get(f.get("v"), 0)
        for g in f.get("genres") or []:
            aff[g] = max(-0.9, min(1.2, aff.get(g, 0) + step))
    return {"mean": mean, "aff": aff, "play": play, "avg": {g: (sum(rs) / len(rs), len(rs)) for g, rs in sums.items()}}


LATER = re.compile(r"\s*[-:\u2013\u2014(]*\s*\b(?:(?:the\s+)?final\s+season|season\s+\d+|\d+(?:st|nd|rd|th)\s+(?:season|stage)|(?:second|third|fourth|fifth|sixth)\s+season|part\s+(?:\d+|two|three|four|five|[ivx]+)|cour\s+\d+|recap|vol(?:ume|\.)?\s*\d+)\b.*$|\s+(?:[ivx]{2,4}|\d)\s*$", re.I)
SMALL = {"the", "a", "an", "of", "and", "to", "in", "on", "with", "for", "s"}


def saga(title):
    """What all parts of one story are called: "Attack on Titan Season 3 Part 2" and "Attack on Titan" are the same, "Harry Potter and the ..." are one."""
    t = re.split(r":\s|\s[-\u2013\u2014]\s?", title or "")[0]
    t = LATER.sub("", t) if len(LATER.sub("", t).strip()) > 1 else t
    words = [w for w in norm_title(t).split() if w not in SMALL]
    return " ".join(words[:2]) or norm_title(title)


def one_each(cards):
    """One card for each story, in the order they came: the first one of it that is no later part, or else the first."""
    best: dict = {}
    for c in cards:
        k = saga(c["title"])
        if k not in best or late(best[k]) and not late(c):
            best[k] = c                             # takes the place of the part that came first
    return list(best.values())


def late(c):
    """Whether something comes before it that has to be seen first. AniList says so for anime; everything else is judged by its name."""
    return bool(c["needs"]) if "needs" in c else bool(LATER.search(c["title"]))


def distinct(titles):
    """Three seasons of one show are one reason, not three."""
    out, seen = [], set()
    for x in titles or []:
        k = " ".join(norm_title(x).split()[:2])
        if k not in seen:
            seen.add(k)
            out.append(x)
    return out


def score(c, t):
    """One number for sorting, never shown as if it were a measurement."""
    gs = c.get("genres") or []
    aff = sum(t["aff"].get(g, -0.02) for g in gs) / max(len(gs), 1) if gs else 0
    if c["medium"] == "game" and gs:
        aff = 0.55 * aff + 0.75 * sum(t["play"].get(g, 0) for g in gs) / len(gs)
    votes = c.get("votes") or 0
    prior = {"movie": 300, "tv": 200, "anime": 4000, "manga": 1500, "game": 4000, "book": 40}.get(c["medium"], 100)
    q = ((c.get("score") or 6.8) * votes + 6.8 * prior) / (votes + prior) if c.get("score") else 6.8
    seeds = min(len(distinct(c.get("because"))), 4)
    return round(aff * 2.2 + (q - 6.8) * 0.55 + seeds * 0.45, 3)


def reason(c, t):
    """The plain reason a card is shown. Only true statements about the user's own data."""
    b = distinct(c.get("because"))
    if c["medium"] == "music":
        return f"For fans of {b[0]}" + (f" and {b[1]}" if len(b) > 1 else "") if b else "From somewhere new"
    if b and c["medium"] == "manga" and norm_title(b[0]) == norm_title(c["title"]):
        return "You liked the anime"
    if b:
        return f"Because you liked {b[0]}" + (f" and {b[1]}" if len(b) > 1 else "")
    gs = c.get("genres") or []
    if c["medium"] == "game":
        told = sorted((g for g in gs if t["play"].get(g, 0) >= 0.12), key=lambda g: (g in ("Action", "Multiplayer"), -t["play"][g]))   # the telling tags first
        if told and t["play"][told[0]] > 0.12:
            return f"{' and '.join(told[:2])}, like games you put hours into"
    best = max((g for g in gs if t["avg"].get(g, (0, 0))[1] >= 8), key=lambda g: t["avg"][g][0], default=None)
    if best and t["avg"][best][0] >= t["mean"]:
        return f"You rate {best} {t['avg'][best][0]:.1f} on average"
    if "trending" in (c.get("tags") or []):
        return "Popular this week"
    if "gem" in (c.get("tags") or []):
        return "Loved by the few who found it"
    if sum(n for _, n in t["avg"].values()) < 40:           # too little is known to say what is usual for you
        return "Highly rated" if (c.get("score") or 0) >= 7.8 and (c.get("votes") or 0) >= 500 else "Something to try"
    return "Outside your usual"


# ------------------------------------------------------------------ films and series (TMDB)

G_MOVIE = {28: "Action", 12: "Adventure", 16: "Animation", 35: "Comedy", 80: "Crime", 99: "Documentary", 18: "Drama", 10751: "Family", 14: "Fantasy",
           36: "History", 27: "Horror", 10402: "Music", 9648: "Mystery", 10749: "Romance", 878: "Sci-Fi", 53: "Thriller", 10752: "War", 37: "Western"}
G_TV = {10759: "Action & Adventure", 16: "Animation", 35: "Comedy", 80: "Crime", 99: "Documentary", 18: "Drama", 10751: "Family", 9648: "Mystery",
        10765: "Sci-Fi & Fantasy", 10768: "War & Politics", 37: "Western", 10762: "Kids", 10764: "Reality"}
LANGS = ["ko", "ja", "hi", "es", "fr", "bn", "de", "it", "da", "sv", "tr", "pt", "zh", "ta", "ml", "fa", "ar", "pl", "no", "th"]


def tmdb_card(r, kind=None, tags=(), because=None):
    kind = kind or r.get("media_type")
    if kind not in ("movie", "tv") or r.get("adult") or r.get("softcore"):
        return None
    day = r.get("release_date") or r.get("first_air_date") or ""
    names = [(G_MOVIE if kind == "movie" else G_TV).get(i, "") for i in r.get("genre_ids") or []] or [g["name"] for g in r.get("genres") or []]
    return {"key": f"tmdb-{kind}-{r['id']}", "medium": kind, "title": r.get("title") or r.get("name"), "year": int(day[:4]) if day[:4].isdigit() else None,
            "date": day or None, "poster": TIMG + "w500" + r["poster_path"] if r.get("poster_path") else None,
            "bd": TIMG + "w1280" + r["backdrop_path"] if r.get("backdrop_path") else None, "overview": _short(r.get("overview")),
            "score": round(r.get("vote_average") or 0, 1) or None, "votes": r.get("vote_count") or 0, "genres": canon(names), "lang": r.get("original_language"),
            "url": f"https://www.themoviedb.org/{kind}/{r['id']}", "source": "TMDB", "pop": round(r.get("popularity") or 0), "ids": {"tmdb": str(r["id"])}, "tags": list(tags),
            "because": [because] if because else []}


def tmdb_get(path, key, **q):
    q = {k.replace("__", "."): v for k, v in q.items()}
    return _get(f"{TMDB}/{path}?{urllib.parse.urlencode({'api_key': key, 'include_adult': 'false', **q})}")


def pool_screen(kind, lib, t, key, rnd):
    if not key:
        import catalog
        return catalog.simkl_pool(kind, lib)
    day = "primary_release_date" if kind == "movie" else "first_air_date"
    names = G_MOVIE if kind == "movie" else G_TV
    like = sorted(names, key=lambda i: -max((t["aff"].get(g, -1) for g in canon([names[i]])), default=-1))
    jobs = []

    def disc(tags, pages, **q):
        jobs.append((f"discover/{kind}", {"page": rnd.randint(1, pages), **q}, tags))
    for g in like[:6]:
        disc([], 12, with_genres=g, vote_count__gte=400, vote_average__gte=7, sort_by="popularity.desc")
        disc(["gem"], 6, with_genres=g, vote_count__gte=90, vote_count__lte=900, vote_average__gte=7.3, sort_by="vote_average.desc")
    for g in rnd.sample(like[6:], min(3, len(like[6:]))):
        disc(["wild"], 5, with_genres=g, vote_count__gte=250, vote_average__gte=7.1, sort_by="vote_count.desc")
    for d in rnd.sample([1950, 1960, 1970, 1980, 1990, 2000, 2010, 2020], 5):
        disc([], 4 if d >= 1980 else 2, **{f"{day}.gte": f"{d}-01-01", f"{day}.lte": f"{d + 9}-12-31"}, vote_count__gte=250, vote_average__gte=7.2, sort_by="vote_count.desc")
    import catalog
    home = catalog.spoken()[:3]
    for lang in {*home, "es", "de", "hi", *rnd.sample(LANGS, 6)}:
        small = lang in catalog.FEW
        for sort in ("vote_count.desc", "popularity.desc") if lang in home else ("vote_count.desc",):       # where you are: the well known ones, and what is new
            disc(["abroad"], 1 if small else 3, with_original_language=lang, vote_count__gte=5 if small else 70, vote_average__gte=6 if lang in home else 6.8, sort_by=sort)
    disc(["wild"], 90, vote_count__gte=200, vote_average__gte=6.5, sort_by="popularity.desc")
    disc(["wild"], 90, vote_count__gte=200, vote_average__gte=6.5, sort_by="popularity.desc")
    if kind == "movie":
        for g in like[:3]:
            disc(["short"], 4, with_genres=g, with_runtime__gte=60, with_runtime__lte=96, vote_count__gte=300, vote_average__gte=6.9, sort_by="vote_count.desc")
    else:
        disc(["short"], 8, with_runtime__lte=32, with_runtime__gte=10, vote_count__gte=150, vote_average__gte=7.3, sort_by="vote_count.desc")
        disc(["short"], 8, with_type=2, vote_count__gte=100, vote_average__gte=7.2, sort_by="vote_count.desc")       # miniseries
    jobs.append((f"trending/{kind}/week", {}, ["trending"]))
    loved = [i for i in lib["items"] if i["medium"] == kind and liked(i) and i["ids"].get("tmdb")]
    loved.sort(key=lambda i: -(i.get("rating") or 9))
    for it in loved[:16] + rnd.sample(loved[16:], min(12, len(loved[16:]))):
        jobs.append((f"{kind}/{it['ids']['tmdb']}/recommendations", {}, ("because", it["title"])))

    def run(job):
        path, q, tags = job
        because = tags[1] if isinstance(tags, tuple) else None
        out = []
        for r in tmdb_get(path, key, **q).get("results") or []:
            c = tmdb_card(r, kind, [] if because else tags, because)
            if not c or not c["poster"] or not c["overview"]:
                continue
            if because and ((c["score"] or 0) < 6.5 or c["votes"] < 120):
                continue
            if c["lang"] == "ja" and "Animation" in c["genres"]:      # those are in the anime pool, with better data
                continue
            out.append(c)
        return out
    return [c for part in _pmap(run, jobs) for c in part]


# ------------------------------------------------------------------ anime and manga (AniList)

AL = "https://graphql.anilist.co"
AL_F = """id idMal siteUrl type format episodes duration chapters seasonYear startDate{year month day} averageScore popularity genres isAdult countryOfOrigin
 description(asHtml:false) bannerImage coverImage{extraLarge large} title{romaji english} relations{edges{relationType(version:2) node{id type format}}}"""


def _before(m):
    """The numbers of what has to be seen first. A film or an extra that was made about a series earlier does not count, only the season before.
    "~" is any part of the same story: for a "Season 2" that follows an extra there."""
    own, name, before = m.get("format"), m["title"].get("english") or m["title"].get("romaji") or "", [e for e in (m.get("relations") or {}).get("edges") or [] if e["relationType"] == "PREQUEL"]
    got = [str(e["node"]["id"]) for e in (m.get("relations") or {}).get("edges") or [] if (e.get("node") or {}).get("type") == "ANIME" and m.get("type") == "ANIME"
            and (e["relationType"] == "PREQUEL" and (e["node"].get("format") in ("TV", "TV_SHORT") or e["node"].get("format") == own) or e["relationType"] == "PARENT" and own not in ("TV", "TV_SHORT") and e["node"].get("format") in ("TV", "TV_SHORT"))]
    return got or (["~"] if before and m.get("type") == "ANIME" and LATER.search(name) else [])


def al_card(m, tags=(), because=None):
    if not m or m.get("isAdult") or "Hentai" in (m.get("genres") or []) or m.get("format") in ("MUSIC", "NOVEL"):
        return None
    manga = m.get("type") == "MANGA"
    y = m.get("seasonYear") or (m.get("startDate") or {}).get("year")
    mins = (m.get("episodes") or 0) * (m.get("duration") or 0)
    return {"key": f"anilist-{m['id']}", "medium": "manga" if manga else "anime", "title": m["title"].get("english") or m["title"].get("romaji"), "year": y,
            "alt": m["title"].get("romaji"), "poster": (m.get("coverImage") or {}).get("extraLarge") or (m.get("coverImage") or {}).get("large"),
            "bd": m.get("bannerImage"), "overview": _short(re.sub(r"\(Source:.*?\)", "", m.get("description") or "")), "score": round((m.get("averageScore") or 0) / 10, 1) or None,
            "votes": m.get("popularity") or 0, "genres": canon(m.get("genres")), "lang": {"KR": "ko", "CN": "zh"}.get(m.get("countryOfOrigin"), "ja"), "url": m.get("siteUrl"),
            "source": "AniList", "ids": {k: str(v) for k, v in (("anilist", m["id"]), ("mal", m.get("idMal"))) if v}, "mins": mins or None,
            "fmt": (m.get("format") or "").replace("_", " ").title().replace("Tv", "TV") or None, "eps": m.get("episodes") or m.get("chapters"), **({"needs": _before(m)} if m.get("relations") else {}),
            "tags": list(tags) + (["short"] if 0 < mins <= 330 or m.get("format") == "ONE_SHOT" else []), "because": [because] if because else []}


def al_query(q, variables=None):
    return (_get(AL, data={"query": q, "variables": variables or {}}, retries=2).get("data") or {})


def pool_anilist(kind, lib, t, rnd):
    typ = "MANGA" if kind == "manga" else "ANIME"
    genres = ["Action", "Adventure", "Comedy", "Drama", "Fantasy", "Horror", "Mystery", "Psychological", "Romance", "Sci-Fi", "Slice of Life", "Sports", "Supernatural", "Thriller"]
    like = sorted(genres, key=lambda g: -t["aff"].get(g, -1))
    slices = [([], f'genre:"{g}",sort:POPULARITY_DESC,averageScore_greater:73,page:{rnd.randint(1, 4)}') for g in like[:4]]
    slices += [(["gem"], f'genre:"{g}",sort:SCORE_DESC,popularity_lesser:{40000 if kind == "anime" else 15000},popularity_greater:2500,averageScore_greater:76,page:{rnd.randint(1, 3)}') for g in like[:2]]
    slices += [(["wild"], f'genre:"{rnd.choice(like[6:])}",sort:SCORE_DESC,popularity_greater:5000,page:{rnd.randint(1, 3)}'),
               (["wild"], f"sort:POPULARITY_DESC,averageScore_greater:68,page:{rnd.randint(4, 30)}"), (["trending"], "sort:TRENDING_DESC,page:1")]
    slices += [(["abroad"], f"countryOfOrigin:{c},sort:POPULARITY_DESC,averageScore_greater:{70 if kind == 'anime' else 76},page:{rnd.randint(1, 2)}") for c in ("KR", "CN")]
    out = []
    for i in range(0, len(slices), 3):
        body = " ".join(f"p{n}:Page(perPage:36){{media(type:{typ},isAdult:false,{s[1].rsplit(',page', 1)[0]}){{{AL_F}}}}}".replace("Page(perPage:36)", f"Page(perPage:36,page:{s[1].rsplit('page:', 1)[1]})")
                        for n, s in enumerate(slices[i:i + 3]))
        data = al_query("query{" + body + "}")
        for n, (tags, _) in enumerate(slices[i:i + 3]):
            out += [al_card(m, tags) for m in (data.get(f"p{n}") or {}).get("media") or []]
        time.sleep(2.1)
    # what readers and viewers recommend after the ones you loved (for manga: the source of your favourite anime counts too)
    loved = sorted([i for i in lib["items"] if i["medium"] in ("anime", "manga") and liked(i) and i["ids"].get("anilist")], key=lambda i: -(i.get("rating") or 9))
    pick = loved[:14] + rnd.sample(loved[14:], min(10, len(loved[14:])))
    ids = {int(i["ids"]["anilist"]): i["title"] for i in pick}
    if ids:
        rel = f"relations{{edges{{relationType node{{{AL_F}}}}}}}" if kind == "manga" else ""
        data = al_query("query($i:[Int]){Page(perPage:24){media(id_in:$i){id title{english romaji} " + rel + " recommendations(sort:RATING_DESC,perPage:9){nodes{rating mediaRecommendation{" + AL_F + "}}}}}}", {"i": list(ids)})
        for m in (data.get("Page") or {}).get("media") or []:
            name = m["title"].get("english") or ids.get(m["id"])
            for n in m["recommendations"]["nodes"]:
                r = n.get("mediaRecommendation")
                if r and r.get("type") == typ and (n.get("rating") or 0) >= 3 and (r.get("averageScore") or 0) >= 68:
                    out.append(al_card(r, [], name))
            for e in (m.get("relations") or {}).get("edges") or []:
                if e["relationType"] in ("ADAPTATION", "SOURCE") and e["node"].get("type") == "MANGA":
                    out.append(al_card(e["node"], ["source"], name))
    return [c for c in out if c and c["poster"] and c["overview"]]


# ------------------------------------------------------------------ games (Steam)

STORE = "https://api.steampowered.com/IStoreBrowseService/GetItems/v1?input_json="
ASSET = "https://shared.cloudflare.steamstatic.com/store_item_assets/"
_TAGS: dict = {}


def steam_tags():
    if not _TAGS:
        _TAGS.update({t["tagid"]: t["name"] for t in _get("https://store.steampowered.com/tagdata/populartags/english")})
    return _TAGS


def steam_items(ids):
    """Store details for many games at once: name, art, tags, reviews, price. No key needed."""
    ids = [int(i) for i in ids]
    steam_tags()

    def batch(part):
        q = {"ids": [{"appid": a} for a in part], "context": {"language": "english", "country_code": "US"},
             "data_request": {"include_assets": True, "include_release": True, "include_basic_info": True, "include_tag_count": 12, "include_reviews": True, "include_screenshots": True}}
        return (_get(STORE + urllib.parse.quote(json.dumps(q))).get("response") or {}).get("store_items") or []
    return [x for part in _pmap(batch, [ids[i:i + 40] for i in range(0, len(ids), 40)], 4) for x in part if x.get("success") == 1 and x.get("name")]


STAND_IN = "portrait.png"       # the tall picture Steam makes by itself, the wide one with a smear above and below, when a studio gave it none


def _view(x, art):
    """A wide picture for behind the page: the studio's own, or else the game itself. The tinted one Steam makes comes last."""
    a, shots = x.get("assets") or {}, x.get("screenshots") or {}
    own = next((art(k) for k in ("library_hero", "raw_page_background", "page_background") if a.get(k) and "generated" not in a[k]), None)
    calm = shots.get("all_ages_screenshots") or ([] if set(x.get("content_descriptorids") or []) & {1, 3, 4} else shots.get("mature_content_screenshots")) or []
    first = min(calm, key=lambda s: s.get("ordinal") or 0, default={}).get("filename")
    return own or (ASSET + re.sub(r"\.jpg(?=\?|$)", ".1920x1080.jpg", first) if first else art("page_background"))


def steam_card(x, tags=(), because=None, mine=False):
    """A game from the shop. What is suggested is held to a stricter taste than what somebody owns (`mine`)."""
    if not mine and (x.get("type") != 0 or set(x.get("content_descriptorids") or []) & {3, 4}):       # games only; nothing sexual
        return None
    a = x.get("assets") or {}
    form = a.get("asset_url_format") or ""

    def art(name):
        return ASSET + form.replace("${FILENAME}", a[name]) if form and a.get(name) else None
    tall = None if (a.get("library_capsule") or "").endswith(STAND_IN) else art("library_capsule")
    rev = (x.get("reviews") or {}).get("summary_filtered") or {}
    names = [steam_tags().get(i, "") for i in x.get("tagids") or []]
    if not mine and {"NSFW", "Hentai", "Sexual Content"} & set(names[:8]):
        return None
    out = x.get("release") or {}
    when = min(filter(None, (out.get("original_release_date"), out.get("steam_release_date"))), default=None)      # a game is as old as it is, not as its page on Steam
    price = x.get("best_purchase_option") or {}
    basic = x.get("basic_info") or {}
    soon = bool(out.get("is_coming_soon"))
    return {"key": f"steam-{x['appid']}", "medium": "game", "title": clean_title(x["name"]), "year": time.gmtime(when).tm_year if when else None,
            "date": time.strftime("%Y-%m-%d", time.gmtime(when)) if when else None, "poster": tall or art("header"), "alt_poster": art("header"),
            "bd": _view(x, art), "overview": _short(basic.get("short_description")), "score": round(rev["percent_positive"] / 10, 1) if rev.get("review_count") else None,
            "votes": rev.get("review_count") or 0, "genres": canon(names, 7), "labels": names[:8], "creator": ", ".join(d["name"] for d in (basic.get("developers") or [])[:2]) or None,
            "price": "Free" if x.get("is_free") else price.get("formatted_final_price"), "off": price.get("discount_pct") or None, "soon": soon or None,
            "url": f"https://store.steampowered.com/app/{x['appid']}", "source": "Steam", "ids": {"steam": str(x["appid"])}, "tags": list(tags), "because": [because] if because else []}


SPY = ["Souls-like", "Story Rich", "Open World", "Action RPG", "Roguelike", "Co-op", "FPS", "Survival", "Detective", "Psychological Horror", "Sci-fi", "Racing", "Sports", "Puzzle",
       "Metroidvania", "Stealth", "Strategy", "Relaxing", "Indie", "Anime", "Mystery", "Building", "Free to Play", "Football (Soccer)", "Fighting", "Choices Matter", "Short", "Singleplayer", "Pixel Graphics", "Atmospheric"]


def pool_games(lib, t, rnd):
    liked = [x for x in SPY if any(t["play"].get(g, 0) > 0.4 or t["aff"].get(g, 0) > 0.25 for g in canon([x]))]
    pick = rnd.sample(liked, min(6, len(liked)))
    pick += rnd.sample([x for x in SPY if x not in pick], 5)
    found: dict = {}
    for tag in pick:
        try:
            rows = _get("https://steamspy.com/api.php?" + urllib.parse.urlencode({"request": "tag", "tag": tag}))
        except (RuntimeError, ValueError) as e:
            STATE["errors"][str(e)[:80]] = 1
            continue
        for r in rows.values():
            n = (r.get("positive") or 0) + (r.get("negative") or 0)
            ratio = (r.get("positive") or 0) / n if n else 0
            if n < 400 or ratio < 0.78:
                continue
            e = found.setdefault(r["appid"], set())
            if n < 9000 and ratio >= 0.9:
                e.add("gem")
            if tag not in liked:
                e.add("wild")
            if tag == "Short":
                e.add("short")
        time.sleep(1.05)                       # SteamSpy asks for one request a second
    ids = rnd.sample(sorted(found), min(320, len(found)))
    top = []
    try:
        feat = _get("https://store.steampowered.com/api/featuredcategories?cc=us&l=en")
        top = [i["id"] for k in ("top_sellers", "new_releases", "specials") for i in (feat.get(k) or {}).get("items") or [] if i.get("type") == 0]
    except (RuntimeError, ValueError):
        pass
    out = []
    for x in steam_items(dict.fromkeys(ids + top)):
        c = steam_card(x, sorted(found.get(x["appid"], ())) + (["trending"] if x["appid"] in top else []))
        if c and c["poster"] and c["overview"] and not c["soon"] and c["votes"] >= 200 and (c["score"] or 0) >= 7:
            out.append(c)
    was = load_json(pool_path("game"), {}) or {}
    if was.get("cards") and was.get("form") != OWNED:      # suggestions from before an update are read again as well
        here = {c["key"] for c in out}
        out += [c for c in map(steam_card, steam_items([k[6:] for k in was["cards"] if k.startswith("steam-") and k not in here])) if c and c["poster"]]
    return out


OWNED = 3                       # goes up when more is read about a game, so that yours and the suggested ones are all read again


def library_games(lib, force=False):
    """Tags, descriptions and review scores for the games you own, so they have genres and count towards taste."""
    cache = load_json(STEAM_CACHE, {}) or {}
    want = {str(i["ids"].get("steam") or i["extra"].get("steam_app")) for i in lib.get("items", []) if i["medium"] == "game" and (i["ids"].get("steam") or i["extra"].get("steam_app"))}
    todo = [a for a in want if a.isdigit() and (force or a not in cache or (cache[a] and cache[a].get("form") != OWNED))]
    if not todo:
        return False
    for x in steam_items(todo):
        c = steam_card(x, mine=True)
        if c:
            cache[str(x["appid"])] = {k: c[k] for k in ("genres", "labels", "overview", "score", "votes", "creator", "bd", "year", "date", "poster", "alt_poster")} | {"form": OWNED}
    for a in todo:
        cache.setdefault(a, {})                 # gone from the store: do not ask again every day
    save_json(STEAM_CACHE, cache)
    return True


# ------------------------------------------------------------------ books (Open Library)

SUBJECTS = {"fantasy": "Fantasy", "science_fiction": "Sci-Fi", "thriller": "Thriller", "mystery": "Mystery", "horror": "Horror", "adventure": "Adventure", "romance": "Romance",
            "historical_fiction": "History", "biography": "Biography", "psychology": "Ideas", "philosophy": "Ideas", "popular_science": "Ideas", "crime": "Crime", "war": "War",
            "graphic_novels": "Action", "classics": "Drama", "dystopias": "Sci-Fi", "humor": "Comedy", "short_stories": "Drama", "magic_realism": "Fantasy", "mathematics": "Ideas",
            "artificial_intelligence": "Ideas", "economics": "Ideas", "travel": "Adventure"}
OL_F = "key,title,author_name,first_publish_year,cover_i,ratings_average,ratings_count,subject,number_of_pages_median,language"
SPICY = re.compile(r"erotic|smut|bdsm|sexual|dark romance|porn", re.I)


def ol_card(d, genre=None, tags=()):
    if not d.get("cover_i") or SPICY.search(" ".join(d.get("subject") or [])):
        return None
    subs = " | ".join(d.get("subject") or []).lower()
    genres = [genre] if genre else []
    genres += [g for w, g in (("science fiction", "Sci-Fi"), ("fantasy", "Fantasy"), ("thriller", "Thriller"), ("mystery", "Mystery"), ("horror", "Horror"), ("romance", "Romance"),
                              ("adventure", "Adventure"), ("histor", "History"), ("biograph", "Biography"), ("psycholog", "Ideas"), ("crime", "Crime"), ("humor", "Comedy")) if w in subs and g not in genres]
    pages = d.get("number_of_pages_median")
    return {"key": "ol-" + d["key"].rsplit("/", 1)[-1], "medium": "book", "title": d["title"], "year": d.get("first_publish_year"), "creator": ", ".join((d.get("author_name") or [])[:2]) or None,
            "poster": f"https://covers.openlibrary.org/b/id/{d['cover_i']}-L.jpg", "bd": None, "overview": None, "score": round(d["ratings_average"] * 2, 1) if d.get("ratings_average") else None,
            "votes": d.get("ratings_count") or 0, "genres": genres[:4], "pages": pages, "url": "https://openlibrary.org" + d["key"], "source": "Open Library",
            "ids": {"openlibrary": d["key"].rsplit("/", 1)[-1]}, "tags": list(tags) + (["short"] if pages and pages <= 220 else []), "because": []}


def pool_books(lib, t, rnd):
    try:                                         # Open Library goes down now and then: ask once before asking twenty times
        _get("https://openlibrary.org/search.json?q=dune&limit=1&fields=key", timeout=10, retries=0)
    except (RuntimeError, ValueError) as e:
        STATE["errors"]["openlibrary"] = str(e)[:80]
        return apple_books(t, rnd)
    subs = sorted(SUBJECTS, key=lambda s: -t["aff"].get(SUBJECTS[s], -0.2))
    pick = subs[:6] + rnd.sample(subs[6:], 8)

    def one(job):
        s, gem = job
        q = f"subject:{s} AND language:eng AND ratings_count:[{'12 TO 45' if gem else '45 TO *'}] AND ratings_average:[3.9 TO *]"
        d = _get("https://openlibrary.org/search.json?" + urllib.parse.urlencode({"q": q, "sort": "random", "limit": 30, "fields": OL_F}), timeout=30)
        return [ol_card(x, SUBJECTS[s], ["gem"] if gem else (["wild"] if s not in subs[:8] else [])) for x in d.get("docs") or []]
    jobs = [(s, False) for s in pick] + [(s, True) for s in subs[:5]]
    out = [c for part in _pmap(one, jobs, 2) for c in part if c]
    return out + apple_books(t, rnd)


SHELVES = {9020: "Sci-Fi & Fantasy", 9032: "Mystery, Thriller", 9031: "Drama", 9008: "Biography", 9015: "History", 9019: "Popular Science", 9002: "Psychology"}


def apple_card(x, genre=None, tags=()):
    names = x.get("genres") or []
    if x.get("kind") != "ebook" or any("Manga" in n or "Comics" in n for n in names) or SPICY.search(" ".join([x.get("description") or "", *names])):
        return None
    art = re.sub(r"/\d+x\d+bb", "/600x900bb", x.get("artworkUrl100") or "")
    return {"key": f"apple-{x['trackId']}", "medium": "book", "title": re.sub(r"\s*\((?:Book|Volume).*?\)$", "", x["trackName"]), "year": int(x["releaseDate"][:4]) if x.get("releaseDate") else None,
            "creator": x.get("artistName"), "poster": art or None, "bd": None, "overview": _short(html.unescape(x.get("description") or "")), "score": round(x["averageUserRating"] * 2, 1) if x.get("averageUserRating") else None,
            "votes": min(x.get("userRatingCount") or 0, 400), "genres": canon([genre or "", *names, *[n.replace("Mysteries", "Mystery").replace("Thrillers", "Thriller") for n in names]], 4), "url": x.get("trackViewUrl"),
            "source": "Apple Books", "ids": {"apple": str(x["trackId"])}, "tags": list(tags), "because": []}


def apple_books(t, rnd):
    """What people are reading now, by shelf. Only books with many good reader ratings."""
    ids: dict = {}
    for gid, name in SHELVES.items():
        try:
            rows = (_get(f"https://itunes.apple.com/us/rss/topebooks/limit=100/genre={gid}/json").get("feed") or {}).get("entry") or []
        except (RuntimeError, ValueError):
            continue
        for e in rows:
            ids.setdefault(e["id"]["attributes"]["im:id"], name)
    if not ids:
        return []
    allids, out = list(ids), []
    for part in _pmap(lambda p: _get("https://itunes.apple.com/lookup?id=" + ",".join(p)).get("results") or [], [allids[i:i + 120] for i in range(0, len(allids), 120)], 2):
        for x in part:
            if (x.get("userRatingCount") or 0) >= 250 and (x.get("averageUserRating") or 0) >= 4:
                c = apple_card(x, ids.get(str(x["trackId"])))
                if c and c["poster"] and c["overview"]:
                    out.append(c)
    return out


# ------------------------------------------------------------------ music (Deezer: open catalogue, 30-second previews)

DZ = "https://api.deezer.com"
# Small scenes have no "related artists" on Deezer. Their neighbours are found through shared playlists instead, and a playlist
# only counts when at least two artists from the user's own library are on it.
SCENES = ["bangla band", "bangla indie", "bangla rock", "bangla songs", "hindi indie", "indie india", "latin indie", "indie folk", "sad indie", "j-rock", "k-indie", "deutschrap", "afrobeats", "arabic indie"]


BLANK = "d41d8cd98f00b204e9800998ecf8427e"               # the address of Deezer's grey "no cover" picture


def dz(path):
    """Deezer answers "too many requests" with a normal page that holds an error, so that is checked here."""
    for wait in (0, 1.5, 3, 5):
        time.sleep(wait)
        from connectors import http
        d = json.loads(re.sub(rf'"https:[^"]*{BLANK}[^"]*"', "null", http(f"{DZ}/{path}", timeout=20, retries=1)))
        if (d.get("error") or {}).get("code") != 4:
            return d
    raise RuntimeError("Deezer is busy")


def dz_card(tr, tags=(), because=None, fans=None):
    al, ar = tr.get("album") or {}, tr.get("artist") or {}
    if not tr.get("id") or not ar.get("name"):
        return None
    return {"key": f"deezer-{tr['id']}", "medium": "music", "title": tr["title"], "creator": ar["name"], "year": None, "poster": al.get("cover_xl") or al.get("cover_big"), "bd": None,
            "overview": None, "score": None, "votes": fans or 0, "genres": [], "album": al.get("title"), "url": f"https://www.deezer.com/track/{tr['id']}", "source": "Deezer",
            "ids": {"deezer": str(tr["id"])}, "tags": list(tags), "because": [because] if because else [], "artist_id": ar.get("id"), "secs": tr.get("duration")}


def pool_music(lib, t, rnd):
    have = Have(lib)
    weight: dict = {}
    for i in lib["items"]:
        if i["medium"] == "music":
            for a in filter(None, (i.get("creator") or "").split(", ")):
                weight[a] = weight.get(a, 0) + (i["extra"].get("listens") or 0) + 2 * bool(i["extra"].get("liked"))
    top = sorted(weight, key=lambda a: -weight[a])
    seeds = top[:14] + rnd.sample(top[14:80], min(12, len(top[14:80])))

    def related(name):
        hit = (dz("search/artist?" + urllib.parse.urlencode({"q": name, "limit": 1})).get("data") or [None])[0]
        if not hit or norm_title(hit["name"]) != norm_title(name):
            return []
        return [(a, name) for a in dz(f"artist/{hit['id']}/related?limit=14").get("data") or []]
    near: dict = {}
    for part in _pmap(related, seeds, 4):
        for a, name in part:
            if norm_title(a["name"]) not in have.artists:
                near.setdefault(a["id"], (a, []))[1].append(name)
    order = sorted(near.values(), key=lambda p: (-len(p[1]), rnd.random()))[:110]
    jobs = [(a["id"], a.get("nb_fan") or 0, b, []) for a, b in order]
    names = {norm_title(a): a for a in top}

    def scene(q):
        out = []
        for p in dz("search/playlist?" + urllib.parse.urlencode({"q": q, "limit": 5})).get("data") or []:
            rows = dz(f"playlist/{p['id']}/tracks?limit=100").get("data") or []
            mine = [a for a in dict.fromkeys(names.get(norm_title(x["artist"]["name"])) for x in rows) if a]
            if len(mine) < 2:
                continue
            mine.sort(key=lambda a: -weight[a])
            for x in rows:
                if norm_title(x["artist"]["name"]) not in have.artists and "various" not in x["artist"]["name"].lower():
                    c = dz_card(x, ["scene"])
                    if c:
                        c["because"] = mine[:2]
                        out.append(c)
        return out
    from_lists: dict = {}
    for part in _pmap(scene, SCENES, 3):
        rnd.shuffle(part)
        n = 0
        for c in part:
            a = norm_title(c["creator"])
            if sum(norm_title(x["creator"]) == a for x in from_lists.values()) < 2 and n < 40:
                from_lists[c["key"]] = c
                n += 1
    try:                                         # and some music nobody near you listens to
        for g in rnd.sample([x for x in dz("genre")["data"] if x["id"]], 6):
            arts = dz(f"genre/{g['id']}/artists").get("data") or []
            jobs += [(a["id"], 0, [], ["wild"]) for a in rnd.sample(arts, min(6, len(arts))) if norm_title(a["name"]) not in have.artists]
    except (RuntimeError, KeyError):
        pass

    first = []
    if len(top) < 5:
        try:
            for g in [{"id": 0}] + rnd.sample([x for x in dz("genre")["data"] if x["id"]], 5):
                first += [dz_card(x, ["trending"]) for x in dz(f"chart/{g['id']}/tracks?limit=40").get("data") or []]
        except (RuntimeError, KeyError):
            pass

    def tops(job):
        aid, fans, because, tags = job
        rows = dz(f"artist/{aid}/top?limit=4").get("data") or []
        tr = rnd.choice(rows[:3]) if rows else None
        c = tr and dz_card(tr, tags + (["gem"] if 0 < fans < 150000 else []), None, fans)
        if c:
            c["because"] = because[:3]
        return c
    return _pmap(tops, jobs, 5) + list(from_lists.values()) + [c for c in first if c]


# ------------------------------------------------------------------ building, reading

def pool_path(kind):
    return POOL_DIR / f"{kind}.json"


def _merge(kind, cards):
    """New cards join the pool; one that comes back keeps every reason and tag it ever had."""
    old = (load_json(pool_path(kind), {}) or {}).get("cards") or {}
    now, twins = time.time(), {}
    for k, c in old.items():
        if c.get("source") == "Simkl" and (c.get("ids") or {}).get("tmdb"):
            twins.setdefault(c["ids"]["tmdb"], []).append(k)
    for c in cards:
        if not c or not c.get("title"):
            continue
        prev = old.pop(c["key"], None)
        if prev:
            c["because"] = list(dict.fromkeys(c["because"] + prev.get("because", [])))[:5]
            c["tags"] = sorted((set(c["tags"]) | set(prev.get("tags", []))) - ({"trending"} if "trending" not in c["tags"] else set()))
        c["at"] = now
        for twin in twins.pop((c.get("ids") or {}).get("tmdb"), []) if c["source"] == "TMDB" else []:
            old.pop(twin, None)                  # the same film from the time before there was a TMDB key
        old[c["key"]] = c                        # re-inserted last, so the oldest stay first
    keep = dict(list(old.items())[-CAP:])
    save_json(pool_path(kind), {"at": now, "form": OWNED, "cards": keep})
    return len(keep)


def refresh(kinds=None, force=False, say=lambda s: None):
    """Top up every pool that is a day old. Kinds are independent: one site being down never empties the others."""
    with _LOCK:
        if STATE["running"]:
            return False
        STATE.update(running=True, note="", errors={})
    try:
        cfg, lib = load_config(), load_json(LIBRARY, {}) or {"items": []}      # an empty library still gets what is popular
        if library_games(lib):
            from core import build_library
            lib = build_library()
        key = (cfg.get("tmdb") or {}).get("api_key")
        t, rnd = taste(lib), random.Random()
        jobs = {"movie": lambda: pool_screen("movie", lib, t, key, rnd), "tv": lambda: pool_screen("tv", lib, t, key, rnd), "music": lambda: pool_music(lib, t, rnd),
                "book": lambda: pool_books(lib, t, rnd), "game": lambda: pool_games(lib, t, rnd),
                "anime": lambda: pool_anilist("anime", lib, t, rnd), "manga": lambda: pool_anilist("manga", lib, t, rnd)}
        old = stale()
        due = [k for k in jobs if k in (kinds or KINDS) and (force or k in old)]

        def one(k):
            try:
                cards = jobs[k]()
                if not cards:
                    raise RuntimeError("no answer, trying again later")
                n = _merge(k, cards)
                say(f"  new {k}: {n} in the pool")
            except Exception as e:              # reported, and tried again next time
                STATE["errors"][k] = str(e)[:120]
                say(f"  new {k}: skipped ({e})")
        groups = [[k for k in g if k in due] for g in (["movie", "tv"], ["game"], ["book"], ["music"], ["anime", "manga"])]
        with ThreadPoolExecutor(max_workers=5) as pool:
            list(pool.map(lambda g: [one(k) for k in g], groups))
        return bool(due)
    finally:
        STATE["running"] = False


def refresh_async(**kw):
    if not STATE["running"]:
        threading.Thread(target=refresh, kwargs=kw, daemon=True).start()


def stale():
    pools = {k: load_json(pool_path(k), {}) or {} for k in KINDS}
    return [k for k, p in pools.items() if time.time() - p.get("at", 0) > FRESH_FOR or k == "game" and p.get("form") != OWNED]


def read(lib, me):
    """Every card you could be shown, scored, with its reason. Library titles and turned-down ones are left out here."""
    have, t, fb, out, books = Have(lib), taste(lib, me), (me or {}).get("feedback") or {}, [], set()
    seen = [i for i in lib.get("items") or [] if i["medium"] == "anime" and i["status"] != "planned"]
    known, sagas, parts = {i["ids"]["anilist"] for i in seen if i["ids"].get("anilist")}, {saga(i["title"]) for i in seen}, {}
    for kind in KINDS:
        for c in ((load_json(pool_path(kind), {}) or {}).get("cards") or {}).values():
            if c["key"] in fb and fb[c["key"]].get("v") == "no" or have.find(c):
                continue
            if kind == "book":                   # two catalogues, so the same book can arrive twice
                n = norm_title(re.split(r"[:(]", c["title"])[0]) + "|" + norm_title((c.get("creator") or "").split(",")[0])
                if n in books:
                    continue
                books.add(n)
            if kind == "anime" and late(c):      # season 3 is only for somebody who saw season 2, and never together with season 4
                if not (saga(c["title"]) in sagas if c.get("needs") in (None, ["~"]) else set(c["needs"]) & known):
                    continue
                k = saga(c["title"])
                if k in parts:
                    if (c.get("year") or 9999) < (parts[k].get("year") or 9999):
                        out.remove(parts[k])
                    else:
                        continue
                parts[k] = c = dress(c, t)
                out.append(c)
                continue
            out.append(dress(c, t))
    return out


def dress(c, t):
    return {**{k: v for k, v in c.items() if v not in (None, [], "") and k not in ("at", "artist_id", "needs")}, "s": score(c, t), "why": reason(c, t)}


def daily(cards, me, today=None):
    """One of each kind for the day. Fixed until midnight, drawn from the best matches, with one deliberate wild card."""
    today = today or date.today().isoformat()
    d = (me or {}).get("daily") or {}
    if d.get("date") == today and len(d.get("cards") or []) >= 5:
        return d, False
    rnd = random.Random(today)
    recent = set((me or {}).get("shown") or [])
    pools = {k: sorted([c for c in cards if c["medium"] == k and c["key"] not in recent], key=lambda c: -c["s"]) for k in KINDS}
    live = [k for k in KINDS if len(pools[k]) >= 5]
    if len(live) < 5:                           # still building: do not fix a thin day in place
        return {"date": today, "cards": [rnd.choice(pools[k][:20]) for k in live]}, False
    wild = rnd.choice(live)
    picks = []
    for k in live:
        lst = pools[k]
        odd = [c for c in lst if "wild" in c.get("tags", []) and (c.get("score") or 8) >= 7.3]
        picks.append({**(rnd.choice(odd) if k == wild and odd else rnd.choice(lst[:45])), **({"wildcard": True} if k == wild and odd else {})})
    return {"date": today, "cards": picks}, True
