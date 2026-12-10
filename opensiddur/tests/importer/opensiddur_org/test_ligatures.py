import tempfile
import unittest
from pathlib import Path

from lxml import etree

from opensiddur.importer.opensiddur_org.divine_names import mark_post_document
from opensiddur.importer.opensiddur_org.ligatures import (
    LigatureDecision,
    LigatureError,
    apply_decisions,
    check,
    ligatures_belong,
    spell,
)
from opensiddur.importer.opensiddur_org.post_decisions import load_post_decisions

NS = (
    'xmlns:tei="http://www.tei-c.org/ns/1.0" '
    'xmlns:j="http://jewishliturgy.org/ns/jlptei/2"'
)


def doc(body: str, lang: str = "he", title: str = "t") -> str:
    return (
        f'<tei:TEI {NS} xml:lang="{lang}"><tei:teiHeader><tei:title>{title}</tei:title>'
        f"</tei:teiHeader><tei:text><tei:body>{body}</tei:body></tei:text></tei:TEI>"
    )


def root(xml: str):
    return etree.fromstring(xml.encode())


def body(xml: str) -> str:
    return xml[xml.index("<tei:body>") + 10 : xml.index("</tei:body>")]


class TestLigaturesBelong(unittest.TestCase):
    def test_yiddish_and_other_hebrew_script_languages(self):
        for lang in ("yi", "eo-Hebr", "itk", "lad", "art-Hebr", "art-hebr", "yi-US"):
            self.assertTrue(ligatures_belong(lang), lang)

    def test_hebrew_aramaic_and_other_scripts(self):
        for lang in ("he", "arc", "jpa", "en", "it", "non", ""):
            self.assertFalse(ligatures_belong(lang), lang)


class TestSpell(unittest.TestCase):
    def test_each_ligature_is_two_letters(self):
        self.assertEqual(
            spell("װאש ױ ײ ײַ"),
            "וואש וי יי ייַ",
        )


class TestCheck(unittest.TestCase):
    def test_a_ligature_in_hebrew_is_found_in_the_header_too(self):
        found = check(root(doc("<tei:p>שלום</tei:p>", title="בװאשינגטון")))
        self.assertEqual(found, ["he: בװאשינגטון"])

    def test_yiddish_is_not_found(self):
        xml = doc('<tei:p xml:lang="yi">װאָס</tei:p>')
        self.assertEqual(check(root(xml)), [])

    def test_hebrew_letters_in_english(self):
        found = check(root(doc("<tei:p>Decease (יאָרצײַט)</tei:p>", lang="en")))
        self.assertEqual(found, ["en: Decease (יאָרצײַט)"])


class TestApplyDecisions(unittest.TestCase):
    def apply(self, xml: str, *decisions: LigatureDecision) -> str:
        r = root(xml)
        apply_decisions(r, decisions)
        return etree.tostring(r, encoding="unicode")

    def test_spell(self):
        out = self.apply(
            doc("<tei:p>השלום בװאשינגטון</tei:p>"),
            LigatureDecision("בװאשינגטון", spell=True),
        )
        self.assertEqual(body(out), "<tei:p>השלום בוואשינגטון</tei:p>")

    def test_the_element_the_text_is_all_of(self):
        out = self.apply(
            doc("<tei:l>מיר װעלן בענטשן</tei:l><tei:l>ברוך</tei:l>"),
            LigatureDecision("מיר װעלן בענטשן", lang="yi"),
        )
        self.assertEqual(
            body(out),
            '<tei:l xml:lang="yi">מיר װעלן בענטשן</tei:l><tei:l>ברוך</tei:l>',
        )

    def test_part_of_an_element_is_a_seg(self):
        out = self.apply(
            doc("<tei:p>בשם “די צװײטע װעלט מלחמה” ועוד</tei:p>"),
            LigatureDecision("די צװײטע װעלט מלחמה", lang="yi"),
        )
        self.assertEqual(
            body(out),
            '<tei:p>בשם “<tei:seg xml:lang="yi">די צװײטע װעלט מלחמה</tei:seg>” ועוד</tei:p>',
        )

    def test_part_of_a_tail(self):
        out = self.apply(
            doc("<tei:p><tei:anchor/>בשם װעלט ועוד</tei:p>"),
            LigatureDecision("װעלט", lang="yi"),
        )
        self.assertEqual(
            body(out),
            '<tei:p><tei:anchor/>בשם <tei:seg xml:lang="yi">װעלט</tei:seg> ועוד</tei:p>',
        )

    def test_scope(self):
        out = self.apply(
            doc(
                '<tei:lg xml:lang="he"><tei:l>א</tei:l><tei:l>דער טרױער</tei:l></tei:lg>',
                lang="yi",
            ),
            LigatureDecision("דער טרױער", lang="yi", scope="lg"),
        )
        # The stanza takes the document's language, so it says none of its own.
        self.assertEqual(
            body(out), "<tei:lg><tei:l>א</tei:l><tei:l>דער טרױער</tei:l></tei:lg>"
        )

    def test_spell_and_lang(self):
        out = self.apply(
            doc("<tei:p>for (אַהֲרֹן בֶּן אײדרען)</tei:p>", lang="en"),
            LigatureDecision("אַהֲרֹן בֶּן אײדרען", lang="he", spell=True),
        )
        self.assertEqual(
            body(out),
            '<tei:p>for (<tei:seg xml:lang="he">אַהֲרֹן בֶּן איידרען</tei:seg>)</tei:p>',
        )

    def test_a_scope_the_text_is_not_in_falls_back(self):
        out = self.apply(
            doc("<tei:l>לאָמיר פֿאַרלױבן</tei:l>", title="לאָמיר פֿאַרלױבן"),
            LigatureDecision("לאָמיר פֿאַרלױבן", lang="yi", scope="lg"),
        )
        self.assertIn('<tei:title xml:lang="yi">', out)
        self.assertIn('<tei:l xml:lang="yi">', out)

    def test_header_title(self):
        out = self.apply(
            doc("<tei:p>א</tei:p>", title="בּױגעזאנג"),
            LigatureDecision("בּױגעזאנג", lang="yi"),
        )
        self.assertIn('<tei:title xml:lang="yi">בּױגעזאנג</tei:title>', out)

    def test_every_occurrence_in_a_string(self):
        out = self.apply(
            doc("<tei:p>(יאָרצײַט) and יאָרצײַט</tei:p>", lang="en"),
            LigatureDecision("יאָרצײַט", lang="yi"),
        )
        self.assertEqual(out.count('<tei:seg xml:lang="yi">יאָרצײַט</tei:seg>'), 2)
        self.assertEqual(check(root(out)), [])

    def test_a_scope_is_decided_first_whatever_the_order(self):
        xml = doc("<tei:lg><tei:l>שטעה אױף</tei:l><tei:l>שְׁמַע יִשְׂרָאֵל</tei:l></tei:lg>")
        line = LigatureDecision("שְׁמַע יִשְׂרָאֵל", lang="he")
        stanza = LigatureDecision("שטעה אױף", lang="yi", scope="lg")
        for decisions in ((line, stanza), (stanza, line)):
            self.assertIn(
                '<tei:lg xml:lang="yi"><tei:l>שטעה אױף</tei:l>'
                '<tei:l xml:lang="he">שְׁמַע יִשְׂרָאֵל</tei:l></tei:lg>',
                self.apply(xml, *decisions),
            )

    def test_spell_leaves_yiddish_as_written(self):
        out = self.apply(
            doc('<tei:p>בװאשינגטון</tei:p><tei:p xml:lang="yi">בװאשינגטון</tei:p>'),
            LigatureDecision("בװאשינגטון", spell=True),
        )
        self.assertEqual(
            body(out),
            '<tei:p>בוואשינגטון</tei:p><tei:p xml:lang="yi">בװאשינגטון</tei:p>',
        )

    def test_unused_decisions_are_reported(self):
        r = root(doc("<tei:p>א</tei:p>"))
        used = apply_decisions(r, (LigatureDecision("װ", lang="yi"),))
        self.assertEqual(used, set())


class TestMarkPostDocument(unittest.TestCase):
    def test_an_undecided_ligature_fails(self):
        with self.assertRaisesRegex(LigatureError, "בװאשינגטון"):
            mark_post_document(doc("<tei:p>השלום בװאשינגטון</tei:p>"))

    def test_a_decided_ligature_passes(self):
        out = mark_post_document(
            doc("<tei:p>מיר װעלן</tei:p>"),
            ligature_decisions=(LigatureDecision("מיר װעלן", lang="yi"),),
        )
        self.assertIn('<tei:p xml:lang="yi">מיר װעלן</tei:p>', out)

    def test_a_ligature_that_hides_a_name_is_spelled_without_a_decision(self):
        out = mark_post_document(doc("<tei:p>לַײָ</tei:p>"))
        self.assertNotIn("ײ", out)


class TestLoadDecisions(unittest.TestCase):
    def load(self, text: str):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "decisions.yaml"
            path.write_text(text, encoding="utf-8")
            return load_post_decisions(path)

    def test_load(self):
        decisions = self.load(
            "ligatures:\n"
            "  5:\n"
            "    - {text: בװאשינגטון, spell: true}\n"
            "    - {text: דער טרױער, lang: yi, scope: lg}\n"
        )
        self.assertEqual(
            decisions.ligatures[5],
            (
                LigatureDecision("בװאשינגטון", spell=True),
                LigatureDecision("דער טרױער", lang="yi", scope="lg"),
            ),
        )

    def test_a_decision_needs_lang_or_spell(self):
        with self.assertRaises(ValueError):
            self.load("ligatures:\n  5:\n    - {text: װ}\n")


class TestCellLanguage(unittest.TestCase):
    def test_a_cell_in_the_language_its_column_is_a_variety_of(self):
        from opensiddur.importer.opensiddur_org.tei_builder import _lang_attr

        self.assertEqual(_lang_attr("it", "itk"), "")
        self.assertEqual(_lang_attr("de", "yi-Latn"), "")
        self.assertEqual(_lang_attr("he", "jpa"), ' xml:lang="he"')
        self.assertEqual(_lang_attr("he", "yi"), ' xml:lang="he"')

    def test_a_cell_in_another_script_keeps_its_language(self):
        from opensiddur.importer.opensiddur_org.tei_builder import _lang_attr

        self.assertEqual(_lang_attr("de", "yi", "deu-Latn"), ' xml:lang="de"')
        self.assertEqual(_lang_attr("de", "yi", "deu"), "")
        self.assertEqual(_lang_attr("it", "itk-Latn", "ita-Latn"), "")


if __name__ == "__main__":
    unittest.main()
