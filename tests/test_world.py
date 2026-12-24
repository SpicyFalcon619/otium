"""The suggestion side: never suggest what is already there, keep every reason true, and never lose the user's own layer.

Every test works in its own new temporary folder and deletes nothing, so a real library is out of reach whatever EH_HOME says.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ["OTIUM_GAMES"] = ""              # and never ask the real service
os.environ["OTIUM_DOOR"] = ""
if "core" not in sys.modules:
    os.environ["EH_HOME"] = tempfile.mkdtemp(prefix="eh-test-")          # never touch a real library
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import core  # noqa: E402
import lookup  # noqa: E402
import me  # noqa: E402
import world as W  # noqa: E402


def lib(*items):
    return {"items": [{"id": f"x{n}", "sources": [], "extra": {}, "ids": {}, "genres": [], "status": "completed", "year": None, **i} for n, i in enumerate(items)]}


def card(n, medium="movie", **kw):
    return {"key": f"k-{medium}-{n}", "medium": medium, "title": f"T{n}", "genres": ["Drama"], "score": 8, "votes": 1000, "ids": {}, "tags": [], "because": [], "s": 1 - n / 100, **kw}


class Known(unittest.TestCase):
    def test_a_film_and_a_series_with_the_same_tmdb_number_are_different(self):
        h = W.Have(lib({"medium": "tv", "title": "Breaking Bad", "year": 2008, "ids": {"tmdb": "1396"}}))
        self.assertTrue(h.find({"medium": "tv", "title": "x", "ids": {"tmdb": "1396"}}))
        self.assertIsNone(h.find({"medium": "movie", "title": "Mirror", "year": 1975, "ids": {"tmdb": "1396"}}))
        a = core.make_item("simkl", medium="tv", title="Breaking Bad", year=2008, ids={"tmdb": 1396})
        b = core.make_item("letterboxd", medium="movie", title="Mirror", year=1975, ids={"tmdb": 1396})
        self.assertEqual(len(core.merge([a, b])), 2)

    def test_other_spellings_and_a_year_off_still_count_as_owned(self):
        h = W.Have(lib({"medium": "anime", "title": "Kimi no Na wa.", "year": 2016, "extra": {"alt_title": "Your Name."}}))
        self.assertTrue(h.find({"medium": "movie", "title": "Your Name", "year": 2017, "ids": {}}))

    def test_remakes_are_still_suggested(self):
        h = W.Have(lib({"medium": "movie", "title": "Dune", "year": 1984}))
        self.assertIsNone(h.find({"medium": "movie", "title": "Dune", "year": 2021, "ids": {}}))

    def test_same_song_title_by_someone_else_is_new(self):
        h = W.Have(lib({"medium": "music", "title": "Hello", "creator": "Adele"}))
        self.assertTrue(h.find({"medium": "music", "title": "Hello", "creator": "Adele", "ids": {}}))
        self.assertIsNone(h.find({"medium": "music", "title": "Hello", "creator": "Lionel Richie", "ids": {}}))

    def test_miniseries_logged_as_a_film_joins_the_series(self):
        data = Path(tempfile.mkdtemp(prefix="eh-test-"))
        with mock.patch.multiple(core, DATA=data, SOURCES=data / "sources", LIBRARY=data / "library.json", OVERRIDES=data / "overrides.json"):
            core.save_json(data / "sources" / "simkl.json", {"source": "simkl", "items": [
                core.make_item("simkl", medium="tv", title="Chernobyl", year=2019, rating=10, ids={"imdb": "tt7366338"})]})
            core.save_json(data / "sources" / "letterboxd.json", {"source": "letterboxd", "items": [
                core.make_item("letterboxd", medium="movie", title="Chernobyl", year=2019, rating=9, ids={"letterboxd": "abc"})]})
            core.save_json(data / "cache" / "tmdb.json", {"letterboxd-abc": {"tmdb": 87108, "seasons": 1}})
            got = core.build_library()["items"]
        self.assertEqual([(i["medium"], len(i["ratings"])) for i in got], [("tv", 2)])


class Taste(unittest.TestCase):
    def test_genre_names_from_every_site_become_one_vocabulary(self):
        self.assertEqual(W.canon(["Sci-Fi & Fantasy", "Science Fiction", "Suspense", "Award Winning"]), ["Sci-Fi", "Fantasy", "Thriller"])

    def test_liked_genres_rank_above_disliked_ones(self):
        items = [{"medium": "movie", "title": f"a{n}", "rating": 10, "genres": ["Crime"]} for n in range(10)]
        items += [{"medium": "movie", "title": f"b{n}", "rating": 4, "genres": ["Romance"]} for n in range(10)]
        t = W.taste(lib(*items))
        self.assertGreater(W.score(card(1, genres=["Crime"]), t), W.score(card(2, genres=["Romance"]), t))
        self.assertIn("Crime 10.0", W.reason(card(1, genres=["Crime"]), t))

    def test_turning_things_down_moves_the_taste_a_little(self):
        t0 = W.taste(lib())
        t1 = W.taste(lib(), {"feedback": {str(n): {"v": "no", "genres": ["Horror"]} for n in range(5)}})
        self.assertLess(t1["aff"]["Horror"], t0["aff"].get("Horror", 0))

    def test_seasons_of_one_show_are_one_reason(self):
        self.assertEqual(W.distinct(["Demon Slayer: A", "Demon Slayer: B", "Naruto"]), ["Demon Slayer: A", "Naruto"])


class Mine(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(me, "FILE", Path(tempfile.mkdtemp(prefix="eh-test-")) / "personal.json")
        p.start()
        self.addCleanup(p.stop)

    def test_daily_picks_stay_the_same_all_day_and_change_the_next(self):
        cards = [card(n, k) for k in W.KINDS for n in range(60)]
        d, new = W.daily(cards, me.load(), "2026-01-01")
        self.assertTrue(new and len(d["cards"]) == 7)
        me.set_daily(d)
        self.assertEqual(W.daily(cards[::-1], me.load(), "2026-01-01")[0], d)
        nxt = W.daily(cards, me.load(), "2026-01-02")[0]
        self.assertFalse({c["key"] for c in d["cards"]} & {c["key"] for c in nxt["cards"]})

    def test_queue_order_and_removal(self):
        for i in ("a", "b", "c"):
            me.act({"op": "queue", "id": i})
        self.assertEqual([q["id"] for q in me.act({"op": "queue", "id": "c", "to": 0})["queue"]], ["c", "a", "b"])
        self.assertEqual([q["id"] for q in me.act({"op": "queue", "id": "a", "to": "out"})["queue"]], ["c", "b"])

    def test_episodes_on_one_day_are_one_line(self):
        for _ in range(3):
            me.log("episodes", "tv", "Dark", ref="x", n=1)
        self.assertEqual([(e["title"], e["n"]) for e in me.load()["diary"]], [("Dark", 3)])

    def test_unknown_actions_are_refused(self):
        with self.assertRaises(ValueError):
            me.act({"op": "something-else"})

    def test_counting_an_episode_never_goes_backwards_after_a_sync(self):
        it = {"id": "x", "keys": [], "progress": {"done": 12, "total": 24, "unit": "episodes"}}
        core.apply_overrides([it], {"x": {"keys": [], "fields": {"progress": {"done": 9, "total": 24, "unit": "episodes", "bump": True}}}})
        self.assertEqual(it["progress"]["done"], 12)

    def test_only_catalogue_keys_are_looked_up(self):
        for bad in ("../config", "tmdb-movie-1/../../x", "", None, "steam-1?x=2"):
            with self.assertRaises(ValueError):
                lookup.title(bad, "k")


if __name__ == "__main__":
    unittest.main()
