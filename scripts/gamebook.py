"""The whole page of a game that Steam does not sell: Grand Theft Auto VI, Nintendo's and Sony's own games, old ones.

Three open catalogues put together. Wikipedia tells what it is and how it plays, Wikidata has the facts (makers, platforms, scores, awards,
characters, trailers, the rest of the series), and Microsoft's store has screenshots and trailers of everything that also came out for Xbox.
None of them needs a key, and only the name or number of the game is sent. How the story goes is left out: it would spoil it.
"""
from __future__ import annotations

import re
import threading
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import catalog
import igdb
import world as W
from core import load_json, norm_title

WIKI = "https://en.wikipedia.org/w/api.php?"
DATA = "https://www.wikidata.org/w/api.php?"
SHOP = "https://displaycatalog.mp.microsoft.com/v7.0/"
CRITICS = {"Q150248": "Metacritic", "Q21039459": "OpenCritic"}
MAKERS = (("Made by", "P178"), ("Published by", "P123"), ("Directed by", "P57"), ("Written by", "P58"), ("Music by", "P86"))
SHORT = {"PlayStation 5": "PS5", "PlayStation 4": "PS4", "PlayStation 3": "PS3", "PlayStation 2": "PS2", "Xbox Series X and Series S": "Xbox Series X|S", "Xbox Series X/S": "Xbox Series X|S", "Microsoft Windows": "Windows", "Nintendo Switch 2": "Switch 2", "Nintendo Switch": "Switch"}
SPOILS = re.compile(r"plot|synopsis|story|ending|character|setting|cast", re.I)


PLAYS = (("open world", "Open World"), ("survival horror", "Horror"), ("horror", "Horror"), ("role playing", "RPG"), ("stealth", "Stealth"), ("shooter", "Shooter"), ("puzzle", "Puzzle"), ("platformer", "Platformer"), ("platform game", "Platformer"), ("racing", "Racing"), ("crime", "Crime"), ("fighting game", "Fighting"), ("strategy", "Strategy"), ("co operative", "Co-op"), ("science fiction", "Sci-Fi"), ("fantasy", "Fantasy"))
ONE = threading.Lock()                  # Wikipedia and Wikidata turn away whoever asks several things at once


def _q(**kw):
    return urllib.parse.urlencode(kw)


def _ask(base, **kw):
    with ONE:
        return W._get(base + _q(format="json", **kw), timeout=20, retries=2)


# ------------------------------------------------------------------ Wikidata

def _good(claims, p):
    """The statements that hold: the preferred ones where there are any, never one marked as wrong or out of date."""
    rows = [c for c in claims.get(p) or [] if c.get("rank") != "deprecated" and (c.get("mainsnak") or {}).get("datavalue")]
    return [c for c in rows if c["rank"] == "preferred"] or rows


def _val(snak):
    v = ((snak or {}).get("datavalue") or {}).get("value")
    return v.get("id") or v.get("time") or v.get("text") or v.get("amount") if isinstance(v, dict) else v


def _of(claims, p):
    return [_val(c["mainsnak"]) for c in _good(claims, p)]


def _side(c, p):
    return next((_val(s) for s in (c.get("qualifiers") or {}).get(p) or []), None)


def claims(qid):
    d = _ask(DATA, action="wbgetentities", ids=qid, props="claims")
    return (((d.get("entities") or {}).get(qid)) or {}).get("claims") or {}


def names(ids):
    """{number: (name, article)} for whatever the facts point at, fifty at a time."""
    ids, out = [i for i in dict.fromkeys(ids) if re.fullmatch(r"Q\d+", i or "")], {}
    for n in range(0, len(ids), 50):
        d = _ask(DATA, action="wbgetentities", ids="|".join(ids[n:n + 50]), props="labels|sitelinks", languages="en|mul", sitefilter="enwiki")
        for k, e in (d.get("entities") or {}).items():
            says = e.get("labels") or {}
            out[k] = ((says.get("en") or says.get("mul") or {}).get("value"), ((e.get("sitelinks") or {}).get("enwiki") or {}).get("title"))
    return out


def _day(t):
    """"+2026-11-19T00:00:00Z" as a date, or only its year when no more is known."""
    m = re.match(r"\+(\d{4})-(\d\d)-(\d\d)", t or "")
    if not m:
        return None, None
    y, mo, d = map(int, m.groups())
    if not mo or not d:
        return None, str(y)
    try:
        return date(y, mo, d).isoformat(), f"{d} {date(y, mo, d):%B} {y}"
    except ValueError:
        return None, str(y)


def scores(cl):
    """The critics' averages out of a hundred, the newest of each."""
    best = {}
    for c in _good(cl, "P444"):
        who, m = CRITICS.get(_side(c, "P447")), re.fullmatch(r"(\d{1,3})/100", str(_val(c["mainsnak"]) or "").strip())
        when = _side(c, "P585") or ""
        if who and m and int(m[1]) <= 100 and when >= best.get(who, ("",))[0]:
            best[who] = (when, m[1], _side(c, "P7887"), _side(c, "P2699"))
    return [{"label": who, "value": best[who][1], "sub": f"{int(float(best[who][2])):,} critics" if best[who][2] else "critics", "url": best[who][3]} for who in ("Metacritic", "OpenCritic") if who in best]


def _faces(cl, said):
    """Characters, with who plays them. Only the ones Wikidata has a name for."""
    out = []
    for c in _good(cl, "P674")[:14]:
        name, by = (said.get(_val(c["mainsnak"])) or (None,))[0], (said.get(_side(c, "P175")) or (None,))[0]
        if name:
            out.append({"name": name, "as": by or ""})
    return sorted(out, key=lambda f: not f["as"])


def _awards(cl, said):
    """What it won, the newest first: "Game of the Year (2026)"."""
    won = []
    for c in _good(cl, "P166"):
        name, day = (said.get(_val(c["mainsnak"])) or (None,))[0], _side(c, "P585") or ""
        if name:
            won.append((day, re.sub(r"^The Game Awards?(?: for |\s*[\u2212\u2013\u2014:-]\s*)|^(?:BAFTA|D\.I\.C\.E\.|Golden Joystick) Awards? for ", "", name) + (f" ({day[1:5]})" if day else "")))
    won = list(dict.fromkeys(n for _, n in sorted(won, reverse=True)))
    return ", ".join(won[:4]) + (f" and {len(won) - 4} more" if len(won) > 4 else "") if won else None


def _sold(cl):
    n = max((int(float(v)) for v in _of(cl, "P2664") if v), default=0)
    return f"{n / 1e6:.1f} million copies".replace(".0 ", " ") if n >= 1e6 else None


def facts(cl, said):
    def those(p, n=3):
        return ", ".join(list(dict.fromkeys(filter(None, ((said.get(i) or (None,))[0] for i in _of(cl, p)))))[:n])
    days = sorted(t for t in _of(cl, "P577") if t)
    first = next((d for d in days if _day(d)[0]), days[0] if days else None)
    out = [(a, those(p)) for a, p in MAKERS] + [("Released", _day(first)[1] if first else None), ("Plays on", ", ".join(SHORT.get(x, x) for x in those("P400", 8).split(", "))), ("Players", those("P404", 4).replace(" video game", "").replace(" mode", "").capitalize()),
           ("Takes place in", those("P840", 2)), ("Engine", those("P408", 1)), ("Series", those("P179", 1)), ("Sold", _sold(cl)), ("Won", _awards(cl, said))]
    return [(a, b) for a, b in out if b], _day(first)[0] if first else None


def tubes(cl):
    """Trailers Wikidata lists by name, on YouTube."""
    out = []
    for c in _good(cl, "P1651"):
        v, name = _val(c["mainsnak"]), _side(c, "P1476") or _side(c, "P1810")
        if re.fullmatch(r"[\w-]{11}", str(v or "")):
            out.append({"title": name or "Trailer", "sub": "Trailer" if not name or "trailer" in name.lower() else "Video", "img": f"https://i.ytimg.com/vi/{v}/mqdefault.jpg", "tube": v})
    return out


def series(qid, own):
    """The other games of its series, oldest first."""
    d = _ask(DATA, action="query", list="search", srsearch=f"haswbstatement:P179={qid} haswbstatement:P31=Q7889", srlimit=40)
    others = [x["title"] for x in (d.get("query") or {}).get("search") or [] if x["title"] != own]
    if not others:
        return []
    pages, cards = [t for _, t in names(others + [own]).values() if t], []
    for n in range(0, len(pages), 20):
        with ONE:
            cards += [c for c in map(catalog.wiki_card, catalog._wiki(titles="|".join(pages[n:n + 20]))) if c and c["medium"] == "game" and c["poster"]]
    return [{**c, "rel": str(c["year"] or "")} for c in sorted(cards, key=lambda c: c["year"] or 9999)][:30]


# ------------------------------------------------------------------ Microsoft's store

def _pic(uri, w, h):
    return f"https:{uri}?w={w}&h={h}&q=85" if (uri or "").startswith("//store-images.s-microsoft.com/") else None


def xbox_find(name):
    """The number of a game there, only by its very name."""
    d = W._get(SHOP + "productFamilies/autosuggest?" + _q(market="US", languages="en-US", productFamilyNames="Games", query=name), timeout=12, retries=0)
    rows = [p for r in d.get("Results") or [] for p in r.get("Products") or [] if p.get("Type") == "Game" and norm_title(p.get("Title")) == norm_title(name)]
    return rows[0]["ProductId"] if rows else None


def xbox(pid):
    """Pictures, trailers, the maker's own words and what players there think of it."""
    d = W._get(SHOP + "products?" + _q(bigIds=pid.upper(), market="US", languages="en-us"), timeout=15)
    p = next(iter(d.get("Products") or []), None)
    says = ((p or {}).get("LocalizedProperties") or [None])[0]
    if not says:
        return {}
    by, shots = {}, []
    for i in says.get("Images") or []:
        by.setdefault(i.get("ImagePurpose"), i["Uri"])
        if i.get("ImagePurpose") == "Screenshot" and i["Uri"] not in shots and (i.get("Width") or 0) > (i.get("Height") or 0):
            shots.append(i["Uri"])
    films = [{"title": v.get("Caption") or "Trailer", "sub": "Trailer", "img": _pic((v.get("PreviewImage") or {}).get("Uri"), 480, 270), "stream": v["HLS"]} for v in says.get("CMSVideos") or [] if (v.get("HLS") or "").startswith("https://")]
    seen, once = set(), []
    for v in films:                                 # the same trailer is often there twice, as a small and as a large one
        if norm_title(v["title"]) not in seen:
            seen.add(norm_title(v["title"]))
            once.append(v)
    rate = next((u for m in p.get("MarketProperties") or [] for u in m.get("UsageData") or [] if u.get("AggregateTimeSpan") == "AllTime"), {})
    return {"poster": _pic(by.get("Poster"), 600, 900), "bd": _pic(by.get("SuperHeroArt") or by.get("TitledHeroArt") or (shots or [None])[0], 1920, 1080),
            "shots": [{"s": _pic(u, 480, 270), "l": _pic(u, 1920, 1080), "w": 1920, "h": 1080} for u in shots[:24] if _pic(u, 1, 1)], "videos": once[:12], "text": (says.get("ProductDescription") or "").strip(), "line": (says.get("ShortDescription") or "").strip(),
            "score": {"label": "Xbox players", "value": f"{rate['AverageRating']:.1f}", "sub": f"of 5, {rate['RatingCount']:,} ratings"} if (rate.get("RatingCount") or 0) >= 50 else None}


def picture(name):
    """Only the wide picture and the cover, for a game in the library that has none."""
    pid = xbox_find(name)
    got = xbox(pid) if pid else {}
    return {k: got[k] for k in ("bd", "poster") if got.get(k)}


# ------------------------------------------------------------------ Wikipedia

def article(pid):
    d = _ask(WIKI, action="query", prop="description|pageimages|pageprops|extracts", ppprop="wikibase_item", piprop="thumbnail", pithumbsize=600, pilicense="any", explaintext=1, exsectionformat="wiki", pageids=int(pid))
    return next(iter(((d.get("query") or {}).get("pages") or {}).values()), None)


def parts(text):
    """What stands before the first heading, and how it plays."""
    cut = re.split(r"^(==+) (.+?) \1\s*$", text or "", flags=re.M)
    plays, on = [], False
    for n in range(1, len(cut), 3):
        deep, head, body = len(cut[n]), cut[n + 1], cut[n + 2].strip()
        if deep == 2:
            on = bool(re.match(r"gameplay", head, re.I))
        if on and body and not SPOILS.search(head):
            plays.append(body)
    return re.sub(r"\n+", "\n\n", cut[0].strip()), re.sub(r"\n+", "\n\n", "\n\n".join(plays))


def calm(text, most):
    """Whole paragraphs, as far as they fit: a text never stops in the middle of a sentence."""
    out = ""
    for p in text.split("\n\n"):
        if out and len(out) + len(p) > most:
            break
        out += ("\n\n" if out else "") + p
    return W._short(out, most) if len(out) > most * 1.4 else out


def _photos(title):
    """Pictures in the article itself, for a game no shop has any of."""
    d = _ask(WIKI, action="query", generator="images", gimlimit=40, titles=title, prop="imageinfo", iiprop="url|size|mime", iiurlwidth=480)
    out = []
    for p in ((d.get("query") or {}).get("pages") or {}).values():
        i = (p.get("imageinfo") or [{}])[0]
        if i.get("mime") in ("image/jpeg", "image/png", "image/webp") and 1.2 < (i.get("width") or 0) / max(1, i.get("height") or 1) < 2.6 and i["width"] >= 380 and not re.search(r"logo|icon|cover|box ?art|symbol|map of", p["title"], re.I):
            out.append({"s": (i.get("thumburl") or i["url"]).split("?")[0], "l": i["url"].split("?")[0], "w": i["width"], "h": i["height"]})
    return out[:8]


def _like(card):
    """What is most like it among the games that were gathered for the suggestions."""
    want = set(card["genres"]) - {"Multiplayer", "Co-op"}
    pool = ((load_json(W.pool_path("game"), {}) or {}).get("cards") or {}).values()
    rows = [(len(want & set((g.get("genres") or [])[:5])), min(1, (g.get("votes") or 0) / 20000) * (g.get("score") or 0), g) for g in pool if norm_title(g["title"]) != norm_title(card["title"])]
    return [g for n, _, g in sorted(rows, key=lambda x: (-x[0], -x[1])) if n >= min(2, len(want)) and n][:14]


def better(card, d, qid):
    """IGDB writes about games for a living, so its page is the page. Wikidata adds what it lacks: Metacritic, OpenCritic, prizes, who plays whom."""
    try:
        cl = claims(qid) if qid else {}
        said = names([i for q in ("P166", "P674") for i in _of(cl, q)] + [_side(c, "P175") for c in _good(cl, "P674")])
    except (RuntimeError, ValueError, KeyError, TypeError):
        cl, said = {}, {}
    grades = scores(cl)
    d["scores"] = grades + [s for s in d["scores"] if s["label"] != "Critics" or not grades]
    d["facts"] += [("Sold", _sold(cl)), ("Won", _awards(cl, said))]
    d.update(cast=_faces(cl, said), cast_title="Characters")
    for x in d["related"]:
        if x["key"] == d["card"]["key"]:
            x["key"] = card["key"]                  # "This one", in the row of the series
    d["card"] = {**d["card"], "key": card["key"], "ids": {**d["card"]["ids"], **card["ids"]}, "poster": d["card"]["poster"] or card["poster"], "overview": d["card"]["overview"] or card["overview"]}
    return d


def page(pid):
    p = article(pid)
    card = p and catalog.wiki_card(p)
    if not card:
        raise ValueError("Wikipedia has no page for this title")
    qid = card["ids"].get("wikidata")
    known = igdb.find(name=card["title"], year=card.get("year"))
    if known:
        return better(card, igdb.page(known), qid)
    lead_play = parts(p.get("extract"))
    lead, plays = lead_play

    away = []

    def quiet(fn, *a, empty=None):
        try:
            return fn(*a)
        except (RuntimeError, ValueError, KeyError, TypeError, IndexError):         # one of the three being away leaves the rest of the page
            away.append(fn.__name__)
            return empty
    cl = quiet(claims, qid, empty={}) if qid else {}
    refs = [i for q in ("P136", "P400", "P404", "P408", "P840", "P179", "P166", "P674", *(b for _, b in MAKERS)) for i in _of(cl, q)] + [_side(c, "P175") for c in _good(cl, "P674")]
    own_series = next(iter(_of(cl, "P179")), None)

    def shop():
        for n in _of(cl, "P5885")[:3]:
            got = quiet(xbox, n, empty={})
            if got.get("shots") or got.get("videos"):
                return got
        n = quiet(xbox_find, card["title"])
        return quiet(xbox, n, empty={}) if n else {}
    with ThreadPoolExecutor(4) as pool:
        said, store, line = pool.submit(quiet, names, refs), pool.submit(shop), pool.submit(quiet, series, own_series, qid) if own_series else None
        said, store, line = said.result() or {}, store.result() or {}, (line.result() if line else None) or []
    from facts import from_article
    known, (rows, day) = from_article(p, "game"), facts(cl, said)
    by = next((b for a, b in rows if a == "Made by"), None)
    card.update(genres=W.canon([*(known.get("genres") or []), *(w for i in _of(cl, "P136") for w in ((said.get(i) or ("",))[0] or "").replace(" video game", "").replace(" game", "").replace("-", " ").split(" and ")), *(g for w, g in PLAYS if re.search(rf"\b{w}", f"{lead} {plays[:700]}".lower().replace("-", " ")))]) or card["genres"],
                creator=by or known.get("creator") or card["creator"], poster=store.get("poster") or card["poster"], bd=store.get("bd"), date=day or card.get("date"), overview=calm(lead, 1500) or card["overview"])
    ids = {CL: str(v) for q, CL in catalog.CLAIMS.items() if (v := next(iter(_of(cl, q)), None))}
    card["ids"] = {**ids, **card["ids"]}
    videos = store.get("videos") or []
    have = {norm_title(v["title"]) for v in videos}
    videos = videos + [v for v in tubes(cl) if norm_title(v["title"]) not in have]
    shots = store.get("shots") or quiet(_photos, p["title"], empty=[])
    grades = scores(cl) + ([store["score"]] if store.get("score") else [])
    if not rows:
        rows = [("About", (lambda s: s[:1].upper() + s[1:])(p.get("description") or "")), ("Made by", card.get("creator"))]
    platforms = next((b for a, b in rows if a == "Plays on"), "")
    return {"part": bool(away), "card": card, "facts": rows, "scores": grades, "bits": [", ".join(platforms.split(", ")[:3])] if platforms else [], "videos": videos[:12], "shots": shots, "cast": _faces(cl, said), "cast_title": "Characters",
            "tagline": store.get("line") if 12 < len(store.get("line") or "") < 120 and "edition" not in store["line"].lower() else None, "story": calm(plays, 1800) or None, "story_title": "How it plays",
            "related": line, "related_title": "The whole series", "similar": _like(card), "similar_title": "More like this"}
