"""Games out of IGDB, the catalogue games are written about in: what it is, pictures, trailers, scores, the series, and how long it takes.

IGDB wants a secret from whoever asks, so it is asked through the small service in `service/`, which keeps that secret and remembers the
answers. Only a name or a number of the game is sent. AT is empty until the service is online; then everything here says "not there",
and pages are made as before (`gamebook.py`, Steam).
"""
from __future__ import annotations

import os
import urllib.parse
from datetime import datetime, timezone

import world as W
from core import norm_title

AT = os.environ.get("OTIUM_GAMES") or ""
GENRE = {"Role-playing (RPG)": "RPG", "Hack and slash/Beat 'em up": "Action", "Real Time Strategy (RTS)": "Strategy", "Turn-based strategy (TBS)": "Strategy", "Point-and-click": "Adventure", "Platform": "Platformer", "Sport": "Sports",
         "Card & Board Game": "Card Game", "Science fiction": "Sci-Fi", "Open world": "Open World", "Survival": "Survival"}
SHORT = {"Series X|S": "Xbox Series X|S", "XONE": "Xbox One", "X360": "Xbox 360", "XBOX": "Xbox", "PC": "Windows"}


def pic(image, size):
    return f"https://images.igdb.com/igdb/image/upload/t_{size}/{image}.jpg" if image else None


def _ask(what, patience=20, **q):
    if not AT:
        raise RuntimeError("IGDB is not connected")
    return W._get(f"{AT}/api/games/{what}?" + urllib.parse.urlencode(q), timeout=patience, retries=0)


def _date(stamp):
    return datetime.fromtimestamp(stamp, timezone.utc).date().isoformat() if stamp else None


def card(g):
    return {"key": f"igdb-{g['id']}", "medium": "game", "title": g["name"], "year": g.get("year"), "date": _date(g.get("date")), "creator": None, "poster": pic(g.get("cover"), "cover_big_2x"), "bd": None, "overview": None,
            "score": round(g["score"] / 10, 1) if g.get("score") and (g.get("votes") or 0) >= 5 else None, "votes": g.get("votes") or 0, "fame": (g.get("votes") or 0) + (g.get("hypes") or 0), "genres": W.canon([GENRE.get(x, x) for x in g.get("genres") or []]), "lang": None,
            "url": g.get("url") or "", "source": "IGDB", "ids": {"igdb": str(g["id"])}, "tags": [], "because": []}


def search(q):
    return [card(g) for g in _ask("search", q=norm_title(q) or q)["games"]] if AT else []          # the same words from everybody are one question


def find(patience=20, **q):
    """One game by number, by its number on Steam, or by name and year. None when IGDB does not have it or cannot be asked."""
    try:
        return _ask("one", patience, **{k: v for k, v in q.items() if v})
    except (RuntimeError, ValueError):
        return None


def _hours(seconds):
    h = seconds / 3600
    return f"{round(h):,} hours" if h >= 1.75 else "1 hour" if h >= 0.75 else f"{round(seconds / 60)} minutes"


def lasts(g):
    """How long it takes, as people who finished it say. One or two of them are no measure."""
    t = g.get("time") or {}
    if (t.get("count") or 0) < 3:
        return []
    story, all_ = t.get("normal") or t.get("story") or 0, t.get("full") or 0
    return [(a, _hours(s)) for a, s in (("Takes about", story), ("With everything", all_ if all_ > story * 1.1 else 0)) if s]


def scores(g):
    out = []
    for who, name in (("critics", "Critics"), ("players", "Players")):
        s = g.get(who) or {}
        if s.get("score") and (s.get("count") or 0) >= (3 if who == "critics" else 10):
            out.append({"label": name, "value": str(round(s["score"])), "sub": f"{s['count']:,} on IGDB", "url": g.get("url")})
    return out


def page(g):
    """The page of a game, all from IGDB."""
    c, names = card(g), [SHORT.get(p, p) for p in g.get("platforms") or []]
    art = max((a for a in g.get("art") or [] if (a.get("w") or 0) > (a.get("h") or 0) * 1.3), key=lambda a: a["w"], default=None) or next(iter(g.get("shots") or []), None)
    c.update(genres=W.canon([GENRE.get(x, x) for x in [*(g.get("genres") or []), *(g.get("themes") or [])]]), creator=", ".join((g.get("made") or [])[:2]) or None, overview=(g.get("summary") or "").strip() or None, bd=pic(art and art["id"], "1080p"))
    if g.get("steam"):
        c["ids"]["steam"] = g["steam"]
    day = g.get("date") and datetime.fromtimestamp(g["date"], timezone.utc)
    return {"card": c, "scores": scores(g), "bits": [", ".join(names[:3])] if names else [],
            "facts": [("Made by", ", ".join((g.get("made") or [])[:3])), ("Published by", ", ".join((g.get("published") or [])[:3])), ("Released", day and f"{day.day} {day:%B %Y}"), *lasts(g), ("Plays on", ", ".join(names[:10])),
                      ("Players", ", ".join((g.get("modes") or [])[:4])), ("Seen from", ", ".join((g.get("views") or [])[:3])), ("Engine", ", ".join((g.get("engines") or [])[:1]))],
            "videos": [{"title": v["name"], "sub": "Trailer" if "trailer" in v["name"].lower() else "Video", "img": f"https://i.ytimg.com/vi/{v['id']}/mqdefault.jpg", "tube": v["id"]} for v in g.get("videos") or []],
            "shots": [{"s": pic(p["id"], "screenshot_med"), "l": pic(p["id"], "1080p"), "w": p.get("w") or 1920, "h": p.get("h") or 1080} for p in [*(g.get("shots") or []), *(g.get("art") or [])]][:24], "themes": g.get("themes") or [],
            "related": [card(x) for x in g.get("series") or []], "related_title": "The whole series", "similar": [card(x) for x in g.get("similar") or []], "similar_title": "More like this"}
