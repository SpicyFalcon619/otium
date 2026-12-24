"""What the desktop app does with your library: add, change, undo, connect, disconnect, and send only where you allowed it.

Every test works in a new temporary folder and never asks the internet for anything, so no real library or account is in reach.
"""
import json
import os
import re
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ["OTIUM_GAMES"] = ""              # and never ask the real service
os.environ["OTIUM_DOOR"] = ""
if "core" not in sys.modules:
    os.environ["EH_HOME"] = tempfile.mkdtemp(prefix="eh-test-")          # never touch a real library
sys.path[:0] = [str(Path(__file__).resolve().parent.parent / "scripts"), str(Path(__file__).resolve().parent.parent)]

import accounts as A  # noqa: E402
import actions as D  # noqa: E402
import catalog  # noqa: E402
import core  # noqa: E402
import images  # noqa: E402
import me  # noqa: E402
import pages  # noqa: E402
import shelves as S  # noqa: E402
import tracker  # noqa: E402
import world as W  # noqa: E402

SAFE = str(core.HOME).startswith(tempfile.gettempdir()) or "eh-test-" in str(core.HOME)
FILM = {"key": "movie-1", "medium": "movie", "title": "A Quiet Film", "year": 2020, "genres": ["Drama"], "ids": {"tmdb": "1", "imdb": "tt1"}, "score": 8, "votes": 900, "source": "TMDB", "tags": [], "because": [], "s": 1}
SHOW = {**FILM, "key": "tv-2", "medium": "tv", "title": "A Long Show", "ids": {"tmdb": "2"}, "eps": 3}
GAME = {**FILM, "key": "game-3", "medium": "game", "title": "A Small Game", "ids": {"steam": "33"}, "source": "Steam"}
CARDS = {c["key"]: c for c in (FILM, SHOW, GAME)}


@unittest.skipUnless(SAFE, "refuses to run on anything but a temporary folder")
class Clean(unittest.TestCase):
    def setUp(self):
        for p in (core.MANUAL, core.OVERRIDES, A.SENT, core.CONFIG, *core.SOURCES.glob("*.json")):
            p.unlink(missing_ok=True)
        core.build_library()
        self.sent = []
        self.nowhere = mock.patch("urllib.request.urlopen", side_effect=AssertionError("a test asked the internet"))
        self.nowhere.start()
        self.addCleanup(self.nowhere.stop)

    def do(self, **b):
        return D.do(b, CARDS.get, self.sent.append)

    def site(self, name, *items):
        core.save_json(core.SOURCES / f"{name}.json", {"source": name, "count": len(items), "retrieved": core.now_iso(), "items": [core.make_item(name, **i) for i in items]})
        core.build_library()


class Doing(Clean):
    def test_add_then_undo_leaves_nothing_behind(self):
        a = self.do(op="add", key="movie-1")
        self.assertEqual((D.item(a["id"])["status"], self.sent), ("planned", [a["id"]]))
        self.assertTrue(self.do(op="undo", key="movie-1", uid=a["uid"])["ok"])
        self.assertIsNone(D.item(a["id"]))

    def test_undo_without_a_mark_removes_nothing(self):
        a = self.do(op="add", key="movie-1")
        self.do(op="undo", key="movie-1")
        self.assertTrue(D.item(a["id"]))

    def test_adding_twice_gives_the_same_title(self):
        a, b = self.do(op="add", key="movie-1"), self.do(op="add", key="movie-1")
        self.assertEqual(a["id"], b["id"])
        self.assertTrue(b["already"])

    def test_i_have_seen_it_adds_it_as_watched(self):
        a = self.do(op="set", key="movie-1", status="completed")
        self.assertEqual(D.item(a["id"])["status"], "completed")

    def test_a_rating_means_you_saw_it_and_zero_takes_it_back(self):
        a = self.do(op="add", key="movie-1")
        self.do(op="set", id=a["id"], rating=9)
        self.assertEqual((D.item(a["id"])["rating"], D.item(a["id"])["status"]), (9, "completed"))
        self.do(op="set", id=a["id"], rating=0)
        self.assertFalse(D.item(a["id"]).get("rating"))

    def test_a_rating_does_not_finish_a_game(self):
        a = self.do(op="add", key="game-3")
        self.do(op="set", id=a["id"], rating=9)
        self.assertEqual(D.item(a["id"])["status"], "planned")

    def test_the_last_episode_finishes_the_series(self):
        a = self.do(op="add", key="tv-2")
        got = [self.do(op="step", id=a["id"])["finished"] for _ in range(3)]
        self.assertEqual((got, D.item(a["id"])["status"]), ([False, False, True], "completed"))
        self.do(op="step", id=a["id"], by=-1)
        self.assertEqual(D.item(a["id"])["progress"]["done"], 2)

    def test_removing_deletes_your_own_and_only_hides_what_a_site_gave(self):
        a = self.do(op="add", key="movie-1")
        self.assertFalse(self.do(op="remove", id=a["id"])["hidden"])
        self.assertIsNone(D.item(a["id"]))
        self.site("simkl", {"medium": "movie", "title": "From Simkl", "year": 2001, "status": "completed", "ids": {"simkl": 5}})
        ref = core.load_json(core.LIBRARY)["items"][0]["id"]
        self.assertTrue(self.do(op="remove", id=ref)["hidden"])
        self.assertTrue(D.item(ref)["hidden"])
        self.do(op="restore", id=ref)
        self.assertFalse(D.item(ref).get("hidden"))

    def test_a_key_nobody_knows_is_an_answer_not_a_crash(self):
        self.assertIn("error", self.do(op="add", key="nope"))


class Connecting(Clean):
    def state(self, s):
        return next(a for a in A.overview() if a["key"] == s)

    def test_a_name_connects_and_disconnecting_forgets_it(self):
        started = []
        self.assertEqual(self.state("anilist")["state"], "todo")
        A.connect("anilist", "https://anilist.co/user/somebody/", started.append)
        self.assertEqual((core.load_config()["anilist"]["username"], started), ("somebody", ["anilist"]))
        self.site("anilist", {"medium": "anime", "title": "An Anime", "status": "completed", "ids": {"anilist": 9}})
        self.assertEqual((self.state("anilist")["state"], self.state("anilist")["count"]), ("ok", 1))
        A.disconnect("anilist")
        self.assertEqual((self.state("anilist")["state"], core.load_json(core.LIBRARY)["items"]), ("todo", []))
        self.assertNotIn("username", core.load_config()["anilist"])

    def test_your_own_rating_survives_disconnecting(self):
        a = self.do(op="set", key="movie-1", rating=8)
        self.site("simkl", {"medium": "movie", "title": "A Quiet Film", "year": 2020, "status": "completed", "ids": {"tmdb": "1"}})
        A.disconnect("simkl")
        self.assertEqual(D.item(a["id"])["rating"], 8)

    def test_an_empty_name_is_refused_in_plain_words(self):
        with self.assertRaisesRegex(ValueError, "Type the name first"):
            A.connect("mal", " ", lambda s: self.fail("nothing should start"))

    def test_the_wrong_kind_of_file_is_refused_and_the_right_one_is_copied(self):
        d = Path(tempfile.mkdtemp(prefix="eh-test-"))
        (d / "list.pdf").write_text("x")
        (d / "ratings.csv").write_text("Const,Your Rating\n")
        with self.assertRaisesRegex(ValueError, "IMDb gives"):
            A.take_file("imdb", str(d / "list.pdf"), lambda s: None)
        A.take_file("imdb", str(d / "ratings.csv"), lambda s: None)
        self.assertTrue((core.EXPORTS / "imdb" / "ratings.csv").exists() and (d / "ratings.csv").exists())

    def test_keys_are_never_shown_again(self):
        core.save_json(core.CONFIG, {"tmdb": {"api_key": "SECRET"}, "steam": {"api_key": "SECRET"}})
        self.assertNotIn("SECRET", json.dumps(A.overview()))

    def test_a_sign_in_you_did_not_start_is_refused(self):
        A.CODES.clear()
        with self.assertRaises(ValueError):
            A.signin_end("anilist", {"access_token": "x"})


    def test_an_account_is_usable_before_covers_are_looked_for(self):
        import connectors
        import sync
        one = lambda cfg: ([core.make_item("anilist", medium="anime", title="An Anime", status="completed", ids={"anilist": 9})], [], None)  # noqa: E731
        broken = mock.Mock(side_effect=RuntimeError("HTTP Error 503"))
        with mock.patch.dict(connectors.CONNECTORS, {"anilist": one, "mal": broken}):
            sync.read(["anilist"], say=lambda s: None)
            self.assertEqual(self.state("anilist")["state"], "ok")
            core.save_json(core.CONFIG, {"myanimelist": {"username": "x"}})
            sync.read(["mal"], say=lambda s: None)
        self.assertEqual((self.state("mal")["state"], self.state("anilist")["state"]), ("bad", "ok"))

    def test_a_disconnected_account_is_never_read(self):
        import connectors
        import sync
        A.disconnect("anilist")
        with mock.patch.dict(connectors.CONNECTORS, {"anilist": mock.Mock(side_effect=AssertionError)}):
            self.assertEqual(sync.read(["anilist"], say=lambda s: None), [])


class Sending(Clean):
    def on(self, *sites):
        return mock.patch.object(A, "signed_in", lambda s: s in sites)

    def test_nothing_is_sent_until_you_switch_it_on(self):
        a = self.do(op="add", key="movie-1")
        with self.on("simkl"):
            self.assertEqual(A.spread(a["id"]), [])
            self.assertEqual([p["state"] for p in A.places(D.item(a["id"])) if p["key"] == "simkl"], ["off"])

    def test_one_add_goes_to_every_site_you_allowed_and_takes_its_kind(self):
        a, went = self.do(op="add", key="movie-1"), []
        with self.on("simkl", "anilist", "mal"), mock.patch.object(A.threading, "Thread", lambda target, daemon: mock.Mock(start=target)), \
                mock.patch.dict(A.SENDERS, {"simkl": (lambda it: went.append(it["title"]) or {"ok": True}, A.SENDERS["simkl"][1])}):
            for s in ("simkl", "anilist"):
                A.set_sending(s, True)
            self.assertEqual(A.spread(a["id"]), ["simkl"])              # a film has no place on AniList
        self.assertEqual(went, ["A Quiet Film"])
        self.assertEqual(core.load_json(A.SENT)[a["id"]]["simkl"]["state"], "sent")

    def test_sending_needs_a_sign_in(self):
        with self.on(), self.assertRaises(ValueError):
            A.set_sending("mal", True)

    def test_sites_without_a_door_get_a_button_to_the_exact_page(self):
        self.site("letterboxd", {"medium": "movie", "title": "Another", "year": 1999, "status": "completed", "ids": {"letterboxd": "x"}})
        a = self.do(op="add", key="movie-1")
        spot = next(p for p in A.places(D.item(a["id"])) if p["key"] == "letterboxd")
        self.assertEqual((spot["url"], spot["state"]), ("https://letterboxd.com/tmdb/1", "open"))
        A.opened(a["id"], "letterboxd")
        self.assertIn("Opened", next(p for p in A.places(D.item(a["id"])) if p["key"] == "letterboxd")["text"])


    def sender(self, answer):
        """Simkl, played by a stand-in. Every title it is handed is written down."""
        self.went = []
        p = mock.patch.dict(A.SENDERS, {"simkl": (lambda it: self.went.append((it["title"], it.get("rating"))) or answer(), A.SENDERS["simkl"][1])})
        p.start()
        self.addCleanup(p.stop)

    def spot(self, ref):
        return next(p for p in A.places(D.item(ref)) if p["key"] == "simkl")

    def test_a_site_out_of_reach_gets_it_later_as_it_is_by_then(self):
        a, up = self.do(op="set", key="movie-1", rating=7), []
        self.sender(lambda: {"ok": True} if up else {"ok": False, "why": "could not reach Simkl: timed out"})
        with self.on("simkl"), mock.patch.object(A.threading, "Thread", lambda target, daemon: mock.Mock(start=target)):
            A.set_sending("simkl", True)
            A.spread(a["id"])
            got = self.spot(a["id"])
            self.assertEqual(got["state"], "waiting")
            self.assertIn("sent by itself", got["text"])
            self.assertEqual(A.retry_sends(), 0)                        # still out of reach: it goes on waiting
            self.do(op="set", id=a["id"], rating=9)
            up.append(True)
            self.assertEqual((A.retry_sends(), self.went[-1], self.spot(a["id"])["text"]), (1, ("A Quiet Film", 9), "Sent"))
            self.assertEqual((A.retry_sends(), len(self.went)), (0, 3))    # once is enough

    def test_what_waits_goes_only_where_you_still_allow_it(self):
        a, b = self.do(op="add", key="movie-1"), self.do(op="add", key="tv-2")
        self.sender(lambda: {"ok": False, "why": "HTTP 503"})
        for ref in (a["id"], b["id"]):
            A._note(ref, "simkl", state="waiting")
        with self.on("simkl"):
            A.retry_sends()
            self.assertEqual(self.went, [])                             # sending is off
            A.set_sending("simkl", True)
            A.retry_sends()
            self.assertEqual(len(self.went), 1)                         # it did not answer, so the second one is not tried in this round
            D.do({"op": "remove", "id": a["id"]}, CARDS.get)
            self.sender(lambda: {"ok": True})
            A.retry_sends()
        self.assertEqual((self.went, A.waiting()), ([("A Long Show", None)], []))     # the removed one is let go

    def test_what_was_cut_short_or_failed_before_is_sent_too(self):
        a, b, c = (self.do(op="add", key=k)["id"] for k in ("movie-1", "tv-2", "game-3"))
        A._note(a, "simkl", state="sending")                            # the app was closed while it was on its way
        A._note(b, "simkl", state="failed", why="Simkl did not answer. It will be tried again by itself.")
        A._note(c, "simkl", state="failed", why="Simkl does not know this title.")       # an answer is an answer
        self.assertEqual(sorted(A.waiting()), sorted([(a, "simkl"), (b, "simkl")]))


class Line:
    """A connection that either answers or stays silent."""
    made = []

    def __init__(self, host="", silent=False, **_):
        self.silent, self.asked, self.sock, self.closed = silent, 0, mock.Mock(), False
        Line.made.append(self)

    def request(self, *a, **k):
        self.asked += 1

    def getresponse(self):
        if self.silent:
            raise TimeoutError("nothing came")
        return mock.Mock(status=200, will_close=False, read=lambda: b"picture", headers={})

    def close(self):
        self.closed = True


class Pictures(unittest.TestCase):
    def setUp(self):
        images.IDLE.clear()
        Line.made = []
        p = mock.patch("http.client.HTTPSConnection", Line)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(images.IDLE.clear)

    def test_a_connection_that_died_quietly_is_replaced_not_waited_for(self):
        dead = Line(silent=True)
        images.IDLE["a.b"] = [(dead, time.monotonic())]
        self.assertEqual(images._ask("a.b", "/x")[1], b"picture")
        self.assertTrue(dead.closed)

    def test_an_old_idle_connection_is_not_used_again(self):
        old = Line()
        images.IDLE["a.b"] = [(old, time.monotonic() - images.FRESH - 1)]
        images._ask("a.b", "/x")
        self.assertEqual((old.asked, old.closed), (0, True))

    def test_a_picture_that_does_not_exist_is_not_asked_for_again(self):
        url = "https://image.tmdb.org/t/p/w342/none.jpg"
        with mock.patch.object(images, "_download", side_effect=images.Missing("HTTP 404")) as asked:
            for _ in range(3):
                with self.assertRaises(images.Missing):
                    images.fetch(url)
        self.assertEqual(asked.call_count, 1)
        images.path(url).with_suffix(".none").unlink()

    def test_a_site_that_asks_for_a_pause_gets_it(self):
        busy, fine = mock.Mock(status=429, headers={"Retry-After": "1"}), mock.Mock(status=200, headers={"Content-Type": "image/png"})
        with mock.patch.object(images, "_ask", side_effect=[(busy, b""), (busy, b""), (fine, b"p")]) as asked, mock.patch.object(images.time, "sleep") as slept, \
                mock.patch.object(images.urllib.request, "getproxies", return_value={}):
            self.assertEqual(images._download("https://upload.wikimedia.org/a.png"), (b"p", "image/png"))
        self.assertEqual((asked.call_count, [c.args[0] for c in slept.call_args_list]), (3, [1.3, 2.3]))

    def test_a_steam_game_with_a_new_address_still_gets_its_picture(self):
        old, new = "https://cdn.cloudflare.steamstatic.com/steam/apps/77/header.jpg", "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/77/abc/header.jpg"
        answer = mock.Mock(status=200), json.dumps({"77": {"data": {"header_image": new}}}).encode()
        with mock.patch.object(images, "_download", side_effect=lambda u: (b"p", "image/jpeg") if u == new else (_ for _ in ()).throw(images.Missing("HTTP 404"))), mock.patch.object(images, "_ask", return_value=answer):
            self.assertEqual(images.fetch(old)[0], b"p")
        self.assertTrue(images.path(old).exists())
        images.path(old).unlink()

    def test_a_picture_with_nothing_on_it_counts_as_none(self):
        def jpeg(w, h, size):
            return (b"\xff\xd8\xff\xe0\x00\x10" + b"J" * 14 + b"\xff\xc0\x00\x11\x08" + h.to_bytes(2, "big") + w.to_bytes(2, "big")).ljust(size, b"x")
        grey, dark, note, old = jpeg(300, 450, 1655), jpeg(300, 300, 6282), jpeg(264, 264, 3836), "https://cdn.cloudflare.steamstatic.com/steam/apps/77/library_600x900.jpg"
        self.assertEqual([images.flat(x) for x in (grey, dark, note, b"")], [True, False, False, False])
        web = {old: grey, "https://i.scdn.co/image/dark": dark, "https://a.dzcdn.net/images/cover/abc/264x264-0.jpg": note, "https://a.dzcdn.net/images/cover/d41d8cd98f00b204e9800998ecf8427e/264x264-0.jpg": note,
               "https://a.dzcdn.net/images/cover/def/264x264-0.jpg": dark}
        images.NOTHING.clear()
        self.addCleanup(images.NOTHING.clear)
        with mock.patch.object(images, "_download", side_effect=lambda u: (web[u], "image/jpeg")), mock.patch.object(images, "_elsewhere", return_value=None):
            shown = []
            for u in web:
                self.addCleanup(images.path(u).unlink, missing_ok=True)
                self.addCleanup(images.path(u).with_suffix(".none").unlink, missing_ok=True)
                try:
                    shown.append(images.fetch(u)[0] is not None)
                except images.Missing:
                    shown.append(False)
            self.assertEqual(shown, [False, True, False, False, True])
            images.path(old).write_bytes(grey)                      # kept by an earlier version
            (images.DIR / "swept-2").unlink(missing_ok=True)
            with mock.patch.object(images, "_stand_in"):
                images.sweep()
        self.assertFalse(images.path(old).exists())
        self.assertTrue(images.path("https://i.scdn.co/image/dark").exists())

    def test_the_big_picture_never_goes_to_a_title_without_one(self):
        def card(n, kind):
            return {"key": f"deezer-{n}", "medium": kind, "title": f"T{n}", "creator": f"Maker {n}", "poster": f"https://cdn-images.dzcdn.net/images/cover/{n:032d}/1000x1000-0.jpg", "genres": [], "source": "X", "ids": {}, "s": 1.0}
        images.DIR.mkdir(parents=True, exist_ok=True)
        for kind in ("music", "book"):
            cards = [card(n, kind) for n in range(1, 4)]
            gone = images.path(images.small(cards[1]["poster"])).with_suffix(".none")
            gone.touch()
            self.addCleanup(gone.unlink, missing_ok=True)
            got = [t["title"] for t in S.features(S.Page({"items": [], "sources": []}, cards, {}, {}), kind)]
            self.assertEqual(sorted(got), ["T1", "T3"], kind)

    def test_a_cover_deezer_does_not_have_is_known_by_where_it_sends_us(self):
        """Its grey note comes in several sizes and forms. The large one was once shown as a cover."""
        there = mock.Mock(status=302, headers={"Location": f"/images/cover/{images.EMPTY}/1000x1000-0.jpg"})
        with mock.patch.object(images, "_ask", return_value=(there, b"")), self.assertRaises(images.Missing):
            images._download("https://cdn-images.dzcdn.net/images/cover/abc/1000x1000-0.jpg")
        self.assertTrue(all(len(h) == 32 and set(h) <= set("0123456789abcdef") for h in images.KNOWN.values()))

    def test_a_site_that_is_down_is_given_up_quickly_and_left_alone(self):
        import connectors as C
        tried = []

        class Dead:
            def __init__(self, *a): pass
            def settimeout(self, t): tried.append(t)
            def connect(self, to): raise TimeoutError("timed out")
            def close(self): pass
        homes = [(2, 1, 6, "", ("10.0.0.1", 443)), (2, 1, 6, "", ("10.0.0.2", 443))]
        with mock.patch.object(C.socket, "getaddrinfo", return_value=homes), mock.patch.object(C.socket, "socket", Dead), self.assertRaises(TimeoutError):
            C._reach(("a.b", 443), 30)
        self.assertEqual((len(tried), max(tried) <= C.REACH / 2), (2, True))
        C.DOWN.clear()
        self.addCleanup(C.DOWN.clear)
        with mock.patch("urllib.request.urlopen", side_effect=C.urllib.error.URLError(TimeoutError("timed out"))) as asked, mock.patch.object(C.time, "sleep"):
            for _ in range(3):
                with self.assertRaisesRegex(RuntimeError, "could not reach a.b"):
                    C.http("https://a.b/x", retries=1)
        self.assertEqual(asked.call_count, 1)

    def test_a_site_that_never_answers_is_an_error_after_two_tries(self):
        with mock.patch("http.client.HTTPSConnection", lambda *a, **k: Line(silent=True)), self.assertRaises(TimeoutError):
            images._ask("a.b", "/x")
        self.assertEqual(len(Line.made), 2)


class Starting(Clean):
    """A fresh start does no more than it has to."""
    def started(self, hours, waiting):
        from datetime import datetime, timedelta, timezone
        core.save_json(core.SYNC_LOG, [{"at": (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat(), "report": [], "library": 0, "gaps": {}}])
        self.addCleanup(lambda: core.SYNC_LOG.unlink(missing_ok=True))
        with mock.patch.object(tracker.art, "waiting", return_value=waiting), mock.patch.object(tracker.facts, "waiting", return_value=[]), mock.patch.object(tracker, "run_job") as job:
            tracker.auto_sync()
        return [c.args[0] for c in job.call_args_list]

    def test_right_after_an_update_only_the_covers_are_looked_for_again(self):
        self.assertEqual(self.started(2, ["a title"]), [tracker.sync.finish])
        self.assertEqual(self.started(2, []), [])

    def test_the_slow_searches_never_hold_up_a_sync(self):
        ran = []
        with mock.patch.object(tracker.time, "sleep"), mock.patch.object(tracker.art, "waiting", side_effect=[["a title"], ["a title"], [], []]), mock.patch.object(tracker.facts, "waiting", return_value=[]), \
                mock.patch.object(tracker.sync, "leftovers", side_effect=lambda: ran.append(tracker.JOB["running"])):
            tracker.look_again()
        self.assertEqual(ran, [False, False])

    def test_half_a_day_later_everything_is_synced(self):
        jobs = self.started(13, ["a title"])
        self.assertEqual(len(jobs), 1)
        self.assertNotEqual(jobs[0], tracker.sync.finish)


class Leaving(unittest.TestCase):
    def test_a_change_in_progress_is_finished_before_the_engine_leaves(self):
        tracker.DOING[0] = 1
        done = []

        def change():
            time.sleep(0.4)
            done.append(1)
            tracker.DOING[0] = 0
        threading.Thread(target=change).start()
        tracker.finish_changes()
        self.assertEqual(done, [1])

    def test_leaving_never_takes_long(self):
        tracker.DOING[0] = 1
        try:
            t = time.time()
            tracker.finish_changes(most=0.3)
            self.assertLess(time.time() - t, 1)
        finally:
            tracker.DOING[0] = 0


class Moving(unittest.TestCase):
    def test_the_old_folder_moves_over_whole_and_only_once(self):
        base = Path(tempfile.mkdtemp(prefix="eh-test-"))
        (base / "Entertainment Hub" / "data").mkdir(parents=True)
        (base / "Entertainment Hub" / "config.json").write_text("{}")
        (base / "Otium").mkdir()
        (base / "Otium" / "app.log").write_text("x")
        with mock.patch.dict(os.environ, {"APPDATA": str(base)}), mock.patch.object(core, "ROOT", base / "nowhere"):
            os.environ.pop("EH_HOME", None)
            self.assertEqual(core._home(), base / "Otium")
            self.assertTrue((base / "Otium" / "config.json").exists() and not (base / "Entertainment Hub").exists())
            (base / "Entertainment Hub" / "data").mkdir(parents=True)
            self.assertEqual(core._home(), base / "Otium")                  # what is there now is never overwritten
            self.assertTrue((base / "Entertainment Hub" / "data").exists())


class Screens(Clean):
    def test_every_button_of_the_window_has_something_behind_it(self):
        """The app once asked for "open-data", which the engine never had: the button did nothing and nobody was told."""
        root = Path(__file__).resolve().parent.parent
        code = "".join(f.read_text(encoding="utf-8-sig") for f in (root / "native" / "Otium").glob("*.cs"))
        asked = set(re.findall(r'(?:Engine|owner)\.(Post|Get)(?:<[^>]*>)?\(\$?"([a-z/-]+)', code))
        asked |= {("Post", w) for w in re.findall(r'\bGo\("([a-z-]+)"', (root / "native" / "Otium" / "AccountsView.cs").read_text(encoding="utf-8-sig"))}
        self.assertGreater(len(asked), 15)
        there = {"Get": {k[5:] for k in tracker.READ}, "Post": {k[5:] for k in tracker.WRITE} | set(re.findall(r'p == "/api/([a-z/-]+)"', (root / "tracker.py").read_text(encoding="utf-8")))}
        self.assertEqual([a for a in sorted(asked) if a[1] not in there[a[0]]], [])
        self.assertTrue(Path(tracker.app_state()["home"]).is_absolute())

    def test_every_section_opens_on_an_empty_library(self):
        lib = core.load_json(core.LIBRARY)
        with mock.patch.object(catalog, "music_genres", return_value=[]):
            for m in S.MODES:
                got = S.build(m, lib, [FILM, SHOW, GAME], {}, {})
                self.assertEqual(set(got) >= {"features", "counts", "rows"}, True, m)

    def test_one_odd_entry_never_takes_a_section_with_it(self):
        bad = {"events": [{"id": "x", "date": "2030-01-01"}, {"kind": "movie"}], "deals": [{"no": "name"}], "unfinished": [{"after": "x"}]}
        got = S.build("home", core.load_json(core.LIBRARY), [FILM, SHOW, GAME], {}, bad)
        self.assertIn("rows", got)
        with mock.patch.object(S.Page, "deals", side_effect=KeyError("x")):
            self.assertTrue(S.build("home", core.load_json(core.LIBRARY), [FILM, SHOW, GAME], {}, {})["counts"] == [])

    def test_more_seen_than_there_are_is_never_said(self):
        it = {"id": "a", "medium": "tv", "title": "A", "status": "in_progress", "progress": {"done": 19, "total": 9, "unit": "episodes"}, "ids": {}, "extra": {}, "dates": {}}
        self.assertEqual(S.from_item(it)["sub"], "Episode 20")

    def test_a_suggestion_is_not_shown_twice_on_one_screen_of_picks(self):
        cards = [{**FILM, "key": f"movie-{n}", "title": f"Film {n}", "genres": ["Drama", "Comedy"], "s": 1 - n / 200, "ids": {"tmdb": str(n)}} for n in range(120)]
        rows = S.build("movie", core.load_json(core.LIBRARY), cards, {}, {})["rows"]
        seen = [t["key"] for r in rows if r["shape"] == "tall" for t in r["tiles"]]
        self.assertEqual(len(seen), len(set(seen)))

    def test_lists_filter_and_say_how_many(self):
        self.do(op="add", key="movie-1")
        got = pages.listing({"kind": "movie", "src": "mine", "status": "planned"}, [])
        self.assertEqual((len(got["tiles"]), got["note"]), (1, "1 title"))
        self.assertEqual(pages.listing({"kind": "movie", "src": "mine", "q": "zzz"}, [])["tiles"], [])
        with self.assertRaises(ValueError):
            pages.listing({"kind": "nonsense"}, [])

    def test_search_shows_yours_first_and_in_its_own_kind_with_a_tick(self):
        self.do(op="add", key="movie-1")
        other = {**FILM, "key": "movie-9", "title": "A Quiet Film Too", "ids": {"tmdb": "9"}}
        with mock.patch.object(catalog, "search", lambda q, key, have, kind, patience: {"items": [{**c, "in": have.find(c)} for c in (FILM, other)], "more": False, "missing": []}):
            got = pages.search({"q": "quiet film"})
        self.assertEqual([(r["title"], len(r["tiles"])) for r in got["rows"]], [("In your library", 1), ("Movies", 2)])
        self.assertEqual([t["title"] for t in got["rows"][1]["tiles"] if t.get("mine")], ["A Quiet Film"])
        self.assertTrue(got["best"]["mine"])

    def test_an_empty_search_offers_genres(self):
        with mock.patch.object(catalog, "music_genres", return_value=[]):
            got = pages.search({"q": ""}, lambda: [FILM, SHOW, GAME])
        self.assertTrue(all(r["shape"] == "chip" and all(t["more"] for t in r["tiles"]) for r in got["rows"]))

    def test_the_profile_opens_for_somebody_new(self):
        got = pages.profile(A.overview())
        self.assertEqual((got["rated"], got["accounts"]), (0, []))


if __name__ == "__main__":
    unittest.main()
