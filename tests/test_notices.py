"""What is worth telling: said once, at the right time, and never a flood. The sites are played by small stand-ins; nothing here asks the internet."""
import json
import os
import sys
import tempfile
import time
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

os.environ["OTIUM_GAMES"] = ""              # and never ask the real service
os.environ["OTIUM_DOOR"] = ""
if "core" not in sys.modules:
    os.environ["EH_HOME"] = tempfile.mkdtemp(prefix="eh-test-")          # never touch a real library
sys.path[:0] = [str(Path(__file__).resolve().parent.parent / "scripts"), str(Path(__file__).resolve().parent.parent)]

import notices as N  # noqa: E402
import prefs  # noqa: E402

NOW = datetime(2026, 3, 4, 12, 0)                   # a Wednesday, at noon


def iso(**ahead):
    return (NOW + timedelta(**ahead)).astimezone(timezone.utc).isoformat()


def day(n):
    return (NOW.date() + timedelta(days=n)).isoformat()


def thing(ref, medium="game", status="planned", **more):
    return {"id": ref, "medium": medium, "title": more.pop("title", ref.title()), "status": status, "ids": {}, "extra": {}, "dates": {}, "sources": [], **more}


def gift(**more):
    return {"title": "Gift", "when": "now", "from": iso(days=-1), "until": iso(days=6), "store": "Epic Games", "url": "https://store.epicgames.com/en-US/p/gift", "mystery": False, "have": None, **more}


def sale(ref, off, until=None):
    return {"id": ref, "title": ref.title(), "off": off, "until": until or iso(days=5)}


class Told(unittest.TestCase):
    def setUp(self):
        self.cfg, self.items, self.cal, self.got = {"tell": {"on": True}}, [], {"free": [], "deals": [], "events": []}, {}
        self.s = {"list": [], "told": {}, "first": {}, "known": {}, "best": {}, "counts": {}, "ahead": {}, "albums": [], "artists": {}, "daily": 0}

    def go(self, **ahead):
        """One look, this much later than noon. Gives back the titles it put into the list."""
        before = {n["id"] for n in self.s["list"]}
        self.s["got"] = self.got
        N.weigh(self.s, {"items": self.items}, self.cal, self.cfg, NOW + timedelta(**ahead))
        return [n["title"] for n in self.s["list"] if n["id"] not in before]

    def due(self, **ahead):
        return N.due(self.s, prefs.tell(self.cfg), NOW + timedelta(**ahead))

    def test_off_until_switched_on(self):
        with mock.patch.object(N, "load_config", lambda: {}), mock.patch.object(N, "look", side_effect=AssertionError("asked the sites")):
            self.assertEqual(N.check(), {"ok": True, "show": [], "unread": 0})
        self.assertFalse(prefs.tell({})["on"])
        self.assertFalse(prefs.tell({})["closed"])

    def test_a_gift_is_told_once_and_again_on_its_last_day(self):
        self.cal["free"] = [gift()]
        self.assertEqual(self.go(), ["Gift is free to keep"])
        self.assertIn("Epic Games Store until Tuesday at 12:00", self.s["list"][0]["text"])
        self.assertEqual(self.go(hours=1), [])
        self.assertEqual(self.go(days=5, hours=2), ["Last chance for Gift"])
        self.assertIn("tomorrow at 12:00", self.s["list"][0]["text"])
        self.assertEqual(self.go(days=5, hours=3), [])

    def test_a_gift_found_on_its_last_day_is_told_once(self):
        self.cal["free"] = [gift(until=iso(hours=5))]
        self.assertEqual(self.go() + self.go(hours=1) + self.go(hours=2), ["Gift is free to keep"])

    def test_no_gift_you_have_or_that_is_over_or_unknown(self):
        self.cal["free"] = [gift(have="g1"), gift(title="Mystery Game", mystery=True), gift(title="Old", until=iso(hours=-1)), gift(title="Next", when="next", **{"from": iso(days=1)})]
        self.assertEqual(self.go(), [])
        self.assertEqual(self.go(days=1, hours=1), ["Next is free to keep"])       # its hour has come, also when the list is still the old one

    def test_the_first_look_at_the_sales_is_old_news(self):
        self.items, self.cal["deals"] = [thing("hades"), thing("celeste")], [sale("hades", 60)]
        self.go()
        self.assertEqual([(n["read"], n["shown"]) for n in self.s["list"]], [(True, True)])      # it can be read, and nothing pops up
        self.assertEqual(self.due(), [])
        self.cal["deals"].append(sale("celeste", 75))
        self.assertEqual(self.go(hours=1), ["Celeste is 75% off"])
        self.assertEqual(len(self.due(hours=1)), 1)

    def test_a_sale_below_your_mark_is_not_told_and_a_deeper_one_is(self):
        self.items, self.cfg["tell"]["cut"] = [thing("hades")], 50
        self.go()
        self.cal["deals"] = [sale("hades", 40)]
        self.assertEqual(self.go(hours=1), [])
        self.cal["deals"] = [sale("hades", 60)]
        self.assertEqual(self.go(hours=2), ["Hades is 60% off"])
        self.assertEqual(self.go(hours=3), [])

    def test_the_best_price_so_far_is_only_claimed_with_something_to_compare(self):
        self.items = [thing("hades")]
        self.go()
        self.cal["deals"] = [sale("hades", 50)]
        self.go(hours=1)
        self.assertNotIn("The most", self.s["list"][0]["text"])
        self.cal["deals"] = []
        self.go(days=6)
        self.cal["deals"] = [sale("hades", 70, iso(days=30))]
        self.go(days=20)
        self.assertIn("The most it has been off", self.s["list"][0]["text"])

    def test_a_big_sale_is_one_message_and_its_end_another(self):
        refs = [f"game{i}" for i in range(14)]
        self.items = [thing(r) for r in refs]
        self.go()
        self.cal["deals"] = [sale(r, 50 + i) for i, r in enumerate(refs)]
        self.assertEqual(len(self.go(hours=1)), 14)
        shown = self.due(hours=1)
        self.assertEqual([(n["title"], n["id"]) for n in shown], [("14 games on your wishlist are on sale", "all")])
        self.assertEqual(shown[0]["text"], "Game13 63%, Game12 62%, Game11 61% and 11 more.")
        self.assertEqual(self.due(hours=2), [])
        self.assertEqual(self.go(days=4, hours=6), ["The sale on Steam is about to end"])

    def test_an_episode_on_its_day_and_not_before(self):
        self.items = [thing("show", "tv", "in_progress"), thing("other", "tv", "planned"), thing("stopped", "tv", "dropped")]
        self.cal["events"] = [{"id": r, "date": day(1), "sub": "Season 2, episode 5", "title": r, "yours": True, "kind": "tv"} for r in ("show", "other", "stopped")]
        self.assertEqual(self.go(), [])
        self.assertEqual(self.go(days=1), ["Show"])
        self.assertEqual(self.s["list"][0]["text"], "Season 2, episode 5 comes out today.")

    def test_an_episode_of_last_night_is_not_lost(self):
        self.items = [thing("show", "tv", "in_progress")]
        self.cal["events"] = [{"id": "show", "date": day(0), "sub": "Season 2, episode 5", "yours": True}]
        with mock.patch.object(N, "calendar", lambda *_: []):
            self.go()                                     # seen, but the PC went off before it was said
        self.cal["events"] = [{"id": "show", "date": day(7), "sub": "Season 2, episode 6", "yours": True}]
        self.assertEqual(self.go(days=1), ["Show"])
        self.assertEqual(self.s["list"][0]["text"], "Season 2, episode 5 came out yesterday.")

    def test_an_episode_that_was_put_off_is_told_on_its_new_day(self):
        self.items = [thing("show", "tv", "in_progress")]
        self.cal["events"] = [{"id": "show", "date": day(1), "sub": "Season 2, episode 5", "yours": True}]
        self.go()
        self.cal["events"][0]["date"] = day(8)
        self.assertEqual(self.go(days=1), [])
        self.assertEqual(self.go(days=8), ["Show"])

    def test_anime_waits_for_its_hour(self):
        self.items = [thing("anime", "anime", "in_progress")]
        self.cal["events"] = [{"id": "anime", "date": day(0), "at": (NOW + timedelta(hours=3)).timestamp(), "sub": "Episode 9", "yours": True}]
        self.assertEqual(self.go(hours=2), [])
        self.assertEqual(self.go(hours=3, minutes=1), ["Anime"])

    def test_a_new_season_is_announced_and_begins(self):
        self.items = [thing("show", "tv", "completed", rating=9), thing("meh", "tv", "completed", rating=4)]
        self.cal["events"] = [{"id": "x", "date": day(9), "sub": "", "yours": False, "card": {"key": "tmdb-movie-1", "medium": "movie"}}]
        self.go()
        self.cal["events"] += [{"id": r, "date": day(20), "sub": "Season 3, episode 1", "yours": True} for r in ("show", "meh")]
        self.assertEqual(self.go(hours=1), ["Show comes back"])
        self.assertEqual(self.s["list"][0]["text"], "Season 3 begins on 24 March.")
        self.assertEqual(sorted(self.go(days=20)), ["Meh: season 3 begins", "Show: season 3 begins"])

    def test_the_next_film_only_after_one_you_liked(self):
        card = {"key": "tmdb-movie-7", "medium": "movie", "title": "Part Two", "after": "Part One"}
        self.cal["events"] = [{"date": day(40), "sub": "", "yours": False, "card": {"key": "tmdb-movie-1", "medium": "movie"}}]
        self.go()
        self.cal["events"].append({"date": day(3), "title": "Part Two", "sub": "Next in Parts", "yours": True, "card": {**card, "after_rating": 6}})
        self.assertEqual(self.go(hours=1), [])
        self.cal["events"][1]["card"]["after_rating"] = 8
        self.assertEqual(self.go(hours=2), ["Part Two comes on Saturday"])
        self.assertEqual(self.s["list"][0]["card"], "tmdb-movie-7")
        self.assertEqual(self.go(days=3), ["Part Two is out"])

    def test_dates_that_come_and_move(self):
        self.items = [thing("film", "movie"), thing("game")]
        self.got = {"screen": {"film": {"date": None, "on": []}}, "shop": {"game": {"date": day(100), "at": None}}}
        self.assertEqual(self.go(), [])
        self.got = {"screen": {"film": {"date": day(200), "on": []}}, "shop": {"game": {"date": day(103), "at": None}}}
        self.assertEqual(self.go(days=1), ["Film has a date"])                    # three days more or less are not worth a message
        self.got["shop"] = {"game": {"date": day(150), "at": None}}
        self.assertEqual(self.go(days=2), ["Game comes later"])
        self.assertEqual(self.go(days=3), [])

    def test_out_and_then_at_home(self):
        self.items = [thing("film", "movie")]
        self.got = {"screen": {"film": {"date": day(2), "here": True, "home": day(60), "on": []}}}
        self.assertEqual(self.go(), [])
        self.assertEqual(self.go(days=2), ["Film is out"])
        self.assertEqual(self.s["list"][0]["text"], "In cinemas from today.")
        self.assertEqual(self.go(days=60), ["Film can be watched at home"])
        self.got["screen"]["film"] = {**self.got["screen"]["film"], "on": ["Netflix"]}
        self.assertEqual(self.go(days=90), ["Film is on Netflix"])
        self.assertEqual(self.go(days=91), [])

    def test_what_already_streams_is_no_news(self):
        self.items = [thing("film", "movie")]
        self.got = {"screen": {"film": {"date": "1999-05-01", "on": ["Netflix"]}}}
        self.assertEqual(self.go(), [])
        self.items.append(thing("later", "movie"))                              # put on the plan today: where it streams now is known from its page
        self.got["screen"]["later"] = {"date": "1999-05-01", "on": ["Netflix"]}
        self.assertEqual(self.go(days=1), [])
        self.items.append(thing("fresh", "movie"))
        self.got["screen"]["fresh"] = {"date": day(1), "on": []}                # it came out yesterday, and you have just put it there
        self.assertEqual(self.go(days=2) + self.go(days=2, hours=1), [])

    def test_new_albums(self):
        self.got = {"albums": [{"id": 1, "title": "Old", "artist": "A", "type": "album", "date": day(-3), "cover": None}]}
        self.assertEqual(self.go(), [])
        self.got["albums"].append({"id": 2, "title": "New", "artist": "A", "type": "ep", "date": day(1), "cover": None})
        self.assertEqual(self.go(days=1), ["New, new from A"])
        self.assertEqual((self.s["list"][0]["text"], self.s["list"][0]["card"]), ("An EP, out today.", "album-2"))

    def test_a_milestone_is_reached_not_brought_in(self):
        self.items = [thing(f"m{i}", "movie", "completed") for i in range(98)]
        self.go()
        self.items += [thing(f"n{i}", "movie", "completed") for i in range(3)]
        self.assertEqual(self.go(days=1), ["100 films"])
        self.items += [thing(f"o{i}", "movie", "completed") for i in range(300)]
        self.assertEqual(self.go(days=2), [])

    def test_your_year(self):
        self.items = [thing(f"m{i}", "movie", "completed", dates={"finished": "2026-02-01"}) for i in range(6)] + [thing("s", "tv", "completed", dates={"finished": "2026-02-01"})]
        self.assertEqual(self.go(), [])
        self.assertEqual(self.go(days=300), ["Your 2026"])
        self.assertEqual(self.s["list"][0]["text"], "You finished 6 films and 1 series.")
        self.assertEqual(self.go(days=305), [])                                 # in January it is still about the old year

    def test_a_kind_that_is_off_and_a_section_that_is_off(self):
        self.cal["free"], self.cfg["tell"]["free"] = [gift()], False
        self.assertEqual(self.go(), [])
        self.cfg = {"tell": {"on": True}, "profile": {"kinds": ["movie"], "ordered": True}}
        self.assertEqual(self.go(hours=1), [])
        self.cfg = {"tell": {"on": True}}
        self.assertEqual(self.go(hours=2), ["Gift is free to keep"])

    def test_switched_off_and_on_again_does_not_tell_what_was_missed(self):
        self.items = [thing("hades")]
        self.go()
        self.cfg["tell"]["deals"] = False
        self.cal["deals"] = [sale("hades", 80)]
        self.go(days=1)
        self.cfg["tell"]["deals"] = True
        self.go(days=2)
        self.assertEqual(self.due(days=2), [])

    def test_the_night_is_quiet_and_nothing_is_lost(self):
        self.cal["free"] = [gift()]
        self.go(hours=11)                                 # 23:00
        self.assertEqual(self.due(hours=11), [])
        self.assertEqual(self.due(hours=19), [])          # 07:00
        self.assertEqual([n["title"] for n in self.due(hours=20)], ["Gift is free to keep"])
        self.cfg["tell"]["night"] = False
        self.s["list"][0]["shown"] = False
        self.assertEqual(len(self.due(hours=11)), 1)

    def test_what_is_over_by_the_morning_is_not_shown(self):
        self.cal["free"] = [gift(until=iso(hours=15))]
        self.go(hours=11)
        self.assertEqual(self.due(hours=20), [])

    def test_many_kinds_at_once_are_one_message(self):
        for i, kind in enumerate(("free", "deals", "episodes", "home", "music")):
            self.s["list"].append({"id": str(i), "kind": kind, "title": f"T{i}", "text": "", "at": NOW.isoformat(), "read": False, "shown": False})
        shown = self.due()
        self.assertEqual([(n["id"], n["title"]) for n in shown], [("all", "5 new things for you")])

    def test_choices_are_checked(self):
        cfg = {}
        prefs.set_tell({"on": True, "cut": 33, "late": 25, "early": 7, "free": "yes", "nonsense": True})(cfg)
        self.assertEqual(cfg["tell"], {"on": True, "early": 7})
        self.assertEqual((prefs.tell({"tell": "broken"})["cut"], prefs.tell({"tell": {"late": True}})["late"]), (50, 22))

    def test_opening_one(self):
        self.cal["free"] = [gift()]
        self.go()
        ref = self.s["list"][0]["id"]
        kept = {"s": json.loads(json.dumps(self.s))}
        with mock.patch.object(N, "load_json", lambda *_: json.loads(json.dumps(kept["s"]))), mock.patch.object(N, "save_json", lambda _, s: kept.update(s=s)):
            got = N.act({"op": "open", "id": ref})
            self.assertEqual((got["to"]["url"], got["unread"]), ("https://store.epicgames.com/en-US/p/gift", 0))
            self.assertIsNone(N.act({"op": "open", "id": "../../x"})["to"])
            self.assertIn("error", N.act({"op": "sing"}))


class Sites(unittest.TestCase):
    def test_films_where_you_live(self):
        def rel(country, kind, d):
            return {"iso_3166_1": country, "release_dates": [{"type": kind, "release_date": d + "T00:00:00.000Z"}]}
        answer = {"release_date": "2026-05-01", "release_dates": {"results": [rel("US", 3, "2026-05-01"), rel("US", 4, "2026-07-01"), rel("BD", 3, "2026-05-09")]},
                  "watch/providers": {"results": {"BD": {"flatrate": [{"provider_name": "Netflix"}], "rent": [{"provider_name": "Shop"}]}, "US": {"flatrate": [{"provider_name": "Hulu"}]}}}}
        film = thing("f", "movie", ids={"tmdb": "1"})
        with mock.patch.object(N.W, "tmdb_get", lambda *a, **k: answer), mock.patch.object(N.lookup, "home_region", lambda: ("BD", "Bangladesh")):
            self.assertEqual(N.screen([film], "k"), {"f": {"on": ["Netflix"], "date": "2026-05-09", "here": True, "home": "2026-07-01"}})
        with mock.patch.object(N.W, "tmdb_get", lambda *a, **k: answer), mock.patch.object(N.lookup, "home_region", lambda: ("FR", "France")):
            self.assertEqual(N.screen([film], "k"), {"f": {"on": [], "date": "2026-05-01", "here": False, "home": "2026-07-01"}})       # the services of another country are no use

    def test_a_vague_day_on_steam_is_no_day(self):
        at = int(datetime(2027, 6, 30, 12).timestamp())
        rows = [{"appid": 1, "release": {"steam_release_date": at, "is_coming_soon": True, "coming_soon_display": "date_quarter"}}, {"appid": 2, "release": {"steam_release_date": at, "is_coming_soon": True, "coming_soon_display": "date_full"}}]
        with mock.patch.object(N.W, "steam_items", lambda ids: rows):
            got = N.shop([thing("a", ids={"steam": "1"}), thing("b", ids={"steam": 2})])
        self.assertEqual((got["a"]["date"], got["b"]["date"]), (None, "2027-06-30"))

    def test_records(self):
        songs = [{"creator": "Band, Guest", "extra": {"listens": 9}}, {"creator": "Rare", "extra": {"listens": 1}}]
        new, old = date.today().isoformat(), "2001-01-01"

        def dz(path):
            if path.startswith("search"):
                return {"data": [{"id": 5, "name": "Band" if "Band" in path else "Somebody else"}]}
            return {"data": [{"id": 1, "title": "Loud", "record_type": "album", "release_date": new}, {"id": 2, "title": "LOUD", "record_type": "album", "release_date": new}, {"id": 3, "title": "Hit", "record_type": "single", "release_date": new},
                             {"id": 4, "title": "Before", "record_type": "album", "release_date": old}]}
        ids = {}
        with mock.patch.object(N.W, "dz", dz):
            self.assertEqual([(x["id"], x["artist"]) for x in N.records(songs, ids)], [(1, "Band")])
        self.assertEqual(ids, {"Band": 5, "Guest": 0})

    def test_a_site_that_is_down(self):
        s = {**N._state(), "got": {"shop": {"a": {"date": None}}}, "daily": 0}

        def broken(*_):
            raise RuntimeError("out of reach")
        cfg = {"tell": {"on": True, "free": False, "deals": False, "episodes": False, "sequels": False, "music": False}}
        with mock.patch.object(N, "shop", broken):
            N.look(s, {"items": []}, cfg, NOW)
        self.assertEqual(s["got"]["shop"], {"a": {"date": None}})
        self.assertGreater(time.time() - s["daily"], N.DAY - 3 * 3600)           # soon again, not tomorrow


class Calendar(unittest.TestCase):
    def test_what_is_out_of_reach_keeps_its_dates(self):
        import radar as R
        later = (date.today() + timedelta(days=5)).isoformat()
        kept = {"at": 0, "events": [{"of": "series", "date": later, "id": "x", "yours": True}, {"of": "coming", "date": later, "card": {"key": "k"}, "yours": False}], "free": [], "deals": []}
        saved = {}

        def broken(*_):
            raise RuntimeError("no way through")
        none = lambda *_: ([], [])
        with mock.patch.object(R, "load_json", lambda p, d=None: kept if p == R.FILE else {"items": []}), mock.patch.object(R, "save_json", lambda p, d: saved.update(d)), mock.patch.object(R, "load_config", lambda: {"tmdb": {"api_key": "k"}}), \
                mock.patch.object(R, "series", broken), mock.patch.object(R, "anime", none), mock.patch.object(R, "film_sets", none), mock.patch.object(R, "coming", lambda *_: []), mock.patch.object(R, "free_games", none), mock.patch.object(R.W, "taste", lambda *_: {}), mock.patch.object(R.W, "Have", lambda *_: None):
            R.build()
        self.assertEqual([e["of"] for e in saved["events"]], ["series"])
        self.assertLess(saved["at"], time.time() - 10 * 3600)


if __name__ == "__main__":
    unittest.main()
