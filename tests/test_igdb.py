"""Games out of IGDB, through the small service that keeps the secret: what it answers, how politely it asks, and the pages made of it."""
import json
import shutil
import subprocess
import time
import unittest
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

from test_door import REAL, near
from test_app import SAFE, Clean

import catalog  # noqa: E402
import gamebook as G  # noqa: E402
import igdb as I  # noqa: E402
import images  # noqa: E402
import lookup as L  # noqa: E402
import pages  # noqa: E402
import world as W  # noqa: E402

HERE = Path(__file__).resolve().parent
NODE = shutil.which("node")


@unittest.skipUnless(SAFE and NODE, "needs Node, and a temporary folder")
class Games(Clean):
    @classmethod
    def setUpClass(cls):
        cls.run_ = subprocess.Popen([NODE, str(HERE / "games.mjs"), str(HERE.parent / "service" / "games.js")], stdout=subprocess.PIPE, text=True)
        cls.at, cls.behind = [f"http://127.0.0.1:{int(p)}" for p in cls.run_.stdout.readline().split()]

    @classmethod
    def tearDownClass(cls):
        cls.run_.kill()
        cls.run_.wait()
        cls.run_.stdout.close()

    def setUp(self):
        super().setUp()
        I.KNOWN.clear()
        for p in (mock.patch.object(I, "AT", self.at), mock.patch("urllib.request.urlopen", near)):
            p.start()
            self.addCleanup(p.stop)

    def ask(self, what):
        try:
            with REAL(f"{self.at}/api/games/{what}", timeout=20) as r:
                return r.status, json.loads(r.read()), r.headers["Cache-Control"]
        except urllib.error.HTTPError as e:
            with e:
                return e.code, json.loads(e.read()), e.headers["Cache-Control"]

    def test_the_search_leaves_out_add_ons_and_what_is_not_for_everyone(self):
        status, got, keep = self.ask("search?q=night%20harbor")
        self.assertEqual((status, [g["id"] for g in got["games"]]), (200, [1, 2]))
        self.assertIn("s-maxage=86400", keep)

    def test_a_game_is_found_by_number_by_steam_and_by_name_and_year(self):
        for q, want in (("id=2", 2), ("steam=777", 2), ("name=NIGHT%20harbor", 2), ("name=Night%20Harbor&year=2005", 1), ("name=Night%20Harbor&year=2022", 2)):
            status, got, keep = self.ask("one?" + q)
            self.assertEqual((status, got.get("id")), (200, want), q)
            self.assertIn("s-maxage=604800", keep)
        self.assertEqual(self.ask("one?name=Night%20Harbor&year=1999")[0], 404)
        self.assertEqual(self.ask("one?name=Night")[0], 404, "half a name is not a name")
        self.assertEqual(self.ask("one?id=4")[0], 404)

    def test_nothing_but_a_question_about_a_game_gets_through(self):
        for q in ("one", "one?id=1;drop", "one?id=1&steam=x", "one?steam=-1", "one?name=a&year=20055", "one?name=" + "a" * 121, "search?q=a", "search", "search?q=" + "a" * 81):
            self.assertEqual(self.ask(q)[0], 400, q)
        self.ask("search?q=" + "harbor%22%3B%20fields%20%2A%3B%20where%20id%20%3D%201%3B%5C")
        said = [s for s in json.loads(REAL(self.behind + "/seen").read())["said"] if "harbor fields" in s]
        self.assertEqual({s.count(";") for s in said}, {4})          # the four parts that are ours, and none of theirs
        self.assertTrue(all('"harbor fields * where id = 1"' in s for s in said) and len(said) == 2)

    def test_it_asks_no_faster_than_it_may_and_gets_a_new_permission_by_itself(self):
        with ThreadPoolExecutor(8) as pool:
            got = list(pool.map(lambda n: self.ask(f"one?id={n}")[0], [1, 2, 5, 1, 2, 5]))
        self.assertEqual(got, [200] * 6)
        seen = json.loads(REAL(self.behind + "/seen").read())
        self.assertEqual(seen["tokens"], 2)
        t = seen["times"]
        self.assertGreaterEqual(min(b - a for a, b in zip(t, t[4:])), 950, "never more than four in a second")
        self.assertLessEqual(seen["most"], 8)

    def test_a_failure_is_not_remembered(self):
        status, _, keep = self.ask("search?q=breaks")
        self.assertEqual((status, keep), (502, "no-store"))
        REAL(self.at + "/off").read()
        self.addCleanup(lambda: REAL(self.at + "/on").read())
        self.assertEqual(self.ask("one?id=2")[::2], (503, "no-store"))
        self.assertIsNone(I.find(id=2))

    def test_the_page_has_everything(self):
        got = L.title("igdb-2", None)
        c, facts = got["card"], dict(got["facts"])
        self.assertEqual((c["title"], c["year"], c["creator"], c["genres"], c["ids"]), ("Night Harbor", 2023, "Quay", ["Shooter", "Horror"], {"igdb": "2", "steam": "777"}))
        self.assertEqual(c["bd"], "https://images.igdb.com/igdb/image/upload/t_1080p/ar2.jpg", "the drawing without the name in it")
        self.assertEqual((facts["Published by"], facts["Released"], facts["Takes about"], facts["With everything"], facts["Plays on"]), ("Pier", "6 May 2023", "16 hours", "30 hours", "PS5, Windows"))
        self.assertEqual([(s["label"], s["value"]) for s in got["scores"]], [("Critics", "88"), ("Players", "90")])
        self.assertEqual([v["tube"] for v in got["videos"]], ["dQw4w9WgXcQ"], "only a real number of a video")
        self.assertEqual([x["key"] for x in got["related"]], ["igdb-1", "igdb-2", "igdb-13"], "the original of a remake, but no editions, no demos, nothing from another series")
        self.assertEqual([x["key"] for x in got["similar"]], ["igdb-5"], "nothing twice")
        self.assertTrue(images.allowed(c["poster"]), "the picture may be fetched")

    def test_the_whole_page_opens_and_the_game_can_be_kept(self):
        import actions
        got = pages.title({"key": "igdb-2", "full": "1"})
        near = got["rows"][0]
        self.assertEqual([(t["title"], t["sub"]) for t in near["tiles"]], [("Night Harbor", "2005"), ("Night Harbor", "This one"), ("Night Harbor: The Pier", "2024")])
        self.assertEqual(len(pages.title({"key": "igdb-5", "full": "1"})["title"]), len("Harbor Lights"))
        done = actions.do({"op": "status", "key": "igdb-5", "status": "planned"}, pages.card)
        it = next(i for i in pages.library()["items"] if i["id"] == done["id"])
        self.assertEqual((it["title"], it["status"], it["ids"], L.key_for(it)), ("Harbor Lights", "planned", {"igdb": "5"}, "igdb-5"))

    def test_a_time_that_cannot_be_is_left_out(self):
        h = lambda a, b, c, n=9, modes=("Single player",): [x[1] for x in I.lasts({"time": {"story": a * 3600, "normal": b * 3600, "full": c * 3600, "count": n}, "modes": list(modes)})]     # noqa: E731
        self.assertEqual(h(43, 115, 173), ["115 hours", "173 hours"])
        self.assertEqual(h(10, 0, 0), ["10 hours"])
        for odd in ((837, 3678, 180), (3, 4, 2), (1, 14, 140), (32, 847, 1792), (43, 115, 173, 2), (5, 9, 20, 9, ("Multiplayer",)), (5, 9, 20, 9, ("Single player", "Battle Royale"))):
            self.assertEqual(h(*odd), [], odd)

    def test_one_that_came_from_wikipedia_gets_the_better_page_and_stays_the_same_title(self):
        article = {"pageid": 7, "title": "Night Harbor (2023 video game)", "description": "2023 video game", "extract": "Dull.", "pageprops": {"wikibase_item": "Q1"}, "thumbnail": {"source": "https://upload.wikimedia.org/a.jpg"}}
        meta = {"P444": [{"rank": "normal", "mainsnak": {"datavalue": {"value": "93/100"}}, "qualifiers": {"P447": [{"datavalue": {"value": {"id": "Q150248"}}}]}}]}
        with mock.patch.object(G, "article", lambda p: article), mock.patch.object(G, "claims", lambda q: meta), mock.patch.object(G, "names", lambda i: {}):
            got = G.page("7")
        self.assertEqual((got["card"]["key"], got["card"]["ids"]["igdb"], got["card"]["overview"]), ("wiki-7", "2", "A town by the sea."))
        self.assertEqual([(s["label"], s["value"]) for s in got["scores"]], [("Metacritic", "93"), ("Players", "90")])
        with mock.patch.object(G, "article", lambda p: article), mock.patch.object(G, "claims", side_effect=RuntimeError):
            self.assertEqual(G.page("7")["scores"][0]["label"], "Critics")

    def test_the_search_of_the_app_has_console_games_and_none_from_wikipedia(self):
        steam = {"key": "steam-777", "medium": "game", "title": "Night Harbor", "year": 2023, "poster": "https://p", "ids": {"steam": "777"}, "votes": 9}
        wiki = [{"key": "wiki-7", "medium": "game", "title": "Night Harbor Stories", "poster": "https://p", "ids": {}}, {"key": "wiki-8", "medium": "book", "title": "Night Harbor Tales", "poster": "https://p", "ids": {}}]
        with mock.patch.object(catalog, "steam_find", lambda *a: [{"name": "x"}]), mock.patch.object(W, "steam_tags", lambda: None), mock.patch.object(W, "steam_card", lambda x, **k: dict(steam)), mock.patch.object(catalog, "wiki_search", lambda *a: [dict(w) for w in wiki]):
            catalog.ASKED.clear()
            for _ in range(30):
                got = catalog.search("night harbor", None, W.Have({"items": []}), "game")
                if not got["more"]:
                    break
            catalog.ASKED.clear()
        self.assertEqual([c["key"] for c in got["items"] if c["medium"] == "game"], ["steam-777", "igdb-1"], "the old one is another game, the new one is on Steam")
        self.assertGreater(pages.fame(I.card({"id": 5, "name": "H", "hypes": 700})), pages.fame(I.card({"id": 6, "name": "H", "votes": 30})))

    def test_a_library_game_without_a_cover_or_a_year_gets_them_from_there(self):
        import art
        import facts
        import core
        items = [{**core.make_item("epic", medium="game", title=t, year=y, ids=ids), "id": t} for t, y, ids in (("NIGHT HARBOR", 2023, {}), ("Harbor Lights: Gold Edition", None, {}), ("Sold Somewhere", None, {"steam": "777"}), ("Nowhere At All", None, {}), ("Harbor Lights Bonus Pack", None, {}))]
        shut = lambda url, **k: json.dumps({"products": []}) if "gog" in url else json.loads("x") if "wikipedia" in url else REAL(url, timeout=20).read().decode()     # noqa: E731
        def web(url, **k):
            if url.startswith(self.at):
                try:
                    return shut(url)
                except urllib.error.HTTPError as e:
                    e.close()
                    raise RuntimeError(f"HTTP {e.code} from here") from None
            if "gog" in url:
                return shut(url)
            raise RuntimeError("HTTP 429 from there")
        core.save_json(art.LIBRARY, {"items": items})
        with mock.patch("connectors.http", web), mock.patch.object(catalog, "steam_find", lambda *a: []), mock.patch.object(W, "steam_items", lambda ids: []), mock.patch.object(art, "build_library"), mock.patch.object(facts, "build_library"), \
                mock.patch.object(facts, "_scenes", lambda games: {}), mock.patch.object(art, "shown", lambda: []), mock.patch.object(art.time, "sleep"):
            facts.fill(lambda s: None)
            art.fill(lambda s: None)
            got, covers = core.load_json(facts.FILE, {}), core.load_json(art.DATA / "cache" / "art.json", {})
            self.assertEqual([(got[t].get("year"), got[t].get("creator"), covers[t]["poster"] and covers[t]["poster"].split("/")[-1]) for t in got],
                             [(2023, "Quay", "co2.jpg"), (2026, None, "co5.jpg"), (2023, "Quay", "co2.jpg"), (None, None, None), (None, None, None)])
            self.assertEqual(got["Harbor Lights Bonus Pack"].get("what"), "Add-on", "a pack is not the game")
            self.assertNotIn("score", got["NIGHT HARBOR"], "what players say there is not what Steam says")
            I.KNOWN.clear()
            facts.FILE.unlink()
            (art.DATA / "cache" / "art.json").unlink()
            with mock.patch.object(I, "AT", "http://127.0.0.1:9"):
                facts.fill(lambda s: None)
                art.fill(lambda s: None)
            later = time.time() + 2 * 86400
            for name, cache, mod in (("facts", facts.FILE, facts), ("covers", art.DATA / "cache" / "art.json", art)):
                self.assertEqual(len(mod.waiting(items, core.load_json(cache, {}), later)), len(items), f"{name}: it was away, so it is asked again soon")

    def test_themes_leave_out_what_stands_above_them_as_a_kind(self):
        card = {"key": "igdb-1", "medium": "game", "title": "Night Harbor", "year": 2023, "genres": ["Action", "Horror", "Sci-Fi"], "ids": {"igdb": "1"}}
        with mock.patch.object(pages, "_find", lambda k: dict(card)), mock.patch.object(L, "title", lambda *a: {"card": dict(card), "themes": ["Action", "Horror", "Science fiction", "Open world"]}):
            self.assertEqual(pages.title({"key": "igdb-1", "full": "1"})["themes"], "Open world")

    def test_a_steam_game_learns_how_long_it_takes(self):
        card = {"key": "steam-777", "medium": "game", "title": "Night Harbor", "year": 2023, "poster": "https://x/library_600x900.jpg", "ids": {"steam": "777"}, "labels": [], "genres": [], "overview": "", "creator": "Quay", "date": "2023-05-06"}
        with mock.patch.object(W, "steam_items", lambda ids: [{}]), mock.patch.object(W, "steam_card", lambda x, **k: dict(card)), mock.patch.object(W, "_get", side_effect=lambda url, **k: {} if "steampowered" in url else json.loads(near(url).read())):
            self.assertEqual(dict(L._steam("777")["facts"])["Takes about"], "16 hours")
            with mock.patch.object(I, "AT", ""):
                self.assertNotIn("Takes about", dict(L._steam("777")["facts"]))


if __name__ == "__main__":
    unittest.main()
