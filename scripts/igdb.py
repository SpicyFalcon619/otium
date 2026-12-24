"""Games out of IGDB, the catalogue games are written about in: what it is, pictures, trailers, scores, the series, and how long it takes.

IGDB wants a secret from whoever asks, so it is asked through the small service in `service/`, which keeps that secret and remembers the
answers. Only a name or a number of the game is sent. With AT empty (OTIUM_GAMES=), or when the service is away, everything here says
"not there", and pages are made without it (`gamebook.py`, Steam).
"""
from __future__ import annotations

import os
import re
import threading
import time
import urllib.parse
from datetime import datetime, timezone

import world as W
from core import norm_title

AT = os.environ.get("OTIUM_GAMES", "https://otium-library.vercel.app").rstrip("/")
GENRE = {"Role-playing (RPG)": "RPG", "Hack and slash/Beat 'em up": "Action", "Real Time Strategy (RTS)": "Strategy", "Turn-based strategy (TBS)": "Strategy", "Point-and-click": "Adventure", "Platform": "Platformer", "Sport": "Sports",
         "Card & Board Game": "Card Game", "Science fiction": "Sci-Fi", "Open world": "Open World", "Survival": "Survival"}
SHORT = {"WiiU": "Wii U", "Series X|S": "Xbox Series X|S", "XONE": "Xbox One", "X360": "Xbox 360", "XBOX": "Xbox", "PC": "Windows"}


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


KNOWN: dict = {}             # what was asked in the last hour: covers and facts are about the same titles
TURN = threading.Semaphore(3)       # every copy of Otium shares the four questions a second IGDB allows


def named(it, tries, fine=lambda n, name: True, patience=12):
    """The game a title of the library is: (its card, found as itself and not as the game it is an edition of, an answer came)."""
    if not AT:
        return None, False, True
    app = str((it.get("ids") or {}).get("steam") or (it.get("extra") or {}).get("steam_app") or "")
    asks = [({"id": it["ids"]["igdb"]}, True)] if (it.get("ids") or {}).get("igdb") else [({"steam": app}, True)] if app.isdigit() else []
    asks += [({"name": t, **({"year": it["year"]} if n == 0 and it.get("year") else {})}, n == 0) for n, t in enumerate(tries) if len(t) <= 120 and fine(n, t)]
    for q, own in asks:
        key = tuple(q.items())
        if key not in KNOWN or time.time() - KNOWN[key][0] > 3600:
            try:
                with TURN:
                    KNOWN[key] = (time.time(), page(_ask("one", patience, **q))["card"])
            except (RuntimeError, ValueError) as e:
                if not str(e).startswith(("HTTP 404", "HTTP 400")):
                    return None, False, False
                KNOWN[key] = (time.time(), None)
        if KNOWN[key][1]:
            return KNOWN[key][1], own, True
    return None, False, True


def _firms(names, n):
    return ", ".join(list(dict.fromkeys(re.sub(r"(?<=EPD) Production Group.*", "", x) for x in names or []))[:n])


def _hours(seconds):
    h = seconds / 3600
    return f"{round(h):,} hours" if h >= 1.75 else "1 hour" if h >= 0.75 else f"{round(seconds / 60)} minutes"


def lasts(g):
    """How long it takes, as people who finished it say. One or two of them are no measure, and neither are jokes: everything takes longer
    than the story, nobody needs a thousand hours, and a game played against others has no end."""
    t, modes = g.get("time") or {}, set(g.get("modes") or [])
    quick, story, all_ = (t.get(k) or 0 for k in ("story", "normal", "full"))
    if (t.get("count") or 0) < 3 or modes and "Single player" not in modes and "Co-operative" not in modes or "Battle Royale" in modes:
        return []
    if quick and story and not quick <= story <= quick * 5 or all_ and all_ < max(quick, story) or (story or quick) > 400 * 3600:
        return []
    story = story or quick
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
    wide = [a for a in g.get("art") or [] if (a.get("w") or 0) > (a.get("h") or 0) * 1.3 and not re.search(r"logo|cover|icon", re.sub("without logo", "", a.get("is") or "", flags=re.I), re.I)]
    # behind the title there is a drawing without its name in it, if IGDB says so, otherwise a scene of the game
    art = next((a for a in wide if "without logo" in (a.get("is") or "").lower()), None) or next(iter([*(g.get("shots") or []), *wide]), None)
    line = sorted([*(g.get("series") or []), g], key=lambda x: x.get("date") or 9e12) if g.get("series") else []
    c.update(genres=W.canon([GENRE.get(x, x) for x in [*(g.get("genres") or []), *(g.get("themes") or [])]]), creator=_firms(g.get("made"), 2) or None, overview=(g.get("summary") or "").strip() or None, bd=pic(art and art["id"], "1080p"))
    if g.get("steam"):
        c["ids"]["steam"] = g["steam"]
    day = g.get("date") and datetime.fromtimestamp(g["date"], timezone.utc)
    return {"card": c, "scores": scores(g), "bits": [", ".join(names[:3])] if names else [],
            "facts": [("Made by", _firms(g.get("made"), 3)), ("Published by", _firms(g.get("published"), 3)), ("Released", day and f"{day.day} {day:%B %Y}"), *lasts(g), ("Plays on", ", ".join(names[:10])),
                      ("Players", ", ".join((g.get("modes") or [])[:4])), ("Seen from", ", ".join((g.get("views") or [])[:3])), ("Engine", ", ".join((g.get("engines") or [])[:1]))],
            "videos": [{"title": v["name"], "sub": "Trailer" if "trailer" in v["name"].lower() else "Video", "img": f"https://i.ytimg.com/vi/{v['id']}/mqdefault.jpg", "tube": v["id"]} for v in g.get("videos") or []],
            "shots": [{"s": pic(p["id"], "screenshot_med"), "l": pic(p["id"], "1080p"), "w": p.get("w") or 1920, "h": p.get("h") or 1080} for p in [*(g.get("shots") or []), *(g.get("art") or [])]][:24], "themes": g.get("themes") or [],
            "related": [{**card(x), "rel": str(x.get("year") or "No date yet")} for x in line], "related_title": "The whole series", "similar": [card(x) for x in g.get("similar") or []], "similar_title": "More like this"}
