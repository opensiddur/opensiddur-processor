import re
import unittest

from lxml import etree

from opensiddur.importer.sefaria.align import align_leaf
from opensiddur.importer.sefaria.blocks import TextBlock, divide
from opensiddur.importer.sefaria.markup import parse_segment, plain_text
from opensiddur.importer.sefaria.source import Leaf
from opensiddur.importer.sefaria.tei_builder import (
    Notes,
    VariantPrinting,
    _insert_cuts,
    align_sentences,
    file_stem,
    render,
    text_body,
)
from opensiddur.importer.util.hebrew import to_nfkd
from opensiddur.importer.util.incipit import words

from .support import AMIDAH, MORNING

T = "urn:x-opensiddur:text:"
C = "urn:x-opensiddur:condition:"
NS = {"tei": "http://www.tei-c.org/ns/1.0", "j": "http://jewishliturgy.org/ns/jlptei/2"}
XML_ID = "{http://www.w3.org/XML/1998/namespace}id"


def blocks(segments):
    leaf = Leaf(
        ("L",),
        (("L", "L"),),
        tuple(h for h, _ in segments),
        tuple(e for _, e in segments),
    )
    return [i for i in divide(align_leaf(leaf).pairs) if isinstance(i, TextBlock)]


def parse(body: str) -> etree._Element:
    return etree.fromstring(
        f'<tei:TEI xmlns:tei="{NS["tei"]}" xmlns:j="{NS["j"]}">{body}</tei:TEI>'
    )


class TestTextBody(unittest.TestCase):
    def test_phrase_milestones_match_across_languages(self):
        block = blocks(MORNING)[0]
        he = parse(
            text_body(T + "prayer:modeh_ani", block, [1, 2], "he", Notes("note"))
        )
        en = parse(
            text_body(T + "prayer:modeh_ani", block, [1, 2], "en", Notes("note"))
        )
        marks = "//tei:milestone[@unit='phrase']/@corresp"
        self.assertEqual(
            he.xpath(marks, namespaces=NS),
            [T + "metsudah:modeh_ani/1", T + "metsudah:modeh_ani/2"],
        )
        self.assertEqual(he.xpath(marks, namespaces=NS), en.xpath(marks, namespaces=NS))
        self.assertEqual(
            he.xpath("//tei:div/@corresp", namespaces=NS), [T + "prayer:modeh_ani"]
        )

    def test_footnotes_are_anchored_and_collected(self):
        notes = Notes("note")
        en = parse(
            text_body(T + "prayer:modeh_ani", blocks(MORNING)[0], [1, 2], "en", notes)
        )
        self.assertEqual(en.xpath("//tei:anchor/@xml:id", namespaces=NS), ["note_1"])
        self.assertEqual(len(notes.entries), 1)

    def test_heading_and_leading_label(self):
        block = blocks(AMIDAH)[0]
        he = parse(
            text_body(T + "prayer:amidah/avot", block, [1, 2, 3], "he", Notes("note"))
        )
        self.assertEqual(he.xpath("string(//tei:head)", namespaces=NS), "אבות")
        self.assertEqual(
            he.xpath("//tei:note[@type='instruction']/@xml:lang", namespaces=NS), ["he"]
        )
        en = parse(
            text_body(T + "prayer:amidah/avot", block, [1, 2, 3], "en", Notes("note"))
        )
        self.assertEqual(en.xpath("string(//tei:head)", namespaces=NS), "FOREFATHERS")
        self.assertEqual(en.xpath("//tei:hi/@rend", namespaces=NS), ["italic"])

    def test_a_rubric_closes_the_phrase_before_it_in_both_languages(self):
        (block,) = blocks(
            [
                ("<b>מוֹדֶה אֲנִי</b> לְפָנֶֽיךָ", "I give thanks"),
                ("", "<small>(bow)</small>"),
                ("מֶֽלֶךְ חַי", "living King"),
            ]
        )
        for lang in ("he", "en"):
            body = parse(
                text_body(T + "prayer:modeh_ani", block, [1, 2], lang, Notes("note"))
            )
            marks = body.xpath("//tei:milestone[@unit='phrase']", namespaces=NS)
            self.assertEqual(
                [m.get("corresp") for m in marks],
                [T + "metsudah:modeh_ani/1", None, T + "metsudah:modeh_ani/2"],
            )
        en = parse(
            text_body(T + "prayer:modeh_ani", block, [1, 2], "en", Notes("note"))
        )
        self.assertEqual(en.xpath("string(//tei:note)", namespaces=NS), "(bow)")

    def test_an_untranslated_phrase_is_marked_in_the_english_too(self):
        (block,) = blocks([("<b>מוֹדֶה אֲנִי</b> לְפָנֶֽיךָ", "I give thanks"), ("מֶֽלֶךְ חַי", "")])
        en = parse(
            text_body(T + "prayer:modeh_ani", block, [1, 2], "en", Notes("note"))
        )
        self.assertEqual(
            en.xpath("//tei:milestone/@corresp", namespaces=NS),
            [T + "metsudah:modeh_ani/1", T + "metsudah:modeh_ani/2"],
        )

    def test_verses_are_marked_and_closed_where_they_end(self):
        (block,) = blocks(
            [
                ("<b>תְּהִלָּה</b> לְדָוִד", "A praise by David"),
                ("אֲרוֹמִמְךָ אֱלוֹהַי הַמֶּלֶךְ:", "I will exalt You"),
                ("וְעוֹד דָּבָר", "and more"),
            ]
        )
        verses = {(0, 0): T + "bible:psalms/145/1"}
        for lang in ("he", "en"):
            body = parse(
                text_body(
                    T + "prayer:ashrei",
                    block,
                    [1, 2, 3],
                    lang,
                    Notes("note"),
                    (),
                    verses,
                )
            )
            marks = body.xpath("//tei:milestone[@unit='verse']", namespaces=NS)
            self.assertEqual(
                [m.get("corresp") for m in marks], [T + "bible:psalms/145/1", None]
            )
            # The verse closes after the phrase that ends it, before the third phrase.
            following = marks[1].xpath(
                "following::tei:milestone[@unit='phrase'][@corresp][1]/@corresp",
                namespaces=NS,
            )
            self.assertEqual(following, [T + "metsudah:ashrei/3"])

    def test_a_verse_without_punctuation_closes_at_its_length_or_a_rubric(self):
        (block,) = blocks(
            [
                ("<b>תְּהִלָּה</b> לְדָוִד", "A praise by David"),
                ("וְעוֹד דָּבָר אַחֵר", "and more"),
                ("", "<small>Say:</small>"),
                ("וְעוֹד", "more"),
            ]
        )
        verse = T + "bible:psalms/145/1"
        by_length = parse(
            text_body(
                T + "prayer:x",
                block,
                [1, 2, 3],
                "he",
                Notes("note"),
                (),
                {(0, 0): verse},
                {verse: 2},
            )
        )
        closes = by_length.xpath(
            "//tei:milestone[@unit='verse'][not(@corresp)]", namespaces=NS
        )
        self.assertEqual(
            closes[0].xpath(
                "following::tei:milestone[@corresp][1]/@corresp", namespaces=NS
            ),
            [T + "metsudah:x/2"],
        )
        by_rubric = parse(
            text_body(
                T + "prayer:x",
                block,
                [1, 2, 3],
                "he",
                Notes("note"),
                (),
                {(0, 0): verse},
            )
        )
        self.assertEqual(
            len(
                by_rubric.xpath(
                    "//tei:milestone[@unit='verse'][not(@corresp)]", namespaces=NS
                )
            ),
            1,
        )

    def test_a_verse_of_known_length_runs_on_across_a_rubric(self):
        # Psalm 148:13: the reader's half, the congregation's instruction, then the verse's end
        (block,) = blocks(
            [
                ("<b>יְהַלְלוּ</b> אֶת שֵׁם יְהֹוָה כִּי נִשְׂגָּב שְׁמוֹ לְבַדּוֹ:", "Let them praise"),
                ("", "<small>The congregation responds:</small>"),
                ("הוֹדוֹ עַל אֶרֶץ וְשָׁמָיִם:", "His splendor"),
                ("וְעוֹד דָּבָר", "and more"),
            ]
        )
        verse = T + "bible:psalms/148/13"
        body = parse(
            text_body(
                T + "prayer:x",
                block,
                [1, 2, 3],
                "he",
                Notes("note"),
                (),
                {(0, 0): verse},
                {verse: 12},
            )
        )
        (close,) = body.xpath(
            "//tei:milestone[@unit='verse'][not(@corresp)]", namespaces=NS
        )
        self.assertEqual(
            close.xpath(
                "following::tei:milestone[@corresp][1]/@corresp", namespaces=NS
            ),
            [T + "metsudah:x/3"],
        )
        en = parse(
            text_body(
                T + "prayer:x",
                block,
                [1, 2, 3],
                "en",
                Notes("note"),
                (),
                {(0, 0): verse},
                {verse: 12},
            )
        )
        (close,) = en.xpath(
            "//tei:milestone[@unit='verse'][not(@corresp)]", namespaces=NS
        )
        self.assertEqual(
            len(close.xpath("preceding::tei:note[@type='instruction']", namespaces=NS)),
            1,
        )

    def test_a_verse_ended_before_a_heading_closes_there_though_the_next_opens_another(
        self,
    ):
        # the six remembrances: Deuteronomy 25:19, a description, then Deuteronomy 9:7
        (block,) = blocks(
            [
                ("<b>וְהָיָה</b> בְּהָנִיחַ לֹא תִּשְׁכָּח:", "And it shall be"),
                ("<small>זכירת מעשה העגל</small>", ""),
                ("זְכֹר אַל תִּשְׁכַּח:", "Remember"),
            ]
        )
        first, second = T + "bible:deuteronomy/25/19", T + "bible:deuteronomy/9/7"
        for lang in ("he", "en"):
            body = parse(
                text_body(
                    T + "prayer:x",
                    block,
                    [1, 2],
                    lang,
                    Notes("note"),
                    (),
                    {(0, 0): first, (1, 0): second},
                    {first: 4, second: 3},
                )
            )
            marks = [
                m.get("corresp")
                for m in body.xpath("//tei:milestone[@unit='verse']", namespaces=NS)
            ]
            self.assertEqual(marks, [first, None, second, None])
            if lang == "he":  # (the description, before the next verse's milestone)
                (close, _) = body.xpath(
                    "//tei:milestone[@unit='verse'][not(@corresp)]", namespaces=NS
                )
                self.assertEqual(
                    close.xpath("following-sibling::*[1]/@type", namespaces=NS),
                    ["instruction"],
                )

    def test_a_verse_that_opens_and_ends_inside_a_phrase_is_marked_there(self):
        (block,) = blocks(
            [
                (
                    "<b>אַחַת</b> שְׁתַּיִם: שָׁלֹשׁ אַרְבַּע חָמֵשׁ: שֵׁשׁ",
                    "One, two. Three, four, five. Six",
                ),
            ]
        )
        verse = T + "bible:psalms/3/2"
        marked = {}
        for lang in ("he", "en"):
            xml = text_body(
                T + "prayer:x", block, [1], lang, Notes("note"), (), {(0, 1): verse}
            )
            text = re.sub(r'<tei:milestone unit="verse" corresp="[^"]*"/>', "[", xml)
            text = re.sub(r'<tei:milestone unit="verse"/>', "]", text)
            marked[lang] = re.sub(r"<[^>]*>", "", text).strip()
        # in Hebrew, at the sof pasuq; in English, after the punctuation nearest the same place
        self.assertEqual(marked["he"], "אַחַת שְׁתַּיִם: [שָׁלֹשׁ אַרְבַּע חָמֵשׁ: ]שֵׁשׁ")
        self.assertEqual(marked["en"], "One, two. [Three, four, five. ]Six")

    @staticmethod
    def verse_marks(block, verses, lengths, lang="he") -> str:
        xml = text_body(
            T + "prayer:x", block, [1], lang, Notes("note"), (), verses, lengths
        )
        text = re.sub(r'<tei:milestone unit="verse" corresp="[^"]*"/>', "[", xml)
        return " ".join(
            re.sub(
                r"<[^>]*>", "", re.sub(r'<tei:milestone unit="verse"/>', "]", text)
            ).split()
        ).replace("[ ", "[")

    def test_a_verse_ends_at_its_length_inside_a_phrase(self):
        (block,) = blocks(
            [("<b>אַחַת</b> שְׁתַּיִם שָׁלֹשׁ אַרְבַּע חָמֵשׁ שֵׁשׁ", "One two three four five six")]
        )
        verse = T + "bible:psalms/66/9"
        self.assertEqual(
            self.verse_marks(block, {(0, 0): verse}, {verse: 3}),
            "[אַחַת שְׁתַּיִם שָׁלֹשׁ ]אַרְבַּע חָמֵשׁ שֵׁשׁ",
        )

    def test_a_verse_opened_at_a_word_inside_a_segment_is_marked_before_it(self):
        (block,) = blocks(
            [
                (
                    "<b>אַחַת</b> שְׁתַּיִם שָׁלֹשׁ אַרְבַּע חָמֵשׁ שֵׁשׁ",
                    "One two three, four five, six",
                )
            ]
        )
        verse = T + "bible:psalms/136/25"
        self.assertEqual(
            self.verse_marks(block, {(0, 0, 2): verse}, {verse: 2}),
            "אַחַת שְׁתַּיִם [שָׁלֹשׁ אַרְבַּע ]חָמֵשׁ שֵׁשׁ",
        )
        self.assertEqual(
            self.verse_marks(block, {(0, 0, 2): verse}, {verse: 2}, "en"),
            "One two [three, four ]five, six",
        )

    def test_a_colon_short_of_a_verses_length_does_not_end_it(self):
        (block,) = blocks(
            [
                (
                    "<b>וְקָרָא</b> זֶה אֶל זֶה וְאָמַר: קָדוֹשׁ קָדוֹשׁ קָדוֹשׁ: וְעוֹד דָּבָר אַחֵר אַחֲרָיו",
                    "And one called to another and said: Holy, holy, holy. And more",
                )
            ]
        )
        verse = T + "bible:isaiah/6/3"
        self.assertEqual(
            self.verse_marks(block, {(0, 0): verse}, {verse: 8}),
            "[וְקָרָא זֶה אֶל זֶה וְאָמַר: קָדוֹשׁ קָדוֹשׁ קָדוֹשׁ: ]וְעוֹד דָּבָר אַחֵר אַחֲרָיו",
        )

    def test_a_verse_opened_inside_the_phrase_after_a_paragraph_label_closes(self):
        from opensiddur.importer.sefaria.align import Pair
        from opensiddur.importer.sefaria.conditions import Conditions, RubricCondition

        table = Conditions(
            rubrics=(
                RubricCondition(
                    re.compile("^On Sunday:"), {"day-of-week": {"hebrew-day": 1}}
                ),
            )
        )

        def pair(i, he, en):
            return Pair(i, i, parse_segment(he), parse_segment(en))

        # The label governs the paragraph after it; writing the next closes its conditional.
        block = TextBlock(
            None,
            [
                pair(1, "<b>פְּתִיחָה</b> אַחַת", "Opening"),
                Pair(None, 2, (), parse_segment("On Sunday:"), paragraph_label=True),
                pair(2, "אַחַת שְׁתַּיִם", "one two"),
                pair(3, "שָׁלֹשׁ: אַרְבַּע חָמֵשׁ:", "three. four five."),
                pair(4, "וְעוֹד דָּבָר", "and more"),
            ],
        )
        first, second = T + "bible:x/1/1", T + "bible:x/1/2"
        xml = text_body(
            T + "prayer:x",
            block,
            [1, 2, 3, 4],
            "he",
            Notes("note"),
            (),
            {(1, 0): first, (2, 1): second},
            {},
            table,
        )
        text = re.sub(r'<tei:milestone unit="verse" corresp="[^"]*"/>', "[", xml)
        text = re.sub(
            r"<j:endConditional[^>]*/>",
            "}",
            re.sub(r'<tei:milestone unit="verse"/>', "]", text),
        )
        text = " ".join(
            re.sub(
                r"<[^>]*>", "", re.sub(r"<j:conditional.*?</j:conditional>", "{", text)
            ).split()
        )
        self.assertEqual(text, "פְּתִיחָה אַחַת { [ אַחַת שְׁתַּיִם ] } שָׁלֹשׁ: [אַרְבַּע חָמֵשׁ: ] וְעוֹד דָּבָר")

    def test_a_rubric_inside_a_passage_through_ends_does_not_end_it(self):
        from opensiddur.importer.sefaria.align import Pair
        from opensiddur.importer.sefaria.conditions import Conditions, RubricCondition

        def pair(i, he, en):
            return Pair(i, i, parse_segment(he), parse_segment(en))

        # Lecha Dodi: the festivals skip the stanzas to ימין ושמאל, "Refrain:" rubrics among them
        yom_tov = {"none": [{"holiday-aggregate": {"yom-tov": True}}]}
        block = TextBlock(
            None,
            [
                pair(1, "<b>לְכָה דוֹדִי</b> לִקְרַאת כַּלָּה", "Come my Beloved"),
                Pair(
                    None,
                    2,
                    (),
                    parse_segment("<small>On Yom Tov skip to יָמִין וּשְׂמֹאל</small>"),
                ),
                pair(2, "מִקְדַּשׁ מֶלֶךְ עִיר מְלוּכָה", "Sanctuary of the King"),
                Pair(None, 4, (), parse_segment("<small>Refrain:</small>")),
                pair(3, "לְכָה דוֹדִי לִקְרַאת כַּלָּה", "Come my Beloved"),
                pair(4, "יָמִין וּשְׂמֹאל תִּפְרוֹצִי", "Right and left"),
            ],
        )
        for through, closes_after in ((words("לכה דודי לקראת כלה"), 3), ((), 2)):
            with self.subTest(through=through):
                table = Conditions(
                    rubrics=(
                        RubricCondition(
                            re.compile("^On Yom Tov skip to"),
                            yom_tov,
                            through=tuple(through),
                        ),
                    )
                )
                # (the English document: the Hebrew prints no rubric where the English does)
                xml = text_body(
                    T + "poem:x",
                    block,
                    [1, 2, 3, 4],
                    "en",
                    Notes("note"),
                    (),
                    None,
                    None,
                    table,
                )
                text = re.sub(
                    r"<j:endConditional[^>]*/>",
                    "}",
                    re.sub(r"<j:conditional.*?</j:conditional>", "{", xml),
                )
                text = " ".join(re.sub(r"<[^>]*>", "", text).split())
                # with ``through``, "Refrain:" and the refrain are inside the passage; without it,
                # the rubric ends the passage (and the refrain is said on Yom Tov)
                expected = {
                    3: "Come my Beloved { Sanctuary of the King Refrain: Come my Beloved } Right and left",
                    2: "Come my Beloved { Sanctuary of the King } Refrain: Come my Beloved Right and left",
                }
                self.assertEqual(text, expected[closes_after])

    def _parenthesized_marks(self, phrase, verses):
        from opensiddur.importer.sefaria.align import Pair
        from opensiddur.importer.sefaria.conditions import Conditions, RubricCondition

        table = Conditions(
            rubrics=(
                RubricCondition(
                    re.compile("^On Sunday:"), {"day-of-week": {"hebrew-day": 1}}
                ),
            )
        )

        def pair(i, he, en):
            return Pair(i, i, parse_segment(he), parse_segment(en))

        # the label's conditional governs the passage in parentheses, and closes at its ")"
        block = TextBlock(
            None,
            [
                pair(1, "<b>פְּתִיחָה</b> אַחַת", "Opening"),
                Pair(None, 2, (), parse_segment("On Sunday:"), paragraph_label=True),
                pair(2, phrase, "(one two three four)"),
                pair(3, "וְעוֹד דָּבָר", "and more"),
            ],
        )
        xml = text_body(
            T + "prayer:x", block, [1, 2, 3], "he", Notes("note"), (), verses, {}, table
        )
        text = re.sub(r'<tei:milestone unit="verse" corresp="[^"]*"/>', "[", xml)
        text = re.sub(
            r"<j:endConditional[^>]*/>",
            "}",
            re.sub(r'<tei:milestone unit="verse"/>', "]", text),
        )
        return " ".join(
            re.sub(
                r"<[^>]*>", "", re.sub(r"<j:conditional.*?</j:conditional>", "{", text)
            ).split()
        )

    def test_a_verse_ended_inside_a_parenthesized_phrase_is_not_ended_again(self):
        text = self._parenthesized_marks(
            "(אַחַת שְׁתַּיִם שָׁלֹשׁ: אַרְבַּע)", {(1, 0): T + "bible:x/1/1"}
        )
        self.assertEqual(text.count("]"), 1, text)

    def test_a_verse_opened_inside_a_parenthesized_phrase_closes_with_its_conditional(
        self,
    ):
        text = self._parenthesized_marks(
            "(אַחַת שְׁתַּיִם: שָׁלֹשׁ אַרְבַּע)", {(1, 1): T + "bible:x/1/2"}
        )
        self.assertEqual(text.count("["), text.count("]"), text)
        self.assertLess(text.index("]"), text.index("}"), text)

    def test_a_part_of_a_gated_text_is_gated(self):
        from opensiddur.importer.sefaria.tei_builder import _text_gate

        gates = {T + "prayer:amidah/attah_chonantanu": "gate"}
        self.assertEqual(
            _text_gate(gates, T + "prayer:amidah/attah_chonantanu/text"), "gate"
        )
        self.assertIsNone(_text_gate(gates, T + "prayer:amidah"))

    def test_sentences_are_aligned_by_length(self):
        # the second Hebrew sentence is two in English
        self.assertEqual(
            align_sentences([10, 10, 10], [11, 5, 5, 10]),
            [(0, 1, 0, 1), (1, 2, 1, 3), (2, 3, 3, 4)],
        )

    def test_an_english_cut_falls_where_the_aligned_sentences_meet(self):
        hebrew = ["אבגד הוזח טיכל:", "מנסע פצקר שתאב:", "גדהו זחטי כלמנ:"]
        english = "Aaaa bbbb cccc dddd. Ee ff. Gg hh. Iiii jjjj kkkk llll mmmm nnnn oooo pppp."
        # (by share of the whole, the cut before the third verse would fall inside its English)
        self.assertEqual(
            _insert_cuts(english, [(6, 9, "|")], "en", hebrew),
            "Aaaa bbbb cccc dddd. Ee ff. Gg hh. |Iiii jjjj kkkk llll mmmm nnnn oooo pppp.",
        )
        self.assertNotEqual(
            _insert_cuts(english, [(6, 9, "|")], "en"),
            "Aaaa bbbb cccc dddd. Ee ff. Gg hh. |Iiii jjjj kkkk llll mmmm nnnn oooo pppp.",
        )

    def test_a_phrase_opening_with_a_space_in_markup_is_cut_at_its_word(self):
        xml = '<tei:hi rend="small"> אַחַת שְׁתַּיִם: שָׁלֹשׁ</tei:hi>'
        self.assertEqual(
            _insert_cuts(xml, [(2, 3, "|")], "he"), xml.replace("שָׁלֹשׁ", "|שָׁלֹשׁ")
        )

    def test_a_correction_before_a_cut_counts_once(self):
        xml = (
            "אַחַת <tei:choice><tei:sic>שְׁתַּיִם שָׁלֹשׁ</tei:sic><tei:corr>שְׁתַּיִם:</tei:corr></tei:choice> "
            "אַרְבַּע"
        )
        self.assertEqual(
            _insert_cuts(xml, [(2, 3, "|")], "he"), xml.replace(" אַרְבַּע", " |אַרְבַּע")
        )

    def test_a_footnote_in_a_heading_is_kept(self):
        (block,) = blocks(
            [
                (
                    "<b>אבות</b>",
                    '<b>FOREFATHERS</b><sup class="footnote-marker">1</sup><i class="footnote">The first.</i>',
                ),
                ("<b>בָּרוּךְ</b> אַתָּה", "Blessed"),
            ]
        )
        notes = Notes("note")
        en = parse(text_body(T + "prayer:amidah/avot", block, [1], "en", notes))
        self.assertEqual(
            en.xpath("//tei:head/tei:anchor/@xml:id", namespaces=NS), ["note_1"]
        )
        self.assertEqual(len(notes.entries), 1)

    def test_hebrew_is_decomposed_and_bold_dropped(self):
        out = render(parse_segment("<b>שָׁ</b>"), "he", None)
        self.assertNotIn("<", out)
        self.assertEqual(
            out, to_nfkd("\u05e9\u05c1\u05b8")
        )  # shin, shin dot, qamatz, reordered


class TestVariantParts(unittest.TestCase):
    """A document carries a URN once: a verse the text marks, which variants also name among
    their own words, is marked once."""

    def test_a_verse_is_marked_once(self):
        (block,) = blocks(
            [
                ("<b>שְׁמַע יִשְׂרָאֵל</b> יְהֹוָה אֱלֹהֵֽינוּ יְהֹוָה אֶחָד:", "Hear, Israel"),
                ("בָּרוּךְ שֵׁם כְּבוֹד מַלְכוּתוֹ", "Blessed"),
            ]
        )
        (lined,) = blocks(
            [
                ("<b>שְׁמַע יִשְׂרָאֵל</b> יְהֹוָה אֱלֹהֵֽינוּ", "Hear, Israel"),
                ("יְהֹוָה אֶחָד:", "is One"),
                ("בָּרוּךְ שֵׁם כְּבוֹד מַלְכוּתוֹ", "Blessed"),
            ]
        )
        verse = T + "bible:deuteronomy/6/4"
        variants = tuple(
            VariantPrinting(name, lined, [n, n + 1, 2], {n: verse})
            for name, n in (("a", 3), ("b", 5))
        )
        he = parse(
            text_body(
                T + "prayer:shema",
                block,
                [1, 2],
                "he",
                Notes("note"),
                variants,
                {(0, 0): verse},
            )
        )
        self.assertEqual(
            he.xpath(f"count(//tei:milestone[@corresp='{verse}'])", namespaces=NS), 1
        )

    def test_a_part_ends_where_a_part_already_marked_begins(self):
        (block,) = blocks(
            [
                ("<b>שְׁמַע יִשְׂרָאֵל</b> יְהֹוָה אֱלֹהֵֽינוּ יְהֹוָה אֶחָד:", "Hear, Israel"),
                ("וְאָהַבְתָּ", "And you shall love"),
            ]
        )
        (passage,) = blocks(
            [
                ("<b>שְׁמַע יִשְׂרָאֵל</b> יְהֹוָה אֱלֹהֵֽינוּ יְהֹוָה אֶחָד:", "Hear, Israel"),
                ("בָּרוּךְ שֵׁם כְּבוֹד מַלְכוּתוֹ", "Blessed"),
                ("שְׁמַע יִשְׂרָאֵל שֵׁנִית", "Hear again"),
                ("וְאָהַבְתָּ", "And you shall love"),
            ]
        )
        verse, blessed = T + "bible:deuteronomy/6/4", T + "prayer:barukh_shem"
        variant = VariantPrinting("a", passage, [1, 3, 4, 2], {3: blessed, 4: verse})
        he = parse(
            text_body(
                T + "prayer:shema",
                block,
                [1, 2],
                "he",
                Notes("note"),
                (variant,),
                {(0, 0): verse},
            )
        )
        # The passage's own part ends before the verse already marked: an empty milestone.
        inside = he.xpath(
            "//j:conditional/following-sibling::*[following-sibling::j:endConditional]"
            "[self::tei:milestone]",
            namespaces=NS,
        )
        marks = [
            (m.get("unit"), m.get("corresp"))
            for m in inside
            if m.get("unit") == "prayer" or m.get("corresp")
        ]
        self.assertEqual(
            marks[:4],
            [
                ("prayer", blessed),
                ("phrase", T + "metsudah:shema/3"),
                ("prayer", None),
                ("phrase", T + "metsudah:shema/4"),
            ],
        )

    def test_a_verse_ended_before_a_variants_own_words_closes_before_them(self):
        # the Shabbat Shema: Deuteronomy 11:21, the bedtime printing's own third paragraph, then
        # the services' Numbers 15:37
        (block,) = blocks(
            [("לְמַעַן יִרְבּוּ יְמֵיכֶם:", "That your days"), ("וַיֹּאמֶר יְהֹוָה:", "And God said")]
        )
        (later,) = blocks(
            [
                ("לְמַעַן יִרְבּוּ יְמֵיכֶם:", "That your days"),
                ("וַיֹּאמֶר יְהֹוָה אֶל משֶׁה אֱמֶת:", "And God said, true"),
            ]
        )
        first, second = T + "bible:deuteronomy/11/21", T + "bible:numbers/15/37"
        variant = VariantPrinting("bedtime", later, [1, 3])
        he = parse(
            text_body(
                T + "prayer:shema",
                block,
                [1, 2],
                "he",
                Notes("note"),
                (variant,),
                {(0, 0): first, (1, 0): second},
                {first: 3, second: 2},
            )
        )
        self.assertEqual(
            he.xpath(f"count(//tei:milestone[@corresp='{second}'])", namespaces=NS), 1
        )
        self.assertEqual(
            len(
                he.xpath(
                    f"//tei:milestone[@corresp='{first}']/following-sibling::tei:milestone"
                    "[@unit='verse'][1][not(@corresp)][following-sibling::j:conditional]",
                    namespaces=NS,
                )
            ),
            1,
        )

    def test_a_verse_opening_a_phrase_variants_leave_out_opens_inside_its_conditional(
        self,
    ):
        # the services' Numbers 15:37, which the bedtime Shema prints in its own words
        (block,) = blocks(
            [("לְמַעַן יִרְבּוּ יְמֵיכֶם:", "That your days"), ("וַיֹּאמֶר יְהֹוָה:", "And God said")]
        )
        (later,) = blocks(
            [
                ("לְמַעַן יִרְבּוּ יְמֵיכֶם:", "That your days"),
                ("וַיֹּאמֶר יְהֹוָה אֶל משֶׁה אֱמֶת:", "And God said, true"),
            ]
        )
        first, second = T + "bible:deuteronomy/11/21", T + "bible:numbers/15/37"
        variant = VariantPrinting("bedtime", later, [1, 3])
        for lang in ("he", "en"):
            body = parse(
                text_body(
                    T + "prayer:shema",
                    block,
                    [1, 2],
                    lang,
                    Notes("note"),
                    (variant,),
                    {(0, 0): first, (1, 0): second},
                    {first: 3, second: 2},
                )
            )
            (opening,) = body.xpath(
                f"//tei:milestone[@corresp='{second}']", namespaces=NS
            )
            (before,) = opening.xpath("preceding-sibling::j:*[1]", namespaces=NS)
            self.assertEqual(
                (
                    etree.QName(before).localname,
                    before.xpath("string(.//tei:binary/@value)", namespaces=NS),
                ),
                ("conditional", "false"),
            )

    def test_a_verse_spanning_phrases_variants_all_leave_out_opens_and_closes_inside_them(
        self,
    ):
        # the Amidah's Psalm 19:15, three phrases the evening printing has none of: were the verse
        # opened before the first conditional, the evening text would hold an empty verse scope
        (block,) = blocks(
            [
                ("בַּשָּׁלוֹם:", "with peace"),
                ("יִהְיוּ לְרָצוֹן", "May they be"),
                ("אִמְרֵי פִי וְהֶגְיוֹן לִבִּי", "the words"),
                ("לְפָנֶיךָ יְהֹוָה צוּרִי וְגוֹאֲלִי:", "before You"),
            ]
        )
        (evening,) = blocks([("בַּשָּׁלוֹם:", "with peace")])
        verse = T + "bible:psalms/19/15"
        variant = VariantPrinting("evening", evening, [1])
        for lang in ("he", "en"):
            body = parse(
                text_body(
                    T + "prayer:amidah/shalom",
                    block,
                    [1, 2, 3, 4],
                    lang,
                    Notes("note"),
                    (variant,),
                    {(1, 0): verse},
                    {verse: 10},
                )
            )
            (opening,) = body.xpath(
                f"//tei:milestone[@corresp='{verse}']", namespaces=NS
            )
            self.assertEqual(
                opening.xpath("local-name(preceding-sibling::j:*[1])", namespaces=NS),
                "conditional",
            )
            (closing,) = opening.xpath(
                "following-sibling::tei:milestone[@unit='verse'][1][not(@corresp)]",
                namespaces=NS,
            )
            self.assertEqual(
                closing.xpath("local-name(following-sibling::j:*[1])", namespaces=NS),
                "endConditional",
            )

    def test_a_verse_opening_before_a_conditional_follows_the_phrase_before_it(self):
        # the verse runs on past the phrase the variant leaves out: it opens before the conditional,
        # and after the phrase before has ended, not inside it
        (block,) = blocks(
            [
                ("בַּשָּׁלוֹם:", "with peace"),
                ("יִהְיוּ לְרָצוֹן", "May they be"),
                ("אִמְרֵי פִי וְהֶגְיוֹן לִבִּי לְפָנֶיךָ יְהֹוָה צוּרִי וְגוֹאֲלִי:", "the words"),
            ]
        )
        (evening,) = blocks(
            [
                ("בַּשָּׁלוֹם:", "with peace"),
                ("אִמְרֵי פִי וְהֶגְיוֹן לִבִּי לְפָנֶיךָ יְהֹוָה צוּרִי וְגוֹאֲלִי:", "the words"),
            ]
        )
        verse = T + "bible:psalms/19/15"
        variant = VariantPrinting("evening", evening, [1, 3])
        body = parse(
            text_body(
                T + "prayer:amidah/shalom",
                block,
                [1, 2, 3],
                "he",
                Notes("note"),
                (variant,),
                {(1, 0): verse},
                {verse: 10},
            )
        )
        (opening,) = body.xpath(f"//tei:milestone[@corresp='{verse}']", namespaces=NS)
        (before,) = opening.xpath("preceding-sibling::*[1]", namespaces=NS)
        self.assertEqual((before.get("unit"), before.get("corresp")), ("phrase", None))
        self.assertEqual(
            opening.xpath("local-name(following-sibling::*[1])", namespaces=NS),
            "conditional",
        )

    def test_a_verse_running_on_past_a_phrase_variants_leave_out_opens_before_it(self):
        # the weekday Ashrei: Psalm 145:11 opens in words Uva Letziyyon's printing lines otherwise,
        # and runs on into a phrase every printing has
        (block,) = blocks(
            [
                ("כְּבוֹד מַלְכוּתְךָ", "The glory"),
                ("יֹאמֵרוּ", "they say"),
                ("וּגְבוּרָתְךָ יְדַבֵּרוּ:", "and your might"),
            ]
        )
        (later,) = blocks(
            [
                ("כְּבוֹד מַלְכוּתְךָ יֹאמֵרוּ", "The glory they say"),
                ("וּגְבוּרָתְךָ יְדַבֵּרוּ:", "and your might"),
            ]
        )
        verse = T + "bible:psalms/145/11"
        variant = VariantPrinting("uva", later, [4, 3])
        for lang in ("he", "en"):
            body = parse(
                text_body(
                    T + "prayer:ashrei",
                    block,
                    [1, 2, 3],
                    lang,
                    Notes("note"),
                    (variant,),
                    {(0, 0): verse},
                    {verse: 5},
                )
            )
            (opening,) = body.xpath(
                f"//tei:milestone[@corresp='{verse}']", namespaces=NS
            )
            # (not inside a conditional: the nearest one before it is closed)
            self.assertNotEqual(
                opening.xpath("local-name(preceding-sibling::j:*[1])", namespaces=NS),
                "conditional",
            )

    def test_a_verse_opens_before_the_variants_words_that_stand_for_its_phrases(self):
        # the weekday Ashrei: Uva Letziyyon's printing lines כְּבוֹד מַלְכוּתְךָ יֹאמֵרוּ as one phrase
        # where the first printing has two; Psalm 145:11 opens before its words, so that its
        # printing's scope holds the verse's first half too
        (block,) = blocks(
            [
                ("וַחֲסִידֶיךָ יְבָרְכוּכָה:", "bless You"),
                ("כְּבוֹד מַלְכוּתְךָ", "The glory"),
                ("יֹאמֵרוּ", "they say"),
                ("וּגְבוּרָתְךָ יְדַבֵּרוּ:", "and your might"),
            ]
        )
        (later,) = blocks(
            [
                ("וַחֲסִידֶיךָ יְבָרְכוּכָה:", "bless You"),
                ("כְּבוֹד מַלְכוּתְךָ יֹאמֵרוּ", "The glory they say"),
                ("וּגְבוּרָתְךָ יְדַבֵּרוּ:", "and your might"),
            ]
        )
        before, verse = T + "bible:psalms/145/10", T + "bible:psalms/145/11"
        variant = VariantPrinting("uva", later, [1, 5, 4])
        for lang in ("he", "en"):
            body = parse(
                text_body(
                    T + "prayer:ashrei",
                    block,
                    [1, 2, 3, 4],
                    lang,
                    Notes("note"),
                    (variant,),
                    {(0, 0): before, (1, 0): verse},
                    {before: 2, verse: 5},
                )
            )
            (opening,) = body.xpath(
                f"//tei:milestone[@corresp='{verse}']", namespaces=NS
            )
            conditionals = opening.xpath(
                "following-sibling::j:conditional", namespaces=NS
            )
            self.assertEqual(
                [
                    c.xpath("string(.//tei:binary/@value)", namespaces=NS)
                    for c in conditionals
                ],
                ["true", "false", "false"],
            )
            self.assertEqual(
                opening.xpath("count(preceding-sibling::j:conditional)", namespaces=NS),
                0,
            )
            # the verse is marked once, and closes after the phrase every printing has
            self.assertEqual(
                body.xpath(
                    f"count(//tei:milestone[@corresp='{verse}'])", namespaces=NS
                ),
                1,
            )
            (closing,) = body.xpath(
                "//tei:milestone[@unit='verse'][not(@corresp)][last()]", namespaces=NS
            )
            self.assertEqual(
                closing.xpath(
                    "count(following-sibling::j:endConditional)", namespaces=NS
                ),
                0,
            )

    def test_a_variants_phrase_longer_than_the_verse_does_not_open_it_before_its_words(
        self,
    ):
        # Birkat Halevanah lines Psalm 150 as one phrase where the first printing has a phrase a
        # verse: were 150:1 opened before it, its scope would hold the whole psalm there
        (block,) = blocks(
            [("הַלְלוּיָהּ הַלְלוּ אֵל בְּקָדְשׁוֹ:", "Praise"), ("הַלְלוּהוּ בִגְבוּרֹתָיו:", "Praise Him")]
        )
        (later,) = blocks(
            [("הַלְלוּיָהּ הַלְלוּ אֵל בְּקָדְשׁוֹ: הַלְלוּהוּ בִגְבוּרֹתָיו:", "Praise; praise Him")]
        )
        first, second = T + "bible:psalms/150/1", T + "bible:psalms/150/2"
        variant = VariantPrinting("levanah", later, [3])
        body = parse(
            text_body(
                T + "poem:psalm_150",
                block,
                [1, 2],
                "he",
                Notes("note"),
                (variant,),
                {(0, 0): first, (1, 0): second},
                {first: 4, second: 2},
            )
        )
        (opening,) = body.xpath(f"//tei:milestone[@corresp='{first}']", namespaces=NS)
        self.assertEqual(
            opening.xpath(
                "string(preceding-sibling::j:conditional[1]//tei:binary/@value)",
                namespaces=NS,
            ),
            "false",
        )

    def test_a_verse_the_text_opens_with_opens_before_a_variants_words_set_first(self):
        # the Shema: Deuteronomy 6:4, which the baqqashot printing lines otherwise, before the first phrase
        (block,) = blocks(
            [("שְׁמַע יִשְׂרָאֵל", "Hear"), ("יְהֹוָה אֱלֹהֵינוּ יְהֹוָה אֶחָד:", "Adonoy is One")]
        )
        (later,) = blocks(
            [("שְׁמַע יִשְׂרָאֵל יְהֹוָה אֱלֹהֵינוּ", "Hear, Adonoy"), ("יְהֹוָה אֶחָד:", "is One")]
        )
        verse = T + "bible:deuteronomy/6/4"
        variant = VariantPrinting("baqqashot", later, [3, 4])
        body = parse(
            text_body(
                T + "prayer:shema",
                block,
                [1, 2],
                "he",
                Notes("note"),
                (variant,),
                {(0, 0): verse},
                {verse: 6},
            )
        )
        (opening,) = body.xpath(f"//tei:milestone[@corresp='{verse}']", namespaces=NS)
        self.assertEqual(
            opening.xpath("count(preceding-sibling::j:conditional)", namespaces=NS), 0
        )
        conditionals = opening.xpath("following-sibling::j:conditional", namespaces=NS)
        self.assertEqual(
            [
                c.xpath("string(.//tei:binary/@value)", namespaces=NS)
                for c in conditionals
            ],
            ["true", "false", "false"],
        )

    def test_a_variants_own_words_before_the_verse_are_written_before_it_opens(self):
        # the weekday Shema: the bedtime printing says אֵל מֶלֶךְ נֶאֱמָן before Deuteronomy 6:4, then
        # lines the verse otherwise; its three words are not the verse's, so the verse opens after
        # them, and every printing's scope still holds the whole verse and nothing else
        (block,) = blocks(
            [("שְׁמַע יִשְׂרָאֵל יְהֹוָה אֱלֹהֵינוּ", "Hear, Adonoy"), ("יְהֹוָה אֶחָד:", "is One")]
        )
        (shacharit,) = blocks(
            [("שְׁמַע יִשְׂרָאֵל", "Hear"), ("יְהֹוָה אֱלֹהֵינוּ", "Adonoy"), ("יְהֹוָה אֶחָד:", "is One")]
        )
        (bedtime,) = blocks(
            [
                ("אֵל מֶלֶךְ נֶאֱמָן:", "God, faithful King"),
                ("שְׁמַע יִשְׂרָאֵל", "Hear"),
                ("יְהֹוָה אֱלֹהֵינוּ", "Adonoy"),
                ("יְהֹוָה אֶחָד:", "is One"),
            ]
        )
        verse = T + "bible:deuteronomy/6/4"
        variants = (
            VariantPrinting("shacharit", shacharit, [3, 4, 2]),
            VariantPrinting(
                "bedtime",
                bedtime,
                [5, 6, 7, 2],
                {5: T + "prayer:torah_tzivvah/el_melekh_neeman"},
            ),
        )
        for lang in ("he", "en"):
            body = parse(
                text_body(
                    T + "prayer:shema",
                    block,
                    [1, 2],
                    lang,
                    Notes("note"),
                    variants,
                    {(0, 0): verse},
                    {verse: 6},
                )
            )
            self.assertEqual(
                body.xpath(
                    f"count(//tei:milestone[@corresp='{verse}'])", namespaces=NS
                ),
                1,
            )
            (opening,) = body.xpath(
                f"//tei:milestone[@corresp='{verse}']", namespaces=NS
            )
            # one conditional before it: the bedtime printing's own words, closed before the verse
            (before,) = opening.xpath("preceding-sibling::j:conditional", namespaces=NS)
            self.assertEqual(
                before.xpath("string(.//tei:f/@name)", namespaces=NS),
                T.replace("text:", "") + "condition:prayer:shema/bedtime",
            )
            self.assertEqual(
                opening.xpath(
                    "count(preceding-sibling::j:endConditional)", namespaces=NS
                ),
                1,
            )
            xml = etree.tostring(body, encoding="unicode")
            at = xml.index(f'corresp="{verse}"')
            own = "נֶאֱמָן" if lang == "he" else "faithful King"
            self.assertIn(own, xml[:at])
            self.assertNotIn(own, xml[at:])
            self.assertIn(T + "prayer:torah_tzivvah/el_melekh_neeman", xml[:at])
            # the verse words of every printing follow, and the verse closes after the last
            conditionals = opening.xpath(
                "following-sibling::j:conditional", namespaces=NS
            )
            self.assertEqual(
                [
                    c.xpath("string(.//tei:binary/@value)", namespaces=NS)
                    for c in conditionals
                ],
                ["true", "true", "false"],
            )
            (closing,) = body.xpath(
                "//tei:milestone[@unit='verse'][not(@corresp)]", namespaces=NS
            )
            self.assertEqual(
                closing.xpath("count(following-sibling::j:conditional)", namespaces=NS),
                0,
            )

    def test_a_variants_words_before_a_phrase_it_prints_are_written_before_the_verse_it_opens(
        self,
    ):
        # the Shabbat Shema: the bedtime printing's אֵל מֶלֶךְ נֶאֱמָן comes before the first phrase,
        # which it prints; the baqqashot printing lines the verse otherwise, and the verse opens
        # before its words -- after the bedtime's, which are not the verse's
        (block,) = blocks(
            [("שְׁמַע יִשְׂרָאֵל", "Hear"), ("יְהֹוָה אֱלֹהֵינוּ יְהֹוָה אֶחָד:", "Adonoy is One")]
        )
        (baqqashot,) = blocks(
            [("שְׁמַע יִשְׂרָאֵל יְהֹוָה אֱלֹהֵינוּ", "Hear, Adonoy"), ("יְהֹוָה אֶחָד:", "is One")]
        )
        (bedtime,) = blocks(
            [
                ("אֵל מֶלֶךְ נֶאֱמָן:", "God, faithful King"),
                ("שְׁמַע יִשְׂרָאֵל", "Hear"),
                ("יְהֹוָה אֱלֹהֵינוּ", "Adonoy"),
                ("יְהֹוָה אֶחָד:", "is One"),
            ]
        )
        verse = T + "bible:deuteronomy/6/4"
        variants = (
            VariantPrinting("baqqashot", baqqashot, [3, 4]),
            VariantPrinting("bedtime", bedtime, [5, 1, 6, 7]),
        )
        for lang in ("he", "en"):
            body = parse(
                text_body(
                    T + "prayer:shema",
                    block,
                    [1, 2],
                    lang,
                    Notes("note"),
                    variants,
                    {(0, 0): verse},
                    {verse: 6},
                )
            )
            self.assertEqual(
                body.xpath(
                    f"count(//tei:milestone[@corresp='{verse}'])", namespaces=NS
                ),
                1,
            )
            xml = etree.tostring(body, encoding="unicode")
            at = xml.index(f'corresp="{verse}"')
            own = "נֶאֱמָן" if lang == "he" else "faithful King"
            self.assertIn(own, xml[:at])
            self.assertNotIn(own, xml[at:])
            (opening,) = body.xpath(
                f"//tei:milestone[@corresp='{verse}']", namespaces=NS
            )
            self.assertEqual(
                opening.xpath("count(preceding-sibling::j:conditional)", namespaces=NS),
                1,
            )
            self.assertEqual(
                opening.xpath(
                    "string(following-sibling::j:conditional[1]//tei:f/@name)",
                    namespaces=NS,
                ),
                T.replace("text:", "") + "condition:prayer:shema/baqqashot",
            )

    def test_a_verse_runs_on_past_a_sof_pasuq_into_the_phrase_that_ends_it(self):
        # Psalm 146:10: the book sets a sof pasuq after לְדֹר וָדֹר, and הַלְלוּיָהּ as a phrase of its own
        (block,) = blocks(
            [
                ("יִמְלֹךְ יְהֹוָה לְעוֹלָם", "Adonoy will reign"),
                ("אֱלֹהַיִךְ צִיּוֹן לְדֹר וָדֹר:", "your God"),
                ("הַלְלוּיָהּ:", "Praise God"),
                ("וְאַתָּה קָדוֹשׁ", "You are holy"),
            ]
        )
        verse = T + "bible:psalms/146/10"
        text = words("יִמְלֹךְ יְהֹוָה לְעוֹלָם אֱלֹהַיִךְ צִיּוֹן לְדֹר וָדֹר הַלְלוּ־יָהּ")
        for lang in ("he", "en"):
            body = parse(
                text_body(
                    T + "prayer:qedushah",
                    block,
                    [1, 2, 3, 4],
                    lang,
                    Notes("note"),
                    verses={(0, 0): verse},
                    verse_lengths={verse: len(text)},
                    verse_texts={verse: text},
                )
            )
            (closing,) = body.xpath(
                "//tei:milestone[@unit='verse'][not(@corresp)]", namespaces=NS
            )
            self.assertEqual(
                closing.xpath(
                    "string(preceding-sibling::tei:milestone[@corresp][1]/@corresp)",
                    namespaces=NS,
                ),
                T + "metsudah:qedushah/3",
            )
            # without the verse's words, the sof pasuq near its length ends it
            body = parse(
                text_body(
                    T + "prayer:qedushah",
                    block,
                    [1, 2, 3, 4],
                    lang,
                    Notes("note"),
                    verses={(0, 0): verse},
                    verse_lengths={verse: len(text)},
                )
            )
            (closing,) = body.xpath(
                "//tei:milestone[@unit='verse'][not(@corresp)]", namespaces=NS
            )
            self.assertEqual(
                closing.xpath(
                    "string(preceding-sibling::tei:milestone[@corresp][1]/@corresp)",
                    namespaces=NS,
                ),
                T + "metsudah:qedushah/2",
            )


class TestConditionScopes(unittest.TestCase):
    """How far a condition reaches inside a text, and where its parts go."""

    URN = T + "prayer:amidah/gevurot"

    def body(self, segments, numbers, lang):
        (block,) = blocks(segments)
        return parse(
            text_body(
                self.URN, block, numbers, lang, Notes("note"), conditions=conditions()
            )
        )

    def test_an_inline_alternative_and_the_words_it_replaces_note_their_sources(self):
        from opensiddur.importer.sefaria.conditions import (
            Conditions,
            LabelCondition,
            Replacement,
        )
        from opensiddur.importer.util.incipit import words

        festive = {"holiday-aggregate": {"shabbat": True}}
        table = Conditions(
            inline=(LabelCondition(tuple(words("בשבת אומר")), festive),),
            replacements=(
                Replacement(
                    tuple(words("מִגְדּוֹל יְשׁוּעוֹת")),
                    tuple(words("מַגְדִּיל יְשׁוּעוֹת")),
                    source="II Samuel 22:51.",
                    replaces_source="Psalm 18:51.",
                ),
            ),
        )
        (block,) = blocks(
            [
                (
                    "<b>הָרַחֲמָן</b> מַגְדִּיל יְשׁוּעוֹת (<small>בשבת אומר:</small> מִגְדּוֹל יְשׁוּעוֹת) מַלְכּוֹ",
                    "x",
                )
            ]
        )
        he = parse(
            text_body(self.URN, block, [1], "he", Notes("note"), conditions=table)
        )
        notes = {
            n.xpath(
                "string(preceding-sibling::j:conditional[1]/@xml:id)", namespaces=NS
            ): n.text
            for n in he.xpath("//tei:note[@type='editorial']", namespaces=NS)
        }
        negated = he.xpath("string(//j:conditional[j:none]/@xml:id)", namespaces=NS)
        marked = he.xpath(
            "string(//j:conditional[@type='marked']/@xml:id)", namespaces=NS
        )
        self.assertEqual(notes, {negated: "Psalm 18:51.", marked: "II Samuel 22:51."})

    def test_an_unlabelled_alternative_in_small_type_takes_its_replacements_condition(
        self,
    ):
        segments = [
            (
                "<b>מָגֵן</b> אָבוֹת הָאֵל הַקָּדוֹשׁ <small>(הַמֶּלֶךְ הַקָּדוֹשׁ)</small> שֶׁאֵין כָּמוֹהוּ",
                "Shield",
            )
        ]
        he = self.body(segments, [1], "he")
        (marked,) = he.xpath("//j:conditional[@type='marked']", namespaces=NS)
        self.assertEqual(
            marked.xpath("tei:fs/tei:f/@name", namespaces=NS), ["aseret-ymei-tshuva"]
        )
        self.assertEqual(marked.xpath("tei:note", namespaces=NS), [])
        self.assertEqual(
            " ".join(
                marked.xpath(
                    "string(following-sibling::tei:hi[1])", namespaces=NS
                ).split()
            ),
            to_nfkd("הַמֶּלֶךְ הַקָּדוֹשׁ"),
        )
        (negated,) = he.xpath("//j:conditional[j:none]", namespaces=NS)
        self.assertEqual(negated.tail, to_nfkd("הָאֵל הַקָּדוֹשׁ"))
        # an alternative with no condition of its own is left as printed
        plain = [("<b>מָגֵן</b> אָבוֹת <small>(שֶׁאֵין כָּמוֹהוּ)</small>", "Shield")]
        self.assertEqual(
            self.body(plain, [1], "he").xpath("//j:conditional", namespaces=NS), []
        )

    def test_an_untranslated_alternative_takes_the_editors_english(self):
        from opensiddur.importer.sefaria.conditions import Conditions, Replacement
        from opensiddur.importer.util.incipit import words as incipit_words

        custom = {"practice": {"oseh-hashalom-aseret-ymei-tshuva": True}}
        table = Conditions(
            replacements=(
                Replacement(
                    tuple(incipit_words("בָּרוּךְ אַתָּה יְהֹוָה עֹשֶׂה הַשָּׁלוֹם")),
                    (),
                    custom,
                    english="Blessed are You, Adonoy, Who makes peace.",
                    english_note="Translated by the editors.",
                ),
            )
        )
        segments = [
            (
                "<b>בְּסֵפֶר</b> חַיִּים וּלְשָׁלוֹם: (בָּרוּךְ אַתָּה יְהֹוָה עֹשֶׂה הַשָּׁלוֹם:)",
                "In the book of life and peace.",
            )
        ]
        (block,) = blocks(segments)
        en = parse(
            text_body(self.URN, block, [1], "en", Notes("note"), conditions=table)
        )
        (marked,) = en.xpath("//j:conditional[@type='marked']", namespaces=NS)
        self.assertEqual(
            marked.xpath("tei:fs/tei:f/@name", namespaces=NS),
            ["oseh-hashalom-aseret-ymei-tshuva"],
        )
        (note,) = en.xpath("//tei:note[@type='editorial']", namespaces=NS)
        self.assertEqual(
            (note.text, note.tail),
            ("Translated by the editors.", "Blessed are You, Adonoy, Who makes peace."),
        )
        self.assertIn("In the book of life and peace.", "".join(en.itertext()))
        # ... not where the Hebrew does not print the alternative, nor in the Hebrew project
        (other,) = blocks([("<b>בְּסֵפֶר</b> חַיִּים וּלְשָׁלוֹם:", "In the book of life")])
        self.assertNotIn(
            "Who makes peace",
            text_body(self.URN, other, [1], "en", Notes("note"), conditions=table),
        )
        self.assertNotIn(
            "Who makes peace",
            text_body(self.URN, block, [1], "he", Notes("note"), conditions=table),
        )

    def test_an_untranslated_phrase_takes_the_english_the_table_gives(self):
        from opensiddur.importer.sefaria.conditions import Conditions, Translation
        from opensiddur.importer.util.incipit import words as incipit_words

        table = Conditions(
            translations=(
                Translation(
                    tuple(incipit_words("בָּרוּךְ אַתָּה יְהֹוָה הַמֶּלֶךְ הַקָּדוֹשׁ")),
                    "Blessed are You, the Holy King.",
                    "From elsewhere.",
                ),
            )
        )
        segments = [
            ("<b>לְדוֹר</b> וָדוֹר", "From generation"),
            ("בָּרוּךְ אַתָּה יְהֹוָה הַמֶּלֶךְ הַקָּדוֹשׁ:", ""),
        ]
        (block,) = blocks(segments)
        en = parse(
            text_body(self.URN, block, [1, 2], "en", Notes("note"), conditions=table)
        )
        (note,) = en.xpath("//tei:note[@type='editorial']", namespaces=NS)
        self.assertEqual(
            (note.text, note.tail.strip()),
            ("From elsewhere.", "Blessed are You, the Holy King."),
        )
        self.assertEqual(
            note.xpath(
                "preceding-sibling::tei:milestone[@unit='phrase'][1]/@corresp",
                namespaces=NS,
            ),
            [T + "metsudah:amidah/gevurot/2"],
        )
        # ... not where the English translates it, nor in the Hebrew project
        segments[1] = ("בָּרוּךְ אַתָּה יְהֹוָה הַמֶּלֶךְ הַקָּדוֹשׁ:", "Blessed are You, the King.")
        (block,) = blocks(segments)
        self.assertNotIn(
            "From elsewhere",
            text_body(self.URN, block, [1, 2], "en", Notes("note"), conditions=table),
        )
        self.assertNotIn(
            "From elsewhere",
            text_body(self.URN, block, [1, 2], "he", Notes("note"), conditions=table),
        )

    def test_replaced_words_that_open_the_next_phrase(self):
        # (בעשי"ת וּלְעֵלָּא מִכָּל) ends one phrase; the next opens with the words it replaces.
        segments = [
            ('<b>לְעֵלָּא</b> (בעשי"ת וּלְעֵלָּא מִכָּל)', "above"),
            ("מִן כָּל בִּרְכָתָא", "all the blessings"),
        ]
        he = self.body(segments, [1, 2], "he")
        (negated,) = he.xpath("//j:conditional[j:none]", namespaces=NS)
        self.assertEqual(
            negated.xpath("j:none/tei:fs/tei:f/@name", namespaces=NS),
            ["aseret-ymei-tshuva"],
        )
        # It is in the second phrase, around its opening words only.
        self.assertEqual(
            negated.xpath(
                "preceding-sibling::tei:milestone[@unit='phrase'][1]/@corresp",
                namespaces=NS,
            ),
            [T + "metsudah:amidah/gevurot/2"],
        )
        self.assertEqual(negated.tail, to_nfkd("מִן כָּל"))
        # Nor when the words it replaces were found before it in its own phrase.
        before = [('שָׁלוֹם (בעשי"ת הַשָּׁלוֹם)', "peace"), ("שָׁלוֹם עָלֵינוּ", "peace upon us")]
        negated = self.body(before, [1, 2], "he").xpath(
            "//j:conditional[j:none]", namespaces=NS
        )
        self.assertEqual(len(negated), 1)
        # Nothing carries past a phrase that does not open with them.
        segments[1] = ("בִּרְכָתָא", "blessings")
        self.assertEqual(
            self.body(segments, [1, 2], "he").xpath(
                "//j:conditional[j:none]", namespaces=NS
            ),
            [],
        )

    def test_a_rubric_leading_into_a_passage_stays_inside_it(self):
        segments = [
            ("<b>אַתָּה גִבּוֹר</b>", "You are mighty"),
            ("", "<small>During the Ten Days of Penitence add:</small>"),
            ("", "<small>Chazzan:</small>"),
            ("<small>מִי כָמוֹךָ</small>", "Who is like You"),
            ("", "<small>Congregation:</small>"),
            ("וְנֶאֱמָן אַתָּה", "And You are faithful"),
        ]
        en = self.body(segments, [1, 2, 3], "en")
        inside = en.xpath(
            "//tei:note[preceding-sibling::j:conditional][following-sibling::j:endConditional]",
            namespaces=NS,
        )
        self.assertEqual([n.xpath("string()") for n in inside], ["Chazzan:"])
        phrases = en.xpath(
            "//tei:milestone[@unit='phrase'][preceding-sibling::j:conditional]"
            "[following-sibling::j:endConditional]/@corresp",
            namespaces=NS,
        )
        self.assertEqual(phrases, [T + "metsudah:amidah/gevurot/2"])

    def test_a_passage_through_the_words_that_end_it(self):
        import re as _re

        from opensiddur.importer.sefaria.conditions import Conditions, RubricCondition
        from opensiddur.importer.util.incipit import words

        table = Conditions(
            rubrics=(
                RubricCondition(
                    _re.compile("^When the Chazzan repeats"),
                    {"recitation": {"repetition": True}},
                    through=tuple(words("בָּרוּךְ אֵל הַהוֹדָאוֹת")),
                ),
            )
        )
        segments = [
            ("<b>מוֹדִים</b> אֲנַחְנוּ לָךְ", "We thank You"),
            ("", "<small>When the Chazzan repeats:</small>"),
            ("מוֹדִים אֲנַחְנוּ לָךְ", "We thank You"),
            ("בָּרוּךְ אֵל", "Blessed is the Almighty"),
            ("הַהוֹדָאוֹת:", "of thanks"),
            ("וְעַל כֻּלָּם", "And for all these"),
        ]
        (block,) = blocks(segments)
        for lang in ("he", "en"):
            body = parse(
                text_body(
                    self.URN, block, [1, 2, 3, 4, 5], lang, Notes("n"), conditions=table
                )
            )
            inside = body.xpath(
                "//tei:milestone[@unit='phrase'][preceding-sibling::j:conditional]"
                "[following-sibling::j:endConditional]/@corresp",
                namespaces=NS,
            )
            self.assertEqual(
                [u.rsplit("/", 1)[-1] for u in inside], ["2", "3", "4"], lang
            )

    def test_a_footnote_on_a_condition_rubric_is_anchored_after_the_conditional(self):
        segments = [
            ("<b>אַתָּה גִבּוֹר</b>", "You are mighty"),
            (
                "",
                '<small>During the Ten Days add:</small><sup class="footnote-marker">1</sup>'
                '<i class="footnote">A note.</i>',
            ),
            ("מִי כָמוֹךָ", "Who is like You"),
        ]
        en = self.body(segments, [1, 2], "en")
        (anchor,) = en.xpath("//tei:anchor", namespaces=NS)
        self.assertEqual(
            anchor.xpath("local-name(preceding-sibling::*[1])"), "conditional"
        )
        self.assertEqual(en.xpath("//j:conditional/tei:anchor", namespaces=NS), [])


TABLE = None


def conditions():
    import re as _re

    from opensiddur.importer.sefaria.conditions import (
        Conditions,
        LabelCondition,
        Replacement,
        RubricCondition,
    )
    from opensiddur.importer.util.incipit import words

    aseret = {"holiday-aggregate": {"aseret-ymei-tshuva": True}}
    return Conditions(
        rubrics=(
            RubricCondition(_re.compile("^During the Ten Days"), aseret),
            RubricCondition(
                _re.compile("^On Sunday:"), {"day-of-week": {"hebrew-day": 1}}
            ),
            RubricCondition(
                _re.compile("^When the Chazzan repeats"),
                {"recitation": {"repetition": True}},
                section=True,
            ),
        ),
        labels=(
            LabelCondition(tuple(words('לר"ח')), {"holiday": {"rosh-hodesh": True}}),
        ),
        inline=(LabelCondition(tuple(words('בעשי"ת')), aseret),),
        replacements=(
            Replacement(tuple(words("הַשָּׁלוֹם")), tuple(words("שָׁלוֹם"))),
            Replacement(tuple(words("וּלְעֵלָּא מִכָּל")), tuple(words("מִן כָּל"))),
            Replacement(tuple(words("הַמֶּלֶךְ הַקָּדוֹשׁ")), tuple(words("הָאֵל הַקָּדוֹשׁ")), aseret),
        ),
    )


class TestConditions(unittest.TestCase):
    URN = T + "prayer:amidah/gevurot"
    SEGMENTS = [
        ("<b>אַתָּה גִבּוֹר</b> לְעוֹלָם", "You are mighty"),
        ("", "<small><i>During the Ten Days of Penitence add:</i></small>"),
        ("<small>מִי כָמוֹךָ אָב הָרַחֲמָן</small>", "Who is like You"),
        ("<small>זוֹכֵר יְצוּרָיו</small>", "Who remembers"),
        ("", "<small>If you forgot, see page 000.</small>"),
        ("וְנֶאֱמָן אַתָּה", "And You are faithful"),
    ]

    def body(self, segments, numbers, lang):
        (block,) = blocks(segments)
        return parse(
            text_body(
                self.URN, block, numbers, lang, Notes("note"), conditions=conditions()
            )
        )

    def test_a_condition_rubric_governs_the_phrases_to_the_next_rubric(self):
        for lang in ("he", "en"):
            body = self.body(self.SEGMENTS, [1, 2, 3, 4], lang)
            (conditional,) = body.xpath("//j:conditional", namespaces=NS)
            self.assertEqual(
                conditional.xpath("tei:fs/tei:f/@name", namespaces=NS),
                ["aseret-ymei-tshuva"],
            )
            inside = body.xpath(
                "//tei:milestone[@unit='phrase'][preceding-sibling::j:conditional]"
                "[following-sibling::j:endConditional]/@corresp",
                namespaces=NS,
            )
            self.assertEqual(
                inside,
                [T + "metsudah:amidah/gevurot/2", T + "metsudah:amidah/gevurot/3"],
            )
        en = self.body(self.SEGMENTS, [1, 2, 3, 4], "en")
        self.assertEqual(
            en.xpath("string(//j:conditional/tei:note)", namespaces=NS),
            "During the Ten Days of Penitence add:",
        )
        self.assertEqual(
            self.body(self.SEGMENTS, [1, 2, 3, 4], "he").xpath(
                "//j:conditional/tei:note", namespaces=NS
            ),
            [],
        )
        # The directive after the passage is not inside it.
        self.assertEqual(
            len(
                en.xpath(
                    "//tei:note[@type='instruction'][preceding::j:endConditional]",
                    namespaces=NS,
                )
            ),
            1,
        )

    def test_the_phrase_a_passage_is_said_instead_of_is_conditional_on_the_opposite(
        self,
    ):
        from opensiddur.importer.sefaria.conditions import Conditions, RubricCondition
        from opensiddur.importer.util.incipit import words as incipit_words

        festive = {
            "any": [
                {"holiday-aggregate": {"shabbat": True}},
                {"holiday-aggregate": {"yom-tov": True}},
            ]
        }
        table = Conditions(
            rubrics=(
                RubricCondition(
                    re.compile("^\\(?On Shabbos and Yom Tov say:"),
                    festive,
                    instead_of_previous=True,
                    through=tuple(incipit_words("מִגְדּוֹל יְשׁוּעוֹת מַלְכּוֹ")),
                    source="II Samuel 22:51.",
                    otherwise_source="Psalm 18:51.",
                ),
            )
        )

        def body(segments, lang="he"):
            (block,) = blocks(segments)
            xml = text_body(
                self.URN,
                block,
                list(range(1, len(block.phrases) + 1)),
                lang,
                Notes("note"),
                conditions=table,
            )
            xml = re.sub(
                r"<j:conditional[^>]*><j:none>.*?</j:none></j:conditional>",
                "{not ",
                xml,
            )
            xml = re.sub(r"<j:conditional.*?</j:conditional>", "{ ", xml)
            xml = re.sub(r"<j:endConditional[^>]*/>", "} ", xml)
            return " ".join(re.sub(r"<[^>]*>", " ", xml).split())

        # Grace on weekdays: מַגְדִּיל, then the rubric and מִגְדּוֹל; the words after are said every day
        weekday = [
            ("<b>הָרַחֲמָן</b> הוּא יְזַכֵּנוּ", "May"),
            ("מַגְדִּיל יְשׁוּעוֹת מַלְכּוֹ,", "He who gives"),
            ("", "(On Shabbos and Yom Tov say:"),
            ("מִגְדּוֹל יְשׁוּעוֹת", "A tower"),
            ("מַלְכּוֹ,", "to His king"),
            ("וְעֹשֶׂה חֶסֶד לִמְשִׁיחוֹ", "and shows"),
        ]
        # (each with the editors' note of its source)
        self.assertEqual(
            body(weekday),
            to_nfkd(
                "הָרַחֲמָן הוּא יְזַכֵּנוּ {not Psalm 18:51. מַגְדִּיל יְשׁוּעוֹת מַלְכּוֹ, } "
                "{ II Samuel 22:51. מִגְדּוֹל יְשׁוּעוֹת מַלְכּוֹ, } "
                "וְעֹשֶׂה חֶסֶד לִמְשִׁיחוֹ"
            ),
        )
        # ... and in English alike, by the Hebrew the phrases translate
        english = body(weekday, "en")
        self.assertIn("{not Psalm 18:51. He who gives } ", english)
        self.assertIn("{ II Samuel 22:51. A tower to His king } ", english)
        # ... the sources only where the passage is the one named (not the Haftarah's closing)
        haftarah = [
            ("<b>בָּרוּךְ</b> אַתָּה יְהֹוָה", "Blessed"),
            ("מְקַדֵּשׁ יִשְׂרָאֵל וְהַזְּמַנִּים:", "Sanctifier"),
            ("", "(On Shabbos and Yom Tov say:"),
            ("(מְקַדֵּשׁ הַשַּׁבָּת וְיִשְׂרָאֵל וְהַזְּמַנִּים:)", "(Sanctifier)"),
        ]
        self.assertNotIn("Samuel", body(haftarah))
        self.assertNotIn("Psalm", body(haftarah))
        self.assertIn("{not", body(haftarah))
        self.assertIn("{not Sanctifier }", body(haftarah, "en"))
        # ... but not a phrase before that does not end alike (the Shabbos volume prints מַגְדִּיל after)
        shabbat = [weekday[0], ("וּלְחַיֵּי הָעוֹלָם הַבָּא,", "and life"), *weekday[2:]]
        self.assertNotIn("{not", body(shabbat))

    def test_a_label_whose_english_rubric_says_how_far_it_governs_goes_so_far(self):
        # Grace in the Shabbos volume: <small>לסכות</small> beside "On Sukkos say:"
        from opensiddur.importer.sefaria.conditions import (
            Conditions,
            LabelCondition,
            RubricCondition,
        )
        from opensiddur.importer.util.incipit import words as incipit_words

        sukkot = {"holiday": {"sukkot": True}}
        table = Conditions(
            rubrics=(
                RubricCondition(
                    re.compile("^On Sukkos say:"),
                    sukkot,
                    through=tuple(incipit_words("סֻכַּת דָּוִד הַנּוֹפָלֶת")),
                ),
            ),
            labels=(LabelCondition(tuple(incipit_words("לסוכות")), sukkot),),
        )
        (block,) = blocks(
            [
                ("<b>הָרַחֲמָן</b> הוּא", "May"),
                ("<small>לסכות</small>", "<small>On Sukkos say:</small>"),
                ("הָרַחֲמָן הוּא יָקִים לָנוּ", "raise up"),
                ("אֶת סֻכַּת דָּוִד הַנּוֹפָלֶת:", "the Tabernacle"),
                ("הָרַחֲמָן הוּא יְזַכֵּנוּ", "make us worthy"),
            ]
        )
        he = parse(
            text_body(
                self.URN, block, [1, 2, 3, 4], "he", Notes("note"), conditions=table
            )
        )
        after = he.xpath(
            "//tei:milestone[@unit='phrase'][@corresp][preceding-sibling::j:endConditional]/@corresp",
            namespaces=NS,
        )
        self.assertEqual([a.rsplit("/", 1)[-1] for a in after], ["4"])
        self.assertEqual(
            he.xpath("string(//j:conditional/tei:note)", namespaces=NS), "לסכות"
        )

    def test_a_parenthesized_passage_ends_where_its_parenthesis_closes(self):
        segments = [
            ("<b>אַתָּה גִבּוֹר</b> לְעוֹלָם", "x"),
            ("", "<small>During the Ten Days add:</small>"),
            ("(מִי כָמוֹךָ)", "y"),
            ("וְנֶאֱמָן אַתָּה", "z"),
        ]
        he = self.body(segments, [1, 2, 3], "he")
        after = he.xpath(
            "//tei:milestone[@unit='phrase'][preceding-sibling::j:endConditional]/@corresp",
            namespaces=NS,
        )
        self.assertEqual(after, [T + "metsudah:amidah/gevurot/3"])

    def test_a_labelled_phrase_is_conditional_its_label_the_note(self):
        segments = [
            ("<b>יַעֲלֶה</b> וְיָבֹא", "May it rise"),
            ('<small>לְר"ח:</small> רֹאשׁ הַחֹדֶשׁ הַזֶּה', "this Rosh Chodesh"),
        ]
        he = self.body(segments, [1, 2], "he")
        self.assertEqual(
            he.xpath("string(//j:conditional/tei:note)", namespaces=NS),
            'לְר"ח:'.replace("ְ", "ְ"),
        )
        self.assertEqual(
            he.xpath("//j:conditional/tei:fs/tei:f/@name", namespaces=NS),
            ["rosh-hodesh"],
        )
        # The label is not printed again before the phrase.
        self.assertEqual(len(he.xpath("//tei:note", namespaces=NS)), 1)

    def test_the_english_instruction_of_a_labelled_phrase_is_its_note(self):
        segments = [
            ("<b>יַעֲלֶה</b> וְיָבֹא", "May it rise"),
            (
                '<small>לְר"ח:</small> רֹאשׁ הַחֹדֶשׁ הַזֶּה',
                "<i>On Rosh Chodesh:</i> this Rosh Chodesh",
            ),
            ("<small>לְפֶסַח:</small> חַג הַמַּצּוֹת הַזֶּה", "the <i>Festival of Matzos</i>"),
        ]
        en = self.body(segments, [1, 2, 3], "en")
        self.assertEqual(
            en.xpath("string(//j:conditional/tei:note)", namespaces=NS),
            "On Rosh Chodesh:",
        )
        text = "".join(en.itertext())
        self.assertEqual(text.count("On Rosh Chodesh:"), 1)
        self.assertIn("Festival of Matzos", text)

    def test_a_label_on_a_line_of_its_own_conditions_the_words_after_it(self):
        segments = [
            ("<b>וְאֶת</b> מוּסַף", "And the Musaf-offering of"),
            ('<small>לר"ח</small>', "<small>On Rosh Chodesh:</small>"),
            ("רֹאשׁ הַחֹדֶשׁ הַזֶּה", "this Rosh Chodesh"),
        ]
        for lang in ("he", "en"):
            body = self.body(segments, [1, 2], lang)
            self.assertEqual(
                body.xpath("//j:conditional/tei:fs/tei:f/@name", namespaces=NS),
                ["rosh-hodesh"],
            )
            self.assertEqual(
                body.xpath("string(//j:conditional/tei:note)", namespaces=NS).strip(),
                {"he": 'לר"ח', "en": "On Rosh Chodesh:"}[lang],
            )

    def test_an_inline_alternative_and_the_words_it_replaces(self):
        segments = [
            ('<b>עֹשֶׂה</b> (בעשי"ת הַשָּׁלוֹם) שָׁלוֹם בִּמְרוֹמָיו', "He Who makes peace"),
            ('לְעֵלָּא (<small>בעשי"ת</small> וּלְעֵלָּא מִכָּל) מִן־כָּל בִּרְכָתָא', "above"),
        ]
        he = self.body(segments, [1, 2], "he")
        marked = he.xpath("//j:conditional[@type='marked']", namespaces=NS)
        self.assertEqual(len(marked), 2)
        self.assertEqual(
            [m.xpath("string(tei:note)", namespaces=NS) for m in marked],
            ['בעשי"ת', 'בעשי"ת'],
        )
        negated = he.xpath("//j:conditional[j:none]", namespaces=NS)
        self.assertEqual(len(negated), 2)
        text = "".join(he.itertext())
        self.assertIn(to_nfkd("הַשָּׁלוֹם"), text)
        self.assertNotIn("(", text)

    def test_conditionals_nest_with_a_variants(self):
        from opensiddur.importer.sefaria.tei_builder import VariantPrinting

        (block,) = blocks(self.SEGMENTS)
        (later,) = blocks(self.SEGMENTS[:3] + self.SEGMENTS[4:])
        variant = VariantPrinting("musaf", later, [1, 2, 4])
        he = text_body(
            self.URN,
            block,
            [1, 2, 3, 4],
            "he",
            Notes("note"),
            (variant,),
            conditions=conditions(),
        )
        order = [
            (
                e.tag.split("}")[1],
                e.get("{http://www.w3.org/XML/1998/namespace}id") or e.get("target"),
            )
            for e in parse(he).iter()
            if e.tag.endswith(("}conditional", "}endConditional"))
        ]
        stack = []
        for kind, ident in order:
            if kind == "conditional":
                stack.append(ident)
            else:
                self.assertEqual("#" + stack.pop(), ident)
        self.assertEqual(stack, [])


def assert_nested(test, xml):
    stack = []
    for e in parse(xml).iter():
        if e.tag.endswith("}conditional"):
            stack.append("#" + e.get("{http://www.w3.org/XML/1998/namespace}id"))
        elif e.tag.endswith("}endConditional"):
            test.assertEqual(stack.pop(), e.get("target"))
    test.assertEqual(stack, [])


class TestNestingAndMarkup(unittest.TestCase):
    URN = T + "prayer:x"

    def test_a_parenthesis_closing_in_a_phrase_a_variant_leaves_out(self):
        from opensiddur.importer.sefaria.tei_builder import VariantPrinting

        segments = [
            ("<b>אַתָּה</b> גִבּוֹר", "a"),
            ("", "<small>During the Ten Days add:</small>"),
            ("(מִי כָמוֹךָ", "b"),
            ("זוֹכֵר יְצוּרָיו)", "c"),
            ("וְנֶאֱמָן אַתָּה", "d"),
        ]
        (block,) = blocks(segments)
        (later,) = blocks(segments[:3] + segments[4:])
        variant = VariantPrinting("v", later, [1, 2, 4])
        for lang in ("he", "en"):
            assert_nested(
                self,
                text_body(
                    self.URN,
                    block,
                    [1, 2, 3, 4],
                    lang,
                    Notes("n"),
                    (variant,),
                    conditions=conditions(),
                ),
            )

    def test_a_rubric_in_a_variants_passage_inside_a_condition(self):
        from opensiddur.importer.sefaria.tei_builder import VariantPrinting

        segments = [
            ("<b>אַתָּה</b> גִבּוֹר", "a"),
            ("", "<small>During the Ten Days add:</small>"),
            ("מִי כָמוֹךָ", "b"),
            ("וְנֶאֱמָן אַתָּה", "d"),
        ]
        (block,) = blocks(segments)
        (later,) = blocks(
            segments[:3]
            + [("", "<small>(bow)</small>"), ("פָּסוּק חָדָשׁ לְגַמְרֵי", "e")]
            + segments[3:]
        )
        variant = VariantPrinting("v", later, [1, 2, 4, 3])
        for lang in ("he", "en"):
            assert_nested(
                self,
                text_body(
                    self.URN,
                    block,
                    [1, 2, 3],
                    lang,
                    Notes("n"),
                    (variant,),
                    conditions=conditions(),
                ),
            )

    def test_markup_that_straddles_a_parenthesis_is_left_as_printed(self):
        for segment in (
            '<b>עֹשֶׂה</b> <small>(בעשי"ת</small> הַשָּׁלוֹם) שָׁלוֹם',
            '<b>עֹשֶׂה</b> (<small>בעשי"ת הַשָּׁלוֹם</small>) שָׁלוֹם',
        ):
            (block,) = blocks([(segment, "x")])
            parse(
                text_body(
                    self.URN, block, [1], "he", Notes("n"), conditions=conditions()
                )
            )

    def test_a_label_in_small_type_leaves_no_colon(self):
        (block,) = blocks([('<b>עֹשֶׂה</b> (<small>בעשי"ת</small>: הַשָּׁלוֹם) שָׁלוֹם', "x")])
        he = parse(
            text_body(self.URN, block, [1], "he", Notes("n"), conditions=conditions())
        )
        self.assertNotIn(
            ":",
            "".join(
                he.xpath(
                    "//j:conditional[@type='marked']/following-sibling::text()[1]",
                    namespaces=NS,
                )
            ),
        )


class TestLeafGates(unittest.TestCase):
    def test_a_condition_rubric_between_texts_gates_the_next_text_or_its_section(self):
        from opensiddur.importer.sefaria.tei_builder import leaf_body

        leaf = Leaf(
            ("L",),
            (("L", "L"),),
            (
                "",
                "<b>מִזְמוֹר</b> לְדָוִד",
                "<b>שִׁיר</b> הַמַּעֲלוֹת",
                "",
                "<b>קדושה</b>",
                "<b>נַקְדִּישָׁךְ</b> וְנַעֲרִיצָךְ",
                "<b>קָדוֹשׁ</b> קָדוֹשׁ",
                "<b>תשובה</b>",
                "<b>הֲשִׁיבֵנוּ</b> אָבִינוּ",
            ),
            (
                "<small>On Sunday:</small>",
                "A psalm",
                "A song",
                "<small>When the Chazzan repeats:</small>",
                "<b>Kedushah</b>",
                "We will hallow",
                "Holy",
                "<b>REPENTANCE</b>",
                "Bring us back",
            ),
        )
        items = divide(align_leaf(leaf).pairs)
        urns = {
            id(b): f"{T}prayer:t{n}"
            for n, b in enumerate(i for i in items if isinstance(i, TextBlock))
        }
        en = parse(
            leaf_body(
                T + "siddur:x",
                ("L", "L"),
                items,
                urns,
                "en",
                Notes("n"),
                conditions=conditions(),
            )
        )
        gates = en.xpath("//j:conditional", namespaces=NS)
        self.assertEqual(
            [g.xpath("string(tei:note)", namespaces=NS) for g in gates],
            ["On Sunday:", "When the Chazzan repeats:"],
        )
        inside = [
            [
                t.get("target").rsplit(":", 1)[-1]
                for t in en.xpath(
                    f"//j:transclude[preceding-sibling::j:conditional[@xml:id='{g.get('{http://www.w3.org/XML/1998/namespace}id')}']]"
                    f"[following-sibling::j:endConditional[@target='#{g.get('{http://www.w3.org/XML/1998/namespace}id')}']]",
                    namespaces=NS,
                )
            ]
            for g in gates
        ]
        self.assertEqual(inside, [["t0"], ["t2", "t3"]])

    def test_a_hebrew_label_between_texts_gates_the_next_text(self):
        items, urns, body = self.leaf(
            ("<b>מִזְמוֹר</b> לְדָוִד", '<small>לר"ח:</small>', "<b>שִׁיר</b> הַמַּעֲלוֹת"),
            ("A psalm", "", "A song"),
            conditions(),
        )
        for lang, note in (("he", 'לר"ח:'), ("en", "")):
            with self.subTest(lang=lang):
                xml = body(lang)
                self.assertEqual(self.gated(xml), [["t1"]])
                self.assertEqual(
                    xml.xpath("string(//j:conditional/tei:note)", namespaces=NS), note
                )

    def test_a_label_between_texts_may_govern_as_a_rubric_does(self):
        import dataclasses

        from opensiddur.importer.sefaria.conditions import LabelCondition
        from opensiddur.importer.util.incipit import words

        fast = {"holiday-aggregate": {"minor-fast": True}}
        table = dataclasses.replace(
            conditions(),
            labels=(
                LabelCondition(tuple(words("לתענית")), fast, instead_of_previous=True),
            ),
        )
        items, urns, body = self.leaf(
            ("<b>שָׁלוֹם רָב</b> עַל", "<small>לתענית:</small>", "<b>שִׂים שָׁלוֹם</b> טוֹבָה"),
            ("Abundant peace", "", "Grant peace"),
            table,
        )
        xml = body("he")
        self.assertEqual(self.gated(xml), [["t0"], ["t1"]])
        self.assertEqual(len(xml.xpath("//j:conditional[1]/j:none", namespaces=NS)), 1)

    def leaf(self, he, en, table, **kwargs):
        from opensiddur.importer.sefaria.tei_builder import leaf_body

        leaf = Leaf(("L",), (("L", "L"),), he, en)
        items = divide(align_leaf(leaf).pairs)
        urns = {
            id(b): f"{T}prayer:t{n}"
            for n, b in enumerate(i for i in items if isinstance(i, TextBlock))
        }
        return (
            items,
            urns,
            lambda lang: parse(
                leaf_body(
                    T + "siddur:x",
                    ("L", "L"),
                    items,
                    urns,
                    lang,
                    Notes("n"),
                    conditions=table,
                    **kwargs,
                )
            ),
        )

    @staticmethod
    def gated(body):
        return [
            [
                t.get("target").rsplit(":", 1)[-1]
                for t in body.xpath(
                    f"//j:transclude[preceding-sibling::j:conditional[@xml:id='{g.get(XML_ID)}']]"
                    f"[following-sibling::j:endConditional[@target='#{g.get(XML_ID)}']]",
                    namespaces=NS,
                )
            ]
            for g in body.xpath("//j:conditional", namespaces=NS)
        ]

    def test_a_section_runs_until_the_rubric_it_names(self):
        import re as _re

        from opensiddur.importer.sefaria.conditions import Conditions, RubricCondition

        table = Conditions(
            rubrics=(
                RubricCondition(
                    _re.compile("^Tachanun is also omitted"),
                    {"override": {"omit-tahanun": False}},
                    section=True,
                    until=_re.compile("^The Chazzan recites the following Kaddish"),
                ),
            )
        )
        _, _, body = self.leaf(
            ("", "<b>אָשַׁמְנוּ</b> בָּגַדְנוּ", "<b>וַיֹּאמֶר</b> דָּוִד", "", "<b>יִתְגַּדַּל</b> וְיִתְקַדַּשׁ"),
            (
                "<small>Tachanun is also omitted today.</small>",
                "We have trespassed",
                "And David said",
                "<small>The Chazzan recites the following Kaddish</small>",
                "Exalted",
            ),
            table,
        )
        self.assertEqual(self.gated(body("en")), [["t0", "t1"]])
        # A heading before that rubric does not end it.
        _, _, body = self.leaf(
            (
                "",
                "<b>אָשַׁמְנוּ</b> בָּגַדְנוּ",
                "<b>נפילת אפים</b>",
                "<b>וַיֹּאמֶר</b> דָּוִד",
                "",
                "<b>יִתְגַּדַּל</b> וְיִתְקַדַּשׁ",
            ),
            (
                "<small>Tachanun is also omitted today.</small>",
                "We have trespassed",
                "<b>FALLING ON THE FACE</b>",
                "And David said",
                "<small>The Chazzan recites the following Kaddish</small>",
                "Exalted",
            ),
            table,
        )
        self.assertEqual(self.gated(body("en")), [["t0", "t1"]])

    def test_a_section_runs_until_the_heading_it_names(self):
        # The rubric it names is the next text's heading ("FIRST BERACHA" before Birkat Hamazon).
        import dataclasses
        import re as _re

        from opensiddur.importer.sefaria.conditions import LabelCondition
        from opensiddur.importer.util.incipit import words

        table = dataclasses.replace(
            conditions(),
            labels=(
                LabelCondition(
                    tuple(words("וכך מזמנין")),
                    {"meal-context": {"zimmun": True}},
                    section=True,
                    until=_re.compile("FIRST BERACHA"),
                ),
            ),
        )
        _, _, body = self.leaf(
            (
                "<small>וכך מזמנין:</small>",
                "<b>רַבּוֹתַי</b> נְבָרֵךְ",
                "<b>יְהִי</b> שֵׁם",
                "<small>ברכה זו משה תקנה</small>",
                "<b>בָּרוּךְ</b> אַתָּה",
            ),
            (
                "<i>Zimmun is said thus:</i>",
                "Gentlemen, let us bless",
                "The Name of Adonoy",
                "<i><b>FIRST BERACHA</b></i>",
                "Blessed are You",
            ),
            table,
        )
        for lang in ("he", "en"):
            self.assertEqual(self.gated(body(lang)), [["t0", "t1"]], lang)

    def test_a_text_gate_gates_each_transclusion_of_its_text(self):
        from opensiddur.importer.sefaria.conditions import TextGate

        motzaei = {"day-of-week": {"hebrew-day": 1}}
        _, _, body = self.leaf(
            ("<b>אַתָּה</b> חוֹנֵן", "<b>אַתָּה</b> חוֹנַנְתָּנוּ", "<b>חָנֵּנוּ</b> מֵאִתְּךָ"),
            ("You favor", "You have favored us", "Grant us"),
            conditions(),
            text_gates={
                f"{T}prayer:t1": TextGate(
                    "w", f"{T}prayer:t1", motzaei, "On the night after Shabbat:"
                )
            },
        )
        # (the gate's note is the editors' English in both projects, as Birnbaum's Hebrew carries it)
        for lang in ("he", "en"):
            xml = body(lang)
            self.assertEqual(self.gated(xml), [["t1"]], lang)
            self.assertEqual(
                xml.xpath("string(//j:conditional/tei:note)", namespaces=NS),
                "On the night after Shabbat:",
            )
            self.assertEqual(
                xml.xpath("string(//j:conditional/tei:note/@xml:lang)", namespaces=NS),
                "en",
            )

    def test_an_instruction_label_stays_before_its_conditional(self):
        import dataclasses

        from opensiddur.importer.sefaria.conditions import LabelCondition
        from opensiddur.importer.util.incipit import words

        table = dataclasses.replace(
            conditions(),
            labels=(
                LabelCondition(
                    tuple(words("בראש חודש מדלגין")),
                    {"hallel": {"full": True}},
                    instruction=True,
                ),
            ),
        )
        _, _, body = self.leaf(
            ("<small>בראש חודש מדלגין:</small>", "<b>לֹא</b> לָנוּ", "<b>יְבָרֵךְ</b> אֶת"),
            ("", "Not for our sake", "He will bless"),
            table,
        )
        xml = body("he")
        self.assertEqual(self.gated(xml), [["t0"]])
        self.assertEqual(
            xml.xpath("string(//j:conditional/tei:note)", namespaces=NS), ""
        )
        self.assertEqual(
            xml.xpath(
                "string(//tei:note[following-sibling::j:conditional])", namespaces=NS
            ),
            "בראש חודש מדלגין:",
        )

    def test_a_woman_says_makes_the_text_before_the_alternative(self):
        import re as _re

        from opensiddur.importer.sefaria.conditions import Conditions, RubricCondition

        female = {"person": {"gender": "female"}}
        table = Conditions(
            rubrics=(
                RubricCondition(
                    _re.compile("^A woman says:"), female, instead_of_previous=True
                ),
            )
        )
        _, _, body = self.leaf(
            ("<b>שֶׁלֹּא</b> עָשַׂנִי אִשָּׁה", "", "<b>שֶׁעָשַׂנִי</b> כִּרְצוֹנוֹ"),
            (
                "Who did not make me a woman",
                "<small>A woman says:</small>",
                "Who made me",
            ),
            table,
        )
        en = body("en")
        self.assertEqual(self.gated(en), [["t0"], ["t1"]])
        first, second = en.xpath("//j:conditional", namespaces=NS)
        self.assertEqual(
            first.xpath("j:none/tei:fs/tei:f/tei:symbol/@value", namespaces=NS),
            ["female"],
        )
        self.assertEqual(
            second.xpath("tei:fs/tei:f/tei:symbol/@value", namespaces=NS), ["female"]
        )

    def test_the_text_before_the_alternative_may_be_gated_already(self):
        import re as _re

        from opensiddur.importer.sefaria.conditions import Conditions, RubricCondition

        female = {"person": {"gender": "female"}}
        table = Conditions(
            rubrics=(
                RubricCondition(
                    _re.compile("^On Sunday:"), {"day-of-week": {"hebrew-day": 1}}
                ),
                RubricCondition(
                    _re.compile("^A woman says:"), female, instead_of_previous=True
                ),
            )
        )
        _, _, body = self.leaf(
            ("", "<b>שֶׁלֹּא</b> עָשַׂנִי אִשָּׁה", "", "<b>שֶׁעָשַׂנִי</b> כִּרְצוֹנוֹ"),
            (
                "<small>On Sunday:</small>",
                "Who did not make me a woman",
                "<small>A woman says:</small>",
                "Who made me",
            ),
            table,
        )
        en = body("en")
        self.assertEqual(self.gated(en), [["t0"], ["t0"], ["t1"]])
        etree.fromstring(etree.tostring(en))  # well-formed, the conditionals nested

    def test_a_text_printed_before_is_gated_by_the_condition_rubric_it_opens_with(self):
        items, urns, body = self.leaf(
            ("<b>מִי</b> כָמוֹךָ", "", "<b>וְנֶאֱמָן</b> אַתָּה"),
            ("Who is like You", "<small>On Sunday:</small>", "And You are faithful"),
            conditions(),
        )
        # Make the leading rubric part of the block, as division does when a rubric opens it.
        blocks_ = [i for i in items if isinstance(i, TextBlock)]
        rubric = next(i for i in items if not isinstance(i, TextBlock)).pairs[0]
        from opensiddur.importer.sefaria.tei_builder import leaf_body

        repeat = blocks_[1]
        en = parse(
            leaf_body(
                T + "siddur:x",
                ("L", "L"),
                [blocks_[0], repeat],
                urns,
                "en",
                Notes("n"),
                conditions=conditions(),
                leading={id(repeat): rubric},
            )
        )
        self.assertEqual(self.gated(en), [["t1"]])
        self.assertEqual(
            en.xpath("string(//j:conditional/tei:note)", namespaces=NS), "On Sunday:"
        )

    def test_a_condition_a_text_opens_with_inside_an_open_section_gate_is_nested_in_it(
        self,
    ):
        # The Musaf Kedushah: "When the Chazzan repeats" gates the section; inside it, הָאֵל
        # הַקָּדוֹשׁ opens with "Between Rosh Hashanah and Yom Kippur continue at the asterisk".
        from opensiddur.importer.sefaria.tei_builder import leaf_body

        items, urns, _ = self.leaf(
            ("", "<b>נַקְדִּישָׁךְ</b> וְנַעֲרִיצָךְ", "", "<b>הָאֵל</b> הַקָּדוֹשׁ", "<b>הַמֶּלֶךְ</b> הַקָּדוֹשׁ"),
            (
                "<small>When the Chazzan repeats:</small>",
                "We will hallow",
                "<small>On Sunday:</small>",
                "the holy God",
                "the holy King",
            ),
            conditions(),
        )
        blocks_ = [i for i in items if isinstance(i, TextBlock)]
        sunday = [
            pair
            for i in items
            if not isinstance(i, TextBlock)
            for pair in i.pairs
            if "Sunday" in plain_text(pair.en)
        ][0]
        en = parse(
            leaf_body(
                T + "siddur:x",
                ("L", "L"),
                [
                    i
                    for i in items
                    if i is not sunday
                    and not (not isinstance(i, TextBlock) and sunday in i.pairs)
                ],
                urns,
                "en",
                Notes("n"),
                conditions=conditions(),
                leading={id(blocks_[1]): sunday},
            )
        )
        self.assertEqual(self.gated(en), [["t0", "t1", "t2"], ["t1"]])
        self.assertEqual(
            [
                g.xpath("string(tei:note)", namespaces=NS)
                for g in en.xpath("//j:conditional", namespaces=NS)
            ],
            ["When the Chazzan repeats:", "On Sunday:"],
        )
        etree.fromstring(etree.tostring(en))  # well formed: the conditionals nest

    def test_a_leading_rubric_the_table_does_not_know_is_an_error_not_dropped(self):
        from opensiddur.importer.sefaria.conditions import ConditionsError
        from opensiddur.importer.sefaria.tei_builder import leaf_body

        items, urns, _ = self.leaf(
            ("<b>מִי</b> כָמוֹךָ", "", "<b>וְנֶאֱמָן</b> אַתָּה"),
            ("Who is like You", "<small>Some say:</small>", "And You are faithful"),
            conditions(),
        )
        blocks_ = [i for i in items if isinstance(i, TextBlock)]
        rubric = next(i for i in items if not isinstance(i, TextBlock)).pairs[0]
        with self.assertRaisesRegex(ConditionsError, "Some say"):
            leaf_body(
                T + "siddur:x",
                ("L", "L"),
                blocks_,
                urns,
                "en",
                Notes("n"),
                conditions=conditions(),
                leading={id(blocks_[1]): rubric},
            )

    def test_a_section_rubric_a_text_opens_with_gates_the_texts_after_it_to_its_end(
        self,
    ):
        # One day's introduction and psalm, cut apart, the day's rubric inside the first
        # block; the next block opens with the rubric the day runs to, then the next day's.
        import re as _re

        from opensiddur.importer.sefaria.conditions import Conditions, RubricCondition

        deliver = _re.compile("^\\(Deliver us")
        table = Conditions(
            rubrics=(
                RubricCondition(
                    _re.compile("^On Sunday:"),
                    {"day-of-week": {"hebrew-day": 1}},
                    section=True,
                    until=deliver,
                    until_included=True,
                ),
                RubricCondition(
                    _re.compile("^On Monday:"),
                    {"day-of-week": {"hebrew-day": 2}},
                    section=True,
                    until=deliver,
                    until_included=True,
                ),
            )
        )
        items, urns, _ = self.leaf(
            (
                "",
                "<b>הַיּוֹם</b> יוֹם רִאשׁוֹן",
                "<b>לְדָוִד</b> מִזְמוֹר",
                "",
                "",
                "<b>הַיּוֹם</b> יוֹם שֵׁנִי",
                "<b>שִׁיר</b> מִזְמוֹר",
            ),
            (
                "<small>On Sunday:</small>",
                "Today is Sunday",
                "A psalm of David",
                "<small>(Deliver us...; Mourner's Kaddish.)</small>",
                "<small>On Monday:</small>",
                "Today is Monday",
                "A song",
            ),
            table,
        )
        intro1, psalm1, intro2, psalm2 = [i for i in items if isinstance(i, TextBlock)]
        sunday, deliver_us, monday = [
            pair
            for i in items
            if not isinstance(i, TextBlock)
            for pair in getattr(i, "pairs", ())
        ]
        intro1.pairs[:0] = [sunday]
        intro2.pairs[:0] = [deliver_us, monday]
        from opensiddur.importer.sefaria.tei_builder import leaf_body

        en = parse(
            leaf_body(
                T + "siddur:x",
                ("L", "L"),
                [intro1, psalm1, intro2, psalm2],
                urns,
                "en",
                Notes("n"),
                conditions=table,
                leading={id(intro1): sunday, id(intro2): monday},
            )
        )
        self.assertEqual(self.gated(en), [["t0", "t1"], ["t2", "t3"]])
        # The rubric that closes Sunday's psalm is written in the place, at the end of Sunday's
        # gate, not in Monday's text.
        notes = en.xpath("//tei:note[@type='instruction']", namespaces=NS)
        deliver = [n for n in notes if "Deliver us" in "".join(n.itertext())]
        self.assertEqual(len(deliver), 1)
        following = deliver[0].xpath("following-sibling::*[1]", namespaces=NS)[0]
        self.assertEqual(
            (etree.QName(following).localname, following.get("target")),
            ("endConditional", "#when_1"),
        )

    def test_a_section_may_end_with_the_rubric_it_runs_to(self):
        # Wednesday's psalm, then "(Deliver us...)" and Thursday's rubric between texts: the
        # Kaddish rubric is Wednesday's, inside its gate.
        import re as _re

        from opensiddur.importer.sefaria.conditions import Conditions, RubricCondition

        deliver = _re.compile("^\\(Deliver us")
        table = Conditions(
            rubrics=(
                RubricCondition(
                    _re.compile("^On Wednesday:"),
                    {"day-of-week": {"hebrew-day": 4}},
                    section=True,
                    until=deliver,
                    until_included=True,
                ),
                RubricCondition(
                    _re.compile("^On Thursday:"),
                    {"day-of-week": {"hebrew-day": 5}},
                    section=True,
                    until=deliver,
                    until_included=True,
                ),
            )
        )
        _, _, body = self.leaf(
            ("", "<b>אֵל</b> נְקָמוֹת", "", "", "<b>לַמְנַצֵּחַ</b> עַל הַגִּתִּית"),
            (
                "<small>On Wednesday:</small>",
                "God of vengeance",
                "<small>(Deliver us...; Mourner's Kaddish.)</small>",
                "<small>On Thursday:</small>",
                "For the conductor",
            ),
            table,
        )
        en = body("en")
        self.assertEqual(self.gated(en), [["t0"], ["t1"]])
        deliver_note = [
            n
            for n in en.xpath("//tei:note[@type='instruction']", namespaces=NS)
            if "Deliver us" in "".join(n.itertext())
        ][0]
        following = deliver_note.xpath("following-sibling::*[1]", namespaces=NS)[0]
        self.assertEqual(
            (etree.QName(following).localname, following.get("target")),
            ("endConditional", "#when_1"),
        )

    def test_a_rubric_may_govern_as_many_texts_as_it_says(self):
        from opensiddur.importer.sefaria.conditions import Conditions, RubricCondition
        from opensiddur.importer.sefaria.tei_builder import leaf_body

        # "The following two prayers are said on fast days", each line a text of its own
        leaf = Leaf(
            ("L",),
            (("L", "L"),),
            ("", "<b>זָכְרֵנוּ</b> לְחַיִּים", "<b>זָכְרֵנוּ</b> לִגְאֻלָּה", "<b>הַצְמַח</b> לָנוּ"),
            (
                "<small>The following two prayers are said on fast days.</small>",
                "Remember us",
                "Remember us",
                "Cause to sprout",
            ),
        )
        items = divide(align_leaf(leaf).pairs)
        urns = {
            id(b): f"{T}prayer:t{n}"
            for n, b in enumerate(i for i in items if isinstance(i, TextBlock))
        }
        table = Conditions(
            rubrics=(
                RubricCondition(
                    re.compile("^The following two"),
                    {"holiday": {"purim": True}},
                    count=2,
                ),
            )
        )
        en = parse(
            leaf_body(
                T + "siddur:x",
                ("L", "L"),
                items,
                urns,
                "en",
                Notes("n"),
                conditions=table,
            )
        )
        (gate,) = en.xpath("//j:conditional", namespaces=NS)
        xml_id = gate.get(XML_ID)
        inside = en.xpath(
            f"//j:transclude[following-sibling::j:endConditional[@target='#{xml_id}']]/@target",
            namespaces=NS,
        )
        self.assertEqual([t.rsplit(":", 1)[-1] for t in inside], ["t0", "t1"])

    def test_a_borrowed_leaf_is_the_other_projects_texts_after_an_editorial_note(self):
        from opensiddur.importer.sefaria.equivalents import Borrowed
        from opensiddur.importer.sefaria.tei_builder import borrowed_body

        borrowed = Borrowed(
            "w",
            "L",
            (T + "mishnah:shabbat/2", T + "talmud:x"),
            "Given from another book.",
        )
        he = parse(borrowed_body(T + "siddur:x", ("Title", "כותרת"), borrowed, "he"))
        self.assertEqual(
            he.xpath("//j:transclude/@target", namespaces=NS),
            [T + "mishnah:shabbat/2", T + "talmud:x"],
        )
        self.assertEqual(
            he.xpath("string(//tei:note[@type='editorial'])", namespaces=NS),
            "Given from another book.",
        )
        self.assertEqual(he.xpath("string(//tei:head)", namespaces=NS), "כותרת")

    def test_a_borrowed_text_is_gated_by_its_text_gate_and_the_heading_may_be_the_texts_own(
        self,
    ):
        from opensiddur.importer.sefaria.conditions import TextGate
        from opensiddur.importer.sefaria.equivalents import Borrowed
        from opensiddur.importer.sefaria.tei_builder import borrowed_body

        # Bameh Madlikin: the Mishnah chapter is omitted on a festival, as Birnbaum gates it; its
        # closing is said either way, and the chapter's own file carries the heading
        borrowed = Borrowed(
            "w",
            "L",
            (T + "mishnah:shabbat/2", T + "talmud:x"),
            "Given from another book.",
            heading=False,
        )
        gates = {
            T + "mishnah:shabbat/2": TextGate(
                "w",
                T + "mishnah:shabbat/2",
                {"holiday-aggregate": {"yom-tov": True}},
                "The following chapter is omitted on festivals.",
            )
        }
        for lang in ("he", "en"):
            body = parse(
                borrowed_body(T + "siddur:x", ("Title", "כותרת"), borrowed, lang, gates)
            )
            self.assertEqual(body.xpath("count(//tei:head)", namespaces=NS), 0)
            (gate,) = body.xpath("//j:conditional", namespaces=NS)
            self.assertEqual(
                gate.xpath(
                    "string(following-sibling::j:transclude[1]/@target)", namespaces=NS
                ),
                T + "mishnah:shabbat/2",
            )
            self.assertEqual(
                gate.xpath("count(following-sibling::j:endConditional)", namespaces=NS),
                1,
            )
            # (the closing is after the gate)
            xml = etree.tostring(body, encoding="unicode")
            self.assertLess(xml.index("endConditional"), xml.index(T + "talmud:x"))
            # the note is the editors' English in both projects, as Birnbaum's Hebrew carries it
            self.assertEqual(
                gate.xpath("string(tei:note)", namespaces=NS),
                "The following chapter is omitted on festivals.",
            )
            self.assertEqual(
                gate.xpath("string(tei:note/@xml:lang)", namespaces=NS), "en"
            )
        # ... and the editorial note stays
        self.assertEqual(
            body.xpath("string(//tei:note[@type='editorial'])", namespaces=NS),
            "Given from another book.",
        )


class TestNodeGates(unittest.TestCase):
    def test_a_gated_child_is_transcluded_conditionally(self):
        from opensiddur.importer.sefaria.conditions import LeafGate
        from opensiddur.importer.sefaria.tei_builder import index_body, node_body

        from .support import WORK

        gate = LeafGate(
            "w", "Morning / Torah", {"day-of-week": {"hebrew-day": 2}}, "On Mondays:"
        )
        children = [T + "siddur:a", T + "siddur:b"]
        for lang in ("he", "en"):
            for body in (
                node_body(
                    T + "siddur:n", ("N", "N"), children, lang, {T + "siddur:b": gate}
                ),
                index_body(WORK, children, lang, {T + "siddur:b": gate}),
            ):
                xml = parse(body)
                (conditional,) = xml.xpath("//j:conditional", namespaces=NS)
                self.assertEqual(
                    xml.xpath(
                        "//j:transclude[preceding-sibling::j:conditional]/@target",
                        namespaces=NS,
                    ),
                    [T + "siddur:b"],
                )
                self.assertEqual(
                    conditional.xpath("string(tei:note)", namespaces=NS), "On Mondays:"
                )
                self.assertEqual(
                    conditional.xpath("string(tei:note/@xml:lang)", namespaces=NS), "en"
                )


class TestSourceBibl(unittest.TestCase):
    def test_the_translator_is_the_bibl_author_not_a_respstmt(self):
        from opensiddur.importer.sefaria.tei_builder import SourceInfo, source_bibl

        from .support import WORK

        info = SourceInfo(
            "2026-11-01T00:00:00",
            {"he": "https://x/he", "en": "https://x/en"},
            {"he": "a", "en": "b"},
        )
        for lang in ("he", "en"):
            bibl = parse(source_bibl(WORK, lang, info))
            self.assertEqual(
                bibl.xpath("//tei:bibl/tei:author/text()", namespaces=NS),
                [WORK.translator],
            )
            self.assertEqual(bibl.xpath("//tei:respStmt", namespaces=NS), [])

    def test_a_paragraph_work_with_a_supplement_says_so(self):
        import dataclasses

        from opensiddur.importer.sefaria.tei_builder import SourceInfo, source_bibl

        from .support import WORK

        work = dataclasses.replace(
            WORK,
            layout="paragraph",
            supplements={"he": "Second Hebrew"},
            translation_note="An English based on another.",
        )
        info = SourceInfo(
            "2026-11-01T00:00:00",
            {"he": "https://x/he", "en": "https://x/en"},
            {"he": "a", "en": "b"},
            {"he": "c"},
        )
        he = parse(source_bibl(work, "he", info))
        self.assertEqual(
            he.xpath("//tei:idno[@type='sefaria']/text()", namespaces=NS),
            [WORK.versions["he"], "Second Hebrew"],
        )
        notes = he.xpath("//tei:note/text()", namespaces=NS)
        self.assertIn("An English based on another.", notes)
        self.assertTrue(any("“Second Hebrew” (md5 c)" in n for n in notes))
        self.assertTrue(any("one paragraph to a phrase milestone" in n for n in notes))
        en = parse(source_bibl(work, "en", info))
        self.assertEqual(len(en.xpath("//tei:idno[@type='sefaria']", namespaces=NS)), 1)


class TestFileStem(unittest.TestCase):
    def test_stems(self):
        self.assertEqual(file_stem(T + "prayer:amidah/avot"), "amidah_avot")
        self.assertEqual(
            file_stem(T + "siddur:chol/shacharit"), "siddur_chol_shacharit"
        )
        self.assertEqual(file_stem(T + "bible:psalms/3/2-9"), "psalms_3_2_9")
        self.assertEqual(
            file_stem(T + "poem:hamavdil", frozenset({"hamavdil"})), "poem_hamavdil"
        )
        self.assertEqual(
            file_stem(T + "prayer:hamavdil", frozenset({"hamavdil"})), "hamavdil"
        )


class TestInsertions(unittest.TestCase):
    """The editors' words, which the book does not print, added to a text where one leaf prints it."""

    def test_words_are_inserted_after_the_printed_words_in_both_languages(self):
        from opensiddur.importer.sefaria.conditions import Conditions, Insertion

        (block,) = blocks(
            [
                (
                    "<b>בָּרוּךְ</b> אַתָּה לְאוֹת וְלִבְרִית: מְקַדֵּשׁ הַשַּׁבָּת:",
                    "Blessed are You, for a sign and a covenant. Sanctifier of Shabbos.",
                )
            ]
        )
        when = {"holiday": {"rosh-hodesh": True}}
        table = Conditions(
            insertions=(
                Insertion(
                    "L",
                    T + "prayer:x",
                    "לְאוֹת וְלִבְרִית:",
                    "for a sign and a covenant.",
                    "וְרָאשֵׁי חֳדָשִׁים",
                    "and New Moons",
                    when,
                    "Added by the editors.",
                ),
                Insertion(
                    "L",
                    T + "prayer:x",
                    "מְקַדֵּשׁ הַשַּׁבָּת:",
                    "Sanctifier of Shabbos.",
                    "וְיִשְׂרָאֵל",
                    ", Israel",
                    when,
                    "Added by the editors.",
                ),
            )
        ).in_leaf("L")
        for lang, first, second in (
            ("he", "וְרָאשֵׁי חֳדָשִׁים", "וְיִשְׂרָאֵל"),
            ("en", "and New Moons", ", Israel"),
        ):
            xml = text_body(
                T + "prayer:x", block, [1], lang, Notes("n"), conditions=table
            )
            body = parse(xml)
            gates = body.xpath("//j:conditional", namespaces=NS)
            self.assertEqual(len(gates), 2)
            self.assertEqual(
                [g.get("type") for g in gates], [None, None]
            )  # the book does not print them
            self.assertEqual(
                len(body.xpath("//tei:note[@type='editorial']", namespaces=NS)), 2
            )
            self.assertIn(f"{first}<j:endConditional", xml)
            self.assertIn(f"{second}<j:endConditional", xml)
        # ... before the punctuation that tells this printing from one that goes on
        en = text_body(T + "prayer:x", block, [1], "en", Notes("n"), conditions=table)
        self.assertIn("Sanctifier of Shabbos<j:conditional", en)
        # ... and only where that leaf prints the text
        other = text_body(
            T + "prayer:x", block, [1], "he", Notes("n"), conditions=table.in_leaf("M")
        )
        self.assertNotIn("<j:conditional", other)

    def test_the_space_before_the_inserted_words_is_inside_the_conditional(self):
        from opensiddur.importer.sefaria.conditions import Conditions, Insertion

        # ... so that the printing without them reads וְלִבְרִית: as the book does, not וְלִבְרִית :
        (block,) = blocks(
            [
                (
                    "<b>בָּרוּךְ</b> אַתָּה לְאוֹת וְלִבְרִית:",
                    "Blessed are You, for a sign and a covenant.",
                )
            ]
        )
        table = Conditions(
            insertions=(
                Insertion(
                    "L",
                    T + "prayer:x",
                    "לְאוֹת וְלִבְרִית:",
                    "for a sign and a covenant.",
                    "וְרָאשֵׁי חֳדָשִׁים",
                    "and New Moons",
                    {"holiday": {"rosh-hodesh": True}},
                    "Added by the editors.",
                ),
            )
        ).in_leaf("L")
        he = text_body(T + "prayer:x", block, [1], "he", Notes("n"), conditions=table)
        self.assertIn("וְלִבְרִית<j:conditional", he)
        self.assertRegex(he, r"</tei:note> וְרָאשֵׁי חֳדָשִׁים<j:endConditional[^>]*/>:")
        en = text_body(T + "prayer:x", block, [1], "en", Notes("n"), conditions=table)
        self.assertIn("covenant<j:conditional", en)
        self.assertRegex(en, r"</tei:note> and New Moons<j:endConditional[^>]*/>\.")

    def test_an_insertion_no_phrase_takes_is_an_error(self):
        from opensiddur.importer.sefaria.conditions import (
            Conditions,
            ConditionsError,
            Insertion,
        )

        (block,) = blocks(
            [
                (
                    "<b>בָּרוּךְ</b> אַתָּה לְאוֹת וְלִבְרִית:",
                    "Blessed are You, for a sign and a covenant.",
                )
            ]
        )
        table = Conditions(
            insertions=(
                Insertion(
                    "L",
                    T + "prayer:x",
                    "לְאוֹת וְלִבְרִית.",
                    "for a sign and a covenant.",
                    "וְרָאשֵׁי חֳדָשִׁים",
                    "and New Moons",
                    {"holiday": {"rosh-hodesh": True}},
                    "Added by the editors.",
                ),
            )
        ).in_leaf("L")
        # (the Hebrew ``after`` ends with a full stop the book does not print)
        with self.assertRaises(ConditionsError) as caught:
            text_body(T + "prayer:x", block, [1], "he", Notes("n"), conditions=table)
        self.assertIn("לְאוֹת וְלִבְרִית.", str(caught.exception))
        # the English is taken
        text_body(T + "prayer:x", block, [1], "en", Notes("n"), conditions=table)
        # ... and in another leaf there is nothing to take
        text_body(
            T + "prayer:x", block, [1], "he", Notes("n"), conditions=table.in_leaf("M")
        )


if __name__ == "__main__":
    unittest.main()


class TestLabelsAndNotes(unittest.TestCase):
    """Condition rubrics as labels: a navigation rubric's conditional takes no note; a later
    printing's label saying something else stands inside the note, conditional on the printing;
    a reference asterisk's note is an instruction in the standoff, conditional on the printings
    that print it."""

    URN = T + "prayer:amidah/qedushat_hashem"

    def table(self):
        import re as _re

        from opensiddur.importer.sefaria.conditions import Conditions, RubricCondition

        ten_days = {"holiday-aggregate": {"aseret-ymei-tshuva": True}}
        return Conditions(
            rubrics=(
                RubricCondition(
                    _re.compile("^continue at the asterisk"),
                    {"none": [ten_days]},
                    navigation=True,
                ),
                RubricCondition(
                    _re.compile(
                        "^(During the Ten Days|Between Rosh Hashanah and Yom Kippur):"
                    ),
                    ten_days,
                ),
                RubricCondition(
                    _re.compile("^The Chazzan, in the Ten Days:"), ten_days
                ),
            )
        )

    def test_a_navigation_rubric_is_a_conditional_without_a_note(self):
        segments = [
            ("<b>אַתָּה קָדוֹשׁ</b>", "You are holy"),
            ("", "<small>continue at the asterisk (*) below</small>"),
            ("הָאֵל הַקָּדוֹשׁ", "the holy Almighty"),
            ("", "<small>*During the Ten Days:</small>"),
            ("הַמֶּלֶךְ הַקָּדוֹשׁ", "the holy King"),
        ]
        (block,) = blocks(segments)
        en = parse(
            text_body(
                self.URN, block, [1, 2, 3], "en", Notes("note"), conditions=self.table()
            )
        )
        conditionals = en.xpath("//j:conditional", namespaces=NS)
        self.assertEqual(
            [c.xpath("boolean(tei:note)", namespaces=NS) for c in conditionals],
            [False, True],
        )
        self.assertEqual(
            en.xpath("normalize-space(//j:conditional[2]/tei:note)", namespaces=NS),
            "During the Ten Days:",
        )
        self.assertNotIn("*", etree.tostring(en, encoding="unicode"))

    def test_a_later_printings_label_stands_inside_the_note_conditional_on_the_printing(
        self,
    ):
        from opensiddur.importer.sefaria.later import Printing, later_english

        first = [
            ("<b>אַתָּה קָדוֹשׁ</b>", "You are holy"),
            ("", "<small>During the Ten Days:</small>"),
            ("הַמֶּלֶךְ הַקָּדוֹשׁ", "the holy King"),
        ]
        musaf = [
            first[0],
            ("", "<small>The Chazzan, in the Ten Days:</small>"),
            first[2],
        ]
        (block,) = blocks(first)
        (again,) = blocks(musaf)
        later = later_english(block, [1, 2], [Printing("musaf", again)], self.table())
        notes = Notes("note")
        en = parse(
            text_body(
                self.URN,
                block,
                [1, 2],
                "en",
                notes,
                conditions=self.table(),
                later=later,
            )
        )
        (note,) = en.xpath("//j:conditional/tei:note", namespaces=NS)
        inner = note.xpath("j:conditional", namespaces=NS)
        self.assertEqual(len(inner), 2)
        self.assertEqual(
            [c.xpath(".//tei:binary/@value", namespaces=NS) for c in inner],
            [["false"], ["true"]],
        )
        self.assertEqual(
            inner[0].xpath(".//tei:f/@name", namespaces=NS),
            [C + "prayer:amidah/qedushat_hashem/musaf"],
        )
        self.assertEqual(
            " ".join(note.xpath("string()").split()),
            "During the Ten Days: The Chazzan, in the Ten Days:",
        )
        self.assertEqual(len(note.xpath("j:endConditional", namespaces=NS)), 2)
        # the Hebrew, which prints no rubric, is unchanged
        he = parse(
            text_body(
                self.URN,
                block,
                [1, 2],
                "he",
                Notes("note"),
                conditions=self.table(),
                later=later,
            )
        )
        self.assertEqual(he.xpath("//j:conditional/tei:note", namespaces=NS), [])

    def test_a_reference_note_is_an_instruction_in_the_standoff(self):
        from opensiddur.importer.sefaria.later import Printing, later_english
        from opensiddur.importer.sefaria.tei_builder import standoff

        first = [
            ("<b>בָּרֵךְ</b> עָלֵינוּ", "Bless for us"),
            ("טַל וּמָטָר לִבְרָכָה*", "dew and rain for a blessing*"),
            ("עַל פְּנֵי הָאֲדָמָה", "upon the face of the earth"),
            ("", "<small>* If you forgot to say this, say it now.</small>"),
        ]
        (block,) = blocks(first)
        (again,) = blocks(first[:3])
        later = later_english(block, [1, 2, 3], [Printing("minchah", again)])
        notes = Notes("note")
        body = text_body(
            T + "prayer:amidah/shanim", block, [1, 2, 3], "en", notes, later=later
        )
        en = parse(body + standoff(notes, "en"))
        (anchor,) = en.xpath("//tei:anchor", namespaces=NS)
        self.assertIn(
            "for a blessing", anchor.xpath("string(preceding-sibling::text()[1])")
        )
        (note,) = en.xpath("//tei:standOff/tei:note", namespaces=NS)
        self.assertEqual(note.get("type"), "instruction")
        self.assertEqual(
            note.xpath("string(tei:p)", namespaces=NS),
            "If you forgot to say this, say it now.",
        )
        # an instruction is conditioned with a conditional around its anchor, not a j:condition
        self.assertEqual(note.xpath("j:condition", namespaces=NS), [])
        (conditional,) = anchor.xpath(
            "preceding-sibling::j:conditional[1]", namespaces=NS
        )
        self.assertEqual(
            conditional.xpath(".//tei:f/@name", namespaces=NS),
            [C + "prayer:amidah/shanim/minchah"],
        )
        self.assertEqual(
            conditional.xpath(".//tei:binary/@value", namespaces=NS), ["false"]
        )
        self.assertEqual(
            anchor.xpath("local-name(following-sibling::*[1])"), "endConditional"
        )
        # with no later printing leaving it out, the anchor is unconditional
        notes = Notes("note")
        body = text_body(T + "prayer:amidah/shanim", block, [1, 2, 3], "en", notes)
        self.assertNotIn("j:condition", standoff(notes, "en"))
        self.assertIn('type="instruction"', standoff(notes, "en"))
        self.assertNotIn("j:conditional", body)


class TestLeafBodyInside(unittest.TestCase):
    """A leaf said inside another leaf's order (``conditions.yaml`` inside), and paratext."""

    def items(self, segments):
        from opensiddur.importer.sefaria.align import align_leaf

        leaf = Leaf(
            ("L",),
            (("L", "L"),),
            tuple(h for h, _ in segments),
            tuple(e for _, e in segments),
        )
        return divide(align_leaf(leaf).pairs)

    def test_parts_are_set_where_the_rubric_stands_and_after_a_text_instead_of_another(
        self,
    ):
        import re as _re

        from opensiddur.importer.sefaria.conditions import Conditions, InsidePart
        from opensiddur.importer.sefaria.tei_builder import Inserted, leaf_body

        segments = [
            ("<b>רְצֵה</b> יְהֹוָה", "Be pleased"),
            (
                "",
                "<small>During the repetition the Kohanim advance to the Ark.</small>",
            ),
            ("<b>וְתֶחֱזֶינָה</b> עֵינֵינוּ", "May our eyes see"),
            ("<b>הַטוֹב</b> שִׁמְךָ", "The Beneficent is Your name"),
            ("<b>שִׂים</b> שָׁלוֹם", "Grant peace"),
        ]
        items = self.items(segments)
        texts = [i for i in items if isinstance(i, TextBlock)]
        urns = {
            id(t): T + f"prayer:{n}"
            for t, n in zip(texts, ["retzeh", "vetechezeinah", "hatov", "shalom"])
        }
        when = {"practice": {"birkat-kohanim": True}}
        inserted = [
            Inserted(
                T + "siddur:shalosh_regalim/birkat_kohanim/avodah",
                when,
                InsidePart(
                    "regalim/birkat_kohanim/avodah",
                    None,
                    _re.compile("^During the repetition the Kohanim"),
                    "",
                    "",
                    T + "prayer:vetechezeinah",
                    "When the Kohanim do not bless:",
                ),
            ),
            Inserted(
                T + "siddur:shalosh_regalim/birkat_kohanim",
                when,
                InsidePart(
                    None,
                    _re.compile("^The following"),
                    None,
                    T + "prayer:hatov",
                    "When the Kohanim bless:",
                    "",
                    "",
                ),
            ),
        ]
        body = parse(
            leaf_body(
                T + "siddur:shalosh_regalim/musaf",
                ("Musaf", "מוסף"),
                items,
                urns,
                "en",
                Notes("note"),
                conditions=Conditions(),
                inserted=inserted,
            )
        )
        self.assertEqual(
            body.xpath("//j:transclude/@target", namespaces=NS),
            [
                T + "prayer:retzeh",
                T + "siddur:shalosh_regalim/birkat_kohanim/avodah",
                T + "prayer:vetechezeinah",
                T + "prayer:hatov",
                T + "siddur:shalosh_regalim/birkat_kohanim",
                T + "prayer:shalom",
            ],
        )
        conditionals = body.xpath("//j:conditional", namespaces=NS)
        self.assertEqual(
            [
                " ".join(c.xpath("string(tei:note)", namespaces=NS).split())
                for c in conditionals
            ],
            [
                "During the repetition the Kohanim advance to the Ark.",
                "When the Kohanim do not bless:",
                "When the Kohanim bless:",
            ],
        )
        self.assertEqual(
            [c.xpath("boolean(j:none)", namespaces=NS) for c in conditionals],
            [False, True, False],
        )
        self.assertEqual(
            [c.xpath(".//tei:f/@name", namespaces=NS) for c in conditionals],
            [["birkat-kohanim"]] * 3,
        )
        # the rubric is the first conditional's note, and stands nowhere else
        self.assertEqual(body.xpath("//tei:div/tei:note", namespaces=NS), [])
        self.assertEqual(len(body.xpath("//j:endConditional", namespaces=NS)), 3)

    def test_paratext_is_gated_and_a_part_without_the_leafs_place_has_no_heading(self):
        import re as _re

        from opensiddur.importer.sefaria.conditions import Conditions
        from opensiddur.importer.sefaria.tei_builder import leaf_body

        segments = [
            (
                "",
                "<small>Even though the kohanim are commanded to bless every day, they bless at Musaf.</small>",
            ),
            ("", "<small>The Kohanim say:</small>"),
            ("<b>וְתֵעָרֵב</b> לְפָנֶיךָ", "May our prayer be sweet"),
        ]
        items = self.items(segments)
        (text,) = [i for i in items if isinstance(i, TextBlock)]
        table = Conditions(
            paratext=(_re.compile("^Even though the kohanim"),),
            paratext_when={"paratext": {"include": True}},
        )
        body = parse(
            leaf_body(
                T + "siddur:shalosh_regalim/birkat_kohanim/avodah",
                ("Birkas Kohanim", "ברכת כהנים"),
                items,
                {id(text): T + "prayer:vetearev"},
                "en",
                Notes("note"),
                conditions=table,
                heading=False,
            )
        )
        self.assertEqual(body.xpath("//tei:head", namespaces=NS), [])
        (conditional,) = body.xpath("//j:conditional", namespaces=NS)
        self.assertEqual(
            conditional.xpath(".//tei:f/@name", namespaces=NS), ["include"]
        )
        self.assertEqual(conditional.xpath("boolean(tei:note)", namespaces=NS), False)
        self.assertIn(
            "Even though",
            conditional.xpath("string(following-sibling::tei:note[1])", namespaces=NS),
        )
        self.assertEqual(
            conditional.xpath("local-name(following-sibling::*[2])"), "endConditional"
        )
        self.assertEqual(
            body.xpath("normalize-space(//tei:div/tei:note[2])", namespaces=NS),
            "The Kohanim say:",
        )
        with_heading = parse(
            leaf_body(
                T + "siddur:shalosh_regalim/birkat_kohanim",
                ("Birkas Kohanim", "ברכת כהנים"),
                items,
                {id(text): T + "prayer:vetearev"},
                "en",
                Notes("note"),
                conditions=table,
            )
        )
        self.assertEqual(
            with_heading.xpath("normalize-space(//tei:head)", namespaces=NS),
            "Birkas Kohanim",
        )


class TestNavigationInThePlace(unittest.TestCase):
    def test_a_navigation_rubric_a_text_opens_with_gates_it_silently_in_the_place(self):
        import re as _re

        from opensiddur.importer.sefaria.conditions import Conditions, RubricCondition
        from opensiddur.importer.sefaria.tei_builder import leaf_body

        ten_days = {"holiday-aggregate": {"aseret-ymei-tshuva": True}}
        table = Conditions(
            rubrics=(
                RubricCondition(
                    _re.compile("continues? at the asterisk"),
                    {"none": [ten_days]},
                    navigation=True,
                ),
            )
        )
        segments = [
            (
                "",
                "<small>Between Rosh Hashanah and Yom Kippur continue at the asterisk (*) below.</small>",
            ),
            ("<b>בָּרוּךְ</b> אַתָּה יְהֹוָה הָאֵל הַקָּדוֹשׁ", "Blessed are You, the holy Almighty"),
        ]
        from opensiddur.importer.sefaria.align import align_leaf

        leaf = Leaf(
            ("L",),
            (("L", "L"),),
            tuple(h for h, _ in segments),
            tuple(e for _, e in segments),
        )
        rubric, phrase = align_leaf(leaf).pairs
        text = TextBlock(
            None, [rubric, phrase]
        )  # (a text that opens with its condition rubric)
        lead = rubric
        body = parse(
            leaf_body(
                T + "siddur:musaf/amidah",
                ("Amidah", "עמידה"),
                [text],
                {id(text): T + "prayer:hael_haqadosh"},
                "en",
                Notes("note"),
                conditions=table,
                leading={id(text): lead},
            )
        )
        (conditional,) = body.xpath("//j:conditional", namespaces=NS)
        self.assertEqual(conditional.xpath("tei:note", namespaces=NS), [])
        self.assertTrue(conditional.xpath("boolean(j:none)", namespaces=NS))
        self.assertNotIn("*", etree.tostring(body, encoding="unicode"))


class TestMovedOptionalPassage(unittest.TestCase):
    """A reference note the table holds as a condition, moved with the passage it introduces to
    the word the asterisk marks: an optional insertion whose label is the rubric. (In the book
    the matcher then cuts the text there, and the passage is a text of its own, gated in the
    place; inside one text the label governs its paragraph alone.)"""

    URN = T + "prayer:amidah/tefillah/opening"
    SEGMENTS = [
        ("<b>שְׁמַע</b> קוֹלֵנוּ", "Hear our voice"),
        ("וּשְׁמַע תְּפִלָתֵֽנוּ*", "and hear our prayer*"),
        ("כִּי אַתָּה שׁוֹמֵֽעַ", "for You hear"),
        ("שׁוֹמֵֽעַ תְּפִלָּה:", "Who hears prayers."),
        (
            "",
            "<small>*One may add the following prayer for sustenance, at this point</small>",
        ),
        ("<small>אַתָּה הוּא הַזָּן וּמְפַרְנֵס</small>", ""),
    ]

    def table(self):
        import re as _re

        from opensiddur.importer.sefaria.conditions import Conditions, RubricCondition

        return Conditions(
            rubrics=(
                RubricCondition(
                    _re.compile("^One may add the following prayer for sustenance"),
                    {"practice": {"parnasah-petition": True}},
                ),
            )
        )

    def block(self, segments):
        from opensiddur.importer.sefaria.align import align_leaf

        table = self.table()
        leaf = Leaf(
            ("L",),
            (("L", "L"),),
            tuple(h for h, _ in segments),
            tuple(e for _, e in segments),
        )
        (block,) = [
            i
            for i in divide(
                align_leaf(leaf, None, lambda t: table.for_rubric(t) is not None).pairs
            )
            if isinstance(i, TextBlock)
        ]
        return block

    def test_the_passage_moves_to_the_word_as_a_paragraph_the_rubric_governs(self):
        block = self.block(self.SEGMENTS)
        self.assertEqual(
            [plain_text(p.he) for p in block.pairs],
            [
                "שְׁמַע קוֹלֵנוּ",
                "וּשְׁמַע תְּפִלָתֵֽנוּ",
                "",
                "אַתָּה הוּא הַזָּן וּמְפַרְנֵס",
                "כִּי אַתָּה שׁוֹמֵֽעַ",
                "שׁוֹמֵֽעַ תְּפִלָּה:",
            ],
        )
        self.assertTrue(block.pairs[2].paragraph_label)
        self.assertEqual(
            plain_text(block.pairs[2].en),
            "One may add the following prayer for sustenance, at this point",
        )
        he = parse(
            text_body(
                self.URN,
                block,
                [1, 2, 3, 4, 5],
                "he",
                Notes("note"),
                conditions=self.table(),
            )
        )
        (conditional,) = he.xpath("//j:conditional", namespaces=NS)
        self.assertEqual(
            conditional.xpath(".//tei:f/@name", namespaces=NS), ["parnasah-petition"]
        )
        end = he.xpath("//j:endConditional", namespaces=NS)[0]
        # the conditional holds the moved paragraph (phrase 3) only, and closes before phrase 4
        inside = conditional.xpath(
            "following-sibling::tei:milestone[@unit='phrase'][@corresp]", namespaces=NS
        )
        self.assertEqual(
            inside[0].get("corresp"), T + "metsudah:amidah/tefillah/opening/3"
        )
        self.assertEqual(
            end.xpath(
                "following-sibling::tei:milestone[@corresp][1]/@corresp", namespaces=NS
            ),
            [T + "metsudah:amidah/tefillah/opening/4"],
        )


# The fast-day Minchah: the book prints Aneinu once, inside Shema Koleinu, with the Chazzan's seal
# after it; after Geulah it says the Chazzan says Aneinu there, as a blessing of its own.
FAST_MINCHAH = {
    "all": [
        {"holiday-aggregate": {"minor-fast": True}},
        {"service-time": {"minha": True}},
    ]
}
READER_ANEINU = {
    "all": [
        FAST_MINCHAH,
        {"recitation": {"repetition": True}},
        {"quorum": {"minyan": True}},
    ]
}
SILENT_ANEINU = {"all": [FAST_MINCHAH, {"recitation": {"repetition": False}}]}
GEULLAH, REFUAH = T + "prayer:amidah/geullah", T + "prayer:amidah/refuah"
TEFILLAH_OPENING, TEFILLAH_SEAL = (
    T + "prayer:amidah/tefillah/opening",
    T + "prayer:amidah/tefillah/seal",
)
ANEINU, ANEINU_SEAL = (
    T + "prayer:amidah/aneinu/opening",
    T + "prayer:amidah/aneinu/seal",
)
MINCHAH_LEAF = (
    ("<b>רְאֵה</b> נָא בְעָנְיֵנוּ", "Look upon our affliction"),
    (
        "",
        "<small>(On Fast Days, the Chazzan says “Answer us” and concludes, “Blessed are . . . Who responds "
        "at times of trouble.”)</small>",
    ),
    ("<b>רְפָאֵנוּ</b> יְהֹוָה וְנֵרָפֵא", "Heal us"),
    ("<b>שְׁמַע</b> קוֹלֵנוּ", "Hear our voice"),
    (
        "",
        "<small>On Fast days during Mincha, the following petition is added here:</small>",
    ),
    ("<b>עֲנֵנוּ</b> יְהֹוָה עֲנֵנוּ", "Answer us"),
    (
        "",
        "<small>Continue: “for You hear the prayers.” The Chazzan, however, concludes:</small>",
    ),
    ("<b>בָּרוּךְ</b> אַתָּה יְהֹוָה הָעוֹנֶה לְעַמּוֹ יִשְׂרָאֵל בְּעֵת צָרָה", "Blessed are You"),
    ("<b>כִּי</b> אַתָּה שׁוֹמֵעַ תְּפִלַּת כָּל פֶּה", "for You hear"),
)


def aneinu_table():
    from opensiddur.importer.sefaria.conditions import Conditions, RubricCondition

    return Conditions(
        rubrics=(
            RubricCondition(re.compile("^On Fast days during Mincha"), SILENT_ANEINU),
            RubricCondition(
                re.compile(r"^\(On Fast Days, the Chazzan says .Answer us."),
                READER_ANEINU,
                says=(ANEINU, ANEINU_SEAL),
            ),
            RubricCondition(
                re.compile(
                    r"^Continue: .for You hear the prayers\.. The Chazz?an, however, concludes:"
                ),
                READER_ANEINU,
                navigation=True,
                moved=True,
            ),
        )
    )


class Settings:
    """Declared feature values, as the compiler's settings lookup gives them."""

    def __init__(self, **values):
        self.values = values

    def get_active_setting(self, fs_type, feature_name):
        return self.values.get(f"{fs_type.removeprefix('opensiddur:')}/{feature_name}")


def said(body, settings) -> list[str]:
    """The transclusions a place says under ``settings``, in order: those every conditional around
    them decides true."""
    from opensiddur.exporter.condition_eval import (
        TriState,
        evaluate_condition,
        parse_condition_element,
    )

    open_: dict[str, bool] = {}
    out = []
    for element in body.iter():
        name = etree.QName(element).localname
        if name == "conditional":
            open_[element.get(XML_ID)] = (
                evaluate_condition(parse_condition_element(element), settings)
                is TriState.TRUE
            )
        elif name == "endConditional":
            open_.pop(element.get("target").lstrip("#"))
        elif name == "transclude" and all(open_.values()):
            out.append(element.get("target"))
    return out


class TestTheChazzansAneinu(unittest.TestCase):
    URNS = (GEULLAH, REFUAH, TEFILLAH_OPENING, ANEINU, ANEINU_SEAL, TEFILLAH_SEAL)

    def place(self, lang="en", segments=MINCHAH_LEAF, **kwargs):
        from opensiddur.importer.sefaria.tei_builder import leaf_body

        leaf = Leaf(
            ("L",),
            (("L", "L"),),
            tuple(h for h, _ in segments),
            tuple(e for _, e in segments),
        )
        items = divide(align_leaf(leaf).pairs)
        texts = [i for i in items if isinstance(i, TextBlock)]
        self.assertEqual(len(texts), len(self.URNS))
        urns = {id(b): u for b, u in zip(texts, self.URNS)}
        return parse(
            leaf_body(
                T + "siddur:x",
                ("L", "L"),
                items,
                urns,
                lang,
                Notes("n"),
                conditions=aneinu_table(),
                **kwargs,
            )
        )

    def test_the_chazzan_says_aneinu_and_its_seal_after_geulah_and_the_silent_prayer_inside_shema_koleinu(
        self,
    ):
        body = self.place()
        fast = {
            "holiday-aggregate/minor-fast": True,
            "service-time/minha": True,
            "quorum/minyan": True,
        }
        self.assertEqual(
            said(body, Settings(**fast, **{"recitation/repetition": True})),
            [GEULLAH, ANEINU, ANEINU_SEAL, REFUAH, TEFILLAH_OPENING, TEFILLAH_SEAL],
        )
        self.assertEqual(
            said(body, Settings(**fast, **{"recitation/repetition": False})),
            [GEULLAH, REFUAH, TEFILLAH_OPENING, ANEINU, TEFILLAH_SEAL],
        )
        ordinary = {"holiday-aggregate/minor-fast": False, "service-time/minha": True}
        for repetition in (True, False):
            self.assertEqual(
                said(
                    body, Settings(**ordinary, **{"recitation/repetition": repetition})
                ),
                [GEULLAH, REFUAH, TEFILLAH_OPENING, TEFILLAH_SEAL],
            )

    def test_the_rubric_after_geulah_is_the_note_of_the_chazzans_aneinu(self):
        body = self.place()
        first = body.xpath("//j:conditional", namespaces=NS)[0]
        self.assertIn(
            "the Chazzan says",
            "".join(first.xpath("tei:note", namespaces=NS)[0].itertext()),
        )
        # the seal's rubric, which says to continue with כי אתה שומע, is navigation: not written
        self.assertNotIn("however, concludes", "".join(body.itertext()))
        self.assertEqual(
            body.xpath(
                "count(//j:transclude[@target=$u])", u=ANEINU_SEAL, namespaces=NS
            ),
            1,
        )

    def test_a_volume_that_prints_no_seal_says_aneinu_alone(self):
        segments = tuple(s for k, s in enumerate(MINCHAH_LEAF) if k not in (6, 7))
        self.URNS = (GEULLAH, REFUAH, TEFILLAH_OPENING, ANEINU, TEFILLAH_SEAL)
        body = self.place(
            segments=segments,
            printed={GEULLAH, REFUAH, TEFILLAH_OPENING, ANEINU, TEFILLAH_SEAL},
        )
        fast = {
            "holiday-aggregate/minor-fast": True,
            "service-time/minha": True,
            "quorum/minyan": True,
            "recitation/repetition": True,
        }
        self.assertEqual(
            said(body, Settings(**fast)),
            [GEULLAH, ANEINU, REFUAH, TEFILLAH_OPENING, TEFILLAH_SEAL],
        )
        # The rubric, which names the seal the volume does not print, is an instruction inside the
        # conditional: as its note it would be dropped exactly when Aneinu is said.
        first = body.xpath("//j:conditional", namespaces=NS)[0]
        self.assertFalse(first.xpath("tei:note", namespaces=NS))
        instruction = first.xpath(
            "following-sibling::*[1][self::tei:note[@type='instruction']]",
            namespaces=NS,
        )
        self.assertIn(
            "Who responds at times of trouble", "".join(instruction[0].itertext())
        )

    def test_where_the_rubric_is_only_reprinted_it_says_nothing(self):
        # Maariv reprints the rubric, and declares no service: an undated book must not say Aneinu
        import dataclasses

        from opensiddur.importer.sefaria.conditions import Conditions

        table = aneinu_table()
        rubrics = tuple(
            dataclasses.replace(r, not_at=(T + "siddur:x",)) if r.says else r
            for r in table.rubrics
        )
        from opensiddur.importer.sefaria.tei_builder import leaf_body

        segments = MINCHAH_LEAF[:3]
        leaf = Leaf(
            ("L",),
            (("L", "L"),),
            tuple(h for h, _ in segments),
            tuple(e for _, e in segments),
        )
        items = divide(align_leaf(leaf).pairs)
        texts = [i for i in items if isinstance(i, TextBlock)]
        urns = {id(b): u for b, u in zip(texts, (GEULLAH, REFUAH))}
        body = parse(
            leaf_body(
                T + "siddur:x",
                ("L", "L"),
                items,
                urns,
                "en",
                Notes("n"),
                conditions=Conditions(rubrics=rubrics),
                printed=set(self.URNS),
            )
        )
        self.assertEqual(
            [t.get("target") for t in body.xpath("//j:transclude", namespaces=NS)],
            [GEULLAH, REFUAH],
        )
        conditional = body.xpath("//j:conditional", namespaces=NS)[0]
        self.assertFalse(conditional.xpath("tei:note", namespaces=NS))
        self.assertIn(
            "the Chazzan says",
            "".join(
                body.xpath("//tei:note[@type='instruction']", namespaces=NS)[
                    0
                ].itertext()
            ),
        )

    def test_a_moved_rubric_before_a_text_no_rubric_says_is_an_error(self):
        from opensiddur.importer.sefaria.conditions import Conditions, ConditionsError

        table = Conditions(
            rubrics=tuple(r for r in aneinu_table().rubrics if not r.says)
        )
        from opensiddur.importer.sefaria.tei_builder import leaf_body

        leaf = Leaf(
            ("L",),
            (("L", "L"),),
            tuple(h for h, _ in MINCHAH_LEAF),
            tuple(e for _, e in MINCHAH_LEAF),
        )
        items = divide(align_leaf(leaf).pairs)
        texts = [i for i in items if isinstance(i, TextBlock)]
        urns = {id(b): u for b, u in zip(texts, self.URNS)}
        with self.assertRaisesRegex(ConditionsError, "moved rubric"):
            leaf_body(
                T + "siddur:x",
                ("L", "L"),
                items,
                urns,
                "en",
                Notes("n"),
                conditions=table,
            )

    def test_the_seal_its_rubric_opens_is_said_after_geulah_alone(self):
        # The rubric before the seal opens the seal's block (``leading``), as the weekday siddur
        # prints it: still not written there.
        from opensiddur.importer.sefaria.tei_builder import leaf_body

        leaf = Leaf(
            ("L",),
            (("L", "L"),),
            tuple(h for h, _ in MINCHAH_LEAF),
            tuple(e for _, e in MINCHAH_LEAF),
        )
        items = divide(align_leaf(leaf).pairs)
        rubric = items[-3]
        seal = items[-2]
        lead = rubric.pairs[0]
        seal = TextBlock(seal.head, [lead, *seal.pairs])
        items = [*items[:-3], seal, items[-1]]
        texts = [i for i in items if isinstance(i, TextBlock)]
        urns = {id(b): u for b, u in zip(texts, self.URNS)}
        body = parse(
            leaf_body(
                T + "siddur:x",
                ("L", "L"),
                items,
                urns,
                "en",
                Notes("n"),
                conditions=aneinu_table(),
                leading={id(seal): lead},
            )
        )
        self.assertEqual(
            body.xpath(
                "count(//j:transclude[@target=$u])", u=ANEINU_SEAL, namespaces=NS
            ),
            1,
        )
        self.assertNotIn("however, concludes", "".join(body.itertext()))

    def test_a_rubric_that_says_texts_the_volume_does_not_print_is_an_error(self):
        from opensiddur.importer.sefaria.conditions import ConditionsError

        with self.assertRaises(ConditionsError):
            self.place(printed={GEULLAH, REFUAH, TEFILLAH_OPENING, TEFILLAH_SEAL})


class TestARunsEndVerseInsideAPhrase(unittest.TestCase):
    def test_the_next_verse_of_a_run_opens_where_the_verse_before_ends(self):
        # Song of Songs 3:7-8 in a paragraph, with no sof pasuq between the verses
        (block,) = blocks(
            [("<b>אַחַת</b> שְׁתַּיִם שָׁלֹשׁ אַרְבַּע חָמֵשׁ שֵׁשׁ", "One two three four five six")]
        )
        first, second = T + "bible:song_of_songs/3/7", T + "bible:song_of_songs/3/8"
        xml = text_body(
            T + "bible:song_of_songs/3/7-8",
            block,
            [1],
            "he",
            Notes("note"),
            (),
            {(0, 0): first},
            {first: 3, second: 3},
            verse_texts={second: tuple(words("אַרְבַּע חָמֵשׁ שֵׁשׁ"))},
            pending_verses=(second,),
        )
        marks = [
            m.get("corresp")
            for m in parse(xml).xpath("//tei:milestone[@unit='verse']", namespaces=NS)
        ]
        self.assertEqual(marks, [first, second, None])
