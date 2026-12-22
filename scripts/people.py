"""The people behind a title: a page for each of them, and which of them you have already seen somewhere else."""
from __future__ import annotations

import re
import time
from datetime import date

import lookup
import world as W
from core import DATA, load_json, save_json

DIR = DATA / "cache" / "people"
KEEP = 30 * 86400
FORM = 2
KEY = re.compile(r"^(person-(?:tmdb|maze|staff|character|deezer|ol)|album)-([A-Za-z0-9]+)$")
TALK = {10767, 10763}                 # talk shows and the news: everybody has been there once
CRAFT = {"Director", "Creator", "Writer", "Screenplay", "Story", "Novel", "Author", "Original Story"}          # the jobs that make a title somebody's own

OWN = re.compile(r"(original (creator|story)|story|chief director|director)\b", re.I)                       # the same, in AniList's words


def _born(day, place=None, died=None):
    if not day:
        return place
    try:
        d, end = date.fromisoformat(day), date.fromisoformat(died) if died else date.today()
        old = end.year - d.year - ((end.month, end.day) < (d.month, d.day))
        return f"{d.day} {d:%B %Y}" + (f" in {place}" if place else "") + (f". Died {end.day} {end:%B %Y}, aged {old}" if died else f", now {old}")
    except ValueError:
        return day


def _tmdb(n, key):
    d = W.tmdb_get(f"person/{n}", key, append_to_response="combined_credits,images")
    credits, seen = d.get("combined_credits") or {}, {}
    made = {(r.get("media_type"), r.get("id")) for r in credits.get("crew") or [] if r.get("job") in CRAFT}
    for r in sorted((credits.get("cast") or []) + (credits.get("crew") or []), key=lambda r: -(r.get("vote_count") or 0)):
        c = W.tmdb_card(r) if not set(r.get("genre_ids") or []) & TALK and not re.match(r"(him|her|them)?sel(f|ves)\b", r.get("character") or "", re.I) else None
        if c and c["poster"] and c["key"] not in seen:
            seen[c["key"]] = {**c, "as": r.get("character") or r.get("job"), "made": (r.get("media_type"), r.get("id")) in made}
    cards = list(seen.values())
    return {"name": d["name"], "job": {"Acting": "Actor", "Directing": "Director", "Writing": "Writer", "Production": "Producer", "Sound": "Composer", "Camera": "Cinematographer"}.get(d.get("known_for_department"), d.get("known_for_department")),
            "born": _born(d.get("birthday"), d.get("place_of_birth"), d.get("deathday")), "text": d.get("biography"), "img": lookup._pic(d.get("profile_path"), "h632"), "url": f"https://www.themoviedb.org/person/{n}",
            "pics": [{"s": lookup._pic(x["file_path"], "w342"), "l": lookup._pic(x["file_path"], "original"), "w": x.get("width"), "h": x.get("height")} for x in (d.get("images") or {}).get("profiles") or []][:20],
            "rows": [("Known for", cards[:24]), ("Films, newest first", sorted((c for c in cards if c["medium"] == "movie"), key=lambda c: c.get("date") or "", reverse=True)), ("Series, newest first", sorted((c for c in cards if c["medium"] == "tv"), key=lambda c: c.get("date") or "", reverse=True))]}


def _maze(n):
    import catalog
    d = W._get(f"{catalog.MAZE}people/{int(n)}?embed=castcredits")
    links = [c["_links"]["show"]["href"] for c in (d.get("_embedded") or {}).get("castcredits") or [] if not c.get("self")]
    shows = W._pmap(lambda u: catalog.maze_card(W._get(u.replace("http://", "https://"))), list(dict.fromkeys(links))[:16], 6)
    return {"name": d["name"], "job": "Actor", "born": _born(d.get("birthday"), (d.get("country") or {}).get("name"), d.get("deathday")), "img": (d.get("image") or {}).get("original"), "url": d.get("url"), "rows": [("Known for", sorted((s for s in shows if s["poster"]), key=lambda s: -s["votes"]))]}


def _staff(n):
    d = W.al_query("query($i:Int){Staff(id:$i){name{full native} image{large} description(asHtml:false) primaryOccupations dateOfBirth{year month day} homeTown siteUrl characterMedia(sort:POPULARITY_DESC,perPage:40){edges{characters{name{full}} node{%s}}} staffMedia(sort:POPULARITY_DESC,perPage:30){edges{staffRole node{%s}}}}}" % (W.AL_F, W.AL_F), {"i": int(n)})["Staff"]
    b = d.get("dateOfBirth") or {}
    day = f"{b['year']:04d}-{b['month']:02d}-{b['day']:02d}" if all(b.get(k) for k in ("year", "month", "day")) else None

    def cards(rows, name):
        out = {}
        for e in rows:
            c = W.al_card(e["node"])
            if c and c["poster"]:
                out.setdefault(c["key"], {**c, "as": name(e)})
        return list(out.values())
    return {"name": d["name"]["full"], "job": ", ".join((d.get("primaryOccupations") or [])[:2]), "born": _born(day, d.get("homeTown")), "text": lookup._plain(d.get("description")), "img": (d.get("image") or {}).get("large"), "url": d.get("siteUrl"),
            "rows": [("Voices", cards(d["characterMedia"]["edges"], lambda e: ", ".join(c["name"]["full"] for c in e.get("characters") or [] if c)[:60])), ("Worked on", cards(d["staffMedia"]["edges"], lambda e: e.get("staffRole")))]}


def _character(n):
    d = W.al_query("query($i:Int){Character(id:$i){name{full native alternative} image{large} description(asHtml:false) age gender siteUrl media(sort:POPULARITY_DESC,perPage:30){edges{voiceActors(language:JAPANESE){id name{full} image{large}} node{%s}}}}}" % W.AL_F, {"i": int(n)})["Character"]
    text = re.sub(r"~!.*?!~", "", d.get("description") or "", flags=re.S)           # what AniList itself hides as a spoiler stays out
    voices = {v["id"]: v for e in d["media"]["edges"] for v in e.get("voiceActors") or []}
    return {"name": d["name"]["full"], "job": "Character", "born": d["name"].get("native"), "text": lookup._plain(text), "img": (d.get("image") or {}).get("large"), "url": d.get("siteUrl"),
            "faces": [{"name": v["name"]["full"], "as": "Voice", "img": (v.get("image") or {}).get("large"), "key": f"person-staff-{v['id']}"} for v in list(voices.values())[:8]],
            "rows": [("Appears in", [c for c in (W.al_card(e["node"]) for e in d["media"]["edges"]) if c and c["poster"]])]}


def _deezer(n):
    a, top, all_, near = W._pmap(W.dz, [f"artist/{n}", f"artist/{n}/top?limit=30", f"artist/{n}/albums?limit=60", f"artist/{n}/related?limit=20"], 4)
    return {"name": a["name"], "job": "Artist", "born": f"{a.get('nb_fan') or 0:,} listeners on Deezer", "img": a.get("picture_xl"), "url": a.get("link"), "tracks": lookup.tracks(top.get("data") or [])[:10], "tracks_title": "Most played", "albums": lookup.albums(all_.get("data") or []),
            "faces": [{"name": x["name"], "as": "Artist", "img": x.get("picture_big"), "key": f"person-deezer-{x['id']}"} for x in near.get("data") or []], "faces_title": "Artists near this one", "rows": []}


def _album(n):
    a = W.dz(f"album/{n}")
    by = a.get("artist") or {}
    more = W.dz(f"artist/{by['id']}/albums?limit=60").get("data") or [] if by.get("id") else []
    mins = round((a.get("duration") or 0) / 60)
    return {"name": a["title"], "job": "Album", "born": lookup.S_line(by.get("name"), (a.get("release_date") or "")[:4], f"{a.get('nb_tracks')} songs, {mins} minutes", ", ".join(g["name"] for g in (a.get("genres") or {}).get("data") or [])[:40]), "img": a.get("cover_xl"), "url": a.get("link"),
            "tracks": lookup.tracks((a.get("tracks") or {}).get("data") or []), "tracks_title": "Songs", "albums": [x for x in lookup.albums(more) if x["key"] != f"album-{n}"], "faces": [{"name": x["name"], "as": "Artist", "img": x.get("picture_big"), "key": f"person-deezer-{x['id']}"} for x in a.get("contributors") or [by] if x.get("name")], "rows": []}


def _writer(n):
    a = W._get(f"https://openlibrary.org/authors/{n}.json")
    bio = a.get("bio")
    books = W._get("https://openlibrary.org/search.json?" + lookup._q(q=f"author_key:{n}", sort="readinglog", limit=40, fields=W.OL_F)).get("docs") or []
    pics = [p for p in a.get("photos") or [] if p and p > 0]
    return {"name": a["name"], "job": "Writer", "born": lookup.S_line(a.get("birth_date"), a.get("death_date")), "text": lookup._plain(bio.get("value") if isinstance(bio, dict) else bio), "img": f"https://covers.openlibrary.org/a/id/{pics[0]}-L.jpg" if pics else None,
            "url": f"https://openlibrary.org/authors/{n}", "pics": [{"s": f"https://covers.openlibrary.org/a/id/{p}-M.jpg", "l": f"https://covers.openlibrary.org/a/id/{p}-L.jpg"} for p in pics[:12]], "rows": [("Books", [c for c in (W.ol_card(b) for b in books) if c])]}


def read(key, tmdb_key):
    m = KEY.match(key or "")
    if not m:
        raise ValueError("unknown person")
    path = DIR / f"{key}.json"
    old = load_json(path, None)
    if old and old.get("form") == FORM and time.time() - old["at"] < KEEP:
        return old
    who, n = m.groups()
    if who == "person-tmdb" and not tmdb_key:
        raise ValueError("this page needs a free TMDB key (Accounts)")
    try:
        d = {"person-tmdb": lambda: _tmdb(n, tmdb_key), "person-maze": lambda: _maze(n), "person-staff": lambda: _staff(n), "person-character": lambda: _character(n), "person-deezer": lambda: _deezer(n), "person-ol": lambda: _writer(n), "album": lambda: _album(n)}[who]()
    except (RuntimeError, ValueError, KeyError, TypeError):
        if old:
            return old
        raise
    d.update(at=time.time(), form=FORM)
    save_json(path, d)
    return d


def known(key, lib, tmdb_key):
    """Who in this title you have met before: [(person, [titles of yours])]. Those with the most come first."""
    page = lookup.title(key, tmdb_key)
    mine = [i for i in lib["items"] if not i.get("hidden") and i["status"] in ("completed", "in_progress", "paused", "dropped")]
    out = []
    if key.startswith("tmdb-") and tmdb_key:
        have = {f"tmdb-{i['medium']}-{i['ids']['tmdb']}": i for i in mine if i["medium"] in ("movie", "tv", "anime") and i["ids"].get("tmdb")}

        def one(p):
            d = read(p["key"], tmdb_key)
            return p, [have[c["key"]] for _, row in d["rows"][:1] + d["rows"][1:] for c in row if c["key"] in have and c["key"] != key]
        out = W._pmap(one, (page.get("cast") or [])[:14] + (page.get("makers") or [])[:4], 7)
    elif key.startswith("anilist-") and page.get("voices"):
        have = {i["ids"]["anilist"]: i for i in mine if i["medium"] == "anime" and i["ids"].get("anilist")}
        who = {p["key"].rsplit("-", 1)[1]: p for p in page["voices"][:14]}
        d = W.al_query("query{" + " ".join(f"s{n}:Staff(id:{n}){{characterMedia(sort:POPULARITY_DESC,perPage:50){{nodes{{id}}}}}}" for n in who) + "}")
        out = [(p, [have[str(x["id"])] for x in (d.get(f"s{n}") or {}).get("characterMedia", {}).get("nodes") or [] if str(x["id"]) in have and f"anilist-{x['id']}" != key]) for n, p in who.items()]
    done, seen = [], set()
    for p, items in out:
        items = list({i["id"]: i for i in items}.values())
        if items and p["key"] not in seen:
            seen.add(p["key"])
            items.sort(key=lambda i: (-(i.get("rating") or 0), i["title"]))
            done.append((p, items))
    return sorted(done, key=lambda x: -len(x[1]))


def also(key, tmdb_key):
    """What else there is from the people behind a title: [(name of the row, its cards)]. A row of one or two is no row."""
    import catalog
    page = lookup.title(key, tmdb_key)
    card, out = page.get("card") or {}, []
    kind, shown = card.get("medium"), {key} | {c["key"] for c in page.get("related") or []}

    def add(name, cards):
        cards = list({c["key"]: c for c in cards or [] if c and c.get("poster") and c["key"] not in shown}.values())[:20]
        if len(cards) < 3:
            return False
        shown.update(c["key"] for c in cards)
        out.append((name, cards))
        return True

    def of(p, name, keep=lambda c: True):
        d = lookup._quiet(read, p["key"], tmdb_key) if p.get("key") else None
        return bool(d) and add(name, [c for _, row in d["rows"] for c in row if keep(c)])
    makers, cast = page.get("makers") or [], page.get("cast") or []
    if key.startswith("tmdb-"):
        any(of(p, f"More by {p['name']}", lambda c: c.get("made")) for p in makers[:4] if re.search("directed|created|wrote", p.get("as") or "", re.I))
        any(of(p, f"More with {p['name']}") for p in cast[:3])
    elif key.startswith("anilist-"):
        own = sorted((p for p in makers if OWN.match(p.get("as") or "")), key=lambda p: not p["as"].lower().startswith("director"))
        any(of(p, f"More by {p['name']}", lambda c: c["medium"] == kind and OWN.match(c.get("as") or "")) for p in own[:2])
    elif key.startswith("steam-") and card.get("creator"):
        ids = (lookup._quiet(catalog.steam_ids, 1, 24, developer=card["creator"]) or [[]])[0]
        add(f"More by {card['creator']}", [W.steam_card(x) for x in (lookup._quiet(W.steam_items, ids) or [])] if len(ids) > 2 else [])
    if not page.get("similar") and kind in catalog.TOP and kind != "music" and card.get("genres"):
        g = card["genres"][0]                       # nobody recommends anything here: what people like of the same sort
        got = lookup._quiet(catalog.browse, kind, g, "popular", None, 1, tmdb_key)
        add("More like this", got[0] if got else [])
    return out
