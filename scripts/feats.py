"""What you did in a Steam game: achievements, how far you are, time played and what the game itself counts.

With a Steam key the whole list comes from Steam. Without one, the files the Steam app keeps on this PC are read; they know the names, the days
and how close you are to the next one, but not always the whole list. When both are there, both are used."""
from __future__ import annotations

import json
import re
import threading
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime

import connectors as C
from core import DATA, load_config, load_side, save_json

FOLDER = DATA / "cache" / "steam"
LISTS, SHARES, MINE = 30 * 86400, 7 * 86400, 120      # how long the list of a game, what others have, and what you have are believed
API = "https://api.steampowered.com/"
FIRST = 76561197960265728                              # a Steam account's long number is its short one plus this
LOCK = threading.Lock()


def _ask(path, **kw):
    """Steam's answer. A game that has none of what was asked for says 400."""
    try:
        return json.loads(C.http(API + path + "/?" + urllib.parse.urlencode(kw), timeout=12, retries=0))
    except RuntimeError as e:
        if "HTTP 400" in str(e):
            return {}
        raise


def _kept(app, name, age, ask, quick):
    """What is on this PC while it is new enough, or when Steam does not answer. Returns the value and why Steam did not give a new one."""
    f = FOLDER / f"{app}.json"
    old = (load_side(f, {}) or {}).get(name) or {}
    if quick or (old and time.time() - old["at"] < age) or ask is None:
        return old.get("v"), ""
    try:
        v = ask()
    except (RuntimeError, ValueError, OSError) as e:
        return old.get("v"), "private" if "HTTP 403" in str(e) else "away"
    with LOCK:
        save_json(f, {**(load_side(f, {}) or {}), name: {"at": time.time(), "v": v}})
    return v, ""


def _who(cfg):
    """(key, long number, short numbers on this PC) of the account you chose, or of the one Steam was last signed in with."""
    sc = cfg.get("steam") or {}
    sid, ids = str(sc.get("steamid64") or ""), [str(i) for i in sc.get("local_account_ids") or []]
    if not sid and not ids:
        ids = [a["id"] for a in C.steam_accounts()[:1]]
    if sid.isdigit() and not ids:
        ids = [str(int(sid) - FIRST)]
    if not sid and ids and ids[0].isdigit():
        sid = str(int(ids[0]) + FIRST)
    return sc.get("api_key"), sid, ids


def _list(key, app):
    g = (_ask("ISteamUserStats/GetSchemaForGame/v2", key=key, appid=app, l="english").get("game") or {}).get("availableGameStats") or {}
    return {"feats": [{"k": a["name"], "title": a.get("displayName"), "text": a.get("description"), "icon": a.get("icon"), "grey": a.get("icongray"), "hidden": bool(a.get("hidden"))} for a in g.get("achievements") or []],
            "stats": [[s["name"], s.get("displayName") or ""] for s in g.get("stats") or []]}


def _shares(app):
    got = (_ask("ISteamUserStats/GetGlobalAchievementPercentagesForApp/v2", gameid=app).get("achievementpercentages") or {}).get("achievements") or []
    return {a["name"]: round(float(a["percent"]), 1) for a in got}


def _mine(key, sid, app):
    got = (_ask("ISteamUserStats/GetPlayerAchievements/v1", key=key, steamid=sid, appid=app).get("playerstats") or {}).get("achievements") or []
    return {a["apiname"]: a.get("unlocktime") or 0 for a in got if a.get("achieved")}


def _counts(key, sid, app):
    got = (_ask("ISteamUserStats/GetUserStatsForGame/v2", key=key, steamid=sid, appid=app).get("playerstats") or {}).get("stats") or []
    return {s["name"]: s.get("value") or 0 for s in got}


def _here(ids, app):
    """What the Steam app on this PC has noted: (how many there are, the ones it names)."""
    total, feats = 0, {}
    for i in ids:
        try:
            doc = json.loads((C.STEAM_DIR / "userdata" / i / "config" / "librarycache" / f"{app}.json").read_text("utf-8"))
            d = next((v.get("data") or {} for k, v in doc if k == "achievements"), {})
        except (OSError, ValueError, TypeError, AttributeError):
            continue
        total = max(total, d.get("nTotal") or 0)
        for a in (a for part in ("vecHighlight", "vecUnachieved", "vecAchievedHidden") for a in d.get(part) or []):
            was = feats.get(a["strID"])
            if not was or a.get("bAchieved") and not was["done"]:
                feats[a["strID"]] = {"k": a["strID"], "title": a.get("strName"), "text": a.get("strDescription"), "icon": a.get("strImage"), "hidden": bool(a.get("bHidden")), "done": bool(a.get("bAchieved")),
                                     "at": a.get("rtUnlocked") or 0, "share": round(a.get("flAchieved") or 0, 1), "now": a.get("flCurrentProgress") or 0, "max": a.get("flMaxProgress") or 0}
    return total, feats


def when(ts):
    if not ts:
        return ""
    d = datetime.fromtimestamp(ts).date()
    n = (date.today() - d).days
    return "today" if n == 0 else "yesterday" if n == 1 else f"{d.day} {d:%B %Y}"


def number(v):
    return f"{v:,.0f}" if float(v).is_integer() or abs(v) >= 100 else f"{v:,.1f}"


def _says(label, name):
    """Whether a statistic has a name for people. Many games leave the programmer's own there. The time played stands above them, in hours."""
    return bool(label) and label != name and not re.search(r"_|[a-z][A-Z]|^[a-z]+\d*$|[{}#%]|[\u3040-\u9fff\uac00-\ud7af]", label) and not re.search(r"\b(?:time played|play ?time)\b", label, re.I)


def _time(it):
    """The hours and days of the last update of your library, as (number, what it is)."""
    ex, last = it.get("extra") or {}, ((it.get("dates") or {}).get("last") or "")[:10]
    out = []
    for h, what in ((ex.get("playtime_hours"), "played"), (ex.get("played_2_weeks_hours"), "in the last two weeks")):
        if h:
            v = f"{h:,.0f}" if h >= 10 else f"{h:g}"
            out.append((v, ("hour " if v == "1" else "hours ") + what))
    if len(last) == 10:
        d = date.fromisoformat(last)
        n = (date.today() - d).days
        out.append(("Today" if n <= 0 else "Yesterday" if n == 1 else f"{d.day} {d:%B}" if d.year == date.today().year else f"{d.day} {d:%b %Y}", "last played"))
    return out


def icon(url):
    """Steam's list still names the old place of its icons, where the ones of the last years are missing. The new place has them all."""
    m = re.search(r"/images/apps/(\d+/[^/?]+)$", url or "")
    return f"https://shared.steamstatic.com/community_assets/images/apps/{m[1]}" if m else url or None


def app_of(it):
    """The Steam number of a game you have there, or None."""
    app = (it.get("ids") or {}).get("steam") or (it.get("extra") or {}).get("steam_app")
    return int(app) if it["medium"] == "game" and str(app or "").isdigit() and any(s["name"] in ("steam", "steam_local") for s in it["sources"]) else None


def page(q, lib):
    """Your part of a Steam game. `quick` answers from this PC alone."""
    it = next((i for i in lib["items"] if i["id"] == q.get("id")), None)
    app = it and app_of(it)
    if not app:
        return {"none": True}
    key, sid, ids = _who(load_config())
    quick, online = bool(q.get("quick")), bool(key and sid)
    jobs = {"list": (LISTS, online and (lambda: _list(key, app))), "shares": (SHARES, lambda: _shares(app)), f"mine {sid}": (MINE, online and (lambda: _mine(key, sid, app))), f"counts {sid}": (MINE, online and (lambda: _counts(key, sid, app)))}
    with ThreadPoolExecutor(4) as ex:
        got = list(ex.map(lambda j: _kept(app, j[0], j[1][0], j[1][1] or None, quick), jobs.items()))
    (names, _), (shares, _), (mine, failed), (counts, _) = got
    total, here = _here(ids, app)
    unsure = mine is None and not total                 # nobody could say what you have: that is not the same as nothing
    names, shares, mine, counts = names or {}, shares or {}, mine or {}, counts or {}

    feats = {f["k"]: dict(f) for f in names.get("feats") or []}
    for k, h in here.items():
        f = feats.setdefault(k, {})
        for a, b in h.items():
            if a not in f or not f[a] and b:            # a hidden one has its text only here
                f[a] = b
    for k, f in feats.items():
        f["at"] = mine.get(k) or f.get("at") or 0
        f["done"] = k in mine or bool(f.get("done"))
        f["share"] = shares.get(k) or f.get("share") or 0
    done = sorted((f for f in feats.values() if f["done"]), key=lambda f: (-f["at"], f["share"]))
    left = [f for f in feats.values() if not f["done"]]
    open_ = sorted((f for f in left if not f.get("hidden")), key=lambda f: (-(f.get("now") or 0) / (f.get("max") or 1), -f["share"]))
    total = max(total, len(feats))

    def put(f):
        now, most = f.get("now") or 0, f.get("max") or 0
        return {"title": (f.get("title") or f["k"]).strip(), "text": (f.get("text") or "").strip(), "icon": icon(f.get("icon") if f["done"] else f.get("grey") or f.get("icon")), "done": f["done"], "when": when(f["at"]) if f["done"] else "",
                "share": f["share"], "part": now / most if not f["done"] and most > 1 and 0 < now <= most else 0, "steps": f"{number(now)} of {number(most)}" if not f["done"] and most > 1 and 0 < now <= most else ""}
    facts = _time(it)
    rare = min((f for f in done if f["share"] > 0), key=lambda f: f["share"], default=None)
    if rare and rare["share"] < 50 and len(done) > 2:
        facts.append((f"{rare['share']:g}%", f"of players have “{rare.get('title') or rare['k']}”, your rarest"))
    stats, seen = [], set()
    for name, label in names.get("stats") or []:
        label = " ".join(label.split())
        v = counts.get(name)
        if v and v > 0 and _says(label, name) and label.lower() not in seen:
            seen.add(label.lower())
            stats.append({"value": number(v), "label": label})
    if not total and not facts and not stats:
        return {"none": True}
    known = {**{f["k"]: f["share"] for f in feats.values()}, **shares}
    note = ""
    if total > len(feats) and not quick:
        note = f"The Steam app on this PC names {len(feats)} of the {total}. " + ("Steam itself did not answer just now." if failed else "Add your Steam key under Accounts to see them all." if not key else "")
    elif failed == "private" and total:
        note = "This game is marked as private on Steam, so Steam does not say what you have in it."
    elif failed and total:
        note = "Steam did not answer just now." + ("" if unsure else " This is what was known last.")
    return {"done": len(done), "total": total, "unsure": unsure and bool(total), "average": round(sum(known.values()) / 100) if total and len(known) >= total else 0, "hidden": len(left) - len(open_),
            "facts": [{"value": a, "label": b} for a, b in facts], "stats": stats, "feats": [put(f) for f in done + open_], "note": note.strip()}
