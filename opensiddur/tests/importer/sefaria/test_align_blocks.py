import unittest

from opensiddur.importer.sefaria.align import (
    AlignmentError,
    LeafDecision,
    align_leaf,
    align_work,
    split_leading_labels,
)
from opensiddur.importer.sefaria.blocks import (
    Heading,
    Rubric,
    TextBlock,
    divide,
    split_block,
)
from opensiddur.importer.sefaria.markup import leading_label, plain_text
from opensiddur.importer.sefaria.source import Leaf, segments_hash


def leaf(he, en, path="A"):
    return Leaf((path,), ((path, path),), tuple(he), tuple(en))


def pairs_of(segments):
    return align_leaf(leaf([h for h, _ in segments], [e for _, e in segments])).pairs


class TestAlign(unittest.TestCase):
    def test_equal_counts_pair_one_to_one(self):
        result = align_leaf(leaf(["א", "ב"], ["a", "b"]))
        self.assertEqual(result.policy, "equal")
        self.assertEqual(
            [(p.he_index, p.en_index) for p in result.pairs], [(1, 1), (2, 2)]
        )

    def test_trailing_english_rubrics_stand_alone(self):
        result = align_leaf(
            leaf(["א"], ["a", "<small>Kaddish.</small>", "<small>More.</small>"])
        )
        self.assertEqual(result.policy, "trailing")
        self.assertEqual(
            [(p.he_index, p.en_index) for p in result.pairs],
            [(1, 1), (None, 2), (None, 3)],
        )

    def test_trailing_untranslated_hebrew_stands_alone(self):
        result = align_leaf(leaf(["א", "ב"], ["a"]))
        self.assertEqual(
            [(p.he_index, p.en_index) for p in result.pairs], [(1, 1), (2, None)]
        )

    def test_a_long_untranslated_run_needs_a_decision(self):
        with self.assertRaisesRegex(AlignmentError, "record a decision"):
            align_leaf(leaf(["א", "ב", "ג", "ד", "ה"], ["a"]))

    def test_other_mismatch_needs_a_decision(self):
        with self.assertRaisesRegex(AlignmentError, "record a decision"):
            align_leaf(leaf(["א"], ["a", "b plain"]))

    def test_a_decision_sets_segments_aside(self):
        he, en = ["א", "ב"], ["a", "x", "b"]
        decision = LeafDecision(
            segments_hash(tuple(he)),
            segments_hash(tuple(en)),
            frozenset(),
            frozenset({2}),
        )
        result = align_leaf(leaf(he, en), decision)
        self.assertEqual(result.policy, "decision")
        self.assertEqual(
            [(p.he_index, p.en_index) for p in result.pairs],
            [(1, 1), (None, 2), (2, 3)],
        )

    def test_a_decision_names_the_segments_that_open_texts(self):
        he, en = ["<b>א</b> א", "ב", "ג"], ["a"]
        decision = LeafDecision(
            segments_hash(tuple(he)),
            segments_hash(tuple(en)),
            frozenset({2, 3}),
            frozenset(),
            opens=frozenset({3}),
        )
        result = align_leaf(leaf(he, en), decision)
        self.assertEqual(result.opens, frozenset({3}))
        # untranslated texts with no bold opening run on, unless the decision opens one
        self.assertEqual([len(b.phrases) for b in divide(result.pairs)], [3])
        self.assertEqual(
            [len(b.phrases) for b in divide(result.pairs, opens=result.opens)], [2, 1]
        )

    def test_opens_must_name_a_segment(self):
        he, en = ["א", "ב"], ["a"]
        decision = LeafDecision(
            segments_hash(tuple(he)),
            segments_hash(tuple(en)),
            frozenset({2}),
            frozenset(),
            opens=frozenset({5}),
        )
        with self.assertRaisesRegex(AlignmentError, "opens names segment 5"):
            align_leaf(leaf(he, en), decision)

    def test_a_decision_lapses_when_the_leaf_changes(self):
        decision = LeafDecision("old", "old", frozenset(), frozenset({2}))
        with self.assertRaisesRegex(AlignmentError, "earlier version"):
            align_leaf(leaf(["א"], ["a", "b"]), decision)

    def test_a_decision_that_does_not_balance_is_an_error(self):
        he, en = ["א"], ["a", "b", "c"]
        decision = LeafDecision(
            segments_hash(tuple(he)),
            segments_hash(tuple(en)),
            frozenset(),
            frozenset({2}),
        )
        with self.assertRaisesRegex(AlignmentError, "remain to pair"):
            align_leaf(leaf(he, en), decision)

    def test_align_work_reports_every_problem(self):
        leaves = (
            leaf(["א"], ["a", "b plain"], "A"),
            leaf(["א"], ["a", "b plain"], "B"),
        )
        decisions = {"w": {"Gone": LeafDecision("", "", frozenset(), frozenset())}}
        with self.assertRaises(AlignmentError) as caught:
            align_work("w", leaves, decisions)
        message = str(caught.exception)
        self.assertIn("A:", message)
        self.assertIn("B:", message)
        self.assertIn("Gone: a decision for a leaf the work no longer has", message)


class TestSplitLeadingLabels(unittest.TestCase):
    """A paragraph's leading label is set apart, as the linear volumes print it."""

    def split(self, he, en):
        return split_leading_labels(align_leaf(leaf([he], [en]))).pairs

    def test_a_label_and_its_english_become_a_pair_before_the_words(self):
        pairs = self.split(
            "<small>בחורף:</small> מַשִּׁיב הָרֽוּחַ", "<i>In winter:</i> Who causes the wind"
        )
        self.assertEqual(
            [(plain_text(p.he), plain_text(p.en)) for p in pairs],
            [("בחורף:", "In winter:"), ("מַשִּׁיב הָרֽוּחַ", "Who causes the wind")],
        )
        self.assertEqual({(p.he_index, p.en_index) for p in pairs}, {(1, 1)})

    def test_an_english_instruction_with_roman_names_inside_it_is_whole(self):
        pairs = self.split(
            "<small>בקיץ:</small> מוֹרִיד הַטָּל",
            "<i>From the Musaf of </i>Shemini Atzeres<i> until the </i>Musaf<i> you should say:</i> Causer of the dew",
        )
        self.assertEqual(
            [plain_text(p.en) for p in pairs],
            [
                "From the Musaf of Shemini Atzeres until the Musaf you should say:",
                "Causer of the dew",
            ],
        )

    def test_an_english_instruction_with_a_bracketed_roman_name_inside_it_is_whole(
        self,
    ):
        # (Siddur Ashkenaz's Maariv prints the label and the words in one paragraph, the
        # instruction ending with a stop, not a colon)
        pairs = self.split(
            "<small>בימות הגשמים:</small> טַל וּמָטָר לִבְרָכָה",
            "<i>From the evening service [</i>Maariv<i>] on December 4, we say the following line.</i> dew and rain for a blessing",
        )
        self.assertEqual(
            [plain_text(p.en) for p in pairs],
            [
                "From the evening service [Maariv] on December 4, we say the following line.",
                "dew and rain for a blessing",
            ],
        )
        # an open bracket the italics never close is left as it was
        pairs = self.split(
            "<small>בימות הגשמים:</small> טַל וּמָטָר לִבְרָכָה",
            "<i>From the evening service [</i>Maariv on December 4 dew and rain for a blessing",
        )
        self.assertEqual(plain_text(pairs[0].en), "From the evening service [")

    def test_an_english_instruction_stops_before_a_second_instruction(self):
        pairs = self.split(
            "<small>בחורף:</small> מַשִּׁיב הָרֽוּחַ",
            "<i>From the Musaf of </i>Shemini Atzeres<i> you should say:</i> Causer of the wind."
            "<br><i>From Pesach one should say:</i> He causes the dew.",
        )
        self.assertEqual(
            plain_text(pairs[0].en), "From the Musaf of Shemini Atzeres you should say:"
        )
        self.assertIn("Causer of the wind", plain_text(pairs[1].en))

    def test_a_label_the_english_does_not_print_stands_alone(self):
        pairs = self.split("<small>חזן:</small> בָּרְכוּ", "Bless Adonoy")
        self.assertEqual(
            [(plain_text(p.he), plain_text(p.en)) for p in pairs],
            [("חזן:", ""), ("בָּרְכוּ", "Bless Adonoy")],
        )

    def test_a_condition_label_inside_the_words_governs_them_to_the_sof_pasuq(self):
        he = "מַשִּׁיב הָרֽוּחַ: <small>בקיץ:</small> מוֹרִיד הַטָּל: מְכַלְכֵּל חַיִּים"
        pairs = split_leading_labels(
            align_leaf(leaf([he], ["Who causes the wind"])),
            lambda text: text == "בקיץ:",
        ).pairs
        self.assertEqual(
            [
                (plain_text(p.he).strip(), plain_text(p.en), p.paragraph_label)
                for p in pairs
            ],
            [
                ("מַשִּׁיב הָרֽוּחַ:", "Who causes the wind", False),
                ("בקיץ: מוֹרִיד הַטָּל:", "", False),
                ("מְכַלְכֵּל חַיִּים", "", False),
            ],
        )
        self.assertEqual(plain_text(leading_label(pairs[1].he)[0].children), "בקיץ:")

    def test_alternatives_share_out_their_italic_english(self):
        he = (
            'זִכְרוֹנֵֽנוּ בְּיוֹם <small>לר"ח:</small> רֹאשׁ הַחֹֽדֶשׁ הַזֶּה: <small>לפסח:</small> '
            "חַג הַמַּצּוֹת הַזֶּה: זָכְרֵֽנוּ בּוֹ לְטוֹבָה:"
        )
        en = "our remembrance on this day of the: <i>Rosh Chodesh/Festival of Matzos</i>. Remember us for good."
        pairs = split_leading_labels(
            align_leaf(leaf([he], [en])), lambda text: text in ('לר"ח:', "לפסח:")
        ).pairs
        self.assertEqual(
            [(plain_text(p.he).strip(), plain_text(p.en).strip()) for p in pairs],
            [
                ("זִכְרוֹנֵֽנוּ בְּיוֹם", "our remembrance on this day of the:"),
                ('לר"ח: רֹאשׁ הַחֹֽדֶשׁ הַזֶּה:', "Rosh Chodesh."),
                ("לפסח: חַג הַמַּצּוֹת הַזֶּה:", "Festival of Matzos."),
                ("זָכְרֵֽנוּ בּוֹ לְטוֹבָה:", "Remember us for good."),
            ],
        )

    def test_a_label_at_the_head_of_alternatives_is_the_first_of_them(self):
        he = "<small>בחורף:</small> מַשִּׁיב הָרֽוּחַ: <small>בקיץ:</small> מוֹרִיד הַטָּל"
        en = (
            "<i>From the Musaf of </i>Shemini Atzeres<i> you should say:</i> Causer of the wind."
            "<br><i>From Pesach one should say:</i> He causes the dew."
        )
        pairs = split_leading_labels(
            align_leaf(leaf([he], [en])), lambda text: text in ("בחורף:", "בקיץ:")
        ).pairs
        self.assertEqual(
            [
                (plain_text(p.he).strip(), plain_text(p.en).strip(), p.paragraph_label)
                for p in pairs
            ],
            [
                (
                    "בחורף: מַשִּׁיב הָרֽוּחַ:",
                    "From the Musaf of Shemini Atzeres you should say: Causer of the wind.",
                    False,
                ),
                (
                    "בקיץ: מוֹרִיד הַטָּל",
                    "From Pesach one should say: He causes the dew.",
                    False,
                ),
            ],
        )

    def test_an_ending_label_sets_apart_the_ending_it_replaces(self):
        when = {"holiday-aggregate": {"aseret-ymei-tshuva": True}}
        he = [
            "אַתָּה קָדוֹשׁ: בָּרוּךְ אַתָּה יְהֹוָה הָאֵל הַקָּדוֹשׁ:",
            '<small>בעשי"ת מסיים:</small> בָּרוּךְ אַתָּה יְהֹוָה הַמֶּֽלֶךְ הַקָּדוֹשׁ:',
        ]
        en = [
            "You are holy. Blessed are You, Adonoy, the holy God.",
            "<i>During the Ten Days:</i> Blessed are You, Adonoy, the holy King.",
        ]
        is_label = lambda text: text.rstrip(": ") == 'בעשי"ת מסיים'
        pairs = split_leading_labels(
            align_leaf(leaf(he, en)),
            is_label,
            lambda text: when if is_label(text) else None,
        ).pairs
        self.assertEqual(
            [
                (plain_text(p.he).strip(), plain_text(p.en).strip(), p.otherwise)
                for p in pairs
            ],
            [
                ("אַתָּה קָדוֹשׁ:", "You are holy.", None),
                (
                    "בָּרוּךְ אַתָּה יְהֹוָה הָאֵל הַקָּדוֹשׁ:",
                    "Blessed are You, Adonoy, the holy God.",
                    when,
                ),
                (
                    'בעשי"ת מסיים: בָּרוּךְ אַתָּה יְהֹוָה הַמֶּֽלֶךְ הַקָּדוֹשׁ:',
                    "During the Ten Days: Blessed are You, Adonoy, the holy King.",
                    None,
                ),
            ],
        )

    def test_an_ending_without_the_blessing_opening_replaces_what_follows_it(self):
        when = {"holiday-aggregate": {"aseret-ymei-tshuva": True}}
        he = [
            "בָּרוּךְ אַתָּה יְהֹוָה מֶֽלֶךְ אֹהֵב צְדָקָה וּמִשְׁפָּט:",
            '<small>בעשי"ת יסיים:</small> הַמֶּֽלֶךְ הַמִּשְׁפָּט:',
        ]
        en = [
            "Blessed are You, Adonoy, King, Lover of justice.",
            "<i>During the Ten Days:</i> the King of Justice.",
        ]
        is_label = lambda text: text.rstrip(": ") == 'בעשי"ת יסיים'
        pairs = split_leading_labels(
            align_leaf(leaf(he, en)),
            is_label,
            lambda text: when if is_label(text) else None,
        ).pairs
        self.assertEqual(
            [
                (plain_text(p.he).strip(), plain_text(p.en).strip(), p.otherwise)
                for p in pairs[:2]
            ],
            [
                ("בָּרוּךְ אַתָּה יְהֹוָה", "Blessed are You, Adonoy,", None),
                ("מֶֽלֶךְ אֹהֵב צְדָקָה וּמִשְׁפָּט:", "King, Lover of justice.", when),
            ],
        )

    def test_an_english_replacement_with_the_opening_replaces_the_whole_english_ending(
        self,
    ):
        when = {"holiday-aggregate": {"aseret-ymei-tshuva": True}}
        he = [
            "בָּרוּךְ אַתָּה יְהֹוָה מֶֽלֶךְ אֹהֵב צְדָקָה וּמִשְׁפָּט:",
            '<small>בעשי"ת יסיים:</small> הַמֶּֽלֶךְ הַמִּשְׁפָּט:',
        ]
        en = [
            "Blessed are You, Adonoy, King, Lover of justice.",
            "<i>During the Ten Days:</i> Blessed are You, Adonoy, the King of Justice.",
        ]
        is_label = lambda text: text.rstrip(": ") == 'בעשי"ת יסיים'
        pairs = split_leading_labels(
            align_leaf(leaf(he, en)),
            is_label,
            lambda text: when if is_label(text) else None,
        ).pairs
        self.assertEqual(
            [
                (plain_text(p.he).strip(), plain_text(p.en).strip(), p.otherwise)
                for p in pairs[:2]
            ],
            [
                ("בָּרוּךְ אַתָּה יְהֹוָה", "", None),
                (
                    "מֶֽלֶךְ אֹהֵב צְדָקָה וּמִשְׁפָּט:",
                    "Blessed are You, Adonoy, King, Lover of justice.",
                    when,
                ),
            ],
        )

    def test_with_no_english_replacement_the_english_ending_is_still_said_otherwise(
        self,
    ):
        when = {"holiday-aggregate": {"aseret-ymei-tshuva": True}}
        he = [
            "לְדוֹר וָדוֹר נַגִּיד גָּדְלֶֽךָ. בָּרוּךְ אַתָּה יְהֹוָה הָאֵל הַקָּדוֹשׁ:",
            '<small>בעשי"ת מסיים:</small> הַמֶּֽלֶךְ הַקָּדוֹשׁ:',
        ]
        en = [
            "From generation to generation we will declare Your greatness. Blessed are You, Adonoy, the Holy Almighty.",
            "",
        ]
        is_label = lambda text: text.rstrip(": ") == 'בעשי"ת מסיים'
        pairs = split_leading_labels(
            align_leaf(leaf(he, en)),
            is_label,
            lambda text: when if is_label(text) else None,
        ).pairs
        # (the English ending is set apart as the Hebrew is, so that it is not said in the Ten Days)
        self.assertEqual(
            [(plain_text(p.en).strip(), p.otherwise) for p in pairs[:3]],
            [
                (
                    "From generation to generation we will declare Your greatness. Blessed are You, Adonoy,",
                    None,
                ),
                ("the Holy Almighty.", when),
                ("", None),
            ],
        )

    def test_a_paragraph_that_is_all_ending_is_said_otherwise_whole(self):
        when = {"holiday-aggregate": {"aseret-ymei-tshuva": True}}
        he = [
            "אַתָּה קָדוֹשׁ וְשִׁמְךָ קָדוֹשׁ.",
            "בָּרוּךְ אַתָּה יְהֹוָה הָאֵל הַקָּדוֹשׁ:",
            '<small>בעשי"ת מסיים:</small> בָּרוּךְ אַתָּה יְהֹוָה הַמֶּֽלֶךְ הַקָּדוֹשׁ:',
        ]
        en = [
            "You are holy.",
            "Blessed are You, Adonoy, the Holy Almighty.",
            "<i>During the Ten Days:</i> Blessed are You, Adonoy, the Holy King.",
        ]
        is_label = lambda text: text.rstrip(": ") == 'בעשי"ת מסיים'
        pairs = split_leading_labels(
            align_leaf(leaf(he, en)),
            is_label,
            lambda text: when if is_label(text) else None,
        ).pairs
        self.assertEqual(
            [(plain_text(p.he).strip(), p.otherwise) for p in pairs[:2]],
            [
                ("אַתָּה קָדוֹשׁ וְשִׁמְךָ קָדוֹשׁ.", None),
                ("בָּרוּךְ אַתָּה יְהֹוָה הָאֵל הַקָּדוֹשׁ:", when),
            ],
        )
        self.assertEqual(
            plain_text(pairs[1].en).strip(),
            "Blessed are You, Adonoy, the Holy Almighty.",
        )

    def test_a_label_and_its_words_in_one_run_of_small_print_are_set_apart(self):
        he = "<small>לתענית ציבור: <b>שִׂים שָׁלוֹם</b> טוֹבָה</small>"
        pairs = split_leading_labels(
            align_leaf(leaf([he], ["x"])),
            lambda text: text.rstrip(": ") == "לתענית ציבור",
        ).pairs
        self.assertEqual(
            [(plain_text(p.he).strip(), p.paragraph_label) for p in pairs],
            [("לתענית ציבור:", True), ("שִׂים שָׁלוֹם טוֹבָה", False)],
        )

    def test_a_label_inside_the_parentheses_of_its_words_is_set_apart(self):
        he = "(<small>נשים אומרות:</small> בָּרוּךְ אַתָּה שֶׁעָשַֽׂנִי כִּרְצוֹנוֹ:)"
        women = lambda text: text.rstrip(": ") == "נשים אומרות"  # noqa: E731
        pairs = split_leading_labels(
            align_leaf(leaf([he], ["(<i>A woman says:</i> Blessed are You.)"])), women
        ).pairs
        self.assertEqual(
            [(plain_text(p.he).strip(), p.paragraph_label) for p in pairs],
            [("נשים אומרות:", True), ("בָּרוּךְ אַתָּה שֶׁעָשַֽׂנִי כִּרְצוֹנוֹ:", False)],
        )
        # ... and its English instruction alike
        self.assertEqual(
            [plain_text(p.en).strip() for p in pairs],
            ["A woman says:", "Blessed are You."],
        )
        # ... but not a label the table does not know, nor one in parentheses of its own
        for other, known in (
            (he, lambda text: False),
            ("(<small>נשים אומרות:</small>) בָּרוּךְ אַתָּה", women),
        ):
            with self.subTest(he=other):
                pairs = split_leading_labels(
                    align_leaf(leaf([other], ["x"])), known
                ).pairs
                self.assertTrue(plain_text(pairs[0].he).startswith("("))

    def test_words_in_small_print_a_heading_or_bold_are_not_split(self):
        for he in (
            "<small>בָּרוּךְ שֵׁם</small>",
            "<small>מציאות השם</small>",
            "<b>בָּרוּךְ</b> אַתָּה",
        ):
            with self.subTest(he=he):
                self.assertEqual(len(self.split(he, "x")), 1)


class TestDivide(unittest.TestCase):
    def test_rubrics_between_texts_and_bold_openings(self):
        items = divide(
            pairs_of(
                [
                    ("", "<small><i>On waking:</i></small>"),
                    ("<b>מוֹדֶה</b> אֲנִי", "I thank"),
                    ("מֶֽלֶךְ", "King"),
                    ("", "<small><i>After washing:</i></small>"),
                    ("<b>רֵאשִׁית</b> חָכְמָה", "The beginning"),
                ]
            )
        )
        self.assertEqual(
            [type(i) for i in items], [Rubric, TextBlock, Rubric, TextBlock]
        )
        self.assertEqual(len(items[1].phrases), 2)
        self.assertEqual(items[3].first_index, 5)

    def test_a_rubric_inside_a_text_stays_in_it(self):
        items = divide(
            pairs_of(
                [
                    ("<b>מוֹדֶה</b> אֲנִי", "I thank"),
                    ("", "<small>(bow)</small>"),
                    ("מֶֽלֶךְ", "King"),
                ]
            )
        )
        self.assertEqual(len(items), 1)
        self.assertEqual(len(items[0].pairs), 3)

    def test_small_instructions_are_the_places_rubrics(self):
        pairs = pairs_of(
            [
                ("<small>ברכה זו משה תקנה</small>", "<i><b>FIRST BLESSING</b></i>"),
                ("<b>בָּרוּךְ</b> אַתָּה", "Blessed"),
                (
                    '<small>(בתענית ציבור אומר כאן הש"ץ <b>עֲנֵֽנוּ</b>)</small>',
                    "(On Fast Days, the Chazzan says Answer us)",
                ),
                ("<b>רְאֵה</b> בְעָנְיֵֽנוּ", "Look upon"),
            ]
        )
        self.assertEqual([type(i) for i in divide(pairs)], [TextBlock, TextBlock])
        items = divide(pairs, small_instructions=True)
        self.assertEqual(
            [type(i) for i in items], [Rubric, TextBlock, Rubric, TextBlock]
        )
        self.assertIsNone(items[1].head)

    def test_a_heading_opens_a_text_and_the_bold_after_it_continues(self):
        items = divide(
            pairs_of(
                [
                    ("<b>אבות</b>", "<b>FOREFATHERS</b>"),
                    ("<b>בָּרוּךְ</b> אַתָּה", "Blessed"),
                    ("<b>גבורות</b>", "<b>MIGHT</b>"),
                    ("<b>אַתָּה</b> גִבּוֹר", "You are mighty"),
                ]
            )
        )
        self.assertEqual([type(i) for i in items], [TextBlock, TextBlock])
        self.assertEqual(plain_text(items[0].head.he), "אבות")
        self.assertEqual(len(items[0].phrases), 1)

    def test_lines_printed_whole_in_bold_continue_each_other(self):
        items = divide(
            pairs_of(
                [
                    ("<b>שְׁמַע יִשְׂרָאֵל</b>", "<b>Hear Israel</b>"),
                    ("<b>יְהֹוָה אֶחָד:</b>", "<b>Adonoy is One</b>"),
                ]
            )
        )
        self.assertEqual(len(items), 1)

    def test_a_bold_opening_after_a_rubric_opens_a_text(self):
        items = divide(
            pairs_of(
                [
                    ("<b>בָּרוּךְ יְהֹוָה הַמְבֹרָךְ</b>", "<b>Blessed is Adonoy</b>"),
                    ("", "<small>Continue:</small>"),
                    ("<b>אַהֲבָה</b> רַבָּה", "With great love"),
                ]
            )
        )
        self.assertEqual([type(i) for i in items], [TextBlock, Rubric, TextBlock])

    def test_a_placeholder_label_is_part_of_the_text(self):
        items = divide(
            pairs_of(
                [
                    ("<b>רְפָאֵֽנוּ</b> יְהֹוָה", "Heal us"),
                    ("<b>(פלוני)</b>", "(name)"),
                    ("בְּתוֹךְ", "among"),
                ]
            )
        )
        self.assertEqual(len(items), 1)
        self.assertEqual(len(items[0].phrases), 3)

    def test_a_response_label_is_part_of_the_text(self):
        items = divide(
            pairs_of(
                [
                    ("<b>לִבְרָכָה</b> וְלֹא לִקְלָלָה:", "For blessing and not for curse."),
                    ("<small>אמן</small>", "Amein."),
                    ("לְחַיִּים וְלֹא לַמָּֽוֶת:", "For life and not for death."),
                ]
            )
        )
        self.assertEqual(len(items), 1)
        self.assertEqual(len(items[0].phrases), 3)

    def test_a_condition_label_is_a_rubric_inside_the_text(self):
        segments = [
            ("<b>וְאֶת</b> מוּסַף יוֹם", "And the Musaf-offering of:"),
            ("<b>לפסח</b>", "<b>On Pesach</b>"),
            ("חַג הַמַּצּוֹת הַזֶּה", "this Festival of Matzos"),
        ]
        # without the conditions table, a bold label is a heading that opens a new text
        self.assertEqual(len(divide(pairs_of(segments))), 2)
        items = divide(pairs_of(segments), lambda pair: plain_text(pair.he) == "לפסח")
        self.assertEqual([type(i) for i in items], [TextBlock])
        self.assertEqual(len(items[0].phrases), 2)

    def test_a_heading_with_no_text_is_a_heading(self):
        items = divide(
            pairs_of(
                [("<b>אבות</b>", "<b>FOREFATHERS</b>"), ("", "<small>Say:</small>")]
            )
        )
        self.assertEqual([type(i) for i in items], [Heading, Rubric])

    def test_split_block_gives_rubrics_to_the_second_text(self):
        (block,) = divide(
            pairs_of(
                [
                    ("<b>מוֹדֶה</b> אֲנִי", "I thank"),
                    ("", "<small>(bow)</small>"),
                    ("מֶֽלֶךְ", "King"),
                ]
            )
        )
        first, rest = split_block(block, 1)
        self.assertEqual(len(first.pairs), 1)
        self.assertEqual(len(rest.pairs), 2)
        self.assertEqual(rest.first_index, 3)  # the Hebrew index of its first phrase
        with self.assertRaises(ValueError):
            split_block(block, 0)


class TestJoinChapters(unittest.TestCase):
    """A leaf of depth 2 placed whole (a day of the Selichot): its chapters, aligned one by one,
    are one leaf, numbered on, each opening a text."""

    def chapters(self):
        def chapter(n, he, en):
            return Leaf(
                ("Day", str(n)),
                (("Day", "יום"), (str(n), str(n))),
                tuple(he),
                tuple(en),
                chapter=n,
            )

        first = chapter(
            1, ["<b>אַשְׁרֵי</b> יוֹשְׁבֵי", "בֵיתֶֽךָ"], ["Fortunate", "in Your house"]
        )
        second = chapter(
            2,
            ["א. <small>פתיחה</small>", "אֵיךְ נִפְתַּח פֶּה", "דַּר מְתוּחִים", "פִּסְקָה בְּלִי תַרְגּוּם"],
            ["<small><i>A selichah</i></small>", "How can we open", "One Who dwells"],
        )
        return (first, second)

    def test_chapters_are_joined_and_numbered_on(self):
        from opensiddur.importer.sefaria.align import join_chapters

        leaves = self.chapters()
        decisions = {
            "Day / 2": LeafDecision(
                segments_hash(leaves[1].he),
                segments_hash(leaves[1].en),
                frozenset({4}),
                frozenset(),
            )
        }
        alignments = align_work("w", leaves, {"w": decisions})
        (day,), (joined,) = join_chapters(leaves, alignments, {"Day"})
        self.assertEqual(
            (day.path, day.chapter, len(day.he), len(day.en)), ("Day", 0, 6, 5)
        )
        self.assertEqual(
            [(p.he_index, p.en_index) for p in joined.pairs],
            [(1, 1), (2, 2), (3, 3), (4, 4), (5, 5), (6, None)],
        )
        # Each chapter opens a text: the first's first phrase, the second's label and phrase.
        self.assertEqual(joined.opens, frozenset({1, 3, 4}))
        blocks = [
            i
            for i in divide(joined.pairs, opens=joined.opens)
            if isinstance(i, TextBlock)
        ]
        self.assertEqual([b.first_index for b in blocks], [1, 4])

    def test_chapters_placed_one_by_one_pass_through(self):
        from opensiddur.importer.sefaria.align import join_chapters

        leaves = self.chapters()
        alignments = align_work("w", leaves[:1], {})
        joined_leaves, joined = join_chapters(leaves[:1], alignments, set())
        self.assertEqual(joined_leaves, leaves[:1])
        self.assertEqual(joined, alignments)


if __name__ == "__main__":
    unittest.main()


class TestAsterisks(unittest.TestCase):
    """The book's asterisks: none is kept. A reference asterisk ties a word to a note, which is
    anchored at the word; a position asterisk marks where to continue, which the conditionals do."""

    def test_position_asterisks_are_stripped_from_labels_and_texts(self):
        from opensiddur.importer.sefaria.markup import parse_segment, strip_asterisks

        for raw, expected in [
            ("*Blessed are You, Adonoy,", "Blessed are You, Adonoy,"),
            (
                "<small>(*Between Rosh Hashanah and Yom Kippur, substitute:)</small>",
                "(Between Rosh Hashanah and Yom Kippur, substitute:)",
            ),
            (
                "<small><i>*During the Ten Days of Penitence:</i></small>",
                "During the Ten Days of Penitence:",
            ),
            ("טַל וּמָטָר לִבְרָכָה*", "טַל וּמָטָר לִבְרָכָה"),
            ("a mid*dle one", "a mid*dle one"),
        ]:
            nodes, _, _ = strip_asterisks(parse_segment(raw))
            self.assertEqual(plain_text(nodes), expected, raw)

    def test_a_reference_asterisk_anchors_its_note_at_the_word(self):
        from opensiddur.importer.sefaria.markup import Footnote

        segments = [
            ("<b>בָּרֵךְ</b> עָלֵינוּ", "Bless for us"),
            ("טַל וּמָטָר לִבְרָכָה*", "dew and rain for a blessing*"),
            ("עַל פְּנֵי הָאֲדָמָה", "upon the face of the earth"),
            ("", "<small>* If you forgot to say this, say it now.</small>"),
            ("<b>תְּקַע</b> בְּשׁוֹפָר", "Sound the shofar"),
        ]
        found = pairs_of(segments)
        self.assertEqual(
            [(p.he_index, p.en_index) for p in found], [(1, 1), (2, 2), (3, 3), (5, 5)]
        )
        phrase = found[1]
        self.assertEqual(plain_text(phrase.he), "טַל וּמָטָר לִבְרָכָה")
        self.assertEqual(plain_text(phrase.en), "dew and rain for a blessing")
        (note,) = [n for n in phrase.en if isinstance(n, Footnote)]
        self.assertEqual(
            (note.kind, plain_text(note.children)),
            ("instruction", "If you forgot to say this, say it now."),
        )
        self.assertEqual(
            [n for n in phrase.he if isinstance(n, Footnote)], []
        )  # the Hebrew prints no note

    def test_a_note_in_both_languages_is_anchored_in_both(self):
        from opensiddur.importer.sefaria.markup import Footnote

        segments = [
            ("<b>בָּרֵךְ</b> עָלֵינוּ", "Bless for us"),
            ("טַל וּמָטָר לִבְרָכָה", "dew and rain for a blessing*"),
            (
                "<small>אם שכח לומר טל ומטר אומרו</small>",
                "<i>* If you forgot to say this, say it now.</i>",
            ),
        ]
        found = pairs_of(segments)
        self.assertEqual(len(found), 2)
        self.assertEqual(
            [n.kind for n in found[1].he if isinstance(n, Footnote)], ["instruction"]
        )
        self.assertEqual(
            [plain_text(n.children) for n in found[1].en if isinstance(n, Footnote)],
            ["If you forgot to say this, say it now."],
        )

    def test_an_asterisk_with_no_partner_is_stripped_and_the_rubric_stays(self):
        segments = [
            ("<b>בָּרֵךְ</b> עָלֵינוּ", "Bless for us"),
            ("", "<small>*(The above blessings are said by everyone.)</small>"),
            ("<b>תְּקַע</b> בְּשׁוֹפָר", "Sound the shofar*"),
            ("", "<small>(*Between Rosh Hashanah and Yom Kippur, substitute:)</small>"),
            ("<b>הַמֶּלֶךְ</b> הַקָּדוֹשׁ", "*the holy King"),
        ]
        found = pairs_of(segments)
        self.assertEqual(len(found), 5)
        self.assertEqual(
            [plain_text(p.en) for p in found],
            [
                "Bless for us",
                "(The above blessings are said by everyone.)",
                "Sound the shofar",
                "(Between Rosh Hashanah and Yom Kippur, substitute:)",
                "the holy King",
            ],
        )

    def test_a_note_too_far_from_its_asterisk_is_not_its(self):
        from opensiddur.importer.sefaria.align import REFERENCE_WINDOW

        segments = [("<b>בָּרֵךְ</b> עָלֵינוּ", "Bless for us*")]
        segments += [(f"מִלָּה {k}", f"word {k}") for k in range(REFERENCE_WINDOW + 1)]
        segments += [("", "<small>* A note far away.</small>")]
        found = pairs_of(segments)
        self.assertEqual(len(found), len(segments))
        self.assertEqual(plain_text(found[-1].en), "A note far away.")
