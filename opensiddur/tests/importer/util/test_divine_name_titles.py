"""Rejected descriptive titles preserve names, wording and other annotations."""

import unittest
from unittest.mock import patch

from lxml import etree

from opensiddur.importer.util.divine_names import (
    DIVINE_NAME,
    check,
    mark_divine_names,
    unwrap_rejected_titles,
)

T = "http://www.tei-c.org/ns/1.0"
J = "http://jewishliturgy.org/ns/jlptei/2"


def paragraph(words):
    return etree.fromstring(f'<p xmlns="{T}" xmlns:j="{J}" xml:lang="en">{words}</p>')


class DescriptiveTitleCleanupTests(unittest.TestCase):
    def test_whole_title_only_and_idempotent(self):
        root = paragraph(
            "we are Thy people and Thou art our <j:divineName>King</j:divineName>."
        )
        words = "".join(root.itertext())
        self.assertEqual(unwrap_rejected_titles(root), 1)
        self.assertEqual("".join(root.itertext()), words)
        self.assertFalse(list(root.iter(DIVINE_NAME)))
        self.assertEqual(unwrap_rejected_titles(root), 0)

    def test_direct_address_and_actual_name_are_retained(self):
        root = paragraph(
            "O <j:divineName>King</j:divineName>, restore us. The <j:divineName>Lord</j:divineName> hears."
        )
        before = etree.tostring(root)
        self.assertEqual(unwrap_rejected_titles(root), 0)
        self.assertEqual(etree.tostring(root), before)

    def test_el_elyon_apposition_keeps_god_and_independent_address(self):
        root = paragraph(
            "cry out in their trouble to <j:divineName>God</j:divineName> the "
            "<j:divineName>Most High</j:divineName>. O "
            "<j:divineName>Most High</j:divineName>, save Thy poor people."
        )
        project = "prayerbook_for_the_day_of_atonement-marmorstein-1965-en"
        words = "".join(root.itertext())
        self.assertEqual(unwrap_rejected_titles(root, project=project), 1)
        mark_divine_names(root, project=project)
        self.assertEqual(
            ["".join(n.itertext()) for n in root.iter(DIVINE_NAME)],
            ["God", "Most High"],
        )
        self.assertEqual("".join(root.itertext()), words)

    def test_nameless_hineni_seal_preserves_the_title_as_plain_words(self):
        root = paragraph(
            "Israel in compassion. Blessed art Thou, "
            "<j:divineName>hearer of prayer</j:divineName>."
        )
        project = "prayerbook_for_the_day_of_atonement-marmorstein-1965-en"
        self.assertEqual(unwrap_rejected_titles(root, project=project), 1)
        mark_divine_names(root, project=project)
        self.assertFalse(list(root.iter(DIVINE_NAME)))
        self.assertEqual(
            "".join(root.itertext()),
            "Israel in compassion. Blessed art Thou, hearer of prayer.",
        )

    def test_inline_style_and_tail_are_preserved(self):
        root = paragraph(
            'we are Thy people and Thou art our <j:divineName><hi rend="italic">King</hi></j:divineName>.'
        )
        self.assertEqual(unwrap_rejected_titles(root), 1)
        self.assertEqual(root[0].tag, f"{{{T}}}hi")
        self.assertEqual(root[0].get("rend"), "italic")
        self.assertEqual(root[0].tail, ".")

    def test_semantic_attribute_is_refused_before_any_removal(self):
        root = etree.fromstring(
            f'<div xmlns="{T}" xmlns:j="{J}" xml:lang="en">'
            "<p>we are Thy people and Thou art our <j:divineName>King</j:divineName>.</p>"
            '<p>we are Thy people and Thou art our <j:divineName xml:id="linked">King</j:divineName>.</p></div>'
        )
        before = etree.tostring(root)
        with self.assertRaisesRegex(ValueError, "semantic attributes"):
            unwrap_rejected_titles(root)
        self.assertEqual(etree.tostring(root), before)

    def test_larger_mark_is_not_silently_narrowed(self):
        root = paragraph(
            "we are Thy people and Thou art our <j:divineName>King.</j:divineName>"
        )
        before = etree.tostring(root)
        with self.assertRaisesRegex(ValueError, "larger divine-name mark"):
            unwrap_rejected_titles(root)
        self.assertEqual(etree.tostring(root), before)

    def test_project_specific_context_is_not_global(self):
        rows = (
            (
                ("en", "You are our", "King", ".", None, True, True, False, False),
                "synthetic-author-2026-en",
            ),
        )
        with patch(
            "opensiddur.importer.util.divine_name_title_context_data.REJECTED_TITLE_CONTEXTS",
            rows,
        ):
            for project, expected in (
                (None, 0),
                ("another-author-2026-en", 0),
                ("synthetic-author-2026-en", 1),
            ):
                with self.subTest(project=project):
                    root = paragraph("You are our <j:divineName>King</j:divineName>.")
                    self.assertEqual(
                        unwrap_rejected_titles(root, project=project), expected
                    )

    def test_checker_reports_existing_wrong_title_only(self):
        root = paragraph(
            "we are Thy people and Thou art our <j:divineName>King</j:divineName>."
        )
        before = etree.tostring(root)
        self.assertEqual(
            [(f.kind, f.text) for f in check(root)], [("descriptive-title", "King")]
        )
        self.assertEqual(etree.tostring(root), before)
        unwrap_rejected_titles(root)
        self.assertFalse(check(root))


class HistoricalTitleScopeTests(unittest.TestCase):
    def marked(self):
        from opensiddur.importer.util.divine_names import mark_divine_names

        root = paragraph("we are Thy people and Thou art our King.")
        mark_divine_names(root)
        return ["".join(n.itertext()) for n in root.iter(DIVINE_NAME)]

    def test_cache_isolation_and_nested_scope(self):
        from opensiddur.importer.util.divine_name_contexts import (
            historical_title_marking,
        )

        self.assertEqual(self.marked(), [])
        with historical_title_marking():
            self.assertEqual(self.marked(), ["King"])
            with historical_title_marking():
                self.assertEqual(self.marked(), ["King"])
            self.assertEqual(self.marked(), ["King"])
        self.assertEqual(self.marked(), [])

    def test_exception_restores_current_policy(self):
        from opensiddur.importer.util.divine_name_contexts import (
            historical_title_marking,
        )

        with self.assertRaisesRegex(RuntimeError, "stop"):
            with historical_title_marking():
                self.assertEqual(self.marked(), ["King"])
                raise RuntimeError("stop")
        self.assertEqual(self.marked(), [])


class AcrosticTitleBoundaryTests(unittest.TestCase):
    def test_ending_of_goel_does_not_become_el_after_title_cleanup(self):
        from opensiddur.importer.util.divine_names import mark_divine_names

        root = etree.fromstring(
            f'<p xmlns="{T}" xmlns:j="{J}" xml:lang="he">'
            '<seg type="acrostic">גּ</seg>וֹאֵל חָזָק: <j:divineName>יְיָ</j:divineName>'
            "</p>"
        )
        words = "".join(root.itertext())
        mark_divine_names(root)
        self.assertEqual(
            ["".join(n.itertext()) for n in root.iter(DIVINE_NAME)], ["יְיָ"]
        )
        self.assertEqual("".join(root.itertext()), words)
        self.assertEqual(root[0].get("type"), "acrostic")


class PredicateExtentTests(unittest.TestCase):
    def hebrew(self, words):
        return etree.fromstring(
            f'<p xmlns="{T}" xmlns:j="{J}" xml:lang="he">{words}</p>'
        )

    def test_complete_negated_office_and_direct_blessing_are_distinct(self):
        root = self.hebrew(
            "בְּכָל־דּוֹר וָדוֹר וּמִבַּלְעָדֶֽיךָ אֵין לָֽנוּ <j:divineName>מֶֽלֶךְ מוֹחֵל וְסוֹלֵֽחַ</j:divineName>."
        )
        words = "".join(root.itertext())
        self.assertEqual(unwrap_rejected_titles(root), 1)
        self.assertEqual("".join(root.itertext()), words)
        from opensiddur.importer.util.divine_names import mark_divine_names

        mark_divine_names(root)
        self.assertFalse(list(root.iter(DIVINE_NAME)))
        shorter = self.hebrew(
            "בְּכָל־דּוֹר וָדוֹר וּמִבַּלְעָדֶֽיךָ אֵין לָֽנוּ <j:divineName>מֶֽלֶךְ</j:divineName> מוֹחֵל וְסוֹלֵֽחַ."
        )
        self.assertEqual(unwrap_rejected_titles(shorter), 1)
        self.assertFalse(list(shorter.iter(DIVINE_NAME)))
        blessing = self.hebrew(
            "בָּרוּךְ אַתָּה <j:divineName>יְיָ</j:divineName>, <j:divineName>מֶֽלֶךְ מוֹחֵל וְסוֹלֵֽחַ</j:divineName>."
        )
        before = etree.tostring(blessing)
        self.assertEqual(unwrap_rejected_titles(blessing), 0)
        self.assertEqual(etree.tostring(blessing), before)

    def test_inverted_father_predicate_retains_actual_name(self):
        root = self.hebrew(
            "וְעַתָּה <j:divineName>יְיָ</j:divineName> <j:divineName>אָבִינוּ</j:divineName> אָתָּה אֲנַחְנוּ הַחֹמֶר וְאַתָּה יֹצְרֵנוּ וּמַעֲשֵׂה יָדְךָ."
        )
        self.assertEqual(
            unwrap_rejected_titles(
                root, project="prayerbook_for_the_day_of_atonement-heidenheim-1965-he"
            ),
            1,
        )
        self.assertEqual(
            ["".join(n.itertext()) for n in root.iter(DIVINE_NAME)], ["יְיָ"]
        )
        invocation = self.hebrew(
            "וְעַתָּה <j:divineName>יְיָ</j:divineName> <j:divineName>אָבִינוּ</j:divineName>:"
        )
        before = etree.tostring(invocation)
        self.assertEqual(unwrap_rejected_titles(invocation), 0)
        self.assertEqual(etree.tostring(invocation), before)

    def test_shortened_potter_row_is_not_an_invocation(self):
        root = paragraph(
            "Thou art our <j:divineName>potter</j:divineName>, we are all the work of Thy hand."
        )
        self.assertEqual(unwrap_rejected_titles(root), 1)
        self.assertEqual(
            "".join(root.itertext()),
            "Thou art our potter, we are all the work of Thy hand.",
        )

    def test_negative_extension_is_not_a_historical_positive(self):
        from opensiddur.importer.util.divine_name_contexts import (
            historical_title_marking,
        )
        from opensiddur.importer.util.divine_names import mark_divine_names

        with historical_title_marking():
            root = paragraph("Thou art our potter, this is a short synthetic row.")
            mark_divine_names(root)
        self.assertFalse(list(root.iter(DIVINE_NAME)))


class CurrentPolicyPrecedenceTests(unittest.TestCase):
    def test_causal_clause_retains_god_but_not_descriptive_king(self):
        from opensiddur.importer.util.divine_names import mark_divine_names

        root = etree.fromstring(
            f'<p xmlns="{T}" xmlns:j="{J}" xml:lang="he">'
            "וּבְכֵן, לְךָ תַעֲלֶה קְדֻשָּׁה כִּי אַתָּה "
            "<j:divineName>אֱלֹהֵֽינוּ</j:divineName> "
            "<j:divineName>מֶלֶךְ מוֹחֵל וְסוֹלֵֽחַ</j:divineName>:</p>"
        )
        before = "".join(root.itertext())
        self.assertEqual(unwrap_rejected_titles(root), 1)
        mark_divine_names(root)
        self.assertEqual(
            ["".join(n.itertext()) for n in root.iter(DIVINE_NAME)], ["אֱלֹהֵֽינוּ"]
        )
        self.assertEqual("".join(root.itertext()), before)

    def test_current_negative_beats_competing_positive_and_replay_resets(self):
        from opensiddur.importer.util import divine_name_contexts as contexts
        from opensiddur.importer.util.divine_names import mark_divine_names

        row = (
            "en",
            "we are Thy people and Thou art our",
            "King",
            ".",
            None,
            True,
            True,
            False,
            False,
        )
        contexts.compiled_contexts.cache_clear()
        try:
            with patch.object(contexts, "CONTEXT_NAMES", (row,)):
                for legacy, expected in ((False, []), (True, ["King"]), (False, [])):
                    root = paragraph("we are Thy people and Thou art our King.")
                    if legacy:
                        with contexts.historical_title_marking():
                            mark_divine_names(root)
                    else:
                        mark_divine_names(root)
                    self.assertEqual(
                        ["".join(n.itertext()) for n in root.iter(DIVINE_NAME)],
                        expected,
                    )
        finally:
            contexts.compiled_contexts.cache_clear()


class YigdalPredicateVocabularyTests(unittest.TestCase):
    def test_predicate_exclusion_preserves_names_and_direct_address(self):
        from opensiddur.importer.util.divine_names import mark_divine_names

        ending = "and every creature indicates His grandeur and His rule."
        for title in (
            "Master of the world",
            '<hi rend="italic">Master of the world</hi>',
            'Master of <hi rend="italic">the world</hi>',
        ):
            with self.subTest(title=title):
                root = etree.fromstring(
                    f'<div xmlns="{T}" xmlns:j="{J}" xml:lang="en">'
                    f"<p>Behold He is the {title} {ending}</p>"
                    "<p>God. O Master of the world, hear us, Lord.</p></div>"
                )
                words = "".join(root.itertext())
                mark_divine_names(root)
                self.assertEqual("".join(root.itertext()), words)
                self.assertEqual(
                    ["".join(n.itertext()) for n in root.iter(DIVINE_NAME)],
                    ["God", "Master of the world", "Lord"],
                )
                self.assertFalse(check(root))
                before = etree.tostring(root)
                mark_divine_names(root)
                self.assertEqual(etree.tostring(root), before)

    def test_historical_vocabulary_exclusion_does_not_leak(self):
        from opensiddur.importer.util.divine_name_contexts import (
            historical_title_marking,
        )
        from opensiddur.importer.util.divine_names import mark_divine_names

        text = (
            "Behold He is the Master of the world and every creature indicates "
            "His grandeur and His rule."
        )
        for legacy, count in ((False, 0), (True, 1), (False, 0)):
            root = paragraph(text)
            if legacy:
                with historical_title_marking():
                    mark_divine_names(root)
            else:
                mark_divine_names(root)
            self.assertEqual(len(list(root.iter(DIVINE_NAME))), count)


class SharedCurrentPolicyEntryTests(unittest.TestCase):
    def test_remove_only_transformation_is_reported_and_serialized(self):
        from opensiddur.importer.util.divine_names import (
            mark_divine_names,
            mark_divine_names_in_text,
        )

        root = paragraph(
            "we are Thy people and Thou art our <j:divineName>King</j:divineName>."
        )
        original = etree.tostring(root, encoding="unicode")
        self.assertEqual(mark_divine_names(root), 1)
        self.assertFalse(list(root.iter(DIVINE_NAME)))
        output = mark_divine_names_in_text(original)
        self.assertNotIn("<j:divineName>", output)
        self.assertEqual(
            "".join(etree.fromstring(output).itertext()), "".join(root.itertext())
        )
        self.assertEqual(mark_divine_names_in_text(output), output)

    def test_historical_scope_does_not_remove_premarked_titles(self):
        from opensiddur.importer.util.divine_name_contexts import (
            historical_title_marking,
        )
        from opensiddur.importer.util.divine_names import mark_divine_names

        root = paragraph(
            "we are Thy people and Thou art our <j:divineName>King</j:divineName>."
        )
        with historical_title_marking():
            self.assertEqual(mark_divine_names(root), 0)
            self.assertEqual(len(list(root.iter(DIVINE_NAME))), 1)
        self.assertEqual(mark_divine_names(root), 1)
        self.assertFalse(list(root.iter(DIVINE_NAME)))


class FullEpithetExpansionTests(unittest.TestCase):
    def test_premaked_core_expands_to_epithet_without_its_sentence_stop(self):
        from opensiddur.importer.util.divine_names import mark_divine_names

        root = etree.fromstring(
            f'<p xmlns="{T}" xmlns:j="{J}" xml:lang="he">'
            "מִי כָמֽוֹךָ <j:divineName>אַב</j:divineName> הָרַחֲמִים. "
            "זוֹכֵר יְצוּרָיו לַחַיִּים בְּרַחֲמִים.</p>"
        )
        text = "".join(root.itertext())
        mark_divine_names(root)
        (name,) = root.iter(DIVINE_NAME)
        self.assertEqual("".join(name.itertext()), "אַב הָרַחֲמִים")
        self.assertTrue(name.tail.startswith(". "))
        self.assertEqual("".join(root.itertext()), text)
        self.assertEqual(mark_divine_names(root), 0)
