"""The page of a film, for somebody without a TMDB key: who made it, who plays in it, how long it is, what it won.

Wikidata has the facts and Wikipedia the first lines and the faces. No key, and only the film's number is sent. A series gets the same when
TVmaze does not know it. With a TMDB key none of this is asked: TMDB's own page has more.
"""
from __future__ import annotations

import re

import catalog
import world as W
from core import load_json, norm_title
from gamebook import DATA, WIKI, _ask, _awards, _day, _good, _of, _side, _val, calm, claims, names, tubes

READ: dict = {}                  # an article that was just found by its number, so that it is not asked for a second time
CRITICS = {"Q105584": "Rotten Tomatoes", "Q150248": "Metacritic"}
CREW = (("P57", "Directed it"), ("P170", "Created it"), ("P58", "Wrote it"), ("P86", "Composed the music"), ("P344", "Held the camera"))


def article(**what):
    """The first lines only: how it ends is nobody's business here."""
    d = _ask(WIKI, action="query", prop="description|pageimages|pageprops|extracts", ppprop="wikibase_item", piprop="thumbnail", pithumbsize=500, pilicense="any", exintro=1, explaintext=1, redirects=1, **what)
    return next((p for p in ((d.get("query") or {}).get("pages") or {}).values() if p.get("pageid")), None)


def by_number(ids, kind):
    """The number of the article about something that is known by its number on IMDb or TMDB, or None."""
    asks = [("P345", ids.get("imdb")), ("P4947" if kind == "movie" else "P4983", ids.get("tmdb"))]
    for p, v in asks:
        if not v or not re.fullmatch(r"(?:tt)?\d+", str(v)):
            continue
        d = _ask(DATA, action="query", list="search", srsearch=f"haswbstatement:{p}={v}", srlimit=1)
        qid = next((x["title"] for x in (d.get("query") or {}).get("search") or []), None)
        page = qid and names([qid]).get(qid, (None, None))[1]
        if page:
            p = article(titles=page)
            if p:
                READ.clear()
                READ[str(p["pageid"])] = p
                return p["pageid"]
    return None


def _amount(cl, p):
    n = max((float(v) for v in _of(cl, p) if re.fullmatch(r"[+-]?[\d.]+", str(v or ""))), default=0)
    return int(n)


def _dollars(cl, p):
    """Only sums in US dollars: others would need a rate of that year."""
    for c in _good(cl, p):
        v = c["mainsnak"]["datavalue"]["value"]
        if isinstance(v, dict) and (v.get("unit") or "").endswith("/Q4917"):
            return int(float(v["amount"]))
    return 0


def scores(cl):
    best = {}
    for c in _good(cl, "P444"):
        who, says = CRITICS.get(_side(c, "P447")), str(_val(c["mainsnak"]) or "").strip()
        ok = re.fullmatch(r"\d{1,3}%", says) if who == "Rotten Tomatoes" else re.fullmatch(r"(\d{1,3})/100", says)
        when = _side(c, "P585") or ""
        if who and ok and when >= best.get(who, ("",))[0]:
            best[who] = (when, says.split("/")[0])
    return [{"label": who, "value": best[who][1], "sub": "critics"} for who in CRITICS.values() if who in best]


def _faces(titles):
    """Small portraits from the articles about them, fifty at a time."""
    out = {}
    for n in range(0, len(titles), 50):
        d = _ask(WIKI, action="query", prop="pageimages", piprop="thumbnail", pithumbsize=250, pilimit=50, titles="|".join(titles[n:n + 50]))
        for p in ((d.get("query") or {}).get("pages") or {}).values():
            if (p.get("thumbnail") or {}).get("source"):
                out[p["title"]] = p["thumbnail"]["source"].split("?")[0]
    return out


def _like(card):
    """What is most like it among the titles that were gathered for the suggestions."""
    want = set(card.get("genres") or [])
    pool = ((load_json(W.pool_path(card["medium"]), {}) or {}).get("cards") or {}).values()
    rows = [(len(want & set((c.get("genres") or [])[:4])), (c.get("score") or 0) * min(1, (c.get("votes") or 0) / 800), c) for c in pool if norm_title(c["title"]) != norm_title(card["title"])]
    return [c for n, _, c in sorted(rows, key=lambda x: (-x[0], -x[1])) if n and n >= min(2, len(want))][:16]


def page(pid, kind=None):
    p = READ.pop(str(pid), None) or article(pageids=int(pid))
    card = p and catalog.wiki_card(p, kind)
    if not card or card["medium"] not in ("movie", "tv"):
        raise ValueError("there is no page for this title")
    away = []

    def quiet(fn, *a, empty=None):
        try:
            return fn(*a)
        except (RuntimeError, ValueError, KeyError, TypeError, IndexError):         # one of them being away leaves the rest of the page
            away.append(1)
            return empty
    qid, tv = card["ids"].get("wikidata"), card["medium"] == "tv"
    cl = quiet(claims, qid, empty={}) if qid else {}
    plays = [*_good(cl, "P161"), *_good(cl, "P725")][:24]                      # on the screen, and for a cartoon the voices
    refs = [i for q in ("P136", "P364", "P495", "P144", "P166", "P449", *(q for q, _ in CREW)) for i in _of(cl, q)] + [x for c in plays for x in (_val(c["mainsnak"]), _side(c, "P453"))]
    said = quiet(names, refs, empty={}) or {}
    name = lambda i: (said.get(i) or (None,))[0]                                                                      # noqa: E731
    those = lambda q, n=3: ", ".join(list(dict.fromkeys(filter(None, map(name, _of(cl, q)))))[:n])                    # noqa: E731
    made: dict = {}
    for q, what in CREW:
        for i in _of(cl, q)[:3]:
            if name(i) and (tv or q != "P170"):
                made.setdefault(i, []).append(what)
    crew = [i for c in plays for i in [_val(c["mainsnak"])]] + list(made)
    faces = quiet(_faces, list(dict.fromkeys(t for i in crew if (t := (said.get(i) or (None, None))[1]))), empty={}) or {}
    face = lambda i, role: {"name": name(i), "as": role, "img": faces.get((said.get(i) or (None, None))[1])}         # noqa: E731
    join = lambda w: " and ".join([w[0], *(x[0].lower() + x[1:] for x in w[1:])]).replace(" it and ", " and ")       # noqa: E731
    from facts import from_article
    known, lead = from_article(p, card["medium"]), re.sub(r"\n+", "\n\n", re.sub(r"\s*\([\s;,][^()]*\)", "", p.get("extract") or "").strip())
    days = sorted(t for t in _of(cl, "P580" if tv else "P577") if t)
    first = next((d for d in days if _day(d)[0]), days[0] if days else None)
    day, says = _day(first) if first else (None, None)
    mins, seasons, eps = _amount(cl, "P2047"), _amount(cl, "P2437"), _amount(cl, "P1113")
    long = (f"{mins // 60} h {mins % 60} min" if mins >= 60 and not tv else f"{mins} min" + (" an episode" if tv else "")) if 0 < mins < 900 else None
    genres = W.canon([*(known.get("genres") or []), *(w for i in _of(cl, "P136") for w in [re.sub(r"\s*(?:television series|film|series|fiction)$", "", name(i) or "")] if w)])
    by = those("P57", 3) or those("P170", 3)
    card.update(genres=genres or card["genres"], creator=by or card.get("creator"), date=day or card.get("date"), overview=calm(lead, 1200) or card["overview"], year=int(says[-4:]) if says else card["year"], mins=mins if not tv else None)
    card["ids"] = {**{n: str(v) for q, n in (("P345", "imdb"), ("P4983" if tv else "P4947", "tmdb")) if (v := next(iter(_of(cl, q)), None))}, **card["ids"]}
    cost, earned = _dollars(cl, "P2130"), _dollars(cl, "P2142")
    from lookup import _money
    videos = tubes(cl)
    return {"part": bool(away), "card": card, "bits": [long, f"{seasons} season{'s' if seasons != 1 else ''}" if seasons else None], "scores": scores(cl), "videos": videos[:6],
            "cast": [face(i, name(_side(c, "P453")) or _side(c, "P4633")) for c in plays if name(i := _val(c["mainsnak"]))], "makers": [face(i, join(w)) for i, w in list(made.items())[:10]],
            "facts": [("Created by" if tv and not those("P57") else "Directed by", by), ("Shown on", those("P449", 2)), ("Length", long), ("Seasons", (f"{seasons}" + (f", {eps} episodes" if eps else "")) if seasons else None), ("First shown" if tv else "Released", says),
                      ("Language", those("P364")), ("Made in", those("P495")), ("Based on", those("P144", 1)), ("Cost", _money(cost) if cost > 9999 else None), ("Earned", _money(earned) if earned > 9999 else None), ("Won", _awards(cl, said))],
            "similar": _like(card)}
