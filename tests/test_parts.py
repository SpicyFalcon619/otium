"""One story, one tile; films from everywhere; and a film page without any key. Every site is played by a stand-in."""
import unittest
from unittest import mock

import test_pages  # noqa: F401  (its first lines keep all of this away from a real library)

import catalog  # noqa: E402
import core  # noqa: E402
import filmbook  # noqa: E402
import lookup  # noqa: E402
import pages  # noqa: E402
import shelves as S  # noqa: E402
import world as W  # noqa: E402


def card(title, n, medium="anime", **kw):
    return {"key": f"anilist-{n}", "medium": medium, "title": title, "year": 2010 + n % 10, "poster": "https://p", "overview": "x", "score": 8.0, "votes": 90000, "genres": ["Action"], "ids": {"anilist": str(n)}, "tags": [], "because": [], **kw}


def seen(title, n, status="completed"):
    return {"id": f"anilist-{n}", "medium": "anime", "title": title, "status": status, "ids": {"anilist": str(n)}, "genres": [], "sources": [], "extra": {}, "rating": 9, "dates": {}}


class Parts(unittest.TestCase):
    def test_all_parts_of_a_story_have_one_name(self):
        for group in (("Attack on Titan", "Attack on Titan Season 3 Part 2", "Attack on Titan Final Season"), ("Naruto", "Naruto: Shippuden"), ("The Godfather", "The Godfather Part II"), ("Mob Psycho 100", "Mob Psycho 100 II"), ("Left 4 Dead", "Left 4 Dead 2"),
                      ("Harry Potter and the Goblet of Fire", "Harry Potter and the Chamber of Secrets"), ("Dune", "Dune: Part Two"), ("Re:ZERO -Starting Life in Another World-", "Re:ZERO -Starting Life in Another World- Season 2")):
            self.assertEqual(len({W.saga(t) for t in group}), 1, group)
        other = ["1984", "86", "Se7en", "Seven", "Your Name.", "Your lie in April", "Death Note", "Tokyo Ghoul", "Tokyo Revengers", "হাওয়া", "পরাণ", "千と千尋の神隠し"]
        self.assertEqual(len({W.saga(t) for t in other}), len(other))
        self.assertTrue(all(W.saga(t) for t in other))

    def test_the_first_part_stands_for_all_of_them(self):
        got = W.one_each([card("Gintama Season 3", 3), card("Death Note", 5), card("Gintama", 1), card("Gintama Season 2", 2)])
        self.assertEqual([c["title"] for c in got], ["Gintama", "Death Note"])

    def test_the_site_says_what_comes_first(self):
        edge = lambda kind, fmt, n, rel="PREQUEL": {"relationType": rel, "node": {"id": n, "type": kind, "format": fmt}}         # noqa: E731
        def made(fmt, *edges):
            return W.al_card({"id": 9, "type": "ANIME", "format": fmt, "title": {"english": "X"}, "relations": {"edges": list(edges)}})["needs"]
        self.assertEqual(made("TV", edge("ANIME", "TV", 1)), ["1"])
        self.assertEqual(made("TV", edge("ANIME", "MOVIE", 1), edge("ANIME", "OVA", 2), edge("MANGA", "MANGA", 3)), [])          # a film made earlier is no first season
        late = W.al_card({"id": 9, "type": "ANIME", "format": "TV", "title": {"english": "X Season 2"}, "relations": {"edges": [edge("ANIME", "OVA", 2)]}})
        self.assertEqual(late["needs"], ["~"])                                                                                 # follows an extra there: any part of it will do
        self.assertEqual(made("MOVIE", edge("ANIME", "TV", 1, "PARENT")), ["1"])
        self.assertNotIn("needs", W.al_card({"id": 9, "type": "ANIME", "title": {"english": "X"}}))

    def test_a_later_season_is_only_suggested_after_the_one_before(self):
        pool = {c["key"]: c for c in (card("Show Season 2", 2, needs=["1"]), card("Show Season 3", 3, needs=["2"]), card("Other", 5, needs=[]), card("Old Season 2", 7), card("Old Season 3", 8), card("Extra Season 2", 9, needs=["~"]))}
        def shown(*items):
            with mock.patch.object(W, "load_json", side_effect=lambda p, d=None: {"cards": pool} if "anime" in str(p) else {}):
                return sorted(c["title"] for c in W.read({"items": list(items)}, {}))
        self.assertEqual(shown(), ["Other"])
        self.assertEqual(shown(seen("Show", 1)), ["Other", "Show Season 2"])
        self.assertEqual(shown(seen("Show", 1), seen("Show Season 2", 2)), ["Other", "Show Season 3"])
        self.assertEqual(shown(seen("Show", 1, "planned")), ["Other"])
        self.assertEqual(shown(seen("Extra", 11)), ["Extra Season 2", "Other"])
        self.assertEqual(shown(seen("Old", 6)), ["Old Season 2", "Other"])                       # cards from before the site was asked: by their name, one at a time

    def test_the_first_evening_has_no_seasons(self):
        rows = {1: [card("Attack on Titan", 1, needs=[]), card("Attack on Titan Season 2", 2, needs=["1"]), card("Naruto", 3)], 2: [card("Attack on Titan Season 3", 4, needs=["2"]), card("Bleach", 5)]}
        with mock.patch.object(catalog, "browse", side_effect=lambda k, g, s, d, page, key, lang=None: (rows[page], page == 1)):
            got = pages.first({"kind": "anime"})["tiles"]
        self.assertEqual([t["title"] for t in got], ["Attack on Titan", "Naruto", "Bleach"])
        self.assertEqual(got[0]["saga"], W.saga("Attack on Titan"))
        self.assertRaises(ValueError, pages.first, {"kind": "nonsense"})

    def test_what_is_known_where_you_are_is_offered_too(self):
        here = {None: [card(f"World {w}", 10 + i, "movie") for i, w in enumerate("ABCDEFGH")], "bn": [card("Old One", 30, "movie", year=1955), card("New One", 31, "movie", year=2022)]}
        with mock.patch.object(catalog, "spoken", return_value=["bn"]), mock.patch.object(catalog, "browse", side_effect=lambda k, g, s, d, page, key, lang=None: (list(here[lang]), False)):
            got = [t["title"] for t in pages.first({"kind": "movie"})["tiles"]]
        self.assertEqual([got.index("New One"), got.index("Old One")], [3, 8])                    # one from lately first


class Honest(unittest.TestCase):
    def test_a_newcomer_is_not_told_about_ratings_they_never_gave(self):
        cards = [{**card(f"Film {n}", n, "movie"), "s": 1.0} for n in range(12)]
        def note(items):
            with mock.patch.object(catalog, "tops", return_value=[]):
                return next(r for r in S.build("movie", {"items": items, "meta": {}}, cards, {}, {})["rows"] if r["title"] == "Picked for you").get("note") or ""
        self.assertEqual(note([]), "")
        self.assertEqual(note([{**seen(f"Mine {n}", 100 + n), "medium": "movie"} for n in range(3)]), "from what you rate highly")


class Everywhere(unittest.TestCase):
    def test_names_keep_their_own_letters(self):
        for name in ("হাওয়া", "दंगल", "기생충", "千と千尋の神隠し", "Матрица"):
            self.assertTrue(core.norm_title(name), name)
        self.assertNotEqual(core.norm_title("হাওয়া"), core.norm_title("পরাণ"))
        self.assertEqual([core.norm_title(x) for x in ("Amélie", "The Matrix™", "残響散歌 Zankyosanka", "1917", "½")], ["amelie", "matrix", "zankyosanka", "1917", "1 2"])

    def test_languages_of_where_you_are_come_first(self):
        with mock.patch.object(catalog.time, "tzname", ("Bangladesh Standard Time", "x")), mock.patch.object(lookup, "home_region", return_value=("US", "the United States")):
            self.assertEqual(catalog.tongues()[0], ("bn", "Bengali"))
            self.assertEqual(len(catalog.tongues()), len(catalog.TONGUES))
        with mock.patch.object(catalog.time, "tzname", ("Pacific Standard Time", "x")), mock.patch.object(lookup, "home_region", return_value=("US", "the United States")):
            self.assertEqual(catalog.spoken(), [])
        self.assertTrue(all(l in catalog.TONGUES for ls in catalog.SPOKEN.values() for l in ls))
        self.assertTrue(all(l in catalog.TONGUES for l in (*S.LANGS, *catalog.FEW)))

    def test_a_language_without_a_key_works_when_the_charts_are_away(self):
        catalog.PAGES.clear()
        films = [card("Hawa", 1, "movie", lang="bn", ids={"imdb": "tt1"})]
        with mock.patch.object(catalog, "simkl_chart", side_effect=RuntimeError("away")), mock.patch.object(catalog, "spoken_in", return_value=films):
            self.assertEqual([c["title"] for c in catalog.browse("movie", lang="bn")[0]], ["Hawa"])
            self.assertRaises(RuntimeError, catalog.browse, "movie")
        with mock.patch.object(catalog, "simkl_chart", return_value=[card("Hawa", 2, "movie", lang="bn", ids={"imdb": "tt1"}), card("Heat", 3, "movie", lang="en")]), mock.patch.object(catalog, "spoken_in", return_value=films):
            catalog.PAGES.clear()
            self.assertEqual([c["key"] for c in catalog.browse("movie", lang="bn")[0]], ["anilist-2"])         # once, not from both
        catalog.PAGES.clear()

    def test_the_list_offers_languages_and_says_which(self):
        with mock.patch.object(catalog, "browse", return_value=([], False)) as asked:
            got = pages.listing({"kind": "movie", "src": "all", "lang": "bn"}, [])
            self.assertEqual(asked.call_args[0][-1], "bn")
            self.assertEqual(got["title"], "Films in Bengali")
            self.assertIn("lang", [g["key"] for g in got["groups"]])
            self.assertNotIn("lang", [g["key"] for g in pages.listing({"kind": "game", "src": "all", "lang": "bn"}, [])["groups"]])
            self.assertEqual(pages.listing({"kind": "movie", "src": "all", "lang": "../x"}, [])["title"], "All movies")

    def test_a_source_that_is_away_leaves_the_others(self):
        catalog.ASKED.clear()
        show = card("Taqdeer", 4, "tv", key="maze-tv-4", ids={"tvmaze": "4"})
        none = mock.Mock(return_value=[])
        with mock.patch.object(catalog, "simkl_chart", side_effect=RuntimeError("away")), mock.patch.object(catalog, "maze_search", return_value=[show]), mock.patch("connectors.simkl_token", return_value=None), \
                mock.patch.object(catalog, "wiki_search", none), mock.patch.object(W, "_get", side_effect=RuntimeError("away")):
            got = catalog.search("Taqdeer", None, W.Have({"items": []}), "tv")
        self.assertEqual([c["title"] for c in got["items"]], ["Taqdeer"])
        catalog.ASKED.clear()


def fact(value, **sides):
    return {"rank": "normal", "mainsnak": {"datavalue": {"value": value}}, "qualifiers": {p: [{"datavalue": {"value": v}}] for p, v in sides.items()}}


class FilmPage(unittest.TestCase):
    CLAIMS = {"P57": [fact({"id": "Q1"})], "P58": [fact({"id": "Q1"})], "P161": [fact({"id": "Q2"}, P453={"id": "Q3"}), fact({"id": "Q4"}, P4633="Himself")], "P725": [fact({"id": "Q5"})], "P2047": [fact({"amount": "+111", "unit": "x"})], "P577": [fact({"time": "+2007-06-28T00:00:00Z"})],
              "P2130": [fact({"amount": "+150000000", "unit": "http://www.wikidata.org/entity/Q4917"})], "P2142": [fact({"amount": "+9000000", "unit": "http://www.wikidata.org/entity/Q4916"})], "P345": [fact("tt0382932")],
              "P444": [fact("96%", P447={"id": "Q105584"}), fact("8.7/10", P447={"id": "Q105584"}), fact("96/100", P447={"id": "Q150248"})], "P364": [fact({"id": "Q6"})]}
    NAMES = {"Q1": ("Brad Bird", "Brad Bird"), "Q2": ("Patton Oswalt", "Patton Oswalt"), "Q3": ("Remy", None), "Q4": ("Somebody", None), "Q5": ("A Voice", "A Voice"), "Q6": ("English", "English")}
    ARTICLE = {"pageid": 7, "title": "Ratatouille (film)", "description": "2007 animated film by Brad Bird", "extract": "Ratatouille ( RAT-ə-TOO-ee) is a 2007 American animated comedy film.\nIt has a rat.", "thumbnail": {"source": "https://upload.wikimedia.org/p.png"}, "pageprops": {"wikibase_item": "Q9"}}

    def page(self, **away):
        with mock.patch.object(filmbook, "article", return_value=self.ARTICLE), mock.patch.object(filmbook, "claims", **(away or {"return_value": self.CLAIMS})), mock.patch.object(filmbook, "names", return_value=self.NAMES), \
                mock.patch.object(filmbook, "_faces", return_value={"Patton Oswalt": "https://upload.wikimedia.org/o.jpg"}):
            return filmbook.page(7)

    def test_who_made_it_who_is_in_it_and_what_it_cost(self):
        d = self.page()
        facts = dict(d["facts"])
        self.assertEqual((d["card"]["title"], d["card"]["key"], d["card"]["ids"]["imdb"], d["part"]), ("Ratatouille", "wiki-7", "tt0382932", False))
        self.assertEqual((facts["Directed by"], facts["Length"], facts["Released"], facts["Cost"], facts["Language"]), ("Brad Bird", "1 h 51 min", "28 June 2007", "$150 million", "English"))
        self.assertTrue(d["card"]["overview"].startswith("Ratatouille is a 2007"))
        self.assertIsNone(facts["Earned"])                                    # not in dollars: no sum is better than a wrong one
        self.assertEqual([(c["name"], c["as"]) for c in d["cast"]], [("Patton Oswalt", "Remy"), ("Somebody", "Himself"), ("A Voice", None)])
        self.assertTrue(d["cast"][0]["img"])
        self.assertEqual([(m["name"], m["as"]) for m in d["makers"]], [("Brad Bird", "Directed and wrote it")])
        self.assertEqual([(s["label"], s["value"]) for s in d["scores"]], [("Rotten Tomatoes", "96%"), ("Metacritic", "96")])

    def test_without_the_facts_the_page_still_opens_and_is_read_again_soon(self):
        d = self.page(side_effect=RuntimeError("HTTP 429"))
        self.assertTrue(d["part"])
        self.assertEqual((d["card"]["title"], d["cast"]), ("Ratatouille", []))

    def test_only_a_real_number_is_looked_for(self):
        with mock.patch.object(filmbook, "_ask", side_effect=AssertionError("asked")):
            self.assertIsNone(filmbook.by_number({"imdb": "tt1 OR x", "tmdb": ""}, "movie"))


if __name__ == "__main__":
    unittest.main()
