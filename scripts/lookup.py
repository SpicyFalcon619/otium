"""The full page for any title, in the library or not."""
from __future__ import annotations

import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import art
import catalog
import igdb
import world as W
from core import DATA, load_json, save_json

DETAILS = DATA / "cache" / "title"
KEEP = 5 * 86400
FORM = 8                              # what a page on disk looks like; an older one is read again


def _q(**kw):
    return urllib.parse.urlencode(kw)


def _youtube(videos):
    vs = [v for v in videos if v.get("site") == "YouTube"]
    vs.sort(key=lambda v: (v.get("type") != "Trailer", not v.get("official"), v.get("iso_639_1") != "en"))
    return vs[0]["key"] if vs else None


def _pic(path, size):
    return f"{W.TIMG}{size}{path}" if path else None


def home_region():
    """The country Windows is set to, for "where to watch": (code, name)."""
    try:
        import ctypes
        geo, name = ctypes.create_unicode_buffer(8), ctypes.create_unicode_buffer(80)
        k = ctypes.windll.kernel32
        k.GetUserDefaultGeoName(geo, 8)
        k.GetGeoInfoEx(geo, 8, name, 80)            # 8 is the friendly name
        said = name.value or geo.value or "United States"
        return (geo.value or "US").upper(), f"the {said}" if said.startswith("United") or said in ("Netherlands", "Philippines", "Maldives", "Bahamas") else said
    except (AttributeError, OSError):
        return "US", "the United States"


def _money(n):
    return f"${n / 1e9:.2f} billion" if n >= 1e9 else f"${n / 1e6:.0f} million" if n >= 1e6 else f"${n:,}"


def _votes(n):
    return f"{n / 1e6:.1f} million votes" if n >= 1e6 else f"{n:,} votes"


def _day(iso):
    try:
        d = date.fromisoformat((iso or "")[:10])
        return f"{d.day} {d:%B %Y}"
    except ValueError:
        return iso or None


def _plain(text):
    """Reviews arrive with bits of HTML or Markdown in them; here they are read as text."""
    t = W.html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"</?(?:a|b|i|u|em|strong|span)\b[^>]*>", "", text or "", flags=re.I)))
    t = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", t)
    return re.sub(r"\n{3,}", "\n\n", re.sub(r" ?\n ?", "\n", re.sub(r"[ \t]+", " ", re.sub(r"[*_~#>`]{1,3}|~!|!~", "", t)))).strip()


ORDER = ("Trailer", "Teaser", "Clip", "Featurette", "Behind the Scenes", "Opening Credits", "Bloopers")


def _videos(rows):
    rows = [v for v in rows if v.get("site") == "YouTube" and v.get("key")]
    rows.sort(key=lambda v: (ORDER.index(v["type"]) if v.get("type") in ORDER else 9, not v.get("official"), v.get("iso_639_1") != "en"))
    return [{"title": v.get("name") or "Video", "sub": v.get("type"), "img": f"https://i.ytimg.com/vi/{v['key']}/mqdefault.jpg", "tube": v["key"]} for v in rows[:16]]


def simkl_scores(kind, sid=None, tmdb=None):
    """What IMDb and Simkl voters say. Simkl passes both on to anyone who asks."""
    if not sid:                                     # its number for this title: the address it would send a browser to
        class Stay(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a, **k):
                return None
        try:
            urllib.request.build_opener(Stay).open(urllib.request.Request(f"https://api.simkl.com/redirect?to=simkl&tmdb={int(tmdb)}&type={kind}&client_id={catalog._cid()}", headers={"User-Agent": "Otium"}), timeout=8)
            return []
        except urllib.error.HTTPError as e:
            m = re.search(r"simkl\.com/(?:tv|movies|anime)/(\d+)", e.headers.get("Location") or "")
            if not m:
                return []
            sid = m[1]
    return _simkl_scores(catalog.simkl_title(kind, sid))


def _simkl_scores(d):
    out = []
    for site, name in (("imdb", "IMDb"), ("simkl", "Simkl"), ("mal", "MyAnimeList")):
        r = (d.get("ratings") or {}).get(site) or {}
        if r.get("rating") and (r.get("votes") or 0) > 9:
            out.append({"label": name, "value": f"{r['rating']:.1f}", "sub": _votes(r["votes"])})
    return out


def _quiet(fn, *a, **k):
    """An extra that may fail without taking the page with it."""
    try:
        return fn(*a, **k)
    except Exception:                               # any site, any answer: the page is worth more than one part of it
        return None


def _screen(kind, tid, key):
    more = "aggregate_credits,content_ratings" if kind == "tv" else "credits,release_dates"
    with ThreadPoolExecutor(2) as pool:
        votes = pool.submit(_quiet, simkl_scores, kind, tmdb=tid)
        d = W.tmdb_get(f"{kind}/{tid}", key, append_to_response=f"videos,watch/providers,recommendations,external_ids,images,reviews,keywords,{more}", include_image_language="en,null")
        whole = _quiet(W.tmdb_get, f"collection/{d['belongs_to_collection']['id']}", key) if d.get("belongs_to_collection") else None
        votes = votes.result() or []
    c = W.tmdb_card(d, kind)
    if kind == "tv":                             # a series that still runs has no last episode to finish it with
        c["eps"] = d.get("number_of_episodes") if d.get("status") in ("Ended", "Canceled") else None
    where = (d.get("watch/providers") or {}).get("results") or {}
    code, country = home_region()
    here = where.get(code) or {}
    if not (here.get("flatrate") or here.get("free")):
        country = "the United States"
    prov = where.get("US") or {} if country == "the United States" else here
    crew = d.get("aggregate_credits") or d.get("credits") or {}
    jobs = {}
    for x in crew.get("crew") or []:
        for j in x.get("jobs") or [{"job": x.get("job")}]:
            jobs.setdefault(j["job"], []).append(x)
    makers = [(x, "Created it") for x in d.get("created_by") or []] + [(x, w) for j, w in (("Director", "Directed it"), ("Screenplay", "Wrote it"), ("Writer", "Wrote it"), ("Novel", "Wrote the book"), ("Original Music Composer", "Composed the music"), ("Director of Photography", "Held the camera"))
                                                                     for x in (jobs.get(j) or [])[:3 if j == "Director" and kind == "movie" else 2] if not (kind == "tv" and j == "Director")]
    makers = [(next(p for p, _ in makers if p["id"] == i), " and ".join([w[0], *(x[0].lower() + x[1:] for x in w[1:])]).replace(" it and ", " and ")) for i, w in {p["id"]: list(dict.fromkeys(w for q, w in makers if q["id"] == p["id"])) for p, _ in makers}.items()]
    people = [x["name"] for x in d.get("created_by") or []] if kind == "tv" else [x["name"] for x in jobs.get("Director") or []]
    rated = next((x.get("rating") for x in (d.get("content_ratings") or {}).get("results") or [] if x.get("iso_3166_1") == "US"), None) or \
        next((r.get("certification") for x in (d.get("release_dates") or {}).get("results") or [] if x.get("iso_3166_1") == "US" for r in x.get("release_dates") or [] if r.get("certification")), None)
    c.update(overview=d.get("overview"), creator=", ".join(people[:3]) or None, mins=d.get("runtime") if kind == "movie" else None, imdb=(d.get("external_ids") or {}).get("imdb_id"))
    if c.get("imdb"):
        c["ids"]["imdb"] = c["imdb"]
    pics = d.get("images") or {}
    clean = sorted(pics.get("backdrops") or [], key=lambda x: (x.get("iso_639_1") is not None, -(x.get("vote_average") or 0)))      # those without lettering first
    words = d.get("keywords") or {}
    parts = sorted((x for x in (W.tmdb_card(r, "movie") for r in (whole or {}).get("parts") or []) if x and x["poster"]), key=lambda x: x.get("date") or "9999")
    mins = f"{d['runtime'] // 60} h {d['runtime'] % 60} min" if (d.get("runtime") or 0) >= 60 else f"{d['runtime']} min" if d.get("runtime") else None
    return {"card": c, "tagline": d.get("tagline"), "trailer": _youtube((d.get("videos") or {}).get("results") or []), "videos": _videos((d.get("videos") or {}).get("results") or []),
            "bits": [str(rated) if rated else None, mins, f"{d['number_of_seasons']} season{'s' if d['number_of_seasons'] != 1 else ''}" if d.get("number_of_seasons") else None],
            "scores": votes[:1] + ([{"label": "TMDB", "value": f"{d['vote_average']:.1f}", "sub": _votes(d["vote_count"])}] if d.get("vote_count") else []) + votes[1:],
            "cast": [{"name": p["name"], "as": p.get("character") or next((r["character"] for r in p.get("roles") or [] if r.get("character")), None), "img": _pic(p.get("profile_path"), "w185"), "key": f"person-tmdb-{p['id']}"} for p in (crew.get("cast") or [])[:30]],
            "makers": [{"name": p["name"], "as": w, "img": _pic(p.get("profile_path"), "w185"), "key": f"person-tmdb-{p['id']}"} for p, w in makers[:12]],
            "where": {"region": country, "link": prov.get("link"), "names": list(dict.fromkeys(p["provider_name"] for k in ("flatrate", "free", "ads") for p in prov.get(k) or []))[:6]},
            "facts": [("Directed by" if kind == "movie" else "Created by", c["creator"]), ("Shown on", ", ".join(n["name"] for n in (d.get("networks") or [])[:2]) if kind == "tv" else None), ("Length", mins),
                      ("Seasons", f"{d['number_of_seasons']}, {d['number_of_episodes']} episodes" if d.get("number_of_seasons") else None), ("Status", d.get("status") if kind == "tv" or d.get("status") != "Released" else None),
                      ("First shown" if kind == "tv" else "Released", _day(c.get("date"))), ("Rated", rated), ("Language", next((x["english_name"] for x in d.get("spoken_languages") or [] if x["iso_639_1"] == d.get("original_language")), None)),
                      ("Made in", ", ".join(x["name"] for x in (d.get("production_countries") or [])[:3])), ("Cost", _money(d["budget"]) if (d.get("budget") or 0) > 9999 else None), ("Earned", _money(d["revenue"]) if (d.get("revenue") or 0) > 9999 else None),
                      ("Original title", d.get("original_title") or d.get("original_name") if (d.get("original_title") or d.get("original_name")) != c["title"] else None)],
            "themes": [x["name"] for x in (words.get("results") or words.get("keywords") or [])][:10],
            "shots": [{"s": _pic(x["file_path"], "w500"), "l": _pic(x["file_path"], "w1280"), "f": _pic(x["file_path"], "original"), "w": x.get("width"), "h": x.get("height")} for x in clean[:24]],
            "posters": [{"s": _pic(x["file_path"], "w342"), "l": _pic(x["file_path"], "w780"), "f": _pic(x["file_path"], "original"), "w": x.get("width"), "h": x.get("height")} for x in sorted(pics.get("posters") or [], key=lambda x: -(x.get("vote_average") or 0))[:18]],
            "reviews": [{"who": r.get("author"), "score": f"{r['author_details']['rating']:g}/10" if (r.get("author_details") or {}).get("rating") else None, "text": _plain(r.get("content"))[:1800], "url": r.get("url"), "site": "TMDB"} for r in (d.get("reviews") or {}).get("results") or [] if len(r.get("content") or "") > 60][:8],
            "related": [{**x, "rel": str(x.get("year") or "Not out yet")} for x in parts] if len(parts) > 1 else [], "related_title": (whole or {}).get("name"),
            "similar": [x for x in (W.tmdb_card(r, kind) for r in (d.get("recommendations") or {}).get("results") or []) if x and x["poster"]][:20]}


def _face(n, role, who):
    return {"name": n["name"]["full"], "as": role, "img": (n.get("image") or {}).get("large"), "key": f"person-{who}-{n['id']}"}


REL = {"PREQUEL": "Before it", "SEQUEL": "After it", "PARENT": "The main story", "SIDE_STORY": "Side story", "SOURCE": "What it is based on", "ADAPTATION": "Adaptation", "SPIN_OFF": "Spin-off", "ALTERNATIVE": "Another telling", "SUMMARY": "Recap", "COMPILATION": "Compilation"}

SAME = ("Before it", "After it", "The main story", "What it is based on", "Adaptation")


def _anilist(aid):
    def ask(body):
        return W.al_query("query($i:Int){Media(id:$i){" + body + "}}", {"i": int(aid)})["Media"]
    with ThreadPoolExecutor(3) as pool:             # AniList takes seconds for a big question, so it gets three smaller ones at once
        people = pool.submit(_quiet, ask, "staff(perPage:10,sort:RELEVANCE){edges{role node{id name{full} image{large}}}} characters(sort:[ROLE,RELEVANCE],perPage:24){edges{role node{id name{full} image{large}} voiceActors(language:JAPANESE){id name{full} image{large}}}}")
        near = pool.submit(_quiet, ask, "relations{edges{relationType node{%s}}} recommendations(sort:RATING_DESC,perPage:18){nodes{mediaRecommendation{%s}}}" % (W.AL_F, W.AL_F))
        m = ask(W.AL_F + """ status volumes source trailer{id site} studios(isMain:true){nodes{name}} externalLinks{site url type} rankings{rank type context allTime} tags{name rank isMediaSpoiler isAdult}
            reviews(sort:RATING_DESC,perPage:8){nodes{summary score siteUrl user{name}}} streamingEpisodes{title thumbnail}""")
        none = {"staff": {"edges": []}, "characters": {"edges": []}, "relations": {"edges": []}, "recommendations": {"nodes": []}}
        m = {**none, **m, **(people.result() or {}), **(near.result() or {})}
    c = W.al_card(m)
    manga = c["medium"] == "manga"
    by = ", ".join(n["name"] for n in m["studios"]["nodes"]) if not manga else ", ".join(e["node"]["name"]["full"] for e in m["staff"]["edges"][:2])
    c.update(overview=re.sub(r"\n{3,}", "\n\n", re.sub(r"<[^>]+>", "", m.get("description") or "")).strip(), creator=by or None)
    rel = []
    for e in m["relations"]["edges"]:
        x = W.al_card(e["node"]) if e["relationType"] in REL else None
        if x and x["poster"]:
            rel.append({**x, "rel": REL[e["relationType"]]})
    part = not people.result() or not near.result()
    rel.sort(key=lambda x: (list(REL.values()).index(x["rel"]) > 2, x.get("year") or 9999))
    links = [(x["site"], x["url"]) for x in m.get("externalLinks") or [] if x.get("type") == "STREAMING"]
    tr = m.get("trailer") or {}
    tube = tr.get("id") if tr.get("site") == "youtube" else None
    cast = m["characters"]["edges"]
    pics = [{"s": e["thumbnail"], "l": e["thumbnail"]} for e in m.get("streamingEpisodes") or [] if (e.get("thumbnail") or "").startswith("https")][:18]
    if not c["bd"]:                             # behind the page: Kitsu's picture, or that of the season before it, or the trailer
        import episodes
        c["bd"] = _quiet(episodes.banner, aid, c["medium"]) or next((x["bd"] for x in rel if x.get("bd") and x["rel"] in SAME), None) or (f"https://i.ytimg.com/vi/{tube}/maxresdefault.jpg" if tube else None)
    banner = [x for x in ((m.get("bannerImage"), 1900, 400),) if x[0]]
    top = next((r for r in m.get("rankings") or [] if r.get("allTime") and r.get("rank")), None)
    return {"card": c, "part": part, "trailer": tube, "videos": [{"title": "Trailer", "sub": "Trailer", "img": f"https://i.ytimg.com/vi/{tube}/mqdefault.jpg", "tube": tube}] if tube else [],
            "bits": [c["fmt"] if c["fmt"] not in ("Manga", "TV") else None, f"{c['eps']} {'chapters' if manga else 'episodes'}" if c["eps"] else None, f"{m['duration']} min each" if m.get("duration") and not manga else None],
            "scores": [{"label": "AniList", "value": f"{m['averageScore']}%", "sub": f"{m.get('popularity') or 0:,} readers" if manga else f"{m.get('popularity') or 0:,} viewers"}] if m.get("averageScore") else [],
            "cast": [_face(e["node"], (f"Voice: {e['voiceActors'][0]['name']['full']}" if e.get("voiceActors") else (e.get("role") or "").capitalize()), "character") for e in cast],
            "voices": [{**_face(e["voiceActors"][0], e["node"]["name"]["full"], "staff")} for e in cast if e.get("voiceActors")],
            "makers": [_face(e["node"], e["role"], "staff") for e in m["staff"]["edges"]],
            "where": {"links": links[:6]} if links else None, "related": rel[:16],
            "facts": [("By" if manga else "Studio", by), ("Format", c["fmt"]), ("Episodes" if not manga else "Chapters", c["eps"]), ("Volumes", m.get("volumes")), ("Status", (m.get("status") or "").replace("_", " ").capitalize()),
                      ("Started", _day(c.get("date")) if c.get("date") else c.get("year")), ("Based on", (m.get("source") or "").replace("_", " ").lower().capitalize() if m.get("source") not in (None, "ORIGINAL", "OTHER") else None),
                      ("Ranked", f"#{top['rank']} {top['context']}" if top else None), ("Japanese title", c["alt"] if c["alt"] != c["title"] else None)],
            "themes": [t["name"] for t in m.get("tags") or [] if not t.get("isMediaSpoiler") and not t.get("isAdult") and (t.get("rank") or 0) >= 60][:10],
            "shots": [{"s": u, "l": u, "w": w, "h": h} for u, w, h in banner] + pics, "posters": [{"s": c["poster"], "l": c["poster"]}] if c.get("poster") else [],
            "reviews": [{"who": r["user"]["name"], "score": f"{r['score']}/100", "text": r["summary"], "url": r["siteUrl"], "site": "AniList"} for r in (m.get("reviews") or {}).get("nodes") or [] if r.get("summary") and r.get("user")],
            "similar": [x for x in (W.al_card(n["mediaRecommendation"]) for n in m["recommendations"]["nodes"]) if x and x["poster"]]}


def _needs(htm):
    """Steam's system requirements, line by line."""
    out = []
    for part in re.findall(r"<li>(.*?)</li>", htm or "", re.S):
        t = _plain(part).strip()
        a, _, b = t.partition(":")
        if b.strip() and len(a) < 30 and a.strip().rstrip("*").strip() not in ("Additional Notes", "DirectX", "Sound Card", "Network"):
            out.append([a.strip().rstrip("*").strip(), b.strip()])
    return out


def _steam(app):
    pool_ = ThreadPoolExecutor(1)               # how long it takes, and the critics: worth a few seconds, never the page
    more = pool_.submit(igdb.find, 6, steam=app)
    pool_.shutdown(wait=False)
    x = W.steam_items([app])
    c = W.steam_card({**x[0], "type": 0}) if x else None
    if not c:
        raise ValueError("Steam has no page for this game")
    if art.weak(c["poster"]):                   # the shop has no tall cover: somebody else may
        c["poster"] = art.one({"id": c["key"], "medium": "game", "title": c["title"], "year": c["year"], "ids": c["ids"], "extra": {}}) or c["poster"]
    d = ((W._get(f"https://store.steampowered.com/api/appdetails?appids={app}&cc=us&l=en") or {}).get(str(app)) or {}).get("data") or {}
    c["overview"] = d.get("short_description") or c["overview"]
    like = []
    tags = [t for t in c.get("labels", []) if t not in ("Singleplayer", "Multiplayer", "Indie", "Action", "Adventure", "Great Soundtrack")][:2]
    pool = (load_json(W.pool_path("game"), {}) or {}).get("cards") or {}
    if tags:                                    # same rare tags, from the pool that is already on disk
        mine = set(c.get("labels", []))
        like = sorted((g for g in pool.values() if g["key"] != c["key"]), key=lambda g: (-len(mine & set(g.get("labels", []))), -(g.get("score") or 0)))[:14]
    extra = [y for y in (W.steam_card({**z, "type": 0}) for z in (_quiet(W.steam_items, d["dlc"][:24]) or [])) if y and y["poster"]] if d.get("dlc") else []
    ach = d.get("achievements") or {}
    need = d.get("pc_requirements") if isinstance(d.get("pc_requirements"), dict) else {}
    films = [{"title": v.get("name") or "Trailer", "sub": "Trailer", "img": v.get("thumbnail"), "stream": (v.get("hls_h264") or (v.get("mp4") or {}).get("max") or "").replace("http://", "https://")} for v in d.get("movies") or []]
    crit, g = d.get("metacritic") or {}, more.result() or {}
    return {"card": c, "videos": [v for v in films if v["stream"]][:12], "shots": [{"s": s["path_thumbnail"], "l": s["path_full"], "w": 1920, "h": 1080} for s in (d.get("screenshots") or [])[:24]],
            "bits": [(f"{c.get('price')}, {c['off']}% off" if c.get("off") else c.get("price"))], "app": str(app),
            "scores": ([{"label": "Steam", "value": f"{int(c['score'] * 10)}%", "sub": f"{c['votes']:,} reviews"}] if c.get("score") else []) + ([{"label": "Metacritic", "value": str(crit["score"]), "sub": "critics", "url": crit.get("url")}] if crit.get("score") else [s for s in igdb.scores(g) if s["label"] == "Critics"]),
            "facts": [("Made by", c.get("creator")), *igdb.lasts(g), ("Published by", ", ".join((d.get("publishers") or [])[:2])), ("Price", (f"{c.get('price')}, {c['off']}% off" if c.get("off") else c.get("price"))), ("Released", (d.get("release_date") or {}).get("date") or c.get("date")),
                      ("Players", ", ".join(x["description"] for x in (d.get("categories") or []) if x["description"] in ("Single-player", "Multi-player", "Co-op", "Online Co-op", "PvP"))),
                      ("Controller", {"full": "Full support", "partial": "Partial support"}.get(d.get("controller_support"))), ("Achievements", ach.get("total")), ("Languages", len([p for p in re.sub(r"<br>.*", "", d.get("supported_languages") or "").split(",") if p.strip()]) or None)],
            "needs": _needs(need.get("recommended")) or _needs(need.get("minimum")), "needs_title": "What your PC needs, at best" if _needs(need.get("recommended")) else "What your PC needs",
            "badges": [{"name": a.get("localized_name") or a["name"], "img": a["path"]} for a in ach.get("highlighted") or [] if a.get("path")], "themes": c.get("labels"), "labels": c.get("labels"), "story": _plain(re.sub(r"<img[^>]*>", "", re.sub(r"<(?:br|/p|/h\d|/li)[^>]*>", "\n", d.get("about_the_game") or "")))[:1600],
            "related": [{**y, "rel": y.get("price") or "Add-on"} for y in extra], "related_title": "Add-ons", "similar": like}


def _author(aid):
    """Who wrote it: a face and a few lines, for the page of a book."""
    a = W._get(f"https://openlibrary.org/authors/{aid}.json")
    return {"name": a.get("name"), "as": "Author", "img": f"https://covers.openlibrary.org/a/olid/{aid}-L.jpg?default=false" if a.get("photos") else None, "key": f"person-ol-{aid}"}


def _book(wid):
    with ThreadPoolExecutor(3) as pool:
        work = pool.submit(W._get, f"https://openlibrary.org/works/{wid}.json", timeout=25)
        found = pool.submit(W._get, "https://openlibrary.org/search.json?" + _q(q=f"key:/works/{wid}", fields=W.OL_F, limit=1))
        prints = pool.submit(_quiet, W._get, f"https://openlibrary.org/works/{wid}/editions.json?limit=80")
        d, rows, prints = work.result(), found.result().get("docs") or [{}], (prints.result() or {}).get("entries") or []
    c = W.ol_card({**rows[0], "key": f"/works/{wid}", "title": d["title"], "subject": [s for s in rows[0].get("subject") or [] if not W.SPICY.search(s)], "cover_i": rows[0].get("cover_i") or (d.get("covers") or [None])[0]})
    if not c:
        raise ValueError("Open Library has no page for this book")
    desc = d.get("description")
    c["overview"] = re.split(r"\n-{3,}|\(\[source", (desc.get("value") if isinstance(desc, dict) else desc) or "")[0].strip() or None
    author = (rows[0].get("author_name") or [None])[0]
    ids = [a["author"]["key"].rsplit("/", 1)[-1] for a in d.get("authors") or [] if (a.get("author") or {}).get("key")][:3]
    more = _quiet(W._get, "https://openlibrary.org/search.json?" + _q(author=author, sort="rating", limit=20, fields=W.OL_F)) if author else {}
    covers = list(dict.fromkeys([x for x in d.get("covers") or [] if x and x > 0] + [e["covers"][0] for e in prints if (e.get("covers") or [0])[0] and e["covers"][0] > 0]))
    first = d.get("first_sentence")
    said = (first.get("value") if isinstance(first, dict) else first) or next((e["excerpt"] for e in d.get("excerpts") or [] if isinstance(e.get("excerpt"), str) and 20 < len(e["excerpt"]) < 180), None)
    return {"card": c, "tagline": f"\u201c{said.strip()}\u201d" if said else None, "bits": [f"{c['pages']} pages" if c.get("pages") else None], "cast": [a for a in (_quiet(_author, i) for i in ids) if a and a["name"]],
            "scores": [{"label": "Open Library", "value": f"{c['score'] / 2:.1f}", "sub": f"{c['votes']:,} readers, of 5"}] if c.get("score") else [],
            "facts": [("By", c.get("creator")), ("First published", c.get("year")), ("Pages", c.get("pages")), ("Editions", len(prints) if len(prints) > 1 else None), ("Set in", ", ".join((d.get("subject_places") or [])[:3])), ("About", ", ".join([p for p in d.get("subject_people") or [] if len(p) < 30][:4]))],
            "posters": [{"s": f"https://covers.openlibrary.org/b/id/{i}-M.jpg", "l": f"https://covers.openlibrary.org/b/id/{i}-L.jpg"} for i in covers[:24]], "posters_title": "Covers over the years",
            "similar": [x for x in (W.ol_card(b) for b in (more or {}).get("docs") or []) if x and x["key"] != c["key"]], "similar_title": f"More by {author}" if author else None}


def _apple(bid):
    x = (W._get(f"https://itunes.apple.com/lookup?id={int(bid)}").get("results") or [None])[0]
    c = x and W.apple_card(x)
    if not c:
        raise ValueError("Apple Books has no page for this book")
    text = re.sub(r"<br\s*/?>|</p>", "\n", x.get("description") or "")
    c["overview"] = re.sub(r"\n{3,}", "\n\n", W.html.unescape(re.sub(r"<[^>]+>", "", text))).strip()
    more = W._get(f"https://itunes.apple.com/lookup?id={x['artistId']}&entity=ebook&limit=24").get("results") or [] if x.get("artistId") else []
    return {"card": c, "scores": [{"label": "Apple Books", "value": f"{x['averageUserRating']:.1f}", "sub": f"{x['userRatingCount']:,} readers, of 5"}] if x.get("averageUserRating") else [],
            "facts": [("By", c["creator"]), ("Released", _day((x.get("releaseDate") or "")[:10])), ("Price", x.get("formattedPrice"))],
            "similar": [y for y in (W.apple_card(b) for b in more) if y and y["key"] != c["key"] and y["poster"]], "similar_title": f"More by {c['creator']}"}


def tracks(rows, own=True):
    return [{"key": f"deezer-{x['id']}", "title": x["title"], "sub": x["artist"]["name"] if not own else f"{x['duration'] // 60}:{x['duration'] % 60:02d}", "secs": x["duration"], "n": n} for n, x in enumerate(rows, 1)]


def _song(tid):
    t = W.dz(f"track/{tid}")
    c = W.dz_card(t)
    if not c:
        raise ValueError("Deezer has no page for this track")
    aid = t["artist"]["id"]
    with ThreadPoolExecutor(5) as pool:
        a, top, near, album, all_ = [pool.submit(_quiet, W.dz, p) for p in (f"artist/{aid}", f"artist/{aid}/top?limit=10", f"artist/{aid}/related?limit=12", f"album/{t['album']['id']}", f"artist/{aid}/albums?limit=40")]
        a, album = a.result() or {}, album.result() or {}
        top, near, all_ = [(x.result() or {}).get("data") or [] for x in (top, near, all_)]

    def first(x):
        rows = W.dz(f"artist/{x['id']}/top?limit=1").get("data") or []
        return W.dz_card(rows[0], fans=x.get("nb_fan")) if rows else None
    c["year"] = int(t["release_date"][:4]) if (t.get("release_date") or "")[:4].isdigit() else None
    length = f"{t['duration'] // 60}:{t['duration'] % 60:02d}"
    return {"card": c, "tracks": tracks((album.get("tracks") or {}).get("data") or []), "tracks_title": f"On {album.get('title') or 'the album'}", "top": tracks(top), "top_title": f"Most played by {a.get('name') or c['creator']}", "bits": [length],
            "cast": [{"name": x["name"], "as": f"{x['nb_fan']:,} listeners" if x.get("nb_fan") else "Artist", "img": x.get("picture_big") or x.get("picture_medium"), "key": f"person-deezer-{x['id']}"} for x in [a or t["artist"]] + [y for y in t.get("contributors") or [] if y["id"] != aid] + near if x.get("name")],
            "facts": [("Artist", c["creator"]), ("Album", c.get("album")), ("Released", _day(t.get("release_date"))), ("Label", album.get("label")), ("Length", length), ("Tempo", f"{t['bpm']:.0f} beats a minute" if (t.get("bpm") or 0) > 30 else None)],
            "albums": albums(all_), "similar": W._pmap(first, near[:12], 6), "similar_title": "Artists near this one"}


def albums(rows):
    seen, out = set(), []
    for x in sorted(rows, key=lambda x: (x.get("record_type") != "album", ), ):
        name = W.norm_title(re.sub(r"[(\[].*", "", x["title"]))
        if name in seen:
            continue
        seen.add(name)
        out.append({"key": f"album-{x['id']}", "title": x["title"], "sub": S_line((x.get("release_date") or "")[:4], {"ep": "EP", "single": "Single"}.get(x.get("record_type"))), "poster": x.get("cover_big") or x.get("cover_medium")})
    return out[:30]


def S_line(*parts):
    return "  ·  ".join(str(p) for p in parts if p)


def _maze(d):
    """Cast, makers, pictures and facts of a series from TVmaze, which needs no key."""
    x = d.get("_embedded") or {}
    pics = [(i, (i.get("resolutions") or {}).get("original") or {}, (i.get("resolutions") or {}).get("medium") or {}) for i in x.get("images") or []]
    stills = [e["image"] for e in x.get("episodes") or [] if (e.get("image") or {}).get("original")]
    seasons = [s for s in x.get("seasons") or [] if s.get("premiereDate")]
    face = lambda p, role: {"name": p["name"], "as": role, "img": (p.get("image") or {}).get("medium"), "key": f"person-maze-{p['id']}"}  # noqa: E731
    return {"cast": [face(c["person"], (c.get("character") or {}).get("name")) for c in x.get("cast") or []][:30], "makers": [face(c["person"], c["type"]) for c in x.get("crew") or [] if c.get("type") in ("Creator", "Developer", "Executive Producer")][:8],
            "back": next((o["url"] for i, o, _ in pics if i.get("type") == "background" and o.get("url")), None),
            "shots": [{"s": (m.get("url") or o["url"]), "l": o["url"], "w": o.get("width"), "h": o.get("height")} for i, o, m in pics if i.get("type") == "background" and o.get("url")][:14] + [{"s": i["medium"], "l": i["original"]} for i in stills[:16]],
            "posters": [{"s": (m.get("url") or o["url"]), "l": o["url"], "w": o.get("width"), "h": o.get("height")} for i, o, m in pics if i.get("type") == "poster" and o.get("url")][:18],
            "bits": [f"{len(seasons)} season{'s' if len(seasons) != 1 else ''}" if seasons else None], "scores": [{"label": "TVmaze", "value": f"{d['rating']['average']:.1f}", "sub": "of 10"}] if (d.get("rating") or {}).get("average") else [],
            "facts": [("Shown on", ((d.get("network") or d.get("webChannel") or {}).get("name"))), ("Seasons", len(seasons) or None), ("Length", f"{d['averageRuntime']} min an episode" if d.get("averageRuntime") else None), ("Status", d.get("status")), ("First shown", _day(d.get("premiered"))), ("Language", d.get("language"))]}


def _series(mid):
    """A series known only by its TVmaze number: found by searching without any key."""
    d = catalog.maze_show(mid=mid)
    c = catalog.maze_card(d)
    if not c:
        raise ValueError("TVmaze has no page for this series")
    m = _maze(d)
    c.update(overview=_plain(d.get("summary")), bd=m.pop("back"))
    return {"card": c, **m, "similar": []}


def _simkl(kind, sid):
    """Films and series without a TMDB key."""
    d = catalog.simkl_title(kind, sid)
    c = catalog.simkl_card(d, kind)
    if not c:
        raise ValueError("Simkl has no page for this title")
    ids = d.get("ids") or {}
    m = _quiet(lambda: _maze(catalog.maze_show(imdb=ids.get("imdb"), tvdb=ids.get("tvdb")))) if kind == "tv" else None
    m = m or {}
    c["overview"] = d.get("overview")
    c["bd"] = c.get("bd") or m.pop("back", None)
    tubes = [t for t in d.get("trailers") or [] if t.get("youtube")]
    near = [catalog.simkl_card(x, kind) for x in (d.get("users_recommendations") or []) + (d.get("similar") or [])]
    eps = d.get("total_episodes")
    fan = [f"https://simkl.in/fanart/{d['fanart']}_{z}.jpg" for z in ("medium", "w")] if d.get("fanart") else None
    return {"card": c, "trailer": tubes[0]["youtube"] if tubes else None, "videos": [{"title": t.get("name") or "Trailer", "sub": "Trailer", "img": f"https://i.ytimg.com/vi/{t['youtube']}/mqdefault.jpg", "tube": t["youtube"]} for t in tubes[:8]],
            "bits": [d.get("certification"), f"{d['runtime']} min" if d.get("runtime") else None] + (m.get("bits") or []), "scores": _simkl_scores(d) + (m.get("scores") or []), "cast": m.get("cast"), "makers": m.get("makers"), "posters": m.get("posters"),
            "shots": m.get("shots") or ([{"s": fan[0], "l": fan[1]}] if fan else []),
            "facts": [("Directed by" if kind == "movie" else "Shown on", d.get("director") if kind == "movie" else d.get("network")), ("Length", f"{d['runtime']} min" if d.get("runtime") else None),
                      ("Episodes", eps), ("Status", (d.get("status") or "").capitalize() if kind == "tv" else None), ("Released", _day(c.get("date"))), ("Rated", d.get("certification")), ("Made in", d.get("country"))],
            "similar": list({x["key"]: x for x in near if x and x["poster"]}.values())[:20]}


def _wiki(pid):
    """What no other catalogue sells: console games, old films, out of print books."""
    p = next(iter(catalog._wiki(pageids=int(pid))), None)
    c = p and catalog.wiki_card(p)
    if not c:
        raise ValueError("Wikipedia has no page for this title")
    if c["medium"] == "game":
        import gamebook
        return gamebook.page(pid)
    if c["medium"] in ("movie", "tv"):
        import filmbook
        return filmbook.page(pid)
    c["overview"] = (p.get("extract") or "").strip()
    return {"card": c, "facts": [("About", (lambda s: s[:1].upper() + s[1:])(p.get("description") or "")), ("By", c.get("creator"))], "similar": []}


def _igdb(n):
    g = igdb.find(id=n)
    if not g:
        raise RuntimeError("IGDB did not answer")
    return igdb.page(g)


def preview(tid):
    """Preview links expire within minutes, so they are always asked for fresh."""
    return W.dz(f"track/{int(tid)}").get("preview") or None


KEY = re.compile(r"^((?:tmdb|simkl)-(?:movie|tv)|maze-tv|anilist|steam|ol|apple|deezer|wiki|igdb)-([A-Za-z0-9]+)$")


def title(key, tmdb_key):
    m = KEY.match(key or "")
    if not m:
        raise ValueError("unknown title")
    path = DETAILS / f"{key}.json"
    old = load_json(path, None)
    if old and time.time() - old["at"] < ((30 if key.startswith("wiki-") else 120) if old.get("part") else KEEP) and old.get("form") == FORM:
        return old
    site, n = m.groups()
    if site.startswith("tmdb") and not tmdb_key:
        raise ValueError("this page needs a free TMDB key (Accounts)")
    try:
        d = {"tmdb-movie": lambda: _screen("movie", n, tmdb_key), "tmdb-tv": lambda: _screen("tv", n, tmdb_key), "anilist": lambda: _anilist(n), "steam": lambda: _steam(n), "ol": lambda: _book(n), "apple": lambda: _apple(n),
             "deezer": lambda: _song(n), "simkl-movie": lambda: _simkl("movie", n), "simkl-tv": lambda: _simkl("tv", n), "wiki": lambda: _wiki(n), "igdb": lambda: _igdb(n), "maze-tv": lambda: _series(n)}[site]()
    except (RuntimeError, ValueError, KeyError, TypeError):
        if old:                                 # offline: yesterday's page beats an error
            return old
        raise
    d["facts"] = [[a, str(b)] for a, b in d["facts"] if b]
    d["bits"] = [str(b) for b in d.get("bits") or [] if b]
    if old and d.get("part") and old.get("form") == FORM:           # what was there the last time is not lost to a catalogue that is away now
        d.update({k: v for k, v in old.items() if v and not d.get(k)})
    d.update(at=time.time(), form=FORM)
    save_json(path, d)
    return d


def spare(it):
    """The usual site does not answer: a series is also on TVmaze, by its number or else by the same name and year."""
    it = it or {}
    ids, name, year = it.get("ids") or {}, W.norm_title(it.get("title") or ""), it.get("year")
    if it.get("medium") == "movie":
        import filmbook
        pid = filmbook.by_number(ids, "movie")
        return title(f"wiki-{pid}", None) if pid else None
    if it.get("medium") != "tv":
        return None
    if ids.get("imdb") or ids.get("tvdb"):
        return title(f"maze-tv-{catalog.maze_show(imdb=ids.get('imdb'), tvdb=ids.get('tvdb'))['id']}", None)
    same = [c for c in catalog.maze_search(it.get("title") or "") if c and W.norm_title(c["title"]) == name and year and c.get("year") and abs(int(year) - c["year"]) <= 1]
    return title(max(same, key=lambda c: (c["year"] == year, c.get("votes") or 0))["key"], None) if same else None


def key_for(it, tmdb_key=True):
    """The catalogue key of something in the library, so its page can show a trailer, where to watch and what is similar."""
    i = it["ids"]
    if it["medium"] in ("anime", "manga") and i.get("anilist"):
        return f"anilist-{i['anilist']}"
    if it["medium"] in ("movie", "tv") and i.get("tmdb") and tmdb_key:
        return f"tmdb-{it['medium']}-{i['tmdb']}"
    if it["medium"] in ("movie", "tv") and i.get("simkl"):
        return f"simkl-{it['medium']}-{i['simkl']}"
    if it["medium"] == "tv" and i.get("tvmaze"):
        return f"maze-tv-{i['tvmaze']}"
    app = i.get("steam") or it["extra"].get("steam_app")
    if it["medium"] == "game" and app:
        return f"steam-{app}"
    if it["medium"] == "game" and i.get("igdb") and igdb.AT:
        return f"igdb-{i['igdb']}"
    return f"ol-{i['openlibrary']}" if i.get("openlibrary") else f"apple-{i['apple']}" if i.get("apple") else f"deezer-{i['deezer']}" if i.get("deezer") else None


# ------------------------------------------------------------------ things in the library that came without a number any catalogue knows

FOUND = DETAILS.parent / "found.json"
FLOCK = threading.Lock()


def _bare(t):
    """A song without "(Radio Edit)", "[feat. X]" or " - Remastered 2011"."""
    return W.norm_title(re.sub(r"\s*[(\[].*|\s+-\s.*", "", t or "")) or W.norm_title(t or "")


def found(it):
    """(key or None, whether it has been looked for lately)."""
    got = (load_json(FOUND, {}) or {}).get(it["id"])
    return (got["key"], True) if got and (got["key"] or time.time() - got["at"] < 14 * 86400) else (None, False)


def seekable(it):
    return it["medium"] in ("movie", "tv", "anime", "game", "book", "music")


def seek(it, tmdb_key):
    """Find its page by name. Only the same name counts, with the same maker for songs and books and about the same year for the rest."""
    kind, name, year, ids = it["medium"], it["title"], it.get("year"), it["ids"]
    by = re.split(r",|;| & | feat", it.get("creator") or "")[0].strip()

    def same(cards):
        cards, plain = [c for c in cards or [] if c and c["medium"] == kind and (not year or not c.get("year") or abs(int(year) - int(c["year"])) <= 1)], W.norm_title(name)
        near = [c for c in cards if W.norm_title(c["title"]) == plain] or [c for c in cards if len(plain) > 4 and year and re.match(re.escape(name) + r"\s*[:\u2013-]", c["title"], re.I)]          # "Glass Onion" is short for "Glass Onion: A Knives Out Mystery"
        return max(near, key=lambda c: ((c.get("year") == year), c.get("votes") or 0), default=None)

    def screen():
        if tmdb_key:
            if ids.get("imdb"):
                r = W.tmdb_get(f"find/{ids['imdb']}", tmdb_key, external_source="imdb_id")
                hit = next(iter(r.get("movie_results" if kind == "movie" else "tv_results") or []), None)
                if hit:
                    return f"tmdb-{kind}-{hit['id']}"
            c = same(W.tmdb_card(r, kind) for r in W.tmdb_get(f"search/{kind}", tmdb_key, query=name).get("results") or [])
            if c:
                return c["key"]
        mine = {k: str(ids[k]) for k in ("imdb", "tmdb", "tvdb") if ids.get(k)}
        import filmbook
        chart = _quiet(catalog.simkl_chart, kind) or []
        c = next((c for c in chart if any(str(c["ids"].get(k)) == v for k, v in mine.items())), None) or same(chart)
        if c:
            return c["key"]
        if kind == "tv":
            show = _quiet(catalog.maze_show, imdb=ids.get("imdb"), tvdb=ids.get("tvdb"))
            c = f"maze-tv-{show['id']}" if show else (same(catalog.maze_search(name)) or {}).get("key")
            if c:
                return c
        pid = _quiet(filmbook.by_number, ids, kind)
        return f"wiki-{pid}" if pid else (same(catalog.wiki_search(name, [kind])) or {}).get("key")

    def song():
        clean = re.sub(r"\s*[(\[].*|\s+-\s.*", "", name).replace('"', "").strip() or name

        def fits(t):
            who, mine = W.norm_title((t.get("artist") or {}).get("name") or ""), W.norm_title(it.get("creator") or "")
            return _bare(t["title"]) == _bare(name) and (not mine or bool(who) and (who in mine or W.norm_title(by) in who))
        for ask in ([f'artist:"{by}" track:"{clean}"', f"{clean} {by}"] if by else [clean]):          # the exact way misses names with signs in them
            rows = [t for t in W.dz("search?" + _q(q=ask, limit=25)).get("data") or [] if fits(t)]
            if rows:
                break
        t = next((t for t in rows if W.norm_title(t["title"]) == W.norm_title(name)), rows[0] if rows else None)
        return f"deezer-{t['id']}" if t else None

    def game():
        W.steam_tags()
        c = next((c for c in (W.steam_card(x) for x in catalog.steam_find(name, 10) if x.get("name")) if c and W.norm_title(c["title"]) == W.norm_title(name)), None) or same(_quiet(igdb.search, name)) or same(catalog.wiki_search(name, ["game"]))
        return c and c["key"]

    def book():
        rows = [W.ol_card(d) for d in W._get("https://openlibrary.org/search.json?" + _q(title=name, limit=10, fields=W.OL_F, **({"author": by} if by else {})), timeout=15).get("docs") or []]
        c = max((c for c in rows if c and W.norm_title(c["title"]) == W.norm_title(name)), key=lambda c: c.get("votes") or 0, default=None)
        return c and c["key"]

    def anime():
        rows = W.al_query("query($q:String,$m:Int){Page(perPage:6){media(search:$q,idMal:$m,type:ANIME){%s}}}" % W.AL_F, {"m": int(ids["mal"])} if ids.get("mal") else {"q": name})["Page"]["media"]
        c = next((W.al_card(m) for m in rows), None) if ids.get("mal") else same(W.al_card(m) for m in rows)
        return c and c["key"]
    key = {"movie": screen, "tv": screen, "music": song, "game": game, "book": book, "anime": anime}[kind]()
    with FLOCK:
        all_ = load_json(FOUND, {}) or {}
        all_[it["id"]] = {"key": key, "at": round(time.time())}
        save_json(FOUND, all_)
    return key
