"""End-to-end contract for a conversation without using the lab site."""
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import answer
import inline_guide
import lessons
import vocabulary


class GuidedAnswerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        terms, games = answer.gamedev.load(answer.gamedev.DATA_DIR)
        cls.options = dict(catalog=(terms, games, answer.gamedev.load_graph(answer.gamedev.DATA_DIR, terms)),
                           glossary=vocabulary.GlossaryIndex(vocabulary.load(), terms),
                           index=answer.gamedev.LookupIndex(terms, games), profile_rows=answer.profiles.load())

    def lookup(self, query, **kwargs):
        return answer.answer(query, guide=True, **kwargs, **self.options)

    def test_explore_and_choose_in_chat(self):
        query = "I want the reflections and lighting to be like better, kind of like a triple A game"
        result = self.lookup(query)
        guide = result["guidance"]
        self.assertEqual([row["id"] for row in guide["choices"]],
                         ["reflections", "shafts", "occlusion", "bounce", "shadows"])
        self.assertEqual(guide["recommended"], ["reflections", "bounce"])
        self.assertNotIn("Bullet reflection", str(result))
        self.assertNotIn("Spell reflection", str(result))
        self.assertNotIn("base64", str(result))
        self.assertTrue(all(row["example"]["locator"] for row in guide["choices"]))
        rendered = answer.markdown(result)
        self.assertEqual(rendered.count("!["), 2)
        self.assertIn("Original demonstration", rendered)
        self.assertNotIn("localhost", rendered)
        narrowed = self.lookup(query, pick=["2", "3"])
        self.assertEqual(narrowed, self.lookup(query, pick=["occlusion", "shafts"]))
        self.assertEqual(narrowed, self.lookup(query, pick=["shafts", "ambient occlusion"]))
        for q in ("shafts and ambient occlusion", "light shafts and ambient occlusion"):
            self.assertEqual([c["id"] for c in self.lookup(q)["guidance"]["choices"]], ["shafts", "occlusion"])
        self.assertEqual([c["game_comparison"]["game"] for c in narrowed["guidance"]["choices"]],
                         ["Fallout 4", "Control"])
        self.assertNotIn("implementations", narrowed)
        self.assertIn("2 · Volumetric lighting", answer.markdown(narrowed))
        self.assertIn("3 · Ambient occlusion", answer.markdown(narrowed))
        self.assertEqual(self.lookup("reflections")["guidance"]["choices"][0]["id"], "reflections")
        self.assertNotIn("reflections.jpg", str(self.lookup("I want bullet reflection")))
        self.assertEqual([r["choices"] for r in guide["image_order"]], [["reflections"], ["bounce"]])
        for choice in narrowed["guidance"]["choices"]:
            for field in ("test", "approach", "tradeoff"):
                self.assertIn(choice[field], answer.markdown(narrowed))
        self.assertEqual(self.lookup(query), result)

    def test_game_capability_question_is_not_a_visual_request(self):
        result = self.lookup("Does Reflections support controllers?")
        self.assertNotIn("guidance", result)
        self.assertTrue(result["glossary"])
        self.assertTrue(all(e["game"] == "Reflections" for row in result["glossary"] for e in row["examples"]))
        self.assertIn("controller", str(result["glossary"]).lower())

    def test_kitchen_beam_and_counter_have_separate_comparisons(self):
        query = ("I want my kitchen to look more AAA. I want beams of sunlight through the window "
                 "and reflections on the counter, but keep the room readable.")
        guide = self.lookup(query, discover=True)["guidance"]
        self.assertEqual([r["choices"] for r in guide["image_order"]], [["reflections"], ["shafts"]])
        self.assertIn("counter", guide["choices"][0]["test"])
        self.assertIn("silhouette", self.lookup(query, pick=["shafts"])["guidance"]["choices"][0]["test"])
        lights = self.lookup("better lighting without beams of sunlight")["guidance"]
        self.assertNotIn("shafts", [c["id"] for c in lights["choices"]])
        for beam in ("sunlight streaming through the window", "beams at the window", "sunlight beams"):
            q = f"My kitchen feels flat. I want {beam} and reflections on my countertop."
            self.assertEqual(self.lookup(q)["guidance"]["recommended"], ["reflections", "shafts"])
        q = "Add kitchen beams of sunlight and reflections without SSR"
        self.assertEqual([c["id"] for c in self.lookup(q)["guidance"]["choices"]], ["reflection-probe", "shafts"])
        self.assertNotIn("reflection-probe", str(self.lookup(q + " or probes").get("guidance")))

    def test_movement_comparison_then_protected_stop(self):
        query = "My character movement feels wrong. Make it more responsive without changing jumping."
        result = self.lookup(query, discover=True)
        self.assertEqual([c["id"] for c in result["guidance"]["choices"]], ["acceleration", "deceleration"])
        self.assertIn("60 cm", answer.markdown(result))
        stop = self.lookup(query, pick=["2"], discover=True, images=False)
        self.assertEqual(stop["guidance"]["selected"], ["deceleration"])
        self.assertIn("knockback", stop["discovery"]["experiment"]["check"])
        self.assertNotIn("implementations", stop)
        self.assertNotIn("image_order", stop["guidance"])
        self.assertIn("30 cm", answer.markdown(stop))
        self.assertIn("coast", stop["guidance"]["follow_up"])
        self.assertIn("short tap", self.lookup(query, pick=["1"])["guidance"]["follow_up"])
        self.assertNotIn("60 cm", answer.markdown(self.lookup("My camera movement should be more responsive")))

    def test_readme_release_and_numeric_refinement(self):
        q = "My character keeps sliding after I let go. I like how jumping feels."
        first = self.lookup(q, discover=True)
        self.assertEqual(first["guidance"]["recommended"], ["deceleration"])
        self.assertNotIn("Jump arc", str(first))
        q = "Stop in 150 ms after ground input release, leave air control and external impulses unchanged."
        for speed, distance in [("", 45), (" They run at 10 m/s.", 75), (" They run at 6.5 m/s.", 48.75),
                                (" Leave projectile speed at 10 m/s unchanged.", 45)]:
            result = self.lookup(q + speed)
            self.assertIn(f"{distance} cm", answer.markdown(result))
        for speed, cm in [("10", "75"), ("6.5", "48.75")]:
            at_speed = self.lookup(f"Stop in 150 ms at {speed} m/s after ground input release.")
            self.assertIn(f"{cm} cm", answer.markdown(at_speed))
        for q in ("My movement feels sluggish in the air", "My player slides when hit by a sword",
                  "My player slides too far when hit by a sword",
                  "My player slides when I land on slopes", "My character needs to stop faster in midair"):
            self.assertNotIn("constant braking", answer.markdown(self.lookup(q)))

    def test_responsive_movement_filters_unrelated_hits_and_protected_settings(self):
        base = "Make my movement more responsive"
        self.assertNotIn("webcam", str(self.lookup(base, discover=True)).lower())
        for restriction, denied in [("keep acceleration unchanged", "acceleration"),
                                    ("leave braking alone", "deceleration"),
                                    ("without changing release distance", "deceleration")]:
            q = f"{base}, {restriction}"
            self.assertNotIn(denied, [c["id"] for c in self.lookup(q)["guidance"]["choices"]])
            with self.assertRaises(ValueError):
                self.lookup(q, pick=[denied])
        both = self.lookup(base + " without changing acceleration or braking", discover=True)
        self.assertEqual(both["status"], "clarify")
        self.assertNotIn("webcam", str(both).lower())
        self.assertIn("reversing", answer.markdown(both))
        for clause in ("leave acceleration, braking and jumping alone",
                       "keep braking, jumping, and acceleration unchanged"):
            q = base + ", " + clause
            protected = self.lookup(q, discover=True)
            self.assertEqual(protected["status"], "clarify")
            self.assertNotIn("guidance", protected)
            for pick in ("acceleration", "deceleration", "1"):
                with self.assertRaises(ValueError):
                    self.lookup(q, pick=[pick])

    def test_technique_veto_applies_to_the_lesson_and_fallback(self):
        for query in ("contact shadows without ambient occlusion", "reflections without SSR or reflection probes"):
            self.assertNotIn("lesson", self.lookup(query))
            full = answer.answer(query, **self.options)
            self.assertNotIn("lesson", full)
            self.assertNotIn("SSR trace reach", answer.markdown(full))
        self.assertFalse(self.lookup("reflections without SSR or reflection probes")["choices"])
        for timing in ("early or late", "late or early", "early and late", "late and early"):
            query = f"Make jumps more forgiving but no {timing} jumps"
            result = self.lookup(query)
            self.assertNotIn("guidance", result)
            self.assertFalse({"coyote-time", "jump-buffering"} & {c["id"] for c in result["choices"]})
            for pick in ("1", "coyote", "buffer"):
                with self.subTest(query=query, pick=pick), self.assertRaises(ValueError):
                    self.lookup(query, pick=[pick])

    def test_timing_scope_and_passive_exclusions(self):
        for query in ("Allow early inputs for combo attacks", "Forgive late presses in my rhythm game",
                      "I want better reflections with SSR and reflection probes disabled",
                      "Better reflections with both reflection probes and SSR disabled",
                      "Do not remember my jump input until I land"):
            with self.subTest(query=query):
                result = self.lookup(query)
                self.assertNotIn("guidance", result)
                self.assertNotIn("lesson", result)
                self.assertFalse({"jump-buffering", "coyote-time"} & {c["id"] for c in result["choices"]})
                self.assertNotIn("Screen space reflections", answer.markdown(result))
                with self.assertRaises(ValueError):
                    self.lookup(query, pick=["1"])
        for query in ("No early inputs for combo attacks", "No late presses in my rhythm game"):
            result = self.lookup(query)
            self.assertFalse({"jump-buffering", "coyote-time"} & set((result.get("brief") or {}).get("excluded", [])))
        denied = answer.answer("Do not remember my jump input until I land", "godot", **self.options)
        self.assertFalse(denied.get("implementations"))
        self.assertFalse(denied["reviewed"])

    def test_readme_jump_input(self):
        query = "Remember my jump input until I land, but don’t let me jump after stepping off a ledge."
        self.assertEqual([c["id"] for c in self.lookup(query)["guidance"]["choices"]], ["buffer"])
        full = answer.answer(query, "godot", **self.options)
        self.assertEqual(full["brief"]["selected"], ["jump-buffering"])
        self.assertIn("coyote-time", full["brief"]["excluded"])
        self.assertNotIn("lesson", full)

    def test_no_spillover(self):
        for query in ("fog of war", "I want volumetric fog removed", "fog on the world map",
                      "How does Portal 2 play?", "I want fog to be removed", "fog should not be in my game"):
            with self.subTest(query=query):
                self.assertNotIn("illustration", str(self.lookup(query)))
        query = "better lighting without volumetrics"
        with self.assertRaises(ValueError):
            self.lookup(query, pick=["shafts"])
        self.assertNotIn("shafts.jpg", str(self.lookup(query)))
        for values in (["0"], ["7"], ["1", "occlusion"], ["../private"]):
            with self.assertRaises(ValueError):
                self.lookup(query, pick=values)

    def test_fallbacks_and_timing(self):
        for query, expected in (("I need ambulant occlusion", "occlusion"), ("we should do coyote time", "coyote"),
                                ("my jumps feel floaty", "movement"), ("muffled sound behind walls", "audio")):
            with self.subTest(query=query):
                row = self.lookup(query)["guidance"]["choices"][0]
                self.assertEqual(row["id"], expected)
                self.assertIn(expected + ".jpg", row["illustration"]["path"])
        for result in (self.lookup("ambient occlusion, text only"),
                       self.lookup("ambient occlusion, no pics"),
                       self.lookup("forgiving jumps, no diagrams"),
                       self.lookup("I want lighting and reflections, do not include images"),
                       self.lookup("ambient occlusion", images=False)):
            self.assertNotIn("game_comparison", str(result))
            self.assertNotIn("illustration", str(result))
        with patch.object(inline_guide, "ROOT", Path("missing-guide-assets")):
            row = self.lookup("ambient occlusion")["guidance"]["choices"][0]
            self.assertNotIn("illustration", row)
            self.assertTrue(row["outcome"] and row["test"])

    def test_specific_fog_and_timing_turns(self):
        for key in ("distance", "local", "height"):
            row = self.lookup("fog", pick=[key])["guidance"]["choices"][0]
            self.assertEqual(row["illustration"]["path"], f"assets/comparisons/{key}.jpg")
        jump = self.lookup("make my jumps more forgiving")["guidance"]
        self.assertEqual([c["example"]["locator"] for c in jump["choices"]],
                         ["1. Coyote Time", "2. Jump Buffering"])

    def test_trusted_assets_only(self):
        self.assertIsNone(inline_guide.image_bytes("assets/lab-pairs/../../answer.py"))
        index = json.loads((inline_guide.ROOT / inline_guide.PAIR_INDEX).read_bytes())
        self.assertEqual(set(index), {row["id"] for row in lessons.guidance()})
        for path in inline_guide.ASSETS:
            self.assertTrue(inline_guide.image_bytes(path), path)
