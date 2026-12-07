"""The link past an undecided passage, after the rubric that announces it.

typography.markers.skip_link. The electronic book's side is tested with the rest of the
book in test_html_book.py (TestSkipLink); this holds the setting's per-format default and
the PDF's side, reledmac.xslt and its preamble.
"""

import re
import unittest

from opensiddur.exporter.html.css import xslt_parameters
from opensiddur.exporter.tex.typography_tex import build_typography_preamble
from opensiddur.exporter.typography import (
    SkipLinkConfig,
    TypographyConfig,
    skip_link_enabled,
)
from opensiddur.tests.exporter.stylesheet_helpers import transform

ON = {"markers": {"skip_link": {"enabled": True}}}

_FS = (
    '<tei:fs type="opensiddur:override"><tei:f name="brit-milah">'
    '<tei:binary value="true"/></tei:f></tei:fs>'
)


def _document(body: str) -> str:
    return (
        '<tei:TEI xmlns:tei="http://www.tei-c.org/ns/1.0" '
        'xmlns:j="http://jewishliturgy.org/ns/jlptei/2" xml:lang="en">'
        f"<tei:text><tei:body><tei:div>{body}</tei:div></tei:body></tei:text>"
        "</tei:TEI>"
    )


def _scope(xml_id: str, rubric: str = "On Hanukkah add:", marked: bool = False) -> str:
    note = f'<tei:note type="instruction">{rubric}</tei:note>' if rubric else ""
    kind = ' type="marked"' if marked else ""
    return (
        f'<j:conditional xml:id="{xml_id}"{kind}>{note}{_FS}</j:conditional>'
        f'<tei:p>al hanissim</tei:p><j:endConditional target="#{xml_id}"/>'
    )


def _body(tex: str) -> str:
    return tex.split(r"\begin{document}", 1)[1]


def _links(tex: str) -> list[str]:
    return re.findall(r"\\OSCondSkip\{([^}]*)\}", _body(tex))


def _labels(tex: str) -> list[str]:
    return re.findall(r"\\label\{(oscskip:[^}]*)\}", _body(tex))


class TestTheDefaultFollowsTheOutput(unittest.TestCase):
    def test_unset_is_on_in_an_electronic_book_and_off_in_a_pdf(self):
        unset = SkipLinkConfig()
        self.assertTrue(skip_link_enabled(unset, electronic=True))
        self.assertFalse(skip_link_enabled(unset, electronic=False))

    def test_a_setting_holds_for_both(self):
        for enabled in (True, False):
            config = SkipLinkConfig(enabled=enabled)
            for electronic in (True, False):
                with self.subTest(enabled=enabled, electronic=electronic):
                    self.assertIs(skip_link_enabled(config, electronic), enabled)

    def test_the_electronic_book_is_given_the_resolved_value(self):
        self.assertIs(xslt_parameters(TypographyConfig())["skip-link"], True)
        off = TypographyConfig.model_validate(
            {"markers": {"skip_link": {"enabled": False}}}
        )
        self.assertIs(xslt_parameters(off)["skip-link"], False)


class TestPreamble(unittest.TestCase):
    def test_nothing_is_defined_by_default(self):
        self.assertNotIn("OSCondSkip", build_typography_preamble(TypographyConfig()))

    def test_the_link_is_defined_when_on(self):
        preamble = build_typography_preamble(
            TypographyConfig.model_validate(
                {"markers": {"skip_link": {"enabled": True, "symbol": "⤓"}}}
            )
        )
        self.assertIn(r"\newcommand{\OSCondSkipSymbol}{⤓}", preamble)
        self.assertIn(r"\newcommand{\OSCondSkip}[1]", preamble)
        self.assertIn(r"\hyperref[#1]", preamble)


class TestPdf(unittest.TestCase):
    def test_off_by_default(self):
        tex = transform(_document(_scope("a")))
        self.assertEqual(_links(tex), [])
        self.assertEqual(_labels(tex), [])

    def test_the_rubric_links_to_the_end_of_its_block_scope(self):
        tex = transform(_document(_scope("a") + "<tei:p>after</tei:p>"), ON)
        (link,) = _links(tex)
        self.assertEqual(_labels(tex), [link])
        body = _body(tex)
        # On the rubric's own line: inside its macro's argument, after its words.
        rubric = body[body.index(r"\OSInstructionBlock{") :]
        self.assertLess(rubric.index("On Hanukkah add:"), rubric.index(r"\OSCondSkip"))
        self.assertIn(r"\OSCondSkip{" + link + "}}al hanissim", rubric)
        # After the closing rule, before what follows the passage.
        label = body.index(r"\label{" + link + "}")
        self.assertLess(body.index(r"\OSCondEndBlock"), label)
        self.assertLess(label, body.index("after"))
        self.assertLess(body.index("al hanissim"), label)

    def test_an_inline_scope(self):
        tex = transform(
            _document(
                "<tei:p>before "
                + _scope("a").replace("<tei:p>al hanissim</tei:p>", "inside")
                + " after</tei:p>"
            ),
            ON,
        )
        (link,) = _links(tex)
        self.assertEqual(_labels(tex), [link])
        body = _body(tex)
        self.assertLess(body.index("inside"), body.index(r"\label{" + link + "}"))

    def test_a_rubric_that_opens_the_scope(self):
        tex = transform(
            _document(
                f'<j:conditional xml:id="a">{_FS}</j:conditional>'
                '<tei:note type="instruction">On Hanukkah add:</tei:note>'
                '<tei:p>al hanissim</tei:p><j:endConditional target="#a"/>'
            ),
            ON,
        )
        (link,) = _links(tex)
        self.assertEqual(_labels(tex), [link])

    def test_no_link_without_a_rubric(self):
        for marked in (False, True):
            with self.subTest(marked=marked):
                tex = transform(_document(_scope("a", rubric="", marked=marked)), ON)
                self.assertEqual(_links(tex), [])
                self.assertEqual(_labels(tex), [])

    def test_each_scope_links_to_its_own_end(self):
        tex = transform(_document(_scope("a") + _scope("b")), ON)
        links = _links(tex)
        self.assertEqual(len(set(links)), 2)
        self.assertEqual(_labels(tex), links)

    def test_no_link_past_an_unpaired_opener(self):
        tex = transform(
            _document(
                f'<j:conditional xml:id="a"><tei:note type="instruction">Say:</tei:note>'
                f"{_FS}</j:conditional><tei:p>x</tei:p>"
            ),
            ON,
        )
        self.assertEqual(_links(tex), [])

    def test_parallel_columns_each_link_to_their_own_end(self):
        """Pairing copies a rubric out of its tree, away from its scope's closer, so the
        label is recorded on the rubric before the copy is made."""

        def column(role: str, lang: str, xml_id: str, words: str) -> str:
            return (
                f'<p:parallelItem role="{role}" xml:lang="{lang}">'
                '<tei:div corresp="urn:x-opensiddur:text:siddur:unit">'
                f'<j:conditional xml:id="{xml_id}">'
                '<tei:note type="instruction" xml:lang="en">On Hanukkah add:</tei:note>'
                f"{_FS}</j:conditional><tei:p>{words}</tei:p>"
                f'<j:endConditional target="#{xml_id}"/><tei:p>{words}</tei:p>'
                "</tei:div></p:parallelItem>"
            )

        xml = (
            '<tei:TEI xmlns:tei="http://www.tei-c.org/ns/1.0" '
            'xmlns:j="http://jewishliturgy.org/ns/jlptei/2" '
            'xmlns:p="http://jewishliturgy.org/ns/processing" xml:lang="he">'
            '<tei:text><tei:body><p:parallel column-order="primary_first">'
            + column("primary", "he", "h", "על הנסים")
            + column("parallel", "en", "e", "For the miracles")
            + "</p:parallel></tei:body></tei:text></tei:TEI>"
        )
        tex = transform(xml, ON, **{"instructions-from": "both"})
        links = _links(tex)
        self.assertEqual(len(set(links)), 2)
        self.assertEqual(sorted(_labels(tex)), sorted(links))


class TestPdfCollapsedRow(unittest.TestCase):
    """A block only one item of which sets text is set once, across the page, from that
    item. The other item's closers are not set, so the labels its links go to are set
    from the item that is."""

    @staticmethod
    def _xml(hebrew_closes: bool) -> str:
        def opening(role: str, lang: str, xml_id: str, words: str) -> str:
            return (
                f'<p:parallelItem role="{role}" xml:lang="{lang}">'
                f'<j:conditional xml:id="{xml_id}">'
                '<tei:note type="instruction" xml:lang="en">On Hanukkah add:</tei:note>'
                f"{_FS}</j:conditional><tei:p>{words}</tei:p></p:parallelItem>"
            )

        hebrew_end = '<j:endConditional target="#h"/>' if hebrew_closes else ""
        return (
            '<tei:TEI xmlns:tei="http://www.tei-c.org/ns/1.0" '
            'xmlns:j="http://jewishliturgy.org/ns/jlptei/2" '
            'xmlns:p="http://jewishliturgy.org/ns/processing" xml:lang="he">'
            '<tei:text><tei:body><p:parallel column-order="primary_first">'
            + opening("primary", "he", "h", "על הנסים")
            + opening("parallel", "en", "e", "For the miracles")
            + '</p:parallel><p:parallel column-order="primary_first">'
            f'<p:parallelItem role="primary" xml:lang="he">{hebrew_end}'
            "<tei:p>מודים</tei:p></p:parallelItem>"
            '<p:parallelItem role="parallel" xml:lang="en">'
            '<j:endConditional target="#e"/></p:parallelItem>'
            "</p:parallel></tei:body></tei:text></tei:TEI>"
        )

    def test_at_the_set_items_closer(self):
        tex = transform(self._xml(hebrew_closes=True), ON)
        links = _links(tex)
        self.assertEqual(len(set(links)), 2)
        self.assertEqual(sorted(_labels(tex)), sorted(links))

    def test_after_the_text_when_the_set_item_has_no_closer(self):
        tex = transform(self._xml(hebrew_closes=False), ON)
        (link,) = _links(tex)
        self.assertEqual(_labels(tex), [link])
        body = _body(tex)
        self.assertLess(body.index("מודים"), body.index(r"\label{" + link + "}"))

    def test_blocks_inside_a_division_are_not_collapsed(self):
        """There both items are flattened into one stream, closers and all."""
        xml = (
            self._xml(hebrew_closes=True)
            .replace("<tei:body>", "<tei:body><tei:div>")
            .replace("</tei:body>", "</tei:div></tei:body>")
        )
        tex = transform(xml, ON)
        links = _links(tex)
        self.assertEqual(len(set(links)), 2)
        self.assertEqual(sorted(_labels(tex)), sorted(links))

    def test_nothing_when_off(self):
        tex = transform(self._xml(hebrew_closes=False))
        self.assertEqual(_labels(tex), [])
