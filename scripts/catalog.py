"""Whole catalogues, live: a page at a time for browsing, one wide search, and two sources that need no key.

Films and series come from TMDB when there is a key. Without one, Simkl's public charts and Wikipedia stand in, so the app is
never empty for someone who has just installed it. Only titles, genres and public ids are sent out, never who is asking.
"""
from __future__ import annotations

import json
import re
import threading
import time
import urllib.parse
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from datetime import date

import igdb
import world as W
from core import DATA, load_json, save_json

CHARTS = DATA / "cache" / "charts"
# Languages to browse films and series by: TMDB's letters, the name, and the numbers on Wikidata, which needs no key.
TONGUES = {"bn": ("Bengali", "Q9610"), "hi": ("Hindi", "Q1568"), "ta": ("Tamil", "Q5885"), "te": ("Telugu", "Q8097"), "ml": ("Malayalam", "Q36236"), "kn": ("Kannada", "Q33673"), "mr": ("Marathi", "Q1571"), "pa": ("Punjabi", "Q58635"),
           "ur": ("Urdu", "Q1617"), "ne": ("Nepali", "Q33823"), "si": ("Sinhala", "Q13267"), "ko": ("Korean", "Q9176"), "ja": ("Japanese", "Q5287"), "zh": ("Mandarin", "Q9192 Q7850"), "cn": ("Cantonese", "Q9186"), "th": ("Thai", "Q9217"),
           "id": ("Indonesian", "Q9240"), "vi": ("Vietnamese", "Q9199"), "tl": ("Tagalog", "Q34057"), "es": ("Spanish", "Q1321"), "pt": ("Portuguese", "Q5146"), "fr": ("French", "Q150"), "de": ("German", "Q188"), "it": ("Italian", "Q652"),
           "nl": ("Dutch", "Q7411"), "sv": ("Swedish", "Q9027"), "da": ("Danish", "Q9035"), "no": ("Norwegian", "Q9043"), "pl": ("Polish", "Q809"), "ru": ("Russian", "Q7737"), "el": ("Greek", "Q9129"), "tr": ("Turkish", "Q256"),
           "ar": ("Arabic", "Q13955"), "fa": ("Persian", "Q9168"), "he": ("Hebrew", "Q9288")}
FEW = ("bn", "ne", "si", "mr", "pa", "ur", "kn")             # hardly anybody votes on these at TMDB
SPOKEN = {"BD": ("bn", "hi"), "IN": ("hi", "ta", "te", "ml", "bn"), "PK": ("ur", "pa", "hi"), "NP": ("ne", "hi"), "LK": ("si", "ta"), "KR": ("ko",), "JP": ("ja",), "CN": ("zh", "cn"), "TW": ("zh",), "HK": ("cn", "zh"), "TH": ("th",), "ID": ("id",),
          "VN": ("vi",), "PH": ("tl",), "ES": ("es",), "MX": ("es",), "AR": ("es",), "CO": ("es",), "CL": ("es",), "PE": ("es",), "BR": ("pt",), "PT": ("pt",), "FR": ("fr",), "BE": ("fr", "nl"), "DE": ("de",), "AT": ("de",), "CH": ("de", "fr"), "IT": ("it",),
          "NL": ("nl",), "SE": ("sv",), "DK": ("da",), "NO": ("no",), "PL": ("pl",), "RU": ("ru",), "GR": ("el",), "TR": ("tr",), "EG": ("ar",), "SA": ("ar",), "AE": ("ar",), "MA": ("ar", "fr"), "IR": ("fa",), "IL": ("he",)}
CLOCKS = {"Bangladesh": "BD", "India": "IN", "Pakistan": "PK", "Nepal": "NP", "Sri Lanka": "LK", "Korea": "KR", "Tokyo": "JP", "China": "CN", "Taipei": "TW", "Turkey": "TR", "Iran": "IR", "Israel": "IL", "Egypt": "EG", "Arab": "SA", "Russian": "RU", "Morocco": "MA"}


def spoken():
    """The languages of where you are. Many leave Windows on "United States"; the clock is always set right."""
    import lookup
    zone = next((c for name, c in CLOCKS.items() if time.tzname[0].startswith(name)), None)
    return list(dict.fromkeys(l for c in (zone, lookup.home_region()[0]) for l in SPOKEN.get(c, ())))


def tongues():
    """[(letters, name)], those of where you are first, the others from A to Z."""
    home = spoken()
    return [(l, TONGUES[l][0]) for l in home] + sorted(((l, n) for l, (n, _) in TONGUES.items() if l not in home), key=lambda x: x[1])


SPARQL = """SELECT ?f ?l ?t (MIN(?d) AS ?day) (SAMPLE(?i) AS ?imdb) (SAMPLE(?m) AS ?tmdb) WHERE { VALUES ?lang { %s } VALUES ?what { %s } ?f wdt:P364 ?lang; wdt:P31 ?what; wikibase:sitelinks ?l. FILTER(?l > %d) MINUS { ?f wdt:P364 wd:Q1860 }
 ?a schema:about ?f; schema:isPartOf <https://en.wikipedia.org/>; schema:name ?t. OPTIONAL { ?f wdt:%s ?d } OPTIONAL { ?f wdt:P345 ?i } OPTIONAL { ?f wdt:%s ?m } } GROUP BY ?f ?l ?t ORDER BY DESC(?l) LIMIT 150"""


def spoken_in(lang, kind):
    """The best known films or series in one language, for somebody without a TMDB key: Wikidata knows them, Wikipedia has their posters."""
    def make():
        what, day, tm, least = ("wd:Q11424", "P577", "P4947", 3) if kind == "movie" else ("wd:Q5398426 wd:Q1259759", "P580", "P4983", 1)
        q = SPARQL % (" ".join("wd:" + x for x in TONGUES[lang][1].split()), what, least, day, tm)
        rows = W._get("https://query.wikidata.org/sparql?" + _q(query=q, format="json"), timeout=40, retries=1)["results"]["bindings"]
        rows, out = [{k: v["value"] for k, v in r.items()} for r in rows], []
        by = {r["t"]: r for r in reversed(rows)}
        names = list(dict.fromkeys(r["t"] for r in rows))

        pages = {}
        for n in range(0, len(names), 50):          # without their first lines fifty fit into one question: Wikipedia turns away whoever asks too often
            d = W._get(WIKI + _q(action="query", format="json", prop="description|pageimages|pageprops", ppprop="wikibase_item", piprop="thumbnail", pithumbsize=500, pilicense="any", pilimit=50, titles="|".join(names[n:n + 50])), timeout=20, retries=2)
            pages.update({p["title"]: p for p in ((d.get("query") or {}).get("pages") or {}).values() if p.get("pageid")})
        for t in names:
            c = pages.get(t) and wiki_card(pages[t], kind)
            if c and c["poster"]:
                r = by[t]
                out.append({**c, "lang": lang, "year": int(r["day"][:4]) if r.get("day", "")[:4].isdigit() else c["year"], "date": r["day"][:10] if r.get("day") else None, "votes": int(r["l"]) * 40,
                            "ids": {**c["ids"], **{k: r[k] for k in ("imdb", "tmdb") if r.get(k)}}})
        if not out:
            raise RuntimeError("no answer")
        return out
    return _kept(f"spoken-{kind}-{lang}", 20 * 24, make)


SORTS = {"popular": "Most popular", "best": "Highest rated", "new": "Newest"}
DECADES = (2020, 2010, 2000, 1990, 1980, 1970, 1960, 1950)


def _q(**kw):
    return urllib.parse.urlencode(kw)


def _kept(name, hours, make):
    """An answer worth keeping on disk for a while. If the site is down, yesterday's is better than none."""
    path = CHARTS / f"{name}.json"
    old = load_json(path, None)
    if old and time.time() - old["at"] < hours * 3600:
        return old["v"]
    try:
        v = make()
    except (RuntimeError, ValueError, KeyError):
        if old:
            return old["v"]
        raise
    save_json(path, {"at": time.time(), "v": v})
    return v


# ------------------------------------------------------------------ Simkl's public charts (no key, no sign-in)

def _cid():
    from connectors import simkl_cid
    return simkl_cid()


def simkl_card(x, kind, tags=(), because=None):
    ids = x.get("ids") or {}
    sid = ids.get("simkl_id") or ids.get("simkl")
    if not sid or not x.get("title"):
        return None
    raw = x.get("release_date") or x.get("released") or x.get("first_aired") or ""
    m = re.match(r"(\d\d)/(\d\d)/(\d{4})", raw)
    day = f"{m[3]}-{m[1]}-{m[2]}" if m else raw[:10]
    rate = (x.get("ratings") or {}).get("simkl") or {}
    return {"key": f"simkl-{kind}-{sid}", "medium": kind, "title": x["title"], "year": int(day[:4]) if day[:4].isdigit() else x.get("year"), "date": day or None,
            "poster": f"https://simkl.in/posters/{x['poster']}_m.jpg" if x.get("poster") else None, "bd": f"https://simkl.in/fanart/{x['fanart']}_medium.jpg" if x.get("fanart") else None,
            "overview": W._short(x.get("overview")), "score": round(rate.get("rating") or 0, 1) or None, "votes": rate.get("votes") or 0, "genres": W.canon(x.get("genres")),
            "lang": x.get("original_language"), "url": f"https://simkl.com/{'movies' if kind == 'movie' else 'tv'}/{sid}", "source": "Simkl", "creator": x.get("director") or None,
            "ids": {k: str(v) for k, v in (("simkl", sid), ("imdb", ids.get("imdb")), ("tmdb", ids.get("tmdb")), ("tvdb", ids.get("tvdb"))) if v}, "tags": list(tags), "because": [because] if because else []}


def simkl_chart(kind, span="month"):
    size = 500 if span == "month" else 100
    rows = _kept(f"simkl-{kind}-{span}", 20, lambda: W._get(f"https://data.simkl.in/discover/trending/{'movies' if kind == 'movie' else 'tv'}/{span}_{size}.json?client_id={_cid()}", timeout=60))
    return [c for c in (simkl_card(x, kind) for x in rows) if c and c["poster"]]


def simkl_title(kind, sid):
    return W._get(f"https://api.simkl.com/{'movies' if kind == 'movie' else 'tv'}/{int(sid)}?extended=full&client_id={_cid()}")


MAZE = "https://api.tvmaze.com/"


def maze_card(x, tags=()):
    """A series from TVmaze: free for everyone, no key."""
    if not x or not x.get("name") or not x.get("id"):
        return None
    ids, day, art = x.get("externals") or {}, x.get("premiered") or "", x.get("image") or {}
    anime = x.get("type") == "Animation" and x.get("language") == "Japanese"
    return {"key": f"maze-tv-{x['id']}", "medium": "tv", "title": x["name"], "year": int(day[:4]) if day[:4].isdigit() else None, "date": day or None, "poster": art.get("original") or art.get("medium"), "bd": None, "overview": W._short(x.get("summary")),
            "score": (x.get("rating") or {}).get("average"), "votes": (x.get("weight") or 0) * 40, "genres": W.canon(x.get("genres")), "lang": "ja" if anime else None, "url": x.get("url"), "source": "TVmaze", "dupe": anime or None,
            "ids": {k: str(v) for k, v in (("tvmaze", x["id"]), ("imdb", ids.get("imdb")), ("tvdb", ids.get("thetvdb"))) if v}, "tags": list(tags), "because": []}


def maze_show(mid=None, imdb=None, tvdb=None):
    """Everything TVmaze has about one series, found by its number there or on IMDb or TheTVDB."""
    if not mid:
        ask = {"imdb": imdb} if imdb else {"thetvdb": tvdb} if tvdb else None
        if not ask:
            raise ValueError("no number to look for")
        mid = W._get(MAZE + "lookup/shows?" + _q(**ask), timeout=12)["id"]
    return W._get(MAZE + f"shows/{int(mid)}?" + "&".join(f"embed[]={n}" for n in ("episodes", "cast", "crew", "seasons", "images")), timeout=25)


def maze_search(q):
    return [maze_card(r.get("show")) for r in W._get(MAZE + "search/shows?" + _q(q=q), timeout=10)]


def simkl_pool(kind, lib):
    """What a person without a TMDB key gets: this month's charts, plus what Simkl's own users suggest after the ones they loved."""
    try:
        out = simkl_chart(kind)
    except RuntimeError:
        out = []
    for lang in (*spoken()[:2], "ko" if kind == "tv" else "fr"):       # the charts are mostly American: some of what is known where you are, and from further away
        try:
            out += [{**c, "tags": ["abroad"]} for c in spoken_in(lang, kind)[:60] if c["overview"] or c["votes"]]
        except (RuntimeError, KeyError, ValueError):
            pass
    loved = [i for i in lib.get("items", []) if i["medium"] == kind and i["ids"].get("simkl") and ((i.get("rating") or 0) >= 8 or i.get("favorite"))]
    loved.sort(key=lambda i: -(i.get("rating") or 9))

    def near(it):
        d = simkl_title(kind, it["ids"]["simkl"])
        return [simkl_card(x, kind, (), it["title"]) for x in (d.get("users_recommendations") or [])[:10]]
    return out + [c for part in W._pmap(near, loved[:10], 4) for c in part if c and c["poster"]]


# ------------------------------------------------------------------ Wikipedia (films without a key, and games no PC store sells)

WIKI = "https://en.wikipedia.org/w/api.php?"
NOT = re.compile(r"soundtrack|album|song|character|developer|company|director|actor|actress|composer|episode|season|franchise|media franchise|\blist\b|studio|publisher|genre|award|console|engine|magazine|writer|author|novelist|festival|event|convention|score by", re.I)
IS = (("game", r"video game|computer game|mobile game|arcade game"), ("anime", r"anime (television )?series|anime film"), ("manga", r"\bmanga\b"), ("tv", r"television series|TV series|miniseries|sitcom|web series|television show|drama series|television programme"),
      ("movie", r"\bfilm\b"), ("book", r"\bnovel\b|\bnovella\b|\bbook\b|\bmemoir\b|short story collection"))


def wiki_kind(desc):
    if not desc or NOT.search(re.sub(r"\bby\b.*", "", desc)):
        return None
    return next((k for k, p in IS if re.search(p, desc, re.I)), None)


def wiki_card(p, kind=None):
    """`kind`: when it is known already, whatever the line under the title says."""
    desc = p.get("description") or ""
    kind = kind or wiki_kind(desc)
    if not kind:
        return None
    year = re.search(r"\b(1[89]\d\d|20\d\d)\b", desc)
    by = re.search(r"\bby (.+)$", desc)
    img = ((p.get("thumbnail") or {}).get("source") or "").split("?")[0]
    return {"key": f"wiki-{p['pageid']}", "medium": kind, "title": re.sub(r"\s*\([^)]*\)$", "", p["title"]), "year": int(year[1]) if year else None, "creator": by[1] if by else None,
            "poster": img or None, "bd": None, "overview": W._short(p.get("extract")), "score": None, "votes": 0, "genres": W.canon(re.findall(r"[A-Za-z-]+", desc)), "lang": None,
            "url": "https://en.wikipedia.org/?curid=" + str(p["pageid"]), "source": "Wikipedia", "ids": {"wikidata": q} if (q := (p.get("pageprops") or {}).get("wikibase_item")) else {}, "tags": [], "because": []}


def _wiki(**kw):
    d = W._get(WIKI + _q(action="query", format="json", prop="description|pageimages|pageprops|extracts", ppprop="wikibase_item", piprop="thumbnail", pithumbsize=500, pilicense="any",
                         exintro=1, explaintext=1, exlimit=20, **kw), timeout=15, retries=0)
    return sorted(((d.get("query") or {}).get("pages") or {}).values(), key=lambda p: p.get("index", 0))


def wiki_search(q, kinds=None):
    word = {"movie": " film", "tv": " television series", "game": " video game", "book": " novel"}.get(kinds[0]) if kinds and len(kinds) == 1 else ""
    return [c for c in map(wiki_card, _wiki(generator="search", gsrsearch=q + (word or ""), gsrlimit=20)) if c and c["poster"] and (not kinds or c["medium"] in kinds)]


CLAIMS = {"P345": "imdb", "P4947": "tmdb", "P4983": "tmdb", "P1733": "steam", "P4086": "mal", "P8729": "anilist"}


def wiki_ids(qid):
    """The same title's numbers on the other sites, so it can be sent to them."""
    d = W._get("https://www.wikidata.org/w/api.php?" + _q(action="wbgetentities", ids=qid, props="claims", format="json"), timeout=15)
    claims, out = ((d.get("entities") or {}).get(qid) or {}).get("claims") or {}, {}
    for p, name in CLAIMS.items():
        v = next((((c.get("mainsnak") or {}).get("datavalue") or {}).get("value") for c in claims.get(p) or []), None)
        if v and name not in out:
            out[name] = str(v)
    return out


# ------------------------------------------------------------------ browsing: any page of any catalogue

def _screen(kind, genre, sort, decade, page, key, lang=None):
    if not key:
        try:
            rows = simkl_chart(kind)
        except RuntimeError:
            if not lang:
                raise
            rows = []
        rows = [c for c in rows if not lang or c.get("lang") == lang]
        if lang:
            have = {v for c in rows for k, v in c["ids"].items() if k == "imdb"}
            rows += [c for c in spoken_in(lang, kind) if c["ids"].get("imdb") not in have]
        rows = [c for c in rows if (not genre or genre in c["genres"]) and (not decade or decade <= (c["year"] or 0) < decade + 10)]
        rows.sort(key=lambda c: {"best": -(c["score"] or 0) if c["votes"] > 200 else 0, "new": -int((c.get("date") or "0").replace("-", "") or 0)}.get(sort, 0))
        return rows[(page - 1) * 60:page * 60], len(rows) > page * 60
    day, names = ("primary_release_date", W.G_MOVIE) if kind == "movie" else ("first_air_date", W.G_TV)
    q = {"popular": {"sort_by": "popularity.desc", "vote_count__gte": 40}, "best": {"sort_by": "vote_average.desc", "vote_count__gte": 500}, "new": {"sort_by": f"{day}.desc", "vote_count__gte": 15},
         "known": {"sort_by": "vote_count.desc", "vote_average__gte": 6 if lang else 7}}[sort]
    if lang:                                    # fewer people vote on a film from Dhaka than on one from Hollywood
        few = lang in FEW
        q.update(with_original_language=lang, vote_count__gte={"popular": 4 if few else 25, "best": 10 if few else 150, "new": 1 if few else 5, "known": 4 if few else 60}[sort])
        if few and sort == "popular":           # with so few looking, a handful of clicks makes a film popular there
            q["sort_by"] = "vote_count.desc"
    if genre:
        q["with_genres"] = "|".join(str(i) for i, n in names.items() if genre in W.canon([n]))
    if decade:
        q.update({f"{day}.gte": f"{decade}-01-01", f"{day}.lte": min(f"{decade + 9}-12-31", date.today().isoformat())})
    elif sort == "new":
        q[f"{day}.lte"] = date.today().isoformat()
    parts = W._pmap(lambda p: W.tmdb_get(f"discover/{kind}", key, page=p, **q), [page * 3 - 2, page * 3 - 1, page * 3], 3)
    return [c for d in parts for c in (W.tmdb_card(r, kind) for r in d.get("results") or [])], any((d.get("total_pages") or 0) > page * 3 for d in parts)


def _anilist(kind, genre, sort, decade, page):
    q = "query($p:Int,$g:String,$s:[MediaSort],$a:FuzzyDateInt,$b:FuzzyDateInt){Page(page:$p,perPage:50){pageInfo{hasNextPage}media(type:%s,isAdult:false,genre:$g,sort:$s,startDate_greater:$a,startDate_lesser:$b){%s}}}" % ("MANGA" if kind == "manga" else "ANIME", W.AL_F)
    v = {"p": page, "s": [{"popular": "POPULARITY_DESC", "best": "SCORE_DESC", "new": "START_DATE_DESC"}[sort]], "b": (decade + 10) * 10000 if decade else int(date.today().strftime("%Y%m%d"))}
    if genre:
        v["g"] = genre
    if decade:
        v["a"] = decade * 10000
    d = W.al_query(q, v).get("Page") or {}
    return [W.al_card(m) for m in d.get("media") or []], bool((d.get("pageInfo") or {}).get("hasNextPage"))


def steam_tag(genre):
    tags = W.steam_tags()
    return next((i for i, n in tags.items() if n.lower() == genre.lower()), None) or next((i for i, n in tags.items() if W.CANON.get(n.lower()) == genre), None)


STEAM = "https://api.steampowered.com/IStoreQueryService/"
WANT = {"include_assets": True, "include_release": True, "include_basic_info": True, "include_tag_count": 12, "include_reviews": True, "include_screenshots": True}
PLACE = {"language": "english", "country_code": "US"}


def steam_browse(tag=None, sort=10, page=1, size=48):
    """The whole Steam shop, best sellers first. One request, no key."""
    q = {"query": {"start": (page - 1) * size, "count": size, "sort": sort, "filters": {"type_filters": {"include_games": True}, "released_only": True, **({"tagids_must_match": [{"tagids": [tag]}]} if tag else {})}}, "context": PLACE, "data_request": WANT}
    r = W._get(STEAM + "Query/v1/?input_json=" + urllib.parse.quote(json.dumps(q)), timeout=25).get("response") or {}
    return r.get("store_items") or [], ((r.get("metadata") or {}).get("total_matching_records") or 0) > page * size


def steam_find(text, n=25):
    q = {"search_term": text, "max_results": n, "filters": {"type_filters": {"include_games": True}}, "context": PLACE, "data_request": WANT}
    return (W._get(STEAM + "SearchSuggestions/v1/?input_json=" + urllib.parse.quote(json.dumps(q)), timeout=15).get("response") or {}).get("store_items") or []


def steam_ids(page=1, size=50, **q):
    """The shop's own result page, for the orders the query above does not offer."""
    d = W._get("https://store.steampowered.com/search/results/?" + _q(query="", start=(page - 1) * size, count=size, infinite=1, cc="us", l="english", category1=998, **q), timeout=20)
    return list(dict.fromkeys(int(i) for i in re.findall(r'data-ds-appid="(\d+)"', d.get("results_html") or ""))), (d.get("total_count") or 0) > page * size


def played():
    """What most people on Steam are playing, without the tools they leave running and without what sells well for one week."""
    ids = [r["appid"] for r in W._get("https://api.steampowered.com/ISteamChartsService/GetMostPlayedGames/v1/", timeout=15)["response"]["ranks"]]
    W.steam_tags()
    by = {x["appid"]: x for x in W.steam_items(ids)}
    cards = [W.steam_card(by[i]) for i in ids if i in by and by[i].get("name")]
    return [c for c in cards if c and c.get("poster") and (c.get("votes") or 0) >= 20000 and (c.get("score") or 0) >= 7]


def _steam(genre, sort, page):
    W.steam_tags()
    tag = steam_tag(genre) if genre else None
    if sort == "popular":
        rows, more = steam_browse(tag, 10, page)
    else:
        ids, more = steam_ids(page, sort_by="Reviews_DESC" if sort == "best" else "Released_DESC", **({"tags": tag} if tag else {}))
        by = {x["appid"]: x for x in W.steam_items(ids)}
        rows = [by[i] for i in ids if i in by]
    return [W.steam_card(x) for x in rows if x.get("name")], more


def _books(genre, sort, decade, page):
    subs = [s for s, g in W.SUBJECTS.items() if g == genre] or (["fiction"] if not genre else [genre.lower()])
    q = "(" + " OR ".join(f"subject:{s}" for s in subs[:3]) + ") AND ratings_count:[8 TO *]" + (f" AND first_publish_year:[{decade} TO {decade + 9}]" if decade else "")
    try:
        d = W._get("https://openlibrary.org/search.json?" + _q(q=q, sort={"popular": "readinglog", "best": "rating", "new": "new"}[sort], limit=48, page=page, fields=W.OL_F), timeout=20, retries=0)
        return [W.ol_card(x, genre) for x in d.get("docs") or []], (d.get("numFound") or 0) > page * 48
    except RuntimeError:                         # Open Library has bad days; Apple's shop answers instead
        d = W._get("https://itunes.apple.com/search?" + _q(term=genre or "fiction", media="ebook", limit=48, offset=(page - 1) * 48, country="US"))
        return [W.apple_card(x, genre) for x in d.get("results") or []], bool(d.get("results"))


def music_genres():
    """Deezer's own shelves, each with a picture."""
    rows = _kept("music-genres", 24 * 30, lambda: [{"id": g["id"], "name": g["name"].replace("/", " and "), "img": g.get("picture_big") or g.get("picture_medium")} for g in W.dz("genre")["data"] if g["id"]])
    return [g for g in rows if g["name"] not in ("Kids", "Christian")]


HITS = ("70s hits", "80s hits", "90s hits", "2000s hits", "2010s pop hits", "2020s pop hits", "global hits", "bollywood hits")


def hits():
    """Songs nearly everybody has heard, from the lists of hits people keep on Deezer. Its charts are those of one country and one week."""
    def one(name):
        lists = [p for p in W.dz("search/playlist?" + _q(q=name, limit=12)).get("data") or [] if (p.get("nb_tracks") or 0) >= 40][:3]
        return [t for p in lists for t in W.dz(f"playlist/{p['id']}/tracks?limit=100").get("data") or [] if (t.get("rank") or 0) >= 550000]

    def read():
        many, cards = {}, {}
        for part in W._pmap(one, HITS, 4):
            for t in part:
                c = W.dz_card(t, fans=t.get("rank"))
                who = c and W.norm_title(c["creator"])
                if c and c["key"] not in cards and many.get(who, 0) < 3:          # no list of one artist
                    many[who] = many.get(who, 0) + 1
                    cards[c["key"]] = c
        return list(cards.values())
    return _kept("music-hits", 24 * 30, read)


def _music(genre, page):
    gid = next((g["id"] for g in music_genres() if g["name"] == genre), 0) if genre else 0
    d = W.dz(f"chart/{gid}/tracks?limit=50&index={(page - 1) * 50}")
    return [W.dz_card(t) for t in d.get("data") or []], bool(d.get("next"))


PAGES: dict = {}                                          # pages of a catalogue that were just asked for: going back to a list does not ask again
FRESH = 20 * 60


def browse(kind, genre=None, sort="popular", decade=None, page=1, key=None, lang=None):
    sort, lang = sort if sort in SORTS or sort == "known" and key and kind in ("movie", "tv") else "popular", lang if lang in TONGUES and kind in ("movie", "tv") else None
    ask = kind, genre, sort, decade, page, bool(key), lang
    if (old := PAGES.get(ask)) and time.monotonic() - old[0] < FRESH:
        return [dict(c) for c in old[1]], old[2]
    got, more = {"movie": lambda: _screen(kind, genre, sort, decade, page, key, lang), "tv": lambda: _screen(kind, genre, sort, decade, page, key, lang), "anime": lambda: _anilist(kind, genre, sort, decade, page),
                 "manga": lambda: _anilist(kind, genre, sort, decade, page), "game": lambda: _steam(genre, sort, page), "book": lambda: _books(genre, sort, decade, page), "music": lambda: _music(genre, page)}[kind]()
    got = [c for c in got if c and c.get("poster")]
    if got:
        PAGES.pop(ask, None)
        PAGES[ask] = time.monotonic(), got, more
        while len(PAGES) > 40:
            PAGES.pop(next(iter(PAGES)), None)
    return [dict(c) for c in got], more


# ------------------------------------------------------------------ what everyone is into: the same for all, whatever is in your library

TOP = {"movie": (("hot", "Top ten films this week"), ("now", "In cinemas now"), ("best", "The best films of all time")), "tv": (("hot", "Top ten series this week"), ("now", "New episodes this week"), ("best", "The best series of all time")),
       "anime": (("hot", "Top ten anime right now"), ("now", "This season's anime"), ("best", "The best anime of all time")), "manga": (("hot", "Top ten manga right now"), ("best", "The best manga of all time")),
       "game": (("hot", "Top ten sellers on Steam"), ("now", "New on Steam"), ("best", "Best reviewed of all time")), "book": (("hot", "Top ten books people are reading"), ("best", "Highest rated books")), "music": (("hot", "Top ten songs today"),)}


def _top(kind, which, key):
    if kind in ("movie", "tv"):
        if key:
            path = {"hot": f"trending/{kind}/week", "best": f"{kind}/top_rated", "now": "movie/now_playing" if kind == "movie" else "tv/on_the_air"}[which]
            rows = [r for d in W._pmap(lambda n: W.tmdb_get(path, key, page=n), [1, 2], 2) for r in d.get("results") or []]
            got = [W.tmdb_card(r, kind) for r in rows]
            return sorted(filter(None, got), key=lambda c: -(c.get("votes") or 0)) if which == "now" and kind == "tv" else got
        rows = simkl_chart(kind, "week" if which == "hot" else "month")
        if which == "best":
            return sorted((c for c in simkl_chart(kind) if (c.get("votes") or 0) > 500), key=lambda c: -(c.get("score") or 0))
        return rows if which == "hot" else sorted(rows, key=lambda c: c.get("date") or "", reverse=True)
    if kind in ("anime", "manga"):
        typ, y, m = kind.upper(), date.today().year, date.today().month
        now = f"season:{('WINTER', 'SPRING', 'SUMMER', 'FALL')[(m - 1) // 3]},seasonYear:{y},"
        return [W.al_card(x) for x in (W.al_query("{Page(perPage:40){media(type:%s,isAdult:false,%ssort:%s){%s}}}" % (typ, now if which == "now" else "", {"hot": "TRENDING_DESC", "best": "SCORE_DESC", "now": "POPULARITY_DESC"}[which], W.AL_F)).get("Page") or {}).get("media") or []]
    if kind == "game":
        if which == "now":
            ids, _ = steam_ids(1, 40, filter="popularnew", sort_by="Released_DESC")
            by = {x["appid"]: x for x in W.steam_items(ids)}
            return [W.steam_card(by[i]) for i in ids if i in by]
        return _steam(None, "popular" if which == "hot" else "best", 1)[0]
    if kind == "book":
        if which == "hot":
            rows = W._get("https://openlibrary.org/trending/weekly.json?limit=60&fields=" + W.OL_F, timeout=20).get("works") or []
            return [W.ol_card(x) for x in rows]
        return _books(None, "best", None, 1)[0]
    return _music(None, 1)[0]


def top_path(kind, which):
    return CHARTS / f"top-{kind}-{which}.json"


BUSY = {"on": False}


def refresh_tops(key, force=False):
    """Once a day, in the background. A list that does not arrive leaves yesterday's in place."""
    if BUSY["on"]:
        return False
    due = [(k, w) for k in TOP for w, _ in TOP[k] if force or time.time() - (load_json(top_path(k, w), {}) or {}).get("at", 0) > 20 * 3600]
    if not due:
        return False
    BUSY["on"] = True

    def one(job):
        cards = [c for c in _top(*job, key) if c and c.get("poster")][:40]
        if cards:
            save_json(top_path(*job), {"at": time.time(), "v": cards})
        return True
    try:
        W._pmap(one, due, 5)
    finally:
        BUSY["on"] = False
    return True


def tops(kind):
    """[(which, name, cards)] from disk."""
    return [(w, name, (load_json(top_path(kind, w), {}) or {}).get("v") or []) for w, name in TOP.get(kind, ())]


# ------------------------------------------------------------------ one search, every catalogue

ASKED: dict = {}
LOCK = threading.Lock()


def face(key, name, sub, img, fans):
    """Somebody, or an album: found by the search, opened like a title, never put in the library."""
    return {"key": key, "medium": "album" if key.startswith("album-") else "person", "title": name, "sub": sub, "poster": img, "votes": round(fans or 0)}


JOBS = {"Acting": "Actor", "Directing": "Director", "Writing": "Writer", "Production": "Producer", "Sound": "Composer", "Camera": "Cinematographer"}


def tmdb_people(rows):
    return [face(f"person-tmdb-{r['id']}", r["name"], ", ".join(x for x in (JOBS.get(r.get("known_for_department"), r.get("known_for_department")), next((k.get("title") or k.get("name") for k in r.get("known_for") or [] if k.get("title") or k.get("name")), None)) if x),
                 f"https://image.tmdb.org/t/p/w342{r['profile_path']}" if r.get("profile_path") else None, (r.get("popularity") or 0) * 1e6) for r in rows if not r.get("adult")]


def dz_artists(rows):
    return [face(f"person-deezer-{a['id']}", a["name"], f"Artist, {a['nb_fan']:,} listeners" if a.get("nb_fan") else "Artist", a.get("picture_big"), a.get("nb_fan")) for a in rows]


def faces(key):
    """Before anything is typed: who everybody is looking at."""
    out = []
    if key:
        out.append(("People everyone is looking up this week", _kept("people-week", 24, lambda: [p for n in (1, 2, 3) for p in tmdb_people(r for r in W.tmdb_get("trending/person/week", key, page=n).get("results") or [] if max([k.get("vote_count") or 0 for k in r.get("known_for") or []], default=0) >= 1000) if p["poster"]][:30])))       # from titles many have seen
    out.append(("Most played artists right now", _kept("artists-now", 24, lambda: dz_artists(W.dz("chart/0/artists?limit=30").get("data") or []))))
    return out


def search(q, key, have, kind=None, patience=20.0):
    """Ask every catalogue at once and hand over what has arrived. `more` says some are still on their way: ask again."""
    def screen():
        if key:
            where = f"search/{kind}" if kind in ("movie", "tv") else "search/multi"
            rows = [r for p in W._pmap(lambda n: W.tmdb_get(where, key, query=q, page=n), [1, 2] if kind else [1], 2) for r in p.get("results") or []]
            return [W.tmdb_card(r, kind if kind in ("movie", "tv") else None) for r in rows if kind or r.get("media_type") in ("movie", "tv")]
        from connectors import http, simkl_token
        token, out = simkl_token(_cid()), []
        for k in ("movie", "tv") if token else ():
            if kind in (None, k):
                rows = json.loads(http(f"https://api.simkl.com/search/{k}?" + _q(q=q, limit=20, extended="full", client_id=_cid()), headers={"Authorization": f"Bearer {token}", "simkl-api-key": _cid()}, timeout=8, retries=0) or "[]")
                out += [simkl_card(x, k) for x in rows or []]
        if not out:                               # no key and no sign-in: the charts on disk, TVmaze for series, then Wikipedia (below)
            words = W.norm_title(q).split()
            try:
                out = [c for k in ("movie", "tv") if kind in (None, k) for c in simkl_chart(k) if all(w in W.norm_title(c["title"]) for w in words)][:12]
            except RuntimeError:                  # one of them being away leaves the others
                pass
            if kind in (None, "tv"):
                have_ = {(c["ids"].get("imdb"), c["medium"]) for c in out}
                try:
                    out += [c for c in maze_search(q) if c and (c["ids"].get("imdb") or c["key"], "tv") not in have_]
                except RuntimeError:
                    pass
        return out

    def ani():
        f = "{media(search:$q,type:%s,isAdult:false,sort:SEARCH_MATCH){" + W.AL_F + "}}"
        n = 24 if kind else 10
        who = " c:Page(perPage:6){characters(search:$q,sort:SEARCH_MATCH){id name{full} image{large} favourites media(sort:POPULARITY_DESC,perPage:1){nodes{title{english romaji}}}}} s:Page(perPage:6){staff(search:$q,sort:SEARCH_MATCH){id name{full} image{large} favourites primaryOccupations}}"
        d = W.al_query("query($q:String){" + (f"a:Page(perPage:{n})" + f % "ANIME" if kind in (None, "anime") else "") + (f" m:Page(perPage:{n})" + f % "MANGA" if kind in (None, "manga") else "") + who + "}", {"q": q})
        first = lambda c: next((m["title"].get("english") or m["title"].get("romaji") for m in (c.get("media") or {}).get("nodes") or []), None)  # noqa: E731
        return [W.al_card(m) for p in ("a", "m") for m in (d.get(p) or {}).get("media") or []] + [face(f"person-character-{c['id']}", c["name"]["full"], ", ".join(x for x in ("Character", first(c)) if x), (c.get("image") or {}).get("large"), (c.get("favourites") or 0) * 100) for c in (d.get("c") or {}).get("characters") or []] + \
            [face(f"person-staff-{c['id']}", c["name"]["full"], (c.get("primaryOccupations") or ["Anime and manga"])[0], (c.get("image") or {}).get("large"), (c.get("favourites") or 0) * 100) for c in (d.get("s") or {}).get("staff") or []]

    def people():
        if key:
            return tmdb_people(W.tmdb_get("search/person", key, query=q).get("results") or [])
        return [face(f"person-maze-{p['id']}", p["name"], ", ".join(x for x in ("On television", (p.get("country") or {}).get("name")) if x), (p.get("image") or {}).get("medium"), 3e5 if p.get("image") else 0) for p in (x["person"] for x in W._get(MAZE + "search/people?" + _q(q=q), timeout=8, retries=0) or [])]

    def writers():
        d = W._get("https://openlibrary.org/search/authors.json?" + _q(q=q, limit=8), timeout=8, retries=0).get("docs") or []
        return [face(f"person-ol-{a['key']}", a["name"], ", ".join(x for x in ("Writer", a.get("top_work")) if x), f"https://covers.openlibrary.org/a/olid/{a['key']}-L.jpg?default=false", (a.get("ratings_count") or 0) * 2000) for a in d if a.get("ratings_count")]

    def games():
        W.steam_tags()
        return [W.steam_card(x) for x in steam_find(q, 50 if kind else 20) if x.get("name")]

    def books():
        try:
            return [W.ol_card(d) for d in W._get("https://openlibrary.org/search.json?" + _q(q=q, limit=30 if kind else 14, fields=W.OL_F), timeout=7, retries=0).get("docs") or []]
        except RuntimeError:
            return [W.apple_card(x) for x in W._get("https://itunes.apple.com/search?" + _q(term=q, media="ebook", limit=20, country="US")).get("results") or []]

    def songs():
        return [W.dz_card(t, fans=t.get("rank")) for t in W.dz("search?" + _q(q=q, limit=40 if kind else 14)).get("data") or []]

    def records():
        who, disc = W._pmap(W.dz, ["search/artist?" + _q(q=q, limit=12), "search/album?" + _q(q=q, limit=20)], 2)
        disc, near = disc.get("data") or [] if kind != "person" else [], W.norm_title(q)
        fans = {a["id"]: (W.dz(f"album/{a['id']}").get("fans") or 0) for a in [a for a in disc if W.norm_title(a["title"]) == near][:1]}          # how many like the one with exactly this name
        return dz_artists(who.get("data") or []) + [face(f"album-{a['id']}", a["title"], ", ".join(x for x in ("Album" if a.get("record_type") == "album" else "Single" if a.get("record_type") == "single" else "EP", (a.get("artist") or {}).get("name")) if x), a.get("cover_big"), fans.get(a["id"])) for a in disc]

    def console():
        return igdb.search(q)

    def wiki():
        return wiki_search(q, [kind] if kind else None)
    asks = {"screen": (screen, ("movie", "tv")), "anime": (ani, ("anime", "manga", "person")), "games": (games, ("game",)), **({"console": (console, ("game",))} if igdb.AT else {}), "books": (books, ("book",)), "songs": (songs, ("music",)), "records": (records, ("music", "person")), "people": (people, ("movie", "tv", "person")), "writers": (writers, ("book", "person")), "wiki": (wiki, ("movie", "tv", "game", "book"))}
    asks = {n: f for n, (f, kinds) in asks.items() if kind is None or kind in kinds}
    ask = (W.norm_title(q) or q, kind, bool(key))
    with LOCK:
        for k in [k for k, v in ASKED.items() if time.time() - v["at"] > 600]:
            del ASKED[k]
        now = ASKED.get(ask)
        if not now:
            pool = ThreadPoolExecutor(max_workers=9)
            now = ASKED[ask] = {"at": time.time(), "jobs": {n: pool.submit(f) for n, f in asks.items()}}
            pool.shutdown(wait=False)
    end = now["at"] + 14
    waiting = [j for j in now["jobs"].values() if not j.done()]
    if waiting:                                   # first answers after about a second; the app asks again for the rest
        wait(waiting, timeout=min(patience, max(0.1, end - time.time())), return_when=FIRST_COMPLETED)
        time.sleep(0.15)
    out, who, missing, titles, late, near, years = [], {}, [], set(), False, W.norm_title(q).split(), {}
    for n, j in now["jobs"].items():
        if not j.done():
            late = late or time.time() < end
            missing.append(n)
            continue
        if j.exception():
            missing.append(n)
            continue
        for c in filter(None, j.result()):
            if c["medium"] in ("person", "album"):        # only when the name was meant: every word of it
                if near and all(f" {w}" in f" {W.norm_title(c['title'])} {W.norm_title(c['sub']) if c['medium'] == 'album' else ''}" for w in near):
                    who[c["key"]] = c
                continue
            name = (W.Have._fam(c["medium"]), W.norm_title(c["title"]))
            if n == "wiki" and name in titles:    # it only fills gaps: anything another catalogue has stays theirs
                continue
            if n == "wiki" and c["medium"] == "game" and "console" in now["jobs"] and "console" not in missing:
                continue                          # IGDB knows games better, and it has answered
            if n == "console" and any(not y or not c.get("year") or abs(y - c["year"]) <= 1 for y in years.get(name, ())):
                continue                          # Steam has it, with a price. An older game of the same name is another one
            titles.add(name)
            years.setdefault(name, []).append(c.get("year"))
            c = {k: v for k, v in c.items() if v not in (None, [], "")}
            if n == "screen" and c.get("lang") == "ja" and "Animation" in c.get("genres", []):
                c["dupe"] = True                  # AniList has the better page for these
            c["in"] = have.find(c)
            out.append(c)
    if any(c["medium"] == "anime" and c["key"].startswith("anilist-") for c in out):        # only once AniList has really answered
        out = [c for c in out if not c.get("dupe")]
    return {"q": q, "items": out, "who": list(who.values()), "missing": missing, "more": late}
