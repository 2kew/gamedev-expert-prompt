"""Check the offline kitchen comparison page."""
from html.parser import HTMLParser
from pathlib import Path
import re
import subprocess
import sys
import unittest

RESEARCH = Path(__file__).resolve().parents[1] / "research"
sys.path.insert(0, str(RESEARCH))
try:
    from collaboration import kitchen, view
finally:
    sys.path.pop(0)

BASE = kitchen.BASE


def changed(**values):
    state = dict(BASE)
    state.update({k.replace("_", "."): v for k, v in values.items()})
    return state


class Collect(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids, self.refs, self.tags = [], [], []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        a = dict(attrs)
        if "id" in a:
            self.ids.append(a["id"])
        if "for" in a:
            self.refs.append(a["for"])
        for key in ("aria-labelledby", "aria-describedby"):
            self.refs.extend(a.get(key, "").split())
        for value in a.values():
            self.refs.extend(re.findall(r"url\(#([^)]+)\)", value or ""))
        if a.get("href", "").startswith("#"):
            self.refs.append(a["href"][1:])

    handle_startendtag = handle_starttag


def parse(page):
    c = Collect()
    c.feed(page)
    return c


def section(page, heading):
    start = page.index(f">{heading}</h2>")
    end = page.find("</section>", start)
    return page[start:end]


class ViewTest(unittest.TestCase):
    def test_deterministic_across_processes_and_script_import(self):
        after = changed(Room_brightness=1.2, Key_glint=0.4)
        page = view.render(BASE, after)
        self.assertEqual(page, view.render(dict(BASE), dict(after)))
        code = ("import json,sys; sys.path.insert(0, sys.argv[1]); import view, kitchen; "
                "a=dict(kitchen.BASE); a.update(json.loads(sys.argv[2])); "
                "sys.stdout.buffer.write(view.render(kitchen.BASE, a).encode('utf-8'))")
        out = subprocess.run(
            [sys.executable, "-I", "-c", code, str(RESEARCH / "collaboration"),
             '{"Room.brightness": 1.2, "Key.glint": 0.4}'],
            capture_output=True, check=True, timeout=60).stdout.decode("utf-8")
        self.assertEqual(page, out)

    def test_standalone_offline(self):
        page = view.render(BASE, changed(WindowLight_warmth=0.7))
        self.assertTrue(page.startswith("<!DOCTYPE html>"))
        lowered = page.lower()
        for banned in ("<script", "http:", "https:", "@import", "<link", "<img", "<iframe", "src=", "\r"):
            self.assertNotIn(banned, lowered)
        self.assertEqual(re.findall(r"url\((?!#)", page), [])
        self.assertNotIn("on" + "click", lowered)

    def test_unique_ids_and_resolved_references(self):
        for after in (BASE, changed(Key_contrast=1.0, Key_glint=1.0, Room_tint=1.0)):
            c = parse(view.render(BASE, after))
            self.assertEqual(len(c.ids), len(set(c.ids)))
            self.assertTrue(c.refs)
            self.assertEqual(sorted(set(c.refs) - set(c.ids)), [])
            self.assertEqual(c.tags.count("svg"), 4)

    def test_every_setting_visibly_changes_the_drawing(self):
        tweaks = {"WindowLight.energy": 1.6, "WindowLight.warmth": 0.8, "Room.brightness": 0.6,
                  "Room.tint": 0.5, "Counter.roughness": 0.9, "Key.glint": 0.5, "Key.contrast": 0.5}
        self.assertEqual(set(tweaks), set(BASE))
        for eye in view.ORDER:
            base_svg = view.scene(BASE, eye, "x")
            for name, value in tweaks.items():
                with self.subTest(eye=eye, name=name):
                    self.assertNotEqual(base_svg, view.scene({**BASE, name: value}, eye, "x"))

    def test_specific_visual_cues(self):
        svg = lambda **kw: view.scene(changed(**kw), "sink", "x")
        self.assertIn('stdDeviation="1.7"', svg())  # 0.5 + 6 * 0.2
        self.assertIn('stdDeviation="6.5"', svg(Counter_roughness=1.0))
        self.assertIn('opacity="0.35"', svg())
        self.assertIn('opacity="0.7"', svg(WindowLight_energy=2.0))
        self.assertIn("#deeaff", svg())
        self.assertIn("#ffac40", svg(WindowLight_warmth=1.0))
        self.assertNotIn("#fffbe8", svg())
        self.assertIn("#fffbe8", svg(Key_glint=0.5))
        self.assertNotIn("#121214", svg())
        self.assertIn("#121214", svg(Key_contrast=0.5))
        self.assertNotIn("#6a3fa0", svg())
        self.assertIn("#6a3fa0", svg(Room_tint=0.5))

    def test_readings_follow_measure(self):
        after = changed(Room_brightness=1.2)
        page = view.render(BASE, after)
        before_html, after_html = section(page, "Before"), section(page, "After")
        m0, m1 = kitchen.measure(BASE), kitchen.measure(after)
        self.assertFalse(m0["sink"]["detected"])
        self.assertTrue(m1["sink"]["detected"])
        self.assertFalse(m1["door"]["detected"])
        self.assertIn("Hidden from guard", before_html)
        self.assertNotIn("Seen by guard", before_html)
        self.assertIn("Seen by guard", after_html)
        self.assertIn("Hidden from guard", after_html)
        for html, m in ((before_html, m0), (after_html, m1)):
            self.assertIn(f"Hall spill {view._fmt(m['next_room'])}", html)
            for eye in view.ORDER:
                self.assertIn(f"Key {view._fmt(m[eye]['key_visibility'])}", html)
                self.assertIn(f"Sign contrast {view._fmt(m[eye]['warning_contrast'])}", html)
        self.assertIn("Hall spill 0.60", after_html)

    def test_changed_values_table(self):
        page = view.render(BASE, changed(Room_brightness=1.2))
        table = page[page.index("<table"):page.index("</table>")]
        self.assertIn("<th scope=\"row\">Room.brightness</th><td class=\"num\">1.00</td>"
                      "<td class=\"num\">1.20</td>", table)
        self.assertIn("Sink eye: guard</th><td class=\"num\">Hidden</td><td class=\"num\">Seen</td>", table)
        self.assertNotIn("Key.glint", table)
        self.assertIn("No values changed.", view.render(BASE, BASE))
        self.assertNotIn("<table", view.render(BASE, BASE))

    def test_labels_switch_and_print(self):
        page = view.render(BASE, changed(Key_glint=0.3))
        self.assertEqual(page.count(">Before</h2>"), 1)
        self.assertEqual(page.count(">After</h2>"), 1)
        for word in ("Saved", "Proposed", "Baseline", "Preview"):
            self.assertNotIn(word, page)
        self.assertIn("Illustrative", page)
        self.assertEqual(page.count("<fieldset"), 2)
        self.assertEqual(page.count("<legend>Viewpoint</legend>"), 2)
        for prefix in "ba":
            radios = re.findall(rf'<input[^>]*name="{prefix}-eye"[^>]*>', page)
            self.assertEqual(len(radios), 2)
            self.assertEqual(sum(" checked" in r for r in radios), 1)
        self.assertIn(":focus-visible+.eye-label", page)
        self.assertIn(".eye-door:checked~.views .view-door", page)
        self.assertIn("@media print", page)
        self.assertIn(".view{display:block!important", page)

    def test_rejects_invalid_states(self):
        with self.assertRaises(ValueError):
            view.render(BASE, changed(Room_brightness=3.0))
        with self.assertRaises(ValueError):
            view.render({"Room.brightness": 1.0}, BASE)


if __name__ == "__main__":
    unittest.main()
