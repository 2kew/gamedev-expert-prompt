import json
from pathlib import Path
import tempfile
import unittest

import evaluate
import gamedev
import vocabulary


def entry(name, meaning, action="", check="", observation=""):
    return dict(id=name, term=name, aliases=[], phrases=[], examples=[],
                definition=meaning, implementation=action, tradeoff=check,
                evidence_words=vocabulary._evidence_words({"examples": [dict(game="Example", observation=observation)]}))


class GlossaryRankingTests(unittest.TestCase):
    def test_loose_cues_need_corroboration_and_have_no_positional_bonus(self):
        row = dict(term="Clip", topic="Camera", definition="Truncate at a plane.",
                   request="Keep geometry inside the view.")
        matches = []
        for cues in ("slice surface distant", "surface distant slice"):
            rows = vocabulary._GlossaryRows([row], {"Clip": cues})
            index = vocabulary.GlossaryIndex(rows, [])
            for ranker in (index.ranking, evaluate.blind_index(index)):
                self.assertFalse(ranker.search("surface"))
                score, result = ranker.search("distant surface")[0]
                self.assertEqual(result["term"], "Clip")
                matches.append(score)
        self.assertEqual(len(set(matches)), 1)

    def test_malformed_or_duplicated_cues_are_rejected(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            path = folder / "cues.json"
            self.assertEqual(vocabulary._search_cues(folder), {})
            words = "one two three four five six seven eight nine"
            valid = {"Nine": words}
            path.write_text(json.dumps(valid), encoding="utf8")
            self.assertEqual(vocabulary._search_cues(folder), valid)
            for bad in ({"Nine": words + " nine"}, {"Nine": words + "!"}, {"Nine": []}, {"Nine": "one"}):
                path.write_text(json.dumps(bad), encoding="utf8")
                with self.assertRaises(gamedev.DataError):
                    vocabulary._search_cues(folder)

    def test_paraphrase_uses_actions_and_checks_across_fields(self):
        target = entry("Courier relay", "Transfer parcels between riders.",
                       "Dispatch a rider at dusk.", "Watch for damaged packages.")
        other = entry("Package display", "Inspect packages beside the depot.")
        query = "How can I dispatch riders carrying damaged packages?"
        for rows in ([target, other], [other, target]):
            ranking = vocabulary.GlossaryRanking(rows, {})
            self.assertIs(ranking.search(query, 1)[0][1], target)

    def test_multiword_game_mention_uses_actual_query_span(self):
        row = dict(term="Color drift", topic="Art", request="Tone", definition="Green paint",
                   examples=[dict(game="Copper Quarry", observation="Darkness falls.")])
        index = vocabulary.GlossaryIndex([row], [])
        for query in ("How in Copper Quarry?", "How in CopperQuarry?"):
            self.assertEqual(index.search(query)["results"], [row])
            self.assertFalse(evaluate.blind_index(index).search(query))

    def test_proximity_breaks_an_otherwise_equal_match(self):
        far = entry("Arch", "Copper fixtures border the stone gates.")
        near = entry("Vault", "Stone fixtures border the copper gates.")
        ranking = vocabulary.GlossaryRanking([far, near], {})
        self.assertIs(ranking.search("opening a copper gate")[0][1], near)

    def test_inflections_and_derived_words(self):
        target = entry("Workshop", "Latch the cases before shipment.")
        ranking = vocabulary.GlossaryRanking([target], {})
        for query in ("latches", "shipping", "latched cases"):
            with self.subTest(query=query):
                self.assertIs(ranking.search(query)[0][1], target)

    def test_weak_words_and_isolated_observation_do_not_establish_relevance(self):
        target = entry("Lookout", "Scan once more after sunset.",
                       observation="Frost coats the telescope lens.")
        ranking = vocabulary.GlossaryRanking([target], {})
        self.assertFalse(ranking.search("once more after"))
        self.assertFalse(ranking.search("frost after"))
        self.assertIs(ranking.search("frost on the telescope")[0][1], target)

    def test_inflected_observation_uses_the_same_stems_as_queries(self):
        target = entry("Bridge", "Block the path.", observation="Latches secure the hatches.")
        ranking = vocabulary.GlossaryRanking([target], {})
        self.assertIs(ranking.search("latch hatch")[0][1], target)

    def test_ordinary_partial_phrases_are_not_blind_inputs(self):
        row = dict(term="Compass", topic="Navigation", request="Orient the pointer northward",
                   definition="Determine direction.", note=dict(phrases=["Align the needle precisely"]))
        index = vocabulary.GlossaryIndex([row], [])
        blind = evaluate.blind_index(index)
        for query in ("orient pointer", "align needle"):
            with self.subTest(query=query):
                self.assertEqual(index.search(query)["results"], [row])
                self.assertFalse(blind.search(query))

    def test_blind_and_runtime_agree_on_best_match_despite_competing_phrase(self):
        rows = [dict(term="Dye bath", topic="Textiles", request="Soak my yarn",
                     definition="A copper vat colors wool.", implementation="Stir the vat.",
                     check="Inspect the yarn.", examples=[dict(game="Loom", observation="Wool sinks.")]),
                dict(term="Kiln", topic="Pottery", request="Stir a copper vat slowly",
                     definition="Fires a clay vase.", implementation="Apply heat.", check="Cool it.")]
        index = vocabulary.GlossaryIndex(rows, [])
        blind = evaluate.blind_index(index)
        query = "Can I stir a copper vat?"
        def scores(ranking):
            return [(score, record["id"]) for score, record in ranking.search(query)]

        self.assertEqual(scores(index.ranking)[0][1], "Dye bath")
        self.assertFalse(blind.search("slowly"))
        self.assertEqual(scores(index.ranking)[-1][1], "Kiln")
        self.assertEqual(scores(blind)[0][1], "Dye bath")
        self.assertEqual(index.search("Stir a copper vat slowly", 1)["results"], [rows[1]])
        self.assertEqual(index.search("Loom", 1)["results"], [rows[0]])
        self.assertEqual(index.search("dyebath", 1)["results"], [rows[0]])


if __name__ == "__main__":
    unittest.main()
