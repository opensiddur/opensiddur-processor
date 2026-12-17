"""Nominal invocation survives later editorial choices in its own witness."""

import unittest

from lxml import etree

from opensiddur.importer.util.divine_name_contexts import compiled_contexts
from opensiddur.importer.util.divine_names import DIVINE_NAME, mark_divine_names

T = "http://www.tei-c.org/ns/1.0"
J = "http://jewishliturgy.org/ns/jlptei/2"
PROJECT = "prayerbook_for_the_day_of_atonement-marmorstein-1965-en"


class NeilahInvocationContextTests(unittest.TestCase):
    def setUp(self):
        compiled_contexts.cache_clear()

    def tearDown(self):
        compiled_contexts.cache_clear()

    def document(self, words, project=PROJECT, lang="en"):
        return etree.fromstring(
            f'<TEI xmlns="{T}" xmlns:j="{J}" xml:lang="{lang}">'
            '<teiHeader><fileDesc><publicationStmt><idno type="urn">'
            f"urn:x-opensiddur:text:prayer:synthetic@{project}"
            "</idno></publicationStmt></fileDesc></teiHeader>"
            f"<text><body><p>{words}</p></body></text></TEI>"
        )

    def test_later_choice_does_not_hide_nominal_invocation(self):
        root = self.document(
            "Our Father, our King, restore us in complete "
            "<choice><sic>repentence</sic><corr>repentance</corr></choice> "
            "before Thee."
        )
        before = "".join(root.itertext())
        self.assertEqual(1, mark_divine_names(root))
        names = list(root.iter(DIVINE_NAME))
        self.assertEqual(
            ["Our Father, our King"], ["".join(n.itertext()) for n in names]
        )
        self.assertEqual(before, "".join(root.itertext()))
        self.assertEqual(1, len(list(root.iter(f"{{{T}}}choice"))))
        self.assertEqual(0, mark_divine_names(root))

    def test_petition_register_can_change_without_losing_the_name(self):
        root = self.document(
            "Our Father, our King, seal us in the book of pardon and forgiveness."
        )
        before = "".join(root.itertext())
        self.assertEqual(1, mark_divine_names(root))
        self.assertEqual(
            ["Our Father, our King"],
            ["".join(n.itertext()) for n in root.iter(DIVINE_NAME)],
        )
        self.assertEqual(before, "".join(root.itertext()))
        self.assertEqual(0, mark_divine_names(root))

    def test_noninitial_invocations_do_not_satisfy_the_left_boundary(self):
        for petition in (
            "seal us in the book of pardon and forgiveness.",
            "restore us in complete "
            "<choice><sic>repentence</sic><corr>repentance</corr></choice> "
            "before Thee.",
        ):
            with self.subTest(petition=petition):
                root = self.document("They quoted: Our Father, our King, " + petition)
                self.assertEqual(0, mark_divine_names(root))

    def test_positive_context_does_not_escape_its_edition(self):
        # This tests ownership of the new positive rule, not the meaning of
        # every invocation in other translations (which need their own evidence).
        root = self.document(
            "Our Father, our King, seal us in the book of pardon and forgiveness.",
            "another_translation-editor-2000-en",
        )
        self.assertEqual(0, mark_divine_names(root))

    def test_bare_human_offices_are_not_enough(self):
        root = self.document("Our Father, our King, returned from the city.")
        self.assertEqual(0, mark_divine_names(root))

    def test_hebrew_direct_petitions_preserve_the_source_graphemes(self):
        name = "אָבִֽינוּ מַלְכֵּֽנוּ"
        petitions = (
            "בַּטֵּל מַחְשְׁבוֹת שׂנְאֵֽינוּ:",
            "כַּלֵּה כָּל־צַר וּמַשְׂטִין מֵעָלֵֽינוּ:",
            "מְחֵה וְהַעֲבֵר פְשָׁעֵֽינוּ מִנֶּֽגֶד עֵינֶֽיךָ:",
            "קְרַע רֽוֹעַ גְּזַר דִּינֵֽנוּ:",
            "מְחוֹק בְּרַחֲמֶֽיךָ הָרַבִּים כָּל־שִׁטְרֵי חוֹבוֹתֵֽינוּ:",
            "חָתְמֵֽנוּ בְּסֵֽפֶר חַיִּים טוֹבִים:",
            "חָתְמֵֽנוּ בְּסֵֽפֶר זְכֻיּוֹת:",
            "הָרֵם קֶרֶן יִשְׂרָאֵל עַמֶּֽךָ:",
            "הָרֵם קֶרֶן מְשִׁיחֶֽךָ:",
            "חָנֵּנוּ וַעֲנֵֽנוּ כִּי אֵין בָּנוּ מַעֲשִׂים עֲשֵׂה עִמָּנוּ צְדָקָֽה וָחֶסֶד וְהוֹשִׁיעֵֽנוּ:",
        )
        for petition in petitions:
            with self.subTest(petition=petition):
                root = self.document(
                    name + " " + petition,
                    "prayerbook_for_the_day_of_atonement-heidenheim-1965-he",
                    lang="he",
                )
                before = "".join(root.itertext())
                self.assertEqual(1, mark_divine_names(root))
                self.assertEqual(
                    [name], ["".join(n.itertext()) for n in root.iter(DIVINE_NAME)]
                )
                self.assertEqual(before, "".join(root.itertext()))
                self.assertEqual(0, mark_divine_names(root))

    def test_hebrew_context_rejects_noninitial_and_other_edition_uses(self):
        words = "אָבִֽינוּ מַלְכֵּֽנוּ חָתְמֵֽנוּ בְּסֵֽפֶר זְכֻיּוֹת:"
        for prefix, project in (
            ("הֵם אָמְרוּ: ", "prayerbook_for_the_day_of_atonement-heidenheim-1965-he"),
            ("", "another_witness-editor-2000-he"),
        ):
            with self.subTest(prefix=prefix, project=project):
                root = self.document(prefix + words, project, lang="he")
                self.assertEqual(0, mark_divine_names(root))

    def test_whole_epithet_acronyms_are_marked_without_inventing_an_expansion(self):
        for name, petition in (
            ("אָ״מַ", "כַּלֵּה דֶּֽבֶר וְחֶֽרֶב וְרָעָב:"),
            ("אָ׳מַ", "עֲשֵׂה לְמַֽעַן בָּאֵי בָאֵשׁ וּבַמַּיִם:"),
        ):
            with self.subTest(name=name):
                root = self.document(
                    name + " " + petition,
                    "prayerbook_for_the_day_of_atonement-heidenheim-1965-he",
                    lang="he",
                )
                before = "".join(root.itertext())
                self.assertEqual(1, mark_divine_names(root))
                self.assertEqual(
                    [name], ["".join(n.itertext()) for n in root.iter(DIVINE_NAME)]
                )
                self.assertEqual(before, "".join(root.itertext()))
                self.assertEqual([], list(root.iter(f"{{{T}}}expan")))
                self.assertEqual(0, mark_divine_names(root))
