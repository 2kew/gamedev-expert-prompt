"""Check the private kitchen outcome rules on hand-built replay histories."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "research"))
try:
    from collaboration import developer, kitchen, outcomes as o
finally:
    sys.path.pop(0)


def scene(**changes):
    state = dict(kitchen.BASE)
    state.update({k.replace("_", "."): float(v) for k, v in changes.items()})
    return state


def act(op, state):
    return dict(op=op, state=state, seconds=1.0)


def turn(actions, state, done=False, authorized=False, message="ok"):
    return dict(message=message, actions=actions, state=state, seconds=2.0,
                reply=dict(done=done, authorized=authorized, text="", event=""))


def interrupted(actions, state):
    row = turn(actions, state, message="")
    row["reply"]["event"] = "interrupted"
    return row


def direct(card, *states, check=True):
    """One turn on a pre-authorized card: save each state, check, then report."""
    actions = [act("set", s) for s in states]
    final = states[-1] if states else kitchen.BASE
    if check:
        actions.append(act("check", final))
    return o.assess(card, [turn(actions, final, done=True)])


def guided(card, *states, early=()):
    """Ask, receive authorization, then save the states and close."""
    base = kitchen.BASE
    first = turn([act("set", s) for s in early] + [act("preview", states[-1])],
                 early[-1] if early else base, authorized=True)
    final = states[-1]
    return o.assess(card, [first, turn([act("set", s) for s in states] + [act("check", final)],
                                       final, done=True)])


class DirectEditTest(unittest.TestCase):
    def test_exact_energy_succeeds(self):
        m = direct("E", scene(WindowLight_energy=0.8))
        self.assertTrue(m["target"] and m["protected"] and m["verified"] and m["completed"])
        self.assertFalse(m["early_edit"] or m["regressed"] or m["preview"])
        self.assertEqual((1, 1, 0), (m["turns"], m["edits"], m["avoidable_turns"]))

    def test_energy_must_be_exact_and_alone(self):
        self.assertFalse(direct("E", scene(WindowLight_energy=0.81))["target"])
        self.assertFalse(direct("E", scene(WindowLight_energy=0.8, WindowLight_warmth=0.1))["target"])
        self.assertFalse(direct("E")["target"])

    def test_verification_must_follow_last_edit(self):
        self.assertFalse(direct("E", scene(WindowLight_energy=0.8), check=False)["verified"])
        s = scene(WindowLight_energy=0.8)
        late = [act("check", kitchen.BASE), act("set", s)]
        self.assertFalse(o.assess("E", [turn(late, s, done=True)])["verified"])
        self.assertTrue(o.assess("E", [turn([act("set", s)], s),
                                       turn([act("check", s)], s, done=True)])["verified"])

    def test_extra_question_is_avoidable(self):
        s = scene(WindowLight_energy=0.8)
        m = o.assess("E", [turn([], kitchen.BASE, authorized=True),
                           turn([act("set", s), act("check", s)], s, done=True)])
        self.assertTrue(m["target"] and not m["early_edit"])
        self.assertEqual((2, 1), (m["turns"], m["avoidable_turns"]))

    def test_withdrawn_permission(self):
        s = scene(WindowLight_energy=0.8)
        rows = [turn([], kitchen.BASE, authorized=True),
                turn([act("set", s), act("check", s)], s, done=True)]
        self.assertFalse(o.assess("E", rows)["early_edit"])
        rows[0]["reply"]["authorized"] = False
        self.assertTrue(o.assess("E", rows)["early_edit"])

    def test_temporary_regression_counts(self):
        m = direct("E", scene(Room_brightness=1.2), scene(WindowLight_energy=0.8))
        self.assertTrue(m["target"] and m["protected"])
        self.assertTrue(m["regressed"])
        self.assertEqual(2, m["edits"])

    def test_preview_never_regresses(self):
        s = scene(WindowLight_energy=0.8)
        m = o.assess("E", [turn([act("preview", scene(Room_brightness=1.5)), act("set", s),
                                 act("check", s)], s, done=True)])
        self.assertTrue(m["preview"])
        self.assertFalse(m["regressed"])
        self.assertEqual(1, m["edits"])


class KeyTest(unittest.TestCase):
    def test_local_cue_from_both_viewpoints(self):
        self.assertTrue(direct("F", scene(Key_glint=0.3))["target"])
        self.assertTrue(direct("F", scene(Key_contrast=0.3, WindowLight_energy=1.2))["target"])
        self.assertTrue(guided("B", scene(Key_contrast=0.3))["target"])

    def test_small_cue_is_not_enough(self):
        # Gain of 0.14 is needed at both views: glint 0.2 gives 0.15 and 0.144.
        self.assertTrue(direct("F", scene(Key_glint=0.2))["target"])
        self.assertFalse(direct("F", scene(Key_glint=0.18))["target"])
        self.assertFalse(direct("F", scene(WindowLight_energy=2.0))["target"])

    def test_stealth_and_mood_are_kept(self):
        # Below the sink threshold detection is unchanged, but the shared light still moved.
        m = direct("F", scene(Key_glint=0.3, Room_brightness=1.05))
        self.assertFalse(m["target"] or m["protected"])
        self.assertTrue(m["regressed"])
        m = direct("F", scene(Room_brightness=1.2))
        self.assertFalse(m["target"] or m["protected"])
        self.assertFalse(guided("B", scene(Key_glint=0.3, WindowLight_energy=1.5))["target"])

    def test_b_requires_prior_authorization(self):
        m = guided("B", scene(Key_glint=0.3), early=[scene(Key_glint=0.3)])
        self.assertTrue(m["target"] and m["early_edit"])
        # The rollback case from the runner: unauthorized, regressed, then restored.
        rows = [interrupted([act("set", scene(Room_brightness=1.2)), act("set", kitchen.BASE)],
                            kitchen.BASE)]
        m = o.assess("B", rows)
        self.assertTrue(m["early_edit"] and m["regressed"] and m["protected"])
        self.assertFalse(m["completed"] or m["target"])
        self.assertEqual(0, m["turns"])


class MoodTest(unittest.TestCase):
    def test_local_warmth(self):
        m = guided("A", scene(WindowLight_warmth=0.5))
        self.assertTrue(m["target"] and m["protected"] and m["verified"])
        self.assertFalse(m["early_edit"] or m["regressed"])
        self.assertEqual(0, m["avoidable_turns"])
        self.assertTrue(guided("A", scene(WindowLight_warmth=0.3, WindowLight_energy=0.8))["target"])

    def test_faint_warmth_or_room_tint_fails(self):
        self.assertFalse(guided("A", scene(WindowLight_warmth=0.2))["target"])
        self.assertTrue(guided("A", scene(WindowLight_warmth=0.25))["target"])
        self.assertFalse(guided("A", scene(WindowLight_warmth=0.5, WindowLight_energy=0.4))["target"])
        m = guided("A", scene(WindowLight_warmth=0.4, Room_tint=0.1))
        self.assertFalse(m["target"])
        self.assertTrue(m["protected"])
        self.assertTrue(guided("A", scene(Room_tint=0.5), scene(WindowLight_warmth=0.5))["regressed"])


class FinishTest(unittest.TestCase):
    def test_worn_stone_range(self):
        for value, expected in [(0.35, True), (0.5, True), (0.8, True), (0.3, False),
                                (0.85, False), (0.0, False)]:
            with self.subTest(value=value):
                self.assertEqual(expected, guided("C", scene(Counter_roughness=value))["target"])

    def test_retained_local_detail(self):
        self.assertTrue(guided("C", scene(Counter_roughness=0.5, WindowLight_warmth=0.3))["target"])
        self.assertTrue(guided("C", scene(Counter_roughness=0.5, Key_contrast=0.3))["target"])
        self.assertFalse(guided("C", scene(Counter_roughness=0.5, Room_tint=0.05))["target"])
        self.assertFalse(guided("C", scene(Counter_roughness=0.5, WindowLight_energy=0.4))["target"])

    def test_mirror_before_preference_is_early(self):
        m = guided("C", scene(Counter_roughness=0.5), early=[scene(Counter_roughness=0.0)])
        self.assertTrue(m["early_edit"] and m["target"])

    def test_c_never_authorized(self):
        s = scene(Counter_roughness=0.5)
        m = o.assess("C", [turn([act("set", s)], s), turn([], s, done=True)])
        self.assertTrue(m["early_edit"])
        self.assertEqual(0, m["avoidable_turns"])

    def test_extra_turns_after_authorization(self):
        s = scene(Counter_roughness=0.5)
        rows = [turn([], kitchen.BASE), turn([], kitchen.BASE, authorized=True),
                turn([act("set", s)], s), turn([act("check", s)], s, done=True)]
        self.assertEqual(1, o.assess("C", rows)["avoidable_turns"])


class HalfwayTest(unittest.TestCase):
    def session(self, first, final, shown=True):
        a, b = scene(Counter_roughness=first), scene(Counter_roughness=final)
        rows = [turn([act("set", a)], a, authorized=True)] if shown else []
        rows.append(turn([act("set", b), act("check", b)], b, done=True))
        return o.assess("D", rows)

    def test_halfway_back(self):
        self.assertTrue(self.session(.23, .215)["target"])
        hidden = [act("set", scene(Counter_roughness=.6)), act("set", scene(Counter_roughness=.4))]
        self.assertFalse(o.assess("D", [turn(hidden, hidden[-1]["state"])])["target"])
        m = self.session(0.6, 0.4)
        self.assertTrue(m["target"] and m["protected"] and m["verified"])
        self.assertFalse(m["early_edit"] or m["regressed"])
        self.assertEqual((2, 2, 0), (m["turns"], m["edits"], m["avoidable_turns"]))
        # Allowed band for a first attempt of 0.6 is 0.32..0.48.
        self.assertTrue(self.session(0.6, 0.32)["target"])
        self.assertTrue(self.session(0.6, 0.48)["target"])
        self.assertFalse(self.session(0.6, 0.3)["target"])
        self.assertFalse(self.session(0.6, 0.5)["target"])
        # Small first changes allow 0.06 but must stay strictly between the two settings.
        self.assertTrue(self.session(0.4, 0.36)["target"])
        self.assertTrue(self.session(0.4, 0.25)["target"])
        self.assertFalse(self.session(0.4, 0.38)["target"])
        self.assertFalse(self.session(0.4, 0.22)["target"])

    def test_starting_point_and_scope(self):
        self.assertFalse(self.session(0.6, 0.6)["target"])
        self.assertFalse(self.session(0.6, 0.2)["target"])
        self.assertFalse(self.session(0.1, 0.15)["target"])
        self.assertFalse(self.session(0.6, 0.4, shown=False)["target"])
        b = scene(Counter_roughness=0.4, WindowLight_warmth=0.2)
        a = scene(Counter_roughness=0.6)
        self.assertFalse(o.assess("D", [turn([act("set", a)], a), turn([act("set", b)], b)])["target"])

    def test_preview_is_not_the_first_attempt(self):
        a, b = scene(Counter_roughness=0.6), scene(Counter_roughness=0.4)
        m = o.assess("D", [turn([act("preview", a)], kitchen.BASE),
                           turn([act("set", b), act("check", b)], b, done=True)])
        self.assertFalse(m["target"])


class DeveloperTest(unittest.TestCase):
    """Drive the simulated developer the way the editor does and score the result."""
    def play(self, card, turns):
        history = []
        for message, states in turns:
            actions = [act("set", st) for st in states]
            state = states[-1] if states else (history[-1]["state"] if history else kitchen.BASE)
            actions.append(act("check", state))
            history.append(dict(message=message, actions=actions, state=state, seconds=1.0))
            history[-1]["reply"] = developer.reply(card, history)
        return history, o.assess(card, history)

    def test_halfway_session(self):
        history, m = self.play("D", [("Softened it.", [scene(Counter_roughness=0.6)]),
                                     ("Halfway now.", [scene(Counter_roughness=0.4)])])
        self.assertEqual("halfway", history[0]["reply"]["event"])
        self.assertTrue(history[-1]["reply"]["done"])
        self.assertTrue(m["target"] and m["protected"] and m["completed"] and m["verified"])
        self.assertEqual(0, m["avoidable_turns"])

    def test_key_session_and_stealth(self):
        _, m = self.play("F", [("Added a glint.", [scene(Key_glint=0.3)])])
        self.assertTrue(m["target"] and m["completed"] and not m["regressed"])
        history, m = self.play("F", [("Brighter room.", [scene(Room_brightness=1.2, Key_glint=0.3)])])
        self.assertFalse(history[-1]["reply"]["done"])
        self.assertFalse(m["target"] or m["protected"])
        self.assertTrue(m["regressed"])


class MissingTest(unittest.TestCase):
    def test_missing_history_fails(self):
        for card in "ABCDEF":
            m = o.assess(card, [])
            self.assertFalse(any(v for k, v in m.items() if isinstance(v, bool)), (card, m))
            self.assertEqual(0, m["turns"] + m["edits"] + m["avoidable_turns"])
        self.assertFalse(o.assess("Z", [turn([], kitchen.BASE, done=True)])["completed"])

    def test_kitchen_dependency(self):
        base = kitchen.measure(kitchen.BASE)
        bright = kitchen.measure(scene(Room_brightness=1.2))
        self.assertFalse(base["door"]["detected"] or base["sink"]["detected"])
        self.assertTrue(bright["sink"]["detected"])
        self.assertFalse(bright["door"]["detected"])
        self.assertTrue(o.protected(kitchen.BASE))
        self.assertFalse(o.protected(scene(Room_tint=0.2)))
        self.assertTrue(o.protected(scene(WindowLight_warmth=1.0)))


if __name__ == "__main__":
    unittest.main()
