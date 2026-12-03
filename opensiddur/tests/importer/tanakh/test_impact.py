import tempfile
import unittest
from pathlib import Path

from opensiddur.importer.tanakh.impact import (
    boundary_impacts,
    changed_chapters,
    verse_spans,
)

U = "urn:x-opensiddur:text:bible:genesis/1/"
P = "tanakh-jps-1917-en"


class TestImpact(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / P).mkdir()
        (self.root / "reader").mkdir()

    def write(self, path, body):
        path.write_text(
            f'<TEI xmlns="http://www.tei-c.org/ns/1.0" xmlns:j="http://jewishliturgy.org/ns/jlptei/2">{body}</TEI>'
        )

    def test_spans_preserve_pointing_nested_text_and_ignore_notes(self):
        self.write(
            self.root / P / "genesis.xml",
            f'<text><p><milestone unit="verse" corresp="{U}1"/>אֲ <hi>ב</hi><note>not verse text</note> ג<lb/> ד<milestone unit="verse" corresp="{U}2"/> next</p></text>',
        )
        self.assertEqual(
            verse_spans(self.root / P), {U + "1": "אֲ ב ג ד", U + "2": "next"}
        )

    def test_changed_count_only_marks_changed_spans(self):
        chapters, affected = changed_chapters(
            {U + "1": "a", U + "2": "b"}, {U + "1": "a", U + "2": "b c", U + "3": "d"}
        )
        self.assertEqual(chapters[0]["before"], 2)
        self.assertEqual(chapters[0]["after"], 3)
        self.assertEqual(affected, {U + "2", U + "3"})
        self.assertEqual(
            changed_chapters({U + "1": "a"}, {U + "1": "typo corrected"}), ([], set())
        )

    def impacts(self, target, end="", affected=None):
        attr = f' targetEnd="{end}"' if end else ""
        self.write(
            self.root / "reader" / "read.xml",
            f'<text><j:transclude target="{target}"{attr}/></text>',
        )
        return boundary_impacts(self.root, {P: affected or {U + "2"}})

    def test_single_boundary_and_interior(self):
        self.assertTrue(self.impacts(U + "2"))
        self.assertTrue(self.impacts(U + "1", U + "2"))
        self.assertFalse(self.impacts(U + "1", U + "3"))
        self.assertFalse(self.impacts(U + "1-3"))
        self.assertTrue(self.impacts(U + "1-2"))

    def test_qualifiers_subverses_and_cross_chapter_ranges(self):
        self.assertFalse(self.impacts(U + "2@another-edition"))
        self.assertTrue(self.impacts(U + "2/a@" + P))
        self.assertTrue(self.impacts(U + "2-2/3@" + P))
        self.assertFalse(self.impacts(U + "1@" + P))

    def test_fragment_and_uncertain_fragment(self):
        self.write(
            self.root / P / "genesis.xml",
            f'<text><p><milestone xml:id="verse" unit="verse" corresp="{U}2"/>a</p><p xml:id="unknown">b</p></text>',
        )
        self.assertTrue(self.impacts(f"/{P}/genesis#verse"))
        self.assertEqual(
            self.impacts(f"/{P}/genesis#unknown")[0]["reason"],
            "uncertain fragment boundary",
        )

    def test_insertion_deletion_split_merge_shift(self):
        old = {U + "1": "one", U + "2": "two", U + "3": "three"}
        for new in (
            {U + "1": "one", U + "2": "two three"},
            {U + "1": "one", U + "2": "t", U + "3": "wo", U + "4": "three"},
            {U + "1": "new", U + "2": "one", U + "3": "two", U + "4": "three"},
        ):
            with self.subTest(new=new):
                _, affected = changed_chapters(old, new)
                self.assertTrue(affected)
                self.assertTrue(self.impacts(U + "2", affected=affected))

    def test_range_end_inherits_start_edition(self):
        self.assertFalse(self.impacts(U + "1@another-edition", U + "2"))
        self.assertTrue(self.impacts(U + "1@" + P, U + "2"))
        self.assertFalse(self.impacts("/another-edition/genesis#verse", U + "2"))

    def test_moved_subverse_boundary_marks_containing_verse(self):
        path = self.root / P / "genesis.xml"
        self.write(
            path,
            f'<text><p><milestone unit="verse" corresp="{U}1"/>abc<milestone unit="half-verse" corresp="{U}1/b"/>def</p></text>',
        )
        before = verse_spans(self.root / P)
        self.write(
            path,
            f'<text><p><milestone unit="verse" corresp="{U}1"/>ab<milestone unit="half-verse" corresp="{U}1/b"/>cdef<milestone unit="verse" corresp="{U}2"/>new</p></text>',
        )
        _, affected = changed_chapters(before, verse_spans(self.root / P))
        self.assertIn(U + "1", affected)
        self.assertTrue(self.impacts(U + "1/b", affected=affected))
