"""Signing in to MyAnimeList through the small service that keeps the secret: the whole way round, and everything that must not work."""
import json
import shutil
import subprocess
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from unittest import mock

from test_app import SAFE, Clean

import accounts as A  # noqa: E402
import connectors as C  # noqa: E402
import core  # noqa: E402

HERE = Path(__file__).resolve().parent
NODE = shutil.which("node")


REAL = urllib.request.urlopen


def near(req, *a, **k):
    """Only this PC is asked."""
    url = req if isinstance(req, str) else req.full_url
    if not url.startswith("http://127.0.0.1:"):
        raise AssertionError("a test asked the internet")
    return REAL(req, *a, **k)


class Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def step(url, **headers):
    """One request, without following it: where it leads."""
    try:
        with urllib.request.build_opener(Stay).open(urllib.request.Request(url, headers=headers), timeout=20) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        with e:
            return e.code, e.headers.get("Location") or e.read().decode()


@unittest.skipUnless(SAFE and NODE, "needs Node, and a temporary folder")
class Door(Clean):
    @classmethod
    def setUpClass(cls):
        cls.run_ = subprocess.Popen([NODE, str(HERE / "door.mjs"), str(HERE.parent / "service" / "mal.js")], stdout=subprocess.PIPE, text=True)
        cls.at = f"http://127.0.0.1:{int(cls.run_.stdout.readline())}"

    @classmethod
    def tearDownClass(cls):
        cls.run_.kill()
        cls.run_.wait()
        cls.run_.stdout.close()

    def setUp(self):
        super().setUp()
        self.started, self.path = [], C.SECRETS / "mal-token.json"
        self.path.unlink(missing_ok=True)
        A.CODES.clear()
        for p in (mock.patch.object(A, "DOOR", self.at), mock.patch.dict(A.APP_IDS, {"mal": ""}), mock.patch("urllib.request.urlopen", near)):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(lambda: self.path.unlink(missing_ok=True))
        self.addCleanup(A.CODES.clear)

    def round(self, port=8765, **headers):
        """As a browser goes: the service, MyAnimeList, the service again, and home to this PC."""
        at = A.signin_begin("mal", port)["url"]
        way = [at]
        for _ in range(3):
            code, at = step(at, **headers)
            self.assertEqual(code, 302, at)
            way.append(at)
        return way, dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(at).query))

    def test_one_click_all_the_way_round(self):
        self.assertTrue(A.by_click("mal"))
        self.assertEqual(next(a for a in A.overview() if a["key"] == "mal")["mode"], "signin")
        way, q = self.round()
        self.assertTrue(way[-1].startswith("http://127.0.0.1:8765/signin/mal?"))
        self.assertEqual(A.signin_end("mal", q, self.started.append), {"ok": True})
        self.assertEqual((self.started, A.CODES), (["mal"], {}))
        self.assertTrue(A.token("mal").startswith("A"))
        # neither the secret nor the permission nor the bare code ever stands in an address that reaches this PC
        self.assertNotIn("SECRET", " ".join(way))
        self.assertNotIn("CODE", way[-1])
        self.assertNotIn(self.path.read_text(encoding="utf-8").split('"access_token": "')[1].split('"')[0] + "&", " ".join(way))

    def test_a_permission_that_ran_out_is_renewed(self):
        core.save_json(self.path, {"access_token": "old", "refresh_token": "R1", "expires_at": 1})
        self.assertNotEqual(A.token("mal"), "old")
        self.assertGreater(core.load_json(self.path, {})["expires_at"], 1e9)

    def test_one_that_is_no_longer_allowed_is_none(self):
        core.save_json(self.path, {"access_token": "old", "refresh_token": "taken back", "expires_at": 1})
        self.assertIsNone(A.token("mal"))

    def test_the_service_being_away_keeps_the_permission(self):
        core.save_json(self.path, {"access_token": "old", "refresh_token": "R1", "expires_at": 1})
        with mock.patch.object(A, "DOOR", "http://127.0.0.1:9"), self.assertRaises(RuntimeError):
            A.token("mal")
        self.assertEqual(core.load_json(self.path, {})["refresh_token"], "R1")

    def test_saying_no_there_ends_it(self):
        _, q = self.round(**{"X-No": "1"})
        self.assertEqual(q["error"], "access_denied")
        with self.assertRaisesRegex(ValueError, "no permission"):
            A.signin_end("mal", q, self.started.append)
        self.assertEqual((self.started, A.CODES, self.path.exists()), ([], {}, False))

    def test_the_box_alone_is_worth_nothing(self):
        _, q = self.round()
        A.CODES["mal"]["verifier"] = "somebody else's"
        with self.assertRaises(ValueError):
            A.signin_end("mal", q, self.started.append)
        self.assertFalse(self.path.exists())

    def test_an_answer_to_another_question_is_refused(self):
        _, q = self.round()
        A.signin_begin("mal", 8765)
        with self.assertRaisesRegex(ValueError, "did not match"):
            A.signin_end("mal", q, self.started.append)

    def test_it_only_ever_leads_back_to_this_pc(self):
        good = {"port": "8765", "state": "s" * 32, "challenge": "c" * 43}
        for bad in ({"port": "80"}, {"port": "8765@evil.example"}, {"port": "8765.evil.example"}, {"state": "x"}, {"state": "a b" * 10}, {"challenge": "short"}):
            code, text = step(f"{self.at}/api/mal/begin?" + urllib.parse.urlencode({**good, **bad}))
            self.assertEqual((code, "Location" in text), (400, False), bad)
        for forged in ("", "AAAA", "A" * 400):
            self.assertEqual(step(f"{self.at}/api/mal/back?" + urllib.parse.urlencode({"code": "x", "state": forged}))[0], 400)

    def test_nonsense_is_answered_calmly(self):
        for what, body in (("token", b"{}"), ("token", b"null"), ("token", b"not json"), ("renew", b"{}"), ("renew", b'{"refresh_token": 5}'), ("token", b"x" * 9000)):
            with self.assertRaises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(urllib.request.Request(f"{self.at}/api/mal/{what}", data=body), timeout=20)
            with e.exception as got:
                self.assertEqual(got.code, 400, (what, body[:20]))
                self.assertIn("error", json.loads(got.read()))

    def test_without_the_service_the_file_way_stays(self):
        with mock.patch.object(A, "DOOR", ""):
            self.assertFalse(A.by_click("mal"))
            with self.assertRaises(ValueError):
                A.signin_begin("mal", 8765)
            self.assertTrue(next(a for a in A.overview() if a["key"] == "mal").get("fetch"))


if __name__ == "__main__":
    unittest.main()
