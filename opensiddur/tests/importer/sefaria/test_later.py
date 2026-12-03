"""What a later printing prints in English that its first printing does not (``later.py``), and
how the first printing's file keeps it (``tei_builder.text_body``). Everything here is made up."""

import re
import unittest

from lxml import etree

from opensiddur.importer.sefaria.align import Pair
from opensiddur.importer.sefaria.blocks import TextBlock
from opensiddur.importer.sefaria.conditions import Conditions, RubricCondition
from opensiddur.importer.sefaria.later import (
    LaterEnglish,
    Printing,
    english_words,
    later_english,
    pair_phrases,
    rubric_key,
)
from opensiddur.importer.sefaria.markup import parse_segment, plain_text
from opensiddur.importer.sefaria.tei_builder import (
    Notes,
    document,
    document_header,
    text_body,
)

from .support import WORK

T = "urn:x-opensiddur:text:"
C = "urn:x-opensiddur:condition:"
NS = {"tei": "http://www.tei-c.org/ns/1.0", "j": "http://jewishliturgy.org/ns/jlptei/2"}
URN = T + "prayer:test_text"

FIRST = [
    ("<b>בָּרוּךְ</b> אַתָּה יְהֹוָה", "Blessed are You, Adonoy"),
    ("אֱלֹהֵינוּ מֶלֶךְ הָעוֹלָם", "our God, King of the universe"),
    ("אֲשֶׁר קִדְּשָׁנוּ בְּמִצְוֹתָיו", "who sanctified us with His commandments"),
]


def pairs(segments, start=1):
    out = []
    he_index = en_index = start
    for he, en in segments:
        he_nodes, en_nodes = parse_segment(he), parse_segment(en)
        out.append(
            Pair(
                he_index if he_nodes else None,
                en_index if en_nodes else None,
                he_nodes,
                en_nodes,
            )
        )
        he_index += bool(he_nodes)
        en_index += bool(en_nodes)
    return out


def block(segments):
    return TextBlock(None, pairs(segments))


def parse(body: str, notes: Notes | None = None, lang: str = "en") -> etree._Element:
    return etree.fromstring(
        document(document_header(WORK, lang, "t"), body, lang, notes).encode("utf-8")
    )


class TestPairPhrases(unittest.TestCase):
    def test_a_variants_shared_phrases_are_its_numbers_in_the_base(self):
        later = block([FIRST[0], ("מִלִּים אֲחֵרוֹת", "other words"), FIRST[2]])
        self.assertEqual(
            pair_phrases(Printing("p", later, [1, 4, 3]), block(FIRST), [1, 2, 3]),
            [(1,), (), (3,)],
        )

    def test_a_repeat_is_paired_phrase_by_phrase(self):
        later = block(FIRST[:2])
        self.assertEqual(
            pair_phrases(Printing("p", later), block(FIRST), [7, 8, 9]), [(7,), (8,)]
        )

    def test_a_repeat_lined_otherwise_spans_the_phrases_it_lines_as_one(self):
        later = block(
            [
                (
                    "<b>בָּרוּךְ</b> אַתָּה יְהֹוָה אֱלֹהֵינוּ מֶלֶךְ הָעוֹלָם",
                    "Blessed are You, Adonoy our God, King of the universe",
                ),
                FIRST[2],
            ]
        )
        self.assertEqual(
            pair_phrases(Printing("p", later), block(FIRST), [1, 2, 3]), [(1, 2), (3,)]
        )
        # a phrase ending inside one of the first printing's overlaps both; one dividing a phrase
        # of the first printing's shares it with its neighbour
        odd = block(
            [("<b>בָּרוּךְ</b> אַתָּה יְהֹוָה אֱלֹהֵינוּ", "x"), ("מֶלֶךְ", "y"), ("הָעוֹלָם", "z")]
        )
        self.assertEqual(
            pair_phrases(Printing("p", odd), block(FIRST), [1, 2, 3]),
            [(1, 2), (2,), (2,)],
        )
        # words that are not the first printing's from its start: not paired
        other = block([("<b>בָּרוּךְ</b> אַתָּה אֲדֹנָי", "x")])
        self.assertIsNone(pair_phrases(Printing("p", other), block(FIRST), [1, 2, 3]))


class TestLaterEnglish(unittest.TestCase):
    def test_the_same_english_is_nothing(self):
        found = later_english(
            block(FIRST), [1, 2, 3], [Printing("again", block(FIRST))]
        )
        self.assertFalse(found)
        self.assertEqual(found.printings, [])

    def test_a_phrase_worded_otherwise_is_a_wording_of_its_printings(self):
        other = [
            FIRST[0],
            ("אֱלֹהֵינוּ מֶלֶךְ הָעוֹלָם", "our God, Sovereign of the universe"),
            FIRST[2],
        ]
        found = later_english(
            block(FIRST),
            [1, 2, 3],
            [
                Printing("second", block(other)),
                Printing("third", block(other)),
                Printing("fourth", block(FIRST)),
            ],
        )
        self.assertEqual(list(found.wordings), [2])
        (wording,) = found.wordings[2]
        self.assertEqual(wording.printings, ("second", "third"))
        self.assertEqual(wording.numbers, (2,))
        self.assertEqual(
            found.printings, ["second", "third"]
        )  # the fourth prints nothing of its own
        self.assertEqual(found.differing(2), ["second", "third"])

    def test_a_phrase_the_later_printing_leaves_untranslated_is_nothing(self):
        other = [FIRST[0], ("אֱלֹהֵינוּ מֶלֶךְ הָעוֹלָם", ""), FIRST[2]]
        self.assertFalse(
            later_english(block(FIRST), [1, 2, 3], [Printing("p", block(other))])
        )

    def test_a_footnote_in_a_phrase_worded_alike_is_kept_at_its_word(self):
        noted = [
            FIRST[0],
            (
                "אֱלֹהֵינוּ מֶלֶךְ הָעוֹלָם",
                'our God, King<sup class="footnote-marker">1</sup><i class="footnote">Of all.</i> of the universe',
            ),
            FIRST[2],
        ]
        found = later_english(block(FIRST), [1, 2, 3], [Printing("p", block(noted))])
        self.assertFalse(found.wordings)
        (note,) = found.footnotes[2]
        self.assertEqual((note.after, note.printings), (3, ("p",)))
        # a footnote the first printing has already is not added again
        again = later_english(block(noted), [1, 2, 3], [Printing("p", block(noted))])
        self.assertFalse(again)

    def test_a_rubric_before_a_shared_phrase_is_kept_there(self):
        ruled = [
            FIRST[0],
            ("", "<small>Said silently:</small>"),
            FIRST[1],
            FIRST[2],
            ("", "<small>(Kaddish.)</small>"),
        ]
        found = later_english(block(FIRST), [1, 2, 3], [Printing("p", block(ruled))])
        self.assertEqual(sorted(found.rubrics, key=str), [2, None])
        self.assertEqual(found.rubrics[2][0].printings, ("p",))
        # one the first printing prints before the same phrase is not added again
        self.assertFalse(
            later_english(block(ruled), [1, 2, 3], [Printing("p", block(ruled))])
        )

    def test_a_rubric_the_first_printing_words_otherwise_is_a_wording_of_it(self):
        two = [
            FIRST[0],
            (
                "<small>יש להפסיק</small>",
                "<small>The following two lines are said silently:</small>",
            ),
            FIRST[1],
            FIRST[2],
        ]
        three = [
            FIRST[0],
            (
                "<small>יש להפסיק</small>",
                "<small>The following three lines are said silently:</small>",
            ),
            FIRST[1],
            FIRST[2],
        ]
        found = later_english(
            block(two),
            [1, 2, 3],
            [Printing("p", block(three)), Printing("q", block(three))],
        )
        # not added beside the first printing's rubric: a wording of it, keyed by its words
        self.assertEqual(found.rubrics, {})
        (wording,) = found.rewordings_of(2, pairs(two)[1])
        self.assertEqual(wording.printings, ("p", "q"))
        self.assertEqual(wording.rewords, pairs(two)[1])
        self.assertEqual(
            plain_text(wording.pair.en), "The following three lines are said silently:"
        )
        # the Hebrew is the first printing's: the Hebrew document does not print it again
        self.assertTrue(wording.same_hebrew)
        self.assertEqual(found.printings, ["p", "q"])
        # a rubric the first printing prints no rubric for is still added
        added = [FIRST[0], FIRST[1], ("", "<small>Then say:</small>"), FIRST[2]]
        found = later_english(block(two), [1, 2, 3], [Printing("p", block(added))])
        self.assertEqual(list(found.rubrics), [3])
        self.assertEqual(found.rewordings, {})

    def test_a_rubric_before_a_phrase_the_variant_omits_is_reworded_where_the_first_printings_is(
        self,
    ):
        # the first printing's rubric comes before its second phrase; the variant omits that
        # phrase, so its rubric comes before the third -- a wording of the first printing's,
        # anchored where the first printing's is, not a rubric added before the third
        long = (
            "",
            "<small>If you forgot to say this, and became aware before the blessing, say it then.</small>",
        )
        short = ("", "<small>If you forgot to say this, see page 000.</small>")
        first = [FIRST[0], long, FIRST[1], FIRST[2]]
        variant = [FIRST[0], short, FIRST[2]]
        found = later_english(
            block(first), [1, 2, 3], [Printing("p", block(variant), [1, 3])]
        )
        self.assertEqual(found.rubrics, {})
        (wording,) = found.rewordings_of(2, pairs(first)[1])
        self.assertEqual(
            (wording.printings, wording.rewords), (("p",), pairs(first)[1])
        )
        self.assertEqual(
            plain_text(wording.pair.en), "If you forgot to say this, see page 000."
        )
        self.assertFalse(wording.same_hebrew)
        # the same rubric printed again before the third is not added either
        found = later_english(
            block(first),
            [1, 2, 3],
            [Printing("p", block([FIRST[0], long, FIRST[2]]), [1, 3])],
        )
        self.assertFalse(found)
        # a variant omitting the first printing's last phrases: a rubric after its last is
        # compared with the first printing's rubrics before those phrases too
        found = later_english(
            block(first), [1, 2, 3], [Printing("p", block([FIRST[0], short]), [1])]
        )
        self.assertEqual(found.rubrics, {})
        self.assertEqual(list(found.rewordings), [2])

    def test_a_rubric_before_an_omitted_phrase_in_hebrew_too_is_the_hebrew_there(self):
        first = [
            FIRST[0],
            ("<small>אם שכח</small>", "<small>If you forgot, say it then.</small>"),
            FIRST[1],
            FIRST[2],
        ]
        variant = [
            FIRST[0],
            ("<small>אם שכח</small>", "<small>If you forgot, see page 000.</small>"),
            FIRST[2],
        ]
        found = later_english(
            block(first), [1, 2, 3], [Printing("p", block(variant), [1, 3])]
        )
        (wording,) = found.rewordings_of(2, pairs(first)[1])
        self.assertTrue(wording.same_hebrew)

    def test_a_rubric_the_printing_omits_between_shared_phrases_is_not_printed_there(
        self,
    ):
        rubric = ("<small>הקהל</small>", "<small>The congregation says:</small>")
        first = [FIRST[0], rubric, FIRST[1], FIRST[2]]
        found = later_english(
            block(first),
            [1, 2, 3],
            [Printing("p", block(FIRST)), Printing("q", block(FIRST))],
        )
        self.assertTrue(found)
        self.assertEqual(found.unprinted_at(2, pairs(first)[1]), ["p", "q"])
        self.assertEqual(found.printings, ["p", "q"])
        self.assertEqual((found.rubrics, found.rewordings), ({}, {}))
        # a printing with a rubric of its own there prints one: not unprinted (a wording)
        other = [
            FIRST[0],
            ("", "<small>The congregation responds:</small>"),
            FIRST[1],
            FIRST[2],
        ]
        found = later_english(block(first), [1, 2, 3], [Printing("p", block(other))])
        self.assertEqual(found.unprinted, {})
        self.assertEqual(list(found.rewordings), [2])
        # a variant with words of its own between the two phrases does not show the rubric absent
        own = [FIRST[0], ("מִלִּים אֲחֵרוֹת", "other words"), FIRST[1], FIRST[2]]
        self.assertFalse(
            later_english(
                block(first), [1, 2, 3], [Printing("p", block(own), [1, 4, 2, 3])]
            )
        )
        # nor a repeat lining the two phrases as one paragraph
        lined = [
            (
                "<b>בָּרוּךְ</b> אַתָּה יְהֹוָה אֱלֹהֵינוּ מֶלֶךְ הָעוֹלָם",
                "Blessed are You, Adonoy our God, King of the universe",
            ),
            FIRST[2],
        ]
        self.assertEqual(
            later_english(
                block(first), [1, 2, 3], [Printing("p", block(lined))]
            ).unprinted,
            {},
        )
        # nor is a rubric before the printing's first phrase, or a condition rubric, unprinted
        table = Conditions(
            rubrics=(
                RubricCondition(
                    re.compile("^On Sunday:"), {"day-of-week": {"hebrew-day": 1}}
                ),
            )
        )
        leading = [
            ("", "<small>Stand.</small>"),
            FIRST[0],
            ("", "<small>On Sunday:</small>"),
            FIRST[1],
            FIRST[2],
        ]
        self.assertFalse(
            later_english(
                block(leading), [1, 2, 3], [Printing("p", block(FIRST))], table
            )
        )

    def test_a_rubric_before_a_phrase_a_variant_leaves_out_at_its_end_is_not_printed_there(
        self,
    ):
        # The first printing: 1, 2, a rubric, 3. The variant prints 1 and 2 and ends: the rubric,
        # written outside phrase 3's conditional, would stand after 2 with nothing to lead into.
        rubric = ("<small>הקהל</small>", "<small>The congregation says:</small>")
        first = [FIRST[0], FIRST[1], rubric, FIRST[2]]
        found = later_english(
            block(first), [1, 2, 3], [Printing("p", block(FIRST[:2]), [1, 2])]
        )
        self.assertEqual(found.unprinted_at(3, pairs(first)[2]), ["p"])
        self.assertEqual(found.printings, ["p"])
        self.assertEqual((found.rubrics, found.rewordings), ({}, {}))
        # so too when the variant ends with words of its own instead
        own = [FIRST[0], FIRST[1], ("מִלִּים אֲחֵרוֹת", "other words")]
        found = later_english(
            block(first), [1, 2, 3], [Printing("p", block(own), [1, 2, 4])]
        )
        self.assertEqual(found.unprinted_at(3, pairs(first)[2]), ["p"])
        # and when a rubric of its own leads into those words (which its passage keeps)
        led = [
            FIRST[0],
            FIRST[1],
            ("", "<small>The congregation says:</small>"),
            ("מִלִּים אֲחֵרוֹת", "other words"),
        ]
        found = later_english(
            block(first), [1, 2, 3], [Printing("p", block(led), [1, 2, 4])]
        )
        self.assertEqual(found.unprinted_at(3, pairs(first)[2]), ["p"])
        # a repeat shorter than the first printing transcludes the whole file: nothing is absent
        self.assertFalse(
            later_english(block(first), [1, 2, 3], [Printing("p", block(FIRST[:2]))])
        )

    def test_a_rubric_before_a_phrase_a_variant_leaves_out_between_shared_phrases_is_not_printed_there(
        self,
    ):
        # The first printing: 1, a rubric, 2, 3. The variant prints 1 and 3.
        rubric = ("<small>הקהל</small>", "<small>The congregation says:</small>")
        first = [FIRST[0], rubric, FIRST[1], FIRST[2]]
        found = later_english(
            block(first),
            [1, 2, 3],
            [Printing("p", block([FIRST[0], FIRST[2]]), [1, 3])],
        )
        self.assertEqual(found.unprinted_at(2, pairs(first)[1]), ["p"])
        self.assertEqual((found.rubrics, found.rewordings), ({}, {}))
        # with words of its own in the gap, likewise
        own = [FIRST[0], ("מִלִּים אֲחֵרוֹת", "other words"), FIRST[2]]
        found = later_english(
            block(first), [1, 2, 3], [Printing("p", block(own), [1, 4, 3])]
        )
        self.assertEqual(found.unprinted_at(2, pairs(first)[1]), ["p"])
        # but a variant that prints the rubric before the next shared phrase prints it, as it is...
        same = [
            FIRST[0],
            ("<small>הקהל</small>", "<small>The Congregation says:</small>"),
            FIRST[2],
        ]
        self.assertFalse(
            later_english(block(first), [1, 2, 3], [Printing("p", block(same), [1, 3])])
        )
        # ...or worded otherwise, which is a wording of it, not its absence
        reworded = [
            FIRST[0],
            ("", "<small>The congregation responds:</small>"),
            FIRST[2],
        ]
        found = later_english(
            block(first), [1, 2, 3], [Printing("p", block(reworded), [1, 3])]
        )
        self.assertEqual(found.unprinted, {})
        self.assertEqual(len(found.rewordings_of(2, pairs(first)[1])), 1)
        # a rubric of the variant's own there that is not a wording of it leaves it unprinted
        other = [FIRST[0], ("", "<small>Stand.</small>"), FIRST[2]]
        found = later_english(
            block(first), [1, 2, 3], [Printing("p", block(other), [1, 3])]
        )
        self.assertEqual(found.unprinted_at(2, pairs(first)[1]), ["p"])
        self.assertEqual(list(found.rubrics), [3])
        # a condition rubric is never unprinted: it gates the first printing's phrases
        table = Conditions(
            rubrics=(
                RubricCondition(
                    re.compile("^On Sunday:"), {"day-of-week": {"hebrew-day": 1}}
                ),
            )
        )
        ruled = [FIRST[0], ("", "<small>On Sunday:</small>"), FIRST[1], FIRST[2]]
        self.assertFalse(
            later_english(
                block(ruled),
                [1, 2, 3],
                [Printing("p", block([FIRST[0], FIRST[2]]), [1, 3])],
                table,
            )
        )

    def test_a_rubric_worded_otherwise_in_hebrew_too_is_a_hebrew_wording(self):
        two = [
            FIRST[0],
            ("<small>שתי שורות בלחש</small>", "<small>Two lines silently:</small>"),
            FIRST[1],
            FIRST[2],
        ]
        three = [
            FIRST[0],
            ("<small>שלוש שורות בלחש</small>", "<small>Three lines silently:</small>"),
            FIRST[1],
            FIRST[2],
        ]
        found = later_english(block(two), [1, 2, 3], [Printing("p", block(three))])
        (wording,) = found.rewordings_of(2, pairs(two)[1])
        self.assertFalse(wording.same_hebrew)

    def test_a_rubric_the_printing_prints_as_it_is_is_not_reworded(self):
        # two rubrics before one phrase: the later printing keeps the first and prints a new one
        # sharing no words with the second; neither of the first printing's is a wording of it
        first = [
            FIRST[0],
            ("", "<small>The Chazzan says the following aloud:</small>"),
            ("", "<small>Stand.</small>"),
            FIRST[1],
            FIRST[2],
        ]
        again = [
            FIRST[0],
            ("", "<small>The Chazzan says the following aloud:</small>"),
            ("", "<small>The congregation rises and says the following:</small>"),
            FIRST[1],
            FIRST[2],
        ]
        found = later_english(block(first), [1, 2, 3], [Printing("p", block(again))])
        self.assertEqual(found.rewordings, {})
        (rubric,) = found.rubrics[2]
        self.assertEqual(
            plain_text(rubric.pair.en), "The congregation rises and says the following:"
        )

    def test_a_rubric_spelt_otherwise_is_the_same_rubric(self):
        # case, punctuation, pointing and the book's spellings (Chazan, Chazzan) are not wordings
        first = [
            FIRST[0],
            ('<small>הש"ץ חוזר</small>', "<small>The chazan repeats:</small>"),
            FIRST[1],
            FIRST[2],
        ]
        again = [
            FIRST[0],
            ('<small>הש"ץ חוזר.</small>', "<small>The Chazzan repeats.</small>"),
            FIRST[1],
            FIRST[2],
        ]
        self.assertFalse(
            later_english(block(first), [1, 2, 3], [Printing("p", block(again))])
        )
        self.assertEqual(
            rubric_key(parse_segment("The Chazzan repeats.")),
            ("the", "chazan", "repeats"),
        )

    def test_an_added_rubric_whose_hebrew_the_first_printing_prints_is_flagged(self):
        # the first printing's rubric has Hebrew only; the later one adds English to the same Hebrew
        first = [FIRST[0], ("<small>יש להפסיק מעט</small>", ""), FIRST[1], FIRST[2]]
        again = [
            FIRST[0],
            ("<small>יש להפסיק מעט</small>", "<small>Pause a little.</small>"),
            FIRST[1],
            FIRST[2],
        ]
        found = later_english(block(first), [1, 2, 3], [Printing("p", block(again))])
        (rubric,) = found.rubrics[2]
        self.assertTrue(rubric.same_hebrew)

    def test_a_condition_rubric_is_not_kept(self):
        table = Conditions(
            rubrics=(
                RubricCondition(
                    re.compile("^On Sunday:"), {"day-of-week": {"hebrew-day": 1}}
                ),
            )
        )
        ruled = [FIRST[0], ("", "<small>On Sunday:</small>"), FIRST[1], FIRST[2]]
        self.assertFalse(
            later_english(block(FIRST), [1, 2, 3], [Printing("p", block(ruled))], table)
        )

    def test_a_rubric_leading_into_a_variants_own_words_is_the_passages(self):
        own = [
            FIRST[0],
            ("", "<small>Add:</small>"),
            ("מִלִּים אֲחֵרוֹת", "other words"),
            FIRST[1],
            FIRST[2],
        ]
        found = later_english(
            block(FIRST), [1, 2, 3], [Printing("p", block(own), [1, 4, 2, 3])]
        )
        self.assertFalse(found)

    def test_a_repeat_lined_otherwise_absorbs_the_runs_other_phrases(self):
        later = block(
            [
                (
                    "<b>בָּרוּךְ</b> אַתָּה יְהֹוָה אֱלֹהֵינוּ מֶלֶךְ הָעוֹלָם",
                    "Blessed are You Adonoy, our God, Ruler of the universe",
                ),
                FIRST[2],
            ]
        )
        found = later_english(block(FIRST), [1, 2, 3], [Printing("p", later)])
        (wording,) = found.wordings[1]
        self.assertEqual(wording.numbers, (1, 2))
        self.assertEqual(found.absorbed, {2: ["p"]})
        self.assertEqual(found.differing(2), ["p"])

    def test_a_repeat_dividing_a_phrase_words_the_whole_phrase(self):
        later = block(
            [
                FIRST[0],
                ("אֱלֹהֵינוּ", "our God,"),
                ("מֶלֶךְ הָעוֹלָם", "Ruler of the universe"),
                FIRST[2],
            ]
        )
        found = later_english(block(FIRST), [1, 2, 3], [Printing("p", later)])
        (wording,) = found.wordings[2]
        self.assertEqual(wording.numbers, (2,))
        self.assertEqual(
            english_words(wording.en), ("our", "god", "ruler", "of", "the", "universe")
        )
        self.assertEqual(found.absorbed, {})

    def test_a_footnote_in_a_repeat_lined_otherwise_is_kept_in_the_phrase_its_word_is_in(
        self,
    ):
        # the Kaddish printed as one paragraph, with a footnote the first printing has no note for
        noted = block(
            [
                (
                    "<b>בָּרוּךְ</b> אַתָּה יְהֹוָה אֱלֹהֵינוּ מֶלֶךְ הָעוֹלָם",
                    'Blessed are You, Adonoy our God, King<sup class="footnote-marker">1</sup><i class="footnote">Of all.</i> of the universe',
                ),
                FIRST[2],
            ]
        )
        found = later_english(block(FIRST), [1, 2, 3], [Printing("p", noted)])
        self.assertEqual(found.wordings, {})
        (note,) = found.footnotes[2]
        self.assertEqual(
            (note.after, note.printings, plain_text(note.note.children)),
            (3, ("p",), "Of all."),
        )

    def test_a_paragraph_running_past_the_text_keeps_a_footnote_in_the_texts_words(
        self,
    ):
        # a larger text lined as one paragraph, opening with the text's words and running on
        paragraph = block(
            [
                (
                    "<b>בָּרוּךְ</b> אַתָּה יְהֹוָה אֱלֹהֵינוּ מֶלֶךְ הָעוֹלָם אֲשֶׁר קִדְּשָׁנוּ בְּמִצְוֹתָיו וְצִוָּנוּ עַל הַכֹּל",
                    'Blessed are You, Adonoy our God, King<sup class="footnote-marker">1</sup><i class="footnote">Of all.</i> '
                    "of the universe who sanctified us with His commandments and commanded us about everything",
                )
            ]
        )
        self.assertEqual(
            pair_phrases(Printing("p", paragraph), block(FIRST), [1, 2, 3]), [(1, 2, 3)]
        )
        found = later_english(block(FIRST), [1, 2, 3], [Printing("p", paragraph)])
        self.assertEqual(found.wordings, {})
        (note,) = found.footnotes[2]
        self.assertEqual((note.after, plain_text(note.note.children)), (3, "Of all."))

    def test_a_footnote_on_the_heading_or_on_a_shared_rubric_is_kept(self):
        head = ("<b>ברכה</b>", "<b>BLESSING</b>")
        rubric = ("", "<small>Say:</small>")
        first = TextBlock(
            pairs([head])[0], pairs([FIRST[0], rubric, FIRST[1], FIRST[2]], start=2)
        )
        later = TextBlock(
            pairs(
                [
                    (
                        "<b>ברכה</b>",
                        '<b>BLESSING</b><sup class="footnote-marker">1</sup><i class="footnote">On the heading.</i>',
                    )
                ]
            )[0],
            pairs(
                [
                    FIRST[0],
                    (
                        "",
                        '<small>Say:</small><sup class="footnote-marker">2</sup><i class="footnote">On the rubric.</i>',
                    ),
                    FIRST[1],
                    FIRST[2],
                ],
                start=2,
            ),
        )
        found = later_english(first, [1, 2, 3], [Printing("p", later)])
        self.assertEqual(
            [
                (n.printings, english_words(n.note.children))
                for n in found.head_footnotes
            ],
            [(("p",), ("on", "the", "heading"))],
        )
        self.assertEqual(
            {
                k: [english_words(n.note.children) for n in v]
                for k, v in found.rubric_footnotes.items()
            },
            {2: [("on", "the", "rubric")]},
        )
        self.assertFalse(found.rubrics)
        self.assertTrue(found)
        notes = Notes("note")
        xml = text_body(URN, first, [1, 2, 3], "en", notes, (), later=found)
        tree = parse(xml, notes)
        self.assertIn('BLESSING<tei:anchor xml:id="note_1"/></tei:head>', xml)
        self.assertIn('Say:</tei:note>\n<tei:anchor xml:id="note_2"/>', xml)
        self.assertEqual(
            [
                n.xpath("j:condition//tei:f/@name", namespaces=NS)
                for n in tree.xpath("//tei:standOff/tei:note", namespaces=NS)
            ],
            [[C + "prayer:test_text/p"]] * 2,
        )
        # the Hebrew carries neither anchor
        self.assertNotIn(
            "tei:anchor",
            text_body(URN, first, [1, 2, 3], "he", Notes("note"), (), later=found),
        )


class TestTextBodyLater(unittest.TestCase):
    def body(
        self,
        later: LaterEnglish,
        lang: str = "en",
        segments=FIRST,
        verses=None,
        lengths=None,
    ):
        notes = Notes("note")
        xml = text_body(
            URN,
            block(segments),
            [1, 2, 3],
            lang,
            notes,
            (),
            verses,
            lengths,
            None,
            later=later,
        )
        return parse(xml, notes, lang), xml

    def test_a_wording_is_each_printings_under_the_phrases_milestone(self):
        other = [
            FIRST[0],
            ("אֱלֹהֵינוּ מֶלֶךְ הָעוֹלָם", "our God, Sovereign of the universe"),
            FIRST[2],
        ]
        later = later_english(
            block(FIRST),
            [1, 2, 3],
            [Printing("second", block(other)), Printing("third", block(other))],
        )
        tree, xml = self.body(later)
        conditionals = tree.xpath("//j:conditional", namespaces=NS)
        self.assertEqual(
            [c.get("{http://www.w3.org/XML/1998/namespace}id") for c in conditionals],
            ["later_1", "later_2"],
        )
        # the first printing's words: neither printing; the other wording: either
        self.assertEqual(
            conditionals[0].xpath(".//tei:f/@name", namespaces=NS),
            [C + "prayer:test_text/second", C + "prayer:test_text/third"],
        )
        self.assertEqual(
            conditionals[0].xpath(".//tei:binary/@value", namespaces=NS),
            ["false", "false"],
        )
        self.assertEqual(len(conditionals[1].xpath("j:any/tei:fs", namespaces=NS)), 2)
        text = re.sub(r"<[^>]*>", "|", xml)
        self.assertIn("|our God, King of the universe|", text)
        self.assertIn("|our God, Sovereign of the universe|", text)
        # one milestone for the phrase, before both
        self.assertEqual(xml.count(f'corresp="{T}metsudah:test_text/2"'), 1)
        self.assertLess(
            xml.index('metsudah:test_text/2"'), xml.index('xml:id="later_1"')
        )
        # the Hebrew document has no such conditional
        he, _ = self.body(later, "he")
        self.assertEqual(he.xpath("//j:conditional", namespaces=NS), [])

    def test_a_single_printing_is_one_feature_structure(self):
        other = [
            FIRST[0],
            ("אֱלֹהֵינוּ מֶלֶךְ הָעוֹלָם", "our God, Sovereign of the universe"),
            FIRST[2],
        ]
        later = later_english(
            block(FIRST), [1, 2, 3], [Printing("second", block(other))]
        )
        tree, _ = self.body(later)
        (alternative,) = tree.xpath("//j:conditional[@xml:id='later_2']", namespaces=NS)
        self.assertEqual([c.tag for c in alternative], [f"{{{NS['tei']}}}fs"])

    def test_a_footnote_after_an_apostrophe_or_hyphen_is_anchored_at_that_word(self):
        # words are counted as the anchor is set, by whitespace: "Adonoy's" is one word, not two
        first = [
            FIRST[0],
            ("אֱלֹהֵינוּ מֶלֶךְ הָעוֹלָם", "Adonoy's well-known Name is great"),
            FIRST[2],
        ]
        noted = [
            FIRST[0],
            (
                "אֱלֹהֵינוּ מֶלֶךְ הָעוֹלָם",
                'Adonoy\'s well-known Name<sup class="footnote-marker">1</sup><i class="footnote">His.</i> is great',
            ),
            FIRST[2],
        ]
        later = later_english(block(first), [1, 2, 3], [Printing("p", block(noted))])
        self.assertEqual(later.footnotes[2][0].after, 3)
        _, xml = self.body(later, segments=first)
        self.assertIn('Name<tei:anchor xml:id="note_1"/> is great', xml)

    def test_a_footnote_is_anchored_at_its_word_and_its_note_conditional(self):
        noted = [
            FIRST[0],
            (
                "אֱלֹהֵינוּ מֶלֶךְ הָעוֹלָם",
                'our God, King<sup class="footnote-marker">1</sup><i class="footnote">Of all.</i> of the universe',
            ),
            FIRST[2],
        ]
        later = later_english(block(FIRST), [1, 2, 3], [Printing("p", block(noted))])
        tree, xml = self.body(later)
        self.assertIn('our God, King<tei:anchor xml:id="note_1"/> of the universe', xml)
        (note,) = tree.xpath("//tei:standOff/tei:note", namespaces=NS)
        self.assertEqual(note[0].tag, f"{{{NS['j']}}}condition")
        self.assertEqual(
            note.xpath("j:condition//tei:f/@name", namespaces=NS),
            [C + "prayer:test_text/p"],
        )
        self.assertEqual(
            note.xpath("j:condition//tei:binary/@value", namespaces=NS), ["true"]
        )
        self.assertEqual(note.findtext("tei:p", namespaces=NS), "Of all.")
        self.assertEqual(
            tree.xpath("//j:conditional", namespaces=NS), []
        )  # the words are the same

    def test_a_rubric_is_in_place_inside_a_conditional_on_its_printing(self):
        ruled = [
            FIRST[0],
            ("", "<small>Said silently:</small>"),
            FIRST[1],
            FIRST[2],
            ("", "<small>(Kaddish.)</small>"),
        ]
        later = later_english(block(FIRST), [1, 2, 3], [Printing("p", block(ruled))])
        tree, xml = self.body(later)
        notes = tree.xpath("//tei:body//tei:note", namespaces=NS)
        self.assertEqual([n.text for n in notes], ["Said silently:", "(Kaddish.)"])
        for note in notes:
            opener = note.getprevious()
            self.assertEqual(opener.tag, f"{{{NS['j']}}}conditional")
            self.assertEqual(
                opener.xpath(".//tei:f/@name", namespaces=NS),
                [C + "prayer:test_text/p"],
            )
            self.assertEqual(note.getnext().tag, f"{{{NS['j']}}}endConditional")
        # before the phrase it comes before, after the one before it
        self.assertLess(xml.index('metsudah:test_text/1"'), xml.index("Said silently"))
        self.assertLess(xml.index("Said silently"), xml.index('metsudah:test_text/2"'))
        self.assertLess(xml.index('metsudah:test_text/3"'), xml.index("(Kaddish.)"))
        # the Hebrew document, which prints no English rubric, closes the phrase as the English does
        he, he_xml = self.body(later, "he")
        self.assertEqual(he.xpath("//j:conditional", namespaces=NS), [])
        self.assertEqual(
            he_xml.count('<tei:milestone unit="phrase"/>'),
            xml.count('<tei:milestone unit="phrase"/>'),
        )

    def test_whitespace_stands_between_the_wordings(self):
        # a transclusion that declares no printing compiles every wording: their words must not
        # run together
        other = [
            FIRST[0],
            ("אֱלֹהֵינוּ מֶלֶךְ הָעוֹלָם", "our God, Sovereign of the universe"),
            FIRST[2],
        ]
        later = later_english(
            block(FIRST), [1, 2, 3], [Printing("second", block(other))]
        )
        _, xml = self.body(later)
        text = re.sub(r"<[^>]*>", "", xml)
        self.assertNotIn("universeour", text)
        self.assertRegex(
            text, r"King of the universe\s+our God, Sovereign of the universe"
        )

    def test_a_reworded_rubric_is_each_printings_wording_in_place(self):
        two = [
            FIRST[0],
            (
                "<small>יש להפסיק</small>",
                "<small>The following two lines are said silently:</small>",
            ),
            FIRST[1],
            FIRST[2],
        ]
        three = [
            FIRST[0],
            (
                "<small>יש להפסיק</small>",
                "<small>The following three lines are said silently:</small>",
            ),
            FIRST[1],
            FIRST[2],
        ]
        later = later_english(block(two), [1, 2, 3], [Printing("p", block(three))])
        tree, xml = self.body(later, segments=two)
        notes = tree.xpath("//tei:body//tei:note", namespaces=NS)
        self.assertEqual(
            [n.xpath("string()") for n in notes],
            [
                "The following two lines are said silently:",
                "The following three lines are said silently:",
            ],
        )
        first, second = notes
        # the first printing's under not p, the later printing's under p, whitespace between
        self.assertEqual(
            first.getprevious().xpath(".//tei:binary/@value", namespaces=NS), ["false"]
        )
        self.assertEqual(
            first.getprevious().xpath(".//tei:f/@name", namespaces=NS),
            [C + "prayer:test_text/p"],
        )
        self.assertEqual(
            second.getprevious().xpath(".//tei:binary/@value", namespaces=NS), ["true"]
        )
        self.assertEqual(first.getnext().tag, f"{{{NS['j']}}}endConditional")
        self.assertRegex(first.getnext().tail or "", r"\s")
        # both before the phrase they come before
        self.assertLess(xml.index("three lines"), xml.index('metsudah:test_text/2"'))
        # the Hebrew is the first printing's: the Hebrew document prints it once, unconditionally
        he, he_xml = self.body(later, "he", segments=two)
        self.assertEqual(
            [
                n.xpath("string()")
                for n in he.xpath("//tei:body//tei:note", namespaces=NS)
            ],
            ["יש להפסיק"],
        )
        self.assertEqual(he.xpath("//j:conditional", namespaces=NS), [])
        self.assertEqual(
            he_xml.count('<tei:milestone unit="phrase"/>'),
            xml.count('<tei:milestone unit="phrase"/>'),
        )

    def test_a_rubric_a_printing_omits_is_under_the_negation_of_that_printing(self):
        first = [
            FIRST[0],
            ("<small>הקהל</small>", "<small>The congregation says:</small>"),
            FIRST[1],
            FIRST[2],
        ]
        later = later_english(block(first), [1, 2, 3], [Printing("p", block(FIRST))])
        for lang, words in (("en", "The congregation says:"), ("he", "הקהל")):
            tree, xml = self.body(later, lang, segments=first)
            (note,) = tree.xpath("//tei:body//tei:note", namespaces=NS)
            self.assertEqual(note.xpath("string()"), words)
            opener = note.getprevious()
            self.assertEqual(opener.tag, f"{{{NS['j']}}}conditional")
            self.assertEqual(
                opener.xpath(".//tei:f/@name", namespaces=NS),
                [C + "prayer:test_text/p"],
            )
            self.assertEqual(
                opener.xpath(".//tei:binary/@value", namespaces=NS), ["false"]
            )
            self.assertEqual(note.getnext().tag, f"{{{NS['j']}}}endConditional")
            self.assertLess(xml.index('metsudah:test_text/1"'), xml.index(words))
            self.assertLess(xml.index(words), xml.index('metsudah:test_text/2"'))
        # with a wording of another printing's: one negation of both, then the wording
        other = [
            FIRST[0],
            ("<small>הקהל</small>", "<small>The congregation responds:</small>"),
            FIRST[1],
            FIRST[2],
        ]
        later = later_english(
            block(first),
            [1, 2, 3],
            [Printing("p", block(FIRST)), Printing("q", block(other))],
        )
        tree, _ = self.body(later, segments=first)
        notes = tree.xpath("//tei:body//tei:note", namespaces=NS)
        self.assertEqual(
            [n.xpath("string()") for n in notes],
            ["The congregation says:", "The congregation responds:"],
        )
        self.assertEqual(
            notes[0].getprevious().xpath(".//tei:f/@name", namespaces=NS),
            [C + "prayer:test_text/p", C + "prayer:test_text/q"],
        )
        self.assertEqual(
            notes[0].getprevious().xpath(".//tei:binary/@value", namespaces=NS),
            ["false", "false"],
        )
        self.assertEqual(
            notes[1].getprevious().xpath(".//tei:f/@name", namespaces=NS),
            [C + "prayer:test_text/q"],
        )

    def test_a_rubric_reworded_in_hebrew_too_is_conditional_in_hebrew(self):
        two = [
            FIRST[0],
            ("<small>שתי שורות בלחש</small>", "<small>Two lines silently:</small>"),
            FIRST[1],
            FIRST[2],
        ]
        three = [
            FIRST[0],
            ("<small>שלוש שורות בלחש</small>", "<small>Three lines silently:</small>"),
            FIRST[1],
            FIRST[2],
        ]
        later = later_english(block(two), [1, 2, 3], [Printing("p", block(three))])
        he, _ = self.body(later, "he", segments=two)
        notes = he.xpath("//tei:body//tei:note", namespaces=NS)
        self.assertEqual(
            [n.xpath("string()") for n in notes], ["שתי שורות בלחש", "שלוש שורות בלחש"]
        )
        self.assertEqual(
            [
                n.getprevious().xpath(".//tei:binary/@value", namespaces=NS)
                for n in notes
            ],
            [["false"], ["true"]],
        )

    def test_an_added_rubric_is_not_printed_again_in_hebrew(self):
        first = [FIRST[0], ("<small>יש להפסיק מעט</small>", ""), FIRST[1], FIRST[2]]
        again = [
            FIRST[0],
            ("<small>יש להפסיק מעט</small>", "<small>Pause a little.</small>"),
            FIRST[1],
            FIRST[2],
        ]
        later = later_english(block(first), [1, 2, 3], [Printing("p", block(again))])
        he, _ = self.body(later, "he", segments=first)
        self.assertEqual(
            [
                n.xpath("string()")
                for n in he.xpath("//tei:body//tei:note", namespaces=NS)
            ],
            ["יש להפסיק מעט"],
        )
        en, _ = self.body(later, "en", segments=first)
        self.assertEqual(
            [
                n.xpath("string()")
                for n in en.xpath("//tei:body//tei:note", namespaces=NS)
            ],
            ["Pause a little."],
        )

    def test_a_later_rubric_keeps_a_verse_open_as_the_books_own_rubric_does(self):
        # the verses and the book's directions are hierarchies of their own: a rubric of either
        # printing inside a verse's scope leaves the verse to end by its length
        verse = T + "bible:psalms/1/1"
        ruled = [FIRST[0], ("", "<small>Said silently:</small>"), FIRST[1], FIRST[2]]
        later = later_english(block(FIRST), [1, 2, 3], [Printing("p", block(ruled))])
        _, xml = self.body(later, verses={(0, 0): verse}, lengths={verse: 9})
        _, own = self.body(
            LaterEnglish(), segments=ruled, verses={(0, 0): verse}, lengths={verse: 9}
        )
        for text in (xml, own):
            self.assertEqual(text.count('<tei:milestone unit="verse"/>'), 1)
            self.assertLess(
                text.index("Said silently"), text.index('<tei:milestone unit="verse"/>')
            )
            self.assertLess(
                text.index('metsudah:test_text/3"'),
                text.index('<tei:milestone unit="verse"/>'),
            )

    def test_an_absorbed_phrase_is_conditional_on_the_printing_being_false(self):
        later_block = block(
            [
                (
                    "<b>בָּרוּךְ</b> אַתָּה יְהֹוָה אֱלֹהֵינוּ מֶלֶךְ הָעוֹלָם",
                    "Blessed are You Adonoy, our God, Ruler of the universe",
                ),
                FIRST[2],
            ]
        )
        later = later_english(block(FIRST), [1, 2, 3], [Printing("p", later_block)])
        tree, xml = self.body(later)
        # the run's English stands in the first phrase's scope; the second's is conditional on not p
        self.assertLess(
            xml.index('metsudah:test_text/1"'), xml.index("Ruler of the universe")
        )
        self.assertLess(
            xml.index("Ruler of the universe"), xml.index('metsudah:test_text/2"')
        )
        second = tree.xpath("//j:conditional[@xml:id='later_3']", namespaces=NS)[0]
        self.assertEqual(second.xpath(".//tei:binary/@value", namespaces=NS), ["false"])
        self.assertIn('xml:id="later_3"', xml[xml.index('metsudah:test_text/2"') :])

    def test_a_verse_milestone_inside_a_phrase_is_set_once_between_the_wordings_pieces(
        self,
    ):
        segments = [
            FIRST[0],
            (
                "אֱלֹהֵינוּ מֶלֶךְ הָעוֹלָם: אֲשֶׁר קִדְּשָׁנוּ",
                "our God, King of the universe. Who sanctified us",
            ),
            FIRST[2],
        ]
        other = [
            FIRST[0],
            (
                "אֱלֹהֵינוּ מֶלֶךְ הָעוֹלָם: אֲשֶׁר קִדְּשָׁנוּ",
                "our God, Sovereign of the universe. He sanctified us",
            ),
            FIRST[2],
        ]
        later = later_english(block(segments), [1, 2, 3], [Printing("p", block(other))])
        verse = T + "bible:x/1/2"
        tree, xml = self.body(later, segments=segments, verses={(1, 1): verse})
        self.assertEqual(xml.count(f'corresp="{verse}"'), 1)
        text = re.sub(r'<tei:milestone unit="verse" corresp="[^"]*"/>', "[", xml)
        text = re.sub(
            r"<j:endConditional[^>]*/>",
            "}",
            re.sub(r"<j:conditional.*?</j:conditional>", "{", text),
        )
        text = re.sub(r"\s+", "", re.sub(r"<[^>]*>", "", text))
        self.assertIn(
            "{ourGod,Kingoftheuniverse.}{ourGod,Sovereignoftheuniverse.}[{Whosanctifiedus}{Hesanctifiedus}",
            text,
        )


if __name__ == "__main__":
    unittest.main()


class TestConditionRubricsAtLaterPrintings(unittest.TestCase):
    """A later printing's condition rubric before a shared phrase the first printing gates for
    the same condition: the same label worded otherwise is not kept; one that says something
    else is the printing's label of that conditional."""

    GATED = [FIRST[0], ("", "<small>On Rosh Chodesh add:</small>"), FIRST[1], FIRST[2]]

    def table(self):
        rosh_chodesh = {"holiday": {"rosh-hodesh": True}}
        return Conditions(
            rubrics=(
                RubricCondition(
                    re.compile("^(On Rosh Chodesh add|Add on the new moon):"),
                    rosh_chodesh,
                ),
                RubricCondition(
                    re.compile("^On the new month, at Musaf, say:"), rosh_chodesh
                ),
                RubricCondition(
                    re.compile("^On Sunday:"), {"day-of-week": {"hebrew-day": 1}}
                ),
            )
        )

    def test_the_same_label_worded_otherwise_is_nothing(self):
        later = [
            FIRST[0],
            ("", "<small>Add on the new moon:</small>"),
            FIRST[1],
            FIRST[2],
        ]
        found = later_english(
            block(self.GATED),
            [1, 2, 3],
            [Printing("again", block(later))],
            self.table(),
        )
        self.assertFalse(found)

    def test_a_label_saying_something_else_is_a_wording_of_the_conditional(self):
        later = [
            FIRST[0],
            ("", "<small>On the new month, at Musaf, say:</small>"),
            FIRST[1],
            FIRST[2],
        ]
        found = later_english(
            block(self.GATED),
            [1, 2, 3],
            [Printing("musaf", block(later))],
            self.table(),
        )
        self.assertTrue(found)
        first_pair = block(self.GATED).pairs[1]
        (wording,) = found.rewordings_of(2, first_pair)
        self.assertEqual(
            (wording.printings, plain_text(wording.pair.en)),
            (("musaf",), "On the new month, at Musaf, say:"),
        )
        self.assertEqual(plain_text(wording.rewords.en), "On Rosh Chodesh add:")
        self.assertEqual(found.printings, ["musaf"])

    def test_a_later_printings_navigation_rubric_gates_the_shared_phrases_after_it(
        self,
    ):
        from opensiddur.importer.sefaria.later import LaterGate

        # Nachem inside Boneh Yerushalayim at Minchah: the variant's own seal, then "Continue:
        # 'The sprout of David'", then the first printing's seal, which Tisha b'Av skips.
        skip = {"none": [{"holiday": {"tisha-bav": True}}]}
        table = Conditions(
            rubrics=(
                RubricCondition(
                    re.compile("^Continue: .The sprout of David"), skip, navigation=True
                ),
                RubricCondition(
                    re.compile("^On Sunday:"), {"day-of-week": {"hebrew-day": 1}}
                ),
            )
        )
        later = [
            FIRST[0],
            ("נַחֵם יְהֹוָה אֱלֹהֵינוּ", "Console, Adonoy our God"),
            ("", "<small>Continue: “The sprout of David</small>"),
            FIRST[1],
            FIRST[2],
        ]
        found = later_english(
            block(FIRST),
            [1, 2, 3],
            [Printing("minchah", block(later), numbers=[1, 4, 2, 3])],
            table,
        )
        self.assertEqual(list(found.gates), [2])
        (gate,) = found.gates[2]
        self.assertIsInstance(gate, LaterGate)
        self.assertEqual((gate.printings, gate.when), (("minchah",), skip))
        self.assertEqual(found.rubrics, {})  # not a rubric of its own
        self.assertEqual(found.printings, ["minchah"])
        # a condition rubric that is not navigation is not a gate (and the first printing does
        # not gate the phrase: the coverage check reports it)
        other = [FIRST[0], ("", "<small>On Sunday:</small>"), FIRST[1], FIRST[2]]
        self.assertEqual(
            later_english(
                block(FIRST), [1, 2, 3], [Printing("p", block(other))], table
            ).gates,
            {},
        )
        # the files: the shared phrases after it, to the end, conditional on the printing not
        # being the one printed or the condition holding, in both languages, with no note
        for lang in ("he", "en"):
            with self.subTest(lang=lang):
                notes = Notes("note")
                xml = text_body(
                    URN,
                    block(FIRST),
                    [1, 2, 3],
                    lang,
                    notes,
                    (),
                    None,
                    None,
                    table,
                    later=found,
                )
                tree = parse(xml, notes, lang)
                (gate_xml,) = tree.xpath(
                    "//j:conditional[@xml:id='when_1']", namespaces=NS
                )
                self.assertEqual(gate_xml.xpath("tei:note", namespaces=NS), [])
                (any_,) = gate_xml.xpath("j:any", namespaces=NS)
                self.assertEqual(
                    any_.xpath(
                        "tei:fs[@type='opensiddur:variant']/tei:f/@name", namespaces=NS
                    ),
                    [C + "prayer:test_text/minchah"],
                )
                self.assertEqual(
                    any_.xpath(
                        "tei:fs[@type='opensiddur:variant']//tei:binary/@value",
                        namespaces=NS,
                    ),
                    ["false"],
                )
                self.assertEqual(
                    any_.xpath("j:none/tei:fs/tei:f/@name", namespaces=NS),
                    ["tisha-bav"],
                )
                text = re.sub(
                    r"<j:endConditional[^>]*/>",
                    "}",
                    re.sub(r"<j:conditional.*?</j:conditional>", "{", xml),
                )
                text = " ".join(re.sub(r"<[^>]*>", "", text).split())
                expected = {
                    "he": "בָּרוּךְ אַתָּה יְהֹוָה { אֱלֹהֵינוּ מֶלֶךְ הָעוֹלָם אֲשֶׁר קִדְּשָׁנוּ בְּמִצְוֹתָיו }",
                    "en": "Blessed are You, Adonoy { our God, King of the universe who sanctified us with His commandments }",
                }
                self.assertEqual(text, expected[lang])

    def test_a_rubric_for_another_condition_or_none_is_not_a_wording(self):
        later = [FIRST[0], ("", "<small>On Sunday:</small>"), FIRST[1], FIRST[2]]
        found = later_english(
            block(self.GATED),
            [1, 2, 3],
            [Printing("again", block(later))],
            self.table(),
        )
        self.assertEqual(found.rewordings, {})
        # the printing's own leaf table decides what its rubric is
        own = Conditions(
            rubrics=(
                RubricCondition(
                    re.compile("^On Sunday:"), {"holiday": {"rosh-hodesh": True}}
                ),
            )
        )
        found = later_english(
            block(self.GATED),
            [1, 2, 3],
            [Printing("again", block(later), conditions=own)],
            self.table(),
        )
        self.assertEqual(list(found.rewordings), [2])

    def test_a_reference_note_a_later_printing_leaves_out_is_unprinted_there(self):
        from opensiddur.importer.sefaria.markup import Footnote, Text

        first = block(FIRST)
        noted = first.pairs[1]
        first.pairs[1] = Pair(
            noted.he_index,
            noted.en_index,
            noted.he,
            noted.en
            + (Footnote("*", (Text("If you forgot, say it now."),), "instruction"),),
        )
        again = block(FIRST)
        found = later_english(first, [1, 2, 3], [Printing("again", again)])
        self.assertEqual(
            found.unprinted_footnotes,
            {2: {("if", "you", "forgot", "say", "it", "now"): ["again"]}},
        )
        self.assertEqual(found.printings, ["again"])
        # a printing that prints the note too is not listed
        with_note = TextBlock(None, list(first.pairs))
        self.assertFalse(
            later_english(first, [1, 2, 3], [Printing("again", with_note)])
        )
        # the Hebrew's note is unprinted on its own: the book prints it in both languages at the
        # word, and at Maariv as a rubric in both
        self.assertEqual(found.unprinted_hebrew_footnotes, {})

    def test_a_hebrew_reference_note_a_later_printing_leaves_out_is_unprinted_there(
        self,
    ):
        from opensiddur.importer.sefaria.markup import Footnote, Text

        first = block(FIRST)
        noted = first.pairs[1]
        first.pairs[1] = Pair(
            noted.he_index,
            noted.en_index,
            noted.he
            + (Footnote("*", (Text("אם שכח לומר יאמר עכשיו"),), "instruction"),),
            noted.en
            + (Footnote("*", (Text("If you forgot, say it now."),), "instruction"),),
        )
        found = later_english(first, [1, 2, 3], [Printing("again", block(FIRST))])
        self.assertEqual(list(found.unprinted_hebrew_footnotes), [2])
        self.assertEqual(
            list(found.unprinted_hebrew_footnotes[2].values()), [["again"]]
        )
        self.assertEqual(
            found.unprinted_footnotes_in("he"), found.unprinted_hebrew_footnotes
        )
        self.assertEqual(found.unprinted_footnotes_in("en"), found.unprinted_footnotes)
        self.assertEqual(found.printings, ["again"])
        # the Hebrew file anchors the note under the negation of that printing, as the English does
        for lang in ("he", "en"):
            with self.subTest(lang=lang):
                notes = Notes("note")
                xml = text_body(
                    URN,
                    first,
                    [1, 2, 3],
                    lang,
                    notes,
                    (),
                    None,
                    None,
                    None,
                    later=found,
                )
                tree = parse(xml, notes, lang)
                (gate,) = tree.xpath(
                    "//j:conditional[@xml:id='note_1_when']", namespaces=NS
                )
                self.assertEqual(
                    gate.xpath(".//tei:f/@name", namespaces=NS),
                    [C + "prayer:test_text/again"],
                )
                self.assertEqual(
                    gate.xpath(".//tei:binary/@value", namespaces=NS), ["false"]
                )
                self.assertEqual(
                    len(tree.xpath("//tei:anchor[@xml:id='note_1']", namespaces=NS)), 1
                )
                self.assertEqual(
                    tree.xpath("//tei:standOff/tei:note/@type", namespaces=NS),
                    ["instruction"],
                )
