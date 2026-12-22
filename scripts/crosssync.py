"""Cross-platform sync: what does each site lack that another site has?

Simkl has a write API, so it can be filled in directly (preview first, write only with --apply).
Letterboxd, MyAnimeList and AniList accept import files, written to exports/to-import/.
IMDb has no import: you get a checklist with links.
Nothing is ever deleted on any site, and an existing rating on a site is never changed.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path
from xml.sax.saxutils import escape

from core import EXPORTS, LIBRARY, load_config, load_json, now_iso, save_json, DATA

OUT = EXPORTS / "to-import"
SCREEN = ("movie", "tv", "anime")


def _on(it, src):
    return any(s["name"] == src for s in it["sources"])


def _rating_from(it, src):
    return next((r["value"] for r in it["ratings"] if r["source"] == src), None)


def _best_rating(it):
    return it.get("rating")


def _used(lib):
    return {s["name"] for s in lib["sources"] if s.get("count")}


# Titles Simkl accepted but filed as episodes of a series (specials, OVAs, films). They will never show up as
# their own Simkl entry, so they are not gaps. Filled from Simkl's replies to each push.
FOLDED_PATH = DATA / "simkl-folded.json"
FOLDED = set(load_json(FOLDED_PATH, []) or [])


def compute_gaps(lib=None) -> dict:
    lib = lib or load_json(LIBRARY, {}) or {}
    items = [it for it in lib.get("items", []) if not it.get("hidden") and it.get("confidence") != "low"]
    used = _used(lib)
    gaps = {}

    def add(site, it, why):
        gaps.setdefault(site, []).append({"id": it["id"], "title": it["title"], "year": it.get("year"),
                                          "medium": it["medium"], "status": it["status"], "rating": _best_rating(it),
                                          "ids": it["ids"], "why": why,
                                          "from": sorted({s["name"] for s in it["sources"]})})

    for it in items:
        m = it["medium"]
        known = it["status"] != "unknown"
        if "simkl" in used and m in SCREEN and known and (it["ids"].get("imdb") or it["ids"].get("tmdb") or it["ids"].get("mal")):
            if not _on(it, "simkl"):
                if not any(f"{k}:{v}" in FOLDED for k, v in it["ids"].items()):
                    add("simkl", it, "missing")
            elif _best_rating(it) and _rating_from(it, "simkl") is None:
                add("simkl", it, "rating missing")
        if "letterboxd" in used and m == "movie" and known:
            if not _on(it, "letterboxd"):
                add("letterboxd", it, "missing")
            elif _best_rating(it) and _rating_from(it, "letterboxd") is None:
                add("letterboxd", it, "rating missing")
        for site in ("mal", "anilist"):
            if site in used and m in ("anime", "manga") and known and it["ids"].get("mal") and not _on(it, site):
                add(site, it, "missing")
        if "imdb" in used and m in ("movie", "tv") and it["ids"].get("imdb"):
            if it["status"] == "completed" and _best_rating(it) and _rating_from(it, "imdb") is None:
                add("imdb", it, "not rated on IMDb")
            elif it["status"] == "planned" and not _on(it, "imdb"):
                add("imdb", it, "not on IMDb watchlist")
    return gaps


# ---------------------------------------------------------------- import files

def write_import_files(gaps: dict) -> list[str]:
    OUT.mkdir(parents=True, exist_ok=True)
    written = []
    lb = gaps.get("letterboxd") or []
    if lb:
        p = OUT / "letterboxd-import.csv"
        with open(p, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["Title", "Year", "imdbID", "tmdbID", "Rating10", "WatchedDate"])
            for g in lb:
                if g["status"] == "planned":
                    continue
                w.writerow([g["title"], g["year"] or "", g["ids"].get("imdb", ""), g["ids"].get("tmdb", ""),
                            int(round(g["rating"])) if g["rating"] else "", ""])
        p2 = OUT / "letterboxd-watchlist-import.csv"
        with open(p2, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["Title", "Year", "imdbID", "tmdbID"])
            for g in lb:
                if g["status"] == "planned":
                    w.writerow([g["title"], g["year"] or "", g["ids"].get("imdb", ""), g["ids"].get("tmdb", "")])
        written += [str(p), str(p2)]
    mal_like = {g["id"]: g for site in ("mal", "anilist") for g in gaps.get(site) or []}
    if mal_like:
        status = {"completed": ("Completed", "Completed"), "in_progress": ("Watching", "Reading"),
                  "planned": ("Plan to Watch", "Plan to Read"), "paused": ("On-Hold", "On-Hold"),
                  "dropped": ("Dropped", "Dropped")}
        rows = []
        for g in mal_like.values():
            a = g["medium"] == "anime"
            st = status.get(g["status"], ("Plan to Watch", "Plan to Read"))[0 if a else 1]
            score = int(round(g["rating"])) if g["rating"] else 0
            if a:
                rows.append(f"<anime><series_animedb_id>{g['ids']['mal']}</series_animedb_id>"
                            f"<series_title><![CDATA[{g['title']}]]></series_title><my_watched_episodes>0</my_watched_episodes>"
                            f"<my_score>{score}</my_score><my_status>{st}</my_status><update_on_import>1</update_on_import></anime>")
            else:
                rows.append(f"<manga><manga_mangadb_id>{g['ids']['mal']}</manga_mangadb_id>"
                            f"<manga_title><![CDATA[{g['title']}]]></manga_title><my_read_chapters>0</my_read_chapters>"
                            f"<my_score>{score}</my_score><my_status>{st}</my_status><update_on_import>1</update_on_import></manga>")
        p = OUT / "mal-anilist-import.xml"
        p.write_text('<?xml version="1.0" encoding="UTF-8"?>\n<myanimelist>\n<myinfo><user_export_type>1</user_export_type></myinfo>\n'
                     + "\n".join(rows) + "\n</myanimelist>\n", encoding="utf-8")
        written.append(str(p))
    imdb = gaps.get("imdb") or []
    if imdb:
        p = OUT / "imdb-checklist.md"
        lines = ["# Titles to add on IMDb", "", "IMDb has no import, so these are links to open. Tick them off as you go.", ""]
        for g in imdb:
            r = f" (your rating {g['rating']:g})" if g["rating"] else ""
            lines.append(f"- [ ] [{escape(g['title'])} ({g['year'] or '?'})](https://www.imdb.com/title/{g['ids']['imdb']}/) — {g['why']}{r}")
        p.write_text("\n".join(lines) + "\n", encoding="utf-8")
        written.append(str(p))
    return written


# ---------------------------------------------------------------- Simkl push

SIMKL_TO = {"completed": "completed", "in_progress": "watching", "planned": "plantowatch",
            "paused": "hold", "dropped": "dropped"}


def simkl_payloads(gaps: dict):
    add = {"movies": [], "shows": []}
    rate = {"movies": [], "shows": []}
    for g in gaps.get("simkl") or []:
        bucket = "movies" if g["medium"] == "movie" else "shows"
        ids = {k: v for k, v in g["ids"].items() if k in ("imdb", "tmdb", "mal", "tvdb", "simkl", "anilist")}
        if g["why"] == "missing":
            to = SIMKL_TO.get(g["status"])
            if g["medium"] == "movie" and to not in ("completed", "plantowatch", "dropped"):
                to = "plantowatch" if to != "completed" else to
            if to:
                add[bucket].append({"to": to, "title": g["title"], "year": g["year"], "ids": ids})
        # Only rate titles that already exist on Simkl as their own entry. A title Simkl does not have may be a
        # special it folds into a series, and rating it would overwrite the series' rating (it did, 2026-12-08).
        if g["rating"] and g["why"] == "rating missing":
            rate[bucket].append({"rating": max(1, min(10, int(round(g["rating"])))), "title": g["title"], "ids": ids})
    return add, rate


def push_simkl(apply=False, say=print):
    from connectors import http, simkl_token
    gaps = compute_gaps()
    add, rate = simkl_payloads(gaps)
    n_add = len(add["movies"]) + len(add["shows"])
    n_rate = len(rate["movies"]) + len(rate["shows"])
    say(f"Simkl would get {n_add} titles added and {n_rate} ratings filled in.")
    for b in ("movies", "shows"):
        for x in add[b][:15]:
            say(f"  + {x['title']} ({x['year'] or '?'}) -> {x['to']}")
    if n_add > 15:
        say(f"  ... and {n_add - 15} more")
    if not apply:
        say("Preview only. Nothing was sent. To write these to Simkl run:  sync.bat push-simkl --apply")
        return {"added": 0, "rated": 0, "preview": {"add": n_add, "rate": n_rate}}
    cfg = load_config()
    from connectors import simkl_cid
    cid = simkl_cid(cfg)
    token = simkl_token(cid)
    if not (cid and token):
        raise SystemExit("Simkl is not connected. Run  sync.bat simkl-login  first.")
    hdr = {"Authorization": f"Bearer {token}", "simkl-api-key": cid}
    log = {"at": now_iso(), "add": add, "rate": rate, "responses": []}
    if n_add:
        log["responses"].append(json.loads(http("https://api.simkl.com/sync/add-to-list", data=add, headers=hdr) or "{}"))
    if n_rate:
        log["responses"].append(json.loads(http("https://api.simkl.com/sync/ratings", data=rate, headers=hdr) or "{}"))
    save_json(DATA / "push-log" / f"simkl-{now_iso()[:19].replace(':', '')}.json", log)
    remember_folded(log)
    say("Sent to Simkl. A record of exactly what was sent is in data/push-log/.")
    return {"added": n_add, "rated": n_rate}


def remember_folded(log):
    """Record every title Simkl filed under a series, so the next gap check skips it."""
    for resp in log.get("responses", []):
        for bucket in ("shows", "movies"):
            added = (resp.get("added") or {}).get(bucket)
            for x in added if isinstance(added, list) else []:
                for k, v in (x.get("ids") or {}).items():
                    FOLDED.add(f"{k}:{v}")
            nf = (resp.get("not_found") or {}).get(bucket)
            for x in nf if isinstance(nf, list) else []:
                for k, v in (x.get("ids") or {}).items():
                    FOLDED.add(f"{k}:{v}")  # not in Simkl's database: nothing more to do there
    save_json(FOLDED_PATH, sorted(FOLDED))


# The four series ratings a push on 2026-12-08 overwrote, with the values they had before.
RESTORE_20261208 = [("shows", "The Haunting", 9), ("shows", "Steins;Gate", 10), ("shows", "Ichigo Marshmallow", 9),
                    ("shows", "Steins;Gate 0", 9)]


def restore_ratings(say=print):
    """Put back the series ratings that the 2026-12-08 push changed by mistake."""
    from connectors import http, simkl_token
    src = load_json(DATA / "sources" / "simkl.json", {}) or {}
    from connectors import simkl_cid
    cid = simkl_cid()
    token = simkl_token(cid)
    body = {"movies": [], "shows": []}
    for bucket, title, value in RESTORE_20261208:
        hit = next((i for i in src.get("items", []) if i["title"] == title and i["medium"] in ("tv", "anime")), None)
        if hit and hit["ids"].get("simkl"):
            body[bucket].append({"rating": value, "ids": {"simkl": int(hit["ids"]["simkl"])}})
            say(f"  {title}: back to {value}")
    hdr = {"Authorization": f"Bearer {token}", "simkl-api-key": cid}
    res = http("https://api.simkl.com/sync/ratings", data=body, headers=hdr)
    save_json(DATA / "push-log" / f"simkl-restore-{now_iso()[:19].replace(':', '')}.json", {"sent": body, "response": res})
    say("Done. Your original ratings are back on Simkl.")


# ---------------------------------------------------------------- one title, sent to Simkl when you change it here

SIMKL_LABEL = {"completed": "watched", "plantowatch": "on your plan", "watching": "watching", "hold": "on hold", "dropped": "dropped"}


def item_payload(it):
    """What to send to Simkl for one library item: (list name, status entry or None, rating entry or None, notes)."""
    if it["medium"] not in ("movie", "tv", "anime"):
        return None, None, None, ["Simkl only keeps films, series and anime."]
    bucket = "movies" if it["medium"] == "movie" else "shows"
    ids = {}
    for k in ("simkl", "imdb", "tmdb", "tvdb", "mal", "anilist"):
        v = it["ids"].get(k)
        if v:
            ids[k] = v if k == "imdb" else int(v) if str(v).isdigit() else v
    to = SIMKL_TO.get(it["status"])
    if it["medium"] == "movie" and to == "watching":
        to = "plantowatch"   # Simkl has no "watching" for a film
    entry = {"to": to, "title": it["title"], "year": it.get("year"), "ids": ids} if (to and ids) else None
    rate = None
    # A title Simkl files under a series (special, OVA) has no entry of its own: rating it would change the series' rating.
    if it.get("my_rating") is not None and ids.get("simkl"):
        rate = {"rating": max(1, min(10, int(round(it["my_rating"])))), "ids": {"simkl": ids["simkl"]}}
    notes = []
    if not ids:
        notes.append("No id Simkl could match.")
    if it.get("my_rating") is not None and not ids.get("simkl"):
        notes.append("Rating not sent: Simkl has no entry of its own for this title.")
    return bucket, entry, rate, notes


def push_item(item_id):
    from connectors import http, simkl_cid, simkl_token
    lib = load_json(LIBRARY, {}) or {}
    it = next((i for i in lib.get("items", []) if i["id"] == item_id), None)
    if not it:
        return {"ok": False, "why": "That title is not in the library."}
    bucket, entry, rate, notes = item_payload(it)
    if bucket is None:
        return {"ok": False, "skipped": True, "why": notes[0]}
    cid = simkl_cid()
    token = simkl_token(cid)
    if not token:
        return {"ok": False, "why": "Simkl is not connected."}
    hdr = {"Authorization": f"Bearer {token}", "simkl-api-key": cid}
    did = []
    sent = {}
    try:
        if entry:
            sent["add"] = {bucket: [entry]}
            http("https://api.simkl.com/sync/add-to-list", data=sent["add"], headers=hdr)
            did.append(SIMKL_LABEL.get(entry["to"], entry["to"]))
        if rate:
            sent["rate"] = {bucket: [rate]}
            http("https://api.simkl.com/sync/ratings", data=sent["rate"], headers=hdr)
            did.append(f"rated {rate['rating']}")
    except RuntimeError as e:
        return {"ok": False, "why": str(e)}
    save_json(DATA / "push-log" / f"simkl-item-{now_iso()[:19].replace(':', '')}.json", {"title": it["title"], "sent": sent})
    return {"ok": bool(did), "did": did, "notes": notes, "why": " ".join(notes) if not did else ""}
