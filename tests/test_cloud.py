"""Online sync: several PCs, one hidden folder in somebody's Google Drive. Here Google is a dictionary, and a PC is a folder that is swapped in."""
import base64
import hashlib
import io
import json
import re
import shutil
import tempfile
import time
import unittest
import urllib.error
import urllib.parse
from pathlib import Path
from unittest import mock

from test_app import SAFE, Clean

import accounts as A  # noqa: E402
import actions as D  # noqa: E402
import cloud as K  # noqa: E402
import core  # noqa: E402
import covers  # noqa: E402
import fun  # noqa: E402
import me  # noqa: E402
import prefs  # noqa: E402

FACE, JPG = "face-1700000000000.jpg", b"\xff\xd8\xff" + b"x" * 40


class Google:
    """The few things of Google Drive that are used, and what it says when something is wrong."""

    def __init__(self):
        self.files, self.n, self.asked, self.fail = {}, 0, [], None

    def error(self, code, why):
        return urllib.error.HTTPError("https://www.googleapis.com", code, why, {}, io.BytesIO(json.dumps({"error": {"errors": [{"reason": why}]}}).encode()))

    def stamp(self):
        self.n += 1
        return f"2026-12-23T10:00:{self.n // 60 % 60:02d}.{self.n:04d}Z"

    def ask(self, method, url, body=None, headers=None):
        self.asked.append((method, url))
        if self.fail:
            raise self.fail
        u = urllib.parse.urlsplit(url)
        if u.path == "/token":
            q = dict(urllib.parse.parse_qsl(body.decode()))
            return json.dumps({"access_token": "A", "expires_in": 3600, **({"refresh_token": "R", "scope": f"openid {K.SCOPE}", "id_token": "h." + base64.urlsafe_b64encode(b'{"email":"me@example.com","sub":"1"}').decode().rstrip("=") + ".s"} if "code" in q else {})}).encode()
        if u.path == "/revoke":
            return b""
        assert u.netloc == "www.googleapis.com" and headers["Authorization"] == "Bearer A", url
        fid = u.path.rsplit("/", 1)[-1]
        if method == "GET" and "alt=media" in u.query:
            return self.files[fid]["data"]
        if method == "GET":
            return json.dumps({"files": [{k: v for k, v in {**f, "id": i}.items() if k != "data"} for i, f in self.files.items()]}).encode()
        if method == "DELETE":
            del self.files[fid]
            return b""
        at = self.stamp()
        if method == "PATCH":
            self.files[fid].update(data=body, modifiedTime=at)
        else:
            cut = re.search("boundary=(.+)", headers["Content-Type"])[1].encode()
            _, head, data = body.split(b"--" + cut)[:3]
            fid = f"id{self.n}"
            self.files[fid] = {"name": json.loads(head.split(b"\r\n\r\n", 1)[1])["name"], "data": data.split(b"\r\n\r\n", 1)[1][:-2], "modifiedTime": at, "createdTime": at}
        return json.dumps({"id": fid, "modifiedTime": at}).encode()

    def names(self):
        return sorted(f["name"] for f in self.files.values())


@unittest.skipUnless(SAFE, "refuses to run on anything but a temporary folder")
class Cloud(Clean):
    def setUp(self):
        super().setUp()
        self.google, self.shelf, self.pc, self.clock = Google(), Path(tempfile.mkdtemp(prefix="eh-test-")), None, 1_800_000_000.0
        for p in (mock.patch.object(K, "_ask", self.google.ask), mock.patch.dict(K.NOW, {"busy": False, "problem": "", "rev": 0, "mark": None, "next": 0.0, "again": False, "open": None}), mock.patch.object(K, "APP_ID", "ID"), mock.patch.object(K, "APP_WORD", "")):
            p.start()
            self.addCleanup(p.stop)
        self.on("one")

    def tearDown(self):
        self.empty()
        shutil.rmtree(self.shelf, ignore_errors=True)
        core.build_library()

    def empty(self):
        for p in core.HOME.iterdir():
            shutil.rmtree(p) if p.is_dir() else p.unlink()
        covers.BOOK.update(all=None, by={})

    def on(self, pc):
        """Sit down at another PC: everything of the first is put away."""
        if self.pc:
            shutil.copytree(core.HOME, self.shelf / self.pc, dirs_exist_ok=False) if not (self.shelf / self.pc).exists() else (shutil.rmtree(self.shelf / self.pc), shutil.copytree(core.HOME, self.shelf / self.pc))
        self.empty()
        if (self.shelf / pc).exists():
            shutil.copytree(self.shelf / pc, core.HOME, dirs_exist_ok=True)
        else:
            core.SOURCES.mkdir(parents=True, exist_ok=True)
            core.save_json(K.TOKEN, {"refresh_token": "R", "access_token": "A", "expires_at": time.time() + 1e6, "sub": "1", "email": "me@example.com"})
            core.build_library()
        self.pc = pc

    def sync(self):
        self.clock += 60                                             # time passes between one round and the next
        with mock.patch.object(K.time, "time", return_value=self.clock):
            return K.round_()

    def film(self, title="A Quiet Film", tmdb="1", **more):
        out, _ = D.add({"title": title, "medium": "movie", "year": 2020, "ids": {"tmdb": tmdb}, **more})
        return out["id"]

    # ---------------------------------------------------- the point of it

    def test_what_you_do_on_one_pc_is_on_the_other(self):
        ref = self.film()
        D.change(ref, {"my_rating": 9, "notes": "with Åse"})
        me.act({"op": "goal", "kind": "movie", "n": 40})
        prefs.set_look({"theme": "light"})(cfg := {})
        core.save_json(core.CONFIG, {**cfg, "profile": {"name": "Ada", "welcomed": True}})
        self.sync()
        self.on("two")
        self.assertTrue(self.sync())
        it = D.item(ref)
        self.assertEqual((it["title"], it["my_rating"], it["notes"], me.load()["goals"]["movie"]["n"], prefs.look()["theme"], prefs.who()["name"]), ("A Quiet Film", 9, "with Åse", 40, "light", "Ada"))
        self.assertFalse(self.sync())                                # and then it is quiet

    def test_the_later_change_wins_whichever_pc_speaks_first(self):
        ref = self.film()
        self.sync()
        self.on("two")
        self.sync()
        D.change(ref, {"my_rating": 4})
        self.sync()
        self.on("one")
        D.change(ref, {"my_rating": 8, "notes": "better than I thought"})
        self.sync()
        self.assertEqual(D.item(ref)["my_rating"], 8)
        self.on("two")
        self.sync()
        self.assertEqual((D.item(ref)["my_rating"], D.item(ref)["notes"]), (8, "better than I thought"))

    def test_different_things_changed_on_both_are_both_kept(self):
        ref = self.film()
        self.sync()
        self.on("two")
        self.sync()
        D.change(ref, {"notes": "from two"})
        other = self.film("Another", "2")
        self.on("one")
        D.change(ref, {"my_rating": 7})
        self.sync()
        self.on("two")
        self.sync()
        self.on("one")
        self.sync()
        self.assertEqual((D.item(ref)["notes"], D.item(ref)["my_rating"], bool(D.item(other))), ("from two", 7, True))

    def test_what_you_take_out_stays_out_everywhere(self):
        ref = self.film()
        self.sync()
        self.on("two")
        self.sync()
        self.on("one")
        D.remove(ref)
        self.sync()
        self.on("two")
        self.sync()
        self.assertIsNone(D.item(ref))
        self.on("one")
        self.sync()
        self.assertIsNone(D.item(ref))

    def test_a_rating_taken_back_is_taken_back_everywhere(self):
        ref = self.film()
        D.change(ref, {"my_rating": 9, "favorite": True})
        self.sync()
        self.on("two")
        self.sync()
        D.change(ref, {"my_rating": None})
        self.sync()
        self.on("one")
        self.sync()
        self.assertEqual((D.item(ref).get("my_rating"), D.item(ref)["favorite"]), (None, True))

    def test_a_new_pc_never_wipes_the_others(self):
        ref = self.film()
        core.save_json(core.CONFIG, {"profile": {"name": "Ada"}, "look": {"accent": "#8CC8FF"}})
        self.sync()
        self.on("two")
        core.save_json(core.CONFIG, {"profile": {"name": "PC two"}, "look": {"accent": "#FFB454", "covers": "large"}})      # chosen before anybody signed in there
        mine = self.film("Only Here", "7")
        self.sync()
        self.assertEqual((prefs.who()["name"], prefs.look()["accent"], prefs.look()["covers"]), ("Ada", "#8CC8FF", "large"))
        self.on("one")
        self.sync()
        self.assertTrue(D.item(ref) and D.item(mine))

    def test_three_pcs_end_up_alike_in_any_order(self):
        ref = self.film()
        for pc, n in (("one", 5), ("two", 6), ("three", 7)):
            self.on(pc)
            self.sync()
            D.change(ref, {"my_rating": n})
        for pc in ("two", "three", "one", "three", "two", "one"):
            self.on(pc)
            self.sync()
        got = []
        for pc in ("one", "two", "three"):
            self.on(pc)
            got.append(D.item(ref)["my_rating"])
        self.assertEqual(len(set(got)), 1)

    def test_a_clock_that_is_wrong_does_not_freeze_a_title(self):
        ref = self.film()
        self.clock += 9e6                                            # this PC lives months ahead
        self.sync()
        D.change(ref, {"my_rating": 3})
        self.sync()
        self.clock -= 9e6
        self.on("two")
        self.sync()
        D.change(ref, {"my_rating": 8})
        self.sync()
        self.on("one")
        self.sync()
        self.assertEqual(D.item(ref)["my_rating"], 8)

    # ---------------------------------------------------- the lists of the sites

    def lists(self, name, *titles, at="2026-12-20T10:00:00+00:00"):
        core.save_json(core.SOURCES / f"{name}.json", {"source": name, "count": len(titles), "retrieved": at, "items": [core.make_item(name, medium="game" if name in K.FOUND else "movie", title=t, year=2000, status="completed", ids={"imdb": f"tt{abs(hash(t)) % 9999}"}) for t in titles]})
        core.build_library()

    def titles(self):
        return sorted(i["title"] for i in core.load_json(core.LIBRARY)["items"])

    def test_a_new_pc_has_the_whole_library_without_connecting_anything(self):
        self.lists("simkl", "Alpha", "Beta")
        self.sync()
        self.on("two")
        self.sync()
        self.assertEqual(self.titles(), ["Alpha", "Beta"])
        row = next(a for a in A.overview() if a["key"] == "simkl")
        self.assertEqual((row["state"], row["line"].startswith("2 titles from ")), ("todo", True))

    def test_a_list_whose_titles_name_another_source_comes_whole(self):
        core.save_json(core.SOURCES / "spotify_top.json", {"source": "spotify_top", "count": 1, "retrieved": "2026", "items": [core.make_item("spotify", medium="music", title="Song", ids={"spotify": "s"})]})
        self.sync()
        self.on("two")
        self.sync()
        self.assertEqual(self.titles(), ["Song"])

    def test_a_site_you_connect_here_counts_from_then_on(self):
        self.lists("simkl", "Alpha")
        self.sync()
        self.on("two")
        self.sync()
        self.lists("simkl", "Beta")
        self.sync()
        self.assertEqual((self.titles(), [p.name for p in core.SOURCES.glob("*~*")]), (["Beta"], []))

    def test_games_found_on_both_pcs_are_all_there(self):
        self.lists("epic", "Big Game")
        self.sync()
        self.on("two")
        self.lists("epic", "Small Game")
        self.sync()
        self.assertEqual(self.titles(), ["Big Game", "Small Game"])

    def test_a_disconnected_account_does_not_come_back_from_another_pc(self):
        self.lists("simkl", "Alpha")
        self.sync()
        self.on("two")
        self.sync()
        A.disconnect("simkl")
        self.sync()
        self.assertEqual(self.titles(), [])

    def test_an_account_you_leave_on_the_one_pc_leaves_the_other(self):
        self.lists("simkl", "Alpha")
        self.sync()
        self.on("two")
        self.sync()
        self.on("one")
        A.disconnect("simkl")
        self.sync()
        self.on("two")
        self.sync()
        self.assertEqual(self.titles(), [])

    # ---------------------------------------------------- pictures

    def test_your_picture_comes_along(self):
        prefs.PICTURES.mkdir(parents=True, exist_ok=True)
        (prefs.PICTURES / FACE).write_bytes(JPG)
        core.save_json(core.CONFIG, {"profile": {"pic": FACE}})
        self.sync()
        self.on("two")
        self.sync()
        self.assertEqual((prefs.who()["pic"], (prefs.PICTURES / FACE).read_bytes()), (FACE, JPG))
        self.sync()
        self.assertEqual(self.google.names().count(f"pic-me-{FACE}"), 1)

    def test_a_cover_of_your_own_comes_along_under_every_name(self):
        covers.OWN.mkdir(parents=True, exist_ok=True)
        (covers.OWN / "cover-1700000000001.jpg").write_bytes(JPG)
        ref = self.film()
        covers.choose(D.item(ref), None, "tmdb-movie-1", "poster", "cover-1700000000001.jpg")
        self.sync()
        self.on("two")
        self.sync()
        self.assertEqual(covers.wear_item({}, D.item(ref)).get("poster"), "otium:cover-1700000000001.jpg")
        covers.choose(D.item(ref), None, None, "poster", "")
        self.sync()
        self.on("one")
        self.sync()
        self.assertEqual(covers.wear_item({}, D.item(ref)), {})

    # ---------------------------------------------------- what must never happen

    def test_keys_names_and_sign_ins_never_leave_the_pc(self):
        core.save_json(core.CONFIG, {"steam": {"api_key": "SECRETKEY", "steamid64": "SECRETID"}, "anilist": {"username": "SECRETNAME", "write_through": "on"}, "tmdb": {"api_key": "SECRETKEY"}, "profile": {"name": "Ada"}, "tell": {"on": True, "closed": True, "deals": False}})
        core.save_json(core.SOURCES / "simkl.json", {"source": "simkl", "account": "SECRETNAME", "notes": ["SECRETNAME"], "count": 1, "retrieved": "2026", "items": [core.make_item("simkl", title="Alpha")]})
        core.save_json(A.C.SECRETS / "simkl-token.json", {"access_token": "SECRETTOKEN"})
        self.film()
        self.sync()
        sent = "".join(json.dumps(K._unpack(f["data"])) for f in self.google.files.values())
        self.assertIn("Ada", sent)
        self.assertNotIn("SECRET", sent)
        self.on("two")
        self.sync()
        self.assertEqual((prefs.tell()["on"], prefs.tell()["closed"], prefs.tell()["deals"]), (False, False, False))

    def test_nothing_changes_here_when_a_file_cannot_be_read(self):
        ref = self.film()
        self.sync()
        self.on("two")
        mine = self.film("Mine", "5")
        for bad in (b"not a file", K._pack([1]), K._pack({"v": K.FORM + 1, "entries": {}})):
            next(f for f in self.google.files.values() if f["name"].startswith("state-")).update(data=bad, modifiedTime=self.google.stamp())
            before = (core.MANUAL.read_bytes(), len(self.google.files))
            self.assertFalse(K.go())
            self.assertTrue(K.NOW["problem"])
            self.assertEqual((core.MANUAL.read_bytes(), len(self.google.files)), before)
        self.assertTrue(D.item(mine) and not D.item(ref))

    def test_nonsense_in_an_entry_never_breaks_the_library(self):
        self.film()
        self.sync()
        f = next(f for f in self.google.files.values() if f["name"].startswith("state-"))
        d = K._unpack(f["data"])
        d["entries"].update({"m\tzz": {"t": 3e12, "v": {"title": 5}}, "o\tx\tstatus": {"t": 3e12, "v": "planned"}, "l\ttheme": {"t": 3e12, "v": "purple"}, "w\tpic": {"t": 3e12, "v": "../../x.jpg"}, "d\tq": {"t": 3e12, "v": 3}, "c\tn": {"t": 3e12, "v": [1]},
                             "z\tlater": {"t": 5, "v": "from a newer version"}, "bad": 7, "l\tnew": {"t": "x"}, "o\tx\tnotes": {"t": 9e14, "v": "x"}})
        f.update(data=K._pack(d), modifiedTime=self.google.stamp())
        self.on("two")
        self.sync()
        self.assertEqual((self.titles(), prefs.look()["theme"], prefs.who()["pic"]), (["A Quiet Film"], "dark", ""))
        self.assertFalse(self.sync())
        sent = [K._unpack(x["data"]) for x in self.google.files.values() if x["name"].startswith("state-")]
        self.assertTrue(all("z\tlater" in x["entries"] and "v" in x["entries"]["z\tlater"] for x in sent))       # what only a newer version knows is passed on, not deleted

    def test_when_the_line_drops_nothing_is_lost(self):
        ref = self.film()
        self.sync()
        D.change(ref, {"my_rating": 6})
        self.google.fail = urllib.error.URLError("gone")
        self.assertFalse(K.go())
        self.assertIn("cannot be reached", K.NOW["problem"])
        self.google.fail = None
        self.sync()
        self.on("two")
        self.sync()
        self.assertEqual(D.item(ref)["my_rating"], 6)

    def test_a_full_drive_and_an_ended_sign_in_are_said_plainly(self):
        self.film()
        self.google.fail = self.google.error(403, "storageQuotaExceeded")
        K.go()
        self.assertEqual(K.NOW["problem"], "Your Google Drive is full.")
        self.google.fail = None
        core.save_json(K.TOKEN, {"refresh_token": "R", "sub": "1", "expires_at": 0})
        with mock.patch.object(K, "_ask", side_effect=urllib.error.HTTPError("u", 400, "x", {}, io.BytesIO(b'{"error":"invalid_grant"}'))):
            K.go()
        self.assertIn("Sign in again", K.NOW["problem"])

    def test_nothing_to_hand_over_is_one_question(self):
        self.film()
        self.sync()
        self.sync()
        self.google.asked.clear()
        self.sync()
        self.assertEqual([m for m, _ in self.google.asked], ["GET"])

    def test_another_google_account_gets_nothing_of_the_first_ones_past(self):
        ref = self.film()
        self.sync()
        D.remove(ref)
        self.sync()
        core.save_json(K.TOKEN, {**core.load_json(K.TOKEN), "sub": "2"})
        self.google.files.clear()
        self.sync()
        state = next(K._unpack(f["data"]) for f in self.google.files.values() if f["name"].startswith("state-"))
        self.assertFalse(any("v" not in e for e in state["entries"].values()))

    # ---------------------------------------------------- signing in and out

    def test_signing_in_with_one_click(self):
        K.TOKEN.unlink()
        self.assertEqual((K.page()["offered"], K.page()["on"]), (True, False))
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(K.act({"op": "signin"}, 8765)["url"]).query))
        self.assertEqual((q["redirect_uri"], q["scope"], q["code_challenge_method"]), ("http://127.0.0.1:8765/signin/google", f"openid email profile {K.SCOPE}", "S256"))
        self.assertEqual(q["code_challenge"], base64.urlsafe_b64encode(hashlib.sha256(K.NOW["mark"]["verifier"].encode()).digest()).decode().rstrip("="))
        with self.assertRaisesRegex(ValueError, "not started"):
            K.end({"code": "c", "state": "somebody else's"})
        K.end({"code": "c", "state": q["state"]})
        p = K.page()
        self.assertEqual((p["on"], p["email"], p["waiting"]), (True, "me@example.com", ""))

    def greet(self, name="Me Myself", url="https://lh3.googleusercontent.com/a/x=s96-c", data=JPG):
        core.save_json(K.TOKEN, {**core.load_json(K.TOKEN), "hello": {"name": name, "picture": url}})
        asked, usual = [], K._ask

        def ask(method, u, *a, **k):
            if "googleusercontent" not in u:
                return usual(method, u, *a, **k)
            asked.append(u)
            return data
        with mock.patch.object(K, "_ask", ask):
            self.assertTrue(K.go(), K.NOW["problem"])
        return asked, prefs.who()

    def profile(self, **who):
        cfg = core.load_json(core.CONFIG, {}) or {}
        cfg["profile"] = who
        core.save_config(cfg)

    def test_the_google_photo_and_name_fill_what_is_empty(self):
        self.profile(welcomed=True)
        asked, who = self.greet()
        self.assertEqual((asked, who["name"], (prefs.PICTURES / who["pic"]).read_bytes()), (["https://lh3.googleusercontent.com/a/x=s640-c"], "Me Myself", JPG))
        self.assertNotIn("hello", core.load_json(K.TOKEN))
        self.assertTrue(K.NOW["again"])                                         # and on to the other PCs
        prefs.PICTURES.joinpath(who["pic"]).unlink()

    def test_what_somebody_chose_beats_the_google_photo(self):
        self.profile(name="Chosen", pic="")                                     # a name of their own, and the picture taken away on purpose
        asked, who = self.greet()
        self.assertEqual((asked, who["name"], who["pic"]), ([], "Chosen", ""))

    def test_only_a_picture_from_google_is_taken(self):
        for url, data in (("https://example.com/a.jpg", JPG), ("http://lh3.googleusercontent.com/a", JPG), ("https://lh3.googleusercontent.com/a", b"<html>")):
            self.profile(name="Me")
            self.assertEqual(self.greet(url=url, data=data)[1]["pic"], "", url)

    def test_without_the_folder_there_is_no_sign_in(self):
        K.TOKEN.unlink()
        K.begin(1)
        with mock.patch.object(K, "_ask", return_value=b'{"access_token":"A","refresh_token":"R","scope":"openid"}'), self.assertRaisesRegex(ValueError, "not ticked"):
            K.end({"code": "c", "state": K.NOW["mark"]["state"]})
        self.assertFalse(K.signed_in())

    def test_signing_out_here_leaves_the_rest_alone(self):
        ref = self.film()
        self.sync()
        n = len(self.google.files)
        K.act({"op": "out"}, 1)
        self.assertEqual((K.signed_in(), len(self.google.files), bool(D.item(ref))), (False, n, True))
        self.assertFalse(any("revoke" in u for _, u in self.google.asked))

    def test_deleting_the_online_copy_keeps_the_library(self):
        ref = self.film()
        self.sync()
        K.act({"op": "erase"}, 1)
        self.assertEqual((self.google.files, K.signed_in(), bool(D.item(ref))), ({}, False, True))
        self.assertTrue(any("revoke" in u for _, u in self.google.asked))

    def test_every_kind_of_entry_goes_there_and_back(self):
        self.film()
        D.change(self.film("Two", "2"), {"my_rating": 5, "favorite": True})
        me.act({"op": "feedback", "key": "k", "v": "no", "card": {"title": "No"}})
        me.act({"op": "queue", "id": "tmdb-1"})
        me.act({"op": "pref", "k": "adventure", "v": 3})
        me.log("watched", "movie", "Two", ref="tmdb-2")
        fun.keep({"op": "score", "game": "guess", "n": 12})
        fun.keep({"op": "winner", "id": "tmdb-2", "kind": "movie"})
        K._give_uids()
        was = {k: v for k, (v, _) in K.flat().items()}
        self.assertLessEqual(set("omkfqpdbh"), {k[0] for k in was})
        self.sync()
        self.on("two")
        self.sync()
        now = {k: v for k, (v, _) in K.flat().items()}
        self.assertEqual(now, was)


if __name__ == "__main__":
    unittest.main()
