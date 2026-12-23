"""Core of the entertainment library: paths, the item shape, merging and overrides.

Every connector writes one file to data/sources/<name>.json:
    {"source": "<name>", "retrieved": "<iso time>", "items": [item, ...], "notes": [...]}

An item (before merging) looks like:
    {
      "medium": "movie" | "tv" | "anime" | "manga" | "game" | "book" | "music",
      "title": str, "year": int | None,
      "status": "planned" | "in_progress" | "completed" | "paused" | "dropped" | "saved" | "unknown",
      "rating": float | None,          # the user's own rating from this source, on a 10-point scale
      "rating_raw": str | None,        # as the source shows it, e.g. "4.5/5"
      "ids": {"imdb": "tt..", "tmdb": "..", "simkl": "..", "mal": "..", "anilist": "..", "steam": "..", "spotify": "..", "letterboxd": ".."},
      "progress": {"done": int, "total": int | None, "unit": "episodes" | "chapters" | "minutes"} | None,
      "genres": [str], "poster": url | None, "url": url | None, "creator": str | None,
      "dates": {"added": iso, "rated": iso, "finished": iso, "last": iso},
      "extra": {...},                  # anything else worth keeping (runtime, public score, playtime ...)
      "confidence": "high" | "medium" | "low",
    }

Nothing here talks to the network. Library = merge(all source files) + overrides.
"""
from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import tempfile
import threading
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent   # the program: code and app files only


def _home() -> Path:
    """Where the user's own files live (settings, library, exports, tokens), kept apart from the program.
    EH_HOME overrides it. A working copy that already holds data (a developer's checkout) keeps using it.
    Otherwise it is the "Otium" folder inside the user's AppData, so reinstalling or updating the program never touches it. Version 2
    was called Entertainment Hub: its folder is moved over once, the first time the new version starts."""
    env = os.environ.get("EH_HOME")
    if env:
        return Path(env)
    if env is not None:                         # set, but empty: a test whose folder went missing must not end up in the real library
        raise SystemExit("EH_HOME is set but empty. Name a folder, or remove the setting.")
    if (ROOT / "config.json").exists() or (ROOT / "data" / "library.json").exists():
        return ROOT
    base = Path(os.environ.get("APPDATA") or Path.home())
    new, old = base / "Otium", base / "Entertainment Hub"
    if (old / "data").exists() and not (new / "data").exists():
        try:
            if new.exists():                    # only an empty folder may be in the way, never one with anything in it
                (new / "app.log").unlink(missing_ok=True)
                new.rmdir()
            old.rename(new)                     # as a whole or not at all
        except OSError:
            return old                          # something still holds it open: use it where it is and try again next time
    return new



STORE = bool(os.environ.get("OTIUM_STORE"))     # the copy from the Microsoft Store: the Store updates it, and Windows gives it a folder of its own


def _bring_library(home: Path, old: Path):
    """The first start of the Store's copy on a PC that already has Otium from the installer: its library is copied, and the old one is left as it is.
    Pictures and suggestions are fetched again. `data` comes last and arrives as a whole, so a start that was cut short begins again."""
    if (home / "data").exists() or not (old / "data").is_dir() or home == old:
        return False
    part = home / "data.part"
    try:
        home.mkdir(parents=True, exist_ok=True)
        shutil.rmtree(part, ignore_errors=True)
        cache = str(old / "data" / "cache")
        shutil.copytree(old / "data", part, ignore=lambda d, names: ["cache"] if os.path.join(d, "cache") == cache else [])
        if (old / "exports").is_dir():
            shutil.copytree(old / "exports", home / "exports", dirs_exist_ok=True)
        if (old / "config.json").is_file():
            shutil.copy2(old / "config.json", home / "config.json")
        part.rename(home / "data")
        return True
    except OSError:
        shutil.rmtree(part, ignore_errors=True)
        return False


HOME = _home()
if STORE and os.environ.get("APPDATA"):
    _bring_library(HOME, Path(os.environ["APPDATA"]) / "Otium")
DATA = HOME / "data"
SOURCES = DATA / "sources"
EXPORTS = HOME / "exports"
LIBRARY = DATA / "library.json"
OVERRIDES = DATA / "overrides.json"
MANUAL = DATA / "sources" / "manual.json"
CONFIG = Path(os.environ.get("EH_CONFIG") or HOME / "config.json")   # EH_CONFIG: lets a test copy read settings without duplicating keys
SYNC_LOG = DATA / "sync-log.json"
VERSION = (ROOT / "VERSION").read_text().strip() if (ROOT / "VERSION").exists() else "dev"

MEDIA = ["movie", "tv", "anime", "manga", "game", "book", "music", "learning"]
STATUSES = ["in_progress", "planned", "completed", "paused", "dropped", "saved", "unknown"]
# Which source wins when two sources disagree on a plain field (title, year, status ...).
# Ratings are never overwritten: every source's rating is kept side by side.
SOURCE_PRIORITY = ["manual", "simkl", "anilist", "mal", "imdb", "letterboxd", "steam", "steam_local", "epic", "riot",
                   "spotify", "duolingo", "history"]
ID_PRIORITY = ["imdb", "mal", "anilist", "steam", "epic", "spotify", "duolingo", "tmdb", "tvdb", "simkl",
               "letterboxd", "isbn", "goodreads", "openlibrary", "apple", "deezer"]


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


TURNS = {}                                              # one lock for each file: reading and replacing it take turns


def _turn(path):
    return TURNS.setdefault(os.path.normcase(os.path.abspath(path)), threading.Lock())


def patient(do, tries=40):
    """Windows says "permission denied" while another program (a sync, a virus scanner) has the file. That lasts a moment, so ask again (about a second in all)."""
    for i in range(tries):
        try:
            return do()
        except PermissionError:
            if i == tries - 1:
                raise
            time.sleep(min(0.002 * (i + 1), 0.03))


def load_json(path: Path, default=None):
    try:
        with _turn(path):
            text = patient(lambda: Path(path).read_text(encoding="utf-8"))
        return json.loads(text)
    except FileNotFoundError:
        return default
    except json.JSONDecodeError as e:
        raise SystemExit(f"{path} is not valid JSON ({e}). Fix or delete it, then run again.")


def load_side(path, default):
    """For files that are only an extra (covers you chose, scores): a damaged one is put aside, never a reason for a page not to open."""
    try:
        return load_json(path, default)
    except SystemExit:
        with contextlib.suppress(OSError):              # another page met it first and has put it aside already
            patient(lambda: path.replace(path.with_name(path.stem + ".damaged" + path.suffix)))
        return default


def save_json(path: Path, obj) -> None:
    """Write atomically, so a crash never leaves a half-written file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    try:
        with _turn(path):
            patient(lambda: os.replace(tmp, path))
    except OSError:
        Path(tmp).unlink(missing_ok=True)
        raise


def load_config() -> dict:
    cfg = load_json(CONFIG, None)
    if cfg is None:
        cfg = load_json(ROOT / "config.example.json", {}) or {}
    return cfg


def clean_title(t: str) -> str:
    return re.sub(r"\s{2,}", " ", re.sub(r"[™®©]", "", t or "")).strip()


def norm_title(t: str) -> str:
    t = unicodedata.normalize("NFKD", clean_title(t)).encode("ascii", "ignore").decode().lower()
    t = t.replace("&", " and ")
    t = re.sub(r"^(the|a|an)\s+", "", t)
    t = re.sub(r"[^a-z0-9]+", " ", t)
    return t.strip()


def make_item(source: str, **kw) -> dict:
    item = {
        "medium": kw.get("medium", "movie"),
        "title": clean_title(kw.get("title") or ""),
        "year": _int(kw.get("year")),
        "status": kw.get("status") or "unknown",
        "rating": _float(kw.get("rating")),
        "rating_raw": kw.get("rating_raw"),
        "ids": {k: str(v) for k, v in (kw.get("ids") or {}).items() if v not in (None, "", 0)},
        "progress": kw.get("progress"),
        "genres": [g for g in (kw.get("genres") or []) if g],
        "poster": kw.get("poster"),
        "url": kw.get("url"),
        "creator": kw.get("creator"),
        "dates": {k: v for k, v in (kw.get("dates") or {}).items() if v},
        "extra": {k: v for k, v in (kw.get("extra") or {}).items() if v not in (None, "", [])},
        "confidence": kw.get("confidence", "high"),
        "source": source,
    }
    return item


def _int(v):
    try:
        return int(str(v)[:4]) if v not in (None, "") else None
    except ValueError:
        return None


def _float(v):
    try:
        return round(float(v), 2) if v not in (None, "", 0, "0") else None
    except (TypeError, ValueError):
        return None


def write_source(name: str, items: list, notes: list | None = None, account: str | None = None) -> Path:
    path = SOURCES / f"{name}.json"
    save_json(path, {"source": name, "account": account, "retrieved": now_iso(),
                     "count": len(items), "notes": notes or [], "items": items})
    return path


# ---------------------------------------------------------------- merging

def item_keys(it: dict) -> list[str]:
    keys = [f"{k}:{v}" for k, v in it["ids"].items()]
    nt = norm_title(it["title"])
    if nt:
        group = "screen" if it["medium"] in ("movie",) else it["medium"]
        if it.get("year"):
            keys.append(f"t:{group}:{nt}:{it['year']}")
        # Games and courses are rarely remade under the same name, so the title alone is enough.
        # Films and shows are (remakes), so they only match on title when there is no year and no id.
        if it["medium"] in ("game", "learning") or (not it.get("year") and not it["ids"]):
            keys.append(f"t:{group}:{nt}")
    return keys


def _rank(src: str) -> int:
    return SOURCE_PRIORITY.index(src) if src in SOURCE_PRIORITY else len(SOURCE_PRIORITY)


def settle_games(raw: list[dict]) -> None:
    """Simkl lists a few video games as series (Grand Theft Auto V, "2019"). IMDb knows better: what it calls a game is one everywhere."""
    games = {it["ids"]["imdb"]: it for it in raw if it["medium"] == "game" and it["ids"].get("imdb")}
    for it in raw:
        game = games.get(it["ids"].get("imdb")) if it["medium"] in ("movie", "tv") else None
        if game:
            it.update(medium="game", title=game["title"], year=game["year"], poster=None, progress=None)
            for k in ("tmdb", "tvdb"):
                it["ids"].pop(k, None)


def settle_editions(raw: list[dict]) -> None:
    """"Grand Theft Auto V: Premium Edition" from Epic is Grand Theft Auto V, if you have that too. Gifts and packs stay what they are, and so
    does an edition Steam numbers separately: that one has its own playing time."""
    from art import base
    from facts import ADDON
    names = {norm_title(it["title"]): it for it in raw if it["medium"] == "game"}
    for it in raw:
        plain = base(it["title"]) if it["medium"] == "game" and not it["ids"].get("steam") and not it["extra"].get("steam_app") and not ADDON.search(it["title"]) else None
        if plain and plain in names and plain != norm_title(it["title"]):
            it["extra"].setdefault("edition", it["title"])
            it.update(title=names[plain]["title"], year=names[plain]["year"])


def merge(raw_items: list[dict], known: dict | None = None) -> list[dict]:
    """Union items that share any id (or the same title, year and medium). `known`: the TMDB numbers found by name for titles a site gave no number for."""
    parent = list(range(len(raw_items)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    owner: dict[str, int] = {}
    for i, it in enumerate(raw_items):
        t = (known or {}).get(stable_id(it)) or {}
        found = [f"tmdb:{t['tmdb']}"] if t.get("tmdb") and it["medium"] in ("movie", "tv") and t.get("kind") == it["medium"] else []
        for k in item_keys(it) + found:
            if k.startswith("tmdb:") and it["medium"] in ("movie", "tv"):
                k = f"{it['medium']}-{k}"        # TMDB numbers films and series separately: film 1396 is not series 1396
            if k in owner:
                a, b = find(i), find(owner[k])
                if a != b:
                    parent[a] = b
            else:
                owner[k] = i

    groups: dict[int, list[dict]] = {}
    for i, it in enumerate(raw_items):
        groups.setdefault(find(i), []).append(it)
    return [combine(g) for g in groups.values()]


def combine(group: list[dict]) -> dict:
    group = sorted(group, key=lambda it: _rank(it["source"]))
    best = group[0]
    out = {
        "medium": best["medium"], "title": best["title"], "year": best["year"],
        "status": "unknown", "ids": {}, "progress": None, "genres": [], "poster": None,
        "url": None, "creator": None, "dates": {}, "extra": {}, "ratings": [], "sources": [],
        "favorite": False, "notes": "", "tags": [],
    }
    # anime beats tv when Simkl/MAL know it is anime but IMDb calls it a TV series
    if any(it["medium"] == "anime" for it in group) and out["medium"] in ("tv", "movie"):
        out["medium"] = "anime"
    for it in group:
        for k, v in it["ids"].items():
            out["ids"].setdefault(k, v)
        if out["status"] in ("unknown", "saved") and it["status"] not in ("unknown",):
            out["status"] = it["status"]
        for f in ("year", "poster", "url", "creator", "progress"):
            if not out[f] and it.get(f):
                out[f] = it[f]
        for g in it["genres"]:
            if g.lower() not in (x.lower() for x in out["genres"]):
                out["genres"].append(g)
        for k, v in it["dates"].items():
            out["dates"].setdefault(k, v)
        for k, v in it["extra"].items():
            out["extra"].setdefault(k, v)
        if it.get("rating") is not None and not any(r["source"] == it["source"] for r in out["ratings"]):
            out["ratings"].append({"source": it["source"], "value": it["rating"], "raw": it.get("rating_raw"),
                                   "date": it["dates"].get("rated")})
        prev = next((s for s in out["sources"] if s["name"] == it["source"]), None)
        if prev is None:
            out["sources"].append({"name": it["source"], "status": it["status"], "confidence": it["confidence"],
                                   "title": it["title"]})
        elif prev["status"] in ("unknown", "planned", "saved") and it["status"] not in ("unknown",):
            prev["status"] = it["status"]
        lists = (it["extra"].get("lists") or [])
        if lists:
            out["extra"]["lists"] = sorted(set(out["extra"].get("lists") or []) | set(lists))
    # Completed on one site but planned on another: trust the stronger signal
    statuses = {it["status"] for it in group}
    for s in ("completed", "in_progress", "dropped", "paused"):
        if s in statuses and out["status"] in ("planned", "unknown", "saved"):
            out["status"] = s
            break
    out["confidence"] = max((it["confidence"] for it in group), key=["low", "medium", "high"].index)
    out["keys"] = sorted({k for it in group for k in item_keys(it)})
    out["id"] = stable_id(out)
    return out


def stable_id(it: dict) -> str:
    for k in ID_PRIORITY:
        if k in it["ids"]:
            return f"{k}-{it['ids'][k]}"
    return f"t-{it['medium']}-{norm_title(it['title']).replace(' ', '-')}-{it.get('year') or 'x'}"


def my_rating(it: dict):
    """The rating to show: your own manual one first, then by source priority."""
    if it.get("my_rating") is not None:
        return it["my_rating"]
    if not it["ratings"]:
        return None
    return sorted(it["ratings"], key=lambda r: _rank(r["source"]))[0]["value"]


# ---------------------------------------------------------------- overrides

EDITABLE = {"status", "my_rating", "favorite", "notes", "tags", "progress", "title", "year", "medium",
            "hidden", "poster", "dates"}


def apply_overrides(items: list[dict], overrides: dict) -> list[dict]:
    index = {}
    for it in items:
        for k in it["keys"] + [f"id:{it['id']}"]:
            index.setdefault(k, it)
    for oid, ov in sorted((overrides or {}).items(), key=lambda o: o[1].get("updated") or ""):       # two PCs can know one title by two names: the later change counts
        target = index.get(f"id:{oid}")
        if target is None:
            target = next((index[k] for k in ov.get("keys", []) if k in index), None)
        if target is None:
            continue
        for f, v in ov.get("fields", {}).items():
            if f == "progress" and isinstance(v, dict) and v.get("bump"):
                # "+1 episode" pressed here: a site that is further along by now wins, so the count never goes backwards
                have = (target.get("progress") or {}).get("done") or 0
                v = {**(target.get("progress") or {}), **{k: x for k, x in v.items() if k != "bump"}, "done": max(have, v.get("done") or 0)}
            if f == "dates":
                v = {**(target.get("dates") or {}), **(v or {})}
            if f in EDITABLE:
                target[f] = v
        target["edited"] = ov.get("updated")
    return items


BUILDING = threading.RLock()


def build_library() -> dict:
    """The library file is written anew from its sources. One at a time: accounts are read side by side."""
    with BUILDING:
        return _build()


def looked_up(name):
    """What was looked up about your titles on this PC, and behind it what another PC of yours knows already (`cloud.place_facts`)."""
    mine, theirs = load_json(DATA / "cache" / f"{name}.json", {}) or {}, load_side(DATA / "cloud" / "known" / f"{name}.json", {}) or {}
    if not theirs:
        return mine
    out = {**theirs, **{k: v for k, v in mine.items() if v or k not in theirs}}
    if name == "art":                           # looked for here and not found counts less than found over there
        out.update({k: v for k, v in theirs.items() if v.get("poster") and not (mine.get(k) or {}).get("poster")})
    return out


def _build() -> dict:
    raw, sources = [], []
    for path in sorted(SOURCES.glob("*.json"), key=lambda p: p.stem.split("~")):        # "simkl~<pc>" is from another PC of yours and comes right after your own
        doc = load_json(path, {}) or {}
        sources.append({"name": doc.get("source", path.stem), "account": doc.get("account"),
                        "retrieved": doc.get("retrieved"), "count": doc.get("count", len(doc.get("items", []))),
                        "notes": doc.get("notes", [])})
        raw.extend(doc.get("items", []))
    tmdb = looked_up("tmdb")
    for it in raw:  # Letterboxd files miniseries (Chernobyl, Loki) under films; TMDB says which ones are series
        if it["medium"] == "movie" and it.get("source") == "letterboxd" and (tmdb.get(stable_id(it)) or {}).get("seasons"):
            it["medium"] = "tv"
    settle_games(raw)
    settle_editions(raw)
    items = merge(raw, tmdb)
    for it in items:  # TMDB details fill what the sites left empty; they never replace your own data
        t = tmdb.get(it["id"])
        if not t:
            continue
        it["ids"].setdefault("tmdb", str(t["tmdb"]))
        if t.get("poster") and not it.get("poster"):
            it["poster"] = t["poster"]
        if t.get("backdrop"):
            it["extra"]["backdrop"] = t["backdrop"]
        for k, v in (("overview", t.get("overview")), ("tagline", t.get("tagline")), ("tmdb_score", t.get("score")),
                     ("seasons", t.get("seasons")), ("episodes_total", t.get("episodes")), ("release", t.get("released"))):
            if v and not it["extra"].get(k):
                it["extra"][k] = v
        if t.get("runtime") and not it["extra"].get("runtime_min"):
            it["extra"]["runtime_min"] = t["runtime"]
        if not it["genres"] and t.get("genres"):
            it["genres"] = t["genres"]
        if not it.get("year") and (t.get("released") or "")[:4].isdigit():
            it["year"] = int(t["released"][:4])
    steam = looked_up("steam")
    for it in items:  # store tags and descriptions for games: the platforms' own lists carry none
        g = steam.get(str(it["ids"].get("steam") or it["extra"].get("steam_app") or "")) if it["medium"] == "game" else None
        if not g:
            continue
        it["genres"] = g.get("genres") or it["genres"]
        it["year"] = it.get("year") or g.get("year")
        it["creator"] = it.get("creator") or g.get("creator")
        if g.get("poster"):
            it["extra"]["header"] = g.get("alt_poster") or it["extra"].get("header") or g["poster"]
            if not it.get("poster") or "steam" in it["poster"]:
                it["poster"] = g["poster"]           # Steam's old addresses answer with nothing, or with a grey picture, for games that moved; this is where it is now
        for k, v in (("overview", g.get("overview")), ("backdrop", g.get("bd")), ("steam_score", g.get("score")), ("labels", g.get("labels")), ("release", g.get("date"))):
            if v and not it["extra"].get(k):
                it["extra"][k] = v
    art = looked_up("art")
    for it in items:  # covers looked up by name, for what no site had one for, or only the wide store picture
        a = art.get(it["id"])
        if a and a.get("poster") and (not it.get("poster") or "/header" in it["poster"]):
            it["poster"] = a["poster"]
    facts = looked_up("facts")
    for it in items:  # looked up by name for what no site described; only what is still empty
        f = facts.get(it["id"]) or {}
        for k in ("year", "genres", "creator"):
            it[k] = it.get(k) or f.get(k) or it.get(k)
        for k, n in (("overview", "overview"), ("backdrop", "bd"), ("steam_score", "score"), ("labels", "labels"), ("release", "date"), ("what", "what")):
            if f.get(n) and not it["extra"].get(k):
                it["extra"][k] = f[n]
    items = apply_overrides(items, load_json(OVERRIDES, {}) or {})
    for it in items:
        it["rating"] = my_rating(it)
    items.sort(key=lambda it: (MEDIA.index(it["medium"]) if it["medium"] in MEDIA else 99, norm_title(it["title"])))
    meta = {p.stem: load_json(p, []) for p in sorted((DATA / "meta").glob("*.json"))}
    lib = {"schema": 2, "built": now_iso(), "count": len(items), "sources": sources, "meta": meta, "items": items}
    save_json(LIBRARY, lib)
    return lib
