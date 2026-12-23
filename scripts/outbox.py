"""Update my sites: what each of your sites still needs, and the shortest way to bring it there.

Some sites take changes from this app (Simkl, and AniList and MyAnimeList once you have signed in); there it only shows what has not arrived yet.
Letterboxd takes a file, so everything new since the last one goes into the next. IMDb takes neither: its titles come one at a time, each with its page.
What you have done is kept in data/outbox.json. It counts until you change the title again, or hand over a newer list from that site which says otherwise.
Nothing here signs in anywhere, and nothing is sent by this module: you hand over the file, and you press the button on IMDb.
"""
from __future__ import annotations

import csv
import re
import threading
import urllib.parse
from datetime import datetime

import accounts
import shelves as S
from core import DATA, EXPORTS, LIBRARY, build_library, load_config, load_json, load_side, now_iso, save_json

FILE = DATA / "outbox.json"
OUT = EXPORTS / "to-import"
LOCK = threading.RLock()
TRYING = {"on": False}
KINDS = {"letterboxd": ("movie",), "imdb": ("movie", "tv")}
NAMES = {"films": "otium-films.csv", "watch": "otium-watchlist.csv"}


def _load():
    d = load_side(FILE, {})
    d = d if isinstance(d, dict) else {}
    d.setdefault("done", {})
    d.setdefault("made", {})
    return d


def _names(it):
    """Every name a title goes by. Its id here can change when another site brings a better one."""
    kind = "movie" if it["medium"] == "movie" else "tv"
    return [it["id"], *(f"{k}:{kind}:{v}" for k, v in sorted((it.get("ids") or {}).items()) if k in ("imdb", "tmdb") and v)]


def _whole(v):
    return accounts._whole(v) if v else 0


def _want(it):
    """How it should stand on the other site: [watched or planned, rating]. A film you are in the middle of has no place there yet."""
    if it.get("rating") or it["status"] == "completed":
        return ["watched", _whole(it.get("rating"))]
    return ["planned" if it["status"] == "planned" else "", 0]


def _lack(it, site):
    """What the site does not have yet, in one short line. None: nothing."""
    there = [s for s in it["sources"] if s["name"] == site]
    state, stars = _want(it)
    theirs = next((r["value"] for r in it["ratings"] if r["source"] == site), None)
    if not state:
        return None
    if state == "planned":
        return None if there else "Add it to your watchlist"
    if stars and theirs is None:
        return f"Rate it {stars}"
    if stars and it.get("my_rating") and _whole(theirs) != stars:       # only a rating you gave here outranks the one over there
        return f"Change your {_whole(theirs)} to {stars}"
    if site == "letterboxd" and (not there or all(s.get("status") == "planned" for s in there)):
        return "Mark it as watched"
    return None


def _newest(site):
    """When you last handed over a list from this site."""
    try:
        return max((p.stat().st_mtime for p in (EXPORTS / site).glob("*") if p.is_file()), default=0.0)
    except OSError:
        return 0.0


def _at(iso):
    try:
        return datetime.fromisoformat(iso).timestamp()
    except (TypeError, ValueError):
        return 0.0


def used(lib, site):
    return site not in accounts.off() and any(s["name"] == site and s.get("count") for s in lib["sources"])


def lacking(lib, site, d=None):
    """[(title, what to do)] for one site: what you did here most recently first, ratings before the watchlist."""
    if not used(lib, site):
        return []
    done, since, out = (d or _load())["done"].get(site) or {}, _newest(site), []
    for it in lib["items"]:
        if it["medium"] not in KINDS[site] or it.get("hidden") or it["status"] == "unknown" or it.get("confidence") == "low":
            continue
        do = _lack(it, site)
        if not do:
            continue
        said = next((done[n] for n in _names(it) if n in done), None)
        if said and said.get("want") == _want(it) and _at(said.get("at")) >= since:
            continue
        out.append((it, do))
    out.sort(key=lambda x: (x[0].get("title") or "").lower())
    out.sort(key=lambda x: (x[0].get("edited") or "", _want(x[0])[0] == "watched", _want(x[0])[1]), reverse=True)
    return out


def _tick(d, site, it):
    said = {"want": _want(it), "at": now_iso()}
    for n in _names(it):
        d["done"].setdefault(site, {})[n] = said


def _untick(d, site, names):
    for n in names:
        (d["done"].get(site) or {}).pop(n, None)


# ------------------------------------------------------------------ the screen

def _tile(it, line, **more):
    return {**S.slim(S.from_item(it)), "sub": line, **more}


def _imdb_page(it):
    n = (it.get("ids") or {}).get("imdb")
    return f"https://www.imdb.com/title/{n}/" if n else "https://www.imdb.com/find/?" + urllib.parse.urlencode({"q": f"{it['title']} {it.get('year') or ''}".strip()})


def _import_page(kind):
    """The list of films has a page of its own to hand it in. The watchlist takes its file on the watchlist itself: handed in on the other page, everything in it would count as seen."""
    if kind != "watch":
        return "https://letterboxd.com/import/"
    me = ((load_config().get("letterboxd") or {}).get("username") or "").strip()
    if not me:                                      # the name stands in the name of the file Letterboxd gave you
        got = sorted((m.group(1), p.stat().st_mtime) for p in (EXPORTS / "letterboxd").glob("*.zip") if (m := re.match(r"letterboxd-([A-Za-z0-9_]+)-\d{4}-", p.name)))
        me = max(got, key=lambda g: g[1])[0] if got else ""
    return f"https://letterboxd.com/{urllib.parse.quote(me)}/watchlist/" if me else "https://letterboxd.com/"


def _split(rows):
    return {"films": [r for r in rows if _want(r[0])[0] == "watched"], "watch": [r for r in rows if _want(r[0])[0] == "planned"]}


def _senders(lib):
    """The sites that take changes by themselves: how they stand."""
    out, by_id = [], {i["id"]: i for i in lib["items"]}
    sent = load_json(accounts.SENT, {}) or {}
    for s in accounts.SENDERS:
        if s in accounts.off() or not (used(lib, s) or accounts.signed_in(s)):
            continue
        row = {"key": s, "name": accounts.NAME[s]}
        if not accounts.sends(s):
            if not (accounts.signed_in(s) or accounts.app_id(s)):       # it cannot be switched on here, so there is nothing to offer
                continue
            out.append({**row, "state": "off", "line": f"What you do here stays here. {row['name']} can take it by itself once you switch that on."})
            continue
        states = [(by_id[ref]["title"], at[s]) for ref, at in sent.items() if s in at and ref in by_id]
        wait = {t for t, x in states if x.get("state") in ("waiting", "sending") or x.get("state") == "failed" and accounts._away(x.get("why"))}
        bad = [(t, x.get("why") or "") for t, x in states if x.get("state") == "failed" and t not in wait]
        if wait:
            many, go = (f"{len(wait)} titles are", "They go there by themselves") if len(wait) > 1 else ("One title is", "It goes there by itself")
            out.append({**row, "state": "waiting", "count": len(wait), "line": f"{many} waiting, because {row['name']} could not be reached. {go} as soon as it answers.", "titles": sorted(wait)[:12]})
        elif bad:
            out.append({**row, "state": "failed", "count": len(bad), "line": f"{row['name']} did not take {'one' if len(bad) == 1 else len(bad)} of your changes. {bad[0][1]}".strip(), "titles": [t for t, _ in bad][:12]})
        else:
            out.append({**row, "state": "ok", "line": "Goes there by itself. Everything has arrived."})
    return out


def _day(stamp):
    d = datetime.fromtimestamp(stamp)
    return f"{d.day} {d:%B}" + (f" {d.year}" if d.year != datetime.now().year else "")


def _compared(site):
    at = _newest(site)
    return f"Compared with your {accounts.NAME[site]} list" + (f" of {_day(at)}" if at else "")


def page(q=None, lib=None):
    lib = lib or load_json(LIBRARY, None) or build_library()
    with LOCK:
        d = _load()
    sent, out = load_json(accounts.SENT, {}) or {}, {"sends": _senders(lib), "trying": TRYING["on"], "files": [], "cards": [], "rate": 0, "watch": 0}
    if used(lib, "letterboxd"):
        for kind, rows in _split(lacking(lib, "letterboxd", d)).items():
            made = d["made"].get(kind)
            inside = set(made["names"]) if made else set()
            new = sum(1 for it, _ in rows if made and not inside & set(_names(it)))
            if rows or made:
                out["files"].append({"kind": kind, "count": len(rows), "made": bool(made), "inside": made["count"] if made else 0, "extra": new, "name": NAMES[kind], "path": str(OUT / NAMES[kind]), "url": _import_page(kind), "tiles": [_tile(it, do) for it, do in rows[:40]]})
        out["letterboxd"] = _compared("letterboxd")
        out["hasLetterboxd"] = True
    if used(lib, "imdb"):
        rows = _split(lacking(lib, "imdb", d))
        want = "watch" if (q or {}).get("show") == "watch" and rows["watch"] or not rows["films"] else "films"
        out.update(rate=len(rows["films"]), watch=len(rows["watch"]), show=want, hasImdb=True, imdb=_compared("imdb"))
        for it, do in rows[want]:
            at = ((sent.get(it["id"]) or {}).get("imdb") or {}).get("at")
            out["cards"].append(_tile(it, do, url=_imdb_page(it), meta=S._line(S.one(it), it.get("year")), **({"why": f"You opened this page on {_day(_at(at))}. If it is done, press Done."} if at else {})))
    return out


def count(lib):
    """How many titles are waiting for a hand of yours. A film that two sites lack counts once."""
    with LOCK:
        d = _load()
    return len({it["id"] for site in KINDS for it, _ in lacking(lib, site, d)})


# ------------------------------------------------------------------ what you do there

def _write(kind, rows):
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / NAMES[kind]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Title", "Year", "imdbID", "tmdbID", *(["Rating10"] if kind == "films" else [])])      # no date: a day nobody told us would become an entry in your diary
        for it, _ in rows:
            ids = it.get("ids") or {}
            w.writerow([it["title"], it.get("year") or "", ids.get("imdb") or "", ids.get("tmdb") or "", *([_want(it)[1] or ""] if kind == "films" else [])])
    return path


def act(b):
    op, kind, site, ref = b.get("op"), b.get("kind"), b.get("service") or "imdb", b.get("id")
    if op == "retry":
        if not TRYING["on"]:
            TRYING["on"] = True

            def go():
                try:
                    accounts.retry_sends()
                finally:
                    TRYING["on"] = False
            threading.Thread(target=go, daemon=True).start()
        return {"ok": True}
    lib = load_json(LIBRARY, {}) or {}
    with LOCK:
        d = _load()
        if op == "file" and kind in NAMES:
            rows = _split(lacking(lib, "letterboxd", d))[kind]
            if not rows:
                return {"error": "there is nothing new for this file"}
            path = _write(kind, rows)
            d["made"][kind] = {"at": now_iso(), "count": len(rows), "names": [n for it, _ in rows for n in _names(it)], "want": {it["id"]: _want(it) for it, _ in rows}}
            save_json(FILE, d)
            return {"ok": True, "url": _import_page(kind), "path": str(path)}
        if op == "imported" and kind in d["made"]:
            made, at = d["made"].pop(kind), now_iso()
            inside, was = set(made["names"]), {}
            for it in lib.get("items") or []:           # as it stood in the file: what you changed since goes into the next one
                if it["medium"] == "movie" and inside & set(_names(it)):
                    for n in _names(it):
                        was[n] = {"want": made["want"].get(it["id"]) or _want(it), "at": at}
            d["done"].setdefault("letterboxd", {}).update(was)
            d["last"] = {"kind": kind, "made": made, "names": list(was)}
            save_json(FILE, d)
            return {"ok": True}
        if op == "again" and (d.get("last") or {}).get("kind") == kind:
            last = d.pop("last")
            _untick(d, "letterboxd", last["names"])
            d["made"][kind] = last["made"]
            save_json(FILE, d)
            return {"ok": True}
        if op in ("done", "undone") and site in KINDS:
            it = next((i for i in lib.get("items") or [] if i["id"] == ref), None)
            if not it:
                return {"error": "that title is not in your library any more"}
            _tick(d, site, it) if op == "done" else _untick(d, site, _names(it))
            save_json(FILE, d)
            return {"ok": True}
    return {"error": "unknown"}

