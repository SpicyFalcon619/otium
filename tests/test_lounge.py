"""The Lounge's genres, what its games ask about, what artists play, and the page of a game that Steam does not sell. Nothing here goes online."""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path[:0] = [str(Path(__file__).resolve().parent)]

from test_fun import PIC, SAFE, WORDS, Fun, card, item  # noqa: E402

import core  # noqa: E402
import facts  # noqa: E402
import fun as F  # noqa: E402
import gamebook as G  # noqa: E402
import images  # noqa: E402
import tunes as T  # noqa: E402
import world as W  # noqa: E402

HITS = F.catalog.hits                     # the real one: the games below get a stand-in


class Genres(Fun):
    def test_every_genre_says_how_many_it_leaves_and_leaves_them(self):
        lib = [item("movie", n, "planned", genres=["Drama", "Crime"] if n < 3 else ["Comedy"]) for n in range(8)]
        got = self.spin(lib)
        self.assertEqual([g["label"] for g in got["genres"]], ["Comedy (5)", "Crime (3)", "Drama (3)"])
        for _ in range(20):
            one = self.spin(lib, genre="Crime")
            self.assertEqual(one["count"], 3)
            self.assertIn(one["pick"]["id"], {"movie0", "movie1", "movie2"})
            self.assertEqual(one["genres"], got["genres"], "the other genres can still be chosen")

    def test_a_genre_that_is_not_there_says_so_and_offers_the_others(self):
        got = self.spin([item("movie", 1, "planned")], genre="Western")
        self.assertEqual(got["tiles"], [])
        self.assertIn("Western", got["empty"])
        self.assertEqual([g["value"] for g in got["genres"]], ["Drama"])

    def test_songs_have_the_genres_of_their_artist(self):
        lib = [item("music", n, "saved", creator="Aurora, Someone" if n % 2 else "Metallica", genres=[]) for n in range(6)]
        with mock.patch.object(T, "shelves", lambda: {"metallica": ["Metal", "Rock"], "aurora": ["Pop"]}):
            got = self.spin(lib, kind="music", genre="Metal", **{"from": "again"})
        self.assertEqual(got["count"], 3)
        self.assertEqual({g["value"] for g in got["genres"]}, {"Metal", "Rock", "Pop"})


class Whose(Fun):
    """What the games ask about: titles you know, ones you do not, or any."""
    def setUp(self):
        super().setUp()
        self.lib = {"items": [item("movie", n) for n in range(12)] + [item("movie", 20, "planned")]}
        self.cards = [card("movie", n, title=f"{WORDS[n]} {WORDS[n + 1]}", votes=n * 100, bd=PIC.format(f"x{n}")) for n in range(24)] + [card("movie", 90, title="Amber movie", votes=9e6)]
        p = mock.patch.object(F.catalog, "tops", lambda k: [("top", "Top", self.cards)] if k == "movie" else [])
        p.start()
        self.quiet.append(p)

    def asked(self, whose):
        return {x["title"] for x in F._asked(("movie",), self.lib, whose)}

    def test_new_ones_are_never_ones_you_know(self):
        new, known = self.asked("new"), {i["title"] for i in self.lib["items"][:12]}
        self.assertFalse(new & known)
        self.assertIn(self.lib["items"][12]["title"], new, "what is planned has not been seen yet")
        self.assertIn("Amber Birch", new)

    def test_a_small_library_is_filled_up_with_what_everybody_has_heard_of(self):
        self.lib = {"items": self.lib["items"][:2]}
        self.cards = [card("movie", n, title=f"Nobody {n}", votes=n) for n in range(200)] + [card("movie", 500 + n, title=f"Famous {n}", votes=10 ** 6 + n) for n in range(F.FAMOUS)]
        got = self.asked("known")
        self.assertEqual(sum(t.startswith("Famous") for t in got), F.FAMOUS)
        self.assertFalse([t for t in got if t.startswith("Nobody")])

    def test_any_is_both(self):
        self.assertEqual(self.asked("all"), self.asked("new") | {i["title"] for i in self.lib["items"][:12]})

    def test_an_unknown_wish_means_the_ones_you_know(self):
        self.assertEqual(F._whose({"whose": "x"}), "known")
        self.assertEqual(F._whose({"whose": "new"}), "new")

    def test_a_new_question_can_be_put_on_the_plan(self):
        got = F.quiz({"kind": "movie", "whose": "new"}, {"items": self.lib["items"][:12]}, ["movie"], None)
        self.assertEqual(len(got["rounds"]), 10)
        for r in got["rounds"]:
            self.assertTrue(r["tile"]["key"])
            self.assertIsNone(r["tile"].get("id"))
            self.assertEqual(r["answers"][r["right"]]["title"], r["tile"]["title"])

    def test_the_best_known_come_first(self):
        got = F._famous("movie")
        self.assertEqual(got[0]["title"], "Amber movie")
        self.assertEqual([c["votes"] for c in got], sorted((c["votes"] for c in got), reverse=True))

    def test_another_take_of_a_song_is_not_asked(self):
        songs = [card("music", n, title=f"Song {n}") for n in range(50)] + [card("music", 60, title="Song (Karaoke Version)"), card("music", 61, title="Song - Slowed + Reverb")]
        with mock.patch.object(F.catalog, "hits", lambda: songs):
            self.assertEqual(len(F._famous("music")), 50)

    def test_hits_are_well_known_and_not_all_by_one(self):
        rows = [{"id": n, "rank": 900000, "by": "One"} for n in range(9)] + [{"id": 100 + n, "rank": 900000, "by": f"Other {n}"} for n in range(5)] + [{"id": 200, "rank": 1000, "by": "Nobody"}]
        ask = lambda path: {"data": [{"id": 1, "nb_tracks": 80}, {"id": 2, "nb_tracks": 3}]} if path.startswith("search") else {"data": rows}  # noqa: E731
        with mock.patch.object(F.catalog, "_kept", lambda name, hours, read: read()), mock.patch.object(W, "dz", ask), mock.patch.object(W, "dz_card", lambda t, fans=0: {"key": f"deezer-{t['id']}", "creator": t["by"]}):
            got = HITS()
        self.assertEqual(sum(1 for c in got if c["creator"] == "One"), 3)
        self.assertEqual(len(got), 8)


@unittest.skipUnless(SAFE, "refuses to run on anything but a temporary folder")
class Artists(unittest.TestCase):
    def setUp(self):
        T.FILE.unlink(missing_ok=True)

    tearDown = setUp

    def shelf(self, *genres, name="Aurora"):
        def ask(path):
            return {"data": [{"id": 1, "name": "Aurora Someone"}, {"id": 2, "name": name}]} if path.startswith("search") else {"data": [{"genre_id": g} for g in genres]} if "/2/" in path else {}
        return mock.patch.object(W, "dz", ask)

    def test_the_shelves_most_albums_stand_on(self):
        with self.shelf(132, 132, 132, 85, 85, 153):
            self.assertEqual(T._deezer("Aurora"), ["Pop", "Alternative"])

    def test_a_stray_album_does_not_move_an_artist_to_another_continent(self):
        with self.shelf(*[132] * 12, 2, 2):
            self.assertEqual(T._deezer("Aurora"), ["Pop"])
        with self.shelf(*[173] * 12, 81, 81):
            self.assertEqual(T._deezer("Aurora"), ["Soundtracks", "Indian"])

    def test_somebody_with_nearly_that_name_is_not_taken(self):
        with self.shelf(132, name="Aurora Borealis"):
            self.assertIsNone(T._deezer("Aurora"))

    def test_the_first_name_on_a_song_counts(self):
        self.assertEqual([T.first(x) for x in ("Aurora, Pomme", "Sia feat. Kendrick", "Simon & Garfunkel", None)], ["Aurora", "Sia", "Simon", ""])

    def test_who_was_asked_is_not_asked_again_and_a_failure_is_no_answer(self):
        lib = {"items": [item("music", 1, "saved", creator="A"), item("music", 2, "saved", creator="A"), item("music", 3, "saved", creator="B"), item("music", 4, "saved", creator="C")]}

        def ask(name):
            if name == "B":
                raise RuntimeError("away")
            return ["Pop"] if name == "A" else None
        with mock.patch.object(T, "_deezer", ask), mock.patch.object(T, "_apple", lambda n: ["Rock"]):
            self.assertEqual(T.waiting(lib)[0], "A", "the one with the most songs first")
            self.assertEqual(T.fill(lib, lambda *a: None), 2)
        self.assertEqual(T.shelves(), {"a": ["Pop"], "c": ["Rock"]})
        self.assertEqual(T.waiting(lib), ["B"])


def says(v, **q):
    kind = lambda x: {"datavalue": {"value": {"id": x} if str(x).startswith("Q") else {"time": x} if str(x).startswith("+") else x}}  # noqa: E731
    return {"rank": "normal", "mainsnak": kind(v), "qualifiers": {k: [kind(x)] for k, x in q.items()}}


class Games(unittest.TestCase):
    """A game that Steam does not sell gets as full a page as the others."""
    CLAIMS = {"P178": [says("Q1")], "P577": [says("+2026-11-19T00:00:00Z")], "P400": [says("Q2")], "P444": [says("97/100", P447="Q150248", P7887="120"), says("9/10", P447="Q150248")], "P674": [says("Q3"), says("Q4", P175="Q5")],
              "P1651": [says("QdBZY2fkU-0", P1476="Trailer 1"), says("not a video")], "P2664": [says("+32500000")]}
    NAMES = {"Q1": ("Rockstar Games", None), "Q2": ("PlayStation 5", None), "Q3": ("Somebody", None), "Q4": ("Lucia", None), "Q5": ("An Actor", None)}

    def test_facts(self):
        rows, day = G.facts(self.CLAIMS, self.NAMES)
        self.assertEqual(day, "2026-11-19")
        rows = dict(rows)
        self.assertEqual((rows["Made by"], rows["Released"], rows["Plays on"], rows["Sold"]), ("Rockstar Games", "19 November 2026", "PS5", "32.5 million copies"))

    def test_scores_out_of_a_hundred_only(self):
        self.assertEqual([(s["label"], s["value"], s["sub"]) for s in G.scores(self.CLAIMS)], [("Metacritic", "97", "120 critics")])

    def test_characters_with_an_actor_come_first(self):
        self.assertEqual(G._faces(self.CLAIMS, self.NAMES), [{"name": "Lucia", "as": "An Actor"}, {"name": "Somebody", "as": ""}])

    def test_only_real_videos(self):
        self.assertEqual([(v["title"], v["sub"], v["tube"]) for v in G.tubes(self.CLAIMS)], [("Trailer 1", "Trailer", "QdBZY2fkU-0")])

    def test_how_it_plays_without_how_it_ends(self):
        lead, plays = G.parts("What it is.\n\n== Gameplay ==\nYou drive.\n=== Plot missions ===\nHe dies.\n=== Cars ===\nMany.\n== Plot ==\nHe dies.\n")
        self.assertEqual(lead, "What it is.")
        self.assertEqual(plays, "You drive.\n\nMany.")

    def test_the_shop_only_finds_the_very_name(self):
        rows = {"Results": [{"Products": [{"Type": "Game", "Title": "Halo Infinite Cosmetics", "ProductId": "A"}, {"Type": "Game", "Title": "Halo: Infinite", "ProductId": "B"}]}]}
        with mock.patch.object(W, "_get", lambda *a, **k: rows):
            self.assertEqual(G.xbox_find("Halo Infinite"), "B")
            self.assertIsNone(G.xbox_find("Halo"))

    def test_pictures_come_from_the_shop_only(self):
        self.assertIsNone(G._pic("//elsewhere.example/x", 10, 10))
        at = G._pic("//store-images.s-microsoft.com/image/x", 480, 270)
        self.assertTrue(at.startswith("https://store-images.s-microsoft.com/image/x?"))
        self.assertIn("store-images.s-microsoft.com", images.HOSTS)

    def test_a_catalogue_being_away_leaves_the_rest_and_is_asked_again(self):
        art = {"pageid": 5, "title": "Grand Theft Auto VI", "extract": "A game.\n== Gameplay ==\nYou drive.", "description": "2026 video game", "pageprops": {"wikibase_item": "Q9"}}
        c = {"key": "wiki-5", "medium": "game", "title": "Grand Theft Auto VI", "year": 2026, "genres": ["Action"], "creator": "Rockstar", "poster": None, "ids": {"wikidata": "Q9"}, "overview": ""}

        def gone(*a, **k):
            raise RuntimeError("429")
        with mock.patch.object(G, "article", lambda p: art), mock.patch.object(G.catalog, "wiki_card", lambda p: dict(c)), mock.patch.object(G, "claims", gone), mock.patch.object(G, "_photos", gone), \
                mock.patch.object(G, "xbox_find", lambda n: "X"), mock.patch.object(G, "xbox", lambda p: {"shots": [{"s": "a", "l": "b"}], "bd": "wide", "videos": []}):
            got = G.page("5")
        self.assertTrue(got["part"])
        self.assertEqual((got["card"]["bd"], len(got["shots"]), got["story"], got["story_title"]), ("wide", 1, "You drive.", "How it plays"))

    @unittest.skipUnless(SAFE, "refuses to run on anything but a temporary folder")
    def test_a_page_with_a_gap_is_read_again_and_loses_nothing(self):
        import lookup as L
        path = L.DETAILS / "wiki-5.json"
        self.addCleanup(lambda: path.unlink(missing_ok=True))
        page = lambda **k: {"card": {"title": "A"}, "facts": [], "videos": [], "cast": [], **k}  # noqa: E731
        with mock.patch.object(L, "_wiki", lambda n: page(part=True, videos=[{"title": "T"}])):
            L.title("wiki-5", None)
        with mock.patch.object(L, "_wiki", lambda n: self.fail("asked again at once")):
            L.title("wiki-5", None)
        core.save_json(path, {**core.load_json(path, {}), "at": 1})
        with mock.patch.object(L, "_wiki", lambda n: page(part=True, cast=[{"name": "C"}])):
            got = L.title("wiki-5", None)
        self.assertEqual((len(got["videos"]), len(got["cast"]), got["part"]), (1, 1, True))
        core.save_json(path, {**got, "at": 1})
        with mock.patch.object(L, "_wiki", lambda n: page(part=False, cast=[{"name": "C"}])):
            self.assertFalse(L.title("wiki-5", None)["part"])

    def test_library_games_get_the_wide_picture_too(self):
        def pic(name):
            if name == "Away":
                raise RuntimeError("away")
            return {"bd": "wide"} if name == "Yes" else {}
        with mock.patch.object(G, "picture", pic):
            self.assertEqual(facts._scenes([{"id": n, "title": n} for n in ("Yes", "No", "Away")]), {"Yes": "wide"})


class Asking(unittest.TestCase):
    def ask(self, *after):
        import email.message
        import io
        import urllib.error

        import connectors as C
        waits, left = [], list(after)

        def answer(req, timeout=0):
            if left:
                h = email.message.Message()
                if (n := left.pop(0)) is not None:
                    h["Retry-After"] = n
                raise urllib.error.HTTPError(req.full_url, 429, "slow down", h, io.BytesIO())
            r = mock.MagicMock()
            r.__enter__.return_value = mock.Mock(headers={}, read=lambda: b"yes")
            return r
        with mock.patch("urllib.request.urlopen", answer), mock.patch.object(C.time, "sleep", waits.append):
            try:
                return C.http("https://example.org/"), waits
            except RuntimeError as e:
                return str(e), waits

    def test_a_site_that_says_how_long_to_wait_is_given_that_long(self):
        self.assertEqual(self.ask("13"), ("yes", [14]))
        self.assertEqual(self.ask(None), ("yes", [3]))

    def test_nobody_waits_for_minutes(self):
        self.assertEqual(self.ask("600"), ("HTTP 429 from example.org", []))


class Texts(unittest.TestCase):
    def test_a_short_text_ends_with_a_sentence(self):
        self.assertEqual(W._short("One is here. Two is here. Three goes on for a long while yet", 40), "One is here. Two is here.")
        self.assertEqual(W._short("Short.", 40), "Short.")

    def test_a_long_sentence_is_cut_between_words(self):
        got = W._short("word " * 40, 50)
        self.assertTrue(got.endswith("word…"))
        self.assertLessEqual(len(got), 50)

    def test_a_name_is_no_end(self):
        self.assertEqual(W._short("He met Dr. Strange and J. Doe in the city. Then more happened there", 60), "He met Dr. Strange and J. Doe in the city.")


del Fun                 # the base class of the other file is no test of this one

if __name__ == "__main__":
    unittest.main()
