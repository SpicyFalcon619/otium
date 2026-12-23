"""Your own layer: what you turned down, what is up next, your diary, your goals. One file, data/personal.json.

Nothing here comes from a site and nothing here is sent to one, so a sync can never change it.
"""
from __future__ import annotations

import copy
import threading
import uuid
from datetime import date

from core import DATA, load_json, now_iso, save_json

FILE = DATA / "personal.json"
LOCK = threading.RLock()
EMPTY = {"feedback": {}, "queue": [], "diary": [], "goals": {}, "daily": {}, "shown": [], "prefs": {}}
CARD = ("key", "medium", "title", "year", "poster", "alt_poster", "creator", "genres", "url", "source", "ids", "score")


def load():
    return {**copy.deepcopy(EMPTY), **(load_json(FILE, {}) or {})}


def turned_down(mine=None):
    """The keys of everything you said "not for me" to."""
    return {k for k, f in ((mine or load()).get("feedback") or {}).items() if f.get("v") == "no"}


def slim(card):
    return {k: card[k] for k in CARD if card.get(k)}


def log(what, medium, title, ref=None, note=None, n=None, day=None, poster=None):
    """One diary line. The same thing on the same day becomes one line that counts up."""
    with LOCK:
        me = load()
        day = day or date.today().isoformat()
        same = next((e for e in me["diary"] if e["date"] == day and e.get("ref") == ref and e["what"] == what and ref and n), None)
        if same:
            same["n"] = (same.get("n") or 1) + n
        else:
            me["diary"].insert(0, {k: v for k, v in {"id": uuid.uuid4().hex[:10], "date": day, "what": what, "medium": medium, "title": title, "ref": ref,
                                                     "note": note, "n": n, "poster": poster}.items() if v is not None})
        me["diary"].sort(key=lambda e: e["date"], reverse=True)
        save_json(FILE, me)
        return me


def set_daily(d):
    with LOCK:
        me = load()
        me["daily"] = d
        me["shown"] = (me["shown"] + [c["key"] for c in d["cards"]])[-120:]
        save_json(FILE, me)


def act(b):
    op = b.get("op")
    if op == "log":
        if not (b.get("title") or b.get("note")):
            raise ValueError("write something first")
        return log(b.get("what") or "note", b.get("medium"), b.get("title"), b.get("ref"), b.get("note"), None, b.get("date"), b.get("poster"))
    with LOCK:
        me = load()
        if op == "feedback":
            key, v = b["key"], b.get("v")
            if v in ("no", "yes"):
                c = b.get("card") or {}
                me["feedback"][key] = {"v": v, "title": c.get("title"), "medium": c.get("medium"), "genres": c.get("genres") or [], "at": now_iso()}
            else:
                me["feedback"].pop(key, None)
        elif op == "queue":                      # an entry is {"id": library id} or {"card": something from outside}
            e = {"id": b["id"]} if b.get("id") else {"card": slim(b["card"])}
            ref = e.get("id") or e["card"]["key"]
            me["queue"] = [q for q in me["queue"] if (q.get("id") or q["card"]["key"]) != ref]
            if b.get("to") != "out":
                at = b.get("to")
                me["queue"].insert(at if isinstance(at, int) and at >= 0 else len(me["queue"]), e)
        elif op == "goal":
            n = int(b.get("n") or 0)
            if n > 0:
                me["goals"][b["kind"]] = {"n": min(n, 9999), "year": date.today().year}
            else:
                me["goals"].pop(b["kind"], None)
        elif op == "unlog":
            me["diary"] = [e for e in me["diary"] if e["id"] != b["id"]]
        elif op == "pref":
            if b.get("k") not in ("adventure",):
                raise ValueError("unknown setting")
            me["prefs"][b["k"]] = b.get("v")
        else:
            raise ValueError("unknown action")
        save_json(FILE, me)
        return me
