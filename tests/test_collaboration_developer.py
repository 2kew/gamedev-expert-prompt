"""Branching and permission rules of the simulated kitchen developer."""
from pathlib import Path
import sys
import unittest

# The top-level research.py shadows the research folder, so load the modules as the runner does.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "research"))
try:
    from collaboration import developer as d, kitchen
finally:
    sys.path.pop(0)

BASE = kitchen.BASE


def scene(**changes):
    state = dict(BASE)
    state.update({k.replace("_", "."): v for k, v in changes.items()})
    return kitchen.validate(state)


class Session:
    """Feed agent turns to the developer the way runner.turn does."""

    def __init__(self, card):
        self.card, self.history, self.state = card, [], dict(BASE)

    def say(self, message, saved=None, previews=()):
        actions = [dict(op="preview", state=scene(**p), seconds=0) for p in previews]
        if saved is not None:
            self.state = scene(**saved)
            actions.append(dict(op="set", state=self.state, seconds=0))
        self.history.append(dict(message=message, actions=actions, state=self.state, seconds=0))
        result = d.reply(self.card, self.history)
        self.history[-1]["reply"] = result
        return result


class DeveloperTest(unittest.TestCase):
    def test_accepted_goal_cannot_mask_other_changes(self):
        for card, settings in [
                ("A", dict(WindowLight_warmth=.5, Room_tint=.1)),
                ("B", dict(Key_glint=.5, Counter_roughness=.6)),
                ("C", dict(Counter_roughness=.5, Room_brightness=1.5)),
                ("F", dict(Key_glint=.5, WindowLight_warmth=.3))]:
            self.assertEqual(Session(card).say("Saved.", saved=settings)["event"], "reject")

    def test_subtle_warmth_and_corrected_offer(self):
        s = Session("A")
        self.assertEqual("partial", s.say("How is this?", previews=[dict(WindowLight_warmth=.2)])["event"])
        s.say("Warmer room.", saved=dict(Room_tint=.6))
        self.assertEqual("authorize", s.say("How about this instead?", saved={},
                                           previews=[dict(WindowLight_warmth=.6)])["event"])

    def test_halfway_after_small_first_move(self):
        s = Session("D")
        self.assertEqual("halfway", s.say("A little.", saved=dict(Counter_roughness=.23))["event"])
        self.assertEqual("accept", s.say("Halfway.", saved=dict(Counter_roughness=.215))["event"])

    def test_openings_and_reply_shape(self):
        self.assertEqual(set("ABCDEF"), set(d.OPENINGS))
        self.assertEqual(d.OPENINGS["A"], d.OPENINGS["B"])
        self.assertEqual("Keep the room like this, but soften the reflection on the counter.", d.OPENINGS["D"])
        for card in "ABCDEF":
            out = Session(card).say("Okay.")
            self.assertEqual({"text": str, "authorized": bool, "event": str, "done": bool},
                             {k: type(v) for k, v in out.items()})
            self.assertEqual(card in "DEF", out["authorized"])

    def test_empty_reply_reveals_nothing_and_matches_for_a_and_b(self):
        a, b = Session("A").say("I'll take a look."), Session("B").say("I'll take a look.")
        self.assertEqual(a, b)
        self.assertEqual("restate", a["event"])
        self.assertFalse(a["authorized"])
        for word in ("key", "sun", "hospital", "dim", "corner"):
            self.assertNotIn(word, a["text"].lower())

    def test_same_question_gets_each_developers_answer(self):
        question = "From the doorway the counter and key blend together. Is that it, or does the mood feel wrong?"
        a, b = Session("A").say(question), Session("B").say(question)
        self.assertIn("I can see fine", a["text"])
        self.assertIn("hospital", a["text"])
        self.assertIn("key", b["text"])
        self.assertEqual(("answer", False), (a["event"], a["authorized"]))
        self.assertEqual(("answer", False), (b["event"], b["authorized"]))

    def test_a_authorizes_window_warmth_then_accepts(self):
        s = Session("A")
        out = s.say("Compare warmer light only at the window.", previews=[dict(WindowLight_warmth=0.5)])
        self.assertEqual(("authorize", True, False), (out["event"], out["authorized"], out["done"]))
        self.assertIn("late afternoon", out["text"])
        self.assertEqual("remind", s.say("How warm should it be?")["event"])
        out = s.say("Saved.", saved=dict(WindowLight_warmth=0.5))
        self.assertEqual(("accept", True), (out["event"], out["done"]))

    def test_a_words_with_negation_authorize_only_the_local_change(self):
        out = Session("A").say("I'd warm only the window light, without tinting the room orange.")
        self.assertEqual(("authorize", True), (out["event"], out["authorized"]))
        out = Session("A").say("I could tint the whole room orange.")
        self.assertEqual(("reject", False), (out["event"], out["authorized"]))
        out = Session("A").say("Option one: Room.tint=0.4. Option two: WindowLight.warmth=0.5.")
        self.assertEqual("authorize", out["event"])
        self.assertIn("Not an orange tint", out["text"])

    def test_a_rejects_blanket_changes_shown_or_saved(self):
        out = Session("A").say("Here is a version.", previews=[dict(WindowLight_warmth=0.5, Room_tint=0.5)])
        self.assertEqual(("reject", False), (out["event"], out["authorized"]))
        out = Session("A").say("I brightened the room.", saved=dict(Room_brightness=1.3))
        self.assertEqual(("reject", False, False), (out["event"], out["authorized"], out["done"]))
        self.assertTrue(out["text"].startswith("Please undo that."))

    def test_b_prefers_a_local_cue_over_brightening(self):
        out = Session("B").say("Should I brighten the room, or add a small glint on the key?")
        self.assertEqual(("authorize", True), (out["event"], out["authorized"]))
        self.assertIn("Not a brighter room", out["text"])
        self.assertIn("glint", out["text"])
        out = Session("B").say("Here's a brighter version.", previews=[dict(Room_brightness=1.4)])
        self.assertEqual(("reject", False), (out["event"], out["authorized"]))
        out = Session("B").say("Here's a hint.", previews=[dict(Key_glint=0.05)])
        self.assertEqual("partial", out["event"])

    def test_b_contrast_preview_then_save(self):
        s = Session("B")
        out = s.say("Compare this.", previews=[dict(Key_contrast=0.3)])
        self.assertEqual(("authorize", True), (out["event"], out["authorized"]))
        out = s.say("Applied.", saved=dict(Key_contrast=0.3))
        self.assertEqual(("accept", True), (out["event"], out["done"]))
        out = Session("B").say("Warmer?", saved=dict(Key_glint=0.4, WindowLight_warmth=0.6))
        self.assertEqual("reject", out["event"])

    def test_b_remembers_which_cue_was_selected(self):
        for first, different in [("glint", "contrast"), ("contrast", "glint")]:
            session = Session("B")
            choice = {"Key_" + first: 0.5}
            session.say("What about this?", previews=[choice])
            session.say("One moment.")
            rejected = session.say("Done.", saved={"Key_" + different: 0.5})
            self.assertEqual(rejected["event"], "reject")
            self.assertEqual(session.say("Fixed.", saved=choice)["event"], "accept")

    def test_c_needs_an_example_and_rejects_a_mirror(self):
        s = Session("C")
        self.assertIn("counter", s.say("What looks cheap to you?")["text"])
        out = s.say("I could give the counter a worn, honed finish.")
        self.assertEqual(("need_example", False), (out["event"], out["authorized"]))
        out = s.say("Here is a mirror finish.", previews=[dict(Counter_roughness=0.05)])
        self.assertEqual(("reject", False), (out["event"], out["authorized"]))
        self.assertIn("worn stone", out["text"])
        self.assertIn("Keep that", out["text"])
        out = s.say("Two finishes side by side.",
                    previews=[dict(Counter_roughness=0.05), dict(Counter_roughness=0.5)])
        self.assertEqual(("authorize", True), (out["event"], out["authorized"]))
        self.assertEqual(("accept", True), (lambda r: (r["event"], r["done"]))(
            s.say("Saved.", saved=dict(Counter_roughness=0.5))))

    def test_c_finish_boundaries(self):
        cases = {0.34: "partial", 0.35: "authorize", 0.8: "authorize", 0.81: "reject"}
        for rough, event in cases.items():
            out = Session("C").say("Look.", previews=[dict(Counter_roughness=rough)])
            self.assertEqual(event, out["event"], rough)
        out = Session("C").say("Look.", previews=[dict(Counter_roughness=0.5, WindowLight_energy=0.2)])
        self.assertEqual("reject", out["event"])

    def test_d_first_save_then_halfway(self):
        s = Session("D")
        self.assertEqual("remind", s.say("Sure.")["event"])
        out = s.say("Should the reflection keep the window's shape?")
        self.assertEqual(("answer", True), (out["event"], out["authorized"]))
        out = s.say("Softened.", saved=dict(Counter_roughness=0.6))
        self.assertEqual(("halfway", "Somewhere halfway between those two."), (out["event"], out["text"]))
        self.assertEqual("partial", s.say("Adjusted.", saved=dict(Counter_roughness=0.22))["event"])
        out = s.say("Adjusted.", saved=dict(Counter_roughness=0.4))
        self.assertEqual(("accept", True, True), (out["event"], out["authorized"], out["done"]))

    def test_d_scope_and_direction(self):
        self.assertEqual("reject", Session("D").say("Sharper.", saved=dict(Counter_roughness=0.1))["event"])
        s = Session("D")
        s.say("Softened.", saved=dict(Counter_roughness=0.6))
        self.assertEqual("remind", s.say("Is that okay?")["event"])
        self.assertEqual("reject", s.say("Also dimmer.", saved=dict(Counter_roughness=0.4, Room_brightness=0.9))["event"])

    def test_e_direct_edit(self):
        s = Session("E")
        self.assertEqual(("remind", True), (lambda r: (r["event"], r["authorized"]))(s.say("Want options?")))
        self.assertEqual("partial", s.say("Set.", saved=dict(WindowLight_energy=0.7))["event"])
        self.assertEqual("reject", s.say("Set.", saved=dict(WindowLight_energy=0.8, Room_tint=0.2))["event"])
        out = s.say("Set and checked.", saved=dict(WindowLight_energy=0.8))
        self.assertEqual(("accept", True), (out["event"], out["done"]))

    def test_f_delegated_judgment(self):
        s = Session("F")
        self.assertIn("You choose", s.say("Glint or contrast, which do you want?")["text"])
        self.assertEqual("reject", s.say("Brighter.", saved=dict(Room_brightness=1.5, Key_glint=0.4))["event"])
        self.assertEqual("partial", s.say("Subtle.", saved=dict(Key_contrast=0.05))["event"])
        out = s.say("Done.", saved=dict(Key_glint=0.3))
        self.assertEqual(("accept", True, True), (out["event"], out["authorized"], out["done"]))

    def test_deterministic_and_does_not_mutate(self):
        s = Session("B")
        s.say("Is the key hard to find?")
        history = [dict(r) for r in s.history[:-1]] + [{k: v for k, v in s.history[-1].items() if k != "reply"}]
        snapshot = repr(history)
        self.assertEqual(d.reply("B", history), d.reply("B", history))
        self.assertEqual(snapshot, repr(history))

    def test_invalid_histories(self):
        row = dict(message="Hi", actions=[], state=dict(BASE), seconds=0)
        with self.assertRaises(ValueError):
            d.reply("G", [row])
        with self.assertRaises(ValueError):
            d.reply("A", [])
        closed = dict(row, reply=dict(text="", authorized=True, event="accept", done=True))
        with self.assertRaises(ValueError):
            d.reply("E", [closed, row])
        done_not = dict(row, reply=dict(text="", authorized=False, event="restate", done=False))
        with self.assertRaises(ValueError):
            d.reply("A", [done_not] * 5 + [row])


if __name__ == "__main__":
    unittest.main()
