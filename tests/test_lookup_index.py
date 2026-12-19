"""Regression tests for repeated searches and bulk proposal checks."""

import unittest
from unittest.mock import patch

import gamedev
import proposals
from test_gamedev import make_game, make_term, movement_terms


class LookupIndexTests(unittest.TestCase):
    def setUp(self):
        self.terms = movement_terms()[:2] + [
            make_term("freeze", "Freeze", ["pause on impact"], "A short wait.",
                      examples=["dead-cells"])
        ]
        self.games = {
            "celeste": make_game("Celeste"),
            "dead-cells": make_game("Dead Cells", aliases=["Dead Cells 2"]),
        }

    def test_rankings_and_decisions_match_original_search(self):
        index = gamedev.LookupIndex(self.terms, self.games)
        # Scores and ordering from the original full-catalog scan. In particular
        # the game words credited on one query must disappear on the next.
        cases = [
            ("jump", "choices", [(18.85, "jump-buffering"), (13.23, "coyote-time")]),
            ("late jump Celeste", "choices", [(42.06, "coyote-time"), (27.75, "jump-buffering")]),
            ("like Celeste", "game", [(11.24, "coyote-time"), (11.24, "jump-buffering")]),
            ("Dead Cells", "game", [(100.0, "freeze")]),
            ("dead cells 2 on impact", "match", [(66.29, "freeze")]),
            ("Dead", "none", []),
            ("ledgeforgiveness", "exact", [(50.0, "coyote-time")]),
            ("early jump press is remembered", "match", [(81.83, "jump-buffering")]),
            ("coyote time or jump buffering", "choices",
             [(84.08, "coyote-time"), (65.12, "jump-buffering")]),
            ("after", "none", []),
            ("jump", "choices", [(18.85, "jump-buffering"), (13.23, "coyote-time")]),
        ]
        for query, status, expected in cases:
            with self.subTest(query=query):
                ranked = index.search(query)
                self.assertEqual([(score, t["id"]) for score, t in ranked], expected)
                self.assertEqual(index.search(query, 1), ranked[:1])
                self.assertEqual(ranked, gamedev.search(query, self.terms, self.games))
                found = index.resolve(query)
                self.assertEqual(found["status"], status)
                self.assertEqual(found, gamedev.resolve(query, self.terms, self.games))

    def test_equivalent_phrases_count_each_owner_once(self):
        self.terms[0]["phrases"] += ["pause when I land", "pause on landing"]
        first = gamedev.LookupIndex(self.terms, self.games)
        self.assertIs(first.resolve("pause on landing")["term"], self.terms[0])
        self.terms[1]["phrases"].append("pause on landing")
        shared = gamedev.LookupIndex(self.terms, self.games)
        found = shared.resolve("pause when I land")
        self.assertEqual(found["status"], "choices")
        self.assertEqual({t["id"] for t in found["suggestions"]},
                         {"coyote-time", "jump-buffering"})

    def test_bulk_addition_keeps_old_and_new_lookup_checks(self):
        terms, games = gamedev.load(gamedev.DATA_DIR)
        extra = [
            make_term(f"boost-{i}", f"Boost {i}", [f"dash into zone {i}"], "Move more quickly.",
                      aliases=[f"burst{i}"], implementation="Increase speed.",
                      tradeoff="Check collisions.")
            for i in range(320)
        ]
        old, new = (terms, games), (terms + extra, games)
        with patch.object(gamedev, "LookupIndex", wraps=gamedev.LookupIndex) as build:
            self.assertEqual(proposals._check_lookups(old, new), [])
            self.assertLessEqual(build.call_count, 2)  # At most once per catalog.

        # A new alias stealing an old phrase must fail even near the end of the batch.
        # A term alias equal to a title wins resolution but loses top search rank.
        phrase = self.terms[0]["phrases"][0]
        old = self.terms, self.games
        new = self.terms + extra, self.games
        extra[-1]["aliases"] += [phrase, "Celeste"]
        problems = proposals._check_lookups(old, new)
        self.assertIn(f"lookup: {phrase!r} would no longer find term coyote-time", problems)
        self.assertIn("lookup: 'Celeste' would no longer find game celeste", problems)
        self.assertIn("lookup: 'Celeste' does not lead to term boost-319", problems)


if __name__ == "__main__":
    unittest.main()
