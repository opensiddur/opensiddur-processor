import unittest

SAMPLE_HTML = """
<table>
<tr>
<td><div class="liturgy"><h>קַדֵּשׁ</h></div></td>
<td><div class="english"><h3>Sanctification of the Day</h3><p>Kadesh</p></div></td>
</tr>
<tr>
<td><div class="liturgy">וַֽיְהִי־עֶ֥רֶב</div></td>
<td><div class="english"><p>Evening came</p></div></td>
</tr>
</table>
"""

HALLEL_NIRTZAH_HTML = """
<table>
<tr>
<td><div class="liturgy">הַלֵּל<br /></div></td>
<td><div class="english"><h3>Songs of Praise</h3></div></td>
</tr>
<tr>
<td><div class="liturgy">לֹא לָנוּ</div></td>
<td><div class="english"><p>Not unto us</p></div></td>
</tr>
<tr>
<td><div class="liturgy">נִרְצָה<br /></div></td>
<td><div class="english"><h3>Concluding Songs</h3></div></td>
</tr>
<tr>
<td><div class="liturgy">חֲסַל סִדּוּר פֶּסַח<br />כְּכָׇל מִשְׁפָּטוֹ</div></td>
<td><div class="english"><p>Completed</p><p>According to law</p></div></td>
</tr>
</table>
"""


#: A section heading followed by a subsection that opens mid-section with no h3 of its own.
#: The subsection is recognised by its incipit, and its first line is running text, not a head.
SUBSECTION_INCIPIT_HTML = """
<table>
<tr>
<td><div class="liturgy">מַגִּיד<br /></div></td>
<td><div class="english"><h3>Discussing the Exodus</h3></div></td>
</tr>
<tr>
<td><div class="liturgy">מַצָּה זוּ שֶׁאָנוּ אוֹכְלִים</div></td>
<td><div class="english"><p>This matzah that we eat</p></div></td>
</tr>
</table>
"""

#: A rubric the source marks with an instruction span, which must become a tei:note rather
#: than stay in the running text.
INSTRUCTION_HTML = """
<table>
<tr>
<td><div class="liturgy">קַדֵּשׁ<br /></div></td>
<td><div class="english"><h3>Sanctification of the Day</h3></div></td>
</tr>
<tr>
<td><div class="liturgy">וַֽיְהִי־עֶ֥רֶב</div></td>
<td><div class="english"><span class="instruction">(On Shabbat begin here.)</span>
<p>And there was evening</p></div></td>
</tr>
</table>
"""


class TestParseCompilation(unittest.TestCase):
    def test_parse_rows_extracts_h3_and_content(self) -> None:
        from opensiddur.importer.feinstein_haggadah.parse_compilation import (
            build_section_contents,
            parse_rows,
        )

        rows = parse_rows({"content": SAMPLE_HTML})
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0].h3_title, "Sanctification of the Day")
        self.assertIn("קַדֵּשׁ", rows[0].hebrew)
        self.assertIn("Evening came", rows[1].english)

        contents = build_section_contents(rows)
        self.assertIn("qaddesh", contents)
        qaddesh = contents["qaddesh"]
        self.assertEqual(qaddesh.blocks[0].kind, "head")
        self.assertIn("קַדֵּשׁ", qaddesh.blocks[0].hebrew)
        self.assertEqual(qaddesh.blocks[1].kind, "paragraph")

    def test_nirtzah_heading_goes_to_nirtzah_not_hallel(self) -> None:
        from opensiddur.importer.feinstein_haggadah.parse_compilation import (
            build_section_contents,
            parse_rows,
        )

        contents = build_section_contents(parse_rows({"content": HALLEL_NIRTZAH_HTML}))
        hallel = contents["hallel"]
        nirtzah = contents["nirtzah"]
        self.assertEqual(hallel.blocks[0].kind, "head")
        self.assertEqual(hallel.blocks[0].hebrew, "הַלֵּל")
        self.assertFalse(any("נִרְצָה" in block.hebrew for block in hallel.blocks))
        self.assertEqual(nirtzah.blocks[0].kind, "head")
        self.assertEqual(nirtzah.blocks[0].hebrew, "נִרְצָה")
        chasal = contents["chasal_siddur_pesach"]
        self.assertEqual(chasal.blocks[0].kind, "paragraph")
        self.assertTrue(chasal.blocks[0].hebrew.startswith("חֲסַל סִדּוּר פֶּסַח"))

    def test_subsection_incipit_is_not_head(self) -> None:
        """A subsection recognised by its incipit opens with text, not with a heading.

        Only a row carrying its own h3 supplies a head; an incipit match splits the section
        but the matched line is the subsection's first paragraph.
        """
        from opensiddur.importer.feinstein_haggadah.parse_compilation import (
            build_section_contents,
            parse_rows,
        )

        contents = build_section_contents(
            parse_rows({"content": SUBSECTION_INCIPIT_HTML})
        )
        matzah = contents["matzah_zu"]
        self.assertEqual(matzah.blocks[0].kind, "paragraph")
        self.assertIn("מַצָּה זוּ", matzah.blocks[0].hebrew)
        self.assertFalse(any(block.kind == "head" for block in matzah.blocks))
        # The parent keeps its own h3-supplied head and does not swallow the subsection.
        self.assertEqual(contents["maggid"].blocks[0].kind, "head")

    def test_english_instructions_become_notes(self) -> None:
        from opensiddur.importer.feinstein_haggadah.parse_compilation import (
            _clean_html_cell,
            build_section_contents,
            parse_rows,
            split_parenthetical_instructions,
        )

        parts = split_parenthetical_instructions(
            _clean_html_cell(
                '<span class="instruction">(On Shabbat begin here.)</span>'
                '<span class="instruction">(Recite quietly:)</span> And there was evening'
            )
        )
        self.assertEqual(
            [(p.kind, p.text) for p in parts[:2]],
            [
                ("instruction", "On Shabbat begin here."),
                ("instruction", "Recite quietly:"),
            ],
        )
        self.assertEqual(parts[2].kind, "paragraph")
        self.assertFalse(any(p.governs or p.governed for p in parts))

        contents = build_section_contents(parse_rows({"content": INSTRUCTION_HTML}))
        qaddesh = contents["qaddesh"]
        instructions = [b for b in qaddesh.blocks if b.kind == "instruction"]
        self.assertTrue(instructions)
        self.assertIn("Shabbat", instructions[0].english)
        # The rubric leaves the running text; it must not be repeated there.
        paragraphs = [b for b in qaddesh.blocks if b.kind == "paragraph"]
        self.assertTrue(paragraphs)
        self.assertNotIn("On Shabbat", " ".join(b.english for b in paragraphs))


class TestConditionalSegmentation(unittest.TestCase):
    """Where the parentheses fall relative to a rubric's span says whether it governs text.

    See ``parse_compilation.split_parenthetical_instructions``.
    """

    def _split(self, raw: str):
        from opensiddur.importer.feinstein_haggadah.parse_compilation import (
            _clean_html_cell,
            split_parenthetical_instructions,
        )

        return split_parenthetical_instructions(_clean_html_cell(raw))

    def test_paren_inside_the_span_is_a_plain_rubric(self) -> None:
        (segment,) = self._split(
            '<span class="instruction">(On Shabbat begin here.)</span>'
        )
        self.assertEqual(
            (segment.kind, segment.text), ("instruction", "On Shabbat begin here.")
        )
        self.assertFalse(segment.governs)

    def test_paren_around_the_span_governs_the_text_that_follows(self) -> None:
        rubric, text = self._split(
            '(<span class="instruction">on Shabbat say:</span> Sabbaths for rest and)'
        )
        self.assertEqual((rubric.text, rubric.governs), ("on Shabbat say:", True))
        self.assertEqual((text.text, text.governed), ("Sabbaths for rest and", True))

    def test_paren_straddling_the_span_governs_too(self) -> None:
        rubric, text = self._split(
            '<span class="instruction">(some add:</span> to Pharaoh)'
        )
        self.assertEqual((rubric.text, rubric.governs), ("some add:", True))
        self.assertEqual((text.text, text.governed), ("to Pharaoh", True))

    def test_rubric_keeps_its_own_nested_parentheses(self) -> None:
        """The source writes '(?!)' inside this rubric; a non-nesting scan truncates it."""
        rubric, text = self._split(
            '(<span class="instruction">Alternately, if people are present who did not'
            " eat (?!) they respond:</span> May His name be blessed.)"
        )
        self.assertEqual(
            rubric.text,
            "Alternately, if people are present who did not eat (?!) they respond:",
        )
        self.assertEqual(text.text, "May His name be blessed.")

    def test_parentheses_without_a_span_stay_inline(self) -> None:
        """A translator's gloss is not a rubric, and reads as parenthetical text."""
        (segment,) = self._split(
            "You defeated the prince of Harosheth (Sisera) with the stars"
        )
        self.assertEqual(segment.kind, "paragraph")
        self.assertIn("(Sisera)", segment.text)

    def test_nested_spans_close_at_the_right_tag(self) -> None:
        rubric, text = self._split(
            '(<span class="instruction">say <span class="x">now</span>:</span> the words)'
        )
        self.assertEqual((rubric.text, rubric.governs), ("say now:", True))
        self.assertEqual(text.text, "the words")


#: A song in one cell, its stanzas set apart by ``&nbsp;`` lines, as the compilation gives
#: Echad Mi Yodea.
STANZA_HTML = """
<table>
<tr>
<td><div class="liturgy">אֶחָד מִי יוֹדֵעַ.<br />
אֶחָד אֲנִי יוֹדֵעַ.<br />
&nbsp;<br />
שְׁנַיִם מִי יוֹדֵעַ.<br />
שְׁנַיִם אֲנִי יוֹדֵעַ.<br />
</div></td>
<td><div class="english">Who knows one?<br />
I know one!<br />
&nbsp;<br />
Who knows two?<br />
I know two!<br />
</div></td>
</tr>
</table>
"""

#: The footnote plugin's markup for a scripture citation, as the compilation has it.
FOOTNOTE_CELL = (
    "went down to Egypt.\u201d"
    '<span class="footnote_referrer"><a role="button" tabindex="0">'
    '<sup id="footnote_plugin_tooltip__1_9" class="footnote_plugin_tooltip_text">[9]</sup>'
    '</a><span id="footnote_plugin_tooltip_text__1_9" class="footnote_tooltip">'
    " Joshua 24:2-4&nbsp;</span></span>"
    "<script type=\"text/javascript\"> jQuery('#footnote_plugin_tooltip__1_9').tooltip({"
    " tip: '#x', offset: [0, 0], });</script>&nbsp;"
)


class TestStanzas(unittest.TestCase):
    def test_each_stanza_of_a_song_is_a_paragraph_in_both_languages(self) -> None:
        from opensiddur.importer.feinstein_haggadah.parse_compilation import (
            build_section_contents,
            parse_rows,
        )

        blocks = build_section_contents(parse_rows({"content": STANZA_HTML}))[
            "echad_mi_yodea"
        ].blocks
        hebrew = [b.hebrew for b in blocks if b.hebrew]
        english = [b.english for b in blocks if b.english]
        self.assertEqual(
            hebrew,
            ["אֶחָד מִי יוֹדֵעַ.\nאֶחָד אֲנִי יוֹדֵעַ.", "שְׁנַיִם מִי יוֹדֵעַ.\nשְׁנַיִם אֲנִי יוֹדֵעַ."],
        )
        self.assertEqual(
            english, ["Who knows one?\nI know one!", "Who knows two?\nI know two!"]
        )
        self.assertTrue(all(b.starts_paragraph for b in blocks))

    def test_a_song_not_listed_as_stanzaic_stays_one_paragraph(self) -> None:
        from opensiddur.importer.feinstein_haggadah.parse_compilation import (
            CompilationRow,
            _split_row_into_stanzas,
        )

        row = CompilationRow(
            "a\nb", "c\nd", hebrew_stanzas=["a", "b"], english_stanzas=["c", "d"]
        )
        self.assertEqual(_split_row_into_stanzas(row, "addir_hu"), [row])

    def test_unequal_stanza_counts_are_refused(self) -> None:
        from opensiddur.importer.feinstein_haggadah.parse_compilation import (
            CompilationRow,
            _split_row_into_stanzas,
        )

        row = CompilationRow(
            "a\nb", "c\nd", hebrew_stanzas=["a", "b"], english_stanzas=["c\nd"]
        )
        with self.assertRaises(ValueError):
            _split_row_into_stanzas(row, "chad_gadya")

    def test_a_misplaced_blank_line_is_corrected(self) -> None:
        from opensiddur.importer.feinstein_haggadah.parse_compilation import (
            _with_corrected_breaks,
        )
        from opensiddur.importer.feinstein_haggadah.sections import (
            StanzaBreakCorrection,
        )

        correction = StanzaBreakCorrection(opens=("c",), continues=("e",))
        self.assertEqual(
            _with_corrected_breaks(["a\nb\nc\nd", "e\nf"], correction),
            ["a\nb", "c\nd\ne\nf"],
        )


class TestFootnotes(unittest.TestCase):
    def test_a_footnote_leaves_its_text_between_sentinels_and_drops_its_mark(
        self,
    ) -> None:
        from opensiddur.importer.feinstein_haggadah.parse_compilation import (
            NOTE_CLOSE,
            NOTE_OPEN,
            _clean_html_cell,
        )

        self.assertEqual(
            _clean_html_cell(FOOTNOTE_CELL),
            f"went down to Egypt.\u201d{NOTE_OPEN}Joshua 24:2-4{NOTE_CLOSE}",
        )

    def test_footnotes_become_anchors_and_standoff_notes(self) -> None:
        from opensiddur.importer.feinstein_haggadah.parse_compilation import (
            NOTE_CLOSE,
            NOTE_OPEN,
        )
        from opensiddur.importer.feinstein_haggadah.tei_builder import (
            footnote_standoff,
        )

        body, standoff = footnote_standoff(
            f"<tei:p>One.{NOTE_OPEN}Psalms 1{NOTE_CLOSE} Two.{NOTE_OPEN}Psalms 2"
            f"{NOTE_CLOSE}</tei:p>"
        )
        self.assertEqual(
            body,
            '<tei:p>One.<tei:anchor xml:id="note_1"/> Two.'
            '<tei:anchor xml:id="note_2"/></tei:p>',
        )
        self.assertIn(
            '<tei:note type="commentary" n="2" target="#note_2">'
            "<tei:p>Psalms 2</tei:p></tei:note>",
            standoff,
        )
        self.assertTrue(standoff.startswith('<tei:standOff type="notes">'))

    def test_a_body_without_footnotes_has_no_standoff(self) -> None:
        from opensiddur.importer.feinstein_haggadah.tei_builder import (
            footnote_standoff,
        )

        self.assertEqual(
            footnote_standoff("<tei:p>x</tei:p>"), ("<tei:p>x</tei:p>", "")
        )


class TestRelocatedRubrics(unittest.TestCase):
    def test_a_transcluded_text_loses_the_rubric_its_place_sets(self) -> None:
        from opensiddur.importer.feinstein_haggadah.parse_compilation import (
            drop_relocated_rubrics,
        )
        from opensiddur.importer.feinstein_haggadah.sections import (
            SectionContent,
            TextBlock,
        )

        rubric = (
            "On the second night of Passover, the first night of the Omer is counted:"
        )
        section = SectionContent(
            slug="sefirat_haomer",
            blocks=[
                TextBlock(kind="head", english="Sefirat HaOmer"),
                TextBlock(kind="instruction", english=rubric, starts_paragraph=True),
                TextBlock(kind="paragraph", english="Blessed are You"),
            ],
        )
        drop_relocated_rubrics({"sefirat_haomer": section})
        self.assertEqual(
            [(b.kind, b.english, b.starts_paragraph) for b in section.blocks],
            [
                ("head", "Sefirat HaOmer", False),
                ("paragraph", "Blessed are You", True),
            ],
        )

    def test_a_different_opening_rubric_is_kept(self) -> None:
        from opensiddur.importer.feinstein_haggadah.parse_compilation import (
            drop_relocated_rubrics,
        )
        from opensiddur.importer.feinstein_haggadah.sections import (
            SectionContent,
            TextBlock,
        )

        section = SectionContent(
            slug="sefirat_haomer",
            blocks=[
                TextBlock(kind="instruction", english="Stand.", starts_paragraph=True)
            ],
        )
        drop_relocated_rubrics({"sefirat_haomer": section})
        self.assertEqual(len(section.blocks), 1)


class TestRefrainExpansion(unittest.TestCase):
    def test_the_refrain_is_written_out_after_each_stanza(self) -> None:
        from opensiddur.importer.feinstein_haggadah.parse_compilation import (
            STANZA_MARK,
            _expand_refrain,
        )
        from opensiddur.importer.feinstein_haggadah.sections import RefrainExpansion

        expansion = RefrainExpansion(refrain=(1, 3), groups=(1, 2))
        self.assertEqual(
            _expand_refrain("A\nr1\nr2\nB\nC\nD", expansion, "song"),
            f"{STANZA_MARK}A\nr1\nr2\n{STANZA_MARK}B\nr1\nr2\n"
            f"{STANZA_MARK}C\nD\nr1\nr2",
        )

    def test_a_cell_of_the_wrong_length_is_refused(self) -> None:
        from opensiddur.importer.feinstein_haggadah.parse_compilation import (
            _expand_refrain,
        )
        from opensiddur.importer.feinstein_haggadah.sections import RefrainExpansion

        with self.assertRaises(ValueError):
            _expand_refrain(
                "A\nr1\nB", RefrainExpansion(refrain=(1, 2), groups=(2,)), "song"
            )

    def test_stanza_marks_become_numbered_stanza_milestones(self) -> None:
        from opensiddur.importer.feinstein_haggadah.parse_compilation import (
            STANZA_MARK,
        )
        from opensiddur.importer.feinstein_haggadah.tei_builder import (
            stanza_milestones,
        )

        self.assertEqual(
            stanza_milestones(
                f"<tei:p>{STANZA_MARK}a {STANZA_MARK}b</tei:p>", "addir_hu"
            ),
            '<tei:p><tei:milestone unit="stanza" n="1" '
            'corresp="urn:x-opensiddur:text:haggadah:nirtzah/addir_hu/1"/>a '
            '<tei:milestone unit="stanza" n="2" '
            'corresp="urn:x-opensiddur:text:haggadah:nirtzah/addir_hu/2"/>b</tei:p>',
        )


class TestTeiBuilder(unittest.TestCase):
    def test_index_body_includes_head_and_transcludes(self) -> None:
        from opensiddur.importer.feinstein_haggadah.sections import (
            SectionContent,
            TextBlock,
        )
        from opensiddur.importer.feinstein_haggadah.tei_builder import index_body

        section = SectionContent(
            slug="nirtzah",
            blocks=[TextBlock(kind="head", hebrew="נִרְצָה")],
        )
        body = index_body("nirtzah", ["chasal_siddur_pesach"], section, lang="he")
        self.assertIn("<tei:head>נִרְצָה</tei:head>", body)
        self.assertIn("nirtzah/chasal_siddur_pesach", body)
        self.assertNotIn("<tei:p>נִרְצָה</tei:p>", body)

    def test_content_body_emits_milestone_urns(self) -> None:
        from opensiddur.importer.feinstein_haggadah.sections import (
            SectionContent,
            TextBlock,
        )
        from opensiddur.importer.feinstein_haggadah.tei_builder import content_body

        section = SectionContent(
            slug="karpas",
            blocks=[
                TextBlock(kind="head", hebrew="קַדֵּשׁ"),
                TextBlock(
                    kind="paragraph",
                    hebrew="בָּרוּךְ",
                    starts_paragraph=True,
                ),
            ],
        )
        body = content_body("karpas", section, lang="he")
        self.assertIn(
            '<tei:milestone unit="paragraph" n="1" corresp="urn:x-opensiddur:text:haggadah:karpas/1"/>',
            body,
        )
        self.assertIn("<tei:head>קַדֵּשׁ</tei:head>", body)

    def test_content_body_emits_instruction_notes(self) -> None:
        from opensiddur.importer.feinstein_haggadah.sections import (
            SectionContent,
            TextBlock,
        )
        from opensiddur.importer.feinstein_haggadah.tei_builder import content_body

        section = SectionContent(
            slug="karpas",
            blocks=[
                TextBlock(kind="head", english="Sanctification of the Day"),
                TextBlock(
                    kind="instruction",
                    english="On Shabbat begin here.",
                    starts_paragraph=True,
                ),
                TextBlock(
                    kind="paragraph",
                    english="Blessed are You",
                    starts_paragraph=False,
                ),
            ],
        )
        body = content_body("karpas", section, lang="en")
        self.assertIn(
            '<tei:note type="instruction">On Shabbat begin here.</tei:note>', body
        )
        self.assertNotIn("(On Shabbat begin here.)", body)


if __name__ == "__main__":
    unittest.main()
