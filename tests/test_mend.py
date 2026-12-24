"""Damaged files and locked sign-ins: a power cut must not cost anybody their diary, and a copied file must not give away a sign-in."""
import json
import os
import shutil
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

from test_app import Clean
from test_cloud import Cloud

import accounts as A  # noqa: E402
import cloud as K  # noqa: E402
import core  # noqa: E402
import covers  # noqa: E402
import me  # noqa: E402
import tracker  # noqa: E402
import vault  # noqa: E402

HALF = '{"items": [ {"id": "x", '
WINDOWS = unittest.skipUnless(os.name == "nt", "Windows' own protection")


class Fresh(Clean):
    def setUp(self):
        self.wipe()
        super().setUp()
        self.addCleanup(self.wipe)

    def wipe(self):
        for p in (core.BACKUPS, core.LOCKED, core.DATA / "cloud"):
            shutil.rmtree(p, ignore_errors=True)
        for p in (core.MENDED, core.CONFIG, *(f for f, _ in core._kept().values())):
            p.unlink(missing_ok=True)
        covers.BOOK.update(all=None, by={})

    def break_(self, path, text=HALF):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text if isinstance(text, bytes) else text.encode())


class Mending(Fresh):
    def test_every_kind_of_file_with_copies_comes_back(self):
        for name, (path, label) in core._kept().items():
            one, two = ([{"names": [n]}] for n in "ab") if name == "covers" else ({"n": {"v": v}} for v in (1, 2))
            for damage in (HALF, "", b"\0" * 300, b"\xff\xfe\xfa", "7", '{"a": 1}' if name == "covers" else "[1]"):
                with self.subTest(name=name, damage=damage[:6]):
                    core.save_json(path, one)
                    core.save_json(path, two)
                    self.break_(path, damage)
                    self.assertEqual(core.load_json(path, {}), one)               # as it was before the last change
                    self.assertEqual(json.loads(path.read_text("utf-8")), one)
                    self.assertIn(label, core.mended())
                    self.assertEqual(core.mended(), "")                           # said once

    def test_something_else_in_a_file_is_damage_too(self):
        core.save_json(core.OVERRIDES, {"x": {"rating": 8}})
        core.save_json(core.OVERRIDES, {"x": {"rating": 9}})
        self.break_(core.OVERRIDES, '{"x": 9}')
        self.assertEqual(core.load_json(core.OVERRIDES, {}), {"x": {"rating": 8}})
        self.break_(core.LIBRARY, '{"a": 1}')
        self.assertIsInstance(core.load_json(core.LIBRARY, {})["items"], list)
        self.break_(core.OVERRIDES, "[1]")
        core.save_json(core.OVERRIDES, {"x": {"rating": 10}})                     # nobody read it in between: it must not become the copy
        self.assertNotEqual(json.loads((core.BACKUPS / "edits-last.json").read_text("utf-8")), [1])

    def test_whatever_goes_wrong_at_the_start_the_rest_still_happens(self):
        for text in ("null", "[1]", '{"a": 1}'):
            self.break_(core.MENDED, text)
            self.assertEqual(core.mended(), "")
        core.save_json(me.FILE, {"n": 1})
        with mock.patch.object(tracker, "look_over", side_effect=TypeError("nobody thought of this")):
            self.assertEqual(tracker.sound(), [])
        self.assertTrue(list(core.BACKUPS.glob("personal-2*.json")))

    def test_the_copy_of_a_day_is_used_when_the_last_one_is_damaged_too(self):
        core.save_json(me.FILE, {"n": 1})
        core.keep_copies()
        os.rename(next(core.BACKUPS.glob("personal-2*.json")), core.BACKUPS / "personal-2026-03-09.json")
        self.break_(core.BACKUPS / "personal-last.json")
        self.break_(me.FILE)
        self.assertEqual(core.load_json(me.FILE), {"n": 1})
        self.assertIn("from 9 March", core.mended())

    def test_without_a_copy_the_app_opens_and_says_so(self):
        self.break_(me.FILE)
        self.assertEqual(core.load_json(me.FILE, {}), {})
        self.assertIn("no copy of your diary", core.mended())
        self.assertEqual([p.read_text() for p in (core.BACKUPS / "damaged").glob("personal-*")], [HALF])

    def test_a_damaged_file_never_becomes_a_copy(self):
        core.save_json(me.FILE, {"n": 1})
        self.break_(me.FILE)
        core.save_json(me.FILE, {"n": 2})
        self.assertFalse((core.BACKUPS / "personal-last.json").exists())

    def test_the_library_is_built_again(self):
        self.site("imdb", {"title": "A Quiet Film", "medium": "movie", "year": 2020})
        self.break_(core.LIBRARY)
        self.assertEqual([i["title"] for i in core.load_json(core.LIBRARY)["items"]], ["A Quiet Film"])
        self.assertIn("Nothing of yours is missing", core.mended())

    def test_a_damaged_list_of_a_site_is_read_again(self):
        self.break_(core.SOURCES / "imdb.json")
        self.break_(core.LIBRARY)
        self.assertEqual(tracker.sound(), ["imdb"])
        self.assertFalse((core.SOURCES / "imdb.json").exists())
        with mock.patch.object(tracker, "run_job", side_effect=lambda job: job(print)), mock.patch.object(tracker.sync, "run") as run, mock.patch.object(tracker, "prewarm_images"):
            core.save_json(core.SYNC_LOG, [{"at": core.now_iso()}])
            tracker.auto_sync(["imdb"])
            self.assertEqual(run.call_args[0][0], ["imdb"])
        core.SYNC_LOG.unlink()

    def test_an_app_that_stays_open_reads_the_lists_again_and_makes_copies(self):
        core.save_json(me.FILE, {"n": 1})
        for hours, times in ((1, 0), (13, 1)):
            core.save_json(core.SYNC_LOG, [{"at": (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()}])
            with mock.patch.object(tracker.LEAVING, "wait", side_effect=[False, True]), mock.patch.object(tracker, "auto_sync") as sync:
                tracker.stay_fresh()
            self.assertEqual(sync.call_count, times)
        self.assertTrue(list(core.BACKUPS.glob("personal-2*.json")))
        core.SYNC_LOG.unlink()

    def test_what_can_be_fetched_again_is_simply_dropped(self):
        f = core.DATA / "cache" / "art.json"
        self.break_(f)
        self.assertEqual(core.load_json(f, {}), {})
        self.assertEqual(core.mended(), "")

    def test_a_file_that_is_not_the_apps_own_is_never_moved(self):
        f = core.HOME / "exports" / "mine.json"
        self.break_(f)
        self.assertRaises(SystemExit, core.load_json, f)
        self.assertEqual(core.load_side(f, 5), 5)
        self.assertTrue(f.is_file())

    def test_the_window_is_told_and_nobody_else(self):
        self.break_(me.FILE)
        core.load_json(me.FILE)
        self.assertEqual((tracker.app_state()["mended"], tracker.app_state({"full": "1"})["mended"]), ("", ""))
        self.assertIn("diary", tracker.app_state({"said": "1"})["mended"])


class Locking(Fresh):
    def setUp(self):
        super().setUp()
        self.token = core.LOCKED / "x-token.json"

    @WINDOWS
    def test_a_sign_in_cannot_be_read_in_its_file(self):
        core.save_json(self.token, {"access_token": "VERYSECRET"})
        self.assertNotIn("VERYSECRET", self.token.read_text())
        vault.OPEN.clear()
        self.assertEqual(core.load_json(self.token), {"access_token": "VERYSECRET"})

    @WINDOWS
    def test_what_was_readable_is_locked_at_the_next_start_and_stays_signed_in(self):
        self.break_(self.token, json.dumps({"access_token": "VERYSECRET"}))
        self.break_(core.CONFIG, json.dumps({"tmdb": {"api_key": "KEYKEY"}, "steam": {"vanity": "me", "api_key": "STEAMKEY"}, "imdb": {"user_id": "ur1"}}))
        tracker.sound()
        everything = "".join(p.read_text("utf-8") for p in core.HOME.rglob("*.json"))
        for word in ("VERYSECRET", "KEYKEY", "STEAMKEY"):
            self.assertNotIn(word, everything)                                    # the copies in backups included
        vault.OPEN.clear()
        cfg = core.load_config()
        self.assertEqual((cfg["tmdb"]["api_key"], cfg["steam"], cfg["imdb"]), ("KEYKEY", {"vanity": "me", "api_key": "STEAMKEY"}, {"user_id": "ur1"}))
        self.assertEqual(core.load_json(self.token)["access_token"], "VERYSECRET")

    @WINDOWS
    def test_changing_another_setting_leaves_the_keys_locked_and_working(self):
        core.save_config({"tmdb": {"api_key": "KEYKEY"}})
        A._config(lambda c: c.setdefault("imdb", {}).update(user_id="ur2"))
        self.assertNotIn("KEYKEY", core.CONFIG.read_text())
        self.assertEqual((core.load_config()["tmdb"]["api_key"], core.load_config()["imdb"]["user_id"]), ("KEYKEY", "ur2"))

    @WINDOWS
    def test_locked_on_another_pc_means_signing_in_again(self):
        core.save_json(self.token, {"access_token": "VERYSECRET"})
        core.save_config({"tmdb": {"api_key": "KEYKEY"}, "imdb": {"user_id": "ur1"}})
        vault.OPEN.clear()
        with mock.patch.object(vault, "_dpapi", return_value=None):
            self.assertEqual(core.load_json(self.token, {}), {})
            self.assertEqual(core.load_config(), {"tmdb": {}, "imdb": {"user_id": "ur1"}})
        vault.OPEN.clear()
        for bad in ("locked:", "locked:###", "locked:AAAA"):
            self.assertIsNone(vault.unlock(bad))

    def test_where_nothing_can_be_locked_it_still_works(self):
        with mock.patch.object(vault, "_dpapi", return_value=None):
            core.save_json(self.token, {"access_token": "T"})
            self.assertEqual(core.load_json(self.token), {"access_token": "T"})

    def test_a_damaged_sign_in_is_thrown_away_and_no_copy_is_kept(self):
        self.break_(self.token, '{"access_token": "VERYSEC')
        self.assertEqual(core.load_json(self.token, {}), {})
        self.assertFalse(self.token.exists() or (core.BACKUPS / "damaged").exists())


class Together(Cloud):
    """A repaired file on one PC must not delete anything on the others."""

    def damaged(self, copies):
        self.film(), self.film("Another Film", "2"), self.sync()
        self.film("A Third Film", "3")
        self.sync()
        if not copies:
            shutil.rmtree(core.BACKUPS, ignore_errors=True)
        core.MANUAL.write_text(HALF)

    def titles(self):
        return sorted(i["title"] for i in core.build_library()["items"])

    def test_with_and_without_a_copy_everything_comes_back(self):
        for start in (True, False):
            for copies in (True, False):
                with self.subTest(start=start, copies=copies):
                    self.empty()
                    self.google.files.clear() if hasattr(self.google, "files") else None
                    self.pc = None
                    self.on(f"pc-{start}-{copies}")
                    self.damaged(copies)
                    if start:
                        tracker.sound()                                           # noticed at the start
                        self.film("Added After", "4")                             # and this is a change of yours again
                    self.sync()
                    self.assertEqual(self.titles(), sorted(["A Quiet Film", "Another Film", "A Third Film", *(["Added After"] if start else [])]))
                    self.assertFalse(core.UNSURE.exists())
                    self.sync()
                    self.assertEqual(len(self.titles()), 4 if start else 3)

    def test_what_you_deleted_stays_deleted(self):
        a = self.film()
        self.film("Another Film", "2")
        self.sync()
        import actions
        actions.do({"op": "remove", "id": a}, lambda k: None, lambda i: None)
        self.sync()
        core.MANUAL.write_text(HALF)                                              # the last copy still has the film
        tracker.sound()
        self.sync()
        self.assertEqual(self.titles(), ["Another Film"])


for _t in [t for t in dir(Cloud) if t.startswith("test_")]:       # those run in test_cloud already
    setattr(Together, _t, None)
del Clean, Cloud


if __name__ == "__main__":
    unittest.main()
