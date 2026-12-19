"""Cross-domain handoffs through the same offline functions used by CLI and MCP."""
import json
from pathlib import Path
import unittest

import answer
import compose
import evaluate
import gamedev
import kit
import profiles
import systems
import vocabulary


class CompoundRequests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        terms, games = gamedev.load(gamedev.DATA_DIR)
        graph = gamedev.load_graph(gamedev.DATA_DIR, terms)
        cls.catalog = terms, games, graph
        cls.index = gamedev.LookupIndex(terms, games)
        cls.glossary = vocabulary.GlossaryIndex(vocabulary.load(), terms)
        cls.designer = systems.SystemDesigner(cls.glossary.rows, terms, graph, games)
        cls.profiles = profiles.load()

    def respond(self, query, profiles_enabled=True):
        result = answer.answer(query, "bevy", catalog=self.catalog, index=self.index, glossary=self.glossary,
                               profile_rows=self.profiles if profiles_enabled else [])
        self.assertEqual(result["query"], query)
        return json.loads(json.dumps(result))

    def test_contracts(self):
        root = Path(__file__).resolve().parents[1] / "research"
        original = json.loads((root / "design-queries.json").read_text(encoding="utf8"))
        additional = json.loads((root / "compound-queries.json").read_text(encoding="utf8"))
        self.assertEqual(len(original), 26)
        self.assertGreaterEqual(len(additional), 25)
        report = evaluate.contracts(self.designer, original + additional)
        self.assertEqual(report["failures"], [])

    def test_separate_instructions_and_coordinated_vetoes(self):
        for query in (
            "Do not add jump buffering or use coyote time. Add camera damping; then hitstop.",
            "Never enable jump buffering and use coyote time; use camera damping plus hitstop.",
            "No coyote time, jump buffering. First add camera damping, then hitstop.",
            "Add camera damping without jump buffering or coyote time, then add hitstop.",
            "Add camera damping\nExclude coyote time and jump buffering\nInclude hitstop.",
        ):
            with self.subTest(query=query):
                result = compose.compose(query, catalog=self.catalog, index=self.index)
                self.assertEqual(result["status"], "proposal", result["questions"])
                self.assertCountEqual(result["selected"], ["camera-damping", "hitstop"])
                self.assertCountEqual(result["excluded"], ["jump-buffering", "coyote-time"])
                self.assertFalse(set(result["excluded"]) & {p["id"] for p in result["components"]})

    def test_rule_mapping_and_dependencies(self):
        for query, expected, denied in (
            ("Quests grant XP and unlock skills; save progress.",
             {"quest-prerequisite", "experience-points", "skill-tree"}, {"loot-table"}),
            ("Use inventory and weapon durability without equipment repair or crafting.",
             {"inventory-management", "item-durability"}, {"equipment-repair", "crafting-queue"}),
            ("Rain waters crops, then harvests fill inventory and market prices react.",
             {"soil-moisture", "crop-growth", "harvest-yield", "inventory-management", "supply-and-demand"},
             {"rain-washout"}),
            ("Clear enemy waves, then grant loot into my deck.",
             {"wave-spawning", "loot-table", "reshuffle"}, {"inventory-management"}),
            ("Use directional audio and captions with colorblind icons. Avoid adaptive music.",
             {"audio-occlusion", "caption-direction", "caption-priority"}, {"adaptive-music"}),
            ("Store food in inventory. Food spoils over time and crafting consumes ingredients.",
             {"inventory-reservation", "food-spoilage", "crafting-queue"}, {"lure-selection"}),
        ):
            with self.subTest(query=query):
                result = self.respond(query)
                self.assertEqual(result["status"], "proposal")
                self.assertTrue(result["architecture"]["phases"])
                self.assertFalse(result["choices"])
                self.assertFalse(result["candidates"])
                ids = [row["id"] for row in result["implementations"]]
                self.assertEqual(len(ids), len(set(ids)))
                self.assertLessEqual(expected, set(ids))
                self.assertFalse(denied.intersection(ids))
                for rule in result["implementations"]:
                    self.assertEqual(rule["code"], kit.show(rule["id"], "bevy")["code"])

    def test_no_code_for_unresolved_decisions(self):
        for query in (
            "Choose either loot or deckbuilding. No market.",
            "Client prediction without servers; use inventory and crafting.",
            "Grant loot on enemy waves except during quests or dialogue. Add inventory.",
            "Add jump buffering and inventory but no input buffering.",
            "Use stamina and sprinting, but no stamina.",
            "Crafting feeds a production chain and market prices; then frobnicate the moon.",
            "Add coyote time and jump buffering unless sprinting.",
        ):
            with self.subTest(query=query):
                response = self.respond(query)
                self.assertIn(response["status"], ("conflict", "clarify"))
                self.assertFalse(response.get("implementations"))
                self.assertNotIn("~~~", answer.markdown(response))

    def test_later_positive_clause_reaches_answer(self):
        response = self.respond("Jump buffering and camera damping without coyote time or camera shake, then add hitstop.")
        self.assertCountEqual(response["brief"]["selected"], ["jump-buffering", "camera-damping", "hitstop"])
        self.assertCountEqual(response["brief"]["excluded"], ["coyote-time", "camera-shake"])
        self.assertCountEqual([r["id"] for r in response["implementations"]], ["jump-buffering", "camera-damping"])
        response = self.respond("Add inventory and crafting, without camera shake or hitstop; then add camera damping.")
        self.assertEqual(response["status"], "proposal")
        self.assertLessEqual({"camera-damping", "inventory-management", "crafting-queue"},
                             {r["id"] for r in response["implementations"]})
        self.assertCountEqual(response["brief"]["excluded"], ["camera-shake", "hitstop"])

    def test_scoped_effects_and_feedback(self):
        result = self.designer.design("Reputation unlocks dialogue, dialogue starts quests, and quests raise reputation.")
        relations = {(e["source"], e["target"]) for e in result["interactions"]}
        self.assertLessEqual({("reputation-system", "dialogue"), ("dialogue", "quest"),
                              ("quest", "reputation-system")}, relations)
        self.assertEqual(sum(len(p["mechanisms"]) for p in result["phases"]), 3)
        result = self.designer.design("Enemies track scent, but rain should not clear obstacles.")
        self.assertEqual(result["status"], "clarify")
        self.assertFalse(any(e["source"] == "weather" and e["target"] == "scent" for e in result["interactions"]))
        result = self.respond("Make rain wash away scent, but do not remove inventory.")
        self.assertIn("rain-washout", [r["id"] for r in result["implementations"]])
        result = self.respond("Add coyote time and jump buffering but don't give me code.")
        self.assertFalse(result.get("implementations"))

    def test_fresh_imperative_and_code_veto(self):
        wanted, excluded, _, _ = systems.scope("not use crafting and add inventory")
        self.assertEqual(wanted, ["add inventory"])
        self.assertEqual(excluded, ["not use crafting"])
        for veto in ("Do not code", "Don't implement any code", "Don’t give me code", "dont show the code", "do not write any code",
                     "Never provide code", "no source code", "don't send me any sample code"):
            result = self.respond("Add coyote time and jump buffering. " + veto)
            self.assertFalse(result.get("implementations"))

    def test_shared_resource_and_veto_alternative(self):
        design = self.designer.design("Sprinting or dodge rolls using stamina.")
        self.assertEqual(design["status"], "clarify")
        parts = {part["id"]: part["requires"] for part in design["mechanisms"]}
        for action in ("sprint", "dodge-roll"):
            self.assertIn("stamina", parts[action])
        for phrase in ("with dialogue", "add dialogue"):
            result = self.respond("Add quests without loot or " + phrase + ".")
            self.assertEqual(result["status"], "clarify")
            self.assertFalse(result.get("implementations"))

    def test_game_only_questions_are_isolated(self):
        for query, enabled, expected in (
            ("How does rain wash away scent in RimWorld?", True, "profile"),
            ("How does rain wash away scent in Portal 2?", False, "game"),
            ("How does Portal 2 implement inventory and crafting?", False, "game"),
            ("Explain how Portal 2 handles inventory and crafting.", False, "game"),
            ("Explain how Portal 2 handles inventory and crafting. No source code.", False, "game"),
            ("Explain inventory and crafting in Minecraft.", False, "game"),
        ):
            with self.subTest(query=query):
                result = self.respond(query, enabled)
                self.assertEqual(result["status"], expected)
                self.assertFalse(result["brief"] or result["reviewed"])
                self.assertFalse(self.designer.design(query)["mechanisms"])
                for key in ("architecture", "intent", "engine_guidance", "implementations"):
                    self.assertNotIn(key, result)
        result = self.respond("How do I implement inventory and crafting like in RimWorld?")
        self.assertEqual(result["profile"]["game"], "RimWorld")
        self.assertTrue(result["architecture"]["mechanisms"])
        self.assertTrue(result["implementations"])
