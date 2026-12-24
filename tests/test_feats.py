"""What you did in a Steam game. Steam and the Steam app are played by small stand-ins; nothing here asks the internet."""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ["OTIUM_GAMES"] = ""              # and never ask the real service
os.environ["OTIUM_DOOR"] = ""
if "core" not in sys.modules:
    os.environ["EH_HOME"] = tempfile.mkdtemp(prefix="eh-test-")          # never touch a real library
sys.path[:0] = [str(Path(__file__).resolve().parent.parent / "scripts"), str(Path(__file__).resolve().parent.parent)]

import feats as F  # noqa: E402

KEY, SID, SHORT = "SECRETKEY", "76561197960265729", "1"
NOW = int(time.time())
GAME = {"id": "g1", "medium": "game", "title": "A Game", "ids": {"steam": "10"}, "sources": [{"name": "steam"}], "extra": {"playtime_hours": 12.4, "played_2_weeks_hours": 1}, "dates": {"last": "2020-03-05"}}
LIB = {"items": [GAME, {**GAME, "id": "g2", "sources": [{"name": "epic"}]}]}
STEAM = {
    "GetSchemaForGame": {"game": {"availableGameStats": {
        "achievements": [{"name": "A", "displayName": "First", "description": "Begin.", "icon": "a.jpg", "icongray": "a-grey.jpg", "hidden": 0}, {"name": "B", "displayName": "Second", "description": "Go on.", "icon": "b.jpg", "icongray": "b-grey.jpg", "hidden": 0},
                         {"name": "C", "displayName": "Third", "description": "Climb.", "icon": "c.jpg", "icongray": "c-grey.jpg", "hidden": 0}, {"name": "D", "displayName": "The butler", "hidden": 1, "icon": "d.jpg", "icongray": "d-grey.jpg"}],
        "stats": [{"name": "kills", "displayName": "Enemies beaten"}, {"name": "x_1", "displayName": "x_1"}, {"name": "t", "displayName": "Total Time Played"}, {"name": "zero", "displayName": "Rounds Won"}]}}},
    "GetGlobalAchievementPercentagesForApp": {"achievementpercentages": {"achievements": [{"name": "A", "percent": "80.0"}, {"name": "B", "percent": 3.24}, {"name": "C", "percent": 60}, {"name": "D", "percent": 57}]}},
    "GetPlayerAchievements": {"playerstats": {"achievements": [{"apiname": "A", "achieved": 1, "unlocktime": NOW - 90 * 86400}, {"apiname": "B", "achieved": 1, "unlocktime": NOW}, {"apiname": "C", "achieved": 0, "unlocktime": 0}, {"apiname": "D", "achieved": 0}]}},
    "GetUserStatsForGame": {"playerstats": {"stats": [{"name": "kills", "value": 4280}, {"name": "x_1", "value": 9}, {"name": "t", "value": 99}, {"name": "zero", "value": 0}]}},
}


class Feats(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="eh-feats-"))
        self.down, self.asked, self.cfg = {}, [], {"steam": {"api_key": KEY, "steamid64": SID}}

        def http(url, **_):
            name = url.split("/")[4]
            self.asked.append(name)
            if self.down.get(name) or self.down.get("all"):
                raise RuntimeError(self.down.get(name) or self.down["all"])
            return json.dumps(STEAM[name])
        for p in (mock.patch.object(F, "FOLDER", self.dir / "cache"), mock.patch.object(F.C, "STEAM_DIR", self.dir / "steam"), mock.patch.object(F.C, "http", http), mock.patch.object(F, "load_config", lambda: self.cfg)):
            p.start()
            self.addCleanup(p.stop)

    def here(self, **data):
        f = self.dir / "steam" / "userdata" / SHORT / "config" / "librarycache" / "10.json"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps([["other", {}], ["achievements", {"version": 1, "data": data}]]), "utf-8")

    def page(self, **q):
        return F.page({"id": "g1", **q}, LIB)

    def test_the_newest_comes_first_and_a_hidden_one_is_only_counted(self):
        d = self.page()
        self.assertEqual((d["done"], d["total"], d["hidden"], d["average"], d["note"]), (2, 4, 1, 2, ""))
        self.assertEqual([(f["title"], f["done"], f["when"] != "") for f in d["feats"]], [("Second", True, True), ("First", True, True), ("Third", False, False)])
        self.assertEqual((d["feats"][0]["when"], d["feats"][0]["share"], d["feats"][0]["icon"], d["feats"][2]["icon"]), ("today", 3.2, "b.jpg", "c-grey.jpg"))
        self.assertNotIn("butler", json.dumps(d))

    def test_time_and_the_games_own_numbers(self):
        d = self.page()
        self.assertEqual([f["value"] for f in d["facts"]], ["12", "1", "5 Mar 2020"])
        self.assertEqual(d["facts"][1]["label"], "hour in the last two weeks")
        self.assertEqual(d["stats"], [{"value": "4,280", "label": "Enemies beaten"}])

    def test_the_rarest_is_named_once_there_are_a_few(self):
        self.here(nTotal=4, vecHighlight=[{"strID": "D", "strName": "The butler", "bAchieved": True, "rtUnlocked": NOW - 5}])
        self.assertEqual([self.page()["facts"][-1][k] for k in ("value", "label")], ["3.2%", "of players have “Second”, your rarest"])

    def test_the_key_is_in_no_answer_and_in_no_file(self):
        d = self.page()
        self.assertNotIn(KEY, json.dumps(d) + "".join(f.read_text("utf-8") for f in (self.dir / "cache").iterdir()))

    def test_without_a_key_the_steam_app_on_this_pc_is_read(self):
        self.cfg = {"steam": {"local_account_ids": [SHORT]}}
        self.here(nTotal=9, nAchieved=1, vecHighlight=[{"strID": "A", "strName": "First", "strDescription": "Begin.", "strImage": "a.jpg", "bAchieved": True, "rtUnlocked": NOW - 86400, "flAchieved": 80.04}],
                  vecUnachieved=[{"strID": "C", "strName": "Third", "bAchieved": False, "flAchieved": 60, "flCurrentProgress": 0, "flMaxProgress": 0}, {"strID": "B", "strName": "Second", "bAchieved": False, "flAchieved": 3, "flCurrentProgress": 90, "flMaxProgress": 500}])
        d = self.page()
        self.assertEqual((d["done"], d["total"]), (1, 9))
        self.assertEqual([(f["title"], f["when"], f["steps"]) for f in d["feats"]], [("First", "yesterday", ""), ("Second", "", "90 of 500"), ("Third", "", "")])
        self.assertIn("names 3 of the 9", d["note"])
        self.assertEqual(self.asked, ["GetGlobalAchievementPercentagesForApp"])

    def test_both_together_what_the_app_knows_first_counts_too(self):
        self.here(nTotal=4, vecHighlight=[{"strID": "D", "strName": "The butler", "strDescription": "Find out who it was.", "strImage": "d.jpg", "bAchieved": True, "rtUnlocked": NOW - 5, "bHidden": True}], vecUnachieved=[{"strID": "C", "flCurrentProgress": 7, "flMaxProgress": 30}])
        d = self.page()
        self.assertEqual((d["done"], d["total"], d["hidden"]), (3, 4, 0))
        self.assertEqual(next(f["text"] for f in d["feats"] if f["title"] == "The butler"), "Find out who it was.")
        self.assertEqual(d["feats"][-1]["steps"], "7 of 30")

    def test_steam_is_not_asked_twice_and_the_last_answer_stays_when_it_is_away(self):
        self.page()
        self.asked.clear()
        self.page()
        self.assertEqual(self.asked, [])
        self.down["all"] = "could not reach api.steampowered.com"
        with mock.patch.object(F.time, "time", lambda: NOW + 3600):
            d = self.page()
        self.assertEqual((d["done"], d["unsure"]), (2, False))
        self.assertIn("known last", d["note"])

    def test_a_quick_answer_asks_nobody(self):
        self.assertEqual((self.page(quick="1")["total"], self.asked), (0, []))

    def test_a_private_game_does_not_say_nothing_was_done(self):
        self.down["GetPlayerAchievements"] = "HTTP 403 from api.steampowered.com"
        d = self.page()
        self.assertEqual((d["unsure"], d["total"]), (True, 4))
        self.assertIn("private", d["note"])

    def test_a_game_without_any_still_has_its_time(self):
        self.down = {k: "HTTP 400 from api.steampowered.com" for k in STEAM}
        d = self.page()
        self.assertEqual((d["total"], d["feats"], d["note"], len(d["facts"])), (0, [], "", 3))

    def test_only_games_you_have_on_steam(self):
        self.assertEqual(F.page({"id": "g2"}, LIB), {"none": True})
        self.assertEqual(F.page({"id": "gone"}, LIB), {"none": True})
        self.assertEqual(self.asked, [])

    def test_a_damaged_file_of_the_steam_app_is_no_reason_to_fail(self):
        self.here(nTotal=4)
        (self.dir / "steam" / "userdata" / SHORT / "config" / "librarycache" / "10.json").write_text("{", "utf-8")
        self.assertEqual(self.page()["done"], 2)

    def test_icons_come_from_where_all_of_them_are(self):
        new = "https://shared.steamstatic.com/community_assets/images/apps/10/ab.jpg"
        self.assertEqual([F.icon("https://steamcdn-a.akamaihd.net/steamcommunity/public/images/apps/10/ab.jpg"), F.icon(new), F.icon(""), F.icon("a.jpg")], [new, new, None, "a.jpg"])

    def test_names_meant_for_people(self):
        for label, name, good in (("Enemies beaten", "kills", True), ("kills", "k", False), ("TotalKills", "k", False), ("total_kills", "k", False), ("等级", "k", False), ("Level", "lvl", True), ("Level", "Level", False), ("", "k", False)):
            self.assertEqual(F._says(label, name), good, label)


if __name__ == "__main__":
    unittest.main()
