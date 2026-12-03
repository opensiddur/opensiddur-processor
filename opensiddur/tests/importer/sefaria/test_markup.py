import unittest

from opensiddur.importer.sefaria.markup import (
    Break,
    EnglishKind,
    Footnote,
    HebrewKind,
    Styled,
    Text,
    english_kind,
    hebrew_kind,
    is_numbered,
    leading_label,
    parse_segment,
    plain_text,
    wholly,
)


class TestParseSegment(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(parse_segment(""), ())
        self.assertEqual(parse_segment("   "), ())

    def test_styles_and_breaks(self):
        nodes = parse_segment(
            "<b>מוֹדֶה</b> אֲנִי<br><small>x</small><big>y</big><span>שׁ</span>"
        )
        self.assertEqual(nodes[0], Styled("bold", (Text("מוֹדֶה"),)))
        self.assertEqual(nodes[1], Text(" אֲנִי"))
        self.assertIsInstance(nodes[2], Break)
        self.assertEqual([n.style for n in nodes[3:]], ["small", "large", "foreign"])

    def test_footnote_pairs_marker_with_note(self):
        nodes = parse_segment(
            'the 613<sup class="footnote-marker">1</sup><i class="footnote">'
            "Value of <i>tzitzis</i>.<br>More.</i> commandments"
        )
        self.assertEqual(nodes[0], Text("the 613"))
        note = nodes[1]
        self.assertIsInstance(note, Footnote)
        self.assertEqual(note.marker, "1")
        self.assertEqual(plain_text(note.children), "Value of tzitzis. More.")
        self.assertEqual(nodes[2], Text(" commandments"))

    def test_plain_text_leaves_out_footnotes(self):
        nodes = parse_segment(
            'King<sup class="footnote-marker">1</sup><i class="footnote">Note.</i>'
        )
        self.assertEqual(plain_text(nodes), "King")

    def test_unknown_tag_keeps_text(self):
        with self.assertLogs("opensiddur.importer.sefaria.markup", level="WARNING"):
            nodes = parse_segment("<u>under</u> line")
        self.assertEqual(plain_text(nodes), "under line")


class TestKinds(unittest.TestCase):
    def test_hebrew_kinds(self):
        self.assertIs(hebrew_kind(parse_segment("")), HebrewKind.EMPTY)
        self.assertIs(hebrew_kind(parse_segment("<b>אבות</b>")), HebrewKind.LABEL)
        self.assertIs(
            hebrew_kind(parse_segment("<small>משנה א</small>")), HebrewKind.LABEL
        )
        # Pointed and bold is the opening of a prayer, not a heading.
        self.assertIs(
            hebrew_kind(parse_segment("<b>שְׁמַע יִשְׂרָאֵל</b>")), HebrewKind.BOLD_OPENING
        )
        self.assertIs(
            hebrew_kind(parse_segment("<b>מוֹדֶה אֲנִי</b> לְפָנֶֽיךָ")), HebrewKind.BOLD_OPENING
        )
        self.assertIs(hebrew_kind(parse_segment("מֶֽלֶךְ חַי")), HebrewKind.TEXT)
        self.assertIs(
            hebrew_kind(parse_segment("<small>בָּרוּךְ שֵׁם</small>")), HebrewKind.TEXT
        )

    def test_english_kinds(self):
        self.assertIs(english_kind(parse_segment("")), EnglishKind.EMPTY)
        self.assertIs(
            english_kind(parse_segment("<b>FOREFATHERS</b>")), EnglishKind.HEADING
        )
        self.assertIs(
            english_kind(parse_segment("<small><i>Say:</i></small>")),
            EnglishKind.RUBRIC,
        )
        self.assertIs(
            english_kind(parse_segment("<i>Rosh Chodesh</i>")), EnglishKind.RUBRIC
        )
        self.assertIs(
            english_kind(parse_segment("I give <i>thanks</i>")), EnglishKind.TEXT
        )

    def test_wholly_ignores_footnotes(self):
        nodes = parse_segment(
            '<b>Heading</b><sup class="footnote-marker">1</sup><i class="footnote">n</i>'
        )
        self.assertTrue(wholly(nodes, {"bold"}))

    def test_leading_label(self):
        label, rest = leading_label(parse_segment('<small>לְר"ח:</small> רֹאשׁ הַחֹֽדֶשׁ'))
        self.assertEqual(plain_text((label,)), 'לְר"ח:')
        self.assertEqual(plain_text(rest), "רֹאשׁ הַחֹֽדֶשׁ")
        label, rest = leading_label(parse_segment("<small>בָּרוּךְ שֵׁם</small> כְּבוֹד"))
        self.assertIsNone(label)


class TestSelichotKinds(unittest.TestCase):
    def test_a_numbered_line_is_a_label(self):
        for segment in (
            'א. <small>פתיחה. מיוסד על פי א"ב. חתום בנימין.</small><br>',
            "ד. <b>במוצאי מנוחה</b><br>",
            "נז. <br>",
            'יב. <small>על פי א"ב כפול. חתום גרשום בר יהודה (מאור הגולה)</small>',
        ):
            with self.subTest(segment=segment):
                self.assertIs(hebrew_kind(parse_segment(segment)), HebrewKind.LABEL)
                self.assertTrue(is_numbered(parse_segment(segment)))

    def test_a_pointed_line_after_a_numeral_is_text(self):
        nodes = parse_segment("א. אֵיךְ נִפְתַּח פֶּה")
        self.assertFalse(is_numbered(nodes))
        self.assertIs(hebrew_kind(nodes), HebrewKind.TEXT)

    def test_a_long_instruction_in_small_print_is_a_label(self):
        segment = (
            '<small>ש"ץ מתחיל בקול רם והצבור עונין אחריו פסוק אחר פסוק עד "ככלות כחנו אל '
            'תעזבנו"</small><br>'
        )
        self.assertIs(hebrew_kind(parse_segment(segment)), HebrewKind.LABEL)
        # Bold is how the book heads a text; a long unpointed bold line is not a label.
        bold = '<b>ש"ץ מתחיל בקול רם והצבור עונין אחריו פסוק אחר פסוק עד "ככלות כחנו אל תעזבנו"</b>'
        self.assertIsNot(hebrew_kind(parse_segment(bold)), HebrewKind.LABEL)


class TestParagraphMarkup(unittest.TestCase):
    """The Ashkenaz siddur's paragraphs."""

    def test_an_instruction_quoting_bold_words_is_a_label(self):
        instruction = "<small>אומרים הקהל <b>וִיהִי נֹֽעַם</b>:</small>"
        self.assertIs(hebrew_kind(parse_segment(instruction)), HebrewKind.LABEL)
        self.assertIsNot(
            hebrew_kind(parse_segment("<small>בָּרוּךְ שֵׁם</small>")), HebrewKind.LABEL
        )

    def test_a_note_quoting_pointed_words_is_a_label(self):
        note = "<small>אם שכח לומר טַל וּמָטָר ונזכר קודם שהתחיל אומרו במקום</small>"
        self.assertIs(hebrew_kind(parse_segment(note)), HebrewKind.LABEL)
        self.assertIsNot(
            hebrew_kind(parse_segment("<small>טַל וּמָטָר לִבְרָכָה עַל פְּנֵי</small>")),
            HebrewKind.LABEL,
        )

    def test_a_label_a_line_above_the_words_in_one_run_of_small_print(self):
        from opensiddur.importer.sefaria.markup import split_leading

        label, words = split_leading(
            parse_segment("<small>אומרים כאן<br><b>עַל הַנִּסִּים</b> וְעַל</small>"),
            {"small"},
            hebrew=True,
        )
        self.assertEqual(
            (plain_text(label), plain_text(words)), ("אומרים כאן", "עַל הַנִּסִּים וְעַל")
        )


class TestVerseSegments(unittest.TestCase):
    def test_a_phrase_is_split_after_a_sof_pasuq_a_full_stop_and_a_citation_formula(
        self,
    ):
        from opensiddur.importer.sefaria.markup import parse_segment, verse_segments

        nodes = parse_segment(
            "אָמַר רַבִּי אֶלְעָזָר. תַּלְמִידֵי חֲכָמִים שֶׁנֶּאֱמַר וְכָל בָּנַֽיִךְ לִמּוּדֵי יְהֹוָה: אַל תִּקְרֵי"
        )
        self.assertEqual(
            verse_segments(nodes),
            ["אָמַר רַבִּי אֶלְעָזָר.", "תַּלְמִידֵי חֲכָמִים שֶׁנֶּאֱמַר", "וְכָל בָּנַֽיִךְ לִמּוּדֵי יְהֹוָה:", "אַל תִּקְרֵי"],
        )
        # (one that ends the phrase opens nothing)
        self.assertEqual(verse_segments(parse_segment("כְּמוֹ שֶׁכָּתוּב")), ["כְּמוֹ שֶׁכָּתוּב"])

    def test_every_citation_formula_is_a_skeleton_the_words_compare_can_meet(self):
        from opensiddur.importer.sefaria.markup import CITATION_FORMULAS
        from opensiddur.importer.util.incipit import words

        for formula in CITATION_FORMULAS:
            with self.subTest(formula=formula):
                self.assertEqual(words(formula), [formula])

    def test_a_phrase_is_split_after_a_pointed_citation_formula_with_a_vav_or_yod(self):
        from opensiddur.importer.sefaria.markup import parse_segment, verse_segments

        # Yotzer Or's כָּאָמוּר before Psalm 136:7, Nachem's כַּכָּתוּב before Zechariah 2:9
        self.assertEqual(
            verse_segments(parse_segment("מַעֲשֵׂה בְרֵאשִׁית: כָּאָמוּר לְעֹשֵׂה אוֹרִים גְּדֹלִים")),
            ["מַעֲשֵׂה בְרֵאשִׁית:", "כָּאָמוּר", "לְעֹשֵׂה אוֹרִים גְּדֹלִים"],
        )
        self.assertEqual(
            verse_segments(parse_segment("וְאֶת יְרוּשָׁלַיִם, כַּכָּתוּב וַאֲנִי אֶהְיֶה לָּהּ")),
            ["וְאֶת יְרוּשָׁלַיִם, כַּכָּתוּב", "וַאֲנִי אֶהְיֶה לָּהּ"],
        )
        # ... not after a word of scripture's own that the formulas' skeletons would meet
        self.assertEqual(
            verse_segments(parse_segment("וְקָרָא זֶה אֶל זֶה וְאָמַר קָדוֹשׁ")),
            ["וְקָרָא זֶה אֶל זֶה וְאָמַר קָדוֹשׁ"],
        )
        self.assertEqual(
            verse_segments(parse_segment("וּכְתוֹב לְחַיִּים טוֹבִים")), ["וּכְתוֹב לְחַיִּים טוֹבִים"]
        )


if __name__ == "__main__":
    unittest.main()
