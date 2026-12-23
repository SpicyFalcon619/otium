"""Update my sites: what a site lacks, the file for Letterboxd, the cards for IMDb, and what counts as done."""
import csv
import os
import time
import unittest
from unittest import mock

from test_app import SAFE, Clean

import accounts as A  # noqa: E402
import actions as D  # noqa: E402
import core  # noqa: E402
import outbox as O  # noqa: E402


@unittest.skipUnless(SAFE, "refuses to run on anything but a temporary folder")
class Outbox(Clean):
    def setUp(self):
        super().setUp()
        O.FILE.unlink(missing_ok=True)
        for site in ("imdb", "letterboxd"):
            for p in (core.EXPORTS / site).glob("*"):
                p.unlink()
        self.site("imdb", {"medium": "movie", "title": "Old One", "year": 1990, "status": "completed", "ids": {"imdb": "tt90"}, "rating": 6})
        self.site("letterboxd", {"medium": "movie", "title": "Seen Once", "year": 1991, "status": "planned", "ids": {"tmdb": "91"}})

    def tearDown(self):                                              # the other tests share this folder
        for p in (O.FILE, A.SENT, core.MANUAL, core.OVERRIDES, *core.SOURCES.glob("*.json"), *(p for d in ("imdb", "letterboxd", "to-import") for p in (core.EXPORTS / d).glob("*"))):
            p.unlink(missing_ok=True)
        core.build_library()

    def files(self):
        return {f["kind"]: f for f in O.page()["files"]}

    def cards(self):
        return [(c["title"], c["sub"]) for c in O.page()["cards"]]

    def rows(self, got):
        with open(got["path"], encoding="utf-8") as f:
            return list(csv.DictReader(f))

    def test_a_rating_given_here_is_asked_for_on_both(self):
        a = self.do(op="set", key="movie-1", rating=9)
        self.assertEqual(self.cards()[0], ("A Quiet Film", "Rate it 9"))
        self.assertEqual(O.page()["cards"][0]["url"], "https://www.imdb.com/title/tt1/")
        self.assertEqual([t["title"] for t in self.files()["films"]["tiles"]], ["Old One", "A Quiet Film"][::-1])
        self.assertEqual(O.act({"op": "done", "service": "imdb", "id": a["id"]}), {"ok": True})
        self.assertNotIn("A Quiet Film", [t for t, _ in self.cards()])
        self.do(op="set", id=a["id"], rating=7)                      # another rating: it is asked for again
        self.assertEqual(self.cards()[0], ("A Quiet Film", "Rate it 7"))

    def test_done_can_be_taken_back(self):
        a = self.do(op="set", key="movie-1", rating=9)
        O.act({"op": "done", "service": "imdb", "id": a["id"]})
        O.act({"op": "undone", "service": "imdb", "id": a["id"]})
        self.assertIn("A Quiet Film", [t for t, _ in self.cards()])

    def test_the_file_holds_what_is_new_and_the_next_one_only_what_came_after(self):
        a = self.do(op="set", key="movie-1", rating=8.6)
        got = O.act({"op": "file", "kind": "films"})
        rows = self.rows(got)
        self.assertEqual([(r["Title"], r["tmdbID"], r["Rating10"]) for r in rows], [("A Quiet Film", "1", "9"), ("Old One", "", "6")])
        self.assertNotIn("WatchedDate", rows[0])
        self.assertTrue(self.files()["films"]["made"])
        self.do(op="set", id=a["id"], rating=5)                      # changed after the file was made
        O.act({"op": "imported", "kind": "films"})
        self.assertEqual([(t["title"], t["sub"]) for t in self.files()["films"]["tiles"]], [("A Quiet Film", "Rate it 5")])
        O.act({"op": "again", "kind": "films"})
        self.assertEqual((self.files()["films"]["count"], self.files()["films"]["made"]), (2, True))

    def test_the_watchlist_is_a_file_of_its_own(self):
        self.do(op="add", key="movie-1")
        got = O.act({"op": "file", "kind": "watch"})
        self.assertEqual([r["Title"] for r in self.rows(got)], ["A Quiet Film"])
        O.act({"op": "imported", "kind": "watch"})
        self.assertNotIn("watch", self.files())

    def test_a_film_from_the_watchlist_that_you_have_seen(self):
        ref = next(i["id"] for i in core.load_json(core.LIBRARY, {})["items"] if i["title"] == "Seen Once")
        self.do(op="set", id=ref, status="completed")
        self.assertIn(("Seen Once", "Mark it as watched"), [(t["title"], t["sub"]) for t in self.files()["films"]["tiles"]])
        self.do(op="set", id=ref, status="in_progress")
        self.assertNotIn("Seen Once", [t["title"] for f in self.files().values() for t in f["tiles"]])

    def test_your_newer_rating_outranks_the_one_on_the_site(self):
        ref = next(i["id"] for i in core.load_json(core.LIBRARY, {})["items"] if i["title"] == "Old One")
        self.do(op="set", id=ref, rating=9)
        self.assertIn(("Old One", "Change your 6 to 9"), self.cards())

    def test_a_newer_list_from_the_site_has_the_last_word(self):
        a = self.do(op="set", key="movie-1", rating=9)
        O.act({"op": "done", "service": "imdb", "id": a["id"]})
        self.assertNotIn("A Quiet Film", [t for t, _ in self.cards()])
        p = core.EXPORTS / "imdb" / "ratings.csv"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x", encoding="utf-8")
        os.utime(p, (time.time() + 60, time.time() + 60))
        self.assertIn("A Quiet Film", [t for t, _ in self.cards()])

    def test_a_title_keeps_its_tick_when_its_id_changes(self):
        a = self.do(op="set", key="movie-1", rating=9)
        O.act({"op": "done", "service": "imdb", "id": a["id"]})
        it = {**D.item(a["id"]), "id": "another-id"}
        self.assertEqual(O.lacking({"items": [it], "sources": [{"name": "imdb", "count": 1}]}, "imdb"), [])

    def test_the_watchlist_file_never_goes_to_the_page_for_films_you_have_seen(self):
        self.assertEqual(O._import_page("films"), "https://letterboxd.com/import/")
        self.assertEqual(O._import_page("watch"), "https://letterboxd.com/")
        p = core.EXPORTS / "letterboxd" / "letterboxd-some_one-2026-12-08-01-52-utc.zip"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x", encoding="utf-8")
        self.assertEqual(O._import_page("watch"), "https://letterboxd.com/some_one/watchlist/")

    def test_only_sites_you_use(self):
        (core.SOURCES / "imdb.json").unlink()
        (core.SOURCES / "letterboxd.json").unlink()
        core.build_library()
        self.do(op="set", key="movie-1", rating=9)
        got = O.page()
        self.assertEqual((got["files"], got["cards"], O.count(core.load_json(core.LIBRARY, {}))), ([], [], 0))

    def test_what_waits_for_simkl_is_said_and_can_be_tried_now(self):
        a = self.do(op="set", key="movie-1", rating=9)
        A._note(a["id"], "simkl", state="waiting")
        with mock.patch.object(A, "signed_in", lambda s: s == "simkl"), mock.patch.object(A, "sends", lambda s: s == "simkl"):
            row = O.page()["sends"][0]
            self.assertEqual((row["key"], row["state"], row["titles"]), ("simkl", "waiting", ["A Quiet Film"]))
            with mock.patch.object(A, "retry_sends") as go:
                O.act({"op": "retry"})
                for _ in range(100):
                    if not O.TRYING["on"]:
                        break
                    time.sleep(0.01)
                go.assert_called_once()

    def test_what_makes_no_sense_is_refused(self):
        self.assertIn("error", O.act({"op": "done", "service": "imdb", "id": "nobody"}))
        self.assertIn("error", O.act({"op": "file", "kind": "../x"}))
        self.assertIn("error", O.act({"op": "imported", "kind": "films"}))


if __name__ == "__main__":
    unittest.main()
