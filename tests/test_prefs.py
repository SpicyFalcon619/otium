"""The choices in Settings: always valid, whatever is in the file, and Home and the accounts do what they say."""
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

import accounts as A  # noqa: E402
import connectors as C  # noqa: E402
import core  # noqa: E402
import pages  # noqa: E402
import prefs as P  # noqa: E402
import shelves as S  # noqa: E402
import tracker  # noqa: E402
import world as W  # noqa: E402

SAFE = str(core.HOME).startswith(tempfile.gettempdir()) or "eh-test-" in str(core.HOME)


def card(kind, n):
    return {"key": f"{kind}-{n}", "medium": kind, "title": f"{kind} {n}", "year": 2020, "genres": ["Drama"], "ids": {}, "score": 8, "votes": 900, "source": "TMDB", "tags": [], "because": [], "s": 1.0, "creator": f"Maker {n}", "poster": "https://image.tmdb.org/t/p/w500/a.jpg"}


CARDS = [card(k, n) for k in W.KINDS for n in range(12)]
DAILY = {"cards": [card(k, 99) for k in W.KINDS]}


@unittest.skipUnless(SAFE, "refuses to run on anything but a temporary folder")
class Clean(unittest.TestCase):
    def setUp(self):
        for p in (core.CONFIG, core.SYNC_LOG, *core.SOURCES.glob("*.json"), *(P.PICTURES.glob("*") if P.PICTURES.is_dir() else [])):
            p.unlink(missing_ok=True)
        core.build_library()
        for what in (mock.patch("urllib.request.urlopen", side_effect=AssertionError("a test asked the internet")), mock.patch.object(S.catalog, "tops", lambda kind: [])):
            what.start()
            self.addCleanup(what.stop)

    def home(self, **look):
        tracker.set_look(look)
        cfg = core.load_config()
        mine = P.look(cfg)
        return [r["title"] for r in S.build("home", {"items": []}, CARDS, DAILY, {}, (), P.kinds(cfg), mine["rows"], mine["off"])["rows"]]


class Choices(Clean):
    def test_the_sections_are_the_ones_the_rest_knows(self):
        self.assertEqual((sorted(P.SECTIONS), sorted(P.TABS)), (sorted(W.KINDS), sorted(W.KINDS)))

    def test_nothing_chosen_is_a_complete_answer(self):
        got = P.look({})
        self.assertEqual((got["accent"], got["page"], got["covers"], got["motion"], got["links"], got["start"], got["rows"], got["off"]), ("#FFB454", "picture", "medium", "windows", "app", "home", P.ROWS, []))

    def test_nonsense_in_the_file_never_stops_the_app(self):
        for bad in ({"look": "red"}, {"look": {"accent": 4, "covers": ["x"], "rows": "all", "off": {"a": 1}, "turn": "yes", "start": None}}, {"look": None, "profile": None}):
            with self.subTest(bad=bad):
                got = P.look(bad)
                self.assertEqual((got["accent"], got["covers"], got["rows"], got["off"], got["turn"], got["start"]), ("#FFB454", "medium", P.ROWS, [], True, "home"))
                self.assertEqual((P.who(bad)["banner"], P.kinds(bad)), ("auto", P.TABS))

    def test_only_allowed_values_are_kept(self):
        tracker.set_look({"accent": "url(x)", "covers": "huge", "links": "web", "turn": "no", "api_key": "x"})
        self.assertEqual(core.load_config()["look"], {"links": "web"})
        tracker.set_look({"accent": "#7FC8F8", "spoilers": True})
        got = tracker.app_state()["look"]
        self.assertEqual((got["accent"], got["spoilers"], got["links"]), ("#7FC8F8", True, "web"))

    def test_the_theme_is_dark_until_you_say_otherwise(self):
        self.assertEqual((P.look({})["theme"], P.look({"look": {"theme": "pink"}})["theme"]), ("dark", "dark"))
        for t in ("light", "windows", "dark"):
            tracker.set_look({"theme": t})
            self.assertEqual(tracker.app_state()["look"]["theme"], t)

    def test_a_row_that_is_new_finds_its_usual_place(self):
        got = P.look({"look": {"rows": [k for k in reversed(P.ROWS) if k != "soon"]}})["rows"]
        self.assertEqual((sorted(got), got.index("soon")), (sorted(P.ROWS), got.index("tv-top") + 1))


class Who(Clean):
    def test_the_order_of_the_sections_is_kept(self):
        tracker.set_profile({"kinds": ["music", "movie", "nope", "music"]})
        self.assertEqual(tracker.app_state()["kinds"], ["music", "movie"])

    def test_who_chose_before_the_order_mattered_keeps_the_usual_one(self):
        core.save_json(core.CONFIG, {"profile": {"kinds": ["movie", "manga", "game"]}})
        self.assertEqual(P.kinds(), ["movie", "game", "manga"])

    def test_a_picture_is_only_ever_one_of_its_own(self):
        P.PICTURES.mkdir(parents=True, exist_ok=True)
        for n in ("face-1000001.jpg", "face-1000002.jpg", "banner-1000003.jpg", "holiday.jpg"):
            (P.PICTURES / n).write_bytes(b"x")
        for bad in ("holiday.jpg", "../../config.json", "face-9999999.jpg", "banner-1000003.jpg", 7, None):
            tracker.set_profile({"pic": bad})
            self.assertEqual(P.who()["pic"], "", bad)
        (P.PICTURES / "face-1000002.jpg").write_bytes(b"x")
        (P.PICTURES / "banner-1000003.jpg").write_bytes(b"x")
        tracker.set_profile({"pic": "face-1000002.jpg", "banner": "banner-1000003.jpg"})
        self.assertEqual((P.who()["pic"], P.who()["banner"]), ("face-1000002.jpg", "banner-1000003.jpg"))
        self.assertEqual(sorted(p.name for p in P.PICTURES.glob("*")), ["banner-1000003.jpg", "face-1000002.jpg", "holiday.jpg"])       # the old one is gone, somebody's own file is not

    def test_the_banner_comes_from_a_favourite(self):
        core.save_json(core.SOURCES / "simkl.json", {"source": "simkl", "count": 1, "retrieved": core.now_iso(), "items": [core.make_item("simkl", medium="movie", title="Loved", status="completed", rating=10, extra={"backdrop": "https://image.tmdb.org/t/p/w1280/b.jpg"})]})
        core.build_library()
        self.assertEqual(pages.profile([])["art"], "https://image.tmdb.org/t/p/w1280/b.jpg")
        tracker.set_profile({"banner": "off", "bio": " Films  mostly "})
        got = pages.profile([])
        self.assertEqual((got["art"], got["banner"], got["bio"]), ("", "off", "Films mostly"))


class Home(Clean):
    def test_the_usual_home(self):
        self.assertEqual(self.home(), ["Today's seven", "Films for you", "Series for you", "Games for you", "Anime for you", "Songs for you", "Books for you", "Manga for you"])

    def test_your_order_without_the_rows_you_switched_off(self):
        self.assertEqual(self.home(rows=["manga", "seven"], off=["movie", "tv", "game", "anime"])[:2], ["Manga for you", "Today's seven"])
        self.assertNotIn("Films for you", self.home())

    def test_a_section_you_do_not_use_is_nowhere_on_home(self):
        tracker.set_profile({"kinds": ["movie", "tv"]})
        self.assertEqual(self.home(), ["Today's picks", "Films for you", "Series for you"])
        got = S.build("home", {"items": []}, CARDS, DAILY, {}, (), ["movie", "tv"])
        self.assertEqual({t["kind"] for r in got["rows"] for t in r["tiles"]}, {"movie", "tv"})


class Turned(Clean):
    """MyAnimeList answers programs with an empty page and a check for people. That is said as it is, and nothing is lost by it."""

    def test_the_check_is_recognised_and_the_list_stays(self):
        core.save_json(core.CONFIG, {"myanimelist": {"username": "somebody"}})
        core.save_json(core.SOURCES / "mal.json", {"source": "mal", "count": 1, "retrieved": core.now_iso(), "items": [core.make_item("mal", medium="anime", title="Kept", status="completed", ids={"mal": 5})]})
        answer = mock.MagicMock(headers={"x-amzn-waf-action": "challenge"})
        answer.__enter__.return_value = answer
        answer.read.return_value = b""
        import sync
        with mock.patch("urllib.request.urlopen", return_value=answer):
            got = sync.read(["mal"], say=lambda s: None)[0]
        self.assertFalse(got["ok"])
        self.assertEqual(core.load_json(core.SOURCES / "mal.json")["count"], 1)
        mal = next(a for a in A.overview() if a["key"] == "mal")
        self.assertEqual(mal["state"], "bad")
        self.assertIn("Export your list there", mal["problem"])

    def test_one_exported_list_does_not_wipe_the_other(self):
        core.save_json(core.SOURCES / "mal.json", {"source": "mal", "count": 1, "items": [core.make_item("mal", medium="manga", title="A Manga", status="planned", ids={"mal": 9})]})
        xml = "<myanimelist><anime><series_animedb_id>1</series_animedb_id><series_title>%s</series_title><my_status>Completed</my_status></anime></myanimelist>"
        with mock.patch.object(C, "export_files", lambda *a: iter([("animelist_1.xml", xml % "Old"), ("animelist_2.xml", xml % "New")])):
            items, _, _ = C.mal({})
        self.assertEqual([i["title"] for i in items], ["New", "A Manga"])


class Playing(Clean):
    def test_an_installed_epic_game_can_be_started(self):
        core.save_json(core.SOURCES / "epic.json", {"source": "epic", "count": 1, "items": [core.make_item("epic", medium="game", title="Fortnite", ids={"epic": "4fe"}, extra={"epic_app": "fn:4fe:Fortnite"})]})
        lib = core.build_library()
        with mock.patch.object(pages.lookup, "title", side_effect=RuntimeError("offline")):
            got = pages.title({"id": lib["items"][0]["id"]}, lambda *a: [])
        self.assertEqual(got["play"], "com.epicgames.launcher://apps/fn%3A4fe%3AFortnite?action=launch&silent=true")


if __name__ == "__main__":
    unittest.main()
