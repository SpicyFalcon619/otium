"""Connecting with one click: signing in on the site, and files that are taken from the Downloads folder by themselves."""
import gzip
import json
import os
import shutil
import tempfile
import time
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

from test_app import SAFE, Clean

import accounts as A  # noqa: E402
import connectors as C  # noqa: E402
import core  # noqa: E402

ENTRY = {"status": "COMPLETED", "score": 8, "progress": 12, "repeat": 0, "updatedAt": 0, "startedAt": None, "completedAt": None,
         "media": {"id": 5, "idMal": 6, "format": "TV", "episodes": 12, "chapters": None, "averageScore": 80, "siteUrl": "https://anilist.co/anime/5", "genres": [],
                   "title": {"romaji": "Ichi", "english": "One"}, "startDate": {"year": 2001}, "coverImage": {"large": "x"}, "description": ""}}


def node(i, **mine):
    return {"node": {"id": i, "title": f"Title {i}", "alternative_titles": {"en": ""}, "num_episodes": 24, "start_date": "2011-04", "main_picture": {"medium": "m"}},
            "list_status": {"status": "watching", "score": 0, "num_episodes_watched": 3, "updated_at": "2026-01-02T03:04:05+00:00", **mine}}


@unittest.skipUnless(SAFE, "refuses to run on anything but a temporary folder")
class Connect(Clean):
    def setUp(self):
        super().setUp()
        self.started = []
        self.wipe()
        core.save_json(core.CONFIG, {})

    def tearDown(self):                                              # the other tests share this folder
        self.wipe()
        for p in core.SOURCES.glob("*.json"):
            p.unlink()
        core.save_json(core.CONFIG, {})
        core.build_library()

    def wipe(self):
        A.CODES.clear()
        A.WATCH.clear()
        for s in ("anilist", "mal", "simkl"):
            (C.SECRETS / f"{s}-token.json").unlink(missing_ok=True)
        for d in ("mal", "imdb", "letterboxd"):
            shutil.rmtree(core.EXPORTS / d, ignore_errors=True)

    def key(self, site, **more):
        core.save_json(C.SECRETS / f"{site}-token.json", {"access_token": "KEY", "expires_at": time.time() + 9999, **more})

    def row(self, site):
        return next(a for a in A.overview() if a["key"] == site)

    # -------------------------------------------------------- signing in

    def test_accepting_on_the_site_is_all_it_takes(self):
        with mock.patch.dict(A.APP_IDS, {"anilist": "77"}):
            self.assertEqual(self.row("anilist")["mode"], "signin")
            url = A.signin_begin("anilist", 8765)["url"]
            self.assertIn("client_id=77", url)
            self.assertEqual((self.row("anilist")["state"], self.row("anilist")["codeUrl"]), ("busy", url))
            core.save_json(core.CONFIG, {"off": ["anilist"]})
            A.signin_end("anilist", {"access_token": "KEY", "expires_in": "100"}, self.started.append)
        self.assertEqual((self.started, A.off(), A.CODES), (["anilist"], set(), {}))
        self.assertEqual(self.row("anilist")["state"], "ok")         # connected, also while the list is empty

    def test_without_an_app_id_a_name_is_asked_as_before(self):
        with mock.patch.dict(A.APP_IDS, {"anilist": "", "mal": ""}):
            self.assertEqual((self.row("anilist")["mode"], self.row("mal")["mode"], self.row("simkl")["mode"]), ("name", "name", "code"))

    def test_saying_no_on_the_site_ends_the_waiting(self):
        with mock.patch.dict(A.APP_IDS, {"anilist": "77"}):
            A.signin_begin("anilist", 8765)
            with self.assertRaisesRegex(ValueError, "no permission"):
                A.signin_end("anilist", {"error": "access_denied"}, self.started.append)
        self.assertEqual((self.started, A.CODES, A.signed_in("anilist")), ([], {}, False))

    def test_cancelling_keeps_what_was_connected(self):
        self.site("anilist", {"medium": "anime", "title": "One", "status": "completed", "ids": {"anilist": 5}})
        with mock.patch.dict(A.APP_IDS, {"anilist": "77"}):
            A.signin_begin("anilist", 8765)
            A.cancel("anilist")
        self.assertEqual((self.row("anilist")["state"], self.row("anilist")["count"]), ("ok", 1))

    def test_a_sign_in_nobody_finished_does_not_wait_for_ever(self):
        with mock.patch.dict(A.APP_IDS, {"anilist": "77"}):
            A.signin_begin("anilist", 8765)
            A.CODES["anilist"]["at"] -= A.WAIT + 1
            self.assertEqual(self.row("anilist")["state"], "todo")

    def test_update_now_reads_again_and_never_signs_in_anew(self):
        with mock.patch.object(C, "_simkl_post", side_effect=AssertionError("asked for a new sign-in")):
            A.refresh("simkl", self.started.append)
        self.assertEqual(self.started, ["simkl"])

    def test_simkl_opens_with_the_code_filled_in_but_only_on_simkl(self):
        for given, opened in (("https://simkl.com/pin?user_code=AB-CD", "https://simkl.com/pin?user_code=AB-CD"), ("https://elsewhere.example/pin", "https://simkl.com/pin")):
            with mock.patch.object(C, "_simkl_post", return_value={"device_code": "d", "user_code": "AB-CD", "verification_uri_complete": given, "expires_in": 0}):
                self.assertEqual(A.simkl_begin(self.started.append)["url"], opened)

    # -------------------------------------------------------- what is already on this PC

    def test_spotify_takes_one_click_when_its_app_is_here(self):
        home = Path(tempfile.mkdtemp(prefix="eh-test-"))
        self.addCleanup(shutil.rmtree, home, ignore_errors=True)
        with mock.patch.dict(os.environ, {"APPDATA": str(home), "LOCALAPPDATA": str(home)}):
            self.assertIsNone(C.spotify_user())
            row = self.row("spotify")
            self.assertFalse(row.get("found") or row.get("easy"))
            for n, name in enumerate(("older-user", "me.and-you-user", "something else")):
                (home / "Spotify" / "Users" / name).mkdir(parents=True)
                os.utime(home / "Spotify" / "Users" / name, (1000 + n, 1000 + n))
            row = self.row("spotify")
            self.assertEqual((row["found"], row["easy"], len(row["steps"])), ("me.and-you", True, 1))
            A.connect("spotify", row["found"], self.started.append)
        self.assertEqual((core.load_config()["spotify"]["user_id"], self.started), ("me.and-you", ["spotify"]))

    def test_the_whole_epic_library_from_the_launchers_own_list(self):
        import base64
        at = Path(tempfile.mkdtemp(prefix="eh-test-")) / "catcache.bin"
        self.addCleanup(shutil.rmtree, at.parent, ignore_errors=True)
        game = {"id": "a", "namespace": "n", "title": "Celeste", "developer": "Maddy", "categories": [{"path": "games"}, {"path": "applications"}], "releaseInfo": [{"appId": "Salt"}]}
        rows = [game, {**game, "id": "b", "title": "Season Pass", "mainGameItem": {"id": "a"}}, {**game, "id": "c", "title": "Skins", "categories": [{"path": "addons"}, {"path": "games"}]},
                {**game, "id": "d", "title": "Unreal Engine", "categories": [{"path": "engines"}]}, {"id": "e"}, "nonsense"]
        with mock.patch.object(C, "EPIC_LIST", at):
            self.assertEqual(C._epic_owned(), [])
            at.write_bytes(base64.b64encode(json.dumps(rows).encode()))
            got = C._epic_owned()
            self.assertEqual([(i["title"], i["creator"], i["extra"]["epic_app"]) for i in got], [("Celeste", "Maddy", "n:a:Salt")])
            at.write_bytes(b"\x00 not a list")
            self.assertEqual(C._epic_owned(), [])

    def test_what_takes_one_click_is_marked(self):
        with mock.patch.dict(A.APP_IDS, {"anilist": "77"}), mock.patch.object(A, "DOOR", ""), mock.patch.object(C, "spotify_user", lambda: None):
            easy = {a["key"] for a in A.overview() if a.get("easy")}
        self.assertEqual(easy, {"simkl", "anilist", "steam", "epic"})

    # -------------------------------------------------------- reading with the permission

    def test_anilist_reads_the_list_of_whoever_signed_in(self):
        self.key("anilist")
        asked = []

        def http(url, data=None, headers=None, **k):
            asked.append((data.get("variables") or {}).get("name"))
            self.assertEqual(headers["Authorization"], "Bearer KEY")
            if "Viewer" in data["query"]:
                return json.dumps({"data": {"Viewer": {"name": "me"}}})
            return json.dumps({"data": {"MediaListCollection": {"lists": [{"isCustomList": False, "entries": [ENTRY] if data["variables"]["type"] == "ANIME" else []}]}}})
        with mock.patch.object(C, "http", http):
            items, _, user = C.anilist({"anilist": {"username": "typed-before"}})
        self.assertEqual((user, asked, [i["title"] for i in items]), ("me", [None, "me", "me"], ["One"]))

    def test_anilist_falls_back_to_the_public_list_only_when_the_permission_ran_out(self):
        self.key("anilist")

        def answer(why):
            def http(url, data=None, headers=None, **k):
                if headers:
                    raise RuntimeError(why)
                return json.dumps({"data": {"MediaListCollection": {"lists": []}}})
            return http
        with mock.patch.object(C, "http", answer("HTTP 400 from graphql.anilist.co")):
            self.assertIn("run out", C.anilist({"anilist": {"username": "me"}})[1][0])
        with mock.patch.object(C, "http", answer("could not reach graphql.anilist.co")), self.assertRaises(RuntimeError):
            C.anilist({"anilist": {"username": "me"}})

    def test_mal_reads_every_page_of_both_lists(self):
        self.key("mal")
        asked = []

        def http(url, headers=None, **k):
            asked.append(url)
            self.assertEqual(headers, {"Authorization": "Bearer KEY"})
            if "mangalist" in url:
                return json.dumps({"data": [{"node": {"id": 9, "title": "M", "num_chapters": 0}, "list_status": {"status": "plan_to_read", "score": 0, "num_chapters_read": 0}}], "paging": {}})
            if "offset" in url:
                return json.dumps({"data": [node(2, status="completed", score=9, finish_date="2020-05-06")], "paging": {}})
            return json.dumps({"data": [node(1)], "paging": {"next": "https://api.myanimelist.net/v2/users/@me/animelist?offset=1000"}})
        with mock.patch.object(C, "http", http), mock.patch.object(C.time, "sleep"):
            items, _, _ = C.mal({})
        self.assertEqual([(i["title"], i["medium"], i["status"], i["rating"]) for i in items],
                         [("Title 1", "anime", "in_progress", None), ("Title 2", "anime", "completed", 9), ("M", "manga", "planned", None)])
        self.assertEqual((items[0]["progress"], items[0]["year"], items[1]["dates"]["finished"], items[2]["progress"]["total"]), ({"done": 3, "total": 24, "unit": "episodes"}, 2011, "2020-05-06", None))
        self.assertEqual(urllib.parse.parse_qs(urllib.parse.urlsplit(asked[0]).query)["limit"], ["1000"])

    def test_the_permission_is_never_carried_to_another_address(self):
        self.key("mal")
        page = json.dumps({"data": [node(1)], "paging": {"next": "https://elsewhere.example/v2"}})
        with mock.patch.object(C, "http", mock.Mock(return_value=page)) as asked, self.assertRaises(RuntimeError):
            C.mal({})
        self.assertEqual(asked.call_count, 1)

    def test_with_an_app_id_a_public_name_is_enough_for_mal(self):
        with mock.patch.dict(A.APP_IDS, {"mal": "ID"}), mock.patch.object(C, "http", mock.Mock(return_value='{"data": []}')) as asked:
            C.mal({"myanimelist": {"username": "some one"}})
        self.assertIn("/users/some%20one/animelist", asked.call_args_list[0].args[0])
        self.assertEqual(asked.call_args_list[0].kwargs["headers"], {"X-MAL-CLIENT-ID": "ID"})

    # -------------------------------------------------------- files from the Downloads folder

    def watch(self, site, files, old=()):
        """Starts waiting, then lets the files arrive. Returns what was taken."""
        d = Path(tempfile.mkdtemp(prefix="eh-test-"))
        for name, text in old:
            (d / name).write_bytes(text)
            os.utime(d / name, (1, 1))
        with mock.patch.dict(os.environ, {"OTIUM_DOWNLOADS": str(d)}), mock.patch.object(A, "PACE", 0.02), mock.patch.object(A, "take_file", side_effect=A.take_file) as took:
            if old:
                time.sleep(0.05)
                with mock.patch.object(A.time, "time", return_value=time.time() + 3):       # what was there before is older than the start
                    A.fetch(site, self.started.append)
            else:
                A.fetch(site, self.started.append)
            for name, text in files:
                (d / name).write_bytes(text)
            time.sleep(0.4)
            due, end = sum(A.which(site, d / name) is not None for name, _ in files), time.time() + 5         # a busy machine may need longer
            while time.time() < end and (w := A.WATCH.get(site)) and (len(w["got"]) < due or len(w["got"]) >= len(A.WANTS[site])):       # with everything there, it stops by itself
                time.sleep(0.02)
            got = list((A.WATCH.get(site) or {"got": None})["got"] or [])
            waiting = site in A.WATCH
            A.cancel(site)
            time.sleep(0.05)
        self.assertEqual(sorted(p.name for p in d.iterdir()), sorted(n for n, _ in (*files, *old)))      # nothing is moved or removed
        shutil.rmtree(d)
        return [Path(c.args[1]).name for c in took.call_args_list], got, waiting

    def test_the_file_of_letterboxd_is_taken_and_nothing_else(self):
        took, _, waiting = self.watch("letterboxd", [("holiday.zip", b"PK"), ("letterboxd-me-2026.zip.crdownload", b"PK"), ("letterboxd-me-2026.zip", b"PK")])
        self.assertEqual((took, waiting, self.started), (["letterboxd-me-2026.zip"], False, ["letterboxd"]))
        self.assertTrue((core.EXPORTS / "letterboxd" / "letterboxd-me-2026.zip").exists())

    def test_imdb_is_known_by_its_first_line_and_waits_for_the_second_file(self):
        took, got, waiting = self.watch("imdb", [("bank.csv", b"Date,Amount\n1,2\n"), ("a1b2.csv", b"Const,Your Rating,Date Rated\n")])
        self.assertEqual((took, got, waiting), (["a1b2.csv"], ["your ratings"], True))
        took, _, waiting = self.watch("imdb", [("a.csv", b"Const,Your Rating\n"), ("b.csv", b"Position,Const,Created\n")])
        self.assertEqual((sorted(took), waiting), (["a.csv", "b.csv"], False))

    def test_both_lists_of_mal_are_taken(self):
        took, _, waiting = self.watch("mal", [("animelist_1_-_2.xml.gz", gzip.compress(b"<myanimelist/>")), ("mangalist_1_-_2.xml.gz", gzip.compress(b"<myanimelist/>"))])
        self.assertEqual((len(took), waiting), (2, False))

    def test_a_file_from_before_is_left_alone(self):
        took, _, waiting = self.watch("letterboxd", [], old=[("letterboxd-me-2020.zip", b"PK")])
        self.assertEqual((took, waiting), ([], True))

    def test_the_folder_is_only_looked_at_after_you_asked(self):
        self.assertEqual(A.WATCH, {})
        for site in ("steam", "spotify", "simkl"):
            with self.assertRaises(ValueError):
                A.fetch(site, self.started.append)

    def test_what_is_still_missing_is_shown(self):
        A.WATCH["imdb"] = {"at": time.time(), "got": ["your ratings"]}
        a = self.row("imdb")
        self.assertEqual((a["state"], a["got"], a["left"]), ("busy", ["your ratings"], ["your watchlist"]))
        self.assertTrue(a["fetch"].startswith("https://www.imdb.com/"))


if __name__ == "__main__":
    unittest.main()
