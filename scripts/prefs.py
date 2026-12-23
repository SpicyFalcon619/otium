"""Who you are here and how you like the app: name, picture, banner, colours, sections, rows. Kept in config.json under `profile` and `look`.

Every choice has a usual value. What is missing, unknown or edited by hand into nonsense falls back to it, so no setting can keep the app from opening.
"""
from __future__ import annotations

import re

from core import DATA, load_config

PICTURES = DATA / "me"                          # your picture and banner, already cut to size by the app
SECTIONS = ["movie", "tv", "anime", "manga", "game", "book", "music"]       # the same as world.KINDS, checked by a test
TABS = ["movie", "tv", "anime", "game", "manga", "book", "music"]           # the usual order of the tabs

# The rows of Home: key, what Settings calls it, the section it belongs to ("" is all of them).
HOME = [("going", "Carry on", ""), ("seven", "Today's seven", ""), ("tv-top", "Top ten series", "tv"), ("soon", "Coming up", ""), ("movie-top", "Top ten films", "movie"),
        ("movie", "Films for you", "movie"), ("tv", "Series for you", "tv"), ("plan", "On your plan", ""), ("game", "Games for you", "game"), ("free", "Free to keep", "game"),
        ("anime", "Anime for you", "anime"), ("music", "Songs for you", "music"), ("next", "Never went on with", ""), ("book", "Books for you", "book"), ("manga", "Manga for you", "manga"),
        ("sale", "On sale", "game"), ("done", "Lately finished", "")]
ROWS = [k for k, _, _ in HOME]

ONE_OF = {"theme": ("dark", "light", "windows"), "page": ("picture", "dark"), "covers": ("medium", "small", "large"), "motion": ("windows", "on", "off"), "links": ("app", "web")}      # the first is the usual one
SWITCH = {"turn": True, "spoilers": False, "fun": True}
ACCENT = "#FFB454"


def _order(given, known):
    """The given order, with whatever is new since then at the place it usually has."""
    out = list(dict.fromkeys(k for k in given or [] if k in known))
    for at, k in enumerate(known):
        if k not in out:
            before = next((b for b in reversed(known[:at]) if b in out), None)
            out.insert(out.index(before) + 1 if before else 0, k)
    return out


def _accent(v):
    return v if v == "picture" or isinstance(v, str) and re.fullmatch(r"#[0-9A-Fa-f]{6}", v) else ACCENT


def look(cfg=None):
    """Every choice, valid and complete."""
    d = (load_config() if cfg is None else cfg).get("look")
    d = d if isinstance(d, dict) else {}
    out = {k: d[k] if d.get(k) in v else v[0] for k, v in ONE_OF.items()}
    out |= {k: d[k] if isinstance(d.get(k), bool) else v for k, v in SWITCH.items()}
    out["accent"] = _accent(d.get("accent"))
    out["start"] = d["start"] if d.get("start") in ("home", "fun", *SECTIONS) else "home"
    out["rows"] = _order(d.get("rows") if isinstance(d.get("rows"), list) else [], ROWS)
    out["off"] = [k for k in d.get("off") or [] if k in ROWS] if isinstance(d.get("off"), list) else []
    return out


def set_look(b):
    """The change to make to config.json. Only known choices with allowed values are taken."""
    def put(cfg):
        d = cfg.setdefault("look", {})
        for k, v in ONE_OF.items():
            if b.get(k) in v:
                d[k] = b[k]
        for k in SWITCH:
            if isinstance(b.get(k), bool):
                d[k] = b[k]
        if b.get("accent") is not None and _accent(b["accent"]) == b["accent"]:
            d["accent"] = b["accent"]
        if b.get("start") in ("home", "fun", *SECTIONS):
            d["start"] = b["start"]
        for k in ("rows", "off"):
            if isinstance(b.get(k), list):
                d[k] = [x for x in dict.fromkeys(b[k]) if x in ROWS]
    return put


# ------------------------------------------------------------------ what you want to be told about

# key, name, what it is, the sections it belongs to (none: all of them)
TELL = [("free", "Games given away", "When Epic Games or Steam gives a game away to keep, and again on its last day.", ("game",)),
        ("deals", "Sales on your wishlist", "When a game you want gets cheaper on Steam.", ("game",)),
        ("episodes", "New episodes", "On the day the next episode of something you follow comes out.", ("tv", "anime")),
        ("releases", "Release days", "Films and games on your list: the day they come out, and when they are given a date or a new one.", ("movie", "game")),
        ("home", "Ready to watch at home", "When a film or series on your plan comes to a streaming service where you live, or can be rented or bought.", ("movie", "tv")),
        ("sequels", "More of what you liked", "When something you rated 7 or higher gets a new season, or a next film.", ("movie", "tv", "anime")),
        ("music", "New albums", "From the artists you listen to most.", ("music",)),
        ("marks", "Milestones", "Your 100th film, 50 finished games, and your year in its last days.", ())]
CUTS = (25, 50, 75)


def tell(cfg=None):
    """Nothing is told until you switch it on. `closed`: also while the app is not open. `night`: between `late` and `early` it waits."""
    d = (load_config() if cfg is None else cfg).get("tell")
    d = d if isinstance(d, dict) else {}
    out = {k: d[k] if isinstance(d.get(k), bool) else usual for k, usual in (("on", False), ("closed", False), ("night", True), *((k, True) for k, *_ in TELL))}
    hour = {k: d[k] if isinstance(d.get(k), int) and not isinstance(d[k], bool) and 0 <= d[k] < 24 else usual for k, usual in (("late", 22), ("early", 8))}
    return {**out, **hour, "cut": d["cut"] if d.get("cut") in CUTS else 50}


def set_tell(b):
    def put(cfg):
        d, now = cfg.setdefault("tell", {}), tell({})
        for k, usual in now.items():
            v = b.get(k)
            if isinstance(usual, bool) and isinstance(v, bool) or k == "cut" and v in CUTS or k in ("late", "early") and isinstance(v, int) and not isinstance(v, bool) and 0 <= v < 24:
                d[k] = v
    return put


# ------------------------------------------------------------------ who you are

def _file(name, what):
    """One of the pictures the app has put into its own folder, by name. Nothing else is ever shown or removed."""
    return name if isinstance(name, str) and re.fullmatch(what + r"-\d{6,20}\.(jpg|png)", name) and (PICTURES / name).is_file() else ""


def kinds(cfg=None):
    who = (load_config() if cfg is None else cfg).get("profile") or {}
    got = [k for k in who.get("kinds") or [] if k in SECTIONS]
    return got if who.get("ordered") and got else [k for k in TABS if k in (got or SECTIONS)]      # before 3.2 the order was not a choice, only which


def who(cfg=None):
    d = (load_config() if cfg is None else cfg).get("profile") or {}
    return {"name": d.get("name") or "", "bio": d.get("bio") or "", "pic": _file(d.get("pic"), "face"), "banner": "off" if d.get("banner") == "off" else _file(d.get("banner"), "banner") or "auto"}


def set_who(b):
    def put(cfg):
        d = cfg.setdefault("profile", {})
        if "name" in b:
            d["name"] = " ".join(str(b["name"] or "").split())[:40]
        if "bio" in b:
            d["bio"] = " ".join(str(b["bio"] or "").split())[:120]
        if b.get("kinds"):
            d["kinds"], d["ordered"] = [k for k in dict.fromkeys(b["kinds"]) if k in SECTIONS] or list(TABS), True
        if b.get("welcomed"):
            d["welcomed"] = True
        if "pic" in b:
            d["pic"] = _file(b["pic"], "face")
        if "banner" in b:
            d["banner"] = "off" if b["banner"] == "off" else _file(b["banner"], "banner")
    return put


def tidy():
    """Pictures you replaced are not kept. Only names this app gives are touched."""
    now = who()
    for p in PICTURES.glob("*") if PICTURES.is_dir() else []:
        if re.fullmatch(r"(face|banner)-\d{6,20}\.(jpg|png)", p.name) and p.name not in (now["pic"], now["banner"]):
            p.unlink(missing_ok=True)
