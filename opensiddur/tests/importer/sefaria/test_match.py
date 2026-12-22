import tempfile
import unittest
from pathlib import Path

from opensiddur.common.validate_names import Spellings
from opensiddur.importer.sefaria.align import align_leaf
from opensiddur.importer.sefaria.blocks import TextBlock, divide
from opensiddur.importer.sefaria.match import (
    TextRecord,
    decide_work,
    later_text,
    load_records,
    mint,
    quoted_words,
    save_records,
    verse_length,
    verse_run,
)
from opensiddur.importer.sefaria.phrases import skeleton
from opensiddur.importer.sefaria.source import Leaf
from opensiddur.importer.util.incipit import IncipitIndex, words

T = "urn:x-opensiddur:text:"
NO_SPELLINGS = Spellings(frozenset(), {})

MODEH = ["<b>מוֹדֶה אֲנִי</b> לְפָנֶֽיךָ", "מֶֽלֶךְ חַי וְקַיָּם", "שֶׁהֶחֱזַֽרְתָּ בִּי נִשְׁמָתִי בְּחֶמְלָה", "רַבָּה אֱמוּנָתֶֽךָ"]
UNKNOWN = ["<b>זֶה טֶקְסְט</b> חָדָשׁ לְגַמְרֵי", "שֶׁאֵין לוֹ מָקוֹר בָּאוֹסֶף"]
PART_A = ["<b>יִתְגַּדַּל וְיִתְקַדַּשׁ</b> שְׁמֵהּ רַבָּא", "בְּעָלְמָא דִּי בְרָא כִרְעוּתֵהּ"]
PART_B = ["יְהֵא שְׁלָמָא רַבָּא מִן שְׁמַיָּא", "וְחַיִּים עָלֵינוּ וְעַל כָּל יִשְׂרָאֵל"]


def items(*hebrew: str):
    segments = list(hebrew)
    return divide(
        align_leaf(
            Leaf(("L",), (("L", "L"),), tuple(segments), tuple("e" for _ in segments))
        ).pairs
    )


def index_of(**texts) -> IncipitIndex:
    index = IncipitIndex()
    for urn, text in texts.items():
        index.add(T + urn.replace("__", "/").replace("_c_", ":"), words(text))
    return index


def decide(leaves, index=None, records=None, phrases=None):
    return decide_work(
        "w",
        leaves,
        index or IncipitIndex(),
        records or {},
        set(),
        recorded_phrases=phrases,
        spellings=NO_SPELLINGS,
    )


VERSES = [
    "אַשְׁרֵי הָאִישׁ אֲשֶׁר לֹא הָלַךְ בַּעֲצַת רְשָׁעִים",
    "כִּי אִם בְּתוֹרַת יְהֹוָה חֶפְצוֹ וּבְתוֹרָתוֹ יֶהְגֶּה",
    "וְהָיָה כְּעֵץ שָׁתוּל עַל פַּלְגֵי מָיִם",
    "לֹא כֵן הָרְשָׁעִים כִּי אִם כַּמֹּץ",
]


def verses_index(count: int = len(VERSES)) -> IncipitIndex:
    """Psalm 1 as the index holds a chapter: each verse's opening collected past its end."""
    index = IncipitIndex()
    for n in range(count):
        index.add(f"{T}bible:psalms/1/{n + 1}", words(" ".join(VERSES[n:])))
        index.length_of[f"{T}bible:psalms/1/{n + 1}"] = len(words(VERSES[n]))
    return index


class TestVerseRun(unittest.TestCase):
    def test_consecutive_verses_to_the_end_of_the_block(self):
        block = words(" ".join(VERSES[1:3]))
        self.assertEqual(
            verse_run(T + "bible:psalms/1/2", block, verses_index()),
            T + "bible:psalms/1/2-3",
        )

    def test_the_first_verse_to_the_last_is_the_chapter(self):
        block = words(" ".join(VERSES))
        self.assertEqual(
            verse_run(T + "bible:psalms/1/1", block, verses_index()),
            T + "bible:psalms/1",
        )

    def test_verses_then_words_of_its_own_are_not_a_run(self):
        block = words(" ".join(VERSES[1:3] + UNKNOWN))
        self.assertIsNone(verse_run(T + "bible:psalms/1/2", block, verses_index()))

    def test_a_word_the_source_splits_in_two_still_opens_its_verse(self):
        split = VERSES[2].replace("וְהָיָה כְּעֵץ", "וְהָיָה כְּ עֵץ")
        block = words(" ".join([VERSES[1], split, VERSES[3]]))
        self.assertEqual(
            verse_run(T + "bible:psalms/1/2", block, verses_index()),
            T + "bible:psalms/1/2-4",
        )

    def test_a_chapter_ends_at_its_last_verse_not_where_the_next_text_quotes_it(self):
        # Psalm 20, then Uva Letziyon, which quotes Psalm 20:10.
        quoting = ["שֶׁאֵין לוֹ מָקוֹר בָּאוֹסֶף", VERSES[3], "וְעוֹד דְּבָרִים אֲחֵרִים"]
        outcome = decide([("L", items(*VERSES, *quoting))], verses_index())
        self.assertEqual(
            [(r.block, r.urn) for r in outcome.records.values()][0],
            (1, T + "bible:psalms/1"),
        )
        self.assertEqual(sorted(r.block for r in outcome.records.values()), [1, 5])

    def test_a_verses_last_words_lined_apart_end_the_run_not_open_the_text_after_it(
        self,
    ):
        # Numbers 29:13's תְּמִימִם יִהְיוּ, a phrase of its own before ומנחתם ונסכיהם: a text the
        # collection opens with those words too must not take them from the verse
        index = verses_index(
            3
        )  # (a third verse, so that the two are not the whole chapter)
        unknown = [u.replace("<b>", "").replace("</b>", "") for u in UNKNOWN]
        index.add(T + "prayer:zeh", words(" ".join(unknown)))
        index.add(T + "prayer:acher", words(" ".join(["וּבְתוֹרָתוֹ יֶהְגֶּה", *unknown])))
        block = items(
            f"<b>אַשְׁרֵי</b> {VERSES[0].split(' ', 1)[1]}",
            "כִּי אִם בְּתוֹרַת יְהֹוָה חֶפְצוֹ",
            "וּבְתוֹרָתוֹ יֶהְגֶּה",
            *unknown,
        )
        outcome = decide([("L", block)], index)
        found = sorted((r.block, r.urn) for r in outcome.records.values())
        self.assertEqual(found[0], (1, T + "bible:psalms/1/1-2"))
        self.assertEqual(found[1][0], 4)

    def test_a_verses_closing_ends_where_it_agrees_best(self):
        from opensiddur.importer.sefaria.match import _words_end

        # Numbers 28:19 ends שָׁנָה תְּמִימִם יִהְיוּ לָכֶם; a window a word early agrees well enough
        closing = ["שנה", "תממם", "יה", "לכם"]
        block = ["ושבעה", "כבשם", "בנ", "שנה", "תממם", "יה", "לכם", "ומנחתם"]
        self.assertEqual(_words_end(closing, block, 0), 7)

    def test_a_single_verse_is_not_a_run(self):
        self.assertIsNone(
            verse_run(T + "bible:psalms/1/2", words(VERSES[1]), verses_index())
        )


class TestQuotedPhrases(unittest.TestCase):
    # A long verse (Daniel 9:7's kind), whose collected opening is all the index holds of it.
    LONG = "לְךָ אֲדֹנָי הַצְּדָקָה וְלָנוּ בֹּשֶׁת הַפָּנִים כַּיּוֹם הַזֶּה לְאִישׁ יְהוּדָה וּלְיוֹשְׁבֵי יְרוּשָׁלִַם וּלְכָל יִשְׂרָאֵל הַקְּרֹבִים"
    URN = T + "bible:daniel/9/7"

    def index(self) -> IncipitIndex:
        index = IncipitIndex()
        index.add(self.URN, words(self.LONG))
        return index

    def test_a_long_verse_has_the_bibles_length(self):
        index = self.index()
        index.verse_length_of[self.URN] = 29
        self.assertEqual(verse_length(self.URN, index), 29)

    def test_a_quotation_that_leaves_the_verse_ends_where_it_leaves(self):
        phrases = [
            words("לְךָ אֲדֹנָי הַצְּדָקָה"),
            words("וְלָנוּ בֹּשֶׁת הַפָּנִים"),
            words("מַה נִּתְאוֹנֵן"),
            words("וּמַה נֹּאמַר"),
        ]
        self.assertEqual(quoted_words(self.URN, phrases, self.index()), 6)

    def test_a_quotation_in_its_own_order_still_quotes(self):
        phrases = [words("לְךָ אֲדֹנָי הַצְּדָקָה"), words("וְלָנוּ הַפָּנִים בֹּשֶׁת"), words("מַה נִּתְאוֹנֵן")]
        self.assertEqual(quoted_words(self.URN, phrases, self.index()), 6)

    def test_a_quotation_that_leaves_the_verse_inside_a_phrase_ends_there(self):
        # a paragraph that quotes the verse's opening, then goes on in words of its own
        phrases = [
            words("לְךָ אֲדֹנָי הַצְּדָקָה וְלָנוּ בֹּשֶׁת הַפָּנִים מַה נִּתְאוֹנֵן וּמַה נֹּאמַר מַה נְּדַבֵּר וּמַה נִּצְטַדָּק")
        ]
        self.assertEqual(quoted_words(self.URN, phrases, self.index()), 6)

    def test_a_word_split_otherwise_does_not_end_the_quotation(self):
        # The index holds יהללו־יה as one word; a source may give it as two (Psalm 115:17).
        index = IncipitIndex()
        urn = T + "bible:psalms/115/17"
        index.add(
            urn,
            [
                "לא",
                "המתם",
                "יהללה",
                "ולא",
                "כל",
                "ירד",
                "דמה",
                "ואנחנ",
                "נברך",
                "יה",
                "מעתה",
                "ועד",
                "עלם",
                "הללה",
            ],
        )
        index.length_of[urn] = 8  # as the index holds it: a word past the verse
        phrases = [
            ["לא", "המתם", "יהלל", "יה"],
            ["ולא", "כל", "ירד"],
            ["דמה"],
            ["ואנחנ", "נברך", "יה"],
        ]
        self.assertIsNone(quoted_words(urn, phrases, index))

    def test_a_quotation_of_all_the_index_holds_is_not_cut(self):
        phrases = [words(self.LONG), words("מַה נִּתְאוֹנֵן")]
        self.assertIsNone(quoted_words(self.URN, phrases, self.index()))

    def test_a_block_that_ends_inside_the_verse_is_not_cut(self):
        phrases = [words("לְךָ אֲדֹנָי הַצְּדָקָה"), words("וְלָנוּ בֹּשֶׁת הַפָּנִים")]
        self.assertIsNone(quoted_words(self.URN, phrases, self.index()))


VIHI_NOAM = "וִיהִי נֹעַם אֲדֹנָי אֱלֹהֵינוּ עָלֵינוּ וּמַעֲשֵׂה יָדֵינוּ כּוֹנְנָה עָלֵינוּ"


class TestPsalmAfterAText(unittest.TestCase):
    """A block that runs on into a whole psalm (Psalm 130 after Yishtabach) is cut before it."""

    @staticmethod
    def phrases(*hebrew: str) -> list[list[str]]:
        return [words(h) for h in hebrew]

    def test_a_whole_psalm_after_a_text_is_cut_off(self):
        found = later_text(self.phrases(*UNKNOWN, *VERSES), None, verses_index())
        self.assertEqual(found, (len(UNKNOWN), T + "bible:psalms/1"))

    def test_part_of_a_psalm_is_not(self):
        self.assertIsNone(
            later_text(self.phrases(*UNKNOWN, *VERSES[:2]), None, verses_index())
        )

    def test_verses_then_a_psalm_are_one_text(self):
        index = verses_index()
        index.add(T + "bible:psalms/90/17", words(" ".join([VIHI_NOAM, *VERSES])))
        self.assertIsNone(later_text(self.phrases(VIHI_NOAM, *VERSES), None, index))

    def test_a_psalm_a_text_of_the_collection_is_made_of_stays_in_it(self):
        index = verses_index()
        index.add(T + "prayer:hallel/psalm_1", words(" ".join(VERSES)))
        # The block is Hallel: the psalm, one of Hallel's parts, is not cut off as scripture.
        self.assertIsNone(
            later_text(self.phrases(*UNKNOWN, *VERSES), T + "prayer:hallel", index)
        )

    def test_a_text_the_collection_prints_with_the_psalm_keeps_it(self):
        index = verses_index()
        index.add(T + "prayer:zeh", words(" ".join([*UNKNOWN, *VERSES])))
        self.assertIsNone(
            later_text(self.phrases(*UNKNOWN, *VERSES), T + "prayer:zeh", index)
        )


class TestDecide(unittest.TestCase):
    def test_an_existing_text_is_reused(self):
        index = IncipitIndex()
        index.add(T + "prayer:modeh_ani", words(" ".join(MODEH)))
        outcome = decide([("L", items(*MODEH))], index)
        (record,) = outcome.decided
        self.assertEqual(
            (record.kind, record.urn), ("existing", T + "prayer:modeh_ani")
        )
        self.assertEqual(record.block, 1)

    def test_an_unknown_text_is_minted_from_its_incipit(self):
        outcome = decide([("L", items(*UNKNOWN))])
        (record,) = outcome.decided
        self.assertEqual(record.kind, "new")
        self.assertEqual(record.urn, T + "prayer:zeh_teqst_chadash")

    def test_a_later_printing_transcludes_the_first(self):
        outcome = decide([("A", items(*MODEH)), ("B", items(*MODEH))])
        first, second = outcome.decided
        self.assertEqual(second.kind, "repeat")
        self.assertEqual(second.urn, first.urn)

    def test_a_later_printing_that_runs_on_is_cut_where_the_first_ends(self):
        later = items(*MODEH, *UNKNOWN[1:])
        outcome = decide([("A", items(*MODEH)), ("B", later)])
        kinds = [(r.leaf, r.kind) for r in outcome.decided]
        self.assertEqual(kinds, [("A", "new"), ("B", "repeat"), ("B", "new")])
        self.assertEqual(len([i for i in later if isinstance(i, TextBlock)]), 2)

    def test_a_different_text_with_the_same_opening_is_its_own(self):
        other = [MODEH[0], "דָּבָר אַחֵר לְגַמְרֵי בְּלִי שׁוּם קֶשֶׁר", "וְעוֹד דָּבָר שׁוֹנֶה מְאֹד"]
        outcome = decide([("A", items(*MODEH)), ("B", items(*other))])
        first, second = outcome.decided
        self.assertEqual(second.kind, "new")
        self.assertNotEqual(second.urn, first.urn)

    def test_a_block_that_runs_into_another_part_is_cut_there(self):
        index = IncipitIndex()
        index.add(T + "prayer:kaddish/x/a", words(" ".join(PART_A)))
        index.add(T + "prayer:kaddish/x/b", words(" ".join(PART_B)))
        outcome = decide([("L", items(*PART_A, *PART_B))], index)
        self.assertEqual(
            [r.urn for r in outcome.decided],
            [T + "prayer:kaddish/x/a", T + "prayer:kaddish/x/b"],
        )

    def test_the_opening_part_moves_up_to_the_whole_encoded_text(self):
        index = IncipitIndex()
        index.add(T + "prayer:kaddish/x", words(" ".join(PART_A + PART_B)))
        index.add(T + "prayer:kaddish/x/a", words(" ".join(PART_A)))
        index.add(T + "prayer:kaddish/x/b", words(" ".join(PART_B)))
        outcome = decide([("L", items(*PART_A, *PART_B))], index)
        self.assertEqual([r.urn for r in outcome.decided], [T + "prayer:kaddish/x"])

    def test_scripture_opened_mid_chapter_is_liturgy(self):
        index = IncipitIndex()
        index.add(T + "bible:psalms/30/5", words(" ".join(UNKNOWN)))
        outcome = decide([("L", items(*UNKNOWN))], index)
        self.assertEqual(outcome.decided[0].kind, "new")

    def test_a_chapter_opened_at_its_first_verse_is_the_chapter(self):
        index = IncipitIndex()
        index.add(T + "bible:psalms/30", words(" ".join(UNKNOWN)))
        index.add(T + "bible:psalms/30/1", words(UNKNOWN[0]))
        index.add(T + "bible:psalms/30/2", words(UNKNOWN[1]))
        outcome = decide([("L", items(*UNKNOWN))], index)
        self.assertEqual(outcome.decided[0].urn, T + "bible:psalms/30")

    def test_a_run_of_verses_is_named_by_its_range(self):
        index = verses_index()
        outcome = decide([("L", items(VERSES[1], VERSES[2]))], index)
        self.assertEqual(outcome.decided[0].urn, T + "bible:psalms/1/2-3")
        self.assertEqual(
            outcome.decided[0].kind, "existing"
        )  # scripture is named by its place

    def test_texts_with_the_same_opening_are_told_apart_by_what_follows(self):
        same = "הוֹדוּ לַיהֹוָה כִּי טוֹב כִּי לְעוֹלָם חַסְדּוֹ"
        index = IncipitIndex()
        index.add(T + "prayer:aaa", words(same + " " + UNKNOWN[1]))
        index.add(T + "prayer:zzz", words(same + " " + PART_B[0]))
        outcome = decide([("L", items(same, PART_B[0]))], index)
        self.assertEqual(outcome.decided[0].urn, T + "prayer:zzz")

    def test_a_closing_that_goes_on_is_not_cut_off(self):
        blessing = ["<b>זֶה טֶקְסְט</b> חָדָשׁ לְגַמְרֵי", "בָּרוּךְ אַתָּה מְקַדֵּשׁ הַשַּׁבָּת"]
        index = IncipitIndex()
        index.add(T + "prayer:shabbat_only", words(" ".join(blessing)))
        index.length_of[T + "prayer:shabbat_only"] = len(words(" ".join(blessing)))
        outcome = decide([("L", items(*blessing, "וְיִשְׂרָאֵל וְרָאשֵׁי חֳדָשִׁים"))], index)
        self.assertEqual(len(outcome.decided), 1)
        # ... but a text of its own after it is cut off
        outcome = decide(
            [("L", items(*blessing, "שֶׁאֵין לוֹ מָקוֹר בָּאוֹסֶף", "וְעוֹד דְּבָרִים אֲחֵרִים"))], index
        )
        self.assertEqual(len(outcome.decided), 2)

    def test_records_are_sticky_and_lapse_when_the_text_changes(self):
        first = decide([("L", items(*MODEH))])
        again = decide([("L", items(*MODEH))], records=first.records)
        self.assertEqual(again.decided, [])
        changed = decide(
            [("L", items(MODEH[0], "מֶֽלֶךְ מְשֻׁנֶּה לְגַמְרֵי", *MODEH[2:]))],
            records=first.records,
        )
        self.assertEqual(len(changed.lapsed), 1)
        self.assertEqual(len(changed.decided), 1)

    def test_a_text_whose_words_changed_keeps_its_urn(self):
        first = decide([("L", items(*UNKNOWN))])
        corrected = [UNKNOWN[0], "שֶׁאֵין לוֹ מָקוֹר בָּאוֹסֶף הַזֶּה"]
        again = decide([("L", items(*corrected))], records=first.records)
        self.assertEqual(again.decided[0].urn, first.decided[0].urn)
        self.assertEqual(again.lapsed, [first.decided[0]])

    def test_a_text_whose_block_now_runs_on_is_cut_again(self):
        # Divided otherwise, the block runs on past the psalm: it is not the psalm with words
        # changed, but the psalm and a text after it.
        first = decide([("L", items(*VERSES))], verses_index())
        self.assertEqual([r.urn for r in first.decided], [T + "bible:psalms/1"])
        own = ["שֶׁאֵין לוֹ מָקוֹר בָּאוֹסֶף", "וְעוֹד דְּבָרִים אֲחֵרִים"]
        again = decide(
            [("L", items(*VERSES, *own))], verses_index(), records=first.records
        )
        self.assertEqual(
            [r.urn for r in again.records.values()][0], T + "bible:psalms/1"
        )
        self.assertEqual(len(again.records), 2)

    def test_a_run_of_verses_whose_block_now_runs_on_is_cut_again(self):
        own = ["שֶׁאֵין לוֹ מָקוֹר בָּאוֹסֶף אֶלָּא כָּאן", "וְעוֹד דְּבָרִים אֲחֵרִים"]
        index = verses_index()
        index.add(T + "prayer:zeh", words(" ".join(own)))
        first = decide([("L", items(*VERSES[1:3]))], index)
        self.assertEqual([r.urn for r in first.decided], [T + "bible:psalms/1/2-3"])
        again = decide([("L", items(*VERSES[1:3], *own))], index, records=first.records)
        self.assertEqual(
            [r.urn for r in again.records.values()],
            [T + "bible:psalms/1/2-3", T + "prayer:zeh"],
        )

    def test_a_variants_last_words_lined_otherwise_stay_with_it(self):
        first = [*MODEH, "שֶׁבָּעוֹלָם הַזֶּה וְאִמְרוּ אָמֵן"]
        later = [MODEH[0], "מֶֽלֶךְ חַי וְקַיָּם וְנִצָּח", *MODEH[2:], "שֶׁבָּעוֹלָם הַזֶּה", "וְאִמְרוּ אָמֵן"]
        outcome = decide_work(
            "w",
            [("A", items(*first)), ("B", items(*later))],
            IncipitIndex(),
            {},
            set(),
            spellings=NO_SPELLINGS,
            places={"B": "b"},
        )
        self.assertEqual([r.kind for r in outcome.decided], ["new", "variant"])

    def test_a_blessing_is_cut_off_before_a_recorded_start_further_on(self):
        modeh = [MODEH[0].replace("<b>", "").replace("</b>", ""), *MODEH[1:]]
        leaf = [
            "זֶה טֶקְסְט חָדָשׁ לְגַמְרֵי",
            "שֶׁאֵין לוֹ מָקוֹר בָּאוֹסֶף",
            "בָּרוּךְ אַתָּה יְהֹוָה אֱלֹהֵינוּ מֶלֶךְ הָעוֹלָם",
            "שֶׁעָשָׂה לִי כָּל צָרְכִּי",
            *modeh,
        ]
        index = index_of(prayer_c_modeh=" ".join(modeh))
        first = decide([("L", items(*leaf))], index)
        self.assertEqual(sorted(r.block for r in first.records.values()), [1, 3, 5])
        # Only the record of the text the book prints last is left: its start is replayed, and
        # the blessing before it is still a text of its own.
        kept = {k: r for k, r in first.records.items() if r.block == 5}
        again = decide([("L", items(*leaf))], index, records=kept)
        self.assertEqual(sorted(r.block for r in again.records.values()), [1, 3, 5])

    def test_a_recorded_first_printing_is_a_later_one_when_an_earlier_block_now_prints_the_text(
        self,
    ):
        first = decide([("A", items(*UNKNOWN)), ("B", items(*MODEH))])
        kept = {k: r for k, r in first.records.items() if r.leaf == "B"}
        again = decide([("A", items(*MODEH)), ("B", items(*MODEH))], records=kept)
        kinds = {r.leaf: r.kind for r in again.records.values()}
        self.assertEqual(kinds["B"], "repeat")
        self.assertNotEqual(kinds["A"], "repeat")

    def test_a_text_ending_with_its_blessing_stays_whole_before_a_recorded_start(self):
        # Barukh She'amar: a litany, then a blessing with its own closing formula; the text after
        # it is recorded as starting where it does, in the same block.
        litany = [
            "בָּרוּךְ שֶׁאָמַר וְהָיָה הָעוֹלָם בָּרוּךְ הוּא",
            "בָּרוּךְ עוֹשֶׂה בְרֵאשִׁית בָּרוּךְ אוֹמֵר וְעוֹשֶׂה",
            "בָּרוּךְ אַתָּה יְהֹוָה אֱלֹהֵינוּ מֶלֶךְ הָעוֹלָם הָאֵל הָאָב הָרַחֲמָן",
            "בָּרוּךְ אַתָּה יְהֹוָה מֶלֶךְ מְהֻלָּל בַּתִּשְׁבָּחוֹת",
        ]
        after = ["מִזְמוֹר לְתוֹדָה הָרִיעוּ לַיהֹוָה כָּל הָאָרֶץ", "עִבְדוּ אֶת יְהֹוָה בְּשִׂמְחָה"]
        index = index_of(
            prayer_c_barukh_sheamar=" ".join(litany), prayer_c_mizmor=" ".join(after)
        )
        index.closing_of[T + "prayer:barukh_sheamar"] = tuple(words(litany[-1]))
        first = decide(
            [("L", items(*litany, "<b>" + after[0] + "</b>", after[1]))], index
        )
        self.assertEqual(
            sorted((r.block, r.urn) for r in first.records.values()),
            [(1, T + "prayer:barukh_sheamar"), (5, T + "prayer:mizmor")],
        )
        kept = {k: r for k, r in first.records.items() if r.block == 5}
        again = decide([("L", items(*litany, *after))], index, records=kept)
        self.assertEqual(
            sorted((r.block, r.urn) for r in again.records.values()),
            [(1, T + "prayer:barukh_sheamar"), (5, T + "prayer:mizmor")],
        )

    def test_a_text_ending_with_its_blessing_after_a_short_text_is_one_text(self):
        # Hareini Mezammen, then Barukh She'amar in the same block: the block opens with the short
        # text, which ends before Barukh She'amar's inner blessing; Barukh She'amar, judged on its
        # own, opens like its litany (a part) and ends with its closing formula: one text.
        hareini = "הֲרֵינִי מְזַמֵּן אֶת פִּי לְהוֹדוֹת וּלְהַלֵּל וּלְשַׁבֵּחַ אֶת בּוֹרְאִי"
        litany = ["בָּרוּךְ שֶׁאָמַר וְהָיָה הָעוֹלָם בָּרוּךְ הוּא", "בָּרוּךְ עוֹשֶׂה בְרֵאשִׁית בָּרוּךְ אוֹמֵר וְעוֹשֶׂה"]
        blessing = [
            "בָּרוּךְ אַתָּה יְהֹוָה אֱלֹהֵינוּ מֶלֶךְ הָעוֹלָם הָאֵל הָאָב הָרַחֲמָן",
            "בָּרוּךְ אַתָּה יְהֹוָה מֶלֶךְ מְהֻלָּל בַּתִּשְׁבָּחוֹת",
        ]
        index = IncipitIndex()
        index.add(T + "prayer:hareini", words(" ".join([hareini, *litany])))
        index.length_of[T + "prayer:hareini"] = len(words(hareini))
        index.add(T + "prayer:bsa", words(" ".join(litany + blessing)))
        index.add(T + "prayer:bsa/barukh", words(" ".join(litany)))
        index.children[T + "prayer:bsa"] = [T + "prayer:bsa/barukh"]
        index.closing_of[T + "prayer:bsa"] = tuple(words(blessing[-1]))
        outcome = decide([("L", items(hareini, *litany, *blessing))], index)
        self.assertEqual(
            [(r.block, r.urn) for r in outcome.records.values()],
            [(1, T + "prayer:hareini"), (2, T + "prayer:bsa")],
        )

    def test_a_short_text_printed_again_is_a_repeat(self):
        short = ["<b>אָמֵן</b> סֶלָה"]
        outcome = decide([("A", items(*short)), ("B", items(*short))])
        self.assertEqual([r.kind for r in outcome.decided], ["new", "repeat"])

    def test_a_block_no_longer_printed_lapses(self):
        first = decide([("L", items(*MODEH))])
        gone = decide([("M", items(*UNKNOWN))], records=first.records)
        self.assertIn(first.decided[0], gone.lapsed)
        self.assertNotIn(first.decided[0].key, gone.records)

    def test_phrases_follow_an_earlier_volume(self):
        recorded = {
            "zeh_teqst_chadash": {1: skeleton(UNKNOWN[1]), 2: "something else entirely"}
        }
        outcome = decide([("L", items(*UNKNOWN))], phrases=recorded)
        self.assertEqual(outcome.decided[0].phrases, [3, 1])


class TestReviewCases(unittest.TestCase):
    def test_a_rerun_replays_the_cuts_and_decides_nothing(self):
        index = IncipitIndex()
        index.add(T + "prayer:kaddish/x/a", words(" ".join(PART_A)))
        index.add(T + "prayer:kaddish/x/b", words(" ".join(PART_B)))
        first = decide([("L", items(*PART_A, *PART_B))], index)
        self.assertEqual(len(first.decided), 2)
        leaf = items(*PART_A, *PART_B)
        again = decide([("L", leaf)], index, records=first.records)
        self.assertEqual((again.decided, again.lapsed), ([], []))
        self.assertEqual(len([i for i in leaf if isinstance(i, TextBlock)]), 2)

    def test_a_rerun_replays_a_cut_before_a_short_text(self):
        index = IncipitIndex()
        index.add(T + "prayer:kaddish/x/a", words(" ".join(PART_A)))
        index.add(T + "prayer:kaddish/x/b", words("יְהֵא שְׁלָמָא רַבָּא מִן"))
        leaf = [*PART_A, "יְהֵא שְׁלָמָא רַבָּא מִן", *UNKNOWN[1:]]
        first = decide([("L", items(*leaf))], index)
        again = decide([("L", items(*leaf))], index, records=first.records)
        self.assertEqual((again.decided, again.lapsed), ([], []))

    def test_a_first_printing_that_ran_on_is_cut_where_the_later_ends(self):
        first_leaf = items(*MODEH, *UNKNOWN[1:])
        outcome = decide([("A", first_leaf), ("B", items(*MODEH))])
        self.assertEqual(len([i for i in first_leaf if isinstance(i, TextBlock)]), 2)
        a = [r for r in outcome.records.values() if r.leaf == "A"]
        b = [r for r in outcome.records.values() if r.leaf == "B"]
        self.assertEqual([r.kind for r in b], ["repeat"])
        self.assertEqual(b[0].urn, min(a, key=lambda r: r.block).urn)
        self.assertEqual(len(a), 2)

    def test_a_maqaf_does_not_hide_an_existing_text(self):
        index = IncipitIndex()
        index.add(T + "prayer:amidah/david", words("אֶת צֶמַח דָּוִד עַבְדְּךָ מְהֵרָה תַצְמִיחַ"))
        outcome = decide([("L", items("<b>אֶת־צֶֽמַח</b> דָּוִד עַבְדְּךָ", "מְהֵרָה תַצְמִיחַ"))], index)
        self.assertEqual(outcome.decided[0].urn, T + "prayer:amidah/david")

    def test_another_rites_wording_keeps_the_urn(self):
        index = IncipitIndex()
        ashkenaz = "רְצֵה יְהֹוָה אֱלֹהֵינוּ בְּעַמְּךָ יִשְׂרָאֵל וּבִתְפִלָּתָם וְהָשֵׁב אֶת הָעֲבוֹדָה לִדְבִיר בֵּיתֶךָ"
        index.add(T + "prayer:amidah/avodah", words(ashkenaz))
        index.add(T + "prayer:amidah/avodah/retzeh", words(ashkenaz))
        sefard = [
            "<b>רְצֵה</b> יְהֹוָה אֱלֹהֵינוּ בְּעַמְּךָ יִשְׂרָאֵל",
            "וְלִתְפִלָּתָם שְׁעֵה וְהָשֵׁב אֶת הָעֲבוֹדָה לִדְבִיר בֵּיתֶךָ",
        ]
        outcome = decide([("L", items(*sefard))], index)
        self.assertEqual(outcome.decided[0].urn, T + "prayer:amidah/avodah/retzeh")

    def test_a_printing_with_words_of_its_own_is_a_variant(self):
        added = "נַחֵם יְהֹוָה אֱלֹהֵינוּ אֶת אֲבֵלֵי צִיּוֹן"
        later = [*MODEH[:2], added, *MODEH[2:]]
        outcome = decide_work(
            "w",
            [("A", items(*MODEH)), ("B", items(*later))],
            IncipitIndex(),
            {},
            set(),
            spellings=NO_SPELLINGS,
            places={"B": "chol/minchah/amidah"},
        )
        first, second = outcome.decided
        self.assertEqual(
            (second.kind, second.urn, second.variant),
            ("variant", first.urn, "chol_minchah_amidah"),
        )
        self.assertEqual(second.phrases, [1, 2, 5, 3, 4])

    def test_a_long_passage_introduced_by_a_rubric_stands_inside_the_text(self):
        # Nachem at Minchah of Tisha b'Av: the text, then "On Tisha b'Av:" and a long passage of
        # its own, then the rest of the text.
        passage = [f"נַחֵם יְהֹוָה אֱלֹהֵינוּ פָּסוּק {n} חָדָשׁ לְגַמְרֵי" for n in "אבגדהוזחט"]
        later = [
            *MODEH[:2],
            ("", "<small>On Tisha b'Av:</small>"),
            *[(p, "x") for p in passage],
            *MODEH[2:],
        ]
        leaf = Leaf(
            ("B",),
            (("B", "B"),),
            tuple(h if isinstance(h, str) else h[0] for h in later),
            tuple("e" if isinstance(h, str) else h[1] for h in later),
        )
        later_items = divide(align_leaf(leaf).pairs)
        outcome = decide_work(
            "w",
            [("A", items(*MODEH)), ("B", later_items)],
            IncipitIndex(),
            {},
            set(),
            spellings=NO_SPELLINGS,
            places={"B": "chol/minchah"},
        )
        b = [r for r in outcome.decided if r.leaf == "B"]
        self.assertEqual([r.kind for r in b], ["variant"])
        self.assertEqual(b[0].phrases, [1, 2, *range(5, 14), 3, 4])

    def test_one_part_does_not_claim_the_whole(self):
        # The parent's opening is the first part's, but the block holds only that part and one
        # of three others: it stays the part.
        index = IncipitIndex()
        c = ["וְעוֹד חֵלֶק שְׁלִישִׁי שֶׁל הַתְּפִלָּה הַזֹּאת", "וְחֵלֶק רְבִיעִי אַחֲרוֹן בַּתְּפִלָּה הַזֹּאת"]
        index.add(T + "prayer:kaddish/x", words(" ".join(PART_A + PART_B + c)))
        index.add(T + "prayer:kaddish/x/a", words(" ".join(PART_A)))
        index.add(T + "prayer:kaddish/x/b", words(" ".join(PART_B)))
        index.add(T + "prayer:kaddish/x/c", words(c[0]))
        index.add(T + "prayer:kaddish/x/d", words(c[1]))
        outcome = decide([("L", items(*PART_A, *PART_B))], index)
        self.assertEqual(outcome.decided[0].urn, T + "prayer:kaddish/x/a")


class TestThirdReview(unittest.TestCase):
    def test_a_block_moved_by_a_cut_in_its_own_leaf_is_decided_once(self):
        # One leaf: a first printing that runs on, a rubric, and the text printed again.
        outcome = decide([("A", items(*MODEH, *UNKNOWN[1:], "", *MODEH))])
        keys = [r.key for r in outcome.decided]
        self.assertEqual(len(keys), len(set(keys)))

    def test_a_repeat_whose_first_printing_was_renamed_is_decided_again(self):
        first = decide([("A", items(*MODEH)), ("B", items(*MODEH))])
        records = dict(first.records)
        a = next(r for r in records.values() if r.leaf == "A")
        records[a.key] = TextRecord(**{**a.__dict__, "urn": T + "prayer:renamed"})
        again = decide([("A", items(*MODEH)), ("B", items(*MODEH))], records=records)
        b = next(r for r in again.records.values() if r.leaf == "B")
        self.assertEqual(b.urn, T + "prayer:renamed")

    def test_a_reprint_with_a_parenthesized_insertion_is_a_repeat(self):
        text = [
            '<b>עוֹשֶׂה שָׁלוֹם</b> (בעשי"ת הַשָּׁלוֹם) בִּמְרוֹמָיו הוּא',
            "יַעֲשֶׂה שָׁלוֹם עָלֵינוּ וְעַל כָּל יִשְׂרָאֵל",
        ]
        outcome = decide([("A", items(*text)), ("B", items(*text))])
        self.assertEqual([r.kind for r in outcome.decided], ["new", "repeat"])

    def test_a_changed_text_keeps_the_numbers_its_phrases_had(self):
        first = decide([("L", items(*MODEH))])
        from opensiddur.importer.sefaria.phrases import text_path

        own = {
            text_path(first.decided[0].urn): {
                i + 1: skeleton(h) for i, h in enumerate(MODEH)
            }
        }
        inserted = [*MODEH[:3], "מְשֻׁנֶּה מְאֹד בְּיוֹתֵר", MODEH[3]]
        again = decide_work(
            "w",
            [("L", items(*inserted))],
            IncipitIndex(),
            first.records,
            set(),
            spellings=NO_SPELLINGS,
            own_phrases=own,
        )
        self.assertEqual(again.decided[0].urn, first.decided[0].urn)
        self.assertEqual(again.decided[0].phrases, [1, 2, 3, 5, 4])


class TestBlessings(unittest.TestCase):
    def test_blessings_over_different_commandments_are_different_texts(self):
        tzitzit = [
            "<b>בָּרוּךְ</b> אַתָּה יְהֹוָה",
            "אֱלֹהֵינוּ מֶלֶךְ הָעוֹלָם",
            "אֲשֶׁר קִדְּשָׁנוּ בְּמִצְוֹתָיו",
            "וְצִוָּנוּ עַל מִצְוַת צִיצִית",
        ]
        tefillin = [*tzitzit[:3], "וְצִוָּנוּ עַל מִצְוַת תְּפִלִּין"]
        outcome = decide([("A", items(*tzitzit)), ("B", items(*tefillin))])
        first, second = outcome.decided
        self.assertEqual(second.kind, "new")
        self.assertNotEqual(second.urn, first.urn)


class TestScriptureVerses(unittest.TestCase):
    def test_a_quoted_verse_is_found_at_its_phrase(self):
        from opensiddur.importer.sefaria.match import scripture_verses

        verse = "זָכוֹר אֵת אֲשֶׁר עָשָׂה לְךָ עֲמָלֵק בַּדֶּרֶךְ בְּצֵאתְכֶם מִמִּצְרָיִם"
        index = IncipitIndex()
        index.add(T + "bible:deuteronomy/25/17", words(verse))
        (block,) = [
            i
            for i in items("<b>הִנֵּה</b> אֲנִי מוּכָן לְקַיֵּם", verse)
            if isinstance(i, TextBlock)
        ]
        self.assertEqual(
            scripture_verses(block, index), {(1, 0): T + "bible:deuteronomy/25/17"}
        )

    def test_a_run_of_verses_another_text_is_named_by_is_its_first_verse(self):
        from opensiddur.importer.sefaria.match import scripture_verses

        verse = "זָכוֹר אֵת אֲשֶׁר עָשָׂה לְךָ עֲמָלֵק בַּדֶּרֶךְ בְּצֵאתְכֶם מִמִּצְרָיִם"
        index = IncipitIndex()
        index.add(T + "bible:deuteronomy/25/17", words(verse))
        index.add(T + "bible:deuteronomy/25/17-19", words(verse))
        (block,) = [
            i
            for i in items("<b>הִנֵּה</b> אֲנִי מוּכָן לְקַיֵּם", verse)
            if isinstance(i, TextBlock)
        ]
        self.assertEqual(
            scripture_verses(block, index), {(1, 0): T + "bible:deuteronomy/25/17"}
        )

    def test_a_verse_is_found_after_a_sof_pasuq_inside_a_phrase(self):
        from opensiddur.importer.sefaria.match import scripture_verses

        verse = "זָכוֹר אֵת אֲשֶׁר עָשָׂה לְךָ עֲמָלֵק בַּדֶּרֶךְ בְּצֵאתְכֶם מִמִּצְרָיִם"
        index = IncipitIndex()
        index.add(T + "bible:deuteronomy/25/17", words(verse))
        (block,) = [
            i
            for i in items(f"<b>הִנֵּה</b> אֲנִי מוּכָן לְקַיֵּם: {verse}:")
            if isinstance(i, TextBlock)
        ]
        self.assertEqual(
            scripture_verses(block, index), {(0, 1): T + "bible:deuteronomy/25/17"}
        )

    def test_a_verse_is_found_after_a_full_stop(self):
        from opensiddur.importer.sefaria.match import scripture_verses

        verse = "זָכוֹר אֵת אֲשֶׁר עָשָׂה לְךָ עֲמָלֵק בַּדֶּרֶךְ בְּצֵאתְכֶם מִמִּצְרָיִם"
        index = IncipitIndex()
        index.add(T + "bible:deuteronomy/25/17", words(verse))
        (block,) = [
            i
            for i in items(f"<b>הִנֵּה</b> אֲנִי מוּכָן לְקַיֵּם. {verse}.")
            if isinstance(i, TextBlock)
        ]
        self.assertEqual(
            scripture_verses(block, index), {(0, 1): T + "bible:deuteronomy/25/17"}
        )

    def test_a_verse_shorter_than_an_incipit_is_found_by_its_own_words(self):
        from opensiddur.importer.sefaria.match import scripture_verses

        # Psalm 91:16, five words, which Vihi Noam says twice: the six words after its opening are
        # not the index's
        before = "יִקְרָאֵנִי וְאֶעֱנֵהוּ עִמּוֹ אָנֹכִי בְצָרָה אֲחַלְּצֵהוּ וַאֲכַבְּדֵהוּ"
        verse = "אֹרֶךְ יָמִים אַשְׂבִּיעֵהוּ וְאַרְאֵהוּ בִּישׁוּעָתִי"
        index = IncipitIndex()
        index.add(T + "bible:psalms/91/15", words(before))
        index.add(T + "bible:psalms/91/16", words(verse))
        (block,) = [
            i
            for i in items(
                f"<b>יִקְרָאֵנִי</b> {before.split(' ', 1)[1]}: {verse}: {verse}:"
            )
            if isinstance(i, TextBlock)
        ]
        self.assertEqual(
            scripture_verses(block, index)[(0, 1)], T + "bible:psalms/91/16"
        )
        # ... though the index holds a prayer that opens with the verse said twice
        index.add(T + "prayer:vihi_noam/orekh_yamim", words(f"{verse} {verse}"))
        self.assertEqual(
            scripture_verses(block, index)[(0, 1)], T + "bible:psalms/91/16"
        )

    def test_a_verse_is_found_after_a_citation_formula(self):
        from opensiddur.importer.sefaria.match import scripture_verses

        # Berakhot 64a: שֶׁנֶּאֱמַר, then Isaiah 54:13 whole, with no sof pasuq or full stop before it
        verse = "וְכָל בָּנַיִךְ לִמּוּדֵי יְהֹוָה וְרַב שְׁלוֹם בָּנָיִךְ"
        index = IncipitIndex()
        index.add(T + "bible:isaiah/54/13", words(verse))
        (block,) = [
            i
            for i in items(
                f"<b>אָמַר</b> רַבִּי אֶלְעָזָר. תַּלְמִידֵי חֲכָמִים מַרְבִּים שָׁלוֹם בָּעוֹלָם. שֶׁנֶּאֱמַר {verse}: "
                "אַל תִּקְרֵי בָּנָיִךְ אֶלָּא בּוֹנָיִךְ:"
            )
            if isinstance(i, TextBlock)
        ]
        self.assertEqual(
            scripture_verses(block, index), {(0, 3): T + "bible:isaiah/54/13"}
        )

    def test_a_verse_after_a_citation_formula_of_its_own_phrase_is_found_at_its_own_words(
        self,
    ):
        from opensiddur.importer.sefaria.match import scripture_verses

        # Anna Bekhoach: וְנֶאֱמַר is a phrase of its own before Leviticus 7:37, which the index holds
        # first with that word in front (the weekday siddur's leviticus_7_37); a Bible registers the
        # verse's first half as a scope of its own: the verse is found at the formula's phrase (not
        # whole, there) and, by its half, at its own words after it, which the formula opens anew
        verse = "זֹאת הַתּוֹרָה לָעֹלָה לַמִּנְחָה וְלַחַטָּאת וְלָאָשָׁם וְלַמִּלּוּאִים וּלְזֶבַח הַשְּׁלָמִים"
        urn = T + "bible:leviticus/7/37"
        index = IncipitIndex()
        index.add(urn, words(f"וְנֶאֱמַר {verse}"))
        index.add(urn + "/a", words("זֹאת הַתּוֹרָה לָעֹלָה לַמִּנְחָה וְלַחַטָּאת וְלָאָשָׁם"))
        index.bible_words[urn] = tuple(words(verse))
        index.verse_length_of[urn] = 9
        (block,) = [
            i
            for i in items("<b>אָנָּא</b> בְּכֹחַ גְּדֻלַּת יְמִינְךָ תַּתִּיר צְרוּרָה", "וְנֶאֱמַר", f"{verse}:")
            if isinstance(i, TextBlock)
        ]
        self.assertEqual(scripture_verses(block, index), {(1, 0): urn, (2, 0): urn})

    def test_a_verse_held_first_with_a_word_in_front_is_found_by_the_bibles_words(self):
        from opensiddur.importer.sefaria.match import scripture_verses

        # Exodus 20:2, held first by a prayer book with וְנֶאֱמַר in front and no half of its own
        # in the index: a quotation of the verse alone is found by the Bible's words
        verse = "אָנֹכִי יְהֹוָה אֱלֹהֶיךָ אֲשֶׁר הוֹצֵאתִיךָ מֵאֶרֶץ מִצְרַיִם מִבֵּית עֲבָדִים"
        urn = T + "bible:exodus/20/2"
        index = IncipitIndex()
        index.add(urn, words(f"וְנֶאֱמַר {verse}"))
        index.bible_words[urn] = tuple(words(verse))
        index.verse_length_of[urn] = 9
        index.open_with_parts()
        (block,) = [
            i
            for i in items("<b>זָכוֹר</b> אֶת יוֹם הַשַּׁבָּת לְקַדְּשׁוֹ", f"{verse}:")
            if isinstance(i, TextBlock)
        ]
        self.assertEqual(scripture_verses(block, index), {(1, 0): urn})

    def test_of_verses_opening_alike_the_one_quoted_whole_is_found(self):
        from opensiddur.importer.sefaria.match import scripture_verses

        # Exodus 14:30 and 1 Samuel 14:23 open alike, and part after six words
        exodus = (
            "וַיּוֹשַׁע יְהוָה בַּיּוֹם הַהוּא אֶת יִשְׂרָאֵל מִיַּד מִצְרָיִם וַיַּרְא יִשְׂרָאֵל אֶת מִצְרַיִם מֵת עַל שְׂפַת הַיָּם"
        )
        samuel = "וַיּוֹשַׁע יְהוָה בַּיּוֹם הַהוּא אֶת יִשְׂרָאֵל וְהַמִּלְחָמָה עָבְרָה אֶת בֵּית אָוֶן"
        index = IncipitIndex()
        for urn, verse in (
            (T + "bible:exodus/14/30", exodus),
            (T + "bible:samuel_1/14/23", samuel),
        ):
            index.add(urn, words(verse))
            index.verse_length_of[urn] = len(words(verse))
        (block,) = [i for i in items(f"{exodus}:") if isinstance(i, TextBlock)]
        self.assertEqual(
            scripture_verses(block, index), {(0, 0): T + "bible:exodus/14/30"}
        )

    def test_of_verses_worded_alike_the_one_before_the_next_verse_is_found(self):
        from opensiddur.importer.sefaria.match import scripture_verses

        # Hodu: 1 Chronicles 16:8 is worded as Psalm 105:1; 16:9 is not worded as 105:2 here
        first = "הוֹדוּ לַיהוָה קִרְאוּ בִשְׁמוֹ הוֹדִיעוּ בָעַמִּים עֲלִילֹתָיו"
        second = "שִׁירוּ לוֹ זַמְּרוּ לוֹ שִׂיחוּ בְּכָל נִפְלְאֹתָיו"
        psalm = "שִׁירוּ לוֹ זַמְּרוּ לוֹ שִׂיחוּ בְּכָל נִפְלְאֹתָיו אֲשֶׁר עָשָׂה"
        index = IncipitIndex()
        for urn, verse in (
            (T + "bible:chronicles_1/16/8", first),
            (T + "bible:psalms/105/1", first),
            (T + "bible:chronicles_1/16/9", second),
            (T + "bible:psalms/105/2", psalm),
        ):
            index.add(urn, words(verse))
            index.verse_length_of[urn] = len(words(verse))
        (block,) = [
            i for i in items(f"{first}:", f"{second}:") if isinstance(i, TextBlock)
        ]
        self.assertEqual(
            scripture_verses(block, index),
            {
                (0, 0): T + "bible:chronicles_1/16/8",
                (1, 0): T + "bible:chronicles_1/16/9",
            },
        )

    def test_verses_worded_alike_quoted_alone_are_neither(self):
        from opensiddur.importer.sefaria.match import scripture_verses

        # Psalm 46:8 and 46:12, word for word the same
        verse = "יְהוָה צְבָאוֹת עִמָּנוּ מִשְׂגָּב לָנוּ אֱלֹהֵי יַעֲקֹב סֶלָה"
        index = IncipitIndex()
        for urn in (T + "bible:psalms/46/8", T + "bible:psalms/46/12"):
            index.add(urn, words(verse))
            index.verse_length_of[urn] = len(words(verse))
        (block,) = [
            i
            for i in items("<b>אַשְׁרֵי</b> אָדָם בֹּטֵחַ בָּךְ", f"{verse}:")
            if isinstance(i, TextBlock)
        ]
        self.assertEqual(scripture_verses(block, index), {})

    # Psalm 136:25, quoted inside Birkat haMazon's phrase after its own הוּא
    BREAD = "נֹתֵן לֶחֶם לְכָל בָּשָׂר כִּי לְעוֹלָם חַסְדּוֹ"

    def bread_index(self, verse: str | None = None) -> IncipitIndex:
        index = IncipitIndex()
        urn = T + "bible:psalms/136/25"
        index.add(urn, words(verse or self.BREAD))
        index.verse_length_of[urn] = len(words(verse or self.BREAD))
        return index

    def test_a_whole_verse_inside_a_phrase_is_found_at_its_first_word(self):
        from opensiddur.importer.sefaria.match import scripture_verses

        (block,) = [
            i
            for i in items("<b>הַזָּן</b> אֶת הָעוֹלָם כֻּלּוֹ", f"בְּטוּבוֹ הוּא {self.BREAD} וּבְטוּבוֹ")
            if isinstance(i, TextBlock)
        ]
        self.assertEqual(
            scripture_verses(block, self.bread_index()),
            {(1, 0, 2): T + "bible:psalms/136/25"},
        )

    def test_part_of_a_verse_inside_a_phrase_is_not_found(self):
        from opensiddur.importer.sefaria.match import scripture_verses

        # the verse's first six words, then the text's own
        (block,) = [
            i
            for i in items(
                "<b>הַזָּן</b> אֶת הָעוֹלָם כֻּלּוֹ",
                "הוּא נֹתֵן לֶחֶם לְכָל בָּשָׂר כִּי לְעוֹלָם וָעֶד",
            )
            if isinstance(i, TextBlock)
        ]
        self.assertEqual(scripture_verses(block, self.bread_index()), {})

    def test_a_short_verse_inside_a_phrase_is_found_only_after_a_citation(self):
        from opensiddur.importer.sefaria.match import scripture_verses

        # Psalm 91:16, five words: not inside a phrase of the text's own words, but soon after a
        # citation formula (Aleinu's כַּכָּתוּב בְּתוֹרָתוֹ) as at a place
        verse = "אֹרֶךְ יָמִים אַשְׂבִּיעֵהוּ וְאַרְאֵהוּ בִּישׁוּעָתִי"
        urn = T + "bible:psalms/91/16"
        index = IncipitIndex()
        index.add(urn, words(verse))
        index.verse_length_of[urn] = 5
        for before, expected in (
            ("וְנָתַן לָנוּ", {}),
            ("כַּכָּתוּב בְּתוֹרָתוֹ", {(1, 1, 1): urn}),
        ):
            with self.subTest(before=before):
                (block,) = [
                    i
                    for i in items("<b>עָלֵינוּ</b> לְשַׁבֵּחַ לַאֲדוֹן הַכֹּל", f"{before} {verse}:")
                    if isinstance(i, TextBlock)
                ]
                self.assertEqual(scripture_verses(block, index), expected)

    def test_a_citation_hints_a_verse_only_within_a_few_words_and_before_a_sof_pasuq(
        self,
    ):
        from opensiddur.importer.sefaria.match import _cited, word_places

        (block,) = [
            i
            for i in items(
                "<b>עָלֵינוּ</b> לְשַׁבֵּחַ",
                "כַּכָּתוּב בְּתוֹרָתוֹ אַחַת שְׁתַּיִם שָׁלֹשׁ אַרְבַּע חָמֵשׁ",
                "כַּכָּתוּב שָׁם: אַחַת שְׁתַּיִם",
            )
            if isinstance(i, TextBlock)
        ]
        places = word_places(block)
        at = {(place, token): i for i, (place, token) in enumerate(places)}
        # בְּתוֹרָתוֹ opens a place of its own (after the formula); the words after it are inside it
        self.assertTrue(_cited(places, at[((1, 1, 1), "אַחַת")]))
        self.assertTrue(_cited(places, at[((1, 1, 3), "שָׁלֹשׁ")]))
        self.assertFalse(_cited(places, at[((1, 1, 4), "אַרְבַּע")]))
        # a sof pasuq between: not that formula's verse
        self.assertFalse(_cited(places, at[((2, 2, 1), "שְׁתַּיִם")]))

    def test_words_some_sources_print_as_two_are_one_in_the_place_they_start(self):
        from opensiddur.importer.sefaria.match import word_places, words_of_places

        (block,) = [
            i for i in items("<b>הַלְלוּ</b> יָהּ הַלְלוּ אֶת יְהוָה") if isinstance(i, TextBlock)
        ]
        places = word_places(block)
        joined = [w for found in words_of_places(places) for w in found]
        self.assertEqual(joined, words("הַלְלוּ יָהּ הַלְלוּ אֶת יְהוָה"))

    def test_an_undecided_place_takes_the_verse_after_the_verse_found_before(self):
        from opensiddur.importer.sefaria.match import _resolve_alike

        before = T + "bible:chronicles_1/16/8"
        found = _resolve_alike(
            {(0, 0): before},
            {(1, 0): {T + "bible:chronicles_1/16/9", T + "bible:psalms/105/2"}},
        )
        self.assertEqual(found, {(0, 0): before, (1, 0): T + "bible:chronicles_1/16/9"})

    def test_a_text_ending_with_a_verses_first_words_does_not_quote_it(self):
        from opensiddur.importer.sefaria.match import scripture_verses

        # A selichah's line ending with Psalm 102:18's first half: fewer than six words are left,
        # and the verse is longer than they are
        # -- and the Bible registers the verse's first half as a scope of its own, four words, which
        # is not the verse either
        index = IncipitIndex()
        index.add(
            T + "bible:psalms/102/18", words("פָּנָה אֶל תְּפִלַּת הָעַרְעָר וְלֹא בָזָה אֶת תְּפִלָּתָם")
        )
        index.add(T + "bible:psalms/102/18/a", words("פָּנָה אֶל תְּפִלַּת הָעַרְעָר"))
        index.verse_length_of[T + "bible:psalms/102/18"] = 8
        (block,) = [
            i
            for i in items("<b>שְׁמַע</b> קוֹלֵנוּ וְרַחֵם עָלֵינוּ. פָּנָה אֶל תְּפִלַּת הָעַרְעָר")
            if isinstance(i, TextBlock)
        ]
        self.assertEqual(scripture_verses(block, index), {})

    def test_a_verse_held_short_but_longer_in_the_bible_is_not_quoted_by_its_opening(
        self,
    ):
        from opensiddur.importer.sefaria.match import scripture_verses

        # The index holds five words of a verse (a prayer book quoted its first half first), and the
        # Bible knows it longer: the five words are not the verse
        index = IncipitIndex()
        index.add(T + "bible:psalms/119/76", words("יְהִי נָא חַסְדְּךָ לְנַחֲמֵנִי"))
        index.verse_length_of[T + "bible:psalms/119/76"] = 7
        (block,) = [
            i
            for i in items("<b>עֲנֵנוּ</b> יְהֹוָה עֲנֵנוּ. יְהִי נָא חַסְדְּךָ לְנַחֲמֵנִי")
            if isinstance(i, TextBlock)
        ]
        self.assertEqual(scripture_verses(block, index), {})

    def test_a_half_verse_quoted_short_does_not_misdirect_the_verses_after_it(self):
        from opensiddur.importer.sefaria.match import scripture_verses

        # Numbers 29:12-13: between the verses, four words a Bible also holds as the first half of
        # Leviticus 23:25. Were that taken for a verse, 29:13 and 29:36, worded alike, would no
        # longer be told apart by the verse found before them.
        first = "וּבַחֲמִשָּׁה עָשָׂר יוֹם לַחֹדֶשׁ הַשְּׁבִיעִי מִקְרָא קֹדֶשׁ יִהְיֶה לָכֶם"
        half = "כָּל מְלֶאכֶת עֲבֹדָה לֹא תַעֲשׂוּ"
        alike = "וְהִקְרַבְתֶּם עֹלָה אִשֵּׁה רֵיחַ נִיחֹחַ לַיהוָה פָּרִים בְּנֵי בָקָר"
        index = IncipitIndex()
        index.add(T + "bible:numbers/29/12", words(first))
        index.add(T + "bible:leviticus/23/25", words(f"{half} וְהִקְרַבְתֶּם אִשֶּׁה לַיהוָה"))
        index.add(T + "bible:leviticus/23/25/a", words(half))
        index.verse_length_of[T + "bible:leviticus/23/25"] = 8
        index.add(T + "bible:numbers/29/13", words(f"{alike} שְׁלֹשָׁה עָשָׂר אֵילִם שְׁנָיִם"))
        index.add(T + "bible:numbers/29/36", words(f"{alike} אֶחָד אַיִל אֶחָד"))
        (block,) = [
            i
            for i in items(
                f"<b>וּבַחֲמִשָּׁה</b> {first.split(' ', 1)[1]}: {half} וְחַגֹּתֶם חַג לַיהוָה "
                f"שִׁבְעַת יָמִים: {alike} שְׁלֹשָׁה עָשָׂר:"
            )
            if isinstance(i, TextBlock)
        ]
        self.assertEqual(
            scripture_verses(block, index, T + "bible:numbers/29/12-13"),
            {(0, 0): T + "bible:numbers/29/12", (0, 2): T + "bible:numbers/29/13"},
        )

    def test_of_verses_worded_alike_in_a_chapter_the_one_in_the_texts_run_is_taken(
        self,
    ):
        from opensiddur.importer.sefaria.match import scripture_verses

        # Numbers 6:1 and 6:22 both open וַיְדַבֵּר יְהוָה אֶל מֹשֶׁה לֵּאמֹר דַּבֵּר אֶל
        alike = "וַיְדַבֵּר יְהוָה אֶל מֹשֶׁה לֵּאמֹר דַּבֵּר אֶל אַהֲרֹן וְאֶל בָּנָיו"
        index = IncipitIndex()
        index.add(T + "bible:numbers/6/1", words(alike))
        index.add(T + "bible:numbers/6/22", words(alike))
        (block,) = [
            i
            for i in items("<b>וַיְדַבֵּר</b> יְהֹוָה אֶל מֹשֶׁה לֵאמֹר", "דַבֵּר אֶל אַהֲרֹן וְאֶל בָּנָיו")
            if isinstance(i, TextBlock)
        ]
        self.assertEqual(
            scripture_verses(block, index, T + "bible:numbers/6/22-27"),
            {(0, 0): T + "bible:numbers/6/22"},
        )

    def test_a_half_verse_found_first_is_still_its_verse_from_a_full_incipit(self):
        from opensiddur.importer.sefaria.match import scripture_verses

        # six words of a verse's first half (a scope of its own) open the verse
        first_half = "וַיְהִי בִּישֻׁרוּן מֶלֶךְ בְּהִתְאַסֵּף רָאשֵׁי עָם יַחַד"
        index = IncipitIndex()
        index.add(T + "bible:deuteronomy/33/5", words(f"{first_half} שִׁבְטֵי יִשְׂרָאֵל"))
        index.add(T + "bible:deuteronomy/33/5/a", words(first_half))
        (block,) = [
            i
            for i in items(f"<b>וַיְהִי</b> {first_half.split(' ', 1)[1]} שִׁבְטֵי יִשְׂרָאֵל:")
            if isinstance(i, TextBlock)
        ]
        self.assertEqual(
            scripture_verses(block, index), {(0, 0): T + "bible:deuteronomy/33/5"}
        )

    def test_a_full_stop_inside_a_verse_does_not_open_another(self):
        from opensiddur.importer.sefaria.match import scripture_verses

        # the words after the full stop open another verse too (Exodus 31:17, then 20:11's opening)
        first = "בֵּינִי וּבֵין בְּנֵי יִשְׂרָאֵל אוֹת הִיא לְעֹלָם"
        second = "כִּי שֵׁשֶׁת יָמִים עָשָׂה יְהֹוָה אֶת הַשָּׁמַיִם וְאֶת הָאָרֶץ"
        index = IncipitIndex()
        index.add(T + "bible:exodus/31/17", words(f"{first} {second} וּבַיּוֹם הַשְּׁבִיעִי"))
        index.add(T + "bible:exodus/20/11", words(f"{second} אֶת הַיָּם וְאֶת כָּל אֲשֶׁר בָּם"))
        (block,) = [
            i
            for i in items(
                f"<b>בֵּינִי</b> {first.split(' ', 1)[1]}. {second} וּבַיּוֹם הַשְּׁבִיעִי:"
            )
            if isinstance(i, TextBlock)
        ]
        self.assertEqual(
            scripture_verses(block, index), {(0, 0): T + "bible:exodus/31/17"}
        )

    def test_a_phrase_inside_a_verse_does_not_open_another(self):
        from opensiddur.importer.sefaria.match import scripture_verses

        # Exodus 31:17 printed over two phrases, the second opening as Exodus 20:11 does
        first = "בֵּינִי וּבֵין בְּנֵי יִשְׂרָאֵל אוֹת הִיא לְעֹלָם"
        second = "כִּי שֵׁשֶׁת יָמִים עָשָׂה יְהֹוָה אֶת הַשָּׁמַיִם וְאֶת הָאָרֶץ"
        index = IncipitIndex()
        index.add(T + "bible:exodus/31/17", words(f"{first} {second} וּבַיּוֹם הַשְּׁבִיעִי"))
        index.add(T + "bible:exodus/20/11", words(f"{second} אֶת הַיָּם וְאֶת כָּל אֲשֶׁר בָּם"))
        (block,) = [
            i
            for i in items(
                f"<b>בֵּינִי</b> {first.split(' ', 1)[1]}", f"{second} וּבַיּוֹם הַשְּׁבִיעִי:"
            )
            if isinstance(i, TextBlock)
        ]
        self.assertEqual(
            scripture_verses(block, index), {(0, 0): T + "bible:exodus/31/17"}
        )
        # ... but after a sof pasuq, it does
        (after,) = [
            i
            for i in items(
                f"<b>בֵּינִי</b> {first.split(' ', 1)[1]}:", f"{second} אֶת הַיָּם:"
            )
            if isinstance(i, TextBlock)
        ]
        self.assertEqual(
            scripture_verses(after, index),
            {(0, 0): T + "bible:exodus/31/17", (1, 0): T + "bible:exodus/20/11"},
        )

    def test_of_verses_worded_alike_the_one_after_the_verse_before_is_found(self):
        from opensiddur.importer.sefaria.match import scripture_verses

        eighth = "זָכוֹר אֶת יוֹם הַשַּׁבָּת לְקַדְּשׁוֹ"
        ninth = "שֵׁשֶׁת יָמִים תַּעֲבֹד וְעָשִׂיתָ כָּל מְלַאכְתֶּךָ"
        index = IncipitIndex()
        index.add(T + "bible:exodus/20/8", words(f"{eighth} {ninth}"))
        index.add(T + "bible:exodus/20/9", words(ninth))
        index.add(T + "bible:deuteronomy/5/13", words(ninth))
        (block,) = [
            i
            for i in items(f"<b>זָכוֹר</b> {eighth.split(' ', 1)[1]}:", f"{ninth}:")
            if isinstance(i, TextBlock)
        ]
        self.assertEqual(
            scripture_verses(block, index),
            {(0, 0): T + "bible:exodus/20/8", (1, 0): T + "bible:exodus/20/9"},
        )
        # ... with no verse before, neither is, unless the text is scripture of the one's chapter
        (alone,) = [
            i
            for i in items("<b>הִנֵּה</b> אֲנִי מוּכָן", f"{ninth}:")
            if isinstance(i, TextBlock)
        ]
        self.assertEqual(scripture_verses(alone, index), {})
        self.assertEqual(
            scripture_verses(alone, index, T + "bible:exodus/20/8-11"),
            {(1, 0): T + "bible:exodus/20/9"},
        )
        # ... or after a verse it does not follow
        index.add(T + "bible:psalms/1/1", words("אַשְׁרֵי הָאִישׁ אֲשֶׁר לֹא הָלַךְ בַּעֲצַת רְשָׁעִים"))
        (after,) = [
            i
            for i in items("<b>אַשְׁרֵי</b> הָאִישׁ אֲשֶׁר לֹא הָלַךְ בַּעֲצַת רְשָׁעִים:", f"{ninth}:")
            if isinstance(i, TextBlock)
        ]
        self.assertEqual(
            scripture_verses(after, index, T + "bible:exodus/20/8-11"),
            {(0, 0): T + "bible:psalms/1/1", (1, 0): T + "bible:exodus/20/9"},
        )


class TestMint(unittest.TestCase):
    def test_a_blessing_is_named_after_its_formulas(self):
        text = "בָּרוּךְ אַתָּה יְהֹוָה אֱלֹהֵֽינוּ מֶֽלֶךְ הָעוֹלָם אֲשֶׁר קִדְּשָֽׁנוּ בְּמִצְוֹתָיו וְצִוָּֽנוּ עַל מִצְוַת צִיצִית"
        self.assertEqual(
            mint(text, set(), NO_SPELLINGS), T + "prayer:al_mitzvat_tzitzit"
        )

    def test_maqaf_and_stray_punctuation_do_not_hide_the_formula(self):
        text = "בָּרוּךְ אַתָּה יְהֹוָה , אֱלֹהֵֽינוּ מֶֽלֶךְ־הָעוֹלָם הַמּוֹצִיא לֶֽחֶם מִן הָאָֽרֶץ"
        self.assertEqual(
            mint(text, set(), NO_SPELLINGS), T + "prayer:hamotzi_lechem_min"
        )

    def test_a_taken_name_grows(self):
        text = "זֶה טֶקְסְט חָדָשׁ לְגַמְרֵי"
        self.assertEqual(
            mint(text, {T + "prayer:zeh_teqst_chadash"}, NO_SPELLINGS),
            T + "prayer:zeh_teqst_chadash_legamrei",
        )

    def test_a_whole_parenthetical_is_left_out_of_the_name(self):
        text = 'עוֹשֶׂה (בעשי"ת הַשָּׁלוֹם) שָׁלוֹם בִּמְרוֹמָיו'
        self.assertEqual(
            mint(text, set(), NO_SPELLINGS), T + "prayer:oseh_shalom_bimromav"
        )

    def test_unpointed_and_parenthesized_words_are_not_the_name(self):
        text = '(בעשי"ת) זֶה טֶקְסְט חָדָשׁ'
        self.assertEqual(
            mint(text, set(), NO_SPELLINGS), T + "prayer:zeh_teqst_chadash"
        )


def documents(*bodies: str) -> IncipitIndex:
    """An index built as the collection's is, from synthetic documents."""
    from lxml import etree

    from opensiddur.importer.util.incipit import index_document

    index = IncipitIndex()
    for body in bodies:
        index_document(
            index,
            etree.fromstring(
                f'<tei:TEI xmlns:tei="http://www.tei-c.org/ns/1.0" xmlns:j="http://jewishliturgy.org/ns/jlptei/2">'
                f"<tei:text><tei:body>{body}</tei:body></tei:text></tei:TEI>"
            ),
        )
    index.open_with_parts()
    return index


def div(urn: str, text: str) -> str:
    return f'<tei:div corresp="{T}{urn}"><tei:p>{text}</tei:p></tei:div>'


BINAH_OPEN = "אַתָּה חוֹנֵן לְאָדָם דַּעַת וּמְלַמֵּד לֶאֱנוֹשׁ בִּינָה"
BINAH_END_ASHKENAZ = "חָנֵּנוּ מֵאִתְּךָ דֵּעָה בִּינָה וְהַשְׂכֵּל בָּרוּךְ אַתָּה יְיָ חוֹנֵן הַדָּעַת"
BINAH_SEFARD = [
    "<b>אַתָּה חוֹנֵן</b> לְאָדָם דַּעַת",
    "וּמְלַמֵּד לֶאֱנוֹשׁ בִּינָה:",
    "חָנֵּנוּ מֵאִתְּךָ",
    "חָכְמָה בִּינָה וָדָעַת",
    "בָּרוּךְ אַתָּה יְהֹוָה",
    "חוֹנֵן הַדָּעַת:",
]
BINAH = (
    f'<tei:div corresp="{T}prayer:amidah/binah"><tei:p>'
    f'<tei:milestone unit="part" corresp="{T}prayer:amidah/binah/opening"/>{BINAH_OPEN} '
    f'<tei:milestone unit="part" corresp="{T}prayer:amidah/binah/conclusion"/>{BINAH_END_ASHKENAZ}'
    "</tei:p></tei:div>"
)


class TestStageTwo(unittest.TestCase):
    def test_a_blessing_is_known_by_its_closing_in_another_rites_words(self):
        outcome = decide([("L", items(*BINAH_SEFARD))], documents(BINAH))
        self.assertEqual([r.urn for r in outcome.decided], [T + "prayer:amidah/binah"])

    def test_a_blessing_opened_otherwise_is_found_by_its_closing_alone(self):
        sefard = [
            "<b>אַהֲבַת עוֹלָם</b> אֲהַבְתָּנוּ",
            "חֶמְלָה גְדוֹלָה",
            "בָּרוּךְ אַתָּה יְהֹוָה",
            "הַבּוֹחֵר בְּעַמּוֹ יִשְׂרָאֵל בְּאַהֲבָה:",
        ]
        index = documents(
            div(
                "prayer:ahavah_rabbah",
                "אַהֲבָה רַבָּה אֲהַבְתָּנוּ חֶמְלָה גְדוֹלָה בָּרוּךְ אַתָּה יְיָ הַבּוֹחֵר בְּעַמּוֹ יִשְׂרָאֵל בְּאַהֲבָה",
            )
        )
        outcome = decide([("L", items(*sefard))], index)
        self.assertEqual(outcome.decided[0].urn, T + "prayer:ahavah_rabbah")

    def test_a_block_that_runs_into_another_text_is_cut_there(self):
        other = (
            "אֱלֹהַי נְשָׁמָה שֶׁנָּתַתָּ בִּי טְהוֹרָה הִיא אַתָּה בְרָאתָהּ אַתָּה יְצַרְתָּהּ "
            "אַתָּה נְפַחְתָּהּ בִּי וְאַתָּה מְשַׁמְּרָהּ בְּקִרְבִּי"
        )
        index = documents(div("prayer:elohai_neshamah", other))
        outcome = decide(
            [
                (
                    "L",
                    items(
                        *UNKNOWN,
                        "אֱלֹהַי נְשָׁמָה שֶׁנָּתַתָּ בִּי טְהוֹרָה הִיא",
                        "אַתָּה בְרָאתָהּ אַתָּה יְצַרְתָּהּ אַתָּה נְפַחְתָּהּ בִּי",
                        "וְאַתָּה מְשַׁמְּרָהּ בְּקִרְבִּי",
                    ),
                )
            ],
            index,
        )
        self.assertEqual([r.kind for r in outcome.decided], ["new", "existing"])
        self.assertEqual(outcome.decided[1].urn, T + "prayer:elohai_neshamah")

    def test_a_line_quoted_from_the_end_of_another_text_does_not_cut(self):
        line = "אָבִינוּ מַלְכֵּנוּ חָנֵּנוּ וַעֲנֵנוּ כִּי אֵין בָּנוּ מַעֲשִׂים עֲשֵׂה עִמָּנוּ צְדָקָה וָחֶסֶד וְהוֹשִׁיעֵנוּ"
        index = documents(
            f'<tei:div corresp="{T}prayer:avinu_malkenu"><tei:p>'
            f'<tei:milestone unit="part" corresp="{T}prayer:avinu_malkenu/a"/>{" ".join(PART_A)} '
            f'<tei:milestone unit="part" corresp="{T}prayer:avinu_malkenu/chonnenu"/>{line}</tei:p></tei:div>'
        )
        outcome = decide(
            [("L", items(*UNKNOWN, line, "וְעוֹד דְּבָרִים אֲחֵרִים שֶׁל הַתְּפִלָּה"))], index
        )
        self.assertEqual(len(outcome.decided), 1)

    def test_a_chapter_ends_at_its_last_verse(self):
        verses = ["מִזְמוֹר לְתוֹדָה הָרִיעוּ לַיהוָה כָּל הָאָרֶץ", "עִבְדוּ אֶת יְהוָה בְּשִׂמְחָה בֹּאוּ לְפָנָיו"]
        index = documents(
            f'<tei:div corresp="{T}bible:psalms/100"><tei:p>'
            f'<tei:milestone unit="verse" corresp="{T}bible:psalms/100/1"/>{verses[0]} '
            f'<tei:milestone unit="verse" corresp="{T}bible:psalms/100/2"/>{verses[1]}</tei:p></tei:div>'
        )
        outcome = decide([("L", items(*verses, *UNKNOWN))], index)
        self.assertEqual([r.urn for r in outcome.decided][0], T + "bible:psalms/100")
        self.assertEqual(len(outcome.decided), 2)

    def test_a_chapter_whose_refrain_opens_an_earlier_verse_ends_at_its_last(self):
        refrain = "רוֹמְמוּ יְהוָה אֱלֹהֵינוּ וְהִשְׁתַּחֲווּ"
        verses = [
            "מִזְמוֹר לְתוֹדָה הָרִיעוּ לַיהוָה כָּל הָאָרֶץ",
            f"{refrain} לַהֲדֹם רַגְלָיו קָדוֹשׁ הוּא",
            "מֹשֶׁה וְאַהֲרֹן בְּכֹהֲנָיו וּשְׁמוּאֵל בְּקֹרְאֵי שְׁמוֹ",
            f"{refrain} לְהַר קָדְשׁוֹ כִּי קָדוֹשׁ",
        ]
        index = documents(
            f'<tei:div corresp="{T}bible:psalms/99"><tei:p>'
            + " ".join(
                f'<tei:milestone unit="verse" corresp="{T}bible:psalms/99/{n}"/>{v}'
                for n, v in enumerate(verses, 1)
            )
            + "</tei:p></tei:div>"
        )
        outcome = decide([("L", items(*verses, *UNKNOWN))], index)
        self.assertEqual(outcome.decided[0].urn, T + "bible:psalms/99")
        self.assertEqual(
            outcome.decided[1].block, len(verses) + 1
        )  # cut after the last verse

    def test_a_whole_verse_is_the_verse_though_a_liturgical_text_is_it_too(self):
        verse = "וְעָרְבָה לַיהוָה מִנְחַת יְהוּדָה וִירוּשָׁלָם כִּימֵי עוֹלָם וּכְשָׁנִים קַדְמֹנִיּוֹת"
        index = documents(
            f'<tei:div corresp="{T}bible:malachi/3"><tei:p>'
            f'<tei:milestone unit="verse" corresp="{T}bible:malachi/3/4"/>{verse} '
            f'<tei:milestone unit="verse" corresp="{T}bible:malachi/3/5"/>{" ".join(UNKNOWN)}'
            f'</tei:p></tei:div><tei:div corresp="{T}prayer:qorbanot/vearvah"><tei:p>{verse}</tei:p></tei:div>'
        )
        outcome = decide(
            [
                (
                    "L",
                    items(
                        "<b>וְעָרְבָה</b> לַיהוָה מִנְחַת יְהוּדָה וִירוּשָׁלָם",
                        "כִּימֵי עוֹלָם וּכְשָׁנִים קַדְמֹנִיּוֹת",
                    ),
                )
            ],
            index,
        )
        self.assertEqual(outcome.decided[0].urn, T + "bible:malachi/3/4")

    def test_a_block_that_is_one_whole_verse_is_that_verse(self):
        verse = "וְעָרְבָה לַיהוָה מִנְחַת יְהוּדָה וִירוּשָׁלָם כִּימֵי עוֹלָם וּכְשָׁנִים קַדְמֹנִיּוֹת"
        index = documents(
            f'<tei:div corresp="{T}bible:malachi/3"><tei:p>'
            f'<tei:milestone unit="verse" corresp="{T}bible:malachi/3/4"/>{verse} '
            f'<tei:milestone unit="verse" corresp="{T}bible:malachi/3/5"/>{" ".join(UNKNOWN)}'
            "</tei:p></tei:div>"
        )
        outcome = decide(
            [
                (
                    "L",
                    items(
                        "<b>וְעָרְבָה</b> לַיהוָה מִנְחַת יְהוּדָה וִירוּשָׁלָם",
                        "כִּימֵי עוֹלָם וּכְשָׁנִים קַדְמֹנִיּוֹת",
                    ),
                )
            ],
            index,
        )
        self.assertEqual(outcome.decided[0].urn, T + "bible:malachi/3/4")

    def test_a_later_printing_worded_otherwise_is_a_variant(self):
        later = [MODEH[0], "מֶֽלֶךְ חַי וְקַיָּם וְנִצָּח", "שֶׁהֶחֱזַֽרְתָּ בִּי נִשְׁמָתִי", "רַבָּה אֱמוּנָתֶֽךָ לְעוֹלָם"]
        outcome = decide_work(
            "w",
            [("A", items(*MODEH)), ("B", items(*later))],
            IncipitIndex(),
            {},
            set(),
            spellings=NO_SPELLINGS,
            places={"B": "b"},
        )
        first, second = outcome.decided
        self.assertEqual((second.kind, second.urn), ("variant", first.urn))

    def test_a_variant_decided_before_a_kept_one_numbers_its_own_phrases_after_it(self):
        later = [MODEH[0], "מֶֽלֶךְ חַי וְקַיָּם וְנִצָּח", *MODEH[2:]]
        other = [*MODEH[:2], "שֶׁהֶחֱזַֽרְתָּ בִּי נִשְׁמָתִי בְּרַחֲמִים רַבִּים", MODEH[3]]
        places = {"B": "b", "C": "c"}
        first = decide_work(
            "w",
            [("A", items(*MODEH)), ("C", items(*other))],
            IncipitIndex(),
            {},
            set(),
            spellings=NO_SPELLINGS,
            places=places,
        )
        kept = first.decided[1]
        again = decide_work(
            "w",
            [("A", items(*MODEH)), ("B", items(*later)), ("C", items(*other))],
            IncipitIndex(),
            first.records,
            set(),
            spellings=NO_SPELLINGS,
            places=places,
        )
        (inserted,) = again.decided
        own = set(inserted.phrases) - set(range(1, len(MODEH) + 1))
        self.assertTrue(own)
        self.assertFalse(own & set(kept.phrases))

    def test_a_parenthesized_passage_is_an_insertion(self):
        passage = [
            f"(אַתָּה חוֹנַנְתָּנוּ פָּסוּק {n} חָדָשׁ" if n == "א" else f"פָּסוּק {n} חָדָשׁ לְגַמְרֵי"
            for n in "אבגדהו"
        ]
        passage[-1] += ")"
        outcome = decide_work(
            "w",
            [("A", items(*MODEH)), ("B", items(*MODEH[:2], *passage, *MODEH[2:]))],
            IncipitIndex(),
            {},
            set(),
            spellings=NO_SPELLINGS,
            places={"B": "b"},
        )
        self.assertEqual([r.kind for r in outcome.decided], ["new", "variant"])

    def test_curated_choices_and_joins(self):
        from opensiddur.importer.sefaria.equivalents import (
            Choice,
            Equivalents,
            Join,
            apply_joins,
        )

        table = Equivalents(
            texts=(Choice(tuple(words("זֶה טֶקְסְט")), T + "prayer:chosen_name"),),
            joins=(Join(tuple(words("וְעוֹד דָּבָר"))),),
        )
        leaf = apply_joins("L", items(*UNKNOWN, "", "<b>וְעוֹד דָּבָר</b> שׁוֹנֶה מְאֹד"), table)
        outcome = decide_work(
            "w",
            [("L", leaf)],
            IncipitIndex(),
            {},
            set(),
            spellings=NO_SPELLINGS,
            equivalents=table,
            registered=set(),
        )
        (record,) = outcome.decided
        self.assertEqual((record.kind, record.urn), ("new", T + "prayer:chosen_name"))
        self.assertIn("chosen in equivalents.yaml", record.evidence[0])

    def test_the_next_part_of_the_same_text_is_preferred(self):
        index = documents(
            div("prayer:yotzer_or/qadosh", "קָדוֹשׁ קָדוֹשׁ קָדוֹשׁ יְיָ צְבָאוֹת מְלֹא כָל הָאָרֶץ כְּבוֹדוֹ"),
            div("prayer:amidah/qedushah/neqaddesh", " ".join(UNKNOWN)),
            div(
                "prayer:amidah/qedushah/qadosh",
                "קָדוֹשׁ קָדוֹשׁ קָדוֹשׁ יְיָ צְבָאוֹת מְלֹא כָל הָאָרֶץ כְּבוֹדוֹ",
            ),
        )
        leaf = items(
            *UNKNOWN, "", "<b>קָדוֹשׁ קָדוֹשׁ קָדוֹשׁ</b> יְהֹוָה צְבָאוֹת", "מְלֹא כָל הָאָֽרֶץ כְּבוֹדוֹ:"
        )
        outcome = decide([("L", leaf)], index)
        self.assertEqual(
            [r.urn for r in outcome.decided],
            [
                T + "prayer:amidah/qedushah/neqaddesh",
                T + "prayer:amidah/qedushah/qadosh",
            ],
        )


class TestPetitionNames(unittest.TestCase):
    def test_a_petition_is_named_past_its_formula(self):
        text = "יְהִי רָצוֹן מִלְּפָנֶיךָ יְהֹוָה אֱלֹהֵינוּ וֵאלֹהֵי אֲבוֹתֵינוּ שֶׁתִּשְׁלַח מְהֵרָה רְפוּאָה שְׁלֵמָה"
        self.assertEqual(
            mint(text, set(), NO_SPELLINGS),
            T + "prayer:yehi_ratzon_shetishlach_meherah",
        )

    def test_a_response_before_the_text_is_not_its_name(self):
        text = "אָמֵן. כְּשֵׁם שֶׁנִּכְנַס לַבְּרִית כֵּן יִכָּנֵס לְתוֹרָה"
        self.assertEqual(
            mint(text, set(), NO_SPELLINGS), T + "prayer:keshem_shenikhnas_laberit"
        )


class TestRecords(unittest.TestCase):
    def test_round_trip(self):
        record = TextRecord(
            "w", "A / B", 3, T + "prayer:x", "new", "אבג", "h", ["why"], [2, 1]
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "urns.jsonl"
            save_records({record.key: record}, path)
            self.assertEqual(load_records(path), {record.key: record})


class TestSelichot(unittest.TestCase):
    """The Metsudah Selichot: numbered selichot, their address, and paragraphs that reprint a
    text the book first printed phrase by phrase."""

    def test_a_selichah_is_named_after_its_address(self):
        text = "אֱלֹהֵֽינוּ וֵאלֹהֵי אֲבוֹתֵֽינוּ אֵיךְ נִפְתַּח פֶּה לְפָנֶיךָ"
        self.assertEqual(
            mint(text, set(), NO_SPELLINGS, "poem"), T + "poem:eikh_niftach_peh"
        )

    def test_a_name_taken_in_the_other_namespace_grows(self):
        text = "זֶה טֶקְסְט חָדָשׁ לְגַמְרֵי"
        self.assertEqual(
            mint(text, {T + "prayer:zeh_teqst_chadash"}, NO_SPELLINGS, "poem"),
            T + "poem:zeh_teqst_chadash_legamrei",
        )

    def test_an_address_alone_is_still_a_name(self):
        text = "אֱלֹהֵֽינוּ וֵאלֹהֵי אֲבוֹתֵֽינוּ תָּבֹא"
        self.assertEqual(
            mint(text, set(), NO_SPELLINGS), T + "prayer:eloheinu_velohei_avoteinu"
        )

    def test_a_numbered_text_is_minted_in_the_numbered_namespace(self):
        leaf = items(
            "א. <small>פתיחה. חתום בנימין.</small>",
            *UNKNOWN,
            "<b>עוֹד טֶקְסְט</b> חָדָשׁ לְגַמְרֵי",
        )
        outcome = decide_work(
            "w",
            [("L", leaf)],
            IncipitIndex(),
            {},
            set(),
            spellings=NO_SPELLINGS,
            numbered_namespace="poem",
        )
        self.assertEqual(
            [r.urn.split(":")[3] for r in outcome.decided], ["poem", "prayer"]
        )

    def test_a_paragraph_with_the_first_printings_words_is_a_repeat(self):
        lines = ["<b>עֲנֵנוּ יְהֹוָה</b> עֲנֵנוּ", "עֲנֵנוּ אֱלֹהֵינוּ עֲנֵנוּ", "עֲנֵנוּ אָבִינוּ עֲנֵנוּ"]
        paragraph = "<b>עֲנֵנוּ יְהֹוָה</b> עֲנֵנוּ עֲנֵנוּ אֱלֹהֵינוּ עֲנֵנוּ עֲנֵנוּ אָבִינוּ עֲנֵנוּ"
        outcome = decide([("A", items(*lines)), ("B", items(paragraph, *UNKNOWN))])
        self.assertEqual(
            [(r.leaf, r.kind) for r in outcome.decided],
            [("A", "new"), ("B", "repeat"), ("B", "new")],
        )
        self.assertEqual(outcome.decided[1].urn, outcome.decided[0].urn)


class TestRegroupedLength(unittest.TestCase):
    def test_the_phrases_that_hold_the_words(self):
        from opensiddur.importer.sefaria.match import regrouped_length

        self.assertEqual(regrouped_length(["a b c", "d", "e f"], ["a b", "c d"]), 2)

    def test_words_that_differ_or_end_inside_a_phrase(self):
        from opensiddur.importer.sefaria.match import regrouped_length

        self.assertIsNone(regrouped_length(["a b x"], ["a b c"]))
        self.assertIsNone(regrouped_length(["a b c d"], ["a b c"]))
        self.assertIsNone(regrouped_length(["a"], ["a b"]))


class TestLaterTextTheTextPrints(unittest.TestCase):
    VAYAAVOR = "וַיַּעֲבֹר יְהֹוָה עַל פָּנָיו וַיִּקְרָא"
    MIDDOT = "יְהֹוָה יְהֹוָה אֵל רַחוּם וְחַנּוּן אֶרֶךְ אַפַּיִם וְרַב חֶסֶד וֶאֱמֶת"

    def phrases(self):
        return [words(self.VAYAAVOR), words(self.MIDDOT)]

    def test_words_the_collection_prints_with_the_text_do_not_cut_it(self):
        index = index_of(
            prayer_c_vayaavor=self.VAYAAVOR + " " + self.MIDDOT,
            prayer_c_middot=self.MIDDOT + " נֹצֵר חֶסֶד לָאֲלָפִים",
        )
        self.assertIsNone(later_text(self.phrases(), T + "prayer:vayaavor", index))

    def test_a_text_the_collection_prints_apart_still_cuts(self):
        index = index_of(
            prayer_c_vayaavor=self.VAYAAVOR + " וְעוֹד דְּבָרִים אֲחֵרִים לְגַמְרֵי",
            prayer_c_middot=self.MIDDOT + " נֹצֵר חֶסֶד לָאֲלָפִים",
        )
        self.assertEqual(
            later_text(self.phrases(), T + "prayer:vayaavor", index),
            (1, T + "prayer:middot"),
        )


class TestStanzasWordedOtherwise(unittest.TestCase):
    """A pizmon another rite words a little otherwise (Nusach Lita's Yisrael Nosha): each of its
    stanzas is the collection's stanza it agrees with, not swallowed by the one before."""

    S1 = "יִשְׂרָאֵל נוֹשַׁע בַּיהֹוָה תְּשׁוּעַת עוֹלָמִים גַּם הַיּוֹם יִוָּשְׁעוּ מִפִּיךָ שׁוֹכֵן מְרוֹמִים"
    S2 = "שְׁעָרֶיךָ הֵם דּוֹפְקִים כַּעֲנִיִּים וְדַלִּים צְקוֹן לַחֲשָׁם קְשֹׁב יָהּ שׁוֹכֵן מְעֻלִּים"
    S3 = "פְּחוּדִים הֵם מִכָּל צָרֵיהֶם מִמְּחָרְפֵיהֶם וּמִמְּגַדְּפֵיהֶם נָא אַל תַּעַזְבֵם יְהֹוָה אֱלֹהֵי אֲבוֹתֵיהֶם"
    LITA_S3 = [
        "פְּחוּדִים הֵם מִכָּל צָרוֹת",
        "מִמְּחָרְפֵיהֶם וּמִלּוֹחֲצֵיהֶם",
        "נָא אַל תַּעַזְבֵם",
        "יְהֹוָה אֱלֹהֵי אֲבוֹתֵיהֶם",
    ]

    def index(self):
        body = "".join(
            f'<tei:milestone unit="stanza" corresp="{T}poem:nosha/stanza_{n}"/>{text} '
            for n, text in enumerate((self.S1, self.S2, self.S3), 1)
        )
        return documents(
            f'<tei:div corresp="{T}poem:nosha"><tei:p>{body}</tei:p></tei:div>'
        )

    def test_each_stanza_is_the_collections(self):
        lines = [
            "<b>יִשְׂרָאֵל נוֹשַׁע</b> בַּיהֹוָה תְּשׁוּעַת עוֹלָמִים",
            "גַּם הַיּוֹם יִוָּשְׁעוּ מִפִּיךָ שׁוֹכֵן מְרוֹמִים",
            "שְׁעָרֶיךָ הֵם דּוֹפְקִים כַּעֲנִיִּים וְדַלִּים",
            "צְקוֹן לַחֲשָׁם קְשֹׁב יָהּ שׁוֹכֵן מְעֻלִּים",
            *self.LITA_S3,
        ]
        outcome = decide([("L", items(*lines))], self.index())
        self.assertEqual(
            [r.urn.rsplit("/", 1)[-1] for r in outcome.decided],
            ["stanza_1", "stanza_2", "stanza_3"],
        )
        self.assertEqual([r.block for r in outcome.decided], [1, 3, 5])


class TestRunsOnIntoItsOwnText(unittest.TestCase):
    def test_a_text_the_volume_printed_before_cuts_a_block(self):
        # The earlier text again, its opening not marked: nothing but its words ends the block.
        unmarked = [UNKNOWN[0].replace("<b>", "").replace("</b>", ""), *UNKNOWN[1:]]
        later = items(
            "<b>עוֹד טֶקְסְט</b> חָדָשׁ לְגַמְרֵי בְּלִי מָקוֹר", "וְעוֹד שׁוּרָה אַחַת שֶׁלּוֹ", *unmarked
        )
        outcome = decide([("A", items(*UNKNOWN)), ("B", later)])
        self.assertEqual(
            [(r.leaf, r.kind) for r in outcome.decided],
            [("A", "new"), ("B", "new"), ("B", "repeat")],
        )


class TestPoemWordedOtherwise(unittest.TestCase):
    ASHER = (
        "אָדוֹן דִּין אִם יִדַּקֵּן בְּחֵקֶר פֹּעַל אִם יִבָּדֵק גֶּבֶר לְפָנֶיךָ לֹא יִצְדַּק דֹּפִי תִּתֵּן "
        "בִּצְבָא מַעְלָה הֵן בְּמַלְאָכֶיךָ תָּשִׂים תָּהֳלָה"
    )
    LITA = [
        "א. <small>חתום זבדיה</small>",
        "אֱלֹהֵֽינוּ וֵאלֹהֵי אֲבוֹתֵֽינוּ",
        "אָדוֹן דִּין אִם יְדֻקְדַּק",
        "בְּחֵקֶר פֹּעַל אִם יֻבְדַּק",
        "גֶּבֶר לְפָנֶיךָ לֹא יִצְדַּק",
        "דֹּפִי תִּתֵּן בִּצְבָא מַעְלָה",
        "הֵן בְּמַלְאָכֶיךָ תָּשִׂים תָּהֳלָה",
    ]

    def decide(self, lines):
        return decide_work(
            "w",
            [("L", items(*lines))],
            index_of(poem_c_adon_din=self.ASHER),
            {},
            set(),
            spellings=NO_SPELLINGS,
            numbered_namespace="poem",
        )

    def test_a_numbered_selichah_is_the_collections_poem(self):
        (record,) = self.decide(self.LITA).decided
        self.assertEqual((record.kind, record.urn), ("existing", T + "poem:adon_din"))

    def test_an_unnumbered_text_is_not_matched_so(self):
        (record,) = self.decide(self.LITA[1:]).decided
        self.assertEqual(record.kind, "new")


class TestKaddishParts(unittest.TestCase):
    """A Kaddish printed part by part: its יתגדל is ``kaddish/yitgaddal``, not the half Kaddish
    the collection builds of it and the parts after it."""

    YITGADDAL = "יִתְגַּדַּל וְיִתְקַדַּשׁ שְׁמֵהּ רַבָּא בְּעָלְמָא דִּי בְרָא כִרְעוּתֵהּ וְיַמְלִיךְ מַלְכוּתֵהּ"
    RESPONSE = "יְהֵא שְׁמֵהּ רַבָּא מְבָרַךְ לְעָלַם וּלְעָלְמֵי עָלְמַיָּא"
    YITBARAKH = "יִתְבָּרַךְ וְיִשְׁתַּבַּח וְיִתְפָּאַר וְיִתְרוֹמַם וְיִתְנַשֵּׂא וְיִתְהַדָּר"

    def index(self):
        parts = "".join(
            div(f"prayer:kaddish/{name}", text)
            for name, text in (
                ("yitgaddal", self.YITGADDAL),
                ("yehe_shemeh", self.RESPONSE),
                ("yitbarakh", self.YITBARAKH),
            )
        )
        chatzi = (
            f'<tei:div corresp="{T}prayer:kaddish/chatzi">'
            + "".join(
                f'<j:transclude target="{T}prayer:kaddish/{n}"/>'
                for n in ("yitgaddal", "yehe_shemeh", "yitbarakh")
            )
            + "</tei:div>"
        )
        # Another book prints the half Kaddish whole, so its words find it first.
        whole = div(
            "prayer:kaddish/chatzi",
            " ".join((self.YITGADDAL, self.RESPONSE, self.YITBARAKH)),
        )
        return documents(parts, chatzi, whole)

    def test_the_opening_lines_are_the_first_part(self):
        lines = [
            "<b>יִתְגַּדַּל וְיִתְקַדַּשׁ</b> שְׁמֵהּ רַבָּא",
            "בְּעָלְמָא דִּי בְרָא כִרְעוּתֵהּ",
            "וְיַמְלִיךְ מַלְכוּתֵהּ",
            self.RESPONSE,
            self.YITBARAKH,
        ]
        outcome = decide([("L", items(*lines))], self.index())
        self.assertEqual(
            [r.urn.rsplit("/", 1)[-1] for r in outcome.decided][:2],
            ["yitgaddal", "yehe_shemeh"],
        )

    def test_a_block_running_on_into_a_kaddish_chosen_whole(self):
        from opensiddur.importer.sefaria.equivalents import Choice, Equivalents

        table = Equivalents(
            texts=(
                Choice(
                    tuple(words("יִתְגַּדַּל וְיִתְקַדַּשׁ")),
                    T + "prayer:kaddish/chatzi",
                    ends=tuple(words("לְעָלַם וּלְעָלְמֵי עָלְמַיָּא")),
                ),
            )
        )
        # The Kaddish runs on at the end of the block before, unmarked, in words of its own.
        lines = [*UNKNOWN, "יִתְגַּדַּל וְיִתְקַדַּשׁ שְׁמֵהּ רַבָּא", "וְיַצְמַח פּוּרְקָנֵהּ", self.RESPONSE]
        outcome = decide_work(
            "w",
            [("L", items(*lines))],
            IncipitIndex(),
            {},
            set(),
            spellings=NO_SPELLINGS,
            equivalents=table,
            registered=set(),
        )
        self.assertEqual(
            [r.urn.rsplit(":", 1)[-1] for r in outcome.decided][-1], "kaddish/chatzi"
        )
        self.assertEqual(len(outcome.decided), 2)

    def test_a_text_chosen_by_its_last_words_ends_with_them_in_a_variant_printing(self):
        from opensiddur.importer.sefaria.equivalents import Choice, Equivalents

        table = Equivalents(
            texts=(
                Choice(
                    tuple(words("שְׁמַע יִשְׂרָאֵל")),
                    T + "prayer:shema",
                    ends=tuple(words("אֲנִי יְהֹוָה אֱלֹהֵיכֶם")),
                ),
                Choice(
                    tuple(words("שְׁמַע יִשְׂרָאֵל")),
                    T + "prayer:shema",
                    leaf="Later",
                    ends=tuple(words("אֲנִי יְהֹוָה אֱלֹהֵיכֶם הֶעָרָה אֱמֶת")),
                ),
            )
        )
        first = [
            "שְׁמַע יִשְׂרָאֵל יְהֹוָה אֱלֹהֵינוּ יְהֹוָה אֶחָד",
            "וְאָהַבְתָּ אֵת יְהֹוָה אֱלֹהֶיךָ בְּכָל לְבָבְךָ",
            "וַיֹּאמֶר יְהֹוָה אֶל מֹשֶׁה לֵּאמֹר אֲנִי יְהֹוָה אֱלֹהֵיכֶם",
        ]
        # The later printing's last phrase goes on with a note and אֱמֶת, then the reader's few
        # words: the first printing's and more, which a variant would keep; but the text ends
        # where it was chosen to.
        later = [*first[:2], first[2] + " הֶעָרָה אֱמֶת", "יְהֹוָה אֱלֹהֵיכֶם אֱמֶת"]
        outcome = decide_work(
            "w",
            [("First", items(*first)), ("Later", items(*later))],
            IncipitIndex(),
            {},
            set(),
            spellings=NO_SPELLINGS,
            equivalents=table,
            registered=set(),
        )
        shema, reader = [r for r in outcome.decided if r.leaf == "Later"]
        self.assertEqual((shema.urn, len(shema.phrases)), (T + "prayer:shema", 3))
        self.assertNotEqual(reader.urn, T + "prayer:shema")

    def test_a_lapsed_first_printing_running_on_past_its_chosen_end_is_decided_again(
        self,
    ):
        from opensiddur.importer.sefaria.equivalents import Choice, Equivalents

        # Shema Koleinu's first printing, chosen to end at ושמע תפלתנו; its record lapsed (a
        # record for the fast-day Aneinu after it was dropped, so the block now holds both). The
        # text keeps its URN but not the Aneinu: the block is divided again at the choice's end.
        table = Equivalents(
            texts=(
                Choice(
                    tuple(words("שְׁמַע קוֹלֵנוּ")),
                    T + "prayer:amidah/tefillah/opening",
                    ends=tuple(words("וּשְׁמַע תְּפִלָּתֵנוּ")),
                ),
                Choice(
                    tuple(words("עֲנֵנוּ יְהֹוָה עֲנֵנוּ")), T + "prayer:amidah/aneinu/opening"
                ),
            )
        )
        lines = [
            "<b>שְׁמַע קוֹלֵנוּ</b> יְהֹוָה אֱלֹהֵינוּ",
            "חוּס וְרַחֵם עָלֵינוּ וּשְׁמַע תְּפִלָּתֵנוּ",
            "עֲנֵנוּ יְהֹוָה עֲנֵנוּ בְּיוֹם צוֹם תַּעֲנִיתֵנוּ",
            "כִּי בְצָרָה גְדוֹלָה אֲנָחְנוּ",
        ]
        blocks = items(*lines)
        (block,) = [b for b in blocks if isinstance(b, TextBlock)]
        stale = TextRecord(
            work="w",
            leaf="L",
            block=block.first_index,
            urn=T + "prayer:amidah/tefillah/opening",
            kind="existing",
            incipit="שְׁמַע קוֹלֵנוּ יְהֹוָה אֱלֹהֵינוּ חוּס וְרַחֵם",
            as_of="0" * 16,
            evidence=["chosen in equivalents.yaml"],
        )
        outcome = decide_work(
            "w",
            [("L", blocks)],
            IncipitIndex(),
            {("w", "L", block.first_index): stale},
            set(),
            spellings=NO_SPELLINGS,
            equivalents=table,
            registered=set(),
        )
        self.assertEqual(
            [
                (r.urn.rsplit(":", 1)[-1], len(r.phrases or [1, 2]))
                for r in outcome.decided
            ],
            [("amidah/tefillah/opening", 2), ("amidah/aneinu/opening", 2)],
        )
        self.assertEqual(
            [r.urn.rsplit(":", 1)[-1] for r in outcome.lapsed],
            ["amidah/tefillah/opening"],
        )

    def test_a_lapsed_new_text_cut_before_a_chosen_text_keeps_its_minted_name(self):
        from opensiddur.importer.sefaria.equivalents import Choice, Equivalents

        # Tzidkatekha, then the full Kaddish unmarked, decided as one text under older code:
        # when its record lapses, the Kaddish is cut off and the text keeps the name it was
        # minted under -- though that name is taken (by itself), not a longer one.
        table = Equivalents(
            texts=(
                Choice(
                    tuple(words("יִתְגַּדַּל וְיִתְקַדַּשׁ")),
                    T + "prayer:kaddish/shalem",
                    ends=tuple(words("וְעַל כָּל יִשְׂרָאֵל וְאִמְרוּ אָמֵן")),
                ),
            )
        )
        lines = [
            "<b>צִדְקָתְךָ</b> כְּהַרְרֵי אֵל מִשְׁפָּטֶיךָ תְּהוֹם רַבָּה",
            "צִדְקָתְךָ צֶדֶק לְעוֹלָם וְתוֹרָתְךָ אֱמֶת",
            "יִתְגַּדַּל וְיִתְקַדַּשׁ שְׁמֵהּ רַבָּא",
            "תִּתְקַבַּל צְלוֹתְהוֹן",
            "יְהֵא שְׁלָמָא רַבָּא וְעַל כָּל יִשְׂרָאֵל וְאִמְרוּ אָמֵן",
        ]
        blocks = items(*lines)
        (block,) = [b for b in blocks if isinstance(b, TextBlock)]
        stale = TextRecord(
            work="w",
            leaf="L",
            block=block.first_index,
            urn=T + "prayer:tzidqatekha_keharrei_el",
            kind="new",
            incipit="צִדְקָתְךָ כְּהַרְרֵי אֵל מִשְׁפָּטֶיךָ תְּהוֹם רַבָּה",
            as_of="0" * 16,
            evidence=[],
        )
        outcome = decide_work(
            "w",
            [("L", blocks)],
            IncipitIndex(),
            {("w", "L", block.first_index): stale},
            {T + "prayer:tzidqatekha_keharrei_el"},
            spellings=NO_SPELLINGS,
            equivalents=table,
            registered=set(),
        )
        self.assertEqual(
            [r.urn.rsplit(":", 1)[-1] for r in outcome.decided],
            ["tzidqatekha_keharrei_el", "kaddish/shalem"],
        )
        self.assertEqual(outcome.decided[0].kind, "new")
        self.assertIn(
            "the words changed; the URN of the earlier decision is kept",
            outcome.decided[0].evidence,
        )

    def test_a_text_chosen_by_its_last_words_keeps_a_shortened_line_its_first_printing_has(
        self,
    ):
        from opensiddur.importer.sefaria.equivalents import Choice, Equivalents

        table = Equivalents(
            texts=(
                Choice(
                    tuple(words("יִתְגַּדַּל וְיִתְקַדַּשׁ")),
                    T + "prayer:kaddish/shalem",
                    ends=tuple(words("וְעַל כָּל יִשְׂרָאֵל וְאִמְרוּ אָמֵן")),
                ),
            )
        )
        first = [
            "יִתְגַּדַּל וְיִתְקַדַּשׁ שְׁמֵהּ רַבָּא",
            "תִּתְקַבַּל צְלוֹתְהוֹן וּבָעוּתְהוֹן",
            "יְהֵא שְׁלָמָא רַבָּא עָלֵינוּ וְעַל כָּל יִשְׂרָאֵל וְאִמְרוּ אָמֵן",
            "עוֹשֶׂה שָׁלוֹם בִּמְרוֹמָיו הוּא יַעֲשֶׂה שָׁלוֹם עָלֵינוּ וְעַל כָּל יִשְׂרָאֵל וְאִמְרוּ אָמֵן",
        ]
        # Its last line shortened: the first printing's own, which runs on past יְהֵא שְׁלָמָא.
        later = [*first[:3], "עוֹשֶׂה שָׁלוֹם בִּמְרוֹמָיו"]
        outcome = decide_work(
            "w",
            [("First", items(*first)), ("Later", items(*later))],
            IncipitIndex(),
            {},
            set(),
            spellings=NO_SPELLINGS,
            equivalents=table,
            registered=set(),
        )
        (kaddish,) = [r for r in outcome.decided if r.leaf == "Later"]
        self.assertEqual(
            (kaddish.urn, kaddish.kind), (T + "prayer:kaddish/shalem", "variant")
        )


class TestParagraphLabels(unittest.TestCase):
    def test_a_label_set_apart_from_its_paragraph_introduces_nothing(self):
        from opensiddur.importer.sefaria.align import Pair
        from opensiddur.importer.sefaria.markup import parse_segment
        from opensiddur.importer.sefaria.match import introduced_phrases

        words_ = Pair(1, 1, parse_segment("אֱלֹהֵֽינוּ"), parse_segment("Our God"))
        label = Pair(2, 2, parse_segment("<small>בשבועות:</small>"), ())
        rest = Pair(2, 2, parse_segment("חַג הַשָּׁבֻעוֹת"), ())
        self.assertEqual(
            introduced_phrases(TextBlock(None, [words_, label, rest])), frozenset({1})
        )
        set_apart = Pair(2, 2, label.he, (), paragraph_label=True)
        self.assertEqual(
            introduced_phrases(TextBlock(None, [words_, set_apart, rest])), frozenset()
        )


if __name__ == "__main__":
    unittest.main()


class TestRepeatCoverage(unittest.TestCase):
    """A repeat stands for every word of its block, or the rest is decided as its own text."""

    def test_repeat_covers(self):
        from opensiddur.importer.sefaria.match import repeat_covers

        (first,) = [i for i in items(*MODEH) if isinstance(i, TextBlock)]
        (same,) = [i for i in items(*MODEH) if isinstance(i, TextBlock)]
        (longer,) = [i for i in items(*MODEH, *UNKNOWN[1:]) if isinstance(i, TextBlock)]
        (shorter,) = [i for i in items(*MODEH[:2]) if isinstance(i, TextBlock)]
        (regrouped,) = [i for i in items(" ".join(MODEH)) if isinstance(i, TextBlock)]
        self.assertTrue(repeat_covers(same, first))
        self.assertTrue(repeat_covers(regrouped, first))
        self.assertTrue(
            repeat_covers(shorter, first)
        )  # (the transclusion holds more, loses nothing)
        self.assertFalse(repeat_covers(longer, first))

    def test_a_stale_repeat_record_over_a_longer_block_lapses_and_the_rest_is_decided(
        self,
    ):
        # An earlier run (older code) recorded the whole of B's block as a repeat of A's text,
        # though it runs on into another text. The record is current by its hash, but does not
        # cover its block: it lapses, and the block is cut where the first printing ends.
        later = items(*MODEH, *UNKNOWN[1:])
        first = decide([("A", items(*MODEH)), ("B", later)])
        (stale,) = [
            r for r in first.records.values() if r.leaf == "B" and r.kind == "repeat"
        ]
        (rest,) = [
            r for r in first.records.values() if r.leaf == "B" and r.kind == "new"
        ]
        whole = TextBlock(
            None,
            [
                p
                for i in items(*MODEH, *UNKNOWN[1:])
                if isinstance(i, TextBlock)
                for p in i.pairs
            ],
        )
        from opensiddur.importer.sefaria.match import block_hash

        records = {k: r for k, r in first.records.items() if r.key != rest.key}
        records[stale.key] = TextRecord(
            stale.work,
            stale.leaf,
            stale.block,
            stale.urn,
            "repeat",
            stale.incipit,
            block_hash(whole),
            stale.evidence,
        )
        again_items = items(*MODEH, *UNKNOWN[1:])
        again = decide([("A", items(*MODEH)), ("B", again_items)], records=records)
        kinds = [
            (r.leaf, r.kind, r.block)
            for r in sorted(again.records.values(), key=lambda r: (r.leaf, r.block))
        ]
        self.assertEqual(kinds, [("A", "new", 1), ("B", "repeat", 1), ("B", "new", 5)])
        self.assertEqual([r.key for r in again.lapsed], [stale.key])
        self.assertEqual(len([i for i in again_items if isinstance(i, TextBlock)]), 2)

    def test_a_repeat_kept_before_its_first_printing_is_cut_is_decided_again(self):
        # A and B print the text and more, alike; C prints the text alone and cuts A. B, kept as
        # a repeat of the whole of A before the cut, no longer covers its block: it is decided
        # again, a repeat and a text of its own.
        first = decide(
            [("A", items(*MODEH, *UNKNOWN[1:])), ("B", items(*MODEH, *UNKNOWN[1:]))]
        )
        self.assertEqual(
            sorted(r.kind for r in first.records.values()), ["new", "repeat"]
        )
        b_items = items(*MODEH, *UNKNOWN[1:])
        again = decide(
            [("A", items(*MODEH, *UNKNOWN[1:])), ("B", b_items), ("C", items(*MODEH))],
            records=dict(first.records),
        )
        by_leaf = {}
        for r in again.records.values():
            by_leaf.setdefault(r.leaf, []).append((r.block, r.kind))
        self.assertEqual(sorted(by_leaf["A"]), [(1, "new"), (5, "new")])
        self.assertEqual(sorted(by_leaf["B"]), [(1, "repeat"), (5, "repeat")])
        self.assertEqual(by_leaf["C"], [(1, "repeat")])
        self.assertEqual(len([i for i in b_items if isinstance(i, TextBlock)]), 2)
        self.assertEqual(sorted((r.leaf, r.block) for r in again.lapsed), [("B", 1)])

    def test_a_variant_record_that_numbers_fewer_phrases_than_its_block_lapses(self):
        later = items(*MODEH[:2], "מִלָּה אַחֶרֶת לְגַמְרֵי כָּאן", *MODEH[2:])
        first = decide([("A", items(*MODEH)), ("B", later)])
        (variant,) = [r for r in first.records.values() if r.kind == "variant"]
        records = dict(first.records)
        records[variant.key] = TextRecord(
            variant.work,
            variant.leaf,
            variant.block,
            variant.urn,
            "variant",
            variant.incipit,
            variant.as_of,
            variant.evidence,
            variant.phrases[:-1],
            variant.variant,
        )
        again = decide(
            [
                ("A", items(*MODEH)),
                ("B", items(*MODEH[:2], "מִלָּה אַחֶרֶת לְגַמְרֵי כָּאן", *MODEH[2:])),
            ],
            records=records,
        )
        (decided,) = [r for r in again.decided if r.leaf == "B"]
        self.assertEqual(decided.kind, "variant")
        self.assertEqual(len(decided.phrases), 5)
