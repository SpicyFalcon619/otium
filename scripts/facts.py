"""Year, kinds, maker and a few lines for library titles whose own site gave only a name.

Steam's and Epic's lists of what you own are bare names, and what comes from a history has even less. Games with a Steam number are
filled in by world.library_games(). This file does the rest, in the order that is most exact: the shop entry with the same name, the
game an edition belongs to, IGDB, then the Wikipedia article about that very title. Nothing is guessed: what nobody lists stays empty.
Results are kept per item in data/cache/facts.json; build_library() lays them under what your sites say, never over it.
"""
from __future__ import annotations

import re
import time
from concurrent.futures import ThreadPoolExecutor

import art
import igdb
from core import DATA, build_library, load_json, norm_title, save_json

FORM = 3                    # goes up when the search gets better, so that everything still missing is looked for again
FILE = DATA / "cache" / "facts.json"
ADDON = re.compile(r"\b(?:pack|gift|offer|bonus|kit|set|soundtrack|favor|crown|status|(?<!ultimate )(?<!complete )bundle)\s*$|\bstarter pack\b", re.I)
APP = re.compile(r"\bsoftware\b|\bapplication\b|\bweb browser\b|\bgame engine\b|\bstreaming\b|\bmessaging\b", re.I)
WORDS = {"battle royale": "multiplayer", "multiplayer online": "multiplayer", "basketball": "sports", "soccer": "sports", "football": "sports", "golf": "sports", "tennis": "sports", "skateboarding": "sports", "hack and slash": "action",
         "platform": "platformer", "first person": "fps", "vehicular": "racing", "visual novel": "story rich", "episodic": "story rich", "point and click": "adventure", "role playing": "rpg"}       # how Wikipedia says it
WHO = re.compile(r"^(?:[A-Z][a-z]+(?:-based)? )?(?:(?:independent|indie|video|game|mobile) )*(?:developers?|company|studios?|team|publishers?) (?=[A-Z])")
MADE = re.compile(r"\bdeveloped(?: and published)? by (?:the )?(.+?)(?= and (?:originally )?published\b|, | for |\. |\.$| in (?:19|20)| in association| with | that | which | and [a-z])")


def missing(it):
    """No year, no kind, or a game with nothing to show behind its page."""
    ex = it.get("extra") or {}
    return it["medium"] in art.KINDS and not ex.get("what") and not (it.get("year") and it.get("genres") and (it["medium"] != "game" or ex.get("backdrop")))


def waiting(items=None, cache=None, now=None):
    if items is None:
        items, cache = art.owns(), load_json(FILE, {}) or {}
    now = now or time.time()
    return [i for i in items if missing(i) and ((was := cache.get(i["id"]) or {}).get("tried") != FORM or now - was.get("at", 0) > art.AGAIN)]


def from_card(c):
    return {k: c[k] for k in ("year", "date", "genres", "labels", "creator", "overview", "score", "bd") if c.get(k)}


def from_gog(p):
    import world as W
    year = (p.get("releaseDate") or "")[:4]
    return {k: v for k, v in (("year", int(year) if year.isdigit() else None), ("genres", W.canon([g["name"] for g in p.get("genres") or []])), ("creator", ", ".join((p.get("developers") or [])[:2]))) if v}


def from_article(p, medium):
    """What the first lines of an article say: "is a 2026 action-adventure game developed and published by Rockstar Games"."""
    import world as W
    says, text = p.get("description") or "", re.sub(r"\s+", " ", p.get("extract") or "")
    kind = re.search(r"\b(?:is|was) an? (.+?)\b(?:games?|films?|series|miniseries|sitcom|show)\b", text)
    words = (kind[1] if kind else says).lower().replace("-", " ")
    for a, b in WORDS.items():
        words = re.sub(rf"\b{a}\b", f"{a} {b}", words)
    names = [n for n in sorted(W.CANON, key=len, reverse=True) if re.search(rf"\b{re.escape(n.replace('-', ' '))}\b", words)]
    year = re.search(r"\b(?:19|20)\d\d\b", says) or kind and re.search(r"\b(?:19|20)\d\d\b", kind[1])
    by = MADE.search(text) if medium == "game" else None
    out = {"year": int(year[0]) if year else None, "genres": W.canon(sorted(names, key=lambda n: words.find(n.replace("-", " ")))), "creator": by and WHO.sub("", by[1]), "overview": W._short(text)}
    return {k: v for k, v in out.items() if v}


def _shop(it, tries, http, seen, owned):
    """The shop entry of this game, or of the game this edition belongs to: (facts, found by its own name, and that is really its name)."""
    for n, t in enumerate(tries):
        if not art.sure(it, n, t, owned):
            continue
        try:
            card = next((c for c in art._steam(t, seen).get("cards") or [] if n == 0 or not c.get("soon") and (c.get("year") or 0) <= time.gmtime().tm_year), None)      # an announced remake is not the game you own an edition of
            if card:
                return from_card(card), n == 0, norm_title(card["title"]) == norm_title(it["title"])
        except (RuntimeError, ValueError, KeyError, TypeError):
            pass
        try:
            p = art._gog_find(t, http)
            if p:
                return from_gog(p), n == 0, n == 0
        except (RuntimeError, ValueError, KeyError, TypeError):
            pass
    return {}, False, False


def _more(it, shop, tries, owned):
    """What IGDB adds to it, and whether it answered. The game itself says more than the one an edition belongs to; what the shop knows about the game itself stays."""
    import world as W
    got, own, exact = shop
    if own and got.get("year") and got.get("genres") and got.get("bd"):
        return shop, True
    c, mine, came = igdb.named(it, tries[:1] if got else tries, lambda n, t: art.sure(it, n, t, owned))
    if not c:
        return shop, came
    new = {k: v for k, v in from_card(c).items() if k != "score"}          # a score of players there is not one of Steam's
    if new.get("overview"):
        new["overview"] = W._short(new["overview"])
    if not mine:
        return ({**new, **got}, False, False), came
    if own:
        return ({**new, **got, **({"year": new["year"]} if new.get("year") and not exact else {})}, True, True), came
    return ({**got, **new}, True, True), came


def fill(say=print, seen=None):
    """Look up what is missing. Returns how many titles got something."""
    return [*steps(say, seen)][-1]


def steps(say, seen=None):
    import connectors as C
    items, cache, now = art.owns(), load_json(FILE, {}) or {}, time.time()
    todo = waiting(items, cache, now)
    if not todo:
        yield 0
        return
    say(f"  facts: looking for {len(todo)}")
    owned, seen = {norm_title(i["title"]) for i in items if i["medium"] == "game"}, {} if seen is None else seen
    tries = {i["id"]: art.names(i["title"], owned) if i["medium"] == "game" else [i["title"]] for i in todo}
    with ThreadPoolExecutor(max_workers=8) as pool:
        shop = dict(zip(tries, pool.map(lambda i: _shop(i, tries[i["id"]], C.http, seen, owned) if i["medium"] == "game" else ({}, False, False), todo)))
        more = dict(zip(tries, pool.map(lambda i: _more(i, shop[i["id"]], tries[i["id"]], owned) if i["medium"] == "game" else (shop[i["id"]], True), todo)))
    shop, away = {k: v[0] for k, v in more.items()}, {k for k, v in more.items() if not v[1]}
    # another edition came out in another year ("Control Ultimate Edition"): the article knows when the game itself did
    left = [i for i in todo if not (i.get("year") and i.get("genres")) and not (shop[i["id"]][2] and shop[i["id"]][0].get("year") and shop[i["id"]][0].get("genres"))]
    if len(left) < len(todo) and left:                      # what the shops had can be seen while Wikipedia is still being asked
        save_json(FILE, {**cache, **{i["id"]: {**(cache.get(i["id"]) or {}), **shop[i["id"]][0], "tried": FORM, "at": now} for i in todo if i not in left}})
        build_library()
    yield 0
    good = {i["id"]: [t for n, t in enumerate(tries[i["id"]]) if i["medium"] != "game" or art.sure(i, n, t, owned)] for i in left}
    pages, asked = art._articles([s for i in left for s in art._spots(i, good[i["id"]])], C.http)
    scenes = _scenes([i for i in todo if i["medium"] == "game" and not (i.get("extra") or {}).get("backdrop") and not shop[i["id"]][0].get("bd") and not ADDON.search(i["title"])])
    found = 0
    for it in todo:
        (got, own, exact), form = shop[it["id"]], FORM
        dated = exact                                       # the year is that of the game itself
        if it["id"] in good:
            try:
                said = _article(it, good[it["id"]], pages, None if got or ADDON.search(it["title"]) else C.http)
                got = {**said, **got, **({"year": said["year"]} if said.get("year") and not exact else {})}
                dated = exact or bool(said.get("year"))
            except (RuntimeError, ValueError):              # Wikipedia is out of reach: keep what the shops had, and ask again next time
                form = 0
            if not asked.issuperset(art._spots(it, good[it["id"]])):
                form = 0
        if it["medium"] == "game" and not got.get("bd") and (bd := _behind(it, got, tries[it["id"]], seen) or scenes.get(it["id"])):
            got = {**got, "bd": bd}
        if it["medium"] == "game" and not own and ADDON.search(it["title"]) and not (it.get("year") and it.get("genres")):
            got = {"what": "Add-on"}                        # a gift or a pack is not the game it is for
        else:                                               # looking for a picture must not lose the year: what was known stays, unless something better came
            was = {k: v for k, v in (cache.get(it["id"]) or {}).items() if k not in ("tried", "at")}
            got = {**was, **got, **({"year": was["year"]} if was.get("year") and not dated else {})}
        cache[it["id"]] = {**got, "tried": form, "at": now - art.AGAIN + 86400 if it["id"] in away else now}         # IGDB did not answer: tomorrow, not in a month
        found += bool(got)
    save_json(FILE, cache)
    say(f"  facts: found {found}, {len(todo) - found} are listed nowhere")
    yield found


def _scenes(games):
    """The wide picture Microsoft's store has of a game that only consoles play: {id: address}."""
    import gamebook

    def one(it):
        try:
            return it["id"], gamebook.picture(it["title"]).get("bd")
        except (RuntimeError, ValueError, KeyError, TypeError):
            return it["id"], None
    with ThreadPoolExecutor(max_workers=4) as pool:
        return {k: v for k, v in pool.map(one, games) if v}


def _behind(it, got, tries, seen):
    """A picture for behind the page from a shop entry with a longer name, when the maker and the year say it is the same game: "TOEM" is sold as "TOEM: A Photo Adventure"."""
    maker, year, name = norm_title(it.get("creator") or got.get("creator") or ""), it.get("year") or got.get("year"), norm_title(it["title"])
    for t in tries:
        for c in (seen.get(norm_title(t)) or {}).get("rows") or []:
            by = norm_title(c.get("creator") or "")
            if c.get("bd") and maker and by and (maker in by or by in maker) and year and abs((c.get("year") or 0) - year) <= 1 and (norm_title(c["title"]) + " ").startswith(name + " "):
                return c["bd"]
    return None


def _article(it, tries, pages, http):
    kind = it["medium"]
    for t in tries:
        for spot in art._spots(it, [t]):
            p = pages.get(spot)
            if p and art._fits(p, kind, it.get("year")):
                return from_article(p, kind)
            if p and kind == "game" and spot == t and APP.search(p.get("description") or ""):
                return {"what": "App"}                      # Epic files Discord and Unreal Engine under games
    p = http and art._wiki_page(it, http)
    return from_article(p, kind) if p else {}
