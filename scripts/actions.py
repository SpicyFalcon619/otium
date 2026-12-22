"""Everything you can do to a title: add it, change it, count an episode, take it out. One place, so the app and the web page agree."""
from __future__ import annotations

import secrets
import threading
from datetime import date

import catalog
import me
import world
from core import LIBRARY, MANUAL, OVERRIDES, build_library, load_json, make_item, now_iso, save_json, stable_id

LOCK = threading.RLock()


def library():
    return load_json(LIBRARY, None) or build_library()


def item(ref):
    return next((i for i in library()["items"] if i["id"] == ref), None)


def add(b):
    """Put a title in the library by hand. Returns the answer and its HTTP code."""
    with LOCK:
        doc = load_json(MANUAL, None) or {"source": "manual", "items": []}
        ids = {k: v for k, v in (b.get("ids") or {}).items() if v}
        if ids.get("wikidata") and len(ids) == 1:          # its numbers on the other sites, so it can be sent there too
            try:
                ids.update(catalog.wiki_ids(ids["wikidata"]))
            except (RuntimeError, ValueError):
                pass
        there = world.Have(library()).find({"medium": b.get("medium", "movie"), "title": b.get("title") or "", "year": b.get("year"), "ids": ids, "creator": b.get("creator")})
        if there:
            return {"ok": True, "id": there, "already": True}, 200
        scored = {"TMDB": "tmdb_score", "Steam": "steam_score", "AniList": "public_score"}.get(b.get("source"))
        crowd = {scored: round(b["score"] * 10) if scored == "public_score" else b["score"]} if scored and b.get("score") else {}
        it = make_item("manual", medium=b.get("medium", "movie"), title=b.get("title"), year=b.get("year"), status=b.get("status", "planned"), rating=b.get("rating"), ids=ids,
                       creator=b.get("creator"), genres=b.get("genres") or [], poster=b.get("poster"), url=b.get("url"), dates={"added": now_iso()[:10]},
                       progress={"done": 0, "total": b.get("eps"), "unit": "chapters" if b.get("medium") == "manga" else "episodes"} if b.get("medium") in ("tv", "anime", "manga") else None,
                       extra={"platform": b.get("platform"), "overview": b.get("overview"), "backdrop": b.get("bd"), "album": b.get("album"), **crowd})
        if not it["title"]:
            return {"error": "a title is needed"}, 400
        it["uid"] = secrets.token_hex(6)         # so "Undo" can take back exactly this one
        doc["items"].append(it)
        doc.update(retrieved=now_iso(), count=len(doc["items"]))
        save_json(MANUAL, doc)
        lib = build_library()
        return {"ok": True, "count": lib["count"], "id": stable_id(it), "uid": it["uid"]}, 200


def take_back(uid):
    with LOCK:
        doc = load_json(MANUAL, None) or {"source": "manual", "items": []}
        kept = [i for i in doc["items"] if not uid or i.get("uid") != uid]
        gone = len(doc["items"]) - len(kept)
        doc.update(items=kept, count=len(kept))
        save_json(MANUAL, doc)
        build_library()
        return bool(gone)


def change(ref, fields, keys=()):
    """Your own edit. It is kept apart from what the sites say, so an update never overwrites it."""
    with LOCK:
        ov = load_json(OVERRIDES, {}) or {}
        was = item(ref)
        cur = ov.get(ref, {"keys": [], "fields": {}})
        if was and fields.get("status") == "completed" and was["status"] in ("in_progress", "planned", "paused"):
            fields = {**fields, "dates": {**(cur["fields"].get("dates") or {}), "finished": date.today().isoformat()}}
            me.log("finished", was["medium"], was["title"], ref=was["id"], poster=was.get("poster"))
        cur["keys"] = sorted(set(cur["keys"]) | set(keys or (was or {}).get("keys") or []))
        cur["fields"].update(fields)
        cur["updated"] = now_iso()
        ov[ref] = cur
        save_json(OVERRIDES, ov)
        lib = build_library()
        return next((i for i in lib["items"] if i["id"] == ref or set(i["keys"]) & set(cur["keys"])), None)


def step(ref, by):
    """One more episode or chapter. Reaching the end finishes the title."""
    with LOCK:
        it = item(ref)
        p = (it or {}).get("progress") or {}
        if not it or p.get("unit") not in ("episodes", "chapters"):
            return {"error": "nothing to count here"}
        done = max(0, (p.get("done") or 0) + by)
        if p.get("total"):
            done = min(done, p["total"])
        ov = load_json(OVERRIDES, {}) or {}
        cur = ov.get(it["id"], {"keys": [], "fields": {}})
        cur["keys"] = sorted(set(cur["keys"]) | set(it["keys"]))
        cur["fields"]["progress"] = {"done": done, "total": p.get("total"), "unit": p["unit"], **({"bump": True} if by > 0 else {})}
        end = bool(p.get("total")) and done >= p["total"]
        if end:
            cur["fields"].update(status="completed", dates={**(cur["fields"].get("dates") or {}), "finished": date.today().isoformat()})
        elif it["status"] != "in_progress":
            cur["fields"]["status"] = "in_progress"
        cur["updated"] = now_iso()
        ov[it["id"]] = cur
        save_json(OVERRIDES, ov)
        if by > 0 and done > (p.get("done") or 0):
            me.log("finished" if end else p["unit"], it["medium"], it["title"], ref=it["id"], n=None if end else by, poster=it.get("poster"))
        build_library()
        return {"ok": True, "done": done, "finished": end}


def remove(ref):
    """Out of the library: a title you added here is deleted, one that comes from a site is only hidden, never touched on the site."""
    with LOCK:
        it = item(ref)
        if not it:
            return {"error": "that title is not in the library"}
        only = {s["name"] for s in it["sources"]} == {"manual"}
        if only:
            doc = load_json(MANUAL, None) or {"items": []}
            doc["items"] = [i for i in doc["items"] if stable_id(i) != ref]
            doc["count"] = len(doc["items"])
            save_json(MANUAL, doc)
            ov = load_json(OVERRIDES, {}) or {}
            ov.pop(ref, None)
            save_json(OVERRIDES, ov)
            build_library()
        else:
            change(ref, {"hidden": True})
        return {"ok": True, "hidden": not only}


def do(b, find, after=None):
    """One request from the app. `find` returns the full card behind a key, `after(id)` sends the result to the sites you switched on."""
    op, ref, key, uid = b.get("op"), b.get("id"), b.get("key"), None
    if op == "no":
        me.act({"op": "feedback", "key": key, "v": "no", "card": find(key) or {}})
        return {"ok": True}
    if op == "forget":                           # undo "not for me"
        me.act({"op": "feedback", "key": key})
        return {"ok": True}
    if op == "undo":
        me.act({"op": "feedback", "key": key})
        return {"ok": take_back(b.get("uid") or "-")}
    if op == "remove":
        return remove(ref)
    if op == "restore":
        return {"ok": bool(change(ref, {"hidden": False}))}
    if not ref:
        card = find(key)
        if not card:
            return {"error": "that title is no longer on the list"}
        status = b.get("status") or ("saved" if card["medium"] == "music" else "planned" if op == "add" else "in_progress" if op == "step" else "completed")
        out, code = add({**card, "status": status})
        if code != 200:
            return out
        ref, uid = out["id"], out.get("uid")
        if op == "add" and out.get("already"):
            return {"ok": True, "id": ref, "already": True}
        me.act({"op": "feedback", "key": card["key"], "v": "yes", "card": card})
    if op == "step":
        out = step(ref, int(b.get("by") or 1))
    else:
        fields = {k: b[k] for k in ("status", "favorite", "notes") if b.get(k) is not None}
        if b.get("rating") is not None:
            fields["my_rating"] = max(0, min(10, float(b["rating"]))) or None
            it = item(ref)
            if fields["my_rating"] and it and it["status"] in ("planned", "unknown") and it["medium"] not in ("game", "music"):
                fields["status"] = "completed"   # a rating says you have seen it
        if fields and not (uid and set(fields) == {"status"}):
            got = change(ref, fields)
            ref = got["id"] if got else ref
        out = {"ok": True}
    if after and out.get("ok"):
        after(ref)
    return {**out, "id": ref, **({"uid": uid} if uid else {})}
