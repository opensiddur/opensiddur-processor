import unittest

from lxml import etree

from opensiddur.importer.util.block_milestones import (
    hoist_block_milestones,
    hoist_block_milestones_in_text,
)

NS = 'xmlns:tei="http://www.tei-c.org/ns/1.0"'


def body(inner: str) -> str:
    return f"<tei:body {NS}>{inner}</tei:body>"


def hoisted(inner: str) -> tuple[int, str]:
    root = etree.fromstring(body(inner))
    moved = hoist_block_milestones(root)
    text = etree.tostring(root, encoding="unicode")
    prefix = f"<tei:body {NS}>"
    return moved, text[len(prefix) : -len("</tei:body>")]


M = '<tei:milestone unit="{unit}" corresp="urn:x-opensiddur:text:test:{name}"/>'
END = '<tei:milestone unit="{unit}"/>'


def start(name, unit="prayer-part"):
    return M.format(unit=unit, name=name)


def end(unit="prayer-part"):
    return END.format(unit=unit)


class TestHoistBlockMilestones(unittest.TestCase):
    def test_whole_paragraph(self):
        moved, text = hoisted(f"<tei:p>{start('a')}Words.{end()}</tei:p>")
        self.assertEqual(moved, 1)
        self.assertEqual(text, f"{start('a')}<tei:p>Words.</tei:p>{end()}")

    def test_whole_line_group_with_leading_page_break(self):
        moved, text = hoisted(
            f'<tei:lg><tei:pb n="5"/>{start("s", "stanza")}'
            f"<tei:l>One</tei:l><tei:l>Two</tei:l>{end('stanza')}</tei:lg>"
        )
        self.assertEqual(moved, 1)
        self.assertEqual(
            text,
            f'<tei:pb n="5"/>{start("s", "stanza")}'
            f"<tei:lg><tei:l>One</tei:l><tei:l>Two</tei:l></tei:lg>{end('stanza')}",
        )

    def test_choice_among_page_breaks_stays_in_the_block(self):
        # one text printed twice: each printing's page break in its own wording option
        J = 'xmlns:j="http://jewishliturgy.org/ns/jlptei/2"'
        breaks = (
            f'<tei:choice><j:option {J} corresp="a"><tei:pb n="5"/></j:option>'
            f'<j:option {J} corresp="b"/></tei:choice>'
        )
        moved, text = hoisted(f"<tei:p>{breaks}{start('a')}Words.{end()}</tei:p>")
        self.assertEqual(moved, 1)
        self.assertEqual(text, f"{start('a')}<tei:p>{breaks}Words.</tei:p>{end()}")

    def test_choice_of_words_is_not_a_page_break(self):
        J = 'xmlns:j="http://jewishliturgy.org/ns/jlptei/2"'
        words = (
            f'<tei:choice><j:option {J} corresp="a">One</j:option>'
            f'<j:option {J} corresp="b">Two</j:option></tei:choice>'
        )
        inner = f"<tei:p>{words}{start('a')}Words.{end()}</tei:p>"
        self.assertEqual(hoisted(inner), (0, inner))

    def test_nested_units_move_outer_outermost(self):
        # A stanza contains prayer parts, so a stanza that is one prayer part opens first.
        moved, text = hoisted(
            f"<tei:p>{start('s', 'stanza')}{start('part')}Words."
            f"{end()}{end('stanza')}</tei:p>"
        )
        self.assertEqual(moved, 2)
        self.assertEqual(
            text,
            f"{start('s', 'stanza')}{start('part')}<tei:p>Words.</tei:p>"
            f"{end()}{end('stanza')}",
        )

    def test_surrounding_text_and_tails_are_kept(self):
        moved, text = hoisted(
            f"<tei:div><tei:p>{start('a')} Words <tei:hi>here</tei:hi> end.{end()}</tei:p>"
            "after</tei:div>"
        )
        self.assertEqual(moved, 1)
        self.assertEqual(
            text,
            f"<tei:div>{start('a')}<tei:p> Words <tei:hi>here</tei:hi> end.</tei:p>"
            f"{end()}after</tei:div>",
        )

    def test_inner_units_of_another_kind_stay(self):
        inner = (
            f"{start('v1', 'verse')}One.{end('verse')} {start('v2', 'verse')}Two."
            f"{end('verse')}"
        )
        moved, text = hoisted(f"<tei:p>{start('part')}{inner}{end()}</tei:p>")
        self.assertEqual(moved, 1)
        self.assertEqual(text, f"{start('part')}<tei:p>{inner}</tei:p>{end()}")

    def test_unit_starting_mid_block_stays(self):
        source = f"<tei:p>Before {start('a')}words.{end()}</tei:p>"
        self.assertEqual(hoisted(source), (0, source))

    def test_unit_ending_mid_block_stays(self):
        source = f"<tei:p>{start('a')}words.{end()} after</tei:p>"
        self.assertEqual(hoisted(source), (0, source))

    def test_two_units_of_one_kind_in_a_block_stay(self):
        source = f"<tei:p>{start('a')}One. {start('b')}Two.{end()}</tei:p>"
        self.assertEqual(hoisted(source), (0, source))

    def test_unit_running_past_the_block_stays(self):
        source = f"<tei:p>{start('a')}One.</tei:p><tei:p>Two.{end()}</tei:p>"
        self.assertEqual(hoisted(source), (0, source))

    def test_terminator_of_another_unit_does_not_close(self):
        source = f"<tei:p>{start('a')}One.{end('stanza')}</tei:p>"
        self.assertEqual(hoisted(source), (0, source))

    def test_unit_ended_by_the_next_units_block(self):
        moved, text = hoisted(
            f"<tei:lg><tei:l>{start('1', 'stanza')}One</tei:l>"
            f'<tei:pb n="2"/><tei:l>{start("2", "stanza")}Two</tei:l>'
            f"<tei:l>{start('3', 'stanza')}Three{end('stanza')}</tei:l></tei:lg>"
        )
        self.assertEqual(moved, 3)
        self.assertEqual(
            text,
            f"<tei:lg>{start('1', 'stanza')}<tei:l>One</tei:l>"
            f'<tei:pb n="2"/>{start("2", "stanza")}<tei:l>Two</tei:l>'
            f"{start('3', 'stanza')}<tei:l>Three</tei:l>{end('stanza')}</tei:lg>",
        )

    def test_unit_ended_by_a_following_milestone(self):
        moved, text = hoisted(f"<tei:p>{start('a')}One.</tei:p>{start('b')}")
        self.assertEqual(moved, 1)
        self.assertEqual(text, f"{start('a')}<tei:p>One.</tei:p>{start('b')}")

    def test_unit_followed_by_text_or_a_block_of_other_words_stays(self):
        for after in ("loose text", "<tei:p>Two.</tei:p>"):
            source = f"<tei:p>{start('a')}One.</tei:p>{after}"
            self.assertEqual(hoisted(source), (0, source))

    def test_reference_units_stay(self):
        for unit in ("verse", "chapter", "half-verse", "aliyah.annual", "parsha"):
            with self.subTest(unit=unit):
                source = f"<tei:p>{start('a', unit)}One.{end(unit)}</tei:p>"
                self.assertEqual(hoisted(source), (0, source))

    def test_unit_ended_inside_the_block_by_a_containing_unit_stays(self):
        # A stanza contains prayer parts, so the stanza opening mid-block ends the part there.
        source = f"<tei:p>{start('a')}One. {start('s', 'stanza')}Two.{end()}</tei:p>"
        self.assertEqual(hoisted(source), (0, source))

    def test_unit_ended_inside_the_block_by_path_depth_stays(self):
        # Units outside refdb's containment table end at any URN no deeper than theirs.
        petition = '<tei:milestone unit="petition" corresp="urn:x-opensiddur:text:prayer:amidah/petition/1"/>'
        verse = (
            '<tei:milestone unit="verse" corresp="urn:x-opensiddur:text:bible:b/1/1"/>'
        )
        source = f'<tei:p>{petition}Words {verse}more.<tei:milestone unit="petition"/></tei:p>'
        self.assertEqual(hoisted(source), (0, source))

    def test_same_unit_nested_in_a_child_is_seen(self):
        moved, text = hoisted(
            f"<tei:lg>{start('1', 'stanza')}<tei:l>A</tei:l>"
            f"<tei:l>{start('2', 'stanza')}B</tei:l>{end('stanza')}</tei:lg>"
        )
        # Only the second stanza, which is its whole line, moves; the line group holds both.
        self.assertEqual(moved, 1)
        self.assertEqual(
            text,
            f"<tei:lg>{start('1', 'stanza')}<tei:l>A</tei:l>"
            f"{start('2', 'stanza')}<tei:l>B</tei:l>{end('stanza')}</tei:lg>",
        )

    def test_one_pass_reaches_the_outermost_block(self):
        source = (
            f"<tei:lg><tei:l>{start('1', 'stanza')}Line{end('stanza')}</tei:l></tei:lg>"
        )
        moved, text = hoisted(source)
        self.assertEqual(moved, 2)
        self.assertEqual(
            text,
            f"{start('1', 'stanza')}<tei:lg><tei:l>Line</tei:l></tei:lg>{end('stanza')}",
        )
        self.assertEqual(hoisted(text), (0, text))

    def test_pretty_printed_blocks_get_milestones_on_lines_of_their_own(self):
        moved, text = hoisted(f"\n  <tei:p>{start('a')}Words.{end()}</tei:p>\n")
        self.assertEqual(moved, 1)
        self.assertEqual(
            text,
            f"\n  {start('a')}\n  <tei:p>Words.</tei:p>\n  {end()}\n",
        )

    def test_text_unchanged_when_nothing_moves(self):
        source = body("<tei:p></tei:p>") + "\n"
        self.assertIs(hoist_block_milestones_in_text(source), source)

    def test_text_that_is_not_xml_is_left_alone(self):
        self.assertEqual(hoist_block_milestones_in_text("<tei:p>"), "<tei:p>")

    def test_declaration_and_leading_comment_kept_verbatim(self):
        prolog = "<?xml version='1.0' encoding='UTF-8'?>\n<!-- generated -->\n"
        source = prolog + body(f"<tei:p>{start('a')}Words.{end()}</tei:p>") + "\n"
        self.assertEqual(
            hoist_block_milestones_in_text(source),
            prolog + body(f"{start('a')}<tei:p>Words.</tei:p>{end()}") + "\n",
        )

    def test_content_outside_the_root_is_kept(self):
        prolog = (
            "<?xml version='1.0' encoding='UTF-8'?>\n"
            '<?xml-model href="schema.rng"?>\n<!-- generated -->\n'
        )
        source = (
            prolog
            + body(f"<tei:p>{start('a')}Words.{end()}</tei:p>")
            + "\n<!-- end -->\n"
        )
        self.assertEqual(
            hoist_block_milestones_in_text(source),
            prolog
            + body(f"{start('a')}<tei:p>Words.</tei:p>{end()}")
            + "\n<!-- end -->\n",
        )

    def test_document_type_declaration_with_internal_subset_is_kept(self):
        prolog = '<!DOCTYPE TEI [\n  <!ENTITY note "a > b">\n]>\n'
        source = prolog + body(f"<tei:p>{start('a')}Words.{end()}</tei:p>")
        self.assertEqual(
            hoist_block_milestones_in_text(source),
            prolog + body(f"{start('a')}<tei:p>Words.</tei:p>{end()}"),
        )

    def test_scanning_around_the_root_is_linear(self):
        import time

        from opensiddur.importer.util.block_milestones import (
            _epilog_start,
            _prolog_end,
        )

        for repeated in ["<?" + "?><?" * 20000, "<!--" + "--><!--" * 20000]:
            began = time.monotonic()
            _prolog_end(repeated)
            _epilog_start(repeated)
            self.assertLess(time.monotonic() - began, 1)

    def test_text_rewritten_when_a_unit_moves(self):
        source = body(f"<tei:p>{start('a')}Words.{end()}</tei:p>") + "\n"
        self.assertEqual(
            hoist_block_milestones_in_text(source),
            body(f"{start('a')}<tei:p>Words.</tei:p>{end()}") + "\n",
        )


if __name__ == "__main__":
    unittest.main()
