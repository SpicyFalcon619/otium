"""What is coming, what you left unfinished, and what is free: data/radar.json, rebuilt twice a day.

  events      the next episodes of series and anime you follow, plus films and games on the way that fit your taste
  unfinished  the next film of a set, or the next season of an anime, that you finished but never went on with
  free        games that cost nothing right now (given away by Epic Games or on Steam) and games on your list that are on sale
"""
from __future__ import annotations

import re
import threading
import time
from datetime import date, datetime, timedelta, timezone

import world as W
from core import DATA, LIBRARY, load_config, load_json, now_iso, save_json

FILE = DATA / "radar.json"
SETS = DATA / "cache" / "sets.json"
STATE = {"running": False}
EPIC = "https://store-site-backend-static.ak.epicgames.com/freeGamesPromotions?locale=en-US&country=US&allowCountries=US"
FOLLOW = ("in_progress", "completed", "planned", "paused")


def series(lib, key):
    """Next episode of every series you follow that is still running."""
    def one(it):
        d = W.tmdb_get(f"tv/{it['ids']['tmdb']}", key)
        nxt, last = d.get("next_episode_to_air"), d.get("last_episode_to_air") or {}
        out = {"id": it["id"], "ended": d.get("status") in ("Ended", "Canceled"), "aired": None}
        if last and d.get("seasons"):            # how many episodes are really out, so "behind" is honest
            out["aired"] = sum(s["episode_count"] for s in d["seasons"] if 0 < s["season_number"] < last["season_number"]) + last["episode_number"]
        if nxt and nxt.get("air_date"):
            out["event"] = {"date": nxt["air_date"], "kind": "tv", "id": it["id"], "title": it["title"], "sub": f"Season {nxt['season_number']}, episode {nxt['episode_number']}", "poster": it.get("poster"),
                            "yours": True, "first": nxt["episode_number"] == 1}
        return out
    todo = [i for i in lib["items"] if i["medium"] == "tv" and i["ids"].get("tmdb") and i["status"] in FOLLOW and not i.get("hidden")]
    return W._pmap(one, todo, 8)


AL_Q = """query($i:[Int]){Page(perPage:50){media(id_in:$i,type:ANIME){id status nextAiringEpisode{airingAt episode}
 relations{edges{relationType node{%s status nextAiringEpisode{airingAt episode}}}}}}}""" % W.AL_F


def anime(lib, have):
    items = {int(i["ids"]["anilist"]): i for i in lib["items"] if i["medium"] == "anime" and i["ids"].get("anilist") and i["status"] in FOLLOW}
    events, nexts, ids = [], [], list(items)
    for k in range(0, len(ids), 50):
        try:
            page = (W.al_query(AL_Q, {"i": ids[k:k + 50]}).get("Page") or {}).get("media") or []
        except (RuntimeError, ValueError) as e:
            W.STATE["errors"]["anilist calendar"] = str(e)[:80]
            continue
        for m in page:
            it, air = items[m["id"]], m.get("nextAiringEpisode")
            if air:
                events.append({"at": air["airingAt"], "date": datetime.fromtimestamp(air["airingAt"]).date().isoformat(), "kind": "anime", "id": it["id"], "title": it["title"],
                               "sub": f"Episode {air['episode']}", "poster": it.get("poster"), "yours": True, "first": air["episode"] == 1})
            if it["status"] != "completed":
                continue
            for e in m["relations"]["edges"]:
                n = e["node"]
                c = W.al_card(n) if e["relationType"] == "SEQUEL" and n.get("type") == "ANIME" else None
                if not c or have.find(c):
                    continue
                air, sd = n.get("nextAiringEpisode"), n.get("startDate") or {}
                c["after"], c["after_rating"] = it["title"], it.get("rating")
                if n["status"] in ("FINISHED", "RELEASING"):
                    nexts.append(c)
                if air or (n["status"] == "NOT_YET_RELEASED" and sd.get("year") and sd.get("month") and sd.get("day")):
                    d = datetime.fromtimestamp(air["airingAt"]).date() if air else date(sd["year"], sd["month"], sd["day"])
                    events.append({"at": air["airingAt"] if air else None, "date": d.isoformat(), "kind": "anime", "card": c, "title": c["title"], "sub": f"Follows {it['title']}",
                                   "poster": c["poster"], "yours": True, "first": True})
        time.sleep(2.1)
    return events, nexts


def film_sets(lib, have, key):
    """Films that belong to a series of films you started. Which set a film is in never changes, so that is remembered."""
    cache = load_json(SETS, {}) or {}
    done = [i for i in lib["items"] if i["medium"] == "movie" and i["status"] == "completed" and i["ids"].get("tmdb")]

    def which(it):
        c = W.tmdb_get(f"movie/{it['ids']['tmdb']}", key).get("belongs_to_collection")
        return it["ids"]["tmdb"], (c or {}).get("id") or 0
    for tid, cid in W._pmap(which, [i for i in done if i["ids"]["tmdb"] not in cache], 10):
        cache[tid] = cid
    save_json(SETS, cache)
    seen: dict = {}
    for i in done:
        if cache.get(i["ids"]["tmdb"]):
            seen.setdefault(cache[i["ids"]["tmdb"]], []).append(i)
    today, nexts, events = date.today().isoformat(), [], []

    def parts(cid):
        d = W.tmdb_get(f"collection/{cid}", key)
        return cid, d.get("name") or "", d.get("parts") or []
    for cid, name, films in W._pmap(parts, list(seen), 8):
        mine = seen[cid]
        for r in sorted(films, key=lambda r: r.get("release_date") or "9999"):
            c = W.tmdb_card(r, "movie")
            if not c or not c["poster"] or have.find(c):
                continue
            c["after"], c["set"] = max(mine, key=lambda i: i.get("rating") or 0)["title"], name.replace(" Collection", "")
            c["after_rating"] = max((i.get("rating") or 0 for i in mine), default=0) or None
            if c["date"] and c["date"] > today:
                events.append({"date": c["date"], "kind": "movie", "card": c, "title": c["title"], "sub": f"Next in {c['set']}", "poster": c["poster"], "yours": True, "first": True})
            elif c["date"] and c["votes"] >= 60:
                nexts.append(c)
    return events, nexts


def coming(lib, have, t, key):
    """Films and games on the way that you do not follow yet, best fit first."""
    out, now = [], date.today()
    if key:
        def page(p):
            return W.tmdb_get("discover/movie", key, primary_release_date__gte=now.isoformat(), primary_release_date__lte=(now + timedelta(days=150)).isoformat(),
                              sort_by="popularity.desc", with_release_type="2|3", page=p).get("results") or []
        cards = [W.tmdb_card(r, "movie") for part in W._pmap(page, [1, 2]) for r in part]
        cards = [c for c in cards if c and c["poster"] and c["date"] and c["date"] >= now.isoformat()]
        cards.sort(key=lambda c: -sum(t["aff"].get(g, 0) for g in c["genres"]) / max(1, len(c["genres"])))
        for c in cards[:20]:
            mine = have.find(c)
            out.append({"date": c["date"], "kind": "movie", "title": c["title"], "poster": c["poster"], "yours": bool(mine), "first": True,
                        "sub": "On your list" if mine else ", ".join(c["genres"][:3]) or "Film", **({"id": mine} if mine else {"card": c})})
    rows = W._get("https://store.steampowered.com/search/results/?filter=popularcomingsoon&json=1&count=40").get("items") or []
    ids = [m.group(1) for i in rows if (m := re.search(r"/apps/(\d+)/", i.get("logo") or ""))]
    games = [c for c in map(W.steam_card, W.steam_items(ids)) if c and c["poster"] and c.get("date") and c["date"] >= now.isoformat() and not have.find(c)]
    for c in sorted(games, key=lambda c: -W.score(c, t))[:10]:      # Steam's list is long; only the closest to what you play
        out.append({"date": c["date"], "kind": "game", "card": c, "title": c["title"], "sub": ", ".join(c["genres"][:3]) or "Game", "poster": c["poster"], "yours": False, "first": True})
    return out


GIFTS = "https://store.steampowered.com/search/results/?maxprice=free&specials=1&infinite=1&count=50"


def _utc(stamp):
    return datetime.fromtimestamp(int(stamp), timezone.utc).isoformat() if stamp else None


def steam_gifts(lib, have):
    """What Steam gives away to keep for a while: whole games, and extras for games you have. Not what is always free."""
    ids = dict.fromkeys(re.findall(r'data-ds-appid="(\d+)"', W._get(GIFTS).get("results_html") or ""))
    mine, out = {str(i["ids"]["steam"]): i for i in lib["items"] if i["medium"] == "game" and i["ids"].get("steam") and i["status"] != "planned"}, []
    for x in W.steam_items(ids) if ids else []:
        offer = x.get("best_purchase_option") or {}
        if not offer.get("is_free_to_keep") or not offer.get("free_to_keep_ends"):
            continue
        of = mine.get(str((x.get("related_items") or {}).get("parent_appid") or ""))
        c = W.steam_card({**x, "type": 0})
        if not c or x.get("type") != 0 and not of:
            continue
        out.append({"title": c["title"], "when": "now", "from": now_iso(), "until": _utc(offer["free_to_keep_ends"]), "store": "Steam", "overview": c.get("overview"), "poster": c["poster"], "wide": c["bd"] or c["alt_poster"],
                    "mystery": False, "url": c["url"], "have": have.find(c), "extra": of["title"] if x.get("type") != 0 else None})
    return out


def free_games(lib, have):
    now, out = datetime.now(timezone.utc), []
    els = (((W._get(EPIC).get("data") or {}).get("Catalog") or {}).get("searchStore") or {}).get("elements") or []
    for e in els:
        pro = e.get("promotions") or {}
        for when, key in (("now", "promotionalOffers"), ("next", "upcomingPromotionalOffers")):
            for o in [o for g in pro.get(key) or [] for o in g.get("promotionalOffers") or []]:
                a, b = (datetime.fromisoformat(o[k].replace("Z", "+00:00")) for k in ("startDate", "endDate"))
                if (o.get("discountSetting") or {}).get("discountPercentage") != 0 or b < now:
                    continue
                art = {i["type"]: i["url"] for i in e.get("keyImages") or []}
                slug = next((m.get("pageSlug") for m in (e.get("catalogNs") or {}).get("mappings") or []), None) or e.get("productSlug") or e.get("urlSlug")
                out.append({"title": e["title"], "when": when, "from": a.isoformat(), "until": b.isoformat(), "store": "Epic Games", "overview": W._short(e.get("description"), 160),
                            "poster": art.get("OfferImageTall") or art.get("Thumbnail"), "wide": art.get("OfferImageWide"), "mystery": "mystery game" in e["title"].lower(),
                            "url": f"https://store.epicgames.com/en-US/p/{slug}" if slug and "mystery" not in e["title"].lower() else "https://store.epicgames.com/en-US/free-games",
                            "have": have.find({"medium": "game", "title": e["title"], "ids": {}})})
    try:
        out += steam_gifts(lib, have)
    except (RuntimeError, ValueError, OSError) as e:
        W.STATE["errors"]["steam gifts"] = str(e)[:80]
    want = [i for i in lib["items"] if i["medium"] == "game" and i["status"] == "planned" and i["ids"].get("steam")]
    deals = []
    if want:
        by = {str(i["ids"]["steam"]): i for i in want}
        for x in W.steam_items(by):
            c = W.steam_card(x)
            if c and c.get("off"):
                it = by[c["ids"]["steam"]]
                deals.append({"id": it["id"], "title": it["title"], "off": c["off"], "price": c.get("price"), "url": c["url"], "poster": it.get("poster") or c["poster"],
                              "until": _utc(max((o.get("discount_end_date") or 0 for o in (x.get("best_purchase_option") or {}).get("active_discounts") or []), default=0))})
    return out, sorted(deals, key=lambda d: -d["off"])


def build(say=lambda s: None):
    if STATE["running"]:
        return None
    STATE["running"] = True
    try:
        lib, old = load_json(LIBRARY, {}) or {"items": []}, load_json(FILE, {}) or {}
        key = (load_config().get("tmdb") or {}).get("api_key")
        have, t = W.Have(lib), W.taste(lib)
        out = {"built": now_iso(), "at": time.time(), "free_at": old.get("free_at", 0), "events": [], "unfinished": [], "free": old.get("free", []), "deals": old.get("deals", []), "aired": old.get("aired", {}), "failed": []}
        steps = {"series": lambda: series(lib, key) if key else [], "anime": lambda: anime(lib, have), "sets": lambda: film_sets(lib, have, key) if key else ([], []),
                 "coming": lambda: coming(lib, have, t, key), "free": lambda: free_games(lib, have)}
        got = {}

        def run(n):
            try:
                got[n] = steps[n]()
            except Exception as e:              # each part stands alone
                out["failed"].append(n)
                say(f"  radar: {n} skipped ({e})")
        threads = [threading.Thread(target=run, args=(n,)) for n in steps]
        [x.start() for x in threads]
        [x.join() for x in threads]
        for r in got.get("series") or []:
            out["aired"][r["id"]] = {"n": r["aired"], "ended": r["ended"]}
            if r.get("event"):
                out["events"].append({**r["event"], "of": "series"})
        for part in ("anime", "sets"):
            ev, nx = got.get(part) or ([], [])
            out["events"] += [{**e, "of": part} for e in ev]
            out["unfinished"] += [{**c, "of": part} for c in nx]
        out["events"] += [{**e, "of": "coming"} for e in got.get("coming") or []]
        for k in ("events", "unfinished"):           # a site that is out of reach does not empty the calendar
            out[k] += [e for e in old.get(k) or [] if e.get("of") in out["failed"] and (k != "events" or e["date"] >= date.today().isoformat())]
        if out["failed"]:
            out["at"] -= 11 * 3600                  # and is asked again in an hour
        if got.get("free"):
            (out["free"], out["deals"]), out["free_at"] = got["free"], time.time()
        seen, uniq = set(), []
        for e in sorted(out["events"], key=lambda e: (e["date"], not e["yours"])):
            k = (e.get("id") or e["card"]["key"])
            if k not in seen:
                seen.add(k)
                uniq.append(e)
        out["events"] = uniq
        once: dict = {}
        for c in sorted(out["unfinished"], key=lambda c: c.get("date") or str(c.get("year") or 9999)):
            once.setdefault(c["key"], c)
        # only the next step of each set, best loved first
        step: dict = {}
        for c in once.values():
            step.setdefault(c.get("set") or c["after"], c)
        out["unfinished"] = sorted(step.values(), key=lambda c: (-(c.get("after_rating") or 0), -(c.get("score") or 0)))[:60]
        save_json(FILE, out)
        say(f"  radar: {len(out['events'])} dates, {len(out['unfinished'])} unfinished sets, {len(out['free'])} free games")
        return out
    finally:
        STATE["running"] = False


def fresh_free(lib, every=3 * 3600):
    """What is given away changes at an hour of its own, not twice a day: asked again every three hours, and as soon as the next gift begins."""
    d, now = load_json(FILE, {}) or {}, datetime.now(timezone.utc).isoformat()
    begun = any(f["when"] == "next" and f["from"] <= now for f in d.get("free") or [])
    if STATE["running"] or time.time() - d.get("free_at", 0) < (600 if begun else every):
        return
    free, deals = free_games(lib, W.Have(lib))
    d = load_json(FILE, {}) or {}
    if d:
        save_json(FILE, {**d, "free": free, "deals": deals, "free_at": time.time()})


def stale():
    d = load_json(FILE, {}) or {}
    return time.time() - d.get("at", 0) > 12 * 3600 or (d.get("built") or "")[:10] != now_iso()[:10]


def refresh_async():
    if not STATE["running"]:
        threading.Thread(target=build, daemon=True).start()
