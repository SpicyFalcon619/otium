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

import vault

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



# Wikipedia, Wikidata and their pictures ask a program to say what it is and where its makers can be reached. Whoever does not gets ten questions a minute.
# The user agreed to this address on 24 December 2026. No other site is told it, and it says nothing about the person who uses Otium.
NAMED, OPEN = "Otium/3.5 (https://github.com/SpicyFalcon619/otium)", ("wikipedia.org", "wikimedia.org", "wikidata.org")


def agent(host, usual):
    """What Otium calls itself on this site."""
    return NAMED if any(host == h or host.endswith("." + h) for h in OPEN) else usual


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


# ---------------------------------------------------------------- files: read, written, and mended when they are damaged
#
# A power cut can leave a file full of nothing. What only you have (your diary, your changes, the titles you added, your choices) has
# copies in backups/: the state before the last change, and one a day for ten days. Everything else can be read or built again.

LOCKED = DATA / "secrets"                               # every file in here is locked by vault.py, whoever writes it
BACKUPS = HOME / "backups"
MENDED = DATA / "mended.json"                           # what was repaired, until the window has said so
UNSURE = DATA / "cloud" / "mended"                      # online sync must not take what a mended file lacks for something you deleted
MENDING = threading.RLock()
WHOLE = {"library.json", "personal.json", "overrides.json", "manual.json", "fun.json", "outbox.json", "config.json"}      # one object each; covers.json is a list
KEYS = (("steam", "api_key"), ("tmdb", "api_key"))      # the parts of the settings that are locked too


def _kept():
    """The files that have copies: name of the copy -> (file, what it is called when the window speaks of it)."""
    out = {"personal": (DATA / "personal.json", "your diary and plans"), "edits": (OVERRIDES, "your ratings and changes"), "added": (MANUAL, "the titles you added"),
           "covers": (DATA / "covers.json", "the covers you chose"), "fun": (DATA / "fun.json", "your scores in the Lounge"), "sites": (DATA / "outbox.json", "your list for other sites")}
    if CONFIG == HOME / "config.json":                  # settings from somewhere else (EH_CONFIG) are only read
        out["settings"] = (CONFIG, "your settings")
    return out


def _same_file(a, b):
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def _inside(path, folder):
    return os.path.normcase(os.path.abspath(path)).startswith(os.path.normcase(os.path.abspath(folder)) + os.sep)


def _fits(path, obj):
    """Readable is not enough: a file with the wrong thing in it stops the app just as well. Returns what was read; ValueError: it does not belong there."""
    name = os.path.basename(path)                       # by name first: the settings are read many times a second
    if obj and (name in WHOLE and not isinstance(obj, dict) or name == "covers.json" and not isinstance(obj, list) or name == LIBRARY.name and not isinstance(obj.get("items"), list)
                or name == OVERRIDES.name and not all(isinstance(v, dict) for v in obj.values())) and (_inside(path, DATA) or _same_file(path, CONFIG)):
        raise ValueError("something else is in it")
    return obj


def _read(path):
    """The file as it is. ValueError: it is damaged."""
    with _turn(path):
        raw = patient(lambda: Path(path).read_bytes())
    return _fits(path, json.loads(raw.decode("utf-8")))


def load_json(path: Path, default=None):
    try:
        obj = _read(path)
    except FileNotFoundError:
        return default
    except ValueError as e:
        return _mend(Path(path), default, e)
    if _inside(path, LOCKED) and isinstance(obj, dict) and "locked" in obj:
        try:
            return json.loads(vault.unlock(obj["locked"]) or "null") or default       # locked on another PC: sign in again
        except ValueError:
            return default
    return obj


def load_side(path: Path, default=None):
    """For a file the app can do without, wherever it is: one that cannot be read is as good as none."""
    try:
        return load_json(path, default)
    except SystemExit:
        return default


def _mend(path, default, why):
    """A damaged file: put aside, and the last good copy takes its place. A page opens either way."""
    if not _inside(path, DATA) and not _same_file(path, HOME / "config.json"):
        raise SystemExit(f"{path} is not valid JSON ({why}). Fix or delete it, then run again.")
    with MENDING:
        try:
            _read(path)
            return load_json(path, default)             # somebody else has mended it meanwhile
        except FileNotFoundError:
            gone = True
        except ValueError:
            gone = False
        if not gone:
            got = _put_aside(path)
    if _same_file(path, LIBRARY):
        return build_library()                          # outside the lock: building reads files that may need mending as well
    return default if gone or got is None else got


def _put_aside(path):
    """The damaged file goes to backups/damaged, and its last good copy, if it has one, is put in its place and returned."""
    if _inside(path, LOCKED):
        patient(lambda: path.unlink(missing_ok=True))
        return None
    aside = BACKUPS / "damaged"
    aside.mkdir(parents=True, exist_ok=True)
    patient(lambda: os.replace(path, aside / f"{path.stem}-{datetime.now():%Y-%m-%d-%H%M%S}.json"))
    for old in sorted(aside.glob("*.json"), key=lambda p: p.stat().st_mtime)[:-10]:
        old.unlink(missing_ok=True)
    name, label = next(((n, what) for n, (f, what) in _kept().items() if _same_file(f, path)), (None, None))
    got, when = None, None
    for copy in [BACKUPS / f"{name}-last.json", *sorted(BACKUPS.glob(f"{name}-[0-9]*.json"), reverse=True)] if name else []:
        try:
            got = _fits(path, _read(copy))
        except (OSError, ValueError):
            continue
        when = "last" if copy.stem.endswith("-last") else copy.stem[-10:]
        save_json(path, got)
        break
    if name:
        UNSURE.parent.mkdir(parents=True, exist_ok=True)
        UNSURE.touch()
    source = path.stem.split("~")[0] if _inside(path, SOURCES) and not name else None
    if name or source or _same_file(path, LIBRARY):
        save_json(MENDED, [*_told(), {"file": label or "", "source": source, "when": when, "library": _same_file(path, LIBRARY)}])
    print(f"mended {path.name}: {'the copy of ' + when if when else 'no copy'}")
    return got


def look_over():
    """At the start, before anything is shown: every file that cannot be fetched again is opened once, and sign-ins from before they were
    locked are locked. Returns the sites whose list has to be read again."""
    for path, _ in _kept().values():
        load_json(path)
    for path in [*SOURCES.glob("*.json"), LIBRARY]:
        load_json(path)
    for path in LOCKED.glob("*.json") if LOCKED.is_dir() else []:
        doc = load_json(path)
        if isinstance(doc, dict) and doc and "locked" not in (_read(path) or {}):
            save_json(path, doc)
    if CONFIG == HOME / "config.json" and CONFIG.exists():
        raw = _read(CONFIG)
        if isinstance(raw, dict) and any(isinstance(v := (raw.get(a) or {}).get(b), str) and v and not v.startswith(vault.MARK) for a, b in KEYS):
            save_config(raw)
    return sorted({m["source"] for m in _told() if m.get("source")})


def _told():
    try:
        rows = _read(MENDED)
    except (OSError, ValueError):
        return []
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


def mended():
    """What the window should say about repaired files. Said once."""
    with MENDING:
        rows = _told()
        MENDED.unlink(missing_ok=True)
    if not rows:
        return ""
    back = [r for r in rows if r.get("file") and r.get("when")]
    lost = [r["file"] for r in rows if r.get("file") and not r.get("when")]
    names = lambda xs: xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]         # noqa: E731
    out = []
    if back:
        days = sorted({r["when"] for r in back if r["when"] != "last"})
        out.append(f"A damaged file was repaired. Otium brought back {names(list(dict.fromkeys(r['file'] for r in back)))}" + (f" from {int(days[0][8:])} {datetime.fromisoformat(days[0]):%B}." if days else "."))
    if lost:
        out.append(f"A file was damaged and there was no copy of {names(list(dict.fromkeys(lost)))} yet. The damaged file is in backups, damaged.")
    if not out and any(r.get("source") for r in rows):
        out.append("A damaged list was put aside and is being read again from its site.")
    return " ".join(out) or "A damaged file was repaired. Nothing of yours is missing."


def keep_copies():
    """Once a day: a copy of what no site can give back. The last ten days are kept. A damaged file never becomes a copy."""
    BACKUPS.mkdir(parents=True, exist_ok=True)
    for name, (path, _) in _kept().items():
        if not path.exists() or path.stat().st_size < 3:
            continue
        target = BACKUPS / f"{name}-{datetime.now():%Y-%m-%d}.json"
        if not target.exists():
            load_json(path)
            shutil.copy2(path, target)
        for old in sorted(BACKUPS.glob(f"{name}-[0-9]*.json"))[:-10]:
            old.unlink()


def save_json(path: Path, obj) -> None:
    """Write atomically, so a crash never leaves a half-written file. What only you have is on the disk before the old one goes, and the old one is kept."""
    path = Path(path)
    if _inside(path, LOCKED):
        shut = vault.lock(json.dumps(obj, ensure_ascii=False))
        obj = {"locked": shut} if shut.startswith(vault.MARK) else obj
    name = next((n for n, (f, _) in _kept().items() if _same_file(f, path)), None)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        if name or _inside(path, LOCKED):
            f.flush()
            os.fsync(f.fileno())
    try:
        with _turn(path):
            if name:
                _keep_last(name, path)
            patient(lambda: os.replace(tmp, path))
    except OSError:
        Path(tmp).unlink(missing_ok=True)
        raise


def _keep_last(name, path):
    with contextlib.suppress(OSError, ValueError):      # no copy is no reason not to save
        raw = path.read_bytes()
        was = _fits(path, json.loads(raw.decode("utf-8")))
        if name == "settings":                          # a key from before they were locked is not left lying in a copy
            raw = json.dumps(_lock_keys(was), ensure_ascii=False, indent=2).encode("utf-8")
        BACKUPS.mkdir(parents=True, exist_ok=True)
        part = BACKUPS / f"{name}-last.part"
        part.write_bytes(raw)
        os.replace(part, BACKUPS / f"{name}-last.json")


def load_config() -> dict:
    cfg = load_json(CONFIG, None)
    if not isinstance(cfg, dict):
        cfg = load_json(ROOT / "config.example.json", {}) or {}
    for a, b in KEYS:
        if isinstance(cfg.get(a), dict) and isinstance(v := cfg[a].get(b), str) and v.startswith(vault.MARK):
            if (was := vault.unlock(v)) is None:
                cfg[a].pop(b)                           # locked on another PC: it has to be entered again
            else:
                cfg[a][b] = was
    return cfg


def _lock_keys(cfg):
    out = dict(cfg)
    for a, b in KEYS:
        if isinstance(cfg.get(a), dict) and isinstance(v := cfg[a].get(b), str) and v:
            out[a] = {**cfg[a], b: vault.lock(v)}
    return out


def save_config(cfg: dict) -> None:
    """The settings, with the keys in them locked."""
    save_json(CONFIG, _lock_keys(cfg))


def clean_title(t: str) -> str:
    return re.sub(r"\s{2,}", " ", re.sub(r"[™®©]", "", t or "")).strip()


def norm_title(t: str) -> str:
    said = clean_title(t)
    t = unicodedata.normalize("NFKD", said).encode("ascii", "ignore").decode().lower()
    t = t.replace("&", " and ")
    t = re.sub(r"^(the|a|an)\s+", "", t)
    t = re.sub(r"[^a-z0-9]+", " ", t).strip()
    if said.isascii() or re.search(r"[a-z]", t):
        return t
    # a name in Bengali, Hindi, Japanese, Korean: its own letters, with the signs that belong to them. Without this it would have no name at all
    own = "".join(c if unicodedata.category(c)[0] in "LMN" else " " for c in unicodedata.normalize("NFKC", said).casefold())
    return " ".join(own.split()) or t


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
