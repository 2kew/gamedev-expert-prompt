"""Project-specific advice stays local and cannot authorize an edit."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import answer
import game_memory
import studio
import vocabulary


class ProjectDiscovery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        g = answer.gamedev
        terms, games = g.load(g.DATA_DIR)
        cls.options = dict(catalog=(terms, games, g.load_graph(g.DATA_DIR, terms)),
                           glossary=vocabulary.GlossaryIndex(vocabulary.load(), terms),
                           index=g.LookupIndex(terms, games), profile_rows=answer.profiles.load())

    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name).resolve()
        (self.root / "project.godot").write_text("""config_version=5
[application]
run/main_scene="res://Room.tscn"
run/max_fps=30
[rendering]
renderer/rendering_method="gl_compatibility"
[physics]
common/physics_ticks_per_second=50
""", encoding="utf-8")
        (self.root / "Room.tscn").write_text('[node name="Sun" type="DirectionalLight3D"]\nlight_energy = 0.5')

    def ask(self, query, **options):
        return answer.answer(query, path=self.root, **self.options, **options)

    def test_local_guide_budget_and_context(self):
        query = "I want AAA lighting and reflections in my kitchen"
        first = self.ask(query, guide=True)
        self.assertFalse((self.root / ".gamedev").exists())
        self.assertEqual(first["local_profile"]["memory"]["revision"], 0)
        self.assertNotIn("capture", first["discovery"]["experiment"])
        for request, prop in (("Compare light energy", "light-energy"), ("Camera2D zoom", "camera-zoom")):
            plan = self.ask(request, guide=True)["discovery"]["experiment"]
            self.assertEqual((plan["capture"], plan["property"]), ("game_preview.py", prop))
        game_memory.put(self.root, "budget", "fps", 60, revision=0)
        game_memory.put(self.root, "decision", "shafts", "prefer", revision=1)
        game_memory.put(self.root, "constraint", "occlusion", "exclude", revision=2)
        turn = self.ask(query, guide=True)
        self.assertEqual(turn["guidance"]["recommended"], ["shafts"])
        self.assertNotIn("occlusion", [c["id"] for c in turn["guidance"]["choices"]])
        self.assertNotIn("implementations", turn)
        self.assertIn("16.67 ms", answer.markdown(turn))
        self.assertIn("Compatibility", answer.markdown(turn))
        self.assertIn("below the target", answer.markdown(turn))
        recipe = turn["discovery"]["recipes"][0]
        self.assertEqual(recipe["id"], "cinematic-interiors")
        self.assertTrue(any(c["examples"] for c in recipe["components"]))
        with self.assertRaises(ValueError):
            self.ask(query, pick=["occlusion"])
        focused = self.ask(query, pick=["shafts"], images=False)
        self.assertFalse(focused["discovery"]["recipes"])
        self.assertNotIn("image_order", focused["guidance"])

    def test_actual_tick_and_guard(self):
        turn = self.ask("jump buffering", guide=True)
        self.assertIn("20 ms", answer.markdown(turn))
        self.assertTrue(turn["discovery"]["connections"])
        game_memory.put(self.root, "constraint", "buffer", "exclude", revision=0)
        for guide in (False, True):
            denied = self.ask("jump buffering", guide=guide)
            self.assertEqual(denied["status"], "clarify")
            self.assertFalse(denied.get("implementations"))
            self.assertNotIn("guidance", denied)
            self.assertIsNone(denied["discovery"]["experiment"])
        game_memory.forget(self.root, "constraint", "buffer", revision=1)
        self.assertTrue(self.ask("jump buffering")["implementations"])

    def test_exclude_derived_rule_and_auxiliary_approach(self):
        game_memory.put(self.root, "constraint", "inventory-reservation", "exclude", revision=0)
        query = "Store food in inventory. Food spoils over time and crafting consumes ingredients."
        denied = self.ask(query)
        self.assertIn("inventory-reservation", denied["project_conflicts"])
        self.assertEqual(denied["status"], "clarify")
        self.assertFalse(denied.get("implementations"))
        game_memory.put(self.root, "constraint", "reflection-probe", "exclude", revision=1)
        card = self.ask("better reflections", guide=True)["guidance"]["choices"][0]
        self.assertNotIn("probe", card["approach"].lower())
        info = self.ask("fog on the map", guide=True)["discovery"]
        self.assertNotIn("Exposure", [q["topic"] for q in info["decisions"]])

    def test_saved_prerequisites_block_code_and_menu_selections(self):
        for key in ("input-buffering", "ground-detection"):
            with self.subTest(key=key):
                rev = game_memory.read(self.root)["revision"]
                game_memory.put(self.root, "constraint", key, "exclude", revision=rev)
                for guide in (True, False):
                    result = self.ask("jump buffering", guide=guide)
                    self.assertEqual(result["status"], "clarify")
                    self.assertIn(key, result["project_conflicts"])
                    self.assertFalse(result.get("implementations"))
                    self.assertNotIn("guidance", result)
                    self.assertIsNone(result["discovery"]["experiment"])
                with self.assertRaises(ValueError):
                    self.ask("jump buffering", pick=["buffer"])
                game_memory.forget(self.root, "constraint", key, revision=rev + 1)
        self.assertTrue(self.ask("jump buffering")["implementations"])

    def test_saved_optional_links_are_omitted_without_blocking_movement(self):
        game_memory.put(self.root, "constraint", "stamina", "exclude", revision=0)
        game_memory.put(self.root, "constraint", "i-frames", "exclude", revision=1)
        result = self.ask("Dodge roll")
        self.assertEqual(result["status"], "proposal")
        links = {link["target"] for link in result["brief"]["links"]}
        self.assertIn("recovery", links)
        self.assertTrue(links.isdisjoint({"invulnerability-frames", "stamina"}))
        self.assertFalse(result["discovery"]["recipes"])
        self.assertIn("still deals damage", result["discovery"]["experiment"]["check"])

    def test_trailing_veto_reaches_planning_before_discovery(self):
        for phrase, denied in (("stamina", {"stamina"}), ("i-frames", {"invulnerability-frames"}),
                               ("stamina and i-frames", {"stamina", "invulnerability-frames"})):
            with self.subTest(phrase=phrase):
                query = f"Dodge roll with {phrase} disabled"
                ordinary = answer.answer(query, **self.options, discover=True)
                for item in ordinary.get("architecture", {}).get("mechanisms", ()):
                    self.assertNotIn(item["id"], denied)
                for link in (ordinary.get("brief") or {}).get("links", ()):
                    self.assertNotIn(link["target"], denied)
                turn = answer.answer(query, **self.options, guide=True, discover=True)
                self.assertEqual(turn["status"], "guide")
                self.assertFalse(turn["discovery"]["recipes"])
                if "invulnerability-frames" in denied:
                    self.assertIn("still deals damage", turn["discovery"]["experiment"]["check"])
                if "stamina" in denied:
                    self.assertNotIn("Stamina", [q["topic"] for q in turn["discovery"]["decisions"]])

    def test_matched_recipe_supplies_the_comparison_before_incidental_terms(self):
        info = self.ask("Add satisfying loot after every attack", guide=True)["discovery"]
        self.assertEqual([p["id"] for p in info["recipes"]], ["satisfying-loot"])
        self.assertEqual(info["experiment"]["check"], info["recipes"][0]["tests"][0])

    def test_discovery_has_no_ambient_project_or_execution(self):
        with patch.object(game_memory, "read", side_effect=AssertionError), \
                patch.object(studio.project_facts, "inspect", side_effect=AssertionError):
            result = answer.answer("dodge roll without stamina", **self.options, guide=True, discover=True)
            self.assertNotIn("local_profile", result)
            data = result["discovery"]
            self.assertIn("Attack commitment", [q["topic"] for q in data["decisions"]])
            self.assertNotIn("Stamina", [q["topic"] for q in data["decisions"]])
            self.assertFalse(data["recipes"])
            self.assertEqual(data["experiment"]["status"], "proposed")
            self.assertNotIn("discovery", answer.answer("dodge roll", **self.options))
            self.assertNotIn("discovery", answer.answer("How does Hollow Knight play?",
                                                        discover=True, **self.options))

    def test_memory_applies_even_when_a_mechanic_shares_a_game_title(self):
        for revision, term in enumerate(("Fog of war", "Hitbox", "Grappling hook", "Line of sight")):
            key = term.lower().replace(" ", "-")
            game_memory.put(self.root, "constraint", key, "exclude", revision=revision)
            for guide in (False, True):
                with self.subTest(term=term, guide=guide):
                    result = self.ask(term, guide=guide)
                    self.assertIn(key, result["project_conflicts"])
                    self.assertEqual(result["status"], "clarify")
                    self.assertFalse(result.get("implementations"))

    def test_dodge_experiments_respect_cost_and_immunity_vetoes(self):
        for query in ("Dodge roll costs 0 stamina", "Dodge roll, stamina should not be required",
                      "Dodge roll with zero cost"):
            discovery = self.ask(query, guide=True)["discovery"]
            self.assertNotIn("Stamina", [q["topic"] for q in discovery["decisions"]])
            self.assertFalse(discovery["recipes"])
        for key in (None, "invulnerability-frames", "i-frames"):
            if key:
                rev = game_memory.read(self.root)["revision"]
                game_memory.put(self.root, "constraint", key, "exclude", revision=rev)
            query = "Dodge roll" if key else "Dodge roll without invincibility"
            result = self.ask(query, guide=True)
            self.assertIn("still deals damage", result["discovery"]["experiment"]["check"])
            self.assertNotIn("unharmed", answer.markdown(result))
            self.assertNotIn("Invulnerability frames", [q["topic"] for q in result["discovery"]["decisions"]])
            self.assertFalse(result["discovery"]["recipes"])
            if key:
                game_memory.forget(self.root, "constraint", key, revision=rev + 1)

    def test_questions_are_scoped_to_the_intended_feature(self):
        for query in ("jump scare", "projectile reflection", "The heavy crate hits the ground",
                      "Heavy melee, hitstop must not be used"):
            with self.subTest(query=query):
                result = self.ask(query, guide=True)
                self.assertEqual(result["discovery"]["decisions"], [])
                self.assertNotIn("add hitstop", answer.markdown(result))
        info = answer.answer("online shop without a server", **self.options, discover=True)["discovery"]
        self.assertFalse(info["considerations"])

    def test_notes_are_data_and_experiments_need_revision(self):
        game_memory.put(self.root, "profile", "style", "PRIVATE_CANARY", revision=0)
        game_memory.put(self.root, "budget", "fps", 60, revision=1)
        a = {"fps": 30, "trials": [dict(id="private-id", input_ms=0, contact_ms=15, feedback_ms=50, frames_ms=[14, 16])]}
        b = {"trials": [dict(id="private-id", contact_ms=15, feedback_ms=17, frames_ms=[14, 26])]}
        result = studio.experiment(self.root, a, b)
        self.assertEqual(result["variant"]["frames"]["over_budget"], 1)
        self.assertEqual(game_memory.read(self.root)["revision"], 2)
        with self.assertRaises(ValueError):
            studio.experiment(self.root, a, b, save="feedback", revision=1)
        saved = studio.experiment(self.root, a, b, save="feedback", revision=2)
        self.assertEqual(saved["saved_revision"], 3)
        turn = self.ask("heavy melee", guide=True)
        history = turn["local_profile"]["memory"]["entries"][-1]
        self.assertEqual(history["value"]["deltas"]["feedback_delay_ms"]["median"], -33)
        self.assertEqual(history["value"]["baseline"]["inputs"]["unknown"], 1)
        self.assertIn("override", str(history["value"]["baseline"]["caveats"]))
        self.assertNotIn("private-id", json.dumps(history))
        self.assertNotIn("PRIVATE_CANARY", answer.markdown(turn))
        self.assertNotIn("PRIVATE_CANARY", json.dumps(answer.answer("heavy melee", **self.options)))
