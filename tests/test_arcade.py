"""Offline unit tests and an optional full pass over the pinned metadata cache."""

import io
import hashlib
import tempfile
import runpy
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from zipfile import ZipFile

import gamedev
import vocabulary


# The existing research.py module shares the directory's name.
arcade = SimpleNamespace(**runpy.run_path(str(Path(__file__).resolve().parents[1] / "research/arcade.py")))
GENRE = "Maze / Collect"
FIXTURE = """
<machine name="maze">
  <description>Sample Maze (revision 2)</description>
  <manufacturer>Example</manufacturer><year>1983</year>
  <rom status="good"/>
  <driver status="good" emulation="good"/>
  <display type="raster" width="256" height="224" rotate="270" refresh="60.606061"/>
  <sound channels="1"/>
  <input players="2" coins="3">
    <control player="1" type="joy" buttons="1" ways="4"/>
    <control player="2" type="joy" buttons="5" ways="8"/>
  </input>
  <dipswitch name="Lives">
    <dipvalue name="3" default="yes"/><dipvalue name="5"/>
  </dipswitch>
  <dipswitch name="Demo Sounds">
    <dipvalue name="Off"/><dipvalue name="On" default="yes"/>
  </dipswitch>
</machine>"""


def records(machines=FIXTURE):
    xml = f'<mame build="0.289 (mame0289)">{machines}</mame>'
    return list(arcade.observations(io.StringIO(xml), {"maze": GENRE, "other": GENRE}))


class ArcadeTest(unittest.TestCase):
    def test_filter_uses_only_category_section(self):
        text = "[Category]\nmaze=Maze / Collect\n[VerAdded]\nmaze=0.29\n"
        self.assertEqual(arcade.categories(text), {"maze": GENRE})
        m = ET.fromstring(FIXTURE)
        self.assertTrue(arcade.eligible(m, GENRE))
        for genre in ("", "System / Device", "Gambling / Cards", "Sports / Horse Racing",
                      "Sports / Cards", "Medal Game / Soccer", "Puzzle / Drop * Mature *"):
            with self.subTest(genre=genre):
                self.assertFalse(arcade.eligible(m, genre))

    def test_machine_exclusions(self):
        for key, value in (("cloneof", "parent"), ("runnable", "no"), ("isbios", "yes"),
                           ("isdevice", "yes"), ("ismechanical", "yes")):
            m = ET.fromstring(FIXTURE)
            m.set(key, value)
            self.assertFalse(arcade.eligible(m, GENRE), key)
        for old, new in (
            ("<driver ", '<driver unofficial="yes" '),
            ("<driver ", '<driver incomplete="yes" '),
            ('emulation="good"', 'emulation="preliminary"'),
            ('driver status="good"', 'driver status="imperfect"'),
            ('rom status="good"', 'rom status="nodump"'),
            ("<rom ", '<disk status="baddump"/><rom '),
            ("revision 2", "bootleg"), ("revision 2", "prototype"),
            ("<input ", "<softwarelist/><input "), ('coins="3"', ""),
            ('type="joy"', 'type="gambling"'), ("Lives", "Ticket Payout"),
            ("<display ", "<display/><display "), ('type="raster"', 'type="vector"'),
        ):
            with self.subTest(replacement=new):
                self.assertEqual(records(FIXTURE.replace(old, new)), [])

    def test_precise_scope_and_unique_title(self):
        other = FIXTURE.replace('name="maze"', 'name="other"').replace("revision 2", "Europe")
        rows = records(FIXTURE + other)
        self.assertEqual(len(rows), 10)
        for term, game, url, locator, kind, fact in rows:
            self.assertEqual(game, "Sample Maze (revision 2)")
            self.assertEqual(url, arcade.MAME)
            self.assertEqual(kind, "implementation")
            self.assertIn("MAME 0.289 emulation, mame0289.xml, machine[@name='maze']/", locator)
            self.assertIn("MAME", fact)
            self.assertNotIn("simultaneous", fact)
        facts = {r[0]: r[5] for r in rows}
        self.assertIn("4-way", facts["Arcade control layout"])
        self.assertNotIn("8-way", facts["Arcade control layout"])
        self.assertIn("to 1 on", facts["Arcade button inputs"])
        self.assertIn("256 × 224", facts["Visible raster size"])
        self.assertIn("270°", facts["Display rotation"])
        self.assertIn("60.606061 Hz", facts["Display refresh rate"])
        self.assertIn("‘3’ by default", facts["Starting lives setting"])
        self.assertIn("‘5’", facts["Starting lives setting"])
        self.assertIn("‘On’ by default", facts["Attract mode audio"])

    def test_single_player_without_explicit_number_or_buttons(self):
        machine = ET.fromstring(FIXTURE)
        inputs = machine.find("input")
        inputs.set("players", "1")
        inputs.remove(inputs.findall("control")[1])
        inputs.find("control").attrib = {"type": "doublejoy", "ways": "4", "ways2": "8"}
        facts = {term: fact for term, _, fact in arcade.hardware(machine)}
        self.assertIn("4-way / 8-way", facts["Arcade control layout"])
        self.assertNotIn("Arcade button inputs", facts)

    def test_ambiguous_dips_are_not_reported(self):
        for old, new in (
            ('name="3" default="yes"', 'name="3"'),
            ('name="5"', 'name="5" default="yes"'),
            ('name="5"', 'name="3"'),
            ('name="5"', 'name="Unknown"'),
            ('name="5"/>', 'name="5"><condition/></dipvalue>'),
            ('name="Lives">', 'name="Lives"><condition/>'),
            ('name="Lives">', 'name="Lives"/><dipswitch name="Lives">'),
        ):
            with self.subTest(replacement=new):
                m = ET.fromstring(FIXTURE.replace(old, new))
                self.assertEqual([s[0] for s in arcade.settings(m)], ["Attract mode audio"])
                self.assertEqual(records(ET.tostring(m, encoding="unicode")), [])

    def test_source_requires_explicit_fetch_and_checks_hash(self):
        with mock.patch("urllib.request.urlopen", return_value=io.BytesIO(b"corrupt")) as get:
            with mock.patch.object(Path, "exists", return_value=False):
                with self.assertRaises(FileNotFoundError):
                    arcade.source(arcade.MAME, arcade.RUN, False)
                get.assert_not_called()
                with self.assertRaisesRegex(ValueError, "SHA-256"):
                    arcade.source(arcade.MAME, arcade.RUN, True)
            get.assert_called_once()
        with mock.patch.object(Path, "exists", return_value=True), \
                mock.patch.object(Path, "read_bytes", return_value=b"stale"):
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                arcade.source(arcade.CATVER, arcade.RUN, False)

    def test_output_is_atomic_and_rejects_shared_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            original = Path(tmp) / "original"
            original.write_bytes(b"unchanged")
            output = Path(tmp) / "observations.tsv"
            output.hardlink_to(original)
            with self.assertRaisesRegex(ValueError, "Unsafe"):
                arcade.write_tsv(output, [("valid",)])
            output.unlink()
            arcade.write_tsv(output, [("first",)])
            with self.assertRaises(ValueError):
                arcade.write_tsv(output, [("second",), ("",)])
            self.assertEqual(output.read_bytes(), b"first\n")
            self.assertEqual(original.read_bytes(), b"unchanged")

    def test_reparse_parent_and_unsafe_source_are_rejected_before_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve()
            source = folder / "catver.ini"
            source.write_bytes(b"unverified")
            original = Path.lstat
            for unsafe in (folder, source):
                def info(path):
                    if path == unsafe:
                        return SimpleNamespace(st_mode=original(path).st_mode, st_nlink=1,
                                               st_reparse_tag=0xA0000003)
                    return original(path)
                with mock.patch.object(Path, "lstat", info), mock.patch.object(Path, "read_bytes") as read:
                    with self.assertRaisesRegex(ValueError, "research"):
                        arcade.source(arcade.CATVER, folder, False)
                    read.assert_not_called()

    def test_replacing_cache_cannot_change_verified_input(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "catver.ini"
            path.write_bytes(b"verified")
            digest = hashlib.sha256(b"verified").hexdigest()
            with mock.patch.dict(arcade.PINS, {arcade.CATVER: digest}):
                payload = arcade.source(arcade.CATVER, path.parent, False)
                path.write_bytes(b"unexpected replacement")
                self.assertEqual(payload.decode("utf-8-sig"), "verified")

    def test_vocabulary_rows(self):
        names = {row[0] for row in arcade.TERMS}
        self.assertEqual(len(names), len(arcade.TERMS))
        problems = []
        for row in arcade.TERMS:
            vocabulary._read_row("| " + " | ".join(row) + " |", row[0], problems, complete=True)
            self.assertIn(row[-1], names - {row[0]})
        self.assertFalse(problems, problems)

    @unittest.skipUnless(all((arcade.RUN / url.rsplit("/", 1)[1]).is_file() for url in arcade.PINS),
                         "Run python -B research/arcade.py --fetch for the metadata integration test")
    def test_pinned_metadata(self):
        text = arcade.source(arcade.CATVER, arcade.RUN, False).decode('utf-8-sig')
        with ZipFile(io.BytesIO(arcade.source(arcade.MAME, arcade.RUN, False))) as archive, \
                archive.open(arcade.XML) as stream:
            rows = list(arcade.observations(stream, arcade.categories(text)))
        self.assertEqual(len(rows), 14964)
        self.assertEqual(len({gamedev._joined(row[1]) for row in rows}), 1236)
        self.assertEqual(len({row[:2] for row in rows}), len(rows))
        self.assertEqual({row[0] for row in rows}, {row[0] for row in arcade.TERMS})
        dkong = {row[0]: row[-1] for row in rows if "machine[@name='dkong']" in row[3]}
        self.assertIn("256 × 224", dkong["Visible raster size"])
        self.assertIn("4-way", dkong["Arcade control layout"])
        self.assertIn("‘7000’ by default", dkong["Bonus life setting"])
        self.assertIn("60.606061 Hz", dkong["Display refresh rate"])
