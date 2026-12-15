import json
import tempfile
import unittest
from pathlib import Path

from lxml import etree

from opensiddur.common.validate_names import Spellings
from opensiddur.importer.sefaria.align import align_leaf
from opensiddur.importer.sefaria.blocks import TextBlock, divide
from opensiddur.importer.sefaria.conditions import Conditions, Insertion, LeafGate
from opensiddur.importer.sefaria.convert import (
    ConvertError,
    LeafNameError,
    check_insertions,
    check_leaf_names,
    check_repeats,
    convert_work,
    english_title,
    load_structure,
    marked_verses,
    passage_ending_rubrics,
    text_verses,
    unknown_leaves,
    verse_home,
    whole_quotation,
)
from opensiddur.importer.sefaria.equivalents import (
    Borrowed,
    Choice,
    Equivalents,
    Join,
    Misquotation,
)
from opensiddur.importer.sefaria.source import Leaf
from opensiddur.importer.util.incipit import IncipitIndex, words

from .support import (
    BLESSINGS,
    MORNING,
    STRUCTURE,
    WORK,
    make_source,
    write_structure,
    write_work_dir,
)

T = "urn:x-opensiddur:text:"
NS = {"tei": "http://www.tei-c.org/ns/1.0", "j": "http://jewishliturgy.org/ns/jlptei/2"}


class TestLoadStructure(unittest.TestCase):
    def test_every_node_must_be_placed(self):
        with tempfile.TemporaryDirectory() as tmp:
            partial = dict(STRUCTURE)
            del partial["Blessings"]
            partial["Nowhere"] = "x/y"
            path = write_structure(Path(tmp) / "s.yaml", partial)
            with self.assertRaises(ConvertError) as caught:
                load_structure(WORK, make_source(), path)
        self.assertIn("Blessings: not placed", str(caught.exception))
        self.assertIn(
            "Nowhere: placed in s.yaml but not in the schema", str(caught.exception)
        )

    def test_a_place_is_used_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            doubled = dict(STRUCTURE, Blessings="chol/shacharit/amidah")
            path = write_structure(Path(tmp) / "s.yaml", doubled)
            with self.assertRaisesRegex(ConvertError, "placed twice"):
                load_structure(WORK, make_source(), path)


class TestMarkedVerses(unittest.TestCase):
    def test_a_verse_is_marked_once_at_its_first_place_with_english(self):
        psalm, exodus = (
            "urn:x-opensiddur:text:bible:psalms/145/1",
            "urn:x-opensiddur:text:bible:exodus/15/18",
        )
        quoted = {
            # quoted first where the English is missing, then translated in another text
            psalm: [
                (False, "A", 1, (0, 0)),
                (True, "B", 7, (2, 0)),
                (True, "B", 7, (5, 0)),
            ],
            # never translated: its first place
            exodus: [(False, "A", 1, (3, 0)), (False, "B", 7, (4, 0))],
        }
        self.assertEqual(
            marked_verses(quoted),
            {("B", 7): {(2, 0): psalm}, ("A", 1): {(3, 0): exodus}},
        )

    def test_a_verse_ending_a_run_of_verses_is_marked_in_the_text_the_run_names(self):
        # Psalm 115:18 ends Ashrei too, earlier in the book; the text named bible:psalms/115/12-18
        # marks it, so that a transclusion of the run resolves
        verse = T + "bible:psalms/115/18"
        quoted = {verse: [(True, "Ashrei", 1, (9, 0)), (True, "Hallel", 4, (6, 0))]}
        self.assertEqual(marked_verses(quoted), {("Ashrei", 1): {(9, 0): verse}})
        self.assertEqual(
            marked_verses(quoted, {(verse, "Hallel", 4)}),
            {("Hallel", 4): {(6, 0): verse}},
        )

    def test_a_verse_is_marked_in_its_own_chapter_before_a_text_that_quotes_it(self):
        # Birkat haMazon quotes Psalm 136:25 before Hallel haGadol, the psalm itself, prints it
        verse = T + "bible:psalms/136/25"
        quoted = {
            verse: [
                (True, "Birkat haMazon", 2, (5, 0, 2)),
                (True, "Hallel", 9, (24, 0)),
            ]
        }
        self.assertEqual(
            marked_verses(quoted), {("Birkat haMazon", 2): {(5, 0, 2): verse}}
        )
        self.assertEqual(
            marked_verses(quoted, homes={(verse, "Hallel", 9)}),
            {("Hallel", 9): {(24, 0): verse}},
        )

    def test_a_verse_that_is_a_text_of_the_project_is_marked_nowhere_else(self):
        # the chapter quotes Psalm 121:4, which the project also writes as a text of its own;
        # a run that ends with it marks it all the same
        verse = T + "bible:psalms/121/4"
        quoted = {verse: [(True, "Psalm 121", 1, (3, 0))]}
        self.assertEqual(marked_verses(quoted, texts={verse}), {})
        self.assertEqual(
            marked_verses(quoted, {(verse, "Psalm 121", 1)}, texts={verse}),
            {("Psalm 121", 1): {(3, 0): verse}},
        )


class TestVerseHome(unittest.TestCase):
    VERSE = T + "bible:psalms/136/25"

    def test_its_chapter_or_a_run_holding_it(self):
        self.assertTrue(verse_home(self.VERSE, T + "bible:psalms/136", {self.VERSE}))
        self.assertTrue(
            verse_home(self.VERSE, T + "bible:psalms/136/20-26", {self.VERSE})
        )

    def test_a_text_that_quotes_it_among_the_verses_beside_it(self):
        # Hallel haGadol, Psalm 136 under a name of its own
        hallel = T + "prayer:hallel_hagadol"
        self.assertTrue(
            verse_home(self.VERSE, hallel, {T + "bible:psalms/136/24", self.VERSE})
        )
        self.assertTrue(
            verse_home(self.VERSE, hallel, {self.VERSE, T + "bible:psalms/136/26"})
        )

    def test_not_a_text_that_quotes_it_alone(self):
        # Birkat haMazon quotes it with Psalm 145:16, not beside it
        self.assertFalse(
            verse_home(
                self.VERSE,
                T + "prayer:birkat_hamazon/hazan",
                {self.VERSE, T + "bible:psalms/145/16"},
            )
        )


class TestScriptureRanges(unittest.TestCase):
    """A text named by a run of verses marks both of its end verses, as the resolver resolves a
    transclusion of the run."""

    @staticmethod
    def files(*verses: str):
        from opensiddur.importer.sefaria.convert import ProjectFiles

        marks = "".join(
            f'<tei:milestone unit="verse" corresp="{T}bible:{v}"/>w' for v in verses
        )
        return ProjectFiles(
            {
                "numbers_6_22_27": (
                    '<tei:TEI xmlns:tei="http://www.tei-c.org/ns/1.0" xmlns:j="http://jewishliturgy.org/ns/jlptei/2">'
                    f'<tei:text><tei:body><tei:div corresp="{T}bible:numbers/6/22-27"><tei:p>{marks}</tei:p></tei:div>'
                    "</tei:body></tei:text></tei:TEI>"
                )
            }
        )

    def test_both_end_verses_marked_in_order_pass(self):
        from opensiddur.importer.sefaria.convert import check_scripture_ranges

        check_scripture_ranges(
            self.files("numbers/6/22", "numbers/6/23", "numbers/6/27"), "p"
        )

    def test_a_missing_or_misordered_end_verse_is_an_error(self):
        from opensiddur.importer.sefaria.convert import check_scripture_ranges

        with self.assertRaisesRegex(ConvertError, "numbers/6/22"):
            check_scripture_ranges(self.files("numbers/6/23", "numbers/6/27"), "p")
        with self.assertRaisesRegex(ConvertError, "before its first"):
            check_scripture_ranges(self.files("numbers/6/27", "numbers/6/22"), "p")

    def test_the_ends_are_split_as_the_resolver_splits_a_range(self):
        from opensiddur.importer.sefaria.convert import range_ends

        self.assertEqual(
            range_ends(T + "bible:numbers/6/22-27"),
            (T + "bible:numbers/6/22", T + "bible:numbers/6/27"),
        )
        # in the text's order, not the string order (…/12 sorts before …/9)
        self.assertEqual(
            range_ends(T + "bible:psalms/115/9-12"),
            (T + "bible:psalms/115/9", T + "bible:psalms/115/12"),
        )
        self.assertEqual(range_ends(T + "bible:numbers/6"), ())
        self.assertEqual(range_ends(T + "prayer:shema-yisrael"), ())


class TestWholeQuotation(unittest.TestCase):
    """A verse milestone marks a whole verse: a partial or imprecise quotation gets none."""

    URN = T + "bible:jonah/2/8"
    VERSE = "בְּהִתְעַטֵּף עָלַי נַפְשִׁי אֶת יְהֹוָה זָכָרְתִּי וַתָּבוֹא אֵלֶיךָ תְּפִלָּתִי אֶל הֵיכַל קָדְשֶׁךָ"

    def index(self) -> IncipitIndex:
        index = IncipitIndex()
        index.add(self.URN, words(self.VERSE))
        index.verse_length_of[self.URN] = 12
        return index

    def test_a_quotation_of_the_first_half_then_words_of_its_own_is_not_whole(self):
        # a selichah's line (Aryeh Bayaar Damiti) ending with Jonah 2:8's first half
        phrases = [
            words("בְּהִתְעַטֵּף עָלַי נַפְשִׁי"),
            words("אֶת יְהֹוָה זָכָרְתִּי"),
            words("חִנָּם לָהֶם נִמְכַּרְתִּי"),
            words("וּמִפְּנֵי חֲטָאַי"),
        ]
        self.assertFalse(
            whole_quotation(self.URN, phrases, self.index(), Equivalents())
        )

    def test_a_text_that_ends_inside_the_verse_is_not_whole(self):
        # a selichah closing with Jeremiah 14:7's first half (Habbet Mishamayim)
        phrases = [words("בְּהִתְעַטֵּף עָלַי נַפְשִׁי"), words("אֶת יְהֹוָה זָכָרְתִּי:")]
        self.assertFalse(
            whole_quotation(self.URN, phrases, self.index(), Equivalents())
        )

    def test_a_quotation_of_the_whole_verse_is_whole(self):
        phrases = [
            words("בְּהִתְעַטֵּף עָלַי נַפְשִׁי אֶת יְהֹוָה זָכָרְתִּי"),
            words("וַתָּבוֹא אֵלֶיךָ תְּפִלָּתִי אֶל הֵיכַל קָדְשֶׁךָ"),
            words("חִנָּם לָהֶם נִמְכַּרְתִּי"),
        ]
        self.assertTrue(whole_quotation(self.URN, phrases, self.index(), Equivalents()))

    def test_a_verse_the_bible_divides_otherwise_is_still_whole(self):
        # the WLC's Psalm 67:2 holds יָאֵ־ר as two words: the quotation's letters are the verse's
        index = IncipitIndex()
        urn = T + "bible:psalms/67/2"
        index.add(urn, ["אלהם", "יחננ", "וברכנ", "יא", "ר", "פנ", "אתנ", "סלה"])
        index.verse_length_of[urn] = 8
        phrases = [
            words("אֱלֹהִים יְחָנֵּנוּ וִיבָרְכֵנוּ"),
            words("יָאֵר פָּנָיו"),
            words("אִתָּנוּ סֶלָה:"),
            words("לָדַעַת בָּאָרֶץ דַּרְכֶּךָ"),
        ]
        self.assertTrue(whole_quotation(urn, phrases, index, Equivalents()))
        # ... but one short of the verse's last word is not (Hosea 6:2 without לְפָנָיו)
        short = [
            words("אֱלֹהִים יְחָנֵּנוּ וִיבָרְכֵנוּ"),
            words("יָאֵר פָּנָיו אִתָּנוּ."),
            words("לָדַעַת בָּאָרֶץ דַּרְכֶּךָ"),
        ]
        self.assertFalse(whole_quotation(urn, short, index, Equivalents()))

    def test_a_quotation_a_word_or_two_short_then_the_books_own_words_is_not_whole(
        self,
    ):
        # Chayyim Arukhim stops before Proverbs 6:23's תּוֹכְחוֹת מוּסָר, and goes straight on in its own
        # words; Shalom Tishpot ends Psalm 119:165 with מַדְוֶה where the verse has מִכְשׁוֹל
        proverbs, psalm = T + "bible:proverbs/6/23", T + "bible:psalms/119/165"
        index = IncipitIndex()
        index.add(proverbs, words("כִּי נֵר מִצְוָה וְתוֹרָה אוֹר וְדֶרֶךְ חַיִּים תּוֹכְחוֹת מוּסָר"))
        index.verse_length_of[proverbs] = 8
        index.add(psalm, words("שָׁלוֹם רָב לְאֹהֲבֵי תוֹרָתֶךָ וְאֵין לָמוֹ מִכְשׁוֹל"))
        index.verse_length_of[psalm] = 6
        short = [
            words("כִּי נֵר מִצְוָה"),
            words("וְתוֹרָה אוֹר"),
            words("וְדֶרֶךְ חַיִּים:"),
            words("חַיִּים מִסֵּפֶר יִמָּחוּ"),
            words("וְיִכָּתְבוּ בְּסֵפֶר חַיִּים"),
        ]
        self.assertFalse(whole_quotation(proverbs, short, index, Equivalents()))
        otherwise = [
            words("שָׁלוֹם רָב"),
            words("לְאוֹהֲבֵי תוֹרָתֶךָ"),
            words("וְאֵין לָמוֹ מַדְוֶה."),
            words("מוֹשִׁיעַ אֶת עַמְּךָ"),
        ]
        self.assertFalse(whole_quotation(psalm, otherwise, index, Equivalents()))
        # ... though the whole verse, in the siddur's spelling, is
        whole = [
            words("שָׁלוֹם רָב"),
            words("לְאוֹהֲבֵי תוֹרָתֶךָ"),
            words("וְאֵין לָמוֹ מִכְשׁוֹל:"),
            words("מוֹשִׁיעַ אֶת עַמְּךָ"),
        ]
        self.assertTrue(whole_quotation(psalm, whole, index, Equivalents()))

    def test_most_of_a_long_verse_then_words_of_its_own_in_one_place_is_not_whole(self):
        # fifteen of a sixteen-word verse's words, then the book's own, in one place
        urn = T + "bible:daniel/9/7"
        verse = (
            "לְךָ אֲדֹנָי הַצְּדָקָה וְלָנוּ בֹּשֶׁת הַפָּנִים כַּיּוֹם הַזֶּה לְאִישׁ יְהוּדָה וּלְיוֹשְׁבֵי יְרוּשָׁלָיִם"
            " וּלְכָל יִשְׂרָאֵל הַקְּרֹבִים וְהָרְחֹקִים"
        )
        index = IncipitIndex()
        index.add(urn, words(verse))
        self.assertEqual(len(index.own_opening(urn)), 16)
        fifteen = words(verse)[:15]
        self.assertFalse(
            whole_quotation(
                urn, [fifteen + words("מַה נִּתְאוֹנֵן וּמַה נֹּאמַר")], index, Equivalents()
            )
        )
        self.assertTrue(
            whole_quotation(
                urn, [words(verse) + words("מַה נִּתְאוֹנֵן")], index, Equivalents()
            )
        )

    def test_a_verse_longer_than_the_index_holds_needs_its_whole_length(self):
        # the index holds sixteen words of a verse of twenty; a quotation of eighteen is not whole
        urn = T + "bible:daniel/9/7"
        held = ["w%d" % n for n in range(16)]
        index = IncipitIndex()
        index.add(urn, held)
        index.verse_length_of[urn] = 20
        self.assertFalse(whole_quotation(urn, [held, ["a", "b"]], index, Equivalents()))
        self.assertTrue(
            whole_quotation(
                urn, [held, ["a", "b", "c", "d"], ["e"]], index, Equivalents()
            )
        )

    def test_a_siddurs_spelling_of_a_verse_is_still_whole(self):
        # Psalm 119:151, with מִצְווֹתֶיךָ for the WLC's מִצְוֺתֶיךָ
        urn = T + "bible:psalms/119/151"
        index = IncipitIndex()
        index.add(urn, words("קָרוֹב אַתָּה יְהוָה וְכָל־מִצְוֺתֶיךָ אֱמֶת"))
        index.verse_length_of[urn] = 6
        phrases = [
            words("קָרוֹב אַתָּה יְהֹוָה"),
            words("וְכָל מִצְווֹתֶיךָ אֱמֶת:"),
            words("קֶדֶם יָדַעְתִּי"),
        ]
        self.assertTrue(whole_quotation(urn, phrases, index, Equivalents()))

    def test_a_misquotation_the_table_names_is_not_whole(self):
        phrases = [
            words("בְּהִתְעַטֵּף עָלַי נַפְשִׁי אֶת יְהֹוָה זָכָרְתִּי"),
            words("וַתָּבוֹא אֵלֶיךָ תְּפִלָּתִי אֶל הֵיכַל קָדְשֶׁךָ"),
        ]
        table = Equivalents(
            misquoted=(Misquotation(tuple(words("בְּהִתְעַטֵּף עָלַי")), self.URN, "n", "L"),)
        )
        self.assertFalse(whole_quotation(self.URN, phrases, self.index(), table, "L"))
        self.assertTrue(whole_quotation(self.URN, phrases, self.index(), table, "M"))


class TestTextVerses(unittest.TestCase):
    """The verses a text marks: those it quotes whole, unless the text is the verse."""

    CHAPTER = T + "bible:psalms/900"
    FIRST = "אַשְׁרֵי הָאִישׁ אֲשֶׁר לֹא הָלַךְ בַּעֲצַת רְשָׁעִים וּבְדֶרֶךְ חַטָּאִים לֹא עָמָד׃"
    SECOND = "כִּי אִם בְּתוֹרַת יְהֹוָה חֶפְצוֹ וּבְתוֹרָתוֹ יֶהְגֶּה יוֹמָם וָלָיְלָה׃"

    def index(self) -> IncipitIndex:
        index = IncipitIndex()
        for n, verse in ((1, self.FIRST), (2, self.SECOND)):
            urn = f"{self.CHAPTER}/{n}"
            index.add(urn, words(verse))
            index.verse_length_of[urn] = len(words(verse))
        return index

    def block(self, *hebrew: str) -> TextBlock:
        segments = list(hebrew)
        leaf = Leaf(
            ("L",), (("L", "L"),), tuple(segments), tuple("e" for _ in segments)
        )
        (block,) = [
            i for i in divide(align_leaf(leaf).pairs) if isinstance(i, TextBlock)
        ]
        return block

    def test_a_chapter_marks_every_verse_in_it(self):
        found = text_verses(
            self.block(self.FIRST, self.SECOND),
            self.CHAPTER,
            self.index(),
            Equivalents(),
        )
        self.assertEqual(
            [urn for _, urn in found], [self.CHAPTER + "/1", self.CHAPTER + "/2"]
        )

    def test_a_text_that_is_the_verse_does_not_mark_it(self):
        found = text_verses(
            self.block(self.FIRST), self.CHAPTER + "/1", self.index(), Equivalents()
        )
        self.assertEqual(found, [])

    def test_a_text_that_is_half_the_verse_does_not_mark_it(self):
        found = text_verses(
            self.block(self.FIRST), self.CHAPTER + "/1/a", self.index(), Equivalents()
        )
        self.assertEqual(found, [])


class TestEnglishTitle(unittest.TestCase):
    def test_the_leafs_title_then_the_first_english_unless_a_choice_titles_the_text(
        self,
    ):
        from opensiddur.importer.sefaria.align import align_leaf
        from opensiddur.importer.sefaria.blocks import TextBlock, divide
        from opensiddur.importer.sefaria.source import Leaf

        segments = [
            (
                "<b>פִּטּוּם</b> הַקְּטֹרֶת הַצֳּרִי",
                "The composition of the incense consisted of balm, onycha, galbanum and frankincense.",
            ),
            (
                "<b>אָמַר</b> רַבִּי אֶלְעָזָר",
                "Rabbi Eliezer said on behalf of Rabbi Chanina: the disciples of the sages increase peace.",
            ),
            ("<b>תָּנָא</b> דְבֵי אֵלִיָּהוּ", ""),
        ]
        leaf = Leaf(
            ("Pitum HaKetoret",),
            (("Pitum HaKetoret", "פטום"),),
            tuple(h for h, _ in segments),
            tuple(e for _, e in segments),
        )
        texts = [i for i in divide(align_leaf(leaf).pairs) if isinstance(i, TextBlock)]
        self.assertEqual(len(texts), 3)
        self.assertEqual(
            english_title(leaf, texts[0]),
            "Pitum HaKetoret: The composition of the incense consisted of balm, onycha, ga",
        )
        # a text the leaf is not called after: the title its choice gives it (equivalents.yaml)
        self.assertEqual(
            english_title(leaf, texts[1], "Rabbi Elazar said"), "Rabbi Elazar said"
        )
        self.assertEqual(english_title(leaf, texts[2]), "Pitum HaKetoret")


class TestCheckInsertions(unittest.TestCase):
    def test_an_insertion_into_a_text_the_leaf_does_not_write_is_an_error(self):
        from opensiddur.importer.sefaria.conditions import ConditionsError

        table = Conditions(
            insertions=(
                Insertion("L", T + "prayer:a", "x", "x", "y", "y", True, "note"),
            )
        )
        check_insertions(table, "L", {T + "prayer:a", T + "prayer:b"})
        check_insertions(table, "M", {T + "prayer:b"})  # (another leaf's printing)
        with self.assertRaises(ConditionsError) as caught:
            check_insertions(
                table, "L", {T + "prayer:b"}
            )  # a later printing: the text's file is written elsewhere
        self.assertIn(T + "prayer:a", str(caught.exception))


class TestVariants(unittest.TestCase):
    """A text printed twice, the second time with a phrase of its own."""

    def test_one_text_with_a_conditional_insertion(self):
        # The insertion follows the opening phrases, as Nachem does Boneh Yerushalayim's.
        text = [
            MORNING[1],
            MORNING[2],
            ("שֶׁהֶחֱזַֽרְתָּ בִּי נִשְׁמָתִי", "for You have restored my soul"),
        ]
        again = [text[0], text[1], ("מְשֻׁנֶּה מְאֹד בְּיוֹתֵר", "changed"), text[2]]
        tree = {
            "Morning": {"Upon Arising": text, "Again": again},
            "Blessings": BLESSINGS,
        }
        structure = {
            "Morning": "chol/shacharit",
            "Morning / Upon Arising": "chol/shacharit/upon_arising",
            "Morning / Again": "chol/shacharit/again",
            "Blessings": "berakhot/test",
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_work_dir(root / "sources" / "sefaria" / WORK.key, tree)
            (root / "project").mkdir()
            (root / "registry").mkdir()
            (root / "decisions.yaml").write_text("{}\n")
            plan = convert_work(
                WORK,
                sourcetexts_root=root / "sources",
                project_directory=root / "project",
                registry_directory=root / "registry",
                urns_path=root / "urns.jsonl",
                index=IncipitIndex(),
                output_directory=root / "out",
                structure_path=write_structure(root / "s.yaml", structure),
                decisions_path=root / "decisions.yaml",
                spellings=Spellings(frozenset(), {}),
                works={WORK.key: WORK},
                equivalents_path=root / "equivalents.yaml",
                conditions_path=root / "conditions.yaml",
            )
            variant = [
                r for r in plan.decisions.records.values() if r.kind == "variant"
            ]
            self.assertEqual(len(variant), 1)
            condition = (
                "urn:x-opensiddur:condition:"
                + variant[0].urn.split(":", 3)[3]
                + "/chol_shacharit_again"
            )
            he = root / "project" / WORK.projects["he"]
            text = etree.parse(str(he / (variant[0].urn.rsplit(":", 1)[1] + ".xml")))
            self.assertEqual(
                text.xpath("//j:conditional//tei:f/@name", namespaces=NS), [condition]
            )
            self.assertEqual(
                text.xpath("//j:conditional//tei:binary/@value", namespaces=NS),
                ["true"],
            )
            again = etree.parse(str(he / "siddur_chol_shacharit_again.xml"))
            self.assertEqual(
                again.xpath("//j:declare//tei:binary/@value", namespaces=NS), ["true"]
            )
            first = etree.parse(str(he / "siddur_chol_shacharit_upon_arising.xml"))
            self.assertEqual(
                first.xpath("//j:declare//tei:binary/@value", namespaces=NS), ["false"]
            )


class TestLaterEnglish(unittest.TestCase):
    """A text printed twice, the second time with the same Hebrew and English of its own: a
    phrase worded otherwise, a footnote, a rubric. The first printing's file keeps it all,
    conditional on the printing, which each place declares (``later.py``)."""

    def convert(self, again, conditions="", first=None):
        text = first or [
            MORNING[1],
            MORNING[2],
            ("שֶׁהֶחֱזַֽרְתָּ בִּי נִשְׁמָתִי", "for You have restored my soul"),
        ]
        tree = {
            "Morning": {"Upon Arising": text, "Again": again},
            "Blessings": BLESSINGS,
        }
        structure = {
            "Morning": "chol/shacharit",
            "Morning / Upon Arising": "chol/shacharit/upon_arising",
            "Morning / Again": "chol/shacharit/again",
            "Blessings": "berakhot/test",
        }
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        write_work_dir(root / "sources" / "sefaria" / WORK.key, tree)
        (root / "project").mkdir()
        (root / "registry").mkdir()
        (root / "decisions.yaml").write_text("{}\n")
        (root / "conditions.yaml").write_text(conditions, encoding="utf-8")
        plan = convert_work(
            WORK,
            sourcetexts_root=root / "sources",
            project_directory=root / "project",
            registry_directory=root / "registry",
            urns_path=root / "urns.jsonl",
            index=IncipitIndex(),
            output_directory=root / "out",
            structure_path=write_structure(root / "s.yaml", structure),
            decisions_path=root / "decisions.yaml",
            spellings=Spellings(frozenset(), {}),
            works={WORK.key: WORK},
            equivalents_path=root / "equivalents.yaml",
            conditions_path=root / "conditions.yaml",
        )
        self.projects = {
            lang: root / "project" / WORK.projects[lang] for lang in ("he", "en")
        }
        (record,) = [r for r in plan.decisions.records.values() if r.kind == "repeat"]
        self.urn = record.urn
        self.condition = (
            "urn:x-opensiddur:condition:"
            + record.urn.split(":", 3)[3]
            + "/chol_shacharit_again"
        )
        return plan

    def read(self, lang, stem):
        return etree.parse(str(self.projects[lang] / f"{stem}.xml"))

    def test_a_repeats_own_english_is_kept_and_declared_in_both_languages(self):
        again = [
            MORNING[1],
            ("מֶֽלֶךְ חַי וְקַיָּם", "living and eternal Sovereign"),
            ("", "<small><i>Then say:</i></small>"),
            (
                "שֶׁהֶחֱזַֽרְתָּ בִּי נִשְׁמָתִי",
                'for You have restored<sup class="footnote-marker">1</sup>'
                '<i class="footnote">Returned on waking.</i> my soul',
            ),
        ]
        self.convert(
            again
        )  # (the coverage check inside would fail were any of it lost)
        stem = self.urn.rsplit(":", 1)[1]
        en = self.read("en", stem)
        conditionals = en.xpath("//tei:body//j:conditional", namespaces=NS)
        self.assertEqual(
            [c.xpath(".//tei:f/@name", namespaces=NS) for c in conditionals],
            [[self.condition]] * 3,
        )
        self.assertEqual(
            [c.xpath(".//tei:binary/@value", namespaces=NS) for c in conditionals],
            [["false"], ["true"], ["true"]],
        )
        self.assertEqual(
            [
                n.xpath("string()")
                for n in en.xpath("//tei:body//tei:note", namespaces=NS)
            ],
            ["Then say:"],
        )
        # the first printing's own footnote is unconditional; the repeat's is conditional on it
        notes = en.xpath("//tei:standOff/tei:note", namespaces=NS)
        self.assertEqual(
            [n.xpath("string(tei:p)", namespaces=NS) for n in notes],
            ["God lives.", "Returned on waking."],
        )
        self.assertEqual(
            [n.xpath("j:condition//tei:f/@name", namespaces=NS) for n in notes],
            [[], [self.condition]],
        )
        # the Hebrew file is as it was: the repeat's Hebrew is the first printing's
        he = self.read("he", stem)
        self.assertEqual(he.xpath("//j:conditional", namespaces=NS), [])
        # each place declares the printing, in both languages
        for lang in ("he", "en"):
            with self.subTest(lang=lang):
                again_place = self.read(lang, "siddur_chol_shacharit_again")
                self.assertEqual(
                    again_place.xpath("//j:declare//tei:f/@name", namespaces=NS),
                    [self.condition],
                )
                self.assertEqual(
                    again_place.xpath("//j:declare//tei:binary/@value", namespaces=NS),
                    ["true"],
                )
                first_place = self.read(lang, "siddur_chol_shacharit_upon_arising")
                self.assertEqual(
                    first_place.xpath("//j:declare//tei:f/@name", namespaces=NS),
                    [self.condition],
                )
                self.assertEqual(
                    first_place.xpath("//j:declare//tei:binary/@value", namespaces=NS),
                    ["false"],
                )

    def test_a_repeat_with_the_same_english_declares_nothing(self):
        text = [
            MORNING[1],
            MORNING[2],
            ("שֶׁהֶחֱזַֽרְתָּ בִּי נִשְׁמָתִי", "for You have restored my soul"),
        ]
        self.convert(text)
        for lang in ("he", "en"):
            self.assertEqual(
                self.read(lang, "siddur_chol_shacharit_again").xpath(
                    "//j:declare", namespaces=NS
                ),
                [],
            )

    def test_a_repeats_condition_rubric_is_transformed_only_where_the_first_printing_gates_the_phrase(
        self,
    ):
        from opensiddur.importer.sefaria.coverage import (
            CoverageError,
            transformed_segments,
        )

        table = (
            "rubrics:\n  - match: '^(On Rosh Chodesh add|Add on the new moon):'\n"
            "    when: {holiday: {rosh-hodesh: true}}\n"
        )
        restored = ("שֶׁהֶחֱזַֽרְתָּ בִּי נִשְׁמָתִי", "for You have restored my soul")
        # The first printing gates nothing there: the repeat's condition rubric is not written,
        # and the words of the book are in no file -- an error, not a transformation.
        again = [
            MORNING[1],
            MORNING[2],
            ("", "<small>On Rosh Chodesh add:</small>"),
            restored,
        ]
        with self.assertRaisesRegex(CoverageError, "Morning / Again / en 3"):
            self.convert(again, table)
        # The first printing prints a condition rubric for the same condition before the same
        # phrase: the repeat's, worded otherwise, is transformed into it -- its own words only
        # (the rest of its segment, were there any, would be checked like any other words).
        first = [
            MORNING[1],
            MORNING[2],
            ("", "<small>On Rosh Chodesh add:</small>"),
            restored,
        ]
        again = [
            MORNING[1],
            MORNING[2],
            ("", "<small>Add on the new moon:</small>"),
            restored,
        ]
        plan = self.convert(again, table, first=first)
        self.assertEqual(
            transformed_segments(plan),
            {
                "Morning / Again": {
                    ("en", 3): [(("add", "on", "the", "new", "moon"), "wording")]
                }
            },
        )
        report = (
            Path(self.projects["en"]).parent.parent
            / "out"
            / f"sefaria_{WORK.key}_report.md"
        ).read_text()
        self.assertIn(
            "Morning / Again / en 3: missing 'on the new moon'", report
        )  # ("add" is in the first printing's rubric)
        # The repeat opens with the same condition, which gates its whole transclusion in the
        # place: the rubric inside it is gated there too, and is transformed, not missing.
        again = [
            ("", "<small>On Rosh Chodesh add:</small>"),
            MORNING[1],
            MORNING[2],
            ("", "<small>Add on the new moon:</small>"),
            restored,
        ]
        plan = self.convert(again, table)
        self.assertEqual(
            transformed_segments(plan),
            {
                "Morning / Again": {
                    ("en", 4): [(("add", "on", "the", "new", "moon"), "wording")]
                }
            },
        )

    def test_a_later_printings_condition_rubric_saying_something_else_is_its_own_label(
        self,
    ):
        from opensiddur.importer.sefaria.coverage import transformed_segments

        # Two entries for the same condition: the later printing's rubric says something else,
        # and is kept as its label inside the conditional's note, not transformed.
        table = (
            "rubrics:\n  - match: '^On Rosh Chodesh add:'\n    when: {holiday: {rosh-hodesh: true}}\n"
            "  - match: '^At Musaf on the new month, the Chazzan adds:'\n    when: {holiday: {rosh-hodesh: true}}\n"
        )
        restored = ("שֶׁהֶחֱזַֽרְתָּ בִּי נִשְׁמָתִי", "for You have restored my soul")
        first = [
            MORNING[1],
            MORNING[2],
            ("", "<small>On Rosh Chodesh add:</small>"),
            restored,
        ]
        again = [
            MORNING[1],
            MORNING[2],
            ("", "<small>At Musaf on the new month, the Chazzan adds:</small>"),
            restored,
        ]
        plan = self.convert(
            again, table, first=first
        )  # (coverage passes: the label is in the note)
        self.assertEqual(transformed_segments(plan), {})
        en = self.read("en", self.urn.rsplit(":", 1)[1])
        (note,) = en.xpath(
            "//j:conditional[tei:fs/@type='opensiddur:holiday']/tei:note", namespaces=NS
        )
        labels = note.xpath("j:conditional", namespaces=NS)
        self.assertEqual(
            [c.xpath(".//tei:binary/@value", namespaces=NS) for c in labels],
            [["false"], ["true"]],
        )
        self.assertEqual(
            [c.xpath(".//tei:f/@name", namespaces=NS) for c in labels],
            [[self.condition]] * 2,
        )
        self.assertEqual(
            " ".join(note.xpath("string()").split()),
            "On Rosh Chodesh add: At Musaf on the new month, the Chazzan adds:",
        )


class TestOpeningTransclusion(unittest.TestCase):
    """A text that opens with another the volume prints (the full Kaddish, with the half
    Kaddish): its file transcludes that text and holds only its own words."""

    HALF = [
        ("<b>אֵין כֵּאלֹהֵינוּ</b> אֵין כַּאדוֹנֵינוּ", "None like our God"),
        ("אֵין כְּמַלְכֵּנוּ אֵין כְּמוֹשִׁיעֵנוּ", "none like our King"),
    ]
    OWN = [("מִי כֵאלֹהֵינוּ מִי כַאדוֹנֵינוּ", "Who is like our God")]
    TABLE = f"""
texts:
  - opens: אין כאלהינו
    ends: אין כמלכנו אין כמושיענו
    urn: {T}prayer:half_text
  - opens: אין כאלהינו
    with: [מי כאלהינו]
    ends: מי כאלהינו מי כאדונינו
    urn: {T}prayer:full_text
    transcludes: {T}prayer:half_text
"""

    def convert(self, full, half_again=None, corrections=""):
        tree = {
            "Morning": {"Upon Arising": self.HALF, "Again": full},
            "Blessings": BLESSINGS,
        }
        structure = {
            "Morning": "chol/shacharit",
            "Morning / Upon Arising": "chol/shacharit/upon_arising",
            "Morning / Again": "chol/shacharit/again",
            "Blessings": "berakhot/test",
        }
        if half_again:
            tree["Morning"]["Later"] = half_again
            structure["Morning / Later"] = "chol/shacharit/later"
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        write_work_dir(root / "sources" / "sefaria" / WORK.key, tree)
        (root / "project").mkdir()
        (root / "registry").mkdir()
        (root / "decisions.yaml").write_text("{}\n")
        (root / "equivalents.yaml").write_text(self.TABLE, encoding="utf-8")
        (root / "corrections.yaml").write_text(corrections, encoding="utf-8")
        convert_work(
            WORK,
            sourcetexts_root=root / "sources",
            project_directory=root / "project",
            registry_directory=root / "registry",
            urns_path=root / "urns.jsonl",
            index=IncipitIndex(),
            output_directory=root / "out",
            structure_path=write_structure(root / "s.yaml", structure),
            decisions_path=root / "decisions.yaml",
            spellings=Spellings(frozenset(), {}),
            works={WORK.key: WORK},
            equivalents_path=root / "equivalents.yaml",
            conditions_path=root / "conditions.yaml",
            corrections_path=root / "corrections.yaml",
        )
        self.projects = {
            lang: root / "project" / WORK.projects[lang] for lang in ("he", "en")
        }
        return {
            lang: etree.parse(str(self.projects[lang] / "full_text.xml"))
            for lang in ("he", "en")
        }

    def place(self, lang, name):
        return etree.parse(
            str(self.projects[lang] / f"siddur_chol_shacharit_{name}.xml")
        )

    def test_the_text_it_opens_with_is_transcluded(self):
        for lang, text in self.convert(self.HALF + self.OWN).items():
            with self.subTest(lang=lang):
                div = text.find(".//tei:body/tei:div", namespaces=NS)
                self.assertEqual(div[0].tag, f"{{{NS['j']}}}transclude")
                self.assertEqual(div[0].get("target"), T + "prayer:half_text")
                self.assertEqual(
                    text.xpath(
                        "//tei:milestone[@unit='phrase']/@corresp", namespaces=NS
                    ),
                    [T + "metsudah:full_text/3"],
                )

    def test_a_misprint_corrected_in_the_text_it_opens_with_is_transcluded(self):
        full = self.HALF + self.OWN
        self.HALF = [self.HALF[0], ("אֵין כְּמַלְכֵּנוּ אֵין כְּמוֹשִׁיעֵנוּ", "none like out King")]
        corrections = (
            f"{WORK.key}:\n  - {{leaf: Morning / Upon Arising, lang: en, segment: 2, "
            "sic: out King, corr: our King}\n"
        )
        texts = self.convert(full, corrections=corrections)
        self.assertEqual(
            texts["en"].find(".//tei:body/tei:div", namespaces=NS)[0].get("target"),
            T + "prayer:half_text",
        )
        half = etree.parse(str(self.projects["en"] / "half_text.xml"))
        self.assertEqual(
            [
                (
                    c.findtext("tei:sic", namespaces=NS),
                    c.findtext("tei:corr", namespaces=NS),
                )
                for c in half.iterfind(".//tei:choice", namespaces=NS)
            ],
            [("out King", "our King")],
        )
        # Uncorrected, the English differs, and the full text is written in full.
        self.assert_in_full(self.convert(full))

    def test_in_words_of_its_own_it_is_written_in_full(self):
        changed = [
            self.HALF[0],
            ("אֵין כְּמַלְכֵּנוּ אֵין כְּמוֹשִׁיעֵנוּ אַחֵר", "none like our King"),
            *self.OWN,
        ]
        self.assert_in_full(self.convert(changed))

    def test_in_english_or_rubrics_of_its_own_it_is_written_in_full(self):
        english = [
            self.HALF[0],
            ("אֵין כְּמַלְכֵּנוּ אֵין כְּמוֹשִׁיעֵנוּ", "none like our Sovereign"),
            *self.OWN,
        ]
        rubric = [
            self.HALF[0],
            ("", "<small>Congregation:</small>"),
            self.HALF[1],
            *self.OWN,
        ]
        for full in (english, rubric):
            with self.subTest(full=full[1]):
                self.assert_in_full(self.convert(full))

    def test_the_place_declares_the_variants_of_the_text_it_opens_with(self):
        # The full text's file holds the half text's first printing: each place transcluding the
        # full text says the half text's variants are not printed there.
        variant = [
            self.HALF[0],
            ("אֵין כְּמַלְכֵּנוּ אֵין כְּמוֹשִׁיעֵנוּ לְעוֹלָם", "none like our King ever"),
        ]
        for lang, text in self.convert(
            self.HALF + self.OWN, half_again=variant
        ).items():
            with self.subTest(lang=lang):
                self.assertEqual(
                    text.xpath("//j:transclude/@target", namespaces=NS),
                    [T + "prayer:half_text"],
                )
                place = self.place(lang, "again")
                (declare,) = place.xpath(
                    "//j:declare[following-sibling::*[1][@target='%sprayer:full_text']]"
                    % T,
                    namespaces=NS,
                )
                self.assertEqual(
                    declare.xpath(".//tei:f/@name", namespaces=NS),
                    [
                        "urn:x-opensiddur:condition:prayer:half_text/chol_shacharit_later"
                    ],
                )
                self.assertEqual(
                    declare.xpath(".//tei:binary/@value", namespaces=NS), ["false"]
                )

    def test_a_footnote_in_the_opening_is_the_half_texts_conditional_on_the_full_text(
        self,
    ):
        # The full text's opening phrases are the half text's file; a footnote the full text sets
        # there is kept in that file, set only inside the full text.
        noted = [
            (
                self.HALF[0][0],
                'None like our God<sup class="footnote-marker">1</sup><i class="footnote">Said thrice.</i>',
            ),
            self.HALF[1],
            *self.OWN,
        ]
        texts = self.convert(noted)
        condition = "urn:x-opensiddur:condition:prayer:half_text/full_text"
        self.assertEqual(
            texts["en"].xpath("//j:transclude/@target", namespaces=NS),
            [T + "prayer:half_text"],
        )
        half = etree.parse(str(self.projects["en"] / "half_text.xml"))
        (note,) = half.xpath("//tei:standOff/tei:note", namespaces=NS)
        self.assertEqual(
            note.xpath("j:condition//tei:f/@name", namespaces=NS), [condition]
        )
        self.assertEqual(note.xpath("string(tei:p)", namespaces=NS), "Said thrice.")
        self.assertIn(
            'None like our <j:divineName>God</j:divineName><tei:anchor xml:id="note_1"/>',
            (self.projects["en"] / "half_text.xml").read_text(),
        )
        for lang in ("he", "en"):
            with self.subTest(lang=lang):
                again = self.place(lang, "again")  # prints the full text
                self.assertEqual(
                    again.xpath("//j:declare//tei:f/@name", namespaces=NS), [condition]
                )
                self.assertEqual(
                    again.xpath("//j:declare//tei:binary/@value", namespaces=NS),
                    ["true"],
                )
                first = self.place(lang, "upon_arising")  # prints the half text
                self.assertEqual(
                    first.xpath("//j:declare//tei:f/@name", namespaces=NS), [condition]
                )
                self.assertEqual(
                    first.xpath("//j:declare//tei:binary/@value", namespaces=NS),
                    ["false"],
                )

    def test_a_later_printing_of_the_full_text_is_a_printing_of_the_half_text_too(self):
        # The full text printed again, wording the half text's phrase otherwise inside its
        # opening: the half text's file keeps that wording under the full text's later printing,
        # which the place declares. (The coverage check inside would fail were it lost.)
        again = [
            self.HALF[0],
            ("אֵין כְּמַלְכֵּנוּ אֵין כְּמוֹשִׁיעֵנוּ", "none like our Sovereign"),
            *self.OWN,
        ]
        self.convert(self.HALF + self.OWN, half_again=again)
        condition = "urn:x-opensiddur:condition:prayer:half_text/chol_shacharit_later"
        half = etree.parse(str(self.projects["en"] / "half_text.xml"))
        conditionals = half.xpath("//tei:body//j:conditional", namespaces=NS)
        self.assertEqual(
            [c.xpath(".//tei:f/@name", namespaces=NS) for c in conditionals],
            [[condition]] * 2,
        )
        self.assertEqual(
            [c.xpath(".//tei:binary/@value", namespaces=NS) for c in conditionals],
            [["false"], ["true"]],
        )
        self.assertIn(
            "none like our Sovereign",
            (self.projects["en"] / "half_text.xml").read_text(),
        )
        for lang in ("he", "en"):
            with self.subTest(lang=lang):
                later = self.place(lang, "later")  # prints the full text again
                self.assertIn(
                    (condition, "true"),
                    list(
                        zip(
                            later.xpath("//j:declare//tei:f/@name", namespaces=NS),
                            later.xpath(
                                "//j:declare//tei:binary/@value", namespaces=NS
                            ),
                        )
                    ),
                )
                again_place = self.place(
                    lang, "again"
                )  # the full text's first printing
                self.assertIn(
                    (condition, "false"),
                    list(
                        zip(
                            again_place.xpath(
                                "//j:declare//tei:f/@name", namespaces=NS
                            ),
                            again_place.xpath(
                                "//j:declare//tei:binary/@value", namespaces=NS
                            ),
                        )
                    ),
                )

    def test_an_instruction_the_text_opens_with_is_the_places(self):
        # The text before runs on into the full text, unmarked: the block is cut where it opens,
        # and the instruction between them goes with the full text's block.
        before = ("<b>הוֹדוּ לַיהוָה</b> כִּי טוֹב", "Give thanks to God for He is good")
        lead = ("", "<small>The Chazzan recites the following:</small>")
        unmarked = (
            self.HALF[0][0].replace("<b>", "").replace("</b>", ""),
            self.HALF[0][1],
        )
        for lang in ("he", "en"):
            texts = self.convert([before, lead, unmarked, self.HALF[1], *self.OWN])
            with self.subTest(lang=lang):
                self.assertEqual(texts[lang].xpath("//tei:note", namespaces=NS), [])
                self.assertEqual(
                    texts[lang].xpath("//j:transclude/@target", namespaces=NS),
                    [T + "prayer:half_text"],
                )
        place = self.place("en", "again")
        (note,) = place.xpath(
            "//tei:note[following-sibling::j:transclude]", namespaces=NS
        )
        self.assertEqual(
            " ".join(note.xpath("string()").split()),
            "The Chazzan recites the following:",
        )

    def assert_in_full(self, texts):
        for text in texts.values():
            self.assertEqual(text.xpath("//j:transclude", namespaces=NS), [])
            self.assertEqual(
                len(
                    text.xpath(
                        "//tei:milestone[@unit='phrase']/@corresp", namespaces=NS
                    )
                ),
                3,
            )


class TestConditionsReachTheFiles(unittest.TestCase):
    def test_a_condition_rubric_becomes_a_conditional_in_both_languages(self):
        text = [
            MORNING[1],
            ("", "<small><i>On Rosh Chodesh add:</i></small>"),
            ("יַעֲלֶה וְיָבוֹא", "May it rise"),
            ("", "<small>When the Holy Ark is opened, say:</small>"),
            MORNING[2],
        ]
        tree = {"Morning": {"Upon Arising": text}, "Blessings": BLESSINGS}
        structure = {
            "Morning": "chol/shacharit",
            "Morning / Upon Arising": "chol/shacharit/upon_arising",
            "Blessings": "berakhot/test",
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_work_dir(root / "sources" / "sefaria" / WORK.key, tree)
            (root / "project").mkdir()
            (root / "registry").mkdir()
            (root / "decisions.yaml").write_text("{}\n")
            (root / "conditions.yaml").write_text(
                "rubrics:\n  - match: '^On Rosh Chodesh add:'\n    when: {holiday: {rosh-hodesh: true}}\n"
                "directives: ['^When the Holy Ark is opened']\n"
                f"leaves:\n  - work: {WORK.key}\n    leaf: Blessings\n    when: {{day-of-week: {{hebrew-day: 2}}}}\n"
            )
            convert_work(
                WORK,
                sourcetexts_root=root / "sources",
                project_directory=root / "project",
                registry_directory=root / "registry",
                urns_path=root / "urns.jsonl",
                index=IncipitIndex(),
                output_directory=root / "out",
                structure_path=write_structure(root / "s.yaml", structure),
                decisions_path=root / "decisions.yaml",
                spellings=Spellings(frozenset(), {}),
                works={WORK.key: WORK},
                equivalents_path=root / "equivalents.yaml",
                conditions_path=root / "conditions.yaml",
            )
            for lang in ("he", "en"):
                found = [
                    etree.parse(str(f)).xpath(
                        "//j:conditional//tei:f/@name", namespaces=NS
                    )
                    for f in (root / "project" / WORK.projects[lang]).glob("*.xml")
                ]
                self.assertIn(["rosh-hodesh"], found)
            report = (root / "out" / f"sefaria_{WORK.key}_report.md").read_text()
            self.assertIn("1× On Rosh Chodesh add:", report)
            # A reviewed directive is not listed as an unmapped condition.
            self.assertIn("not in conditions.yaml (0)", report)
            # The gated leaf, a child of the root, is transcluded conditionally from the index.
            for lang in ("he", "en"):
                index = etree.parse(
                    str(root / "project" / WORK.projects[lang] / "index.xml")
                )
                self.assertEqual(
                    index.xpath(
                        "//j:transclude[preceding-sibling::j:conditional]/@target",
                        namespaces=NS,
                    ),
                    ["urn:x-opensiddur:text:siddur:berakhot/test"],
                )

    def test_an_ending_label_makes_the_ending_it_replaces_said_otherwise(self):
        import dataclasses

        work = dataclasses.replace(WORK, layout="paragraph")
        text = [
            MORNING[1],
            (
                "אַתָּה קָדוֹשׁ: בָּרוּךְ אַתָּה יְהֹוָה הָאֵל הַקָּדוֹשׁ:",
                "You are holy. Blessed are You, Adonoy, the holy God.",
            ),
            (
                '<small>בעשי"ת מסיים:</small> בָּרוּךְ אַתָּה יְהֹוָה הַמֶּֽלֶךְ הַקָּדוֹשׁ:',
                "<i>During the Ten Days:</i> Blessed are You, Adonoy, the holy King.",
            ),
        ]
        tree = {"Morning": {"Upon Arising": text}, "Blessings": BLESSINGS}
        structure = {
            "Morning": "chol/shacharit",
            "Morning / Upon Arising": "chol/shacharit/upon_arising",
            "Blessings": "berakhot/test",
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_work_dir(root / "sources" / "sefaria" / work.key, tree)
            (root / "project").mkdir()
            (root / "registry").mkdir()
            (root / "decisions.yaml").write_text("{}\n")
            (root / "conditions.yaml").write_text(
                "labels:\n  - label: 'בעשי\"ת מסיים'\n    when: {holiday-aggregate: {aseret-ymei-tshuva: true}}\n"
                "    ending: true\n",
                encoding="utf-8",
            )
            convert_work(
                work,
                sourcetexts_root=root / "sources",
                project_directory=root / "project",
                registry_directory=root / "registry",
                urns_path=root / "urns.jsonl",
                index=IncipitIndex(),
                output_directory=root / "out",
                structure_path=write_structure(root / "s.yaml", structure),
                decisions_path=root / "decisions.yaml",
                spellings=Spellings(frozenset(), {}),
                works={work.key: work},
                equivalents_path=root / "equivalents.yaml",
                conditions_path=root / "conditions.yaml",
            )
            (text_file,) = [
                f
                for f in (root / "project" / work.projects["he"]).glob("*.xml")
                if etree.parse(str(f)).xpath("//j:conditional", namespaces=NS)
            ]
            body = etree.tostring(
                etree.parse(str(text_file)).find(".//tei:body", namespaces=NS),
                encoding="unicode",
            )
            otherwise = body[body.index("<j:none>") :]
            otherwise = otherwise[: otherwise.index("<j:endConditional")]
            self.assertIn("הָ<j:divineName>אֵל</j:divineName> הַקָּדוֹשׁ", otherwise)
            self.assertNotIn("אַתָּה קָדוֹשׁ:", otherwise)
            ten_days = body[body.rindex("<j:conditional") :]
            self.assertNotIn("<j:none>", ten_days)
            self.assertIn("הַמֶּֽלֶךְ הַקָּדוֹשׁ", ten_days)

    def test_a_paragraphs_label_governs_that_paragraph_only(self):
        import dataclasses

        work = dataclasses.replace(WORK, layout="paragraph")
        text = [
            MORNING[1],
            (
                "<small>בחורף:</small> מַשִּׁיב הָרֽוּחַ",
                "<i>In winter:</i> Who causes the wind",
            ),
            ("מְכַלְכֵּל חַיִּים בְּחֶֽסֶד", "Who sustains the living"),
        ]
        tree = {"Morning": {"Upon Arising": text}, "Blessings": BLESSINGS}
        structure = {
            "Morning": "chol/shacharit",
            "Morning / Upon Arising": "chol/shacharit/upon_arising",
            "Blessings": "berakhot/test",
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_work_dir(root / "sources" / "sefaria" / work.key, tree)
            (root / "project").mkdir()
            (root / "registry").mkdir()
            (root / "decisions.yaml").write_text("{}\n")
            (root / "conditions.yaml").write_text(
                "labels:\n  - label: 'בחורף'\n    when: {holiday-aggregate: {geshem: true}}\n",
                encoding="utf-8",
            )
            convert_work(
                work,
                sourcetexts_root=root / "sources",
                project_directory=root / "project",
                registry_directory=root / "registry",
                urns_path=root / "urns.jsonl",
                index=IncipitIndex(),
                output_directory=root / "out",
                structure_path=write_structure(root / "s.yaml", structure),
                decisions_path=root / "decisions.yaml",
                spellings=Spellings(frozenset(), {}),
                works={work.key: work},
                equivalents_path=root / "equivalents.yaml",
                conditions_path=root / "conditions.yaml",
            )
            for lang in ("he", "en"):
                (text_file,) = [
                    f
                    for f in (root / "project" / work.projects[lang]).glob("*.xml")
                    if etree.parse(str(f)).xpath("//j:conditional", namespaces=NS)
                ]
                body = etree.tostring(
                    etree.parse(str(text_file)).find(".//tei:body", namespaces=NS),
                    encoding="unicode",
                )
                inside = body[
                    body.index("<j:conditional") : body.index("<j:endConditional")
                ]
                with self.subTest(lang=lang):
                    self.assertIn("geshem", inside)
                    self.assertIn(
                        "מַשִּׁיב" if lang == "he" else "Who causes the wind", inside
                    )
                    self.assertNotIn(
                        "מְכַלְכֵּל" if lang == "he" else "Who sustains", inside
                    )
                    if lang == "en":
                        self.assertIn("In winter:", inside)

    def test_a_text_printed_elsewhere_without_its_condition_is_gated_where_it_is_printed(
        self,
    ):
        # Psalm 130: in the Ten Days after Yishtabach, and among the winter psalms always.
        own = ["שֶׁאֵין לוֹ מָקוֹר בָּאוֹסֶף", "אֶלָּא כָּאן וְעוֹד דְּבָרִים"]
        once = [
            MORNING[1],
            MORNING[2],
            ("", "<small><i>On Rosh Chodesh add:</i></small>"),
            (own[0], "which has no source"),
            (own[1], "but here"),
        ]
        again = [("<b>" + own[0] + "</b>", "which has no source"), (own[1], "but here")]
        tree = {
            "Morning": {"Upon Arising": once, "Again": again},
            "Blessings": BLESSINGS,
        }
        structure = {
            "Morning": "chol/shacharit",
            "Morning / Upon Arising": "chol/shacharit/upon_arising",
            "Morning / Again": "chol/shacharit/again",
            "Blessings": "berakhot/test",
        }
        index = IncipitIndex()
        index.add("urn:x-opensiddur:text:prayer:zeh", words(" ".join(own)))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_work_dir(root / "sources" / "sefaria" / WORK.key, tree)
            (root / "project").mkdir()
            (root / "registry").mkdir()
            (root / "decisions.yaml").write_text("{}\n")
            (root / "conditions.yaml").write_text(
                "rubrics:\n  - match: '^On Rosh Chodesh add:'\n    when: {holiday: {rosh-hodesh: true}}\n"
            )
            plan = convert_work(
                WORK,
                sourcetexts_root=root / "sources",
                project_directory=root / "project",
                registry_directory=root / "registry",
                urns_path=root / "urns.jsonl",
                index=index,
                output_directory=root / "out",
                structure_path=write_structure(root / "s.yaml", structure),
                decisions_path=root / "decisions.yaml",
                spellings=Spellings(frozenset(), {}),
                works={WORK.key: WORK},
                equivalents_path=root / "equivalents.yaml",
                conditions_path=root / "conditions.yaml",
            )
            self.assertEqual(
                sorted(
                    r.urn.rsplit(":", 1)[1]
                    for r in plan.decisions.records.values()
                    if r.kind != "repeat"
                ),
                ["haleluyah_haleli_nafshi", "modeh_ani_lefanekha", "zeh"],
            )
            he = root / "project" / WORK.projects["he"]
            text = etree.parse(str(he / "zeh.xml"))
            self.assertEqual(text.xpath("//j:conditional", namespaces=NS), [])
            first = etree.parse(str(he / "siddur_chol_shacharit_upon_arising.xml"))
            self.assertEqual(
                first.xpath(
                    "//j:transclude[preceding-sibling::j:conditional]/@target",
                    namespaces=NS,
                ),
                ["urn:x-opensiddur:text:prayer:zeh"],
            )
            second = etree.parse(str(he / "siddur_chol_shacharit_again.xml"))
            self.assertEqual(second.xpath("//j:conditional", namespaces=NS), [])


class TestLeafNames(unittest.TestCase):
    LEAVES = ("Morning / Upon Arising", "Morning / Amidah", "Blessings")

    def test_a_leaf_name_no_work_has_is_reported(self):
        equivalents = Equivalents(
            texts=(
                Choice(("א",), T + "prayer:a", leaf="Morning"),
                Choice(("א",), T + "prayer:a", leaf=("Blessings", "Morning / Missing")),
            ),
            joins=(Join(("ב",), leaf="Morning / Amidah"),),
            borrowed=(Borrowed("w", "Morning", (T + "prayer:a",), "note"),),
        )
        conditions = Conditions(
            leaves=(LeafGate("w", "Morning / Amidah", True),),
            insertions=(
                Insertion(
                    "Korbanot (Israel)",
                    T + "prayer:a",
                    "x",
                    "x",
                    "y",
                    "y",
                    True,
                    "note",
                ),
            ),
        )
        # A choice may name a section; a borrowed leaf and the conditions name leaves.
        self.assertEqual(
            unknown_leaves(equivalents, conditions, self.LEAVES),
            ["Korbanot (Israel)", "Morning", "Morning / Missing"],
        )
        self.assertEqual(unknown_leaves(Equivalents(), Conditions(), self.LEAVES), [])

    def test_the_tables_are_checked_against_the_downloaded_works(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sources = root / "sources"
            equivalents = root / "equivalents.yaml"
            equivalents.write_text(
                f"texts:\n  - opens: אבג\n    leaf: Morning / Upon Arising\n"
                f"    urn: {T}prayer:a\n",
                encoding="utf-8",
            )
            conditions = root / "conditions.yaml"
            conditions.write_text("{}\n", encoding="utf-8")
            # Not downloaded: nothing to check against, and so no error.
            check_leaf_names([WORK], sources, equivalents, conditions)
            write_work_dir(sources / "sefaria" / WORK.key)
            check_leaf_names([WORK], sources, equivalents, conditions)
            equivalents.write_text(
                f"texts:\n  - opens: אבג\n    leaf: Upon Arising\n    urn: {T}prayer:a\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(LeafNameError, "Upon Arising"):
                check_leaf_names([WORK], sources, equivalents, conditions)


class TestConvertWork(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.sources = root / "sources"
        write_work_dir(self.sources / "sefaria" / WORK.key)
        self.projects = root / "project"
        self.projects.mkdir()
        self.registry = root / "registry"
        self.registry.mkdir()
        (self.registry / "prayer.jsonl").write_text("")
        self.urns = root / "urns.jsonl"
        self.structure = write_structure(root / "structure.yaml")
        self.output = root / "out"
        self.index = IncipitIndex()
        self.index.add(
            T + "prayer:modeh_ani", words(" ".join(h for h, _ in MORNING[1:3]))
        )

    def convert(self, **kwargs):
        # Synthetic configuration throughout: no real spellings, decisions, works, equivalents
        # or conditions (the paths below are not there, and so are empty).
        decisions = Path(self.tmp.name) / "decisions.yaml"
        decisions.write_text("{}\n")
        kwargs.setdefault("equivalents_path", Path(self.tmp.name) / "equivalents.yaml")
        kwargs.setdefault("conditions_path", Path(self.tmp.name) / "conditions.yaml")
        kwargs.setdefault("corrections_path", Path(self.tmp.name) / "corrections.yaml")
        return convert_work(
            WORK,
            sourcetexts_root=self.sources,
            project_directory=self.projects,
            registry_directory=self.registry,
            urns_path=self.urns,
            index=self.index,
            output_directory=self.output,
            structure_path=self.structure,
            decisions_path=decisions,
            spellings=Spellings(frozenset(), {}),
            works={WORK.key: WORK},
            **kwargs,
        )

    def test_writes_parallel_projects(self):
        plan = self.convert(do_register=True)
        he = self.projects / WORK.projects["he"]
        en = self.projects / WORK.projects["en"]
        self.assertEqual(
            sorted(p.name for p in he.iterdir()), sorted(p.name for p in en.iterdir())
        )
        self.assertIn("modeh_ani.xml", {p.name for p in he.iterdir()})
        self.assertIn(
            "siddur_chol_shacharit_upon_arising.xml", {p.name for p in he.iterdir()}
        )

        index = etree.parse(str(he / "index.xml"))
        self.assertEqual(
            index.xpath("//j:transclude/@target", namespaces=NS),
            [T + "siddur:chol/shacharit", T + "siddur:berakhot/test"],
        )
        self.assertEqual(
            index.xpath("//tei:idno[@type='sefaria']/text()", namespaces=NS),
            [WORK.versions["he"]],
        )

        leaf = etree.parse(str(en / "siddur_chol_shacharit_upon_arising.xml"))
        self.assertEqual(
            leaf.xpath("//j:transclude/@target", namespaces=NS)[0],
            T + "prayer:modeh_ani",
        )
        self.assertEqual(
            leaf.xpath(
                "normalize-space((//tei:note[@type='instruction'])[1])", namespaces=NS
            ),
            "Upon waking, say:",
        )
        he_leaf = etree.parse(str(he / "siddur_chol_shacharit_upon_arising.xml"))
        self.assertEqual(
            he_leaf.xpath("//tei:note", namespaces=NS), []
        )  # English-only rubrics

        kinds = sorted(r.kind for r in plan.decisions.decided)
        self.assertEqual(kinds, ["existing", "new", "new", "new"])
        registered = [
            json.loads(line)["urn"]
            for line in (self.registry / "prayer.jsonl").read_text().splitlines()
        ]
        self.assertTrue(all(u.startswith(T + "prayer:") for u in registered))
        self.assertNotIn(T + "prayer:modeh_ani", registered)
        siddur = [
            json.loads(line)["urn"]
            for line in (self.registry / "siddur.jsonl").read_text().splitlines()
        ]
        self.assertIn(T + "siddur:chol/shacharit/upon_arising", siddur)
        self.assertIn(T + "siddur:chol", siddur)  # a parent place
        self.assertTrue((self.output / f"sefaria_{WORK.key}_report.md").exists())

    def test_a_second_run_decides_nothing_and_changes_nothing(self):
        self.convert(do_register=True)
        he = self.projects / WORK.projects["he"]
        before = {p.name: p.read_text() for p in he.iterdir()}
        registry_before = (self.registry / "prayer.jsonl").read_text()
        plan = self.convert(do_register=True)
        self.assertEqual(plan.decisions.decided, [])
        self.assertEqual({p.name: p.read_text() for p in he.iterdir()}, before)
        self.assertEqual((self.registry / "prayer.jsonl").read_text(), registry_before)

    def test_a_version_no_longer_cc_by_is_refused(self):
        manifest_path = self.sources / "sefaria" / WORK.key / "manifest.json"
        manifest = json.loads(manifest_path.read_text())
        manifest["files"]["en.json"]["license"] = "CC-BY-NC"
        manifest_path.write_text(json.dumps(manifest))
        with self.assertRaisesRegex(ConvertError, "CC-BY-NC"):
            self.convert()

    def test_stale_files_are_removed(self):
        he = self.projects / WORK.projects["he"]
        he.mkdir(parents=True)
        (he / "left_over.xml").write_text("<x/>")
        self.convert()
        self.assertFalse((he / "left_over.xml").exists())


class TestWordsInNoFile(unittest.TestCase):
    """No word of the source may end up in no file: a repeat covers its block, or the rest is a
    text of its own; what is written is checked against the source; a later printing's heading
    is the place's label."""

    REPEATED = [
        ("<b>מוֹדֶה אֲנִי</b> לְפָנֶֽיךָ", "I give thanks to You"),
        ("מֶֽלֶךְ חַי וְקַיָּם", "living and everlasting King"),
    ]
    # the second leaf prints the text again and runs on, unmarked, into words of its own
    MORE = [
        ("שֶׁאֵין לוֹ מָקוֹר בָּאוֹסֶף", "that has no source"),
        ("וְעוֹד מִלִּים רַבּוֹת", "and many more words"),
    ]

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.sources = root / "sources"
        self.projects = root / "project"
        self.projects.mkdir()
        self.registry = root / "registry"
        self.registry.mkdir()
        (self.registry / "prayer.jsonl").write_text("")
        self.urns = root / "urns.jsonl"
        self.output = root / "out"
        for name in (
            "decisions.yaml",
            "equivalents.yaml",
            "conditions.yaml",
            "corrections.yaml",
        ):
            (root / name).write_text("{}\n" if name == "decisions.yaml" else "")
        self.tree = {"First": self.REPEATED, "Second": self.REPEATED + self.MORE}
        write_work_dir(self.sources / "sefaria" / WORK.key, self.tree)
        self.structure = write_structure(
            root / "structure.yaml", {"First": "a/first", "Second": "a/second"}
        )

    def convert(self):
        root = Path(self.tmp.name)
        return convert_work(
            WORK,
            sourcetexts_root=self.sources,
            project_directory=self.projects,
            registry_directory=self.registry,
            urns_path=self.urns,
            index=IncipitIndex(),
            output_directory=self.output,
            structure_path=self.structure,
            decisions_path=root / "decisions.yaml",
            spellings=Spellings(frozenset(), {}),
            works={WORK.key: WORK},
            equivalents_path=root / "equivalents.yaml",
            conditions_path=root / "conditions.yaml",
            corrections_path=root / "corrections.yaml",
        )

    def records(self):
        return [json.loads(line) for line in self.urns.read_text().splitlines()]

    def test_a_stale_repeat_record_over_a_longer_block_is_decided_again_and_nothing_is_lost(
        self,
    ):
        plan = self.convert()
        kinds = sorted((r["leaf"], r["block"], r["kind"]) for r in self.records())
        self.assertEqual(
            kinds, [("First", 1, "new"), ("Second", 1, "repeat"), ("Second", 3, "new")]
        )
        # An older run recorded the whole of the second leaf's block as a repeat: current by its
        # hash (the words have not changed), yet it does not cover the block.
        from opensiddur.importer.sefaria.blocks import TextBlock
        from opensiddur.importer.sefaria.match import block_hash

        whole = TextBlock(
            None,
            [
                p
                for i in plan.items["Second"]
                if isinstance(i, TextBlock)
                for p in i.pairs
            ],
        )
        stale = [r for r in self.records() if r["leaf"] != "Second"]
        repeat = next(
            r for r in self.records() if r["leaf"] == "Second" and r["block"] == 1
        )
        stale.append(
            dict(repeat, as_of=block_hash(whole), evidence=["an old decision"])
        )
        self.urns.write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in stale)
        )
        for project in self.projects.iterdir():  # the files the old run would have left
            for path in project.glob("sheein_*.xml"):
                path.unlink()
        plan = self.convert()
        self.assertEqual(
            sorted((r["leaf"], r["block"], r["kind"]) for r in self.records()), kinds
        )
        self.assertEqual(
            [(r.leaf, r.block) for r in plan.decisions.lapsed], [("Second", 1)]
        )
        second = etree.parse(
            str(self.projects / WORK.projects["he"] / "siddur_a_second.xml")
        )
        self.assertEqual(len(second.xpath("//j:transclude", namespaces=NS)), 2)
        report = (self.output / f"sefaria_{WORK.key}_report.md").read_text()
        self.assertIn("## Words of the source in no file (0 runs)", report)

    def test_check_repeats_refuses_a_repeat_that_does_not_cover_its_block(self):
        plan = self.convert()
        from opensiddur.importer.sefaria.blocks import TextBlock

        first, rest = [i for i in plan.items["Second"] if isinstance(i, TextBlock)]
        # make the rest a repeat of the first text: its words are not the first printing's
        record = plan.record("Second", rest)
        plan.decisions.records[record.key] = record.__class__(
            record.work,
            record.leaf,
            record.block,
            plan.record("Second", first).urn,
            "repeat",
            record.incipit,
            record.as_of,
            record.evidence,
        )
        with self.assertRaisesRegex(ConvertError, "does not cover its block"):
            check_repeats(plan)

    def test_words_in_no_file_fail_the_conversion_after_the_report(self):
        from unittest import mock

        from opensiddur.importer.sefaria.coverage import (
            Coverage,
            CoverageError,
            Missing,
        )

        found = Coverage(
            missing=[
                Missing(WORK.key, "Second", "he", 3, "text", ("a", "b"), ("a", "b"))
            ]
        )
        with mock.patch(
            "opensiddur.importer.sefaria.convert.check_plan", return_value=found
        ):
            with self.assertRaisesRegex(CoverageError, "Second / he 3"):
                self.convert()
        report = (self.output / f"sefaria_{WORK.key}_report.md").read_text()
        self.assertIn("## Words of the source in no file (1 runs)", report)
        self.assertIn("Second / he 3: missing 'a b'", report)
        self.assertTrue(self.urns.exists())  # the decisions are kept for the review

    def test_a_later_printings_heading_is_the_places_label(self):
        self.tree = {
            "First": self.REPEATED,
            "Second": [("<b>תהלים סז</b>", "<b>Psalm 67</b>")] + self.REPEATED,
        }
        write_work_dir(self.sources / "sefaria" / WORK.key, self.tree)
        self.convert()
        for lang, text in (("he", "תהלים סז"), ("en", "Psalm 67")):
            with self.subTest(lang=lang):
                second = etree.parse(
                    str(self.projects / WORK.projects[lang] / "siddur_a_second.xml")
                )
                labels = second.xpath(
                    "//tei:body/tei:div/tei:label/text()", namespaces=NS
                )
                self.assertEqual(labels, [text])
                self.assertEqual(
                    second.xpath("//tei:body/tei:div/*[last()]", namespaces=NS)[0].tag,
                    f"{{{NS['j']}}}transclude",
                )
        # the heading the first printing shares is the text's own: no label
        self.tree = {
            "First": [("<b>תהלים סז</b>", "<b>Psalm 67</b>")] + self.REPEATED,
            "Second": [("<b>תהלים סז</b>", "<b>Psalm 67</b>")] + self.REPEATED,
        }
        write_work_dir(self.sources / "sefaria" / WORK.key, self.tree)
        self.urns.write_text("")
        self.convert()
        second = etree.parse(
            str(self.projects / WORK.projects["he"] / "siddur_a_second.xml")
        )
        self.assertEqual(
            second.xpath("//tei:body/tei:div/tei:label", namespaces=NS), []
        )


if __name__ == "__main__":
    unittest.main()


class TestInsideAndAsterisks(unittest.TestCase):
    """A leaf said inside another leaf's order (``conditions.yaml`` inside), navigation rubrics,
    and the check that no asterisk survives."""

    HOST = [
        ("<b>רְצֵה</b> יְהֹוָה אֱלֹהֵינוּ בְּעַמְּךָ", "Be pleased, Adonoy our God, with Your people"),
        (
            "",
            "<small>During the repetition the Kohanim advance to the Ark and say the following, page 000.</small>",
        ),
        (
            "<b>וְתֶחֱזֶינָה</b> עֵינֵינוּ בְּשׁוּבְךָ לְצִיּוֹן",
            "May our eyes behold Your return to Zion",
        ),
        (
            "<b>הַטוֹב</b> שִׁמְךָ וּלְךָ נָאֶה לְהוֹדוֹת",
            "The Beneficent is Your name and to You it is fitting to give thanks",
        ),
        (
            "",
            "<small>When Kohanim are present, the Birkas Kohanim is recited here. If not, the Chazzan recites:</small>",
        ),
        (
            "<b>אֱלֹהֵינוּ</b> וֵאלֹהֵי אֲבוֹתֵינוּ בָּרְכֵנוּ",
            "Our God and God of our fathers, bless us",
        ),
        ("<b>שִׂים</b> שָׁלוֹם טוֹבָה וּבְרָכָה", "Grant peace, goodness and blessing"),
    ]
    KOHANIM = [
        (
            "",
            "<small>Even though the kohanim are commanded to bless every day, they bless at Musaf.</small>",
        ),
        (
            "",
            "<small>After the Chazzan's recital of Retzeh, the following is recited:</small>",
        ),
        (
            "<b>וְתֵעָרֵב</b> לְפָנֶיךָ עֲתִירָתֵנוּ כְּעוֹלָה",
            "May our prayer be sweet before You as a burnt-offering",
        ),
        ("", "<small>The following prayer is said silently by the Kohanim.</small>"),
        ("<b>יְהִי רָצוֹן</b> מִלְּפָנֶיךָ שֶׁתְּהֵא הַבְּרָכָה", "May it be Your will that this blessing"),
        ("<b>יְבָרֶכְךָ</b> יְהֹוָה וְיִשְׁמְרֶךָ", "May Adonoy bless you and guard you"),
    ]
    TABLE = """
definitions:
  bless: &bless {all: [{quorum: {minyan: true}}, {recitation: {repetition: true}}, {practice: {birkat-kohanim: true}}]}
rubrics:
  - match: "^When Kohanim are present, the Birkas Kohanim is recited here"
    when: {all: [{quorum: {minyan: true}}, {recitation: {repetition: true}}, {none: [{practice: {birkat-kohanim: true}}]}]}
paratext:
  when: {paratext: {include: true}}
  rubrics: ["^Even though the kohanim"]
directives: ["^After the Chazzan's recital of"]
inside:
  - work: test_siddur
    leaf: "Festival / Kohanim"
    into: "Festival / Musaf"
    when: *bless
    parts:
      - place: regalim/kohanim/avodah
        rubric: "^During the repetition the Kohanim advance"
        instead_of: urn:x-opensiddur:text:prayer:vetechezeinah
        otherwise_note: "When the Kohanim do not bless the congregation:"
      - opens: "^The following prayer is said silently by the Kohanim"
        after: urn:x-opensiddur:text:prayer:hatov
        note: "When the Kohanim bless the congregation:"
"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.index = IncipitIndex()
        for urn, segments in (
            ("vetechezeinah", self.HOST[2:3]),
            ("hatov", self.HOST[3:4]),
        ):
            self.index.add(T + "prayer:" + urn, words(" ".join(h for h, _ in segments)))

    def convert(self, tree, structure, table=""):
        root = self.root
        write_work_dir(root / "sources" / "sefaria" / WORK.key, tree)
        (root / "project").mkdir(exist_ok=True)
        (root / "registry").mkdir(exist_ok=True)
        (root / "decisions.yaml").write_text("{}\n")
        (root / "conditions.yaml").write_text(table, encoding="utf-8")
        return convert_work(
            WORK,
            sourcetexts_root=root / "sources",
            project_directory=root / "project",
            registry_directory=root / "registry",
            urns_path=root / "urns.jsonl",
            index=self.index,
            output_directory=root / "out",
            do_register=True,
            structure_path=write_structure(root / "s.yaml", structure),
            decisions_path=root / "decisions.yaml",
            spellings=Spellings(frozenset(), {}),
            works={WORK.key: WORK},
            equivalents_path=root / "equivalents.yaml",
            conditions_path=root / "conditions.yaml",
        )

    def read(self, lang, stem):
        return etree.parse(
            str(self.root / "project" / WORK.projects[lang] / f"{stem}.xml")
        )

    def test_a_leaf_said_inside_another_is_written_in_parts_and_set_in_place(self):
        tree = {"Festival": {"Musaf": self.HOST, "Kohanim": self.KOHANIM}}
        structure = {
            "Festival": "regalim",
            "Festival / Musaf": "regalim/musaf",
            "Festival / Kohanim": "regalim/kohanim",
        }
        plan = self.convert(
            tree, structure, self.TABLE
        )  # (the coverage check inside passes: nothing is lost)
        for lang in ("he", "en"):
            with self.subTest(lang=lang):
                # the parent transcludes the host leaf only
                self.assertEqual(
                    self.read(lang, "siddur_regalim").xpath(
                        "//j:transclude/@target", namespaces=NS
                    ),
                    [T + "siddur:shalosh_regalim/musaf"],
                )
                host = self.read(lang, "siddur_regalim_musaf")
                targets = host.xpath("//j:transclude/@target", namespaces=NS)
                self.assertEqual(
                    targets[1], T + "siddur:shalosh_regalim/kohanim/avodah"
                )
                self.assertEqual(targets[2], T + "prayer:vetechezeinah")
                self.assertEqual(targets[3], T + "prayer:hatov")
                self.assertEqual(targets[4], T + "siddur:shalosh_regalim/kohanim")
                conditionals = host.xpath("//j:conditional", namespaces=NS)
                self.assertEqual(
                    [
                        c.xpath("boolean(.//j:none)", namespaces=NS)
                        for c in conditionals
                    ],
                    [False, True, False, True],
                )  # the part, vetechezeinah, the part, the Chazzan's blessing
                self.assertEqual(
                    [
                        c.xpath(
                            "count(.//tei:f[@name='birkat-kohanim'])", namespaces=NS
                        )
                        for c in conditionals
                    ],
                    [1.0] * 4,
                )
                # the parts: the first without the leaf's heading, the second with it
                avodah = self.read(lang, "siddur_regalim_kohanim_avodah")
                self.assertEqual(avodah.xpath("//tei:head", namespaces=NS), [])
                self.assertEqual(
                    avodah.xpath("//j:transclude/@target", namespaces=NS)[-1:],
                    [T + "prayer:vetearev_lefanekha_atiratenu"],
                )
                rest = self.read(lang, "siddur_regalim_kohanim")
                self.assertEqual(len(rest.xpath("//tei:head", namespaces=NS)), 1)
                self.assertEqual(len(rest.xpath("//j:transclude", namespaces=NS)), 2)
                self.assertFalse(
                    (
                        self.root
                        / "project"
                        / WORK.projects[lang]
                        / "siddur_regalim_kohanim.xml"
                    )
                    .read_text()
                    .count("Even though")
                    and lang == "he"
                )
        en = self.read("en", "siddur_regalim_musaf")
        notes = [
            " ".join(n.xpath("string()").split())
            for n in en.xpath("//j:conditional/tei:note", namespaces=NS)
        ]
        self.assertEqual(notes[0][:40], "During the repetition the Kohanim advanc")
        self.assertEqual(
            notes[1:3],
            [
                "When the Kohanim do not bless the congregation:",
                "When the Kohanim bless the congregation:",
            ],
        )
        self.assertEqual(
            en.xpath("//tei:div/tei:note", namespaces=NS), []
        )  # the book's rubric stands only as the note
        # The essay opening the book's Birkas Kohanim section is the leaf's paratext: it goes with
        # the part at the leaf's own place, under its heading, not inside the repetition where the
        # first part (ותערב, after Retzeh) is said.
        avodah = self.read("en", "siddur_regalim_kohanim_avodah")
        self.assertEqual(avodah.xpath("//j:conditional", namespaces=NS), [])
        self.assertNotIn(
            "Even though", avodah.xpath("string(//tei:div)", namespaces=NS)
        )
        rest = self.read("en", "siddur_regalim_kohanim")
        (paratext,) = rest.xpath("//j:conditional", namespaces=NS)
        self.assertEqual(paratext.xpath(".//tei:f/@name", namespaces=NS), ["include"])
        self.assertIn(
            "Even though",
            rest.xpath(
                "string(//j:conditional/following-sibling::tei:note[1])", namespaces=NS
            ),
        )
        self.assertEqual(
            rest.xpath("//tei:div/*[1]", namespaces=NS)[0].tag, f"{{{NS['tei']}}}head"
        )
        self.assertEqual(
            rest.xpath("//tei:div/*[2]", namespaces=NS)[0].tag,
            f"{{{NS['j']}}}conditional",
        )
        self.assertEqual(plan.structure["Festival / Kohanim"], "regalim/kohanim")
        siddur = [
            json.loads(line)["urn"]
            for line in (self.root / "registry" / "siddur.jsonl")
            .read_text()
            .splitlines()
        ]
        self.assertIn(T + "siddur:shalosh_regalim/kohanim/avodah", siddur)
        self.assertIn(T + "siddur:shalosh_regalim/kohanim", siddur)

    def test_a_navigation_rubric_is_transformed_and_listed_with_its_reason(self):
        from opensiddur.importer.sefaria.coverage import transformed_segments

        text = [
            ("<b>אַתָּה קָדוֹשׁ</b> וְשִׁמְךָ קָדוֹשׁ", "You are holy and Your name is holy"),
            (
                "",
                "<small>During the Ten Days of Penitence, continue at the asterisk (*) below</small>",
            ),
            ("הָאֵל הַקָּדוֹשׁ", "the holy Almighty"),
            ("", "<small>*During the Ten Days of Penitence:</small>"),
            ("הַמֶּלֶךְ הַקָּדוֹשׁ", "the holy King"),
        ]
        table = (
            "rubrics:\n  - match: '^During the Ten Days of Penitence, continue at the asterisk'\n"
            "    when: {none: [{holiday-aggregate: {aseret-ymei-tshuva: true}}]}\n    navigation: true\n"
            "  - match: '^During the Ten Days of Penitence:'\n    when: {holiday-aggregate: {aseret-ymei-tshuva: true}}\n"
        )
        plan = self.convert({"Amidah": text}, {"Amidah": "chol/amidah"}, table)
        self.assertEqual(
            transformed_segments(plan),
            {
                "Amidah": {
                    ("en", 2): [
                        (
                            (
                                "during",
                                "the",
                                "ten",
                                "days",
                                "of",
                                "penitence",
                                "continue",
                                "at",
                                "the",
                                "asterisk",
                                "below",
                            ),
                            "navigation",
                        )
                    ]
                }
            },
        )
        report = (self.root / "out" / f"sefaria_{WORK.key}_report.md").read_text()
        # (whole, though the Ten Days' own label shares some of its words: a navigation rubric is
        # never written, so its words are never found)
        self.assertIn(
            "en 2: missing 'during the ten days of penitence continue at the asterisk below' [navigation]",
            report,
        )
        (stem,) = [
            p.stem
            for p in (self.root / "project" / WORK.projects["en"]).glob("*.xml")
            if p.stem.startswith("attah")
        ]
        en = self.read("en", stem)
        conditionals = en.xpath("//j:conditional", namespaces=NS)
        self.assertEqual(
            [c.xpath("boolean(tei:note)", namespaces=NS) for c in conditionals],
            [False, True],
        )
        self.assertEqual(
            en.xpath("normalize-space(//j:conditional[2]/tei:note)", namespaces=NS),
            "During the Ten Days of Penitence:",
        )
        for path in (self.root / "project").rglob("*.xml"):
            self.assertNotIn("*", path.read_text(encoding="utf-8"), path.name)

    def test_an_asterisk_in_a_file_about_to_be_written_fails_unless_kept(self):
        from opensiddur.importer.sefaria.conditions import Conditions
        from opensiddur.importer.sefaria.convert import ProjectFiles, check_asterisks

        files = ProjectFiles(
            {"a": "<tei:p>fine</tei:p>", "b": "<tei:p>a line\n*Blessed are You</tei:p>"}
        )
        with self.assertRaisesRegex(ConvertError, r"test-en/b.xml: \*Blessed are You"):
            check_asterisks(files, Conditions(), "test-en")
        import re as _re

        check_asterisks(
            files, Conditions(kept_asterisks=(_re.compile(r"^\*Blessed"),)), "test-en"
        )
        check_asterisks(
            ProjectFiles({"a": "<tei:p>fine</tei:p>"}), Conditions(), "test-en"
        )


class TestPassageEndingRubrics(unittest.TestCase):
    """A directive rubric between a condition's passage and the rest of a text closes the
    passage, so the rest is said unconditionally: the Chazzan's fast-day seal of Aneinu, after
    "Continue: ... The Chazzan, however, concludes:", would be said at every Minchah. Such a
    rubric is listed for review unless the table holds it."""

    import re as _re

    from opensiddur.importer.sefaria.conditions import RubricCondition as _Rubric

    FAST = {"holiday-aggregate": {"minor-fast": True}}
    TEXT = [
        ("<b>שְׁמַע קוֹלֵנוּ</b> יְהֹוָה אֱלֹהֵינוּ", "Hear our voice"),
        (
            "",
            "<small>On Fast days during Mincha, the following petition is added here:</small>",
        ),
        ("עֲנֵנוּ יְהֹוָה עֲנֵנוּ", "Answer us, Adonoy, answer us"),
        ("בְּכָל עֵת צָרָה וְצוּקָה:", "in all times of trouble and distress."),
        (
            "",
            "<small>Continue: “for You hear the prayers.” The Chazzan, however, concludes:</small>",
        ),
        (
            "בָּרוּךְ אַתָּה יְהֹוָה הָעוֹנֶה בְּעֵת צָרָה:",
            "Blessed are You, Adonoy, Who answers in time of trouble.",
        ),
        ("כִּי אַתָּה שׁוֹמֵעַ תְּפִלַּת עַמְּךָ", "for You hear the prayers of Your people"),
    ]

    def items(self, segments):
        from opensiddur.importer.sefaria.align import align_leaf
        from opensiddur.importer.sefaria.blocks import divide
        from opensiddur.importer.sefaria.source import Leaf

        he, en = zip(*segments)
        return divide(
            align_leaf(Leaf(("L",), (("L", "L"),), tuple(he), tuple(en))).pairs
        )

    def table(self, *rubrics, directives=()):
        return Conditions(
            rubrics=tuple(
                self._Rubric(self._re.compile(m), when) for m, when in rubrics
            ),
            directives=tuple(self._re.compile(d) for d in directives),
        )

    def test_a_rubric_ending_a_conditional_passage_before_more_words_is_listed(self):
        table = self.table(("^On Fast days during Mincha", self.FAST))
        self.assertEqual(
            passage_ending_rubrics(self.items(self.TEXT), table),
            ["Continue: “for You hear the prayers.” The Chazzan, however, concludes:"],
        )

    def test_a_rubric_the_table_holds_is_not_listed(self):
        # a condition rubric gates the words after it; a reviewed directive is not a condition
        chazzan = (
            "^Continue: .for You hear the prayers.. The Chazzan, however, concludes:",
            {"all": [self.FAST, {"recitation": {"repetition": True}}]},
        )
        self.assertEqual(
            passage_ending_rubrics(
                self.items(self.TEXT),
                self.table(("^On Fast days during Mincha", self.FAST), chazzan),
            ),
            [],
        )
        self.assertEqual(
            passage_ending_rubrics(
                self.items(self.TEXT),
                self.table(
                    ("^On Fast days during Mincha", self.FAST),
                    directives=("^Continue:",),
                ),
            ),
            [],
        )

    def test_a_rubric_inside_a_passage_through_ends_is_not_listed(self):
        # Lecha Dodi's "Refrain:" among the stanzas the festivals skip, which run through the
        # refrain before ימין ושמאל
        text = [
            ("<b>לְכָה דוֹדִי</b> לִקְרַאת כַּלָּה", "Come my Beloved"),
            ("", "<small>On Yom Tov skip to יָמִין וּשְׂמֹאל</small>"),
            ("מִקְדַּשׁ מֶלֶךְ עִיר מְלוּכָה", "Sanctuary of the King"),
            ("", "<small>Refrain:</small>"),
            ("לְכָה דוֹדִי לִקְרַאת כַּלָּה", "Come my Beloved"),
            ("", "<small>Refrain:</small>"),
            ("יָמִין וּשְׂמֹאל תִּפְרוֹצִי", "Right and left"),
        ]
        skip = {"none": [{"holiday-aggregate": {"yom-tov": True}}]}
        without = self.table(("^On Yom Tov skip to", skip))
        self.assertEqual(
            passage_ending_rubrics(self.items(text), without), ["Refrain:"]
        )
        with_through = Conditions(
            rubrics=(
                self._Rubric(
                    self._re.compile("^On Yom Tov skip to"),
                    skip,
                    through=tuple(words("לכה דודי לקראת כלה")),
                ),
            )
        )
        # the first "Refrain:" is inside the passage; the second comes after it ended at its
        # last words, and closes nothing
        self.assertEqual(passage_ending_rubrics(self.items(text), with_through), [])

    def test_a_rubric_after_the_last_phrase_or_before_the_passage_is_not_listed(self):
        table = self.table(("^On Fast days during Mincha", self.FAST))
        # the rubric ends the text: nothing after it is left ungated
        self.assertEqual(passage_ending_rubrics(self.items(self.TEXT[:5]), table), [])
        # a rubric between the condition and the first words it governs leads into the passage
        led = [*self.TEXT[:2], ("", "<small>Chazzan:</small>"), *self.TEXT[2:4]]
        self.assertEqual(passage_ending_rubrics(self.items(led), table), [])
        # a rubric with no condition before it closes no passage
        self.assertEqual(
            passage_ending_rubrics(self.items([self.TEXT[0], *self.TEXT[4:]]), table),
            [],
        )
