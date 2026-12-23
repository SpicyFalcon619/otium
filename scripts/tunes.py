"""What kind of music an artist makes.

Spotify's lists say nothing about genres, and a single song has none anywhere. An artist does: Deezer sorts every album into one of its
shelves, so the shelves most albums of an artist stand on are the kinds of music that artist makes. Apple is asked for the few Deezer
does not have. Kept in data/cache/artists.json. Only names of artists are sent out, nothing about who is asking.
"""
from __future__ import annotations

import re
import threading
import time
import urllib.parse
from collections import Counter

import world as W
from core import DATA, load_json, load_side, norm_title, save_json

FILE = DATA / "cache" / "artists.json"
KEEP = 120 * 86400              # an artist nobody lists is asked about again after this
ROUND = 240                     # artists in one go, a minute or so of quiet asking
APPLE = 12                      # it takes about twenty questions a minute, from everything here together
LOCK = threading.Lock()
# Deezer's shelves in the words of this app. The ones that name a place come second to the kind of music, but they always count.
SHELF = {132: "Pop", 116: "Hip-hop", 152: "Rock", 113: "Dance", 165: "R&B", 85: "Alternative", 106: "Electronic", 466: "Folk", 144: "Reggae", 129: "Jazz", 98: "Classical", 173: "Soundtracks", 464: "Metal", 169: "Soul and funk", 153: "Blues", 95: "For children"}
PLACE = {2: "African", 16: "Asian", 75: "Brazilian", 81: "Indian", 197: "Latin"}
APPLES = {"hip hop": "Hip-hop", "rap": "Hip-hop", "metal": "Metal", "alternative": "Alternative", "indie": "Alternative", "rock": "Rock", "punk": "Rock", "k pop": "Asian", "j pop": "Asian", "anime": "Soundtracks", "soundtrack": "Soundtracks", "bollywood": "Indian", "indian": "Indian", "latin": "Latin", "latino": "Latin",
          "dance": "Dance", "electronic": "Electronic", "r b": "R&B", "soul": "Soul and funk", "funk": "Soul and funk", "folk": "Folk", "singer songwriter": "Folk", "country": "Folk", "jazz": "Jazz", "classical": "Classical", "blues": "Blues", "reggae": "Reggae", "afrobeats": "African", "pop": "Pop"}


def first(by):
    """The artist a song is filed under: the first name on it."""
    return re.split(r",|;| feat\.? | & ", by or "")[0].strip()


def _read():
    d = load_side(FILE, {})
    return d if isinstance(d, dict) else {}


def shelves():
    """{artist: kinds}, read once for a whole list of songs."""
    return {k: v.get("g") or [] for k, v in _read().items() if isinstance(v, dict)}


def of(x, known):
    """The kinds of one song. A card from a genre's own chart brings its genre along."""
    return known.get(norm_title(first(x.get("creator")))) or []


def _deezer(name):
    """The two shelves most of an artist's albums stand on, or None when Deezer does not know that artist."""
    want = norm_title(name)
    hit = next((a for a in W.dz("search/artist?" + urllib.parse.urlencode({"q": name, "limit": 5})).get("data") or [] if norm_title(a.get("name")) == want), None)
    many = Counter(a.get("genre_id") for a in W.dz(f"artist/{hit['id']}/albums?limit=50").get("data") or []) if hit else Counter()
    kinds = [(SHELF[g], n) for g, n in many.most_common() if g in SHELF]
    total = sum(n for _, n in kinds)
    out = [k for n_, (k, n) in enumerate(kinds) if n_ == 0 or n * 4 >= total][:2] + [PLACE[g] for g, n in many.most_common() if g in PLACE and n >= max(2, total * (0 if g == 81 else 0.25))][:1]        # a stray album or two says little about where somebody is from, except in India, where most stand under film music
    return out or None


def _apple(name):
    rows = (W._get("https://itunes.apple.com/search?" + urllib.parse.urlencode({"term": name, "entity": "musicArtist", "limit": 3}), timeout=15) or {}).get("results") or []
    said = next((r.get("primaryGenreName") for r in rows if norm_title(r.get("artistName")) == norm_title(name)), None)
    words = f" {norm_title(said or '')} "
    return next(([v] for k, v in APPLES.items() if f" {k} " in words), None)


def waiting(lib, known=None, now=None):
    """Artists nobody has been asked about yet, the ones with the most songs first. Then those of the songs that are suggested."""
    known, now = _read() if known is None else known, now or time.time()
    many = Counter(first(i.get("creator")) for i in lib["items"] if i["medium"] == "music" and not i.get("hidden"))
    pool = ((load_json(W.pool_path("music"), {}) or {}).get("cards") or {}).values()
    many.update(dict.fromkeys((a for a in (first(c.get("creator")) for c in pool) if a not in many), 0))
    return [a for a, _ in many.most_common() if norm_title(a) and ((was := known.get(norm_title(a))) is None or not was.get("g") and now - was.get("at", 0) > KEEP)]


def fill(lib, say=print, most=ROUND):
    """Ask about the next artists. Returns how many were found."""
    todo = waiting(lib)[:most]
    if not todo:
        return 0
    say(f"  songs: looking up what {len(todo)} artists play")
    got, left = {}, APPLE

    def ask(name):
        try:
            return name, _deezer(name), True
        except (RuntimeError, ValueError, KeyError, TypeError):
            return name, None, False
    for name, kinds, heard in W._pmap(ask, todo, 4):
        if not kinds and heard and left:
            left -= 1
            try:
                kinds = _apple(name)
            except (RuntimeError, ValueError, KeyError, TypeError):
                heard = False
        elif not kinds and heard:
            heard = False                       # Apple's turn comes in the next round
        if heard:                               # one that could not be asked is not marked as unknown
            got[norm_title(name)] = {"g": kinds or [], "at": round(time.time())}
    with LOCK:
        save_json(FILE, {**_read(), **got})
    found = sum(1 for v in got.values() if v["g"])
    say(f"  songs: {found} artists sorted")
    return found
