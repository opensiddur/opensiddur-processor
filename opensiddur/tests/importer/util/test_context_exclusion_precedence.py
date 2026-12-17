"""Explicit readings must survive the later contextual Name pass."""

import unittest
from unittest import mock

from lxml import etree

from opensiddur.importer.util import divine_name_contexts as contexts
from opensiddur.importer.util import divine_names as names

T = "http://www.tei-c.org/ns/1.0"
J = "http://jewishliturgy.org/ns/jlptei/2"
TEXT = "עושה חסד וְקֹנֵה הכל וזוכר חסד"
PATTERN = names.Pattern.parse("עושה חסד *וקנה* הכל")


class TestExplicitContextExclusions(unittest.TestCase):
    def setUp(self):
        row = (
            "he",
            "עושה חסד וְ",
            "קֹנֵה",
            "הכל וזוכר חסד",
            None,
            False,
            False,
            True,
            False,
        )
        row = tuple(
            contexts.normalized_map(v)[0] if isinstance(v, str) else v for v in row
        )
        self.rows = mock.patch.object(contexts, "CONTEXT_NAMES", (row,))
        self.rows.start()
        self.addCleanup(self.rows.stop)
        contexts.compiled_contexts.cache_clear()
        self.addCleanup(contexts.compiled_contexts.cache_clear)
        patch = mock.patch.object(
            names, "edition_exceptions", return_value={"own-edition": [PATTERN]}
        )
        patch.start()
        self.addCleanup(patch.stop)

    def paragraph(self, content=TEXT):
        return etree.fromstring(
            f'<p xmlns="{T}" xmlns:j="{J}" xml:lang="he">{content}</p>'
        )

    def target_marks(self, root):
        return [m for m in root.iter(names.DIVINE_NAME) if "ק" in "".join(m.itertext())]

    def test_edition_negative_is_not_readded_or_reported(self):
        root = self.paragraph()
        before = "".join(root.itertext())
        names.mark_divine_names(root, project="own-edition")
        self.assertEqual(self.target_marks(root), [])
        self.assertEqual(names.check(root, project="own-edition"), [])
        self.assertEqual(names.mark_divine_names(root, project="own-edition"), 0)
        self.assertEqual("".join(root.itertext()), before)

    def test_other_edition_keeps_same_pointed_positive_context(self):
        root = self.paragraph()
        names.mark_divine_names(root, project="other-edition")
        self.assertEqual(
            ["".join(m.itertext()) for m in self.target_marks(root)], ["קֹנֵה"]
        )

    def test_explicit_exception_across_split_word(self):
        root = self.paragraph(TEXT.replace("וְקֹנֵה", "<hi>וְקֹ</hi>נֵה"))
        before = "".join(root.itertext())
        names.mark_divine_names(root, exceptions=[PATTERN], project="other-edition")
        self.assertEqual(self.target_marks(root), [])
        self.assertEqual(
            names.check(root, exceptions=[PATTERN], project="other-edition"), []
        )
        self.assertEqual("".join(root.itertext()), before)

    def test_verse_exception_does_not_leak_to_neighboring_verse(self):
        v1, v2 = (
            "urn:x-opensiddur:text:bible:book/1/1",
            "urn:x-opensiddur:text:bible:book/1/2",
        )
        root = self.paragraph(
            f'<milestone unit="verse" corresp="{v1}"/>{TEXT} <milestone unit="verse" corresp="{v2}"/>{TEXT}'
        )
        names.mark_divine_names(
            root, verse_exceptions={v2: [PATTERN]}, project="other-edition"
        )
        self.assertEqual(len(self.target_marks(root)), 1)
        self.assertEqual(
            names.check(
                root, verse_exceptions={v2: [PATTERN]}, project="other-edition"
            ),
            [],
        )

    def test_offsets_survive_lexical_wrap_and_moved_tail(self):
        root = self.paragraph("אֱלֹהִים " + TEXT)
        before = "".join(root.itertext())
        names.mark_divine_names(root, project="own-edition")
        self.assertEqual(self.target_marks(root), [])
        self.assertEqual(len(list(root.iter(names.DIVINE_NAME))), 1)
        self.assertEqual("".join(root.itertext()), before)

    def test_excluded_manual_core_cannot_be_expanded_or_lose_its_id(self):
        root = etree.fromstring(
            f'<p xmlns="{T}" xmlns:j="{J}" xml:lang="en">'
            '<j:divineName xml:id="keep">Master</j:divineName> of Mercy</p>'
        )
        row = ("en", "", "Master of Mercy", "", None, True, True)
        with (
            mock.patch.object(contexts, "CONTEXT_NAMES", (row,)),
            mock.patch.object(
                names,
                "edition_exceptions",
                return_value={
                    "own-edition": [names.Pattern.parse("*Master* of Mercy")]
                },
            ),
        ):
            contexts.compiled_contexts.cache_clear()
            names.mark_divine_names(root, project="own-edition")
            self.assertEqual(names.check(root, project="own-edition"), [])
        mark = next(root.iter(names.DIVINE_NAME))
        self.assertEqual(mark.text, "Master")
        self.assertEqual(mark.get("{http://www.w3.org/XML/1998/namespace}id"), "keep")
        self.assertEqual("".join(root.itertext()), "Master of Mercy")

    def test_existing_manual_mark_is_preserved(self):
        root = self.paragraph(TEXT.replace("קֹנֵה", "<j:divineName>קֹנֵה</j:divineName>"))
        names.mark_divine_names(root, project="own-edition")
        self.assertEqual(len(self.target_marks(root)), 1)


if __name__ == "__main__":
    unittest.main()
