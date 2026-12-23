"""Not a test but a look at real data: which titles, on which screens, have no name, picture or line under them, and what the library lacks.

    set EH_HOME to a COPY of a library first (never the real one), then:  python tests/holes.py
Run it before every release. A hole that shows up for many titles has one cause; find that, not the single title.
"""
import collections
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

if not os.environ.get("EH_HOME"):
    sys.exit("Set EH_HOME to a copy of a library first.")
os.environ["EH_NO_AUTOSYNC"] = "1"
sys.stdout.reconfigure(encoding="utf-8")       # titles come in every script, a pipe on Windows does not
ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT)]

import art  # noqa: E402
import images  # noqa: E402
import tracker  # noqa: E402
import world  # noqa: E402
from core import load_json  # noqa: E402

holes, seen, pictures, wide = collections.defaultdict(list), collections.Counter(), {}, {}


def look(where, tiles):
    for t in tiles or []:
        seen[where] += 1
        for what, there in (("name", t.get("title")), ("line", t.get("sub") or t.get("meta")), ("picture", t.get("poster") or t.get("wide"))):
            if not there:
                holes[where, what].append(t.get("title") or "?")
        if t.get("poster"):
            pictures.setdefault(t["poster"], (where, t.get("title")))
            if art.weak(t["poster"]) and "game" in (t.get("kind") or ""):
                wide[t.get("title")] = where


for mode in ("home", *world.KINDS, "you"):
    for r in tracker.shelf_page({"mode": mode}).get("rows") or []:
        if r.get("shape") != "chip":
            look(f"{mode} / {r['title']}", r["tiles"])
for kind in world.KINDS:
    for src in ("mine", "find"):
        look(f"list of {kind}, {src}", tracker.list_page({"kind": kind, "src": src, "limit": "200"}).get("tiles"))
print(f"{sum(seen.values())} tiles on {len(seen)} rows and lists")
for (where, what), names in sorted(holes.items()):
    print(f"  no {what}: {where}: {len(names)} of {seen[where]}: {'; '.join(names[:6])}")


def loads(url):
    """The way the app gets it. An address proves nothing: some answer with an empty picture."""
    try:
        return bool(images.fetch(url)[0])
    except Exception:
        return False


with ThreadPoolExecutor(12) as pool:
    bad = [u for u, ok in zip(pictures, pool.map(loads, pictures)) if not ok]
print(f"{len(pictures)} different covers asked for, {len(bad)} do not load or are empty (the app draws one for these)")
for u in bad:
    print("  ", *pictures[u], u[:100])
print(f"{len(wide)} games have only a wide picture: {'; '.join(list(wide)[:12])}")
print("the library:")
for kind in ("movie", "tv", "anime", "game"):
    mine = [i for i in tracker.library()["items"] if i["medium"] == kind]
    lacks = {f: sum(1 for i in mine if not i.get(f) and (i.get("extra") or {}).get("what") != "Add-on") for f in ("year", "genres", "poster")}
    lacks["background"] = sum(1 for i in mine if not i["extra"].get("backdrop") and i["extra"].get("what") != "Add-on")
    print(f"  {kind}: {len(mine)}, without " + ", ".join(f"{f} {n}" for f, n in lacks.items()))
print("suggestions without a background: " + ", ".join(f"{k} {sum(not c.get('bd') for c in cards)} of {len(cards)}" for k in world.KINDS if k not in ("music", "book")
      for cards in [list(((load_json(world.pool_path(k), {}) or {}).get("cards") or {}).values())]))
