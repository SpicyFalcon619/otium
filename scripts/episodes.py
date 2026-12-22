"""Every season and episode of a series: names, pictures, what happens, who is in it and what others thought of it.

    TMDB      films' own catalogue, with a key
    TVmaze    the same for everyone without one
    Kitsu     anime, with pictures AniList knows filling the gaps
    Apple     the volumes of a manga, with their covers

What you have watched is not kept here. The library counts it, and `at` says which number an episode has in that count.
"""
from __future__ import annotations

import re
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime

import catalog
import lookup
import world as W
from core import DATA, load_json, save_json

DIR = DATA / "cache" / "episodes"
FORM = 1
KITSU = "https://kitsu.app/api/edge/"
LONG = 60                             # an anime longer than this is cut into parts


def _names(rows, n):
    return ", ".join(list(dict.fromkeys(r["name"] for r in rows if r.get("name")))[:n])


def _part(label, eps, **more):
    return {"label": label, "eps": eps, "count": len(eps), **{k: v for k, v in more.items() if v}}


def _count(parts):
    """Numbers every regular episode through the whole series, the way Simkl, MyAnimeList and the others count them."""
    at = 0
    for p in parts:
        for e in p["eps"]:
            if p.get("extra"):
                e["at"] = 0
            else:
                at += 1
                e["at"] = at
    return parts


def _tmdb(tid, key):
    head = W.tmdb_get(f"tv/{tid}", key)
    seasons = [s for s in head.get("seasons") or [] if s.get("episode_count")]
    numbers = [s["season_number"] for s in seasons]

    def some(part):
        return W.tmdb_get(f"tv/{tid}", key, append_to_response=",".join(f"season/{n}" for n in part))
    with ThreadPoolExecutor(3) as pool:
        got = {k: v for d in pool.map(some, [numbers[i:i + 18] for i in range(0, len(numbers), 18)]) for k, v in d.items() if k.startswith("season/")}
    parts = []
    for s in sorted(seasons, key=lambda s: s["season_number"] or 9999):         # the specials come last
        d = got.get(f"season/{s['season_number']}") or {}
        eps = []
        for e in d.get("episodes") or []:
            crew = e.get("crew") or []
            eps.append({"n": e["episode_number"], "title": e.get("name"), "text": e.get("overview"), "still": lookup._pic(e.get("still_path"), "w300"), "big": lookup._pic(e.get("still_path"), "w780"), "date": e.get("air_date"), "mins": e.get("runtime"),
                        "score": round(e["vote_average"], 1) if (e.get("vote_count") or 0) >= 3 else None, "last": e.get("episode_type") == "finale" or None,
                        "by": _names([c for c in crew if c.get("job") == "Director"], 2), "wrote": _names([c for c in crew if c.get("job") in ("Writer", "Teleplay", "Story")], 3),
                        "guests": [{"title": g["name"], "sub": g.get("character"), "poster": lookup._pic(g.get("profile_path"), "w185"), "key": f"person-tmdb-{g['id']}"} for g in (e.get("guest_stars") or [])[:8] if g.get("profile_path")] if len(numbers) < 12 else []})
        if eps:
            parts.append(_part("Specials" if not s["season_number"] else s["name"] if s.get("name") and len(s["name"]) < 34 else f"Season {s['season_number']}", eps, n=s["season_number"], poster=lookup._pic(s.get("poster_path"), "w342"), year=(s.get("air_date") or "")[:4], text=s.get("overview"), extra=not s["season_number"]))
    return {"source": "TMDB", "over": head.get("status") in ("Ended", "Canceled"), "parts": parts}


def _maze(d):
    by: dict = {}
    for e in (d.get("_embedded") or {}).get("episodes") or []:
        if e.get("type") == "insignificant_special":
            continue
        art = e.get("image") or {}
        by.setdefault(e["season"] if e.get("number") else 0, []).append({"n": e.get("number") or 0, "title": e.get("name"), "text": lookup._plain(e.get("summary")), "still": art.get("medium"), "big": art.get("original"), "date": e.get("airdate"), "stamp": e.get("airstamp"), "mins": e.get("runtime"), "score": (e.get("rating") or {}).get("average")})
    covers = {s["number"]: s for s in (d.get("_embedded") or {}).get("seasons") or []}
    parts = [_part(f"Season {n}" if n else "Specials", by[n], n=n, poster=((covers.get(n) or {}).get("image") or {}).get("medium"), year=(by[n][0].get("date") or "")[:4], extra=not n) for n in sorted(by, key=lambda n: n or 9999)]
    return {"source": "TVmaze", "over": d.get("status") == "Ended", "parts": parts}


def _kitsu(path):
    import json

    from connectors import http
    return json.loads(http(KITSU + path, headers={"Accept": "application/vnd.api+json"}, timeout=15, retries=1))


def _kitsu_entry(aid, kind="anime"):
    d = _kitsu("mappings?" + urllib.parse.urlencode({"filter[externalSite]": f"anilist/{kind}", "filter[externalId]": aid, "include": "item"}))
    return next((x for x in d.get("included") or [] if x["type"] == kind), None) or {}


def _kitsu_id(aid):
    return _kitsu_entry(aid).get("id")


def banner(aid, kind):
    """The wide picture Kitsu has, for what AniList has none for."""
    return ((_kitsu_entry(aid, kind).get("attributes") or {}).get("coverImage") or {}).get("original")


def _anime(aid):
    with ThreadPoolExecutor(2) as pool:
        kid = pool.submit(lookup._quiet, _kitsu_id, aid)
        m = W.al_query("query($i:Int){Media(id:$i){episodes duration status startDate{year} nextAiringEpisode{airingAt episode} streamingEpisodes{title thumbnail}}}", {"i": int(aid)})["Media"]
        kid = kid.result()
    eps: dict = {}
    if kid:
        def page(n):
            return _kitsu(f"anime/{kid}/episodes?page%5Blimit%5D=20&page%5Boffset%5D={n}&sort=number")
        first = page(0)
        rows, total = first["data"], (first.get("meta") or {}).get("count") or 0
        with ThreadPoolExecutor(6) as pool:
            for d in pool.map(lambda n: lookup._quiet(page, n), range(20, min(total, 1400), 20)):
                rows += (d or {}).get("data") or []
        for a in (r["attributes"] for r in rows):
            if a.get("number"):
                art = (a.get("thumbnail") or {}).get("original")
                eps[a["number"]] = {"n": a["number"], "title": a.get("canonicalTitle"), "text": re.sub(r"\s*\((?:Source|From)[^)]*\)\s*$", "", a.get("synopsis") or ""), "still": art, "big": art, "date": a.get("airdate"), "mins": a.get("length") or m.get("duration")}
    for s in m.get("streamingEpisodes") or []:
        got = re.match(r"Episode (\d+)(?:\s*[-:]\s*(.*))?", s.get("title") or "")
        if got and (s.get("thumbnail") or "").startswith("https"):
            e = eps.setdefault(int(got[1]), {"n": int(got[1]), "title": got[2], "text": "", "mins": m.get("duration")})
            e["still"], e["big"] = e.get("still") or s["thumbnail"], e.get("big") or s["thumbnail"]
            e["title"] = got[2] if re.fullmatch(r"(Episode )?\d*", e.get("title") or "") and got[2] else e.get("title")
    soon = m.get("nextAiringEpisode") or {}
    many = m.get("episodes") or max([soon.get("episode") or 0, *eps], default=0)
    if soon:
        e = eps.setdefault(soon["episode"], {"n": soon["episode"], "mins": m.get("duration")})
        e["stamp"] = datetime.fromtimestamp(soon["airingAt"]).astimezone().isoformat()
        e["date"] = e["stamp"][:10]
    rows = [eps.get(n) or {"n": n, "mins": m.get("duration")} for n in range(1, min(many, 3000) + 1)]
    for e in rows:
        e["title"] = e.get("title") or f"Episode {e['n']}"
        if soon and e["n"] > soon["episode"] and not e.get("date"):
            e["later"] = True
    if m.get("status") == "NOT_YET_RELEASED":
        for e in rows:
            e["later"] = True
    if len(rows) > LONG:
        size = 50 if len(rows) <= 500 else 100
        parts = [_part(f"{rows[i]['n']} to {rows[min(i + size, len(rows)) - 1]['n']}", rows[i:i + size]) for i in range(0, len(rows), size)]
    else:
        parts = [_part("Episodes", rows)] if rows else []
    return {"source": "Kitsu and AniList" if kid else "AniList", "over": m.get("status") == "FINISHED", "parts": parts}


def _volumes(title, creator):
    """The volumes of a manga, from Apple's book shop: cover, what happens, when it came out."""
    want = W.norm_title(title)
    rows = W._get("https://itunes.apple.com/search?" + urllib.parse.urlencode({"term": f"{title} volume", "entity": "ebook", "limit": 200, "country": "US"}), timeout=20).get("results") or []
    by = {}
    for x in rows:
        got = re.match(r"(.+?)[,:]?\s*(?:\(manga\)\s*)?,?\s*Vol(?:ume|\.)?\s*(\d+)\b", x.get("trackName") or "", re.I)
        if not got or W.norm_title(got[1]) != want or int(got[2]) in by:
            continue
        art = re.sub(r"/\d+x\d+bb", "/600x900bb", x.get("artworkUrl100") or "")
        by[int(got[2])] = {"n": int(got[2]), "title": f"Volume {got[2]}", "text": lookup._plain(re.sub(r"<br\s*/?>|</p>", "\n", x.get("description") or "")), "still": re.sub(r"/600x900bb", "/300x450bb", art), "big": art, "date": (x.get("releaseDate") or "")[:10], "url": x.get("trackViewUrl")}
    return {"source": "Apple Books", "over": False, "tall": True, "parts": [_part("Volumes", [by[n] for n in sorted(by)], extra=True)] if len(by) > 1 else []}


def _when(iso, stamp=None):
    """(what to show, whether it is out): "7 July 2024", or "in 3 days" for one that is still coming."""
    if stamp:
        try:
            t = datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone()
            if t > datetime.now().astimezone():
                days = (t.date() - date.today()).days
                return ("today" if days == 0 else "tomorrow" if days == 1 else f"{t:%A}" if days < 7 else f"{t.day} {t:%B}") + f" at {t:%H:%M}", False
            return f"{t.day} {t:%B %Y}", True
        except ValueError:
            pass
    try:
        d = date.fromisoformat((iso or "")[:10])
    except ValueError:
        return "", True
    days = (d - date.today()).days
    if days > 0:
        return "tomorrow" if days == 1 else f"in {days} days" if days < 15 else f"{d.day} {d:%B}" + (f" {d.year}" if d.year != date.today().year else ""), False
    return f"{d.day} {d:%B %Y}", True


def read(key, tmdb_key):
    """The whole list for one title, from disk when it is fresh. An ended series is asked for once a month, a running one twice a day."""
    path = DIR / f"{key}.json"
    old = load_json(path, None)
    if old and old.get("form") == FORM and time.time() - old["at"] < (30 * 86400 if old.get("over") else 43200):
        return old
    try:
        page = lookup.title(key, tmdb_key)
        ids = page["card"].get("ids") or {}
        if key.startswith("tmdb-tv-"):
            d = _tmdb(key.rsplit("-", 1)[1], tmdb_key)
            if not d["parts"] and ids.get("imdb"):
                d = _maze(catalog.maze_show(imdb=ids["imdb"]))
        elif key.startswith("maze-tv-"):
            d = _maze(catalog.maze_show(mid=key.rsplit("-", 1)[1]))
        elif key.startswith("simkl-tv-"):
            d = _maze(catalog.maze_show(imdb=ids.get("imdb"), tvdb=ids.get("tvdb")))
        elif key.startswith("anilist-") and page["card"]["medium"] == "anime":
            d = _anime(key[8:])
        elif key.startswith("anilist-"):
            d = _volumes(page["card"]["title"], page["card"].get("creator"))
        else:
            return {"parts": []}
    except (RuntimeError, ValueError, KeyError, TypeError):
        if old:
            return old
        raise
    d["parts"] = _count(d["parts"])
    d.update(at=time.time(), form=FORM)
    save_json(path, d)
    return d


def page(q, tmdb_key):
    """What the app draws. Dates are written out here so that "in 3 days" is always true today."""
    key = q.get("key") or ""
    if not lookup.KEY.match(key):
        raise ValueError("unknown title")
    d = read(key, tmdb_key)
    parts = []
    for p in d["parts"]:
        eps = []
        for e in p["eps"]:
            when, out = _when(e.get("date"), e.get("stamp"))
            out = out and not e.get("later")
            eps.append({k: v for k, v in {**{k: v for k, v in e.items() if k not in ("stamp", "later", "date")}, "when": when, "out": out}.items() if v not in (None, "", [])})
        parts.append({**{k: v for k, v in p.items() if k != "eps"}, "eps": eps})
    return {"parts": parts, "source": d.get("source") or "", "tall": bool(d.get("tall")), "rated": sum(1 for p in parts for e in p["eps"] if e.get("score"))}
