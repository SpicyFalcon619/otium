"""What is worth telling you: games given away, sales on your wishlist, new episodes, release days, new albums and a few more. Off until it is switched on.

Kept in data/notices.json: the last messages, what has been told already (nothing is told twice), and what was known at the last look (dates, prices, services),
because "it has a date now" can only be said by somebody who remembers that it had none. The first look at anything only remembers: what is old news then stays unsaid.

`check` looks, and gives back what the window should show now. Several at once become one message, and at night it waits.
"""
from __future__ import annotations

import hashlib
import os
import re
import threading
import time
import urllib.parse
from collections import Counter
from datetime import date, datetime, timedelta, timezone

import accounts
import images
import lookup
import prefs
import radar
import shelves as S
import world as W
from core import DATA, LIBRARY, load_config, load_json, norm_title, save_json

FILE = DATA / "notices.json"
PICTURES = DATA / "cache" / "notices"              # Windows wants a file with a proper name, and not too large
LOCK, LOOKING = threading.Lock(), threading.Lock()
CLOSED = bool(os.environ.get("OTIUM_NEWS"))         # started by Windows for a moment, without a window
DAY, KEEP, LATE = 24 * 3600, 120, 3                 # a message is kept 60 days, and shown up to three days late
FOLLOWED = ("in_progress", "completed")
KIND = {k: of for k, _, _, of in prefs.TELL}
MANY = {"free": "{n} games are free to keep", "deals": "{n} games on your wishlist are on sale", "episodes": "{n} new episodes", "releases": "{n} release days", "home": "{n} titles to watch at home",
        "sequels": "{n} new seasons and films to look forward to", "music": "{n} new albums", "marks": "{n} milestones"}
RESOLD = re.compile(r"\bchannel$|^(?:youtube tv|fubo ?tv|philo|sling tv|hulu live tv|tbs|tnt|tru ?tv)$", re.I)       # the same service sold by another shop, and television over the internet
MARKS = (25, 50, 100, 150, 200, 250, 300, 400, 500, 750, 1000, 1500, 2000, 3000, 5000)
COUNTED = {"movie": ("film", "films"), "tv": ("series", "series"), "anime": ("anime", "anime"), "game": ("game", "games"), "book": ("book", "books"), "manga": ("manga", "manga")}


# ------------------------------------------------------------------ words

def _local(iso):
    return datetime.fromisoformat(iso).astimezone().replace(tzinfo=None)


def _day(d, now):
    """How somebody would say this day: today, tomorrow, Friday, 5 March, 5 March 2028."""
    n = (d - now.date()).days
    return {-1: "yesterday", 0: "today", 1: "tomorrow"}.get(n) or (f"{d:%A}" if 1 < n < 7 else f"{d.day} {d:%B}" + (f" {d.year}" if d.year != now.year else ""))


def _until(t, now):
    if t.date() == now.date():
        return f"{t:%H:%M} today"
    return f"{_day(t.date(), now)} at {t:%H:%M}" if t - now < timedelta(days=7) else _day(t.date(), now)


def _names(titles, most=2):
    titles, rest = titles[:most], len(titles) - most
    return ", ".join(titles) + f" and {rest} more" if rest > 0 else " and ".join(titles)


def _made(key, kind, medium, title, text, **more):
    return {"key": key, "id": hashlib.sha1(key.encode()).hexdigest()[:12], "kind": kind, "medium": medium, "title": title, "text": text, **{k: v for k, v in more.items() if v}}


def _of(it):
    """A title in the library, with the cover it wears everywhere else."""
    t = S.from_item(it)
    return {"ref": it["id"], "poster": t.get("poster"), "wide": t.get("wide") or t.get("back")}


def _card(c):
    return {"card": c["key"], "poster": c.get("poster") or c.get("alt_poster"), "wide": c.get("bd")}


# ------------------------------------------------------------------ what there is to say. Each looks at what is known and touches nothing.

def free(rows, told, now):
    for f in rows or []:
        a, b = _local(f["from"]), _local(f["until"])
        if f.get("mystery") or f.get("have") or not (a <= now or f["when"] == "now") or now >= b:
            continue
        what = f"{f['store']}:{f['title']}:{f['until'][:10]}"
        more = {"url": f["url"], "poster": f.get("poster"), "wide": f.get("wide"), "until": f["until"]}
        about = f"An extra for {f['extra']}, which you have. " if f.get("extra") else ""
        yield _made("free:" + what, "free", "game", f"{f['title']} is free to keep", f"{about}Free on {'the Epic Games Store' if f['store'] == 'Epic Games' else f['store']} until {_until(b, now)}.", **more)
        before = told.get("free:" + what)
        if b - now < timedelta(hours=24) and before and now - datetime.fromisoformat(before) > timedelta(hours=24):
            yield _made("last:" + what, "free", "game", f"Last chance for {f['title']}", f"Free on {f['store']} until {_until(b, now)}. If you already have it, there is nothing to do.", **more)


def deals(rows, by, best, cut, now):
    """One for each game and each sale, and again only if it gets cheaper. `best` is the most that was ever off before this sale."""
    big = Counter(d["until"] for d in rows or [] if d.get("until"))
    for d in rows or []:
        if d["off"] < cut or d["id"] not in by:
            continue
        end = _local(d["until"]) if d.get("until") else None
        if end and end <= now:
            continue
        was = best.get(d["id"])
        yield _made(f"deal:{d['id']}:{(d.get('until') or now.isoformat())[:7 if not end else 10]}:{d['off']}", "deals", "game", f"{d['title']} is {d['off']}% off",
                    "On Steam" + (f" until {_until(end, now)}" if end else "") + (". The most it has been off since Otium keeps an eye on it." if was and d["off"] > was else "."), **_of(by[d["id"]]), until=d.get("until"), short=f"{d['title']} {d['off']}%")
    for until, n in big.items():
        end, good = _local(until), [d for d in rows if d.get("until") == until and d["off"] >= cut]
        if n >= 5 and good and timedelta() < end - now < timedelta(hours=24):
            yield _made(f"saleend:{until[:10]}", "deals", "game", "The sale on Steam is about to end", f"{_names([d['title'] for d in good])} {'is' if len(good) == 1 else 'are'} still at least {cut}% off, until {_until(end, now)}.", go="game", until=until)


def _step(sub):
    """"Season 3, episode 1" is the start of something."""
    a, _, b = (sub or "").partition(", ")
    return a if a.startswith("Season ") and b == "episode 1" else None


def calendar(events, by, now):
    """Days from the calendar of the app: episodes, new seasons, the next film of a set."""
    for e in events:
        d, it, c = date.fromisoformat(e["date"]), by.get(e.get("id")), e.get("card")
        at = datetime.fromtimestamp(e["at"]) if e.get("at") else None
        out, fresh = (at <= now if at else d <= now.date()), (now.date() - d).days <= LATE
        if it and it["medium"] in ("tv", "anime") and it["status"] in FOLLOWED:
            new = _step(e["sub"])
            if out and fresh:
                yield _made(f"ep:{it['id']}:{e['sub']}", "episodes", it["medium"], f"{it['title']}{': ' + new.lower() + ' begins' if new else ''}",
                            (f"{new} begins {_day(d, now)}." if new and d >= now.date() else f"{new} began {_day(d, now)}." if new else f"{e['sub']} is out." if at else f"{e['sub']} comes out today." if d == now.date() else f"{e['sub']} came out {_day(d, now)}."),
                            **_of(it), short=it["title"])
            elif not out and new and new != "Season 1" and (it["status"] == "in_progress" or (it.get("rating") or 0) >= 7 or it.get("favorite")):
                yield _made(f"season:{it['id']}:{new}", "sequels", it["medium"], f"{it['title']} comes back", f"{new} begins {'on ' if _day(d, now)[0].isupper() or _day(d, now)[0].isdigit() else ''}{_day(d, now)}.", **_of(it), short=it["title"])
        elif c and e.get("yours") and (e.get("sub") or "").startswith(("Next in ", "Follows ")) and (c.get("after_rating") or 0) >= 7:
            say, medium = _day(d, now), c["medium"]
            after = f"It follows {c['after']}, which you gave {c['after_rating']:g}."
            if out and fresh:
                yield _made(f"nextout:{c['key']}", "sequels", medium, f"{e['title']} is out", after, **_card(c), short=e["title"])
            elif not out:
                yield _made(f"next:{c['key']}", "sequels", medium, f"{e['title']} comes {'on ' if say[0].isupper() or say[0].isdigit() else ''}{say}", after, **_card(c), short=e["title"])


def days(known, was, by, now):
    """The titles on your list: a first date, another date, the day itself, and the day they can be watched at home."""
    for ref, k in known.items():
        it, old = by.get(ref), was.get(ref)
        if not it:
            continue
        base, name, medium = {**_of(it), "short": it["title"]}, it["title"], it["medium"]
        d = date.fromisoformat(k["date"]) if k.get("date") else None
        if d and d > now.date() and old is not None and k["date"] != old.get("date"):
            before = old.get("date")
            if not before:
                yield _made(f"dated:{ref}:{k['date']}", "releases", medium, f"{name} has a date", f"It comes out {'on ' if d - now.date() >= timedelta(2) else ''}{_day(d, now)}.", **base)
            elif abs((date.fromisoformat(before) - d).days) >= 7:
                yield _made(f"dated:{ref}:{k['date']}", "releases", medium, f"{name} comes {'later' if k['date'] > before else 'sooner'}", f"The new date is {_day(d, now)}. It was {_day(date.fromisoformat(before), now)}.", **base)
        if d and 0 <= (now.date() - d).days <= LATE and (not k.get("at") or datetime.fromtimestamp(k["at"]) <= now):
            text = "It is on your wishlist, and on Steam from today." if medium == "game" and k.get("at") and d == now.date() else f"It came out {_day(d, now)}." if d < now.date() else "It comes out today." if medium != "movie" else "In cinemas from today." if k.get("here") else "In cinemas from today. Where you live it may be another day."
            yield _made(f"out:{ref}", "releases", medium, f"{name} is out", text, **base)
        h = date.fromisoformat(k["home"]) if k.get("home") else None
        if h and 0 <= (now.date() - h).days <= LATE:
            yield _made(f"home:{ref}", "home", medium, f"{name} can be watched at home", f"To rent or buy, {'from today' if h == now.date() else 'since ' + _day(h, now)}.", **base)
        new = [p for p in k.get("on") or [] if p not in (old.get("on") or [])] if old is not None and k.get("on") else []
        if new:
            yield _made(f"on:{ref}:{new[0]}", "home", medium, f"{name} is on {_names(new)}", "It is on your plan.", **base)


def albums(rows, now):
    for a in rows or []:
        d = date.fromisoformat(a["date"])
        if 0 <= (now.date() - d).days <= 14:
            yield _made(f"album:{a['id']}", "music", "music", f"{a['title']}, new from {a['artist']}", f"{'An EP' if a['type'] == 'ep' else 'An album'}, out {'since ' if d < now.date() else ''}{_day(d, now)}.", card=f"album-{a['id']}", poster=a["cover"], short=f"{a['artist']}: {a['title']}")


def marks(items, was, now):
    """Round numbers you reached yourself. A long list brought in from a site passes many at once and is no milestone."""
    for m, n in _counts(items).items():
        before = was.get(m)
        if before is None or not 0 < n - before <= 20:
            continue
        got = max((x for x in MARKS if before < x <= n), default=0)
        if got:
            yield _made(f"mark:{m}:{got}", "marks", m, f"{got:,} {COUNTED[m][1]}", f"That many {COUNTED[m][1]} finished. See what they say about you.", go="profile")


def year(items, now):
    """In the last days of December, and the first of January."""
    if not (now.month == 12 and now.day >= 28 or now.month == 1 and now.day <= 10):
        return
    y = now.year if now.month == 12 else now.year - 1
    n = Counter(i["medium"] for i in items if i["medium"] in COUNTED and i["status"] == "completed" and ((i.get("dates") or {}).get("finished") or "").startswith(str(y)))
    if sum(n.values()) >= 5:
        yield _made(f"year:{y}", "marks", None, f"Your {y}", f"You finished {_and([f'{x} {COUNTED[m][x != 1]}' for m, x in n.most_common()])}.", go="profile")


def _and(parts):
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def _counts(items):
    n = Counter(i["medium"] for i in items if i["status"] == "completed")
    return {m: n[m] for m in COUNTED}


# ------------------------------------------------------------------ looking things up, once a day

def screen(items, key):
    """Planned films and series: the day in the cinema, the day at home, and the services that have it, all for the country Windows is set to."""
    code = lookup.home_region()[0]

    def one(it):
        kind = it["medium"]
        d = W.tmdb_get(f"{kind}/{it['ids']['tmdb']}", key, append_to_response="watch/providers" + (",release_dates" if kind == "movie" else ""))
        here = ((d.get("watch/providers") or {}).get("results") or {}).get(code) or {}
        out = {"on": sorted({p["provider_name"] for k in ("flatrate", "free") for p in here.get(k) or [] if not RESOLD.search(p["provider_name"])})}
        if kind == "movie":
            when = {}
            for r in (d.get("release_dates") or {}).get("results") or []:
                for x in r.get("release_dates") or []:
                    if x.get("release_date"):
                        when.setdefault((r["iso_3166_1"], x.get("type")), []).append(x["release_date"][:10])
            first = lambda *types: min((x for t in types for x in when.get((code, t), [])), default=None)
            out.update(date=first(3, 2) or d.get("release_date") or None, here=bool(first(3, 2)), home=first(4) or min(when.get(("US", 4), []), default=None))
        return it["id"], out
    return dict(W._pmap(one, items[:200], 6))


def shop(items):
    """Planned games on Steam: a day only when the studio has named one, not "next year"."""
    by, out = {str(i["ids"]["steam"]): i["id"] for i in items}, {}
    for x in W.steam_items(by) if by else []:
        r = x.get("release") or {}
        at = r.get("steam_release_date") if not r.get("is_coming_soon") or r.get("coming_soon_display") == "date_full" else None
        out[by[str(x["appid"])]] = {"date": datetime.fromtimestamp(at).date().isoformat() if at else None, "at": at}
    return out


def records(items, ids):
    """The last albums of the artists you play most. `ids` remembers which number each has on Deezer."""
    plays = Counter()
    for i in items:
        for a in filter(None, (i.get("creator") or "").split(", ")):
            plays[a] += (i["extra"].get("listens") or 0) + 2 * bool(i["extra"].get("liked"))
    top = [a for a, n in plays.most_common(20) if n >= 4]
    for a in top:
        if a not in ids:
            hit = (W.dz("search/artist?" + urllib.parse.urlencode({"q": a, "limit": 1})).get("data") or [None])[0]
            ids[a] = hit["id"] if hit and norm_title(hit["name"]) == norm_title(a) else 0
    since = (date.today() - timedelta(days=30)).isoformat()

    def one(a):
        return [{"id": x["id"], "title": x["title"], "artist": a, "type": x["record_type"], "date": x["release_date"], "cover": x.get("cover_xl") or x.get("cover_big")} for x in W.dz(f"artist/{ids[a]}/albums?limit=100").get("data") or []
                if x.get("record_type") in ("album", "ep") and since <= (x.get("release_date") or "") <= date.today().isoformat()]
    out = {}
    for part in W._pmap(one, [a for a in top if ids.get(a)], 4):
        for x in part:
            out.setdefault((x["artist"], norm_title(x["title"])), x)            # the clean and the explicit one are one album
    return list(out.values())


# ------------------------------------------------------------------ keeping, looking, telling

def _state():
    s = load_json(FILE, {}) or {}
    return {"list": [], "told": {}, "first": {}, "known": {}, "best": {}, "counts": {}, "ahead": {}, "albums": [], "artists": {}, "daily": 0, **s}


def _wanted(kinds, cfg):
    """The kinds that are switched on and have a section that is in use."""
    mine = prefs.kinds(cfg)
    return [k for k in KIND if kinds[k] and (not KIND[k] or set(KIND[k]) & set(mine))]


def look(s, lib, cfg, now):
    """Asks the sites. What cannot be reached keeps its last answer and is asked again in an hour."""
    want, key, failed = _wanted(prefs.tell(cfg), cfg), (cfg.get("tmdb") or {}).get("api_key"), False
    if set(want) & {"free", "deals", "episodes", "sequels"}:
        if radar.stale():
            radar.build()
        try:
            radar.fresh_free(lib)
        except (RuntimeError, ValueError, OSError):
            failed = True
    if time.time() - s["daily"] < DAY - 3600 and s.get("asked") == sorted(want):
        return
    plan = [i for i in lib["items"] if i["status"] == "planned" and not i.get("hidden")]
    jobs = {}
    if key and set(want) & {"releases", "home"}:
        jobs["screen"] = lambda: screen([i for i in plan if i["medium"] in ("movie", "tv") and i["ids"].get("tmdb")], key)
    if "releases" in want:
        jobs["shop"] = lambda: shop([i for i in plan if i["medium"] == "game" and i["ids"].get("steam")])
    if "music" in want:
        jobs["albums"] = lambda: records([i for i in lib["items"] if i["medium"] == "music"], s["artists"])
    for name, job in jobs.items():
        try:
            s.setdefault("got", {})[name] = job()
        except Exception as e:                      # one site that is down does not hold back the others
            failed = True
            W.STATE["errors"]["notices " + name] = str(e)[:80]
    s["daily"], s["asked"] = time.time() - (DAY - 2 * 3600 if failed else 0), sorted(want)


def weigh(s, lib, cal, cfg, now):
    """Puts what is new into the list. Changes only `s`."""
    want, by, got = _wanted(prefs.tell(cfg), cfg), {i["id"]: i for i in lib["items"]}, s.get("got") or {}
    mine, cut = set(prefs.kinds(cfg)), prefs.tell(cfg)["cut"]
    known = {**(got.get("shop") or {}), **(got.get("screen") or {})}
    # Days that were in the calendar are remembered, because it only ever holds the next one: an episode of last night is gone from it this morning.
    now_there = {f"{e.get('id') or e['card']['key']}:{e.get('sub')}": e for e in cal.get("events") or []}
    s["ahead"] = {**{k: e for k, e in s["ahead"].items() if (now.date() - timedelta(days=LATE)).isoformat() <= e["date"] <= now.date().isoformat()}, **now_there}
    found = {"free": lambda: free(cal.get("free"), s["told"], now), "deals": lambda: deals(cal.get("deals"), by, s["best"], cut, now), "calendar": lambda: calendar(s["ahead"].values(), by, now),
             "days": lambda: days(known, s["known"], by, now), "music": lambda: albums(got.get("albums"), now), "marks": lambda: marks(lib["items"], s["counts"], now), "year": lambda: year(lib["items"], now)}
    needs = {"free": {"free"}, "deals": {"deals"}, "calendar": {"episodes", "sequels"}, "days": {"releases", "home"}, "music": {"music"}, "marks": {"marks"}, "year": {"marks"}}
    ready = {"free": "free" in cal, "deals": "deals" in cal, "calendar": bool(cal.get("events")), "days": bool(known), "music": "albums" in got}
    stamp, listed = now.isoformat(timespec="seconds"), {n["key"] for n in s["list"]}
    for name, find in found.items():
        for kind in needs[name] - set(want):
            s["first"].pop(kind, None)              # switched off: when it comes back, it starts with a first look again
        on = needs[name] & set(want)
        if not on or not ready.get(name, True):
            continue
        for n in list(find()):
            if n["key"] in s["told"] or n["kind"] not in on or n["medium"] and n["medium"] not in mine:
                continue
            s["told"][n["key"]] = stamp
            first = n["kind"] not in s["first"] and name not in ("free", "year") and not n["key"].startswith("ep:")
            just = name == "days" and n["ref"] not in s["known"]            # put on your list a moment ago: you know
            if first and n["kind"] != "deals" or just or n["key"] in listed:
                continue
            s["list"].insert(0, {**n, "at": stamp, "read": first, "shown": first})
        for kind in on:
            s["first"].setdefault(kind, stamp)
    s["known"] = {**{k: v for k, v in s["known"].items() if k in by}, **known}
    s["counts"] = _counts(lib["items"])
    for d in cal.get("deals") or []:                # what a sale that is over had to offer is what the next one has to beat
        s.setdefault("sale", {})[d["id"]] = {"off": max(d["off"], ((s.get("sale") or {}).get(d["id"]) or {}).get("off", 0))}
    there = {d["id"] for d in cal.get("deals") or []}
    for ref in [r for r in s.get("sale") or {} if r not in there] if "deals" in cal else []:
        s["best"][ref] = max(s["best"].get(ref, 0), s["sale"].pop(ref)["off"])
    old = (now - timedelta(days=60)).isoformat()
    s["list"] = [n for n in s["list"] if n["at"] > old][:KEEP]
    s["told"] = {k: t for k, t in s["told"].items() if t > (now - timedelta(days=500)).isoformat()}


def _night(t, now):
    a, b, h = t["late"], t["early"], now.hour
    return t["night"] and a != b and (a <= h < b if a < b else h >= a or h < b)


def _over(n, now):
    return bool(n.get("until")) and _local(n["until"]) <= now


def due(s, tell, now):
    """What Windows should show now, and marks it as shown. More than three of a kind are one message, and more than four messages are one."""
    if _night(tell, now):
        return []
    new = [n for n in s["list"] if not n["shown"] and not n["read"]]
    for n in new:
        n["shown"] = True
    new = [n for n in new if not _over(n, now) and n["at"] > (now - timedelta(days=LATE)).isoformat()]
    out = []
    for kind in dict.fromkeys(n["kind"] for n in new):
        some = [n for n in new if n["kind"] == kind]
        if len(some) <= 3:
            out += some
        else:
            some.sort(key=lambda n: -int(n["short"].rsplit(" ", 1)[-1].rstrip("%")) if kind == "deals" and n.get("short", "").endswith("%") else 0)
            out.append({"id": "all", "kind": kind, "title": MANY[kind].format(n=len(some)), "text": _names([n.get("short") or n["title"] for n in some], 3) + ".", "poster": some[0].get("poster"), "wide": some[0].get("wide")})
    if len(out) > 4:
        out = [{"id": "all", "kind": "all", "title": f"{len(new)} new things for you", "text": _names([n["title"] for n in new], 3) + ".", "poster": out[0].get("poster"), "wide": out[0].get("wide")}]
    return [{k: n.get(k) for k in ("id", "kind", "title", "text", "poster", "wide") if n.get(k)} for n in out]


def _picture(n):
    """The wide picture for the head of the message, or the cover beside it, as a file Windows can read."""
    for url, wide in ((images.small(n.get("wide"), True), True), (images.small(n.get("poster")), False)):
        try:
            data = images.fetch(url)[0] if url and images.allowed(url) else b""
        except (OSError, ValueError, RuntimeError, LookupError):
            continue
        kind = "jpg" if data[:2] == b"\xff\xd8" else "png" if data[:4] == b"\x89PNG" else None
        if kind and len(data) < 2_500_000:
            PICTURES.mkdir(parents=True, exist_ok=True)
            for old in PICTURES.iterdir():
                if time.time() - old.stat().st_mtime > 7 * DAY:
                    old.unlink(missing_ok=True)
            to = PICTURES / f"{hashlib.sha1(url.encode()).hexdigest()[:16]}.{kind}"
            to.write_bytes(data)
            return {"picture": str(to), "hero": wide}
    return {}


def check(now=None):
    """Look, remember, and say what to show. Only one look at a time: a second one gets what is there."""
    cfg = load_config()
    tell = prefs.tell(cfg)
    if not tell["on"]:
        return {"ok": True, "show": [], "unread": 0}
    if CLOSED and (not tell["closed"] or _night(tell, now or datetime.now())):
        return {"ok": True, "show": [], "unread": 0}        # nothing could be shown, so nothing is asked
    if LOOKING.acquire(blocking=False):
        try:
            lib, s = load_json(LIBRARY, {}) or {"items": []}, _state()
            look(s, lib, cfg, now or datetime.now())
            with LOCK:
                kept = _state()                     # somebody may have read one in the meantime, or chosen something else
                s["list"], s["first"] = kept["list"], kept["first"]
                weigh(s, lib, load_json(radar.FILE, {}) or {}, load_config(), now or datetime.now())
                save_json(FILE, s)
        finally:
            LOOKING.release()
    with LOCK:
        s = _state()
        show = due(s, tell, now or datetime.now())
        save_json(FILE, s)
    return {"ok": True, "show": [{**{k: v for k, v in n.items() if k not in ("poster", "wide")}, **_picture(n)} for n in show], "unread": _unread(s)}


def _unread(s):
    return sum(not n["read"] and not _over(n, datetime.now()) for n in s["list"])


def page(q=None):
    """The list, newest first, and every choice there is."""
    cfg, s, now = load_config(), _state(), datetime.now()
    tell, mine = prefs.tell(cfg), prefs.kinds(cfg)
    rows = [{k: n.get(k) for k in ("id", "kind", "medium", "title", "text", "poster", "wide", "read") if n.get(k)} | {"when": _ago(n["at"], now), "over": _over(n, now)} for n in s["list"]]
    return {"tell": {**tell, "kinds": [{"key": k, "label": label, "about": about, "on": tell[k]} for k, label, about, of in prefs.TELL if not of or set(of) & set(mine)]},
            "needs": "Dates of films and what streams where you live need a free TMDB key. You can add one under Accounts." if not (cfg.get("tmdb") or {}).get("api_key") and {"movie", "tv"} & set(mine) else None,
            "items": rows, "unread": _unread(s) if tell["on"] else 0, "looking": LOOKING.locked()}


def _ago(iso, now):
    t = datetime.fromisoformat(iso)
    n = (now.date() - t.date()).days
    return "Today" if n <= 0 else "Yesterday" if n == 1 else f"{t:%A}" if n < 7 else f"{t.day} {t:%B}"


def choose(key, value):
    """One choice. After switching on, and after a new mark for sales, the first look only remembers: what is there already is no news."""
    was = prefs.tell()
    accounts._config(prefs.set_tell({key: value}))
    is_ = prefs.tell()
    again = ["deals"] if is_["cut"] != was["cut"] else list(KIND) if is_["on"] and not was["on"] else []
    if again:
        with LOCK:
            s = _state()
            s["first"] = {k: v for k, v in s["first"].items() if k not in again}
            save_json(FILE, s)
    return {"ok": True}


def unread():
    return _unread(_state()) if prefs.tell()["on"] else 0


def act(b):
    op = b.get("op")
    if op == "check":
        return check()
    if op == "set":
        return choose(b.get("key"), b["on"] if "on" in b else b.get("n"))
    with LOCK:
        s = _state()
        if op == "open":                            # one of them was clicked: read, and where it leads
            n = next((n for n in s["list"] if n["id"] == b.get("id")), None)
            if n:
                n["read"] = True
                save_json(FILE, s)
            return {"ok": True, "unread": _unread(s), "to": {"id": n.get("ref"), "key": n.get("card"), "url": n.get("url"), "go": n.get("go"), "kind": n.get("medium"), "title": n.get("short") or n["title"], "poster": n.get("poster"), "wide": n.get("wide")} if n else None}
        if op == "read":
            for n in s["list"]:
                n["read"] = True
            save_json(FILE, s)
            return {"ok": True, "unread": 0}
        if op == "clear":
            s["list"] = []
            save_json(FILE, s)
            return {"ok": True, "unread": 0}
    return {"error": "that is not something this can do"}
