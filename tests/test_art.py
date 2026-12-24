"""Covers: found by the exact name, borrowed from the game an edition or a pack belongs to, and never guessed. No test here goes online."""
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

PAGES = {
    "Grand Theft Auto VI": ("2026 video game", "Grand_Theft_Auto_VI.png"),
    "Grand Theft Auto V": ("2013 video game", "Grand_Theft_Auto_V.png"),
    "Borat": ("2006 mockumentary directed by Larry Charles", "Borat_ver2.jpg"),
    "Glass Onion": ("1968 song by the Beatles", "Glass_Onion_single.jpg"),
    "Glass Onion: A Knives Out Mystery": ("2022 film by Rian Johnson", "Glass_Onion_poster.jpg"),
    "Discord": ("American online communication software", "Discord_screenshot.png"),
    "Valorant": ("2020 video game", "Valorant_logo.svg"),
}


def wikipedia(url, **_):
    """Wikipedia with only the articles above."""
    q = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
    names = q["titles"].split("|") if "titles" in q else [n for n in PAGES if n.lower().startswith(q["gsrsearch"].split(" 2")[0].lower())]
    pages = {str(n): {"title": t, "index": n, "description": PAGES[t][0], "pageimage": PAGES[t][1], "thumbnail": {"source": "https://upload.wikimedia.org/" + PAGES[t][1] + "?x=1"}}
             if t in PAGES else {"title": t, "missing": ""} for n, t in enumerate(names)}
    return json.dumps({"query": {"pages": pages}})


class Names(unittest.TestCase):
    def test_an_edition_also_goes_by_the_name_of_its_game(self):
        for title, game in {"Grand Theft Auto V: Premium Edition": "Grand Theft Auto V", "HUMANKIND Standard Edition": "HUMANKIND", "World War Z Year 1 Edition": "World War Z",
                            "Tomb Raider GAME OF THE YEAR EDITION": "Tomb Raider", "Rise of the Tomb Raider: 20 Year Celebration": "Rise of the Tomb Raider", "Skull and Bones Open Beta": "Skull and Bones"}.items():
            self.assertEqual(art.names(title), [title, game])

    def test_a_plain_name_has_no_other(self):
        for title in ("Celeste", "Grand Theft Auto VI", "Return Alive", "The Long Dark"):
            self.assertEqual(art.names(title), [title])

    def test_a_pack_without_a_dash_is_cut_only_to_a_game_you_have(self):
        self.assertIn("SYNCED", art.names("SYNCED Winterfest Bundle", {"synced"}))
        self.assertNotIn("Exclusive", art.names("Exclusive Outfits Pack", {"synced"}))

    def test_the_wide_store_picture_counts_as_no_cover(self):
        self.assertTrue(art.weak(None) and art.weak("https://cdn.cloudflare.steamstatic.com/steam/apps/12220/header.jpg"))
        self.assertTrue(art.weak("https://shared.cloudflare.steamstatic.com/store_item_assets/steam/apps/243470/portrait.png?t=1"))
        self.assertFalse(art.weak("https://cdn.cloudflare.steamstatic.com/steam/apps/12220/library_600x900.jpg"))


class Fill(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="eh-art-"))
        (self.dir / "cache").mkdir()
        art.SHUT["until"] = art.READ["at"] = 0
        import catalog
        import connectors
        import world
        self.http = mock.Mock(side_effect=lambda url, **k: wikipedia(url) if "wikipedia" in url else json.dumps({"products": []}))
        for p in (mock.patch.object(art, "DATA", self.dir), mock.patch.object(art, "build_library"), mock.patch.object(art, "LIBRARY", self.dir / "library.json"), mock.patch.object(art.time, "sleep"),
                  mock.patch.object(connectors, "http", self.http), mock.patch.object(catalog, "steam_find", return_value=[]), mock.patch.object(world, "steam_items", return_value=[])):
            p.start()
            self.addCleanup(p.stop)

    def run_on(self, *titles, cache=None):
        items = [{**core.make_item("epic", medium=m, title=t, year=y), "id": t} for t, m, y in titles]
        core.save_json(self.dir / "library.json", {"items": items})
        core.save_json(self.dir / "cache" / "art.json", cache or {})
        art.fill(lambda s: None)
        return {k: v["poster"] and v["poster"].split("/")[-1] for k, v in core.load_json(self.dir / "cache" / "art.json", {}).items()}

    def test_covers_come_from_the_article_about_that_very_title(self):
        got = self.run_on(("Grand Theft Auto VI", "game", None), ("Grand Theft Auto V: Premium Edition", "game", None), ("Borat", "movie", 2006), ("Glass Onion", "movie", 2022), ("Discord", "game", None))
        self.assertEqual(got, {"Grand Theft Auto VI": "Grand_Theft_Auto_VI.png", "Grand Theft Auto V: Premium Edition": "Grand_Theft_Auto_V.png", "Borat": "Borat_ver2.jpg",
                               "Glass Onion": "Glass_Onion_poster.jpg", "Discord": None})

    def test_a_wrong_picture_found_by_the_old_search_is_replaced(self):
        old = {"Grand Theft Auto VI": {"poster": "https://upload.wikimedia.org/Noun-artificial-intelligence.svg.png", "tried": 4}}
        self.assertEqual(self.run_on(("Grand Theft Auto VI", "game", None), cache=old)["Grand Theft Auto VI"], "Grand_Theft_Auto_VI.png")

    def test_a_cover_is_not_lost_when_nobody_has_it_any_more(self):
        old = {"Nowhere At All": {"poster": "https://x/right.jpg", "tried": 5}}
        self.assertEqual(self.run_on(("Nowhere At All", "game", None), cache=old)["Nowhere At All"], "right.jpg")

    def test_a_name_in_capitals_is_looked_up_the_way_an_article_writes_it(self):
        self.assertEqual([art.calm(t) for t in ("DEATH STRANDING", "METAL GEAR SOLID V: GROUND ZEROES", "Grand Theft Auto VIII", "NBA 2K21")],
                         ["Death Stranding", "Metal Gear Solid V: Ground Zeroes", "Grand Theft Auto VIII", "Nba 2K21"])
        art.READ["search"] = False
        self.addCleanup(art.READ.update, search=True)
        self.assertEqual(self.run_on(("GRAND THEFT AUTO VI", "game", None))["GRAND THEFT AUTO VI"], "Grand_Theft_Auto_VI.png")

    def test_a_suggestion_without_a_cover_gets_one_too(self):
        import shelves
        import world
        card = {"key": "steam-9", "medium": "game", "title": "Grand Theft Auto V\u2122", "year": 2013, "poster": "https://x/portrait.png", "alt_poster": "https://x/header.jpg"}
        core.save_json(self.dir / "game.json", {"cards": {"steam-9": card}})
        with mock.patch.object(world, "pool_path", return_value=self.dir / "game.json"):
            self.assertEqual(shelves.from_card(card)["poster"], "https://x/header.jpg")
            self.run_on(("Celeste", "game", 2018))
        tile = shelves.from_card(card)
        self.assertEqual((tile["title"], tile["poster"]), ("Grand Theft Auto V", "https://upload.wikimedia.org/Grand_Theft_Auto_V.png"))

    def test_an_opened_page_finds_its_cover_without_waiting(self):
        it = {"id": "steam-9", "medium": "game", "title": "Grand Theft Auto V", "year": 2013, "ids": {}, "extra": {}}
        art.ASKED[:] = [art.time.time()] * art.A_MINUTE
        self.assertIsNone(art.one(it))
        art.ASKED.clear()
        self.assertEqual(art.one(it), "https://upload.wikimedia.org/Grand_Theft_Auto_V.png")
        self.assertEqual(art.cover("steam-9"), art.one(it))

    def test_a_logo_is_only_taken_when_there_is_nothing_else(self):
        self.assertEqual(self.run_on(("Valorant", "game", None))["Valorant"], "Valorant_logo.svg")

    def test_a_logo_stands_in_until_the_search_has_had_its_turn(self):
        art.READ["search"] = False
        self.addCleanup(art.READ.update, search=True)
        self.assertEqual(self.run_on(("VALORANT", "game", None))["VALORANT"], "Valorant_logo.svg")
        self.assertEqual([i["title"] for i in art.waiting()], ["VALORANT"])

    def test_what_was_found_is_not_looked_for_again_and_a_refusal_is(self):
        self.run_on(("Grand Theft Auto VI", "game", None))
        asked = self.http.call_count
        art.fill(lambda s: None)
        self.assertEqual(self.http.call_count, asked)
        with mock.patch("connectors.http", side_effect=RuntimeError("HTTP 429")):
            art.READ["at"] = 0
            self.assertIsNone(self.run_on(("Borat", "movie", 2006))["Borat"])
        art.SHUT["until"] = art.READ["at"] = 0
        art.fill(lambda s: None)
        self.assertTrue(core.load_json(self.dir / "cache" / "art.json", {})["Borat"]["poster"].endswith("Borat_ver2.jpg"))


if __name__ == "__main__":
    unittest.main()
