import tempfile
import unittest
from pathlib import Path

from opensiddur.importer.opensiddur_org.divine_names import (
    MarkFix,
    MarkFixError,
    fix_marks,
    mark_post_document,
    unused_fixes,
)
from opensiddur.importer.opensiddur_org.ligatures import LigatureError
from opensiddur.importer.opensiddur_org.post_decisions import load_post_decisions

DOC = (
    '<tei:TEI xmlns:tei="http://www.tei-c.org/ns/1.0" '
    'xmlns:j="http://jewishliturgy.org/ns/jlptei/2" xml:lang="{lang}">'
    "<tei:text><tei:body><tei:p>{body}</tei:p></tei:body></tei:text></tei:TEI>"
)


def body(document: str) -> str:
    return document[document.index("<tei:p>") + 7 : document.index("</tei:p>")]


class TestFixMarks(unittest.TestCase):
    def test_a_mark_is_narrowed_to_its_names(self):
        doc = DOC.format(
            lang="en",
            body="<j:divineName>Thus the Cause gave Their voice</j:divineName> loud",
        )
        fixed = fix_marks(
            doc, (MarkFix("Thus the Cause gave Their voice", ("the Cause",)),)
        )
        self.assertEqual(
            body(fixed),
            "Thus <j:divineName>the Cause</j:divineName> gave Their voice loud",
        )

    def test_a_mark_with_several_names_and_one_with_none(self):
        doc = DOC.format(
            lang="en",
            body="<j:divineName>CAUSE of Forces, Deity</j:divineName>; "
            "<j:divineName>from darkness to light</j:divineName>",
        )
        fixes = (
            MarkFix("CAUSE of Forces, Deity", ("CAUSE of Forces", "Deity")),
            MarkFix("from darkness to light"),
        )
        self.assertEqual(
            body(fix_marks(doc, fixes)),
            "<j:divineName>CAUSE of Forces</j:divineName>, "
            "<j:divineName>Deity</j:divineName>; from darkness to light",
        )

    def test_a_name_not_in_the_mark_is_an_error(self):
        doc = DOC.format(lang="en", body="<j:divineName>the One above</j:divineName>")
        with self.assertRaises(MarkFixError):
            fix_marks(doc, (MarkFix("the One above", ("the Cause",)),))

    def test_a_mark_with_an_escaped_character(self):
        doc = DOC.format(
            lang="en", body="<j:divineName>the Good One&gt;s apply peace</j:divineName>"
        )
        fixed = fix_marks(
            doc, (MarkFix("the Good One>s apply peace", ("the Good One",)),)
        )
        self.assertEqual(
            body(fixed), "<j:divineName>the Good One</j:divineName>&gt;s apply peace"
        )

    def test_a_mark_holding_marks(self):
        doc = DOC.format(
            lang="en",
            body="<j:divineName>“return to your <j:divineName>Parent</j:divineName> and "
            "praise <j:divineName>Them</j:divineName>!”</j:divineName>",
        )
        fix = MarkFix("“return to your Parent and praise Them!”", ("Parent",))
        self.assertEqual(unused_fixes(doc, (fix,)), [])
        self.assertEqual(
            body(fix_marks(doc, (fix,))),
            "“return to your <j:divineName>Parent</j:divineName> and praise Them!”",
        )

    def test_context_picks_the_mark(self):
        doc = DOC.format(
            lang="en",
            body="<j:divineName>One</j:divineName> is near; Hashem is "
            "<j:divineName>One</j:divineName>!",
        )
        fix = MarkFix("One", before="is ")
        self.assertEqual(
            body(fix_marks(doc, (fix,))),
            "<j:divineName>One</j:divineName> is near; Hashem is One!",
        )

    def test_a_fix_reaches_a_nested_mark_and_skips_empty_ones(self):
        doc = DOC.format(
            lang="en",
            body="<j:divineName/>Hashem is <j:divineName>one</j:divineName> and "
            "<j:divineName>Name is <j:divineName>one</j:divineName>.</j:divineName>",
        )
        fixes = (MarkFix("one"), MarkFix("Name is one.", ("Name",)))
        self.assertEqual(unused_fixes(doc, fixes), [])
        self.assertEqual(
            body(fix_marks(doc, fixes)),
            "<j:divineName/>Hashem is one and <j:divineName>Name</j:divineName> is one.",
        )

    def test_names_are_whole_words_and_may_hold_entities(self):
        doc = DOC.format(
            lang="en",
            body="<j:divineName>Someone, Mercy &amp; Grace, One</j:divineName>",
        )
        fix = MarkFix("Someone, Mercy & Grace, One", ("Mercy & Grace", "One"))
        self.assertEqual(
            body(fix_marks(doc, (fix,))),
            "Someone, <j:divineName>Mercy &amp; Grace</j:divineName>, "
            "<j:divineName>One</j:divineName>",
        )

    def test_unused_fixes(self):
        doc = DOC.format(lang="en", body="<j:divineName>God</j:divineName>")
        fixes = (MarkFix("God", ("God",)), MarkFix("not here"))
        self.assertEqual(unused_fixes(doc, fixes), [fixes[1]])


class TestMarkPostDocument(unittest.TestCase):
    def test_pronouns_off_names_on(self):
        doc = DOC.format(
            lang="en",
            body="<j:divineName>He</j:divineName> is <j:divineName>the Cause</j:divineName>"
            " and God",
        )
        self.assertEqual(
            body(mark_post_document(doc)),
            "He is <j:divineName>the Cause</j:divineName> and "
            "<j:divineName>God</j:divineName>",
        )

    def test_author_epithets_are_kept(self):
        doc = DOC.format(lang="en", body="the <j:divineName>Presence</j:divineName>")
        self.assertIn(
            "<j:divineName>Presence</j:divineName>", body(mark_post_document(doc))
        )

    def test_hebrew_names_and_ligatures(self):
        doc = DOC.format(lang="he", body="הוֹדוּ לַײָ כִּי טוֹב")
        self.assertEqual(
            body(mark_post_document(doc)),
            "הוֹדוּ לַ<j:divineName>ייָ</j:divineName> כִּי טוֹב",
        )

    def test_yiddish_keeps_its_ligatures(self):
        doc = DOC.format(lang="yi", body="ײִדיש")
        self.assertIn("ײ", body(mark_post_document(doc)))

    def test_only_a_ligature_that_hides_a_name_is_spelled(self):
        # \u05dc\u05b7\u05f2\u05b8 is the name; Yiddish labelled Hebrew is not respelled but
        # refused, until a decision says what it is (ligatures.py).
        doc = DOC.format(lang="he", body="\u05dc\u05b7\u05f2\u05b8")
        self.assertEqual(
            body(mark_post_document(doc)),
            "\u05dc\u05b7<j:divineName>\u05d9\u05d9\u05b8</j:divineName>",
        )
        doc = DOC.format(
            lang="he",
            body="\u05d2\u05e2\u05f0\u05d0\u05b8\u05e8\u05e2\u05df \u05dc\u05b7\u05f2\u05b8",
        )
        with self.assertRaises(LigatureError):
            mark_post_document(doc)

    def test_circumlocutions_are_typed(self):
        doc = DOC.format(lang="en", body="<j:divineName>Hashem</j:divineName>")
        self.assertEqual(
            body(mark_post_document(doc)),
            '<j:divineName type="circumlocution">Hashem</j:divineName>',
        )


class TestDecisions(unittest.TestCase):
    def test_divine_name_marks_load(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "decisions.yaml"
            path.write_text(
                "divine_name_marks:\n"
                "  12:\n"
                "    - marked: 'Thus  the Cause gave'\n"
                "      names: [the Cause]\n"
                "    - marked: from darkness to light\n",
                encoding="utf-8",
            )
            decisions = load_post_decisions(path)
        self.assertEqual(
            decisions.divine_name_marks[12],
            (
                MarkFix("Thus the Cause gave", ("the Cause",)),
                MarkFix("from darkness to light"),
            ),
        )


if __name__ == "__main__":
    unittest.main()
