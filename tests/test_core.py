"""Run with:  python -m unittest discover -s tests

These cover the parts where a silent mistake would damage a library: merging the same title from several sites,
keeping every site's rating, applying the user's own edits, and what gets sent back to Simkl.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ["OTIUM_GAMES"] = ""              # and never ask the real service
os.environ["OTIUM_DOOR"] = ""
os.environ["EH_HOME"] = tempfile.mkdtemp(prefix="eh-test-")          # never touch a real library
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import core  # noqa: E402
import crosssync  # noqa: E402


def item(source, title, **kw):
    return core.make_item(source, medium=kw.pop("medium", "movie"), title=title, **kw)


class Window(unittest.TestCase):
    def test_no_name_stands_for_a_colour_and_for_something_else(self):
        # The menu under your picture had no ground the second time it was opened: its style asked for the colour "Card" and got itself.
        import re
        s = (Path(__file__).resolve().parent.parent / "native" / "Otium" / "Look.xaml").read_text(encoding="utf-8")
        end = "</ResourceDictionary.ThemeDictionaries>"
        a, b = s.index("<ResourceDictionary.ThemeDictionaries>"), s.index(end) + len(end)
        names = lambda x: re.findall(r'x:Key="([^"]+)"', x)  # noqa: E731
        themed, plain = set(names(s[a:b])), names(s[:a] + s[b:])
        self.assertEqual(sorted(themed & set(plain)), [])
        self.assertEqual(len(plain), len(set(plain)))
        for key in re.findall(r"\{ThemeResource (\w+)\}", s):
            self.assertTrue(key in themed or key in plain or key == "SymbolThemeFontFamily", key)


class Merge(unittest.TestCase):
    def test_same_film_on_two_sites_becomes_one_title_with_both_ratings(self):
        a = item("imdb", "Inception", year=2010, status="completed", rating=9, ids={"imdb": "tt1375666"})
        b = item("letterboxd", "Inception", year=2010, status="completed", rating=8, ids={})
        (m,) = core.merge([a, b])
        self.assertEqual(sorted((r["source"], r["value"]) for r in m["ratings"]), [("imdb", 9.0), ("letterboxd", 8.0)])
        self.assertEqual(len(m["sources"]), 2)

    def test_matching_ids_win_over_different_spellings(self):
        a = item("simkl", "Kimetsu no Yaiba", medium="anime", ids={"mal": "38000"})
        b = item("mal", "Demon Slayer: Kimetsu no Yaiba", medium="anime", ids={"mal": "38000"})
        self.assertEqual(len(core.merge([a, b])), 1)

    def test_remakes_are_not_merged(self):
        a = item("imdb", "Dune", year=1984, ids={"imdb": "tt0087182"})
        b = item("imdb", "Dune", year=2021, ids={"imdb": "tt1160419"})
        self.assertEqual(len(core.merge([a, b])), 2)

    def test_same_name_different_kind_is_not_merged(self):
        self.assertEqual(len(core.merge([item("steam", "Control", medium="game"), item("imdb", "Control", year=2019)])), 2)

    def test_games_match_by_name_alone_across_stores(self):
        a = item("steam", "Valheim", medium="game", ids={"steam": "892970"})
        b = item("epic", "Valheim", medium="game")
        self.assertEqual(len(core.merge([a, b])), 1)

    def test_what_imdb_calls_a_game_is_not_a_series(self):
        a = item("simkl", "Grand Theft Auto V", medium="tv", year=2019, status="completed", ids={"imdb": "tt2103188", "tmdb": "311986", "simkl": "1222326"}, poster="https://simkl.in/x.jpg")
        b = item("imdb", "Grand Theft Auto V", medium="game", year=2013, rating=10, ids={"imdb": "tt2103188"})
        c = item("simkl", "Chernobyl", medium="tv", year=2019, ids={"imdb": "tt7366338", "tmdb": "87108"})
        raw = [a, b, c]
        core.settle_games(raw)
        game, series = sorted(core.merge(raw), key=lambda i: i["medium"])
        self.assertEqual((game["medium"], game["year"], game["status"], game["poster"]), ("game", 2013, "completed", None))
        self.assertNotIn("tmdb", game["ids"])
        self.assertEqual((series["medium"], series["ids"]["tmdb"]), ("tv", "87108"))

    def test_a_rating_is_never_lost_or_averaged(self):
        a = item("imdb", "Heat", year=1995, rating=10, ids={"imdb": "tt0113277"})
        b = item("simkl", "Heat", year=1995, rating=6, ids={"imdb": "tt0113277"})
        (m,) = core.merge([a, b])
        self.assertEqual({r["value"] for r in m["ratings"]}, {10.0, 6.0})


class Home(unittest.TestCase):
    def test_a_folder_that_is_set_but_empty_never_means_the_real_library(self):
        with mock.patch.dict(os.environ, {"EH_HOME": ""}), self.assertRaises(SystemExit):
            core._home()
        with mock.patch.dict(os.environ, {"EH_HOME": "somewhere"}):
            self.assertEqual(core._home(), Path("somewhere"))

    def test_the_store_copy_brings_the_library_once_and_leaves_the_old_one(self):
        base = Path(tempfile.mkdtemp(prefix="eh-test-"))
        old, home = base / "Otium", base / "LocalState" / "Library"
        for f in ("data/library.json", "data/covers/cache/a.png", "data/cache/world/movie.json", "exports/imdb/ratings.csv", "config.json"):
            (old / f).parent.mkdir(parents=True, exist_ok=True)
            (old / f).write_text("old")
        self.assertTrue(core._bring_library(home, old))
        self.assertEqual(sorted(p.relative_to(home).as_posix() for p in home.rglob("*") if p.is_file()),
                         ["config.json", "data/covers/cache/a.png", "data/library.json", "exports/imdb/ratings.csv"])
        self.assertTrue((old / "data" / "cache" / "world" / "movie.json").exists())
        (home / "data" / "library.json").write_text("new")
        self.assertFalse(core._bring_library(home, old))                    # never again, and never over what is there
        self.assertEqual((home / "data" / "library.json").read_text(), "new")
        self.assertFalse(core._bring_library(base / "Empty", base / "Nobody"))


class Titles(unittest.TestCase):
    def test_trademark_signs_and_case_do_not_matter(self):
        self.assertEqual(core.norm_title("Batman™: Arkham Knight"), core.norm_title("batman: arkham knight"))
        self.assertEqual(core.norm_title("The Matrix"), core.norm_title("Matrix"))


class Edits(unittest.TestCase):
    def test_your_edit_beats_the_site_and_survives_a_rebuild(self):
        (m,) = core.merge([item("imdb", "Heat", year=1995, status="planned", ids={"imdb": "tt0113277"})])
        out = core.apply_overrides([m], {m["id"]: {"keys": m["keys"], "fields": {"status": "completed", "my_rating": 9, "favorite": True}}})
        self.assertEqual((out[0]["status"], out[0]["my_rating"], out[0]["favorite"]), ("completed", 9, True))

    def test_an_edit_cannot_set_fields_it_should_not(self):
        (m,) = core.merge([item("imdb", "Heat", year=1995, ids={"imdb": "tt0113277"})])
        out = core.apply_overrides([m], {m["id"]: {"keys": m["keys"], "fields": {"sources": [], "ids": {}}}})
        self.assertTrue(out[0]["sources"])


class SimklSafety(unittest.TestCase):
    def lib_item(self, **kw):
        base = {"medium": "anime", "title": "Steins;Gate 0", "year": 2018, "status": "completed", "ids": {"simkl": "1", "mal": "30484"}}
        base.update(kw)
        return base

    def test_a_title_simkl_has_gets_status_and_rating(self):
        bucket, entry, rate, _ = crosssync.item_payload(self.lib_item(my_rating=9))
        self.assertEqual((bucket, entry["to"], rate["rating"]), ("shows", "completed", 9))

    def test_a_title_simkl_files_under_a_series_is_never_rated(self):
        _, entry, rate, notes = crosssync.item_payload(self.lib_item(ids={"mal": "30484"}, my_rating=9))
        self.assertIsNotNone(entry)
        self.assertIsNone(rate)
        self.assertTrue(notes)

    def test_games_and_music_are_never_sent(self):
        bucket, entry, rate, _ = crosssync.item_payload(self.lib_item(medium="game"))
        self.assertEqual((bucket, entry, rate), (None, None, None))

    def test_a_film_cannot_be_marked_as_watching(self):
        _, entry, _, _ = crosssync.item_payload(self.lib_item(medium="movie", status="in_progress"))
        self.assertEqual(entry["to"], "plantowatch")


class Pictures(unittest.TestCase):
    def test_a_game_wears_the_cover_steam_has_now_and_not_the_one_at_the_old_address(self):
        import tempfile
        from pathlib import Path
        d = Path(tempfile.mkdtemp(prefix="eh-core-"))
        old, new = "https://cdn.cloudflare.steamstatic.com/steam/apps/7/library_600x900.jpg", "https://shared.cloudflare.steamstatic.com/store_item_assets/steam/apps/7/abc/library_capsule.jpg"
        core.save_json(d / "sources" / "steam.json", {"source": "steam", "items": [core.make_item("steam", medium="game", title="A Game", ids={"steam": "7"}, poster=old), core.make_item("steam", medium="game", title="B", ids={"steam": "8"}, poster=old)]})
        core.save_json(d / "cache" / "steam.json", {"7": {"poster": new}, "8": {}})
        with mock.patch.multiple(core, DATA=d, SOURCES=d / "sources", LIBRARY=d / "library.json", OVERRIDES=d / "overrides.json"):
            self.assertEqual({i["title"]: i["poster"] for i in core.build_library()["items"]}, {"A Game": new, "B": old})

    def test_a_file_can_be_read_while_it_is_being_saved(self):
        # Windows refuses both for a moment when they meet: a page did not open because of it.
        import threading
        f, wrong, end = Path(tempfile.mkdtemp(prefix="eh-core-")) / "a.json", [], threading.Event()
        core.save_json(f, {"n": 0})

        def read():
            while not end.is_set():
                try:
                    if "n" not in core.load_json(f, {}):
                        wrong.append("empty")
                except Exception as e:
                    wrong.append(repr(e))
        readers = [threading.Thread(target=read) for _ in range(4)]
        [t.start() for t in readers]
        try:
            for n in range(300):
                core.save_json(f, {"n": n})
        finally:
            end.set()
            [t.join() for t in readers]
        self.assertEqual((wrong[:3], core.load_json(f), [p.name for p in f.parent.iterdir()]), ([], {"n": 299}, ["a.json"]))


if __name__ == "__main__":
    unittest.main()
