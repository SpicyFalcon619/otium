"""A cover of your own choice: worn everywhere the title appears, under every name it has, and taken back without a trace."""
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
sys.path[:0] = [str(Path(__file__).resolve().parent.parent / "scripts"), str(Path(__file__).resolve().parent.parent)]

import core  # noqa: E402
import covers as V  # noqa: E402
import pages  # noqa: E402
import shelves as S  # noqa: E402
import world as W  # noqa: E402

SAFE = str(core.HOME).startswith(tempfile.gettempdir()) or "eh-test-" in str(core.HOME)
NEW, SCENE = "https://image.tmdb.org/t/p/w500/new.jpg", "https://image.tmdb.org/t/p/w1280/scene.jpg"


def item(n=1, kind="movie", **more):
    return {"id": f"tmdb-{n}", "medium": kind, "title": f"Title {n}", "year": 2020, "status": "completed", "rating": 9, "ids": {"tmdb": str(n)}, "genres": ["Drama"], "sources": [], "ratings": [], "dates": {}, "progress": {},
            "poster": "https://image.tmdb.org/t/p/w500/old.jpg", "extra": {"backdrop": "https://image.tmdb.org/t/p/w1280/oldscene.jpg"}, **more}


def card(n=1, kind="movie", **more):
    return {"key": f"tmdb-{kind}-{n}", "medium": kind, "title": f"Title {n}", "year": 2020, "genres": ["Drama"], "ids": {"tmdb": str(n)}, "score": 8, "votes": 900, "source": "TMDB", "poster": "https://image.tmdb.org/t/p/w500/old.jpg", "bd": None, **more}


@unittest.skipUnless(SAFE, "refuses to run on anything but a temporary folder")
class Covers(unittest.TestCase):
    def setUp(self):
        V.FILE.unlink(missing_ok=True)
        V.BOOK.update(all=None, by={})
        V.KEPT.clear()
        net = mock.patch("urllib.request.urlopen", side_effect=AssertionError("a test asked the internet"))
        net.start()
        self.addCleanup(mock.patch.stopall)

    def test_nothing_chosen_changes_nothing(self):
        it = item()
        self.assertEqual(S.from_item(it), S.usual_item(it))
        self.assertEqual(S.from_card(card()), S.usual_card(card()))

    def test_a_cover_is_worn_by_the_title_and_by_its_card(self):
        it = item()
        self.assertEqual(V.choose(it, None, None, "poster", NEW), "")
        self.assertEqual(S.from_item(it)["poster"], NEW)
        self.assertEqual(S.from_card(card())["poster"], NEW)                 # the same film on a shelf of suggestions
        self.assertEqual(S.from_item(item(2))["poster"], item(2)["poster"])
        self.assertEqual(S.from_card(card(1, "tv"))["poster"], card()["poster"])     # series 1 is not film 1
        self.assertEqual(S.from_item(it)["back"], it["extra"]["backdrop"])

    def test_chosen_on_a_suggestion_it_stays_after_adding(self):
        V.choose(None, card(), "tmdb-movie-1", "back", SCENE)
        t = S.from_item(item())
        self.assertEqual((t["wide"], t["back"]), (SCENE, SCENE))

    def test_a_damaged_file_is_put_aside(self):
        V.FILE.parent.mkdir(parents=True, exist_ok=True)
        V.FILE.write_text("[{", encoding="utf-8")
        self.assertEqual(S.from_item(item())["poster"], item()["poster"])
        self.assertTrue(list((core.BACKUPS / "damaged").glob("covers-*.json")))

    def test_it_is_kept_on_disk_and_read_again(self):
        V.choose(item(), None, None, "poster", NEW)
        V.BOOK.update(all=None, by={})
        self.assertEqual(S.from_item(item())["poster"], NEW)

    def test_cover_and_big_picture_do_not_disturb_each_other(self):
        it = item()
        V.choose(it, None, None, "poster", NEW)
        self.assertEqual(V.choose(it, None, None, "back", SCENE), "")
        self.assertEqual(V.choose(it, None, None, "poster", ""), NEW)         # what it was, for the way back
        t = S.from_item(it)
        self.assertEqual((t["poster"], t["back"]), (it["poster"], SCENE))
        V.choose(it, None, None, "back", "")
        self.assertEqual(core.load_json(V.FILE, None), [])

    def test_seasons_of_an_anime_share_a_number_and_keep_their_own_covers(self):
        one, two = item(5, "anime", id="a1", ids={"tmdb": "7", "anilist": "100"}), item(5, "anime", id="a2", ids={"tmdb": "7", "anilist": "200"})
        V.choose(one, None, None, "poster", NEW)
        self.assertEqual((S.from_item(one)["poster"], S.from_item(two)["poster"]), (NEW, two["poster"]))

    def test_only_pictures_from_known_places(self):
        for bad in ("https://example.com/a.jpg", "http://image.tmdb.org/t/p/w500/a.jpg", "otium:../../config.json", "cover-1.jpg", "otium:cover-12345678.jpg", "file:///c:/a.jpg"):
            with self.assertRaises(ValueError, msg=bad):
                V.choose(item(), None, None, "poster", bad)
        with self.assertRaises(ValueError):
            V.choose(item(), None, None, "title", NEW)
        with self.assertRaises(ValueError):
            V.choose(None, None, None, "poster", NEW)

    def test_a_picture_from_this_pc(self):
        V.OWN.mkdir(parents=True, exist_ok=True)
        mine, idle, other = V.OWN / "cover-1234567890.jpg", V.OWN / "cover-1234567891.jpg", V.OWN / "notes.txt"
        for p in (mine, idle, other):
            p.write_bytes(b"x")
        V.choose(item(), None, None, "poster", mine.name)
        self.assertEqual(S.from_item(item())["poster"], "otium:" + mine.name)
        self.assertEqual(S.slim(S.from_item(item()))["poster"], "otium:" + mine.name)
        V.tidy()
        self.assertEqual((mine.exists(), idle.exists(), other.exists()), (True, False, True))      # only what the app put there and nobody wears
        mine.unlink()
        self.assertEqual(S.from_item(item())["poster"], item()["poster"])        # deleted by hand: the usual one, not a hole
        other.unlink()

    def test_a_cover_that_is_gone_gives_way_to_the_usual_one(self):
        V.choose(item(), None, None, "poster", NEW)
        with mock.patch.object(V.images, "missing", lambda u: u == NEW):
            self.assertEqual(S.from_item(item())["poster"], item()["poster"])

    def test_the_same_picture_in_another_size(self):
        self.assertTrue(V.same("https://image.tmdb.org/t/p/w342/a.jpg", "https://image.tmdb.org/t/p/w500/a.jpg"))
        self.assertTrue(V.same("https://covers.openlibrary.org/b/id/12-M.jpg", "https://covers.openlibrary.org/b/id/12-L.jpg"))
        self.assertTrue(V.same("https://uploads.mangadex.org/covers/x/y.png.256.jpg", "https://uploads.mangadex.org/covers/x/y.png.512.jpg"))
        self.assertFalse(V.same("https://image.tmdb.org/t/p/w342/a.jpg", "https://image.tmdb.org/t/p/w342/b.jpg"))
        self.assertFalse(V.same("https://cdn-images.dzcdn.net/images/cover/aa/264x264-000000-80-0-0.jpg", "https://cdn-images.dzcdn.net/images/cover/bb/264x264-000000-80-0-0.jpg"))
        self.assertFalse(V.same(None, NEW))

    def test_posters_are_sorted_by_their_lettering(self):
        def says(path, key, **q):
            return {"posters": [{"file_path": "/en.jpg", "iso_639_1": "en", "vote_average": 5}, {"file_path": "/best.jpg", "iso_639_1": "en", "vote_average": 9}, {"file_path": "/none.jpg", "iso_639_1": None}, {"file_path": "/ja.jpg", "iso_639_1": "ja"}, {"file_path": "/fr.jpg", "iso_639_1": "fr"}],
                    "backdrops": [{"file_path": "/s.jpg", "iso_639_1": None}]} if path.endswith("images") else {"original_language": "ja", "seasons": [{"poster_path": "/s1.jpg", "name": "Season 1"}, {"poster_path": None, "name": "Season 2"}]}
        with mock.patch.object(W, "tmdb_get", says):
            a, b = V._tmdb("tv", 1, "key")
        a = {g["title"]: [t["url"].rsplit("/", 1)[1] for t in g["tiles"]] for g in a if g}
        self.assertEqual(a, {"With its name": ["best.jpg", "en.jpg"], "Without words": ["none.jpg"], "In its own language": ["ja.jpg"], "One for each season": ["s1.jpg"]})
        self.assertEqual([t["url"] for t in b[0]["tiles"]], ["https://image.tmdb.org/t/p/w1280/s.jpg"])

    def test_a_manga_is_only_taken_with_the_same_number(self):
        def says(url, **k):
            if "/manga?" in url:
                return {"data": [{"id": "wrong", "attributes": {"links": {"al": "9"}}}, {"id": "right", "attributes": {"links": {"al": "30013"}}}]}
            self.assertIn("right", url)
            return {"data": [{"attributes": {"volume": v, "fileName": f"{v}.png"}} for v in ("10", "2", "1")]}
        with mock.patch.object(W, "_get", says):
            a, _ = V._dex(30013, ["One Piece"])
            self.assertEqual([t["title"] for t in a[0]["tiles"]], ["Volume 1", "Volume 2", "Volume 10"])
            self.assertEqual(V._dex(1, ["One Piece"]), ([], []))

    def test_one_silent_site_does_not_take_the_others_with_it(self):
        with mock.patch.object(V, "_steam", side_effect=RuntimeError("down")), mock.patch.object(V, "_gog", lambda t: ([V._group("From GOG", "", [V._one("https://images.gog-statics.com/a.jpg", "https://images.gog-statics.com/a.jpg")])], [])), mock.patch.object(V, "_wiki", lambda it: ([], [])):
            a, _ = V.offers(item(3, "game", ids={"steam": "10"}), None, None, {}, None)
        self.assertEqual([g["title"] for g in a], ["From GOG"])
        self.assertEqual(V.KEPT, {})                                          # it is asked again the next time

    def test_the_page_says_what_it_wears(self):
        it = item(9)
        core.save_json(core.LIBRARY, {"items": [it], "sources": []})
        with mock.patch.object(pages.lookup, "title", side_effect=RuntimeError("offline")), mock.patch.object(V, "offers", lambda *a: ([], [])):
            self.assertEqual(pages.choose_cover({"id": it["id"], "op": "poster", "value": NEW}), {"ok": True, "url": ""})
            d = pages.cover_page({"id": it["id"]})
            self.assertEqual((d["poster"], d["usualPoster"], d.get("back"), d["usualBack"]), (NEW, it["poster"], None, it["extra"]["backdrop"]))
            self.assertEqual(pages.title({"id": it["id"]})["poster"], NEW)
            self.assertIn("error", pages.choose_cover({"id": it["id"], "op": "poster", "value": "https://example.com/x.jpg"}))
            self.assertIn("error", pages.cover_page({"key": "nothing"}))
        core.build_library()

    def test_mangadex_is_told_what_we_are(self):
        """It sends whatever begins like a browser to a bot test instead of the picture, and says so."""
        import images
        said = []

        class Line:
            sock = mock.Mock()

            def __init__(self, host, **kw):
                self.host = host

            def request(self, how, target, headers):
                said.append((self.host, headers["User-Agent"]))

            def getresponse(self):
                return mock.Mock(will_close=True, read=lambda: b"")

            def close(self):
                pass
        with mock.patch.object(images.http.client, "HTTPSConnection", Line):
            images._ask("uploads.mangadex.org", "/x.jpg")
            images._ask("image.tmdb.org", "/x.jpg")
            images._ask("upload.wikimedia.org", "/x.jpg")
        self.assertEqual([a.startswith("Otium/") for _, a in said], [True, False, True])

    def test_only_wikipedia_is_told_where_otium_can_be_reached(self):
        """It asks for that, and answers far more questions then. No other site gets the address."""
        import core
        for host in ("en.wikipedia.org", "query.wikidata.org", "www.wikidata.org", "upload.wikimedia.org"):
            self.assertIn("github.com/", core.agent(host, "x"), host)
        for host in ("api.simkl.com", "image.tmdb.org", "notwikipedia.org", "wikipedia.org.example.com", ""):
            self.assertEqual(core.agent(host, "x"), "x", host)


if __name__ == "__main__":
    unittest.main()
