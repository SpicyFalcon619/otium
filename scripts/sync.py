"""Update everything.

    python scripts/sync.py                 pull every connected service, rebuild the library, find gaps
    python scripts/sync.py anilist imdb    only these services
    python scripts/sync.py simkl-login     connect Simkl once (short code you type at simkl.com/pin)
    python scripts/sync.py gaps            rewrite the cross-platform report and import files
    python scripts/sync.py push-simkl      preview what Simkl lacks;  add --apply to send it
    python scripts/sync.py status          what is connected and when it last synced
"""
from __future__ import annotations

import sys
import threading
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from core import (DATA, LIBRARY, MANUAL, SOURCES, SYNC_LOG, build_library, load_config, load_json, make_item, now_iso,
                  save_json, write_source)
import connectors as C
import crosssync

LEGACY = DATA / "legacy-v1"
WRITING = threading.Lock()


def seed_history():
    """Turn the first, hand-gathered files (from 2026-12-05) into a low-confidence source."""
    if not LEGACY.exists():
        return
    items = []
    for f in sorted(LEGACY.glob("*.json")):
        doc = load_json(f, {}) or {}
        medium = {"movies": "movie", "television": "tv", "games": "game", "music": "music",
                  "anime": "anime", "manga": "manga", "books": "book"}.get(f.stem)
        if not medium:
            continue
        for r in doc.get("records", []):
            if medium == "music":
                continue  # the Spotify connector re-reads the playlist itself
            fav = "favorite" in (r.get("signal", "") + r.get("note", "") + str(r.get("favorite", ""))).lower()
            it = make_item("history", medium=medium, title=r.get("title"), year=r.get("year"),
                           status=r.get("status") if r.get("status") in ("completed", "planned") else "unknown",
                           confidence="medium" if fav else "low",
                           extra={"signal": r.get("signal") or r.get("note"), "platform": r.get("platform")})
            items.append(it)
    if items:
        write_source("history", items, ["from browser history titles and things you said; weak signals"])


def read(names=None, say=print):
    """The lists themselves. Short: seconds for each site. Several can run side by side, each site only writes its own file."""
    cfg = load_config()
    left_out = {x for s in cfg.get("off") or [] for x in {"steam": ("steam", "steam_local", "steam_wishlist"), "spotify": ("spotify", "spotify_top")}.get(s, (s,))}
    names = [n for n in names or list(C.CONNECTORS) if n not in left_out]      # accounts you disconnected stay disconnected
    report = []
    for n in names:
        fn = C.CONNECTORS.get(n)
        if not fn:
            say(f"  unknown service '{n}' (choose from {', '.join(C.CONNECTORS)})")
            continue
        try:
            items, notes, account = fn(cfg)
            write_source(n, items, notes, account)
            report.append({"service": n, "ok": True, "count": len(items), "notes": notes})
            say(f"  {n:<12} {len(items):>5} items   {'; '.join(notes)}")
        except C.Skip as e:
            report.append({"service": n, "ok": None, "count": 0, "notes": [str(e)]})
            say(f"  {n:<12}  skipped   {e}")
        except Exception as e:  # one broken site must not stop the others
            report.append({"service": n, "ok": False, "count": 0, "notes": [str(e)]})
            say(f"  {n:<12}  FAILED    {e}")
            if "--debug" in sys.argv:
                traceback.print_exc()
    lib = build_library()
    with WRITING:
        log = load_json(SYNC_LOG, []) or []
        log.insert(0, {"at": now_iso(), "report": report, "library": lib["count"], "gaps": {}})
        save_json(SYNC_LOG, log[:50])
    return report


LOOKING = threading.Lock()


def look_up(say=print, search=False):
    """Covers and facts for what no site gave. Without `search` only what Wikipedia answers in batches; the few titles it has to be
    searched for take minutes at the pace it allows, so they are left for leftovers()."""
    import art
    import facts
    with LOOKING:
        art.READ["search"], seen = search, {}           # what the shops said about a name serves both
        both = facts.steps(say, seen), art.steps(say, seen)
        for one in both:                                # the shops, for a few seconds each
            next(one)
        found = 0
        for one in both:                                # then Wikipedia, at its own pace
            got = sum(one)
            found += got
            if got:
                build_library()
        return found


def songs(say=lambda s="": None):
    """What kind of music the artists in the library make, a few hundred at a time."""
    import tunes
    try:
        return tunes.fill(load_json(LIBRARY, {}) or {"items": []}, say)
    except (RuntimeError, ValueError, OSError) as e:
        say(f"  songs: not now ({e})")
        return 0


def leftovers(say=lambda s="": None):
    import art
    import facts
    if art.waiting() or facts.waiting():
        look_up(say, search=True)


def finish(say=print):
    """Covers, details, and what each site lacks. Slower, and the lists are already usable while it runs."""
    lib = build_library()
    if C.tmdb_enrich(load_config(), say):
        lib = build_library()
    import world
    try:
        if world.library_games(lib):        # year, kinds, maker and score of the games you own, straight from the shop
            lib = build_library()
    except (RuntimeError, ValueError) as e:
        say(f"  games: Steam did not answer ({e})")
    if look_up(say):
        lib = load_json(LIBRARY, {})
    gaps = crosssync.compute_gaps(lib)
    files = crosssync.write_import_files(gaps)
    save_json(DATA / "gaps.json", {"built": now_iso(), "gaps": gaps, "files": files})
    with WRITING:
        log = load_json(SYNC_LOG, []) or []
        if log:
            log[0].update(library=lib["count"], gaps={k: len(v) for k, v in gaps.items()})
            save_json(SYNC_LOG, log)
    say(f"\nLibrary: {lib['count']} titles.  Gaps: " + (", ".join(f"{k} lacks {len(v)}" for k, v in gaps.items()) or "none"))
    if files:
        say("Import files ready in exports/to-import/")
    return {"count": lib["count"], "gaps": {k: len(v) for k, v in gaps.items()}}


def run(names=None, say=print):
    seed_history()
    if not MANUAL.exists():
        write_source("manual", [], ["titles you add in the tracker"])
    return {"report": read(names, say), **finish(say)}


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    if args[:1] == ["simkl-login"]:
        C.simkl_login(C.simkl_cid(), write="--write" in argv)
    elif args[:1] == ["simkl-restore"]:
        crosssync.restore_ratings()
    elif args[:1] == ["push-simkl"]:
        crosssync.push_simkl(apply="--apply" in argv)
    elif args[:1] == ["gaps"]:
        lib = build_library()
        gaps = crosssync.compute_gaps(lib)
        for site, rows in gaps.items():
            print(f"{site}: lacks {len(rows)}")
            for g in rows[:10]:
                print(f"   {g['title']} ({g['year'] or '?'})  {g['why']}  [from {', '.join(g['from'])}]")
        print("\n".join(crosssync.write_import_files(gaps)))
    elif args[:1] == ["status"]:
        for s in sorted(SOURCES.glob("*.json")):
            d = load_json(s, {})
            print(f"{s.stem:<12} {d.get('count', 0):>5}  {d.get('retrieved')}")
    else:
        print(f"Syncing ({now_iso()})")
        run(args or None)
        leftovers(print)


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass
    main(sys.argv[1:])
