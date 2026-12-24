"""The Fun section: the shuffle only draws what it says it draws, the games are fair, and nothing of it changes the library."""
import os
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

os.environ["OTIUM_GAMES"] = ""              # and never ask the real service
os.environ["OTIUM_DOOR"] = ""
if "core" not in sys.modules:
    os.environ["EH_HOME"] = tempfile.mkdtemp(prefix="eh-test-")          # never touch a real library
sys.path[:0] = [str(Path(__file__).resolve().parent.parent / "scripts"), str(Path(__file__).resolve().parent.parent)]

import core  # noqa: E402
import fun as F  # noqa: E402
import world as W  # noqa: E402

SAFE = str(core.HOME).startswith(tempfile.gettempdir()) or "eh-test-" in str(core.HOME)
ON = ["movie", "tv", "anime", "game", "manga", "book", "music"]
PIC = "https://image.tmdb.org/t/p/w500/{}.jpg"
WORDS = "Amber Birch Cedar Delta Ember Fjord Grove Haven Iris Jade Karma Lotus Maple Noble Onyx Pearl Quartz Raven Sable Topaz Umber Velvet Willow Xenon Yarrow Zephyr".split()


def item(kind, n, status="completed", **kw):
    ex = kw.pop("extra", {})
    return {"id": f"{kind}{n}", "medium": kind, "title": f"{WORDS[n % 26]} {kind}", "year": 2010 + n % 10, "status": status, "ids": {"tmdb": str(n)}, "progress": None, "genres": ["Drama"], "poster": PIC.format(f"{kind}{n}"),
            "url": None, "creator": f"Maker {n}", "dates": {}, "extra": {"backdrop": PIC.format(f"b{kind}{n}"), **ex}, "ratings": [], "sources": [], **kw}


def card(kind, n, **kw):
    return {"key": f"tmdb-{kind}-{n}", "medium": kind, "title": f"{WORDS[n % 26]} card", "year": 2020, "genres": ["Comedy"], "ids": {}, "score": 8, "votes": 900, "source": "TMDB", "tags": [], "because": [], "s": 1.0, "creator": "", "poster": PIC.format(n), "why": "Because", **kw}


@unittest.skipUnless(SAFE, "refuses to run on anything but a temporary folder")
class Fun(unittest.TestCase):
    def setUp(self):
        F.FILE.unlink(missing_ok=True)
        self.quiet = [mock.patch.object(F.catalog, "tops", lambda k: []), mock.patch.object(F.catalog, "hits", lambda: []), mock.patch.object(F.W, "steam_items", lambda ids: []), mock.patch.object(F.W, "al_query", lambda *a: {"Page": {"media": []}})]
        for p in self.quiet:
            p.start()

    def tearDown(self):
        for p in reversed(self.quiet):       # the last one put in goes out first
            p.stop()
        F.FILE.unlink(missing_ok=True)

    def spin(self, items, cards=(), radar=None, **q):
        return F.spin(q, {"items": items}, lambda: list(cards), ON, radar)


class Shuffle(Fun):
    def test_the_plan_is_only_what_is_planned_or_never_started(self):
        lib = [item("movie", 1), item("movie", 2, "planned"), item("game", 3, "unknown"), item("game", 4, "unknown", extra={"playtime_hours": 9}), item("tv", 5, "planned", hidden=True)]
        got = {self.spin(lib)["pick"]["id"] for _ in range(40)}
        self.assertEqual(got, {"movie2", "game3"})

    def test_apps_and_gift_packs_are_not_drawn(self):
        """Epic files Discord and "Exclusive Outfits Pack" under games."""
        bare = dict(year=None, genres=[], ids={})
        lib = [item("game", 1, "unknown", title="Discord", **bare), item("game", 2, "unknown", title="Exclusive Outfits Pack", **bare), item("game", 3, "unknown", title="Wallpaper Engine"),
               item("game", 4, "unknown", title="Celeste", year=2018, genres=[], ids={}), item("game", 5, "planned", title="A game nobody knows yet", **bare)]
        self.assertEqual({self.spin(lib)["pick"]["title"] for _ in range(40)}, {"Celeste", "A game nobody knows yet"})

    def test_what_is_not_out_yet_is_no_answer_for_tonight(self):
        late = (date.today() + timedelta(days=40)).isoformat()
        lib = [item("movie", 1, "planned"), item("movie", 2, "planned"), item("game", 3, "planned", year=date.today().year + 1)]
        got = {self.spin(lib, radar={"events": [{"id": "movie2", "kind": "movie", "date": late}]})["pick"]["id"] for _ in range(20)}
        self.assertEqual(got, {"movie1"})
        got = {self.spin([], [card("movie", 1), card("movie", 2, date=late), card("game", 3, soon=True)], **{"from": "new"})["pick"]["key"] for _ in range(20)}
        self.assertEqual(got, {"tmdb-movie-1"})

    def test_again_is_only_what_was_loved_and_says_so_once(self):
        lib = [item("movie", 1, rating=9, dates={"finished": "2019-03-02"}), item("movie", 2, rating=5), item("tv", 3, "planned", rating=9), item("music", 4, "saved")]
        for _ in range(10):
            p = self.spin(lib, **{"from": "again"})["pick"]
            self.assertEqual((p["id"], p["why"]), ("movie1", "You gave it 9 in 2019"))
            self.assertNotIn("You gave it", p["meta"])

    def test_songs_have_a_reel_of_their_own(self):
        lib = [item("music", n, "saved") for n in range(5)] + [item("movie", 7, rating=9)]
        self.assertEqual(self.spin(lib, **{"from": "again"})["pick"]["kind"], "movie")
        got = self.spin(lib, kind="music", **{"from": "again"})
        self.assertEqual((got["pick"]["kind"], got["shape"]), ("music", "square"))

    def test_the_reel_stops_at_the_picked_one(self):
        for many in (1, 2, 5, 60):
            got = self.spin([item("movie", n, "planned") for n in range(many)])
            self.assertEqual((len(got["tiles"]), got["count"]), (F.REEL, many))
            self.assertEqual(got["tiles"][got["at"]]["id"], got["pick"]["id"])
            self.assertNotIn("blurb", got["tiles"][0])

    def test_no_title_comes_back_soon(self):
        lib = [item("movie", n, "planned") for n in range(30)]
        got = [self.spin(lib)["pick"]["id"] for _ in range(20)]
        self.assertEqual(len(set(got)), 20)
        self.assertEqual(len({self.spin([item("tv", 1, "planned"), item("tv", 2, "planned")])["pick"]["id"] for _ in range(20)}), 2)

    def test_many_games_do_not_drown_a_few_films(self):
        lib = [{**item("game", n % 26, "unknown"), "id": f"g{n}"} for n in range(400)] + [{**item("movie", n % 26, "planned"), "id": f"m{n}"} for n in range(20)]
        films = sum(self.spin(lib)["pick"]["kind"] == "movie" for _ in range(300))
        self.assertGreater(films, 45)

    def test_moods(self):
        self.assertTrue(F.fits(["Comedy", "Romance"], "light"))
        self.assertFalse(F.fits(["Horror", "Comedy"], "light"))
        self.assertFalse(F.fits(["Drama", "Action", "War", "Comedy"], "light"))        # only the first three count
        self.assertTrue(F.fits([], "") and F.fits(["Drama"], "nonsense"))
        known = set(filter(None, W.CANON.values()))
        for _, good, bad in F.MOODS.values():
            self.assertLessEqual(good | bad, known)

    def test_an_empty_draw_says_why(self):
        self.assertIn("plan is empty", self.spin([])["empty"])
        self.assertIn("mood", self.spin([item("movie", 1, "planned")], mood="real")["empty"])
        self.assertIn("gathered", self.spin([], **{"from": "new"})["empty"])

    def test_out_of_the_list_on_the_screen(self):
        lib, asked = [item("movie", n) for n in range(4)], []

        def listing(q):
            asked.append(q)
            return {"title": "Your films", "shape": "tall", "tiles": [{"id": "movie2", "kind": "movie", "title": "x", "poster": "p"}, {"id": "movie3", "kind": "movie", "title": "y", "poster": "p"}]}
        got = F.spin({"list": "kind=movie&src=mine&status=completed&page=3"}, {"items": lib}, lambda: [], ON, None, listing)
        self.assertIn(got["pick"]["id"], ("movie2", "movie3"))
        self.assertEqual((got["count"], asked[0]["status"], asked[0]["page"]), (2, "completed", "1"))
        self.assertIn("Out of 2 in “Your films”", got["pick"]["why"])


class Games(Fun):
    def test_this_or_that_needs_titles_you_know(self):
        lib = {"items": [item("movie", n, rating=8) for n in range(20)] + [item("tv", n, "planned") for n in range(20)] + [item("anime", n) for n in range(9)] + [item("book", n) for n in range(3)]}
        self.assertEqual([len(F.duel({"kind": k}, lib, ON)["tiles"]) for k in ("movie", "anime", "tv", "book")], [16, 8, 0, 0])
        self.assertTrue(F.duel({"kind": "tv"}, lib, ON)["empty"])
        self.assertEqual(len({t["id"] for t in F.duel({"kind": "movie"}, lib, ON)["tiles"]}), 16)

    def test_every_question_has_one_right_answer_and_three_fair_ones(self):
        lib = {"items": [item(k, n) for k in ("movie", "tv") for n in range(20)]}
        got = F.quiz({}, lib, ON, None)["rounds"]
        self.assertEqual(len(got), F.ROUNDS)
        for r in got:
            names = [a["title"] for a in r["answers"]]
            self.assertEqual((len(names), len(set(names)), names[r["right"]]), (4, 4, r["tile"]["title"]))
            self.assertIn("/w1280/", r["picture"])
            self.assertEqual(len({n.split()[-1] for n in names}), 1)          # films against films

    def test_a_picture_with_the_name_in_it_is_never_asked(self):
        lib = {"items": [item("game", n, extra={"playtime_hours": 5, "backdrop": "https://shared.cloudflare.steamstatic.com/x/header.jpg"}) for n in range(20)]}
        self.assertEqual(F.quiz({"kind": "game"}, lib, ON, None)["rounds"], [])

    def test_parts_of_one_series_are_not_offered_together(self):
        t = lambda s: {"title": s}  # noqa: E731
        for a, b in (("Deadpool", "Deadpool 2"), ("Dark Season 2", "Dark"), ("Mob Psycho 100", "Mob Psycho 100 III"), ("The Haunting of Hill House", "The Haunting of Bly Manor"), ("Haikyuu!!", "Gekijouban Haikyuu!!"), ("Gekijouban Haikyuu!!", "Gekijouban Soushuuhen Haikyuu!!")):
            self.assertTrue(F._alike(t(a), t(b)), (a, b))
        for a, b in (("Heat", "Alien"), ("The Prestige", "The Matrix"), ("The Dark Knight", "The Dark Tower"), ("ファティマ", "ブルーバード")):
            self.assertFalse(F._alike(t(a), t(b)), (a, b))

    def test_songs_are_only_asked_when_they_can_be_heard(self):
        lib = {"items": [item("music", n, "saved") for n in range(20)]}
        with mock.patch.object(F.lookup, "found", lambda it: (f"deezer-{it['id'][5:]}", True)), mock.patch.object(F.lookup, "preview", lambda n: "https://x" if int(n) % 5 else None):
            got = F.songs({}, lib)["rounds"]
        self.assertGreaterEqual(len(got), 8)
        self.assertTrue(all(int(r["hear"]) % 5 for r in got))
        self.assertTrue(all(r["answers"][r["right"]]["title"] == r["tile"]["title"] for r in got))

    def test_the_best_score_and_the_winners_stay(self):
        lib = {"items": [item("movie", n, rating=8) for n in range(9)]}
        self.assertEqual(F.keep({"op": "score", "game": "guess", "n": 31}), {"ok": True, "best": 31, "record": True})
        self.assertEqual(F.keep({"op": "score", "game": "guess", "n": 12}), {"ok": True, "best": 31, "record": False})
        self.assertEqual(F.keep({"op": "score", "game": "guess", "n": 999})["best"], F.ROUNDS * F.WORTH)
        for n in (1, 2, 1, 99):
            F.keep({"op": "winner", "id": f"movie{n}", "kind": "movie"})
        got = F.front(lib, ON)
        self.assertEqual([t["id"] for t in got["winners"]], ["movie1", "movie2"])          # one that is gone is not shown
        self.assertEqual((got["best"], got["best_song"], [k["value"] for k in got["duel"]]), (50, 0, ["movie"]))

    def test_a_broken_file_is_no_problem(self):
        F.FILE.parent.mkdir(parents=True, exist_ok=True)
        F.FILE.write_text("[1, 2", encoding="utf-8")
        self.assertEqual(F.front({"items": []}, ON)["winners"], [])


if __name__ == "__main__":
    unittest.main()
