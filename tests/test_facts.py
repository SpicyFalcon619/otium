"""Year, kinds and maker of titles that came with only a name; duplicates and editions. No test here goes online."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlsplit

os.environ["OTIUM_GAMES"] = ""              # and never ask the real service
os.environ["OTIUM_DOOR"] = ""
os.environ.setdefault("EH_HOME", tempfile.mkdtemp(prefix="eh-test-"))          # never touch a real library
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import art  # noqa: E402
import core  # noqa: E402
import facts  # noqa: E402
import world as W  # noqa: E402

PAGES = {
    "Grand Theft Auto VI": ("2026 video game", "Grand Theft Auto VI is a 2026 action-adventure game developed and published by Rockstar Games. It is the eighth main entry."),
    "Rocket League": ("2015 video game", "Rocket League is a 2015 vehicular soccer video game developed and published by Psyonix for various home consoles."),
    "Dispatch (video game)": ("2025 video game", "Dispatch is a 2025 episodic adventure game developed and published by the American developer AdHoc Studio. It is set in Los Angeles."),
    "Control (video game)": ("2019 video game", "Control is a 2019 action-adventure game developed by Remedy Entertainment and published by 505 Games."),
    "Borat": ("2006 mockumentary directed by Larry Charles", "Borat is a 2006 mockumentary black comedy film directed by Larry Charles."),
    "Discord": ("American online communication software", "Discord is an instant messaging platform."),
}


def wikipedia(url, **_):
    q = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
    names = q["titles"].split("|") if "titles" in q else []
    return json.dumps({"query": {"pages": {str(n): {"title": t, "description": PAGES[t][0], "extract": PAGES[t][1]} if t in PAGES else {"title": t, "missing": ""} for n, t in enumerate(names)}}})


def steam(name, votes=10, year=2020, **kw):
    return {"title": name, "votes": votes, "year": year, "genres": ["Action"], "creator": "Somebody", "poster": "https://x/library_600x900.jpg", "alt_poster": None, **kw}


class Fill(unittest.TestCase):
    def setUp(self):
        self.dir, self.shop = Path(tempfile.mkdtemp(prefix="eh-facts-")), []
        (self.dir / "cache").mkdir()
        art.SHUT["until"] = art.READ["at"] = 0
        import catalog
        import connectors
        self.wiki = wikipedia
        for p in (mock.patch.object(art, "DATA", self.dir), mock.patch.object(facts, "build_library"), mock.patch.object(art, "LIBRARY", self.dir / "library.json"), mock.patch.object(art.time, "sleep"), mock.patch.object(facts, "FILE", self.dir / "cache" / "facts.json"),
                  mock.patch.object(connectors, "http", side_effect=lambda url, **k: self.wiki(url) if "wikipedia" in url else json.dumps({"products": []})),
                  mock.patch.object(catalog, "steam_find", side_effect=lambda *a: [{"name": c["title"], "c": c} for c in self.shop]), mock.patch.object(W, "steam_card", side_effect=lambda x, **k: x["c"])):
            p.start()
            self.addCleanup(p.stop)

    def run_on(self, *titles):
        core.save_json(self.dir / "library.json", {"items": [{**core.make_item("epic", medium=m, title=t, year=y), "id": t} for t, m, y in titles]})
        facts.fill(lambda s: None)
        return core.load_json(facts.FILE, {})

    def test_the_article_says_when_what_and_by_whom(self):
        got = self.run_on(("Grand Theft Auto VI", "game", None), ("Rocket League", "game", None), ("Dispatch", "game", None), ("Borat", "movie", 2006))
        self.assertEqual({t: (f["year"], f["genres"], f.get("creator")) for t, f in got.items()}, {
            "Grand Theft Auto VI": (2026, ["Action", "Adventure"], "Rockstar Games"), "Rocket League": (2015, ["Racing", "Sports"], "Psyonix"),
            "Dispatch": (2025, ["Story Rich", "Adventure"], "AdHoc Studio"), "Borat": (2006, ["Comedy"], None)})

    def test_looking_for_a_picture_does_not_lose_what_was_known(self):
        it = {**core.make_item("epic", medium="game", title="Quiet Game", year=2017), "id": "q", "genres": ["Racing"]}
        core.save_json(self.dir / "library.json", {"items": [it]})
        core.save_json(facts.FILE, {"q": {"year": 2017, "genres": ["Racing"], "creator": "Quay", "tried": 1, "at": 0}})
        facts.fill(lambda s: None)
        got = core.load_json(facts.FILE, {})["q"]
        self.assertEqual((got["year"], got["genres"], got["creator"], got["tried"]), (2017, ["Racing"], "Quay", facts.FORM))

    def test_another_edition_does_not_date_the_game(self):
        self.shop = [steam("Control Ultimate Edition", year=2020)]
        got = self.run_on(("Control", "game", None))["Control"]
        self.assertEqual((got["year"], got["creator"]), (2019, "Somebody"))

    def test_a_longer_name_lends_its_picture_only_by_the_same_maker_in_the_same_year(self):
        self.shop = [steam("Dispatch: A Hero's Desk", year=2025, creator="AdHoc Studio", bd="right"), steam("Dispatch 2", year=2030, creator="AdHoc Studio", bd="wrong"), steam("Dispatch Simulator", year=2025, bd="wrong")]
        self.assertEqual(self.run_on(("Dispatch", "game", None))["Dispatch"]["bd"], "right")
        self.shop = self.shop[1:]
        facts.FILE.unlink()
        self.assertNotIn("bd", self.run_on(("Dispatch", "game", 2025))["Dispatch"])

    def test_a_game_that_is_only_announced_is_not_the_one_you_own(self):
        self.shop = [steam("BioShock Edition", year=2028, soon=True), steam("BioShock", year=2007)]
        self.assertEqual(self.run_on(("BioShock: The Collection", "game", None))["BioShock: The Collection"]["year"], 2007)

    def test_gifts_and_apps_are_called_what_they_are(self):
        got = self.run_on(("Fall Guys - Giddy Gift", "game", None), ("Discord", "game", None))
        self.assertEqual([f.get("what") for f in got.values()], ["Add-on", "App"])

    def test_a_refusal_keeps_what_was_answered_and_asks_again_for_the_rest(self):
        asked = []

        def refuses(url, **k):
            asked.append(url)
            if len(asked) > 1:
                raise RuntimeError("HTTP 429 from en.wikipedia.org")
            return wikipedia(url)
        self.wiki = refuses
        got = self.run_on(*[(t, "game", None) for t in ("Grand Theft Auto VI", *[f"Unknown {n}" for n in range(30)])])
        self.assertEqual((got["Grand Theft Auto VI"]["year"], got["Grand Theft Auto VI"]["tried"]), (2026, facts.FORM))
        self.assertEqual(got["Unknown 29"]["tried"], 0)
        self.wiki = wikipedia
        art.SHUT["until"] = 0
        self.assertEqual(len(facts.waiting()), 30)


    def test_the_first_round_never_searches(self):
        searched = []
        self.wiki = lambda url, **k: (searched.append(url) if "gsrsearch" in url else None, wikipedia(url))[1]
        self.addCleanup(art.READ.update, search=True)
        art.READ["search"] = False
        got = self.run_on(("Grand Theft Auto VI", "game", None), ("Nobody Knows This", "game", None))
        self.assertEqual((searched, got["Grand Theft Auto VI"]["year"], got["Nobody Knows This"]["tried"]), ([], 2026, 0))
        art.READ["search"] = True
        facts.fill(lambda s: None)
        self.assertEqual((len(searched), core.load_json(facts.FILE, {})["Nobody Knows This"]["tried"]), (1, facts.FORM))


class Same(unittest.TestCase):
    def test_a_title_known_by_name_only_joins_the_one_with_that_number(self):
        raw = [core.make_item("history", medium="tv", title="Dark"), core.make_item("simkl", medium="tv", title="Dark", year=2017, ids={"tmdb": "70523"}), core.make_item("simkl", medium="movie", title="Dark", year=2015, ids={"tmdb": "1"})]
        known = {core.stable_id(raw[0]): {"tmdb": 70523, "kind": "tv"}}
        self.assertEqual(sorted((i["medium"], i["year"]) for i in core.merge(raw, known)), [("movie", 2015), ("tv", 2017)])

    def test_an_edition_joins_its_game_but_a_gift_or_another_steam_page_does_not(self):
        raw = [core.make_item("imdb", medium="game", title="Grand Theft Auto V", year=2013), core.make_item("epic", medium="game", title="Grand Theft Auto V: Premium Edition"),
               core.make_item("epic", medium="game", title="Albion Online"), core.make_item("epic", medium="game", title="Albion Online Free Welcome Gift"),
               core.make_item("steam", medium="game", title="Metro 2033", ids={"steam": "1"}), core.make_item("steam", medium="game", title="Metro 2033 Redux", ids={"steam": "2"})]
        core.settle_editions(raw)
        self.assertEqual(sorted(i["title"] for i in core.merge(raw)), ["Albion Online", "Albion Online Free Welcome Gift", "Grand Theft Auto V", "Metro 2033", "Metro 2033 Redux"])


class Shop(unittest.TestCase):
    ITEM = {"appid": 7, "type": 0, "name": "A Game", "tagids": [1], "content_descriptorids": [3], "release": {"steam_release_date": 1199404800, "original_release_date": 1003622400}}

    def test_a_game_is_as_old_as_it_is_and_yours_is_never_left_out(self):
        with mock.patch.object(W, "steam_tags", return_value={1: "Sexual Content"}):
            self.assertIsNone(W.steam_card(self.ITEM))
            self.assertEqual(W.steam_card(self.ITEM, mine=True)["year"], 2001)

    def look(self, assets, **kw):
        with mock.patch.object(W, "steam_tags", return_value={}):
            c = W.steam_card({"appid": 7, "type": 0, "name": "Watch_Dogs\u2122", "assets": {"asset_url_format": "steam/apps/7/${FILENAME}?t=1", "header": "header.jpg", **assets}, **kw})
        return c["title"], (c["poster"] or "").split("/")[-1], (c["bd"] or "").split("/")[-1]

    def test_the_cover_steam_makes_by_itself_is_not_a_cover(self):
        self.assertEqual(self.look({"library_capsule": "portrait.png"}), ("Watch_Dogs", "header.jpg?t=1", ""))
        self.assertEqual(self.look({"library_capsule": "ab12/library_capsule.jpg"})[1], "library_capsule.jpg?t=1")

    def test_behind_the_page_is_the_studios_picture_or_else_the_game_itself(self):
        shots = {"all_ages_screenshots": [{"filename": "steam/apps/7/ss_b.jpg?t=1", "ordinal": 2}, {"filename": "steam/apps/7/ss_a.jpg?t=1", "ordinal": 1}]}
        grown = {"mature_content_screenshots": [{"filename": "steam/apps/7/ss_c.jpg?t=1"}]}
        self.assertEqual(self.look({"library_hero": "library_hero.jpg", "page_background": "page.jpg"}, screenshots=shots)[2], "library_hero.jpg?t=1")
        self.assertEqual(self.look({"page_background": "page_bg_generated_v6b.jpg"}, screenshots=shots)[2], "ss_a.1920x1080.jpg?t=1")
        self.assertEqual(self.look({}, screenshots=grown)[2], "ss_c.1920x1080.jpg?t=1")
        self.assertEqual(self.look({"page_background": "page_bg_generated_v6b.jpg"}, screenshots=grown, content_descriptorids=[1])[2], "page_bg_generated_v6b.jpg?t=1")

    def test_suggestions_from_before_an_update_are_read_again_once(self):
        import random
        path = Path(tempfile.mkdtemp(prefix="eh-pool-")) / "game.json"
        old = {"key": "steam-7", "medium": "game", "title": "A Game", "year": 2008, "because": ["x"], "tags": ["gem"], "source": "Steam", "poster": "p"}
        item = {**self.ITEM, "content_descriptorids": [], "tagids": [], "assets": {"asset_url_format": "a/${FILENAME}", "header": "header.jpg"}}
        with mock.patch.object(W, "pool_path", side_effect=lambda k: path.with_name(f"{k}.json")), mock.patch.object(W, "_get", side_effect=RuntimeError), mock.patch.object(W, "steam_tags", return_value={}), \
                mock.patch.object(W, "steam_items", side_effect=lambda ids: [item] if "7" in ids else []):
            core.save_json(path, {"at": W.time.time(), "cards": {"steam-7": old}})
            self.assertIn("game", W.stale())
            W._merge("game", W.pool_games({"items": []}, {"play": {}, "aff": {}}, random.Random(1)))
            now = core.load_json(path, {})["cards"]["steam-7"]
            self.assertEqual((now["year"], now["tags"], now["because"]), (2001, ["gem"], ["x"]))
            self.assertNotIn("game", W.stale())


if __name__ == "__main__":
    unittest.main()
