"""Title pages, episodes, people and updates. Nothing here asks the internet for anything: every site is played by a small stand-in."""
import hashlib
import http.server
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

os.environ["OTIUM_GAMES"] = ""              # and never ask the real service
os.environ["OTIUM_DOOR"] = ""
if "core" not in sys.modules:
    os.environ["EH_HOME"] = tempfile.mkdtemp(prefix="eh-test-")          # never touch a real library
sys.path[:0] = [str(Path(__file__).resolve().parent.parent / "scripts"), str(Path(__file__).resolve().parent.parent)]

import catalog  # noqa: E402
import core  # noqa: E402
import episodes as E  # noqa: E402
import lookup  # noqa: E402
import me  # noqa: E402
import pages  # noqa: E402
import people  # noqa: E402
import shelves as S  # noqa: E402
import updates as U  # noqa: E402
import world as W  # noqa: E402

SAFE = "eh-test-" in str(core.HOME)


def ago(days):
    return (date.today() - timedelta(days=days)).isoformat()


class Counting(unittest.TestCase):
    def test_episodes_are_numbered_through_the_series_and_specials_are_not(self):
        parts = E._count([{"eps": [{"n": 1}, {"n": 2}]}, {"eps": [{"n": 1}]}, {"eps": [{"n": 1}], "extra": True}])
        self.assertEqual([[e["at"] for e in p["eps"]] for p in parts], [[1, 2], [3], [0]])

    def test_dates_say_when_and_whether_it_is_out(self):
        self.assertEqual(E._when("2024-07-07"), ("7 July 2024", True))
        self.assertEqual(E._when(ago(-1)), ("tomorrow", False))
        self.assertEqual(E._when(ago(-5)), ("in 5 days", False))
        self.assertEqual(E._when(None), ("", True))
        self.assertEqual(E._when("not a date"), ("", True))
        soon = datetime.now(timezone.utc) + timedelta(days=30)
        self.assertFalse(E._when(None, soon.isoformat())[1])
        self.assertTrue(E._when(None, "2020-01-01T10:00:00+00:00")[1])

    def test_a_series_without_a_key_comes_from_tvmaze(self):
        def ep(season, n, **k):
            return {"season": season, "number": n, "name": f"S{season}E{n}", "summary": "<p>It <b>happens</b>.</p>", "airdate": "2020-01-01", "runtime": 50, "rating": {"average": 8.1}, "image": None, "type": "regular", **k}
        d = E._maze({"status": "Ended", "_embedded": {"seasons": [{"number": 1, "image": None}], "episodes": [ep(1, 1), ep(1, 2), ep(2, 1), ep(1, None, type="significant_special")]}})
        self.assertEqual([(p["label"], p["count"]) for p in d["parts"]], [("Season 1", 2), ("Season 2", 1), ("Specials", 1)])
        self.assertEqual(d["parts"][0]["eps"][0]["text"], "It happens.")
        self.assertTrue(d["over"])

    def test_a_long_anime_is_cut_into_parts(self):
        media = {"Media": {"episodes": 130, "duration": 24, "status": "FINISHED", "nextAiringEpisode": None, "streamingEpisodes": [{"title": "Episode 3 - The third", "thumbnail": "https://x/3.jpg"}]}}
        with mock.patch.object(E, "_kitsu_id", return_value=None), mock.patch.object(W, "al_query", return_value=media):
            d = E._anime("1")
        self.assertEqual([p["label"] for p in d["parts"]], ["1 to 50", "51 to 100", "101 to 130"])
        self.assertEqual((d["parts"][0]["eps"][2]["title"], d["parts"][0]["eps"][0]["title"]), ("The third", "Episode 1"))

    def test_volumes_belong_to_the_manga_that_was_asked_for(self):
        rows = [{"trackName": n, "artworkUrl100": "https://a/100x100bb.jpg", "releaseDate": "2020-01-01T00:00:00Z"} for n in ("Berserk Volume 2", "Berserk Volume 1", "Berserk of Gluttony Vol. 1", "Berserk Deluxe Volume 1", "Berserk, Vol. 3")]
        with mock.patch.object(W, "_get", return_value={"results": rows}):
            d = E._volumes("Berserk", None)
        self.assertEqual([e["n"] for e in d["parts"][0]["eps"]], [1, 2, 3])


@unittest.skipUnless(SAFE, "refuses to run on anything but a temporary folder")
class Pages(unittest.TestCase):
    def setUp(self):
        for f in (core.MANUAL, core.OVERRIDES, core.CONFIG):
            f.unlink(missing_ok=True)
        core.build_library()

    def test_a_page_brings_scores_pictures_faces_and_reviews(self):
        card = {"key": "tmdb-tv-7", "medium": "tv", "title": "A Long Show", "year": 2020, "genres": ["Drama"], "ids": {"tmdb": "7"}, "source": "TMDB", "url": "https://x"}
        full = {"card": card, "facts": [["Status", "Ended"]], "bits": ["TV-MA", "2 seasons"], "scores": [{"label": "IMDb", "value": "8.1", "sub": "9,000 votes"}], "cast": [{"name": "Somebody", "as": "The one", "img": None, "key": "person-tmdb-5"}],
                "shots": [{"s": "https://a", "l": "https://b"}], "videos": [{"title": "Trailer", "img": "https://c", "tube": "abc"}], "reviews": [{"who": "r", "text": "Good."}]}
        with mock.patch.object(lookup, "title", return_value=full):
            got = pages.title({"key": "tmdb-tv-7", "full": "1"})
        self.assertEqual(got["meta"], S._line("Series", 2020, "TV-MA", "2 seasons"))
        self.assertEqual((got["scores"][0]["value"], got["cast"][0]["key"], got["videos"][0]["tube"], got["reviews"][0]["blurb"]), ("8.1", "person-tmdb-5", "abc", "Good."))
        self.assertTrue(got["hasEpisodes"])

    def test_a_rating_given_while_the_details_arrive_is_kept(self):
        card = {"key": "tmdb-movie-31", "medium": "movie", "title": "Slow To Load", "year": 2007, "genres": [], "ids": {"tmdb": "31"}, "source": "TMDB", "url": "https://x"}

        def slow(*_):
            core.save_json(core.MANUAL, {"source": "manual", "items": [core.make_item("manual", medium="movie", title="Slow To Load", year=2007, status="completed", rating=10, ids={"tmdb": "31"})]})
            core.build_library()
            return {"card": card}
        with mock.patch.object(lookup, "title", side_effect=slow):
            got = pages.title({"key": "tmdb-movie-31", "full": "1"})
        self.assertEqual((got.get("mine"), got.get("myRating"), got["status"]), (True, 10, "completed"))

    def test_a_list_is_read_again_as_far_as_it_was_shown(self):
        core.save_json(core.MANUAL, {"source": "manual", "items": [core.make_item("manual", medium="movie", title=f"Film {n:03}", year=2000, status="completed", ids={"tmdb": str(900 + n)}) for n in range(7)]})
        core.build_library()

        def names(**q):
            got = pages.listing({"kind": "movie", "src": "mine", "sort": "title", **q}, [], limit=2)
            return [t["title"][-1] for t in got["tiles"]], got["more"]
        self.assertEqual((names(page="2"), names(pages="3"), names(pages="4")), ((["2", "3"], True), (["0", "1", "2", "3", "4", "5"], True), (["0", "1", "2", "3", "4", "5", "6"], False)))

    def test_a_list_says_what_it_is_before_its_catalogue_answers(self):
        with mock.patch.object(catalog, "browse", side_effect=AssertionError("the catalogue was asked")):
            head = pages.listing({"kind": "game", "src": "all", "sort": "best", "head": "1"}, [])
        with mock.patch.object(catalog, "browse", return_value=([], False)):
            whole = pages.listing({"kind": "game", "src": "all", "sort": "best"}, [])
        self.assertEqual({k: head[k] for k in ("title", "note", "shape", "groups")}, {k: whole[k] for k in ("title", "note", "shape", "groups")})
        self.assertEqual((head["title"], head["tiles"], head["more"]), ("All games", [], False))

    def test_a_page_of_a_catalogue_is_asked_for_once(self):
        catalog.PAGES.clear()
        self.addCleanup(catalog.PAGES.clear)
        with mock.patch.object(catalog, "_steam", return_value=([{"title": "One", "poster": "p"}, {"title": "No cover"}], True)) as ask:
            first, _ = catalog.browse("game")
            first[0]["title"] = "changed by whoever got it"
            self.assertEqual(catalog.browse("game"), ([{"title": "One", "poster": "p"}], True))
            self.assertEqual(ask.call_count, 1)
            catalog.browse("game", page=2)
            self.assertEqual(ask.call_count, 2)
            with mock.patch.object(catalog, "FRESH", 0):
                catalog.browse("game")
            self.assertEqual(ask.call_count, 3)
        with mock.patch.object(catalog, "_music", return_value=([], False)) as ask:                                       # nothing came: the next visit asks again
            catalog.browse("music"), catalog.browse("music")
            self.assertEqual(ask.call_count, 2)

    def test_what_is_not_for_you_is_in_no_row(self):
        def card(n):
            return {"key": f"tmdb-movie-{n}", "medium": "movie", "title": f"Film {n}", "year": 2024, "genres": ["Drama"], "ids": {"tmdb": str(n)}, "source": "TMDB", "url": "https://x", "votes": 900, "score": 7, "s": 1}
        cards = [card(n) for n in range(1, 9)]
        me.act({"op": "feedback", "key": "tmdb-movie-2", "v": "no", "card": cards[1]})
        self.addCleanup(me.act, {"op": "feedback", "key": "tmdb-movie-2"})
        soon = {"events": [{"kind": "movie", "date": ago(-3), "card": c} for c in cards[:3]], "unfinished": [{**c, "after": "Film 0"} for c in cards[:3]]}
        with mock.patch.object(catalog, "tops", return_value=[("hot", "Top ten films this week", cards)]):
            p = S.Page({"items": []}, [], {}, soon, me.turned_down())
            p.top("movie", "hot")
        self.assertEqual([(t["title"], t["rank"]) for t in p.rows[0]["tiles"]][:2], [("Film 1", 1), ("Film 3", 3)])        # the others keep their true place
        self.assertEqual([len(p.soon(("movie",))), len(p.next_parts(("movie",)))], [2, 2])
        with mock.patch.object(catalog, "browse", return_value=(cards, False)):
            self.assertNotIn("Film 2", [t["title"] for t in pages.listing({"kind": "movie", "src": "all"}, [])["tiles"]])
        with mock.patch.object(lookup, "title", return_value={"card": card(20), "similar": cards}):
            page = pages.title({"key": "tmdb-movie-20", "full": "1"})
            self.assertNotIn("Film 2", [t["title"] for r in page["rows"] for t in r["tiles"]])
        with mock.patch.object(lookup, "title", return_value={"card": cards[1]}):
            self.assertEqual(pages.title({"key": "tmdb-movie-2", "full": "1"})["feedback"], "no")                      # its own page still opens, and offers the way back

    def test_a_person_shows_what_you_have_of_them(self):
        core.save_json(core.MANUAL, {"source": "manual", "items": [core.make_item("manual", medium="movie", title="Seen It", year=2001, status="completed", ids={"tmdb": "11"})]})
        core.build_library()
        card = {"key": "tmdb-movie-11", "medium": "movie", "title": "Seen It", "year": 2001, "poster": "https://p", "ids": {"tmdb": "11"}, "source": "TMDB", "genres": [], "as": "Hero"}
        with mock.patch.object(people, "read", return_value={"name": "Somebody", "rows": [("Known for", [card])]}):
            got = pages.person({"key": "person-tmdb-5"})
        self.assertEqual([(r["title"], r["tiles"][0]["sub"]) for r in got["rows"]], [("In your library", "Hero"), ("Known for", "Hero")])
        page = {"cast": [{"name": "Somebody", "key": "person-tmdb-5"}, {"name": "Stranger", "key": "person-tmdb-6"}]}
        with mock.patch.object(lookup, "title", return_value=page), mock.patch.object(people, "read", side_effect=lambda k, _: {"rows": [("Known for", [card] if k.endswith("5") else [])]}):
            met = people.known("tmdb-tv-7", pages.library(), "key")
        self.assertEqual([(p["name"], [i["title"] for i in items]) for p, items in met], [("Somebody", ["Seen It"])])

    def test_more_from_the_people_leaves_out_the_title_and_its_series(self):
        def film(n, **k):
            return {"key": f"tmdb-movie-{n}", "medium": "movie", "title": f"Film {n}", "poster": "https://p", "year": 2000 + n, "genres": ["Drama"], "ids": {"tmdb": str(n)}, "source": "TMDB", **k}
        page = {"card": film(1), "related": [film(2, rel="Next")], "similar": [film(30)], "makers": [{"name": "Two Films", "as": "Directed it", "key": "person-tmdb-1"}, {"name": "Ada", "as": "Wrote it", "key": "person-tmdb-2"}], "cast": [{"name": "Bo", "as": "Hero", "key": "person-tmdb-3"}]}
        made = {"person-tmdb-1": [film(1, made=True), film(2, made=True), film(3, made=True), film(9, made=False)], "person-tmdb-2": [film(n, made=n != 7) for n in range(1, 8)], "person-tmdb-3": [film(n) for n in (1, 3, 11, 12, 13)]}
        with mock.patch.object(lookup, "title", return_value=page), mock.patch.object(people, "read", side_effect=lambda k, _: {"rows": [("Known for", made[k])]}):
            got = pages.also({"key": "tmdb-movie-1"})["rows"]
        self.assertEqual([(r["title"], [t["key"][11:] for t in r["tiles"]]) for r in got], [("More by Ada", ["3", "4", "5", "6"]), ("More with Bo", ["11", "12", "13"])])

    def test_a_page_nobody_recommends_from_shows_the_same_sort(self):
        cards = [{"key": f"wiki-{n}", "medium": "movie", "title": f"Old {n}", "poster": "https://p", "year": 1950, "genres": ["Crime"], "ids": {}, "source": "Wikipedia"} for n in range(4)]
        with mock.patch.object(lookup, "title", return_value={"card": cards[0], "similar": []}), mock.patch.object(catalog, "browse", return_value=(cards, False)) as asked:
            got = pages.also({"key": "wiki-0"})["rows"]
        self.assertEqual((got[0]["title"], len(got[0]["tiles"]), asked.call_args.args[:2]), ("More like this", 3, ("movie", "Crime")))

    def test_somebody_with_two_jobs_is_shown_once(self):
        d = {"id": 9, "title": "Film", "release_date": "2020-01-01", "credits": {"cast": [], "crew": [{"id": 1, "name": "Ada", "job": "Director"}, {"id": 1, "name": "Ada", "job": "Writer"}, {"id": 2, "name": "Bo", "job": "Writer"}]}}
        with mock.patch.object(W, "tmdb_get", return_value=d), mock.patch.object(lookup, "simkl_scores", return_value=[]):
            got = lookup._screen("movie", "9", "key")
        self.assertEqual([(m["name"], m["as"]) for m in got["makers"]], [("Ada", "Directed and wrote it"), ("Bo", "Wrote it")])

    def test_a_running_series_has_no_last_episode_yet(self):
        for status, want in (("Returning Series", None), ("Ended", 20)):
            d = {"id": 9, "name": "Show", "first_air_date": "2020-01-01", "status": status, "number_of_episodes": 20, "aggregate_credits": {"cast": [], "crew": []}}
            with mock.patch.object(W, "tmdb_get", return_value=d), mock.patch.object(lookup, "simkl_scores", return_value=[]):
                self.assertEqual(lookup._screen("tv", "9", "key")["card"].get("eps"), want)

    def test_an_episode_can_be_counted_on_a_series_you_have_not_added(self):
        import actions
        card = {"key": "tmdb-tv-7", "medium": "tv", "title": "A Long Show", "year": 2020, "ids": {"tmdb": "7"}, "eps": 20}
        got = actions.do({"op": "step", "key": "tmdb-tv-7", "by": 12}, lambda k: card)
        it = actions.item(got["id"])
        self.assertEqual((it["status"], it["progress"]["done"], it["progress"]["total"]), ("in_progress", 12, 20))

    def test_the_best_hit_is_the_best_known_one(self):
        film = {"key": "tmdb-movie-1", "medium": "movie", "title": "The Ring", "year": 2030, "votes": 0}
        game = {"key": "steam-1", "medium": "game", "title": "The Ring", "year": 2020, "votes": 700000, "genres": [], "ids": {"steam": "1"}, "source": "Steam"}
        for more, items, want in ((False, [film, game], "steam-1"), (True, [film], None), (True, [film, game], "steam-1")):
            with mock.patch.object(catalog, "search", return_value={"items": items, "more": more, "missing": []}):
                self.assertEqual((pages.search({"q": "the ring"})["best"] or {}).get("key"), want)

    def test_a_film_from_wikipedia_with_the_exact_name_stands_above_a_longer_title(self):
        film = {"key": "wiki-1", "medium": "movie", "title": "Megamind", "year": 2010, "votes": 0, "genres": [], "ids": {}, "source": "Wikipedia"}
        show = {"key": "maze-tv-2", "medium": "tv", "title": "Megamind Rules!", "year": 2024, "votes": 5000, "genres": [], "ids": {}, "source": "TVmaze"}
        for more, items, want in ((False, [show, film], "wiki-1"), (True, [show, film], None), (False, [show], "maze-tv-2")):
            with self.subTest(more=more, n=len(items)), mock.patch.object(catalog, "search", return_value={"items": items, "more": more, "missing": []}):
                got = pages.search({"q": "megamind"})
                self.assertEqual((got["best"] or {}).get("key"), want)
                if want == "wiki-1":
                    self.assertEqual(got["rows"][0]["title"], "Movies")

    def test_a_famous_numbered_part_stands_above_something_little_known_with_the_bare_name(self):
        film = {"key": "wiki-1", "medium": "movie", "title": "Grand Theft Auto", "year": 1977, "votes": 0, "genres": [], "ids": {}, "source": "Wikipedia"}
        game = {"key": "steam-1", "medium": "game", "title": "Grand Theft Auto V Legacy", "votes": 1_900_000, "genres": [], "ids": {"steam": "1"}, "source": "Steam"}
        other = {**game, "key": "steam-2", "title": "It Takes Two"}
        for q, items, want in (("grand theft auto", [film, game], "steam-1"), ("it", [{**film, "title": "It"}, other], "wiki-1")):
            with self.subTest(q=q), mock.patch.object(catalog, "search", return_value={"items": items, "more": False, "missing": []}):
                self.assertEqual(pages.search({"q": q})["best"]["key"], want)

    def test_a_song_without_a_number_is_found_by_name_and_artist(self):
        it = core.make_item("spotify", medium="music", title="Get Lucky (Radio Edit) [feat. Pharrell Williams]", creator="Daft Punk, Pharrell Williams", status="completed")
        it = {**it, "id": "song1", "extra": {}}
        rows = [{"id": 1, "title": "Get Lucky", "artist": {"name": "Karaoke Stars"}}, {"id": 2, "title": "Get Lucky (feat. Pharrell Williams)", "artist": {"name": "Daft Punk"}}]
        with mock.patch.object(W, "dz", return_value={"data": rows}):
            self.assertEqual(lookup.seek(it, None), "deezer-2")
        self.assertEqual(lookup.found(it), ("deezer-2", True))
        with mock.patch.object(W, "dz", return_value={"data": rows[:1]}):
            self.assertIsNone(lookup.seek({**it, "id": "song2"}, None))
        self.assertEqual((lookup.found({"id": "song2"}), lookup.found({"id": "song3"})), ((None, True), (None, False)))

    def test_a_film_known_only_by_name_must_fit_its_year(self):
        def card(n, title, year, votes):
            return {"id": n, "title": title, "release_date": f"{year}-05-01", "vote_count": votes, "poster_path": "/p"}
        hits = {"results": [card(1, "Glass Onion: A Knives Out Mystery", 2022, 900), card(2, "Glass Onion", 1999, 5)]}
        it = {"id": "film1", "medium": "movie", "title": "Glass Onion", "year": 2022, "ids": {}, "extra": {}}
        with mock.patch.object(W, "tmdb_get", return_value=hits):
            self.assertEqual(lookup.seek(it, "key"), "tmdb-movie-1")
            self.assertEqual(lookup.seek({**it, "id": "film2", "year": 1999}, "key"), "tmdb-movie-2")

    def test_the_first_look_says_that_more_is_coming(self):
        core.save_json(core.MANUAL, {"source": "manual", "items": [core.make_item("manual", medium="music", title="Song Of Mine", creator="Me", status="completed")]})
        ref = next(i["id"] for i in core.build_library()["items"] if i["title"] == "Song Of Mine")
        self.assertTrue(pages.title({"id": ref})["loading"])
        with mock.patch.object(lookup, "seek", return_value="deezer-77"), mock.patch.object(lookup, "title", return_value={"card": {"title": "Song Of Mine"}, "facts": [["Label", "L"]]}):
            got = pages.title({"id": ref, "full": "1"})
        self.assertEqual((got["key"], got["hear"], got["facts"][0]["value"]), ("deezer-77", "77", "L"))

    def test_a_series_without_a_shared_number_is_found_by_name_and_year(self):
        shows = [{"key": "maze-tv-1", "medium": "tv", "title": "The Flash", "year": 1990, "votes": 9}, {"key": "maze-tv-2", "medium": "tv", "title": "The Flash", "year": 2014, "votes": 5}, {"key": "maze-tv-3", "medium": "tv", "title": "The Flashback", "year": 2014, "votes": 99}, None]
        with mock.patch.object(catalog, "maze_search", return_value=shows), mock.patch.object(lookup, "title", side_effect=lambda key, _: {"card": {"key": key}}):
            self.assertEqual(lookup.spare({"medium": "tv", "title": "The Flash", "year": 2014, "ids": {"tmdb": "60735"}})["card"]["key"], "maze-tv-2")
            self.assertIsNone(lookup.spare({"medium": "tv", "title": "The Flash", "year": 2030, "ids": {}}))       # better nothing than another series
            self.assertIsNone(lookup.spare({"medium": "tv", "title": "The Flash", "year": None, "ids": {}}))
            self.assertIsNone(lookup.spare({"medium": "movie", "title": "The Flash", "year": 2014, "ids": {}}))
            self.assertIsNone(lookup.spare(None))

    def test_a_series_page_comes_from_tvmaze_when_the_usual_site_is_down(self):
        core.save_json(core.MANUAL, {"source": "manual", "items": [core.make_item("manual", medium="tv", title="Dragon House", year=2022, status="completed", ids={"simkl": "19", "imdb": "tt11"})]})
        ref = next(i["id"] for i in core.build_library()["items"] if i["title"] == "Dragon House")

        def title(key, _):
            if key.startswith("simkl"):
                raise RuntimeError("could not reach api.simkl.com")
            return {"card": {"key": key, "medium": "tv", "title": "Dragon House", "ids": {"tvmaze": "7"}}, "facts": [["Shown on", "HBO"]], "similar": []}
        with mock.patch.object(lookup, "title", side_effect=title), mock.patch.object(catalog, "maze_show", return_value={"id": 7}) as asked:
            got = pages.title({"id": ref, "full": "1"})
        self.assertEqual((got["key"], got["id"], got["facts"][0]["value"], asked.call_args.kwargs["imdb"]), ("maze-tv-7", ref, "HBO", "tt11"))

    def test_people_and_albums_are_found_too(self):
        who = [catalog.face("person-deezer-1", "The Band", "Artist, 6,000,000 listeners", None, 6e6), catalog.face("album-2", "The Band", "Album, The Band", "https://c", 20000), catalog.face("person-tmdb-3", "The Bandit", "Actor", None, 10)]
        film = {"key": "tmdb-movie-1", "medium": "movie", "title": "The Band", "year": 2030, "votes": 9, "genres": [], "source": "TMDB", "ids": {}}
        with mock.patch.object(catalog, "search", return_value={"items": [film], "who": who, "more": False, "missing": []}):
            got = pages.search({"q": "the band"})
        self.assertEqual((got["best"]["key"], got["best"]["kind"], got["best"]["meta"]), ("person-deezer-1", "person", "Artist  \u00b7  6,000,000 listeners"))
        song = {"key": "deezer-5", "medium": "music", "title": "Loud Night", "creator": "X", "votes": 900000, "genres": [], "source": "Deezer", "ids": {}}
        with mock.patch.object(catalog, "search", return_value={"items": [song], "who": [catalog.face("album-6", "Loud Night", "Single, X", "https://c", 800000)], "more": False, "missing": []}):
            self.assertEqual(pages.search({"q": "loud night"})["best"]["key"], "deezer-5")
        self.assertEqual([(r["title"], r["shape"], len(r["tiles"])) for r in got["rows"][:2]], [("People and artists", "round", 2), ("Movies", "tall", 1)])

    def test_something_unknown_does_not_stand_above_the_famous_game_with_the_same_words(self):
        game = {"key": "game-1", "medium": "game", "title": "Grand Theft Auto V", "votes": 1_900_000, "score": 8.7, "genres": [], "ids": {}, "source": "Steam"}
        book = {**game, "key": "book-1", "medium": "book", "title": "Grand Theft Auto", "votes": 0}
        artist = lambda fans: catalog.face("person-deezer-1", "Grand Theft Auto", f"Artist, {fans} listeners", None, fans)  # noqa: E731
        for items, fans, want in (([game, book], 68, "game-1"), ([game, book], 30_000_000, "person-deezer-1"), ([book], 0, "book-1"), ([], 68, "person-deezer-1")):
            got = {"items": items, "who": [artist(fans)] if fans else [], "missing": [], "more": False}
            with self.subTest(want=want, fans=fans), mock.patch.object(catalog, "search", return_value=got):
                self.assertEqual(pages.search({"q": "grand theft auto"})["best"]["key"], want)

    def test_a_search_asks_for_people_and_keeps_those_whose_name_fits(self):
        artists = {"data": [{"id": 1, "name": "Daft Punk", "nb_fan": 5}, {"id": 2, "name": "Moby", "nb_fan": 9}]}
        records = {"data": [{"id": 3, "title": "Homework", "record_type": "album", "artist": {"name": "Daft Punk"}}]}
        catalog.ASKED.clear()
        with mock.patch.object(W, "dz", side_effect=lambda p: artists if "artist" in p else records), mock.patch.object(W, "_get", side_effect=RuntimeError), mock.patch.object(W, "al_query", side_effect=RuntimeError):
            got = catalog.search("daft punk", None, W.Have({"items": []}), "person")
            for _ in range(20):
                if not got["more"]:
                    break
                got = catalog.search("daft punk", None, W.Have({"items": []}), "person")
        self.assertEqual([c["key"] for c in got["who"]], ["person-deezer-1"])
        catalog.ASKED.clear()

    def test_a_series_from_japan_stays_when_the_anime_site_does_not_answer(self):
        show = {"key": "maze-tv-9", "medium": "tv", "title": "Naruto", "lang": "ja", "genres": ["Animation"], "votes": 4000, "ids": {}}
        other = {"key": "wiki-7", "medium": "anime", "title": "Naruto season 2", "votes": 0, "genres": [], "ids": {}}
        real = {"key": "anilist-20", "medium": "anime", "title": "Naruto", "votes": 500000, "genres": [], "ids": {}}

        def ask(anime):
            catalog.ASKED.clear()
            with mock.patch.object(catalog, "simkl_chart", return_value=[]), mock.patch.object(catalog, "maze_search", return_value=[show]), mock.patch.object(catalog, "wiki_search", return_value=[other]), mock.patch("connectors.simkl_token", return_value=None), \
                    mock.patch.object(W, "_get", side_effect=RuntimeError), mock.patch.object(W, "dz", side_effect=RuntimeError), mock.patch.object(W, "al_query", **anime), mock.patch.object(W, "al_card", side_effect=lambda m: m):
                for _ in range(20):
                    got = catalog.search("naruto", None, W.Have({"items": []}))
                    if not got["more"]:
                        break
            catalog.ASKED.clear()
            return {c["key"] for c in got["items"]}
        self.assertEqual(ask({"side_effect": RuntimeError}), {"maze-tv-9", "wiki-7"})
        self.assertEqual(ask({"return_value": {"a": {"media": [real]}}}), {"anilist-20", "wiki-7"})

    def test_an_old_page_on_disk_is_read_again_in_the_new_form(self):
        path = lookup.DETAILS / "wiki-5.json"
        core.save_json(path, {"at": 9e12, "card": {"title": "old"}, "facts": []})
        with mock.patch.object(lookup, "_wiki", return_value={"card": {"title": "new"}, "facts": []}):
            self.assertEqual(lookup.title("wiki-5", None)["card"]["title"], "new")
        with mock.patch.object(lookup, "_wiki", side_effect=RuntimeError):
            self.assertEqual(lookup.title("wiki-5", None)["card"]["title"], "new")

    def test_the_general_lists_keep_what_you_have_and_tick_it(self):
        card = {"medium": "movie", "year": 2001, "poster": "https://p", "source": "TMDB", "genres": [], "score": 8.0}
        cards = [{**card, "key": f"tmdb-movie-{n}", "title": f"Film {n}", "ids": {"tmdb": str(n)}} for n in range(1, 13)]
        core.save_json(core.MANUAL, {"source": "manual", "items": [core.make_item("manual", medium="movie", title="Film 2", year=2001, status="completed", ids={"tmdb": "2"})]})
        lib = core.build_library()
        core.save_json(catalog.top_path("movie", "hot"), {"at": 9e12, "v": cards})
        p = S.Page(lib, [], {}, {})
        p.top("movie", "hot")
        tiles = p.rows[0]["tiles"]
        self.assertEqual([t["rank"] for t in tiles], list(range(1, 11)))
        self.assertEqual([t["title"] for t in tiles if t.get("mine")], ["Film 2"])


class Playing(unittest.TestCase):
    def test_only_a_video_number_is_ever_put_on_the_player_page(self):
        import tracker
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), tracker.Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        ask = lambda v: urllib.request.urlopen(f"http://127.0.0.1:{srv.server_port}/play?v={v}", timeout=5)      # noqa: E731
        with ask("dQw4w9WgXcQ") as r:
            self.assertIn(b"youtube-nocookie.com/embed/dQw4w9WgXcQ?", r.read())
            self.assertIn("frame-src https://www.youtube-nocookie.com", r.headers["Content-Security-Policy"])
        for bad in ("%22%3E%3Cscript%3E", "", "a%20b%20c%20d"):
            with self.assertRaises(urllib.error.HTTPError):
                ask(bad)


class Versions(unittest.TestCase):
    def rel(self, tag, pre=False, **k):
        return {"tag_name": tag, "prerelease": pre, "body": "", "assets": [{"name": f"Otium-Setup-{tag[1:]}.exe"}], **k}

    def test_versions_are_ordered_the_way_semver_says(self):
        want = ["3.0.0", "3.1.0-alpha", "3.1.0-beta.1", "3.1.0-beta.2", "3.1.0-beta.11", "3.1.0", "3.1.1", "3.10.0"]
        self.assertEqual(sorted(reversed(want), key=U.order), want)
        self.assertIsNone(U.order("latest"))

    def test_a_beta_tells_the_news_of_the_version_it_leads_to(self):
        root = Path(tempfile.mkdtemp(prefix="eh-news-"))
        (root / "CHANGELOG.md").write_text("# Changelog\n\n## 9.2.0\n- New.\n\n## 9.1.0-beta.2\n- Second try.\n\n## 9.1.0\n- Old.\n", "utf-8")
        with mock.patch.object(U, "ROOT", root):
            self.assertEqual([U.news(v) for v in ("9.2.0-beta.1", "9.2.0", "9.1.0-beta.2", "9.1.0", "8.0.0-beta.1")], [["- New."], ["- New."], ["- Second try."], ["- Old."], []])

    def test_stable_never_gets_a_beta_and_beta_gets_whatever_is_newest(self):
        all_ = [self.rel("v3.2.0-beta.1", True), self.rel("v3.1.0"), self.rel("v2.9.0"), self.rel("v9.0.0", draft=True), self.rel("nonsense")]
        self.assertEqual(U.pick(all_, "stable", "3.0.0")[0], "3.1.0")
        self.assertEqual(U.pick(all_, "beta", "3.0.0")[0], "3.2.0-beta.1")
        self.assertIsNone(U.pick(all_, "stable", "3.1.0"))
        self.assertIsNone(U.pick([self.rel("v3.2.0-beta.1")], "stable", "3.0.0"))       # not marked as a pre-release, but its name says it is
        self.assertIsNone(U.pick([self.rel("v3.2.0", assets=[])], "beta", "3.0.0"))

    def test_only_github_is_trusted(self):
        with mock.patch.object(U, "TEST", None):
            self.assertTrue(U._trusted("https://objects.githubusercontent.com/x"))
            for bad in ("http://github.com/x", "https://github.com.evil.example/x", "https://evilgithub.com/x", "file:///c:/x", ""):
                self.assertFalse(U._trusted(bad), bad)


@unittest.skipUnless(SAFE, "refuses to run on anything but a temporary folder")
class FromTheStore(unittest.TestCase):
    def test_the_store_copy_never_looks_for_versions_itself(self):
        kept = {}
        with mock.patch.object(U, "STORE", True), mock.patch.object(U, "_open", side_effect=AssertionError("asked the internet")), \
                mock.patch.object(U, "load_config", return_value={}):
            U.check(get=True)
            for op in ("check", "get", "take", "set"):
                self.assertIn("error", U.act({"op": op, "on": True}, None))
            self.assertEqual(U.act({"op": "auto"}, lambda f: f(kept)), {"ok": True})
            self.assertEqual(kept["updates"]["seen"], U.VERSION)                 # so the next version can still say what is new
            self.assertNotEqual(U.page()["state"], "ready")


class Downloading(unittest.TestCase):
    BYTES = b"MZ" + bytes(range(256)) * 900

    def setUp(self):
        core.CONFIG.unlink(missing_ok=True)
        for f in U.DIR.glob("*") if U.DIR.exists() else []:
            f.unlink()
        outer = self

        class Site(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                body = json.dumps(outer.feed).encode() if self.path == "/feed" else outer.BYTES
                self.send_response(200 if outer.feed is not None else 404)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass
        self.site = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
        threading.Thread(target=self.site.serve_forever, daemon=True).start()
        self.at = f"http://127.0.0.1:{self.site.server_port}"
        self.feed = [{"tag_name": "v99.0.0", "body": "New things", "assets": [{"name": "Otium-Setup-99.0.0.exe", "size": len(self.BYTES), "digest": "sha256:" + hashlib.sha256(self.BYTES).hexdigest(), "browser_download_url": self.at + "/file"}]}]
        for name, v in (("FEED", self.at + "/feed"), ("TEST", self.at)):
            p = mock.patch.object(U, name, v)
            p.start()
            self.addCleanup(p.stop)
        U.STATE.update(state="idle", done=0, at=0.0)

    def tearDown(self):
        self.site.shutdown()
        self.site.server_close()

    def test_a_new_version_is_fetched_checked_and_handed_over(self):
        U.check(get=True)
        self.assertEqual((U.STATE["state"], U.STATE["version"], U.page()["notes"]), ("ready", "99.0.0", "New things"))
        got = U.act({"op": "take"}, None)
        self.assertEqual(Path(got["url"]).read_bytes(), self.BYTES)
        U.STATE.update(state="idle")                      # the app was closed and opened again
        self.assertEqual(U.page()["state"], "ready")
        self.assertNotIn("stuck", U.page())
        U.STUCK.write_text("The folder is in use.\n", encoding="utf-8")         # what the installer leaves when it had to give up
        self.assertEqual(U.page()["stuck"], "The folder is in use.")
        U.act({"op": "take"}, None)                       # another try starts clean
        self.assertNotIn("stuck", U.page())
        Path(got["url"]).write_bytes(b"something else")
        self.assertIn("error", U.act({"op": "take"}, None))
        U.check(get=True)                                 # the damaged one is gone, so it is fetched anew
        self.assertEqual(Path(U.act({"op": "take"}, None)["url"]).read_bytes(), self.BYTES)

    def test_the_installer_of_the_running_version_is_cleared_away(self):
        U.check(get=True)
        with mock.patch.object(U, "VERSION", "99.0.0"):
            U.check(get=True)
            self.assertEqual((U.STATE["state"], list(U.DIR.glob("*"))), ("none", []))

    def test_a_wrong_or_missing_checksum_is_thrown_away(self):
        for digest in ("sha256:" + "0" * 64, None):
            self.feed[0]["assets"][0]["digest"] = digest
            U.check(get=True)
            self.assertEqual(U.STATE["state"], "failed")
            self.assertEqual([f.name for f in U.DIR.glob("*")] if U.DIR.exists() else [], [])

    def test_after_a_miss_the_next_look_really_asks_again(self):
        import accounts
        digest, self.feed[0]["assets"][0]["digest"] = self.feed[0]["assets"][0]["digest"], "sha256:" + "0" * 64
        U.check(get=True)                                 # GitHub answered, the download did not arrive whole
        self.assertEqual(U.STATE["state"], "failed")
        self.feed[0]["assets"][0]["digest"] = digest
        with mock.patch.object(U.threading, "Thread") as asked:
            U.act({"op": "auto"}, accounts._config)
        self.assertTrue(asked.called)
        U.check(get=True)
        self.assertEqual(U.STATE["state"], "ready")

    def test_no_public_release_yet_is_not_a_problem(self):
        self.feed = None
        U.check(get=True)
        self.assertEqual((U.STATE["state"], U.STATE["problem"]), ("none", ""))

    def test_the_channel_and_the_switch_are_remembered(self):
        import accounts
        with mock.patch.object(U, "check"):
            U.act({"op": "set", "value": "beta", "on": False}, accounts._config)
        self.assertEqual(U.prefs(), {"auto": False, "channel": "beta"})
        U.act({"op": "set", "value": "nonsense"}, accounts._config)
        self.assertEqual(U.prefs()["channel"], "beta")

    def test_the_first_start_after_an_update_says_so_once(self):
        import accounts
        core.CONFIG.unlink(missing_ok=True)
        with mock.patch.object(U, "check"):
            U.act({"op": "auto"}, accounts._config)
            self.assertNotIn("fresh", U.page())                      # nothing was updated yet
            with mock.patch.object(U, "VERSION", "99.0.0"):
                U.act({"op": "auto"}, accounts._config)
                self.assertTrue(U.page()["fresh"])
                U.act({"op": "seen"}, accounts._config)
                self.assertNotIn("fresh", U.page())


if __name__ == "__main__":
    unittest.main()
