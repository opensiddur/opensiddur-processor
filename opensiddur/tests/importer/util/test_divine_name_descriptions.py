"""A title is marked where it is a name of God or an address, not where it describes one."""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from lxml import etree

from opensiddur.importer.util import divine_names
from opensiddur.importer.util.divine_names import (
    DIVINE_NAME,
    check,
    main,
    mark_divine_names,
)

T = "http://www.tei-c.org/ns/1.0"
J = "http://jewishliturgy.org/ns/jlptei/2"


class DescriptionTestCase(unittest.TestCase):
    def marked(self, body: str, lang: str = "en") -> list[str]:
        """The names marked in ``body``, whose words must not change, and which the check
        must then accept."""
        root = etree.fromstring(
            f'<div xmlns="{T}" xmlns:j="{J}" xml:lang="{lang}">{body}</div>'
        )
        words = "".join(root.itertext())
        mark_divine_names(root)
        self.assertEqual("".join(root.itertext()), words)
        self.assertEqual(check(root), [])
        return ["".join(n.itertext()) for n in root.iter(DIVINE_NAME)]

    def assert_marked(self, cases: dict[str, list[str]]) -> None:
        for text, names in cases.items():
            with self.subTest(text=text):
                self.assertEqual(self.marked(f"<p>{text}</p>"), names)


class TitleAsNameTests(DescriptionTestCase):
    def test_subject_or_object(self):
        self.assert_marked(
            {
                "They were endowed by their Creator with rights.": ["Creator"],
                "To express the greatness of the Creator.": ["Creator"],
                "Blessed is the Creator of all.": ["Creator"],
                "Praise the Holy One of Israel.": ["Holy One"],
            }
        )

    def test_address(self):
        self.assert_marked(
            {
                "O my Creator, hear.": ["Creator"],
                "I bless You, Holy One, for this day.": ["Holy One"],
                "Master of the Universe, grant me peace.": ["Master of the Universe"],
            }
        )

    def test_clause_after_as(self):
        self.assert_marked({"Do it as the Creator has commanded.": ["Creator"]})

    def test_comparison_and_prayer_to(self):
        self.assert_marked({"Their rock is not as our Rock.": ["Rock"]})

    def test_translation_beside_the_hebrew_name(self):
        self.assertEqual(
            self.marked("<p>רבונו של עולם<lb/>Master of the Universe,<lb/>hear me</p>")[
                -1
            ],
            "Master of the Universe",
        )


class TitleAsDescriptionTests(DescriptionTestCase):
    def test_apposition(self):
        self.assert_marked(
            {
                "I call, Lord, my Rock.": ["Lord"],
                "Hear, Lord, my Rock and my Redeemer.": ["Lord"],
                "Blessed is the Lord our God, King of the universe, Creator of all.": [
                    "Lord",
                    "God",
                ],
            }
        )

    def test_predicate(self):
        self.assert_marked(
            {
                "You are the Creator of all.": [],
                "Lord, You are our Father, our King, our Creator.": ["Lord"],
                "Know that he is God, he the Maker, he the Creator.": ["God"],
                "He is my Maker.": [],
            }
        )

    def test_acknowledged_as(self):
        self.assert_marked({"We acknowledge Him as our Creator.": []})

    def test_run_goes_on_across_lines_but_not_into_the_next_paragraph(self):
        self.assertEqual(
            self.marked("<lg><l>Hear me, Lord,</l><l>my Rock, my Maker.</l></lg>"),
            ["Lord"],
        )
        self.assertEqual(
            self.marked("<p>Hear me, Lord,</p><p>my Rock, be near.</p>"),
            ["Lord", "Rock"],
        )

    def test_name_marked_by_the_author_is_described(self):
        self.assertEqual(
            self.marked(
                "<p>Hear me, <j:divineName>Dweller</j:divineName>, my Rock.</p>"
            ),
            ["Dweller"],
        )


class NotATitleOfGodTests(DescriptionTestCase):
    def test_hymn_and_cause_of_peace(self):
        self.assert_marked(
            {
                "We sing “Rock of Ages” tonight.": [],
                "Long Involved in the Cause of Peace": [],
                "The Cause is good to all.": ["Cause"],
            }
        )


class AcrosticLetterTests(DescriptionTestCase):
    def test_letter_that_is_a_prefix_of_the_name(self):
        for word, names in (
            ('<seg type="acrostic">הָ</seg>אֵל הַגָּדוֹל', ["אֵל"]),
            ('<seg type="acrostic">בַּ</seg>יהוה תִּתְהַלֵּל', ["יהוה"]),
            ('<seg type="acrostic">גּ</seg>וֹאֵל חָזָק', []),
            ('<seg type="acrostic">חַ</seg>יֵּי עוֹלָם', []),
        ):
            with self.subTest(word=word):
                self.assertEqual(self.marked(f"<l>{word}</l>", "he"), names)


class ProjectOfTheCheckedFileTests(unittest.TestCase):
    def test_project_is_the_directory_with_the_index(self):
        """A decision reviewed for one project holds when its files are checked, though
        their headers do not name the project."""
        seen = []

        def record(root, **kwargs):
            seen.append(kwargs.get("project"))
            return []

        with tempfile.TemporaryDirectory() as directory:
            book = Path(directory) / "book-author-1900-en"
            loose = Path(directory) / "loose"
            for folder in (book, loose):
                folder.mkdir()
                (folder / "prayer.xml").write_text(f'<TEI xmlns="{T}"/>')
            (book / "index.xml").write_text(f'<TEI xmlns="{T}"/>')
            with (
                patch.object(divine_names, "check", record),
                contextlib.redirect_stdout(io.StringIO()),
                contextlib.redirect_stderr(io.StringIO()),
            ):
                self.assertEqual(main([str(book / "prayer.xml")]), 0)
                self.assertEqual(main([str(loose / "prayer.xml")]), 0)
        self.assertEqual(seen, ["book-author-1900-en", None])


if __name__ == "__main__":
    unittest.main()
