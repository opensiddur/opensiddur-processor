import unittest

from lxml import etree as E

from opensiddur.importer.siddur_expanded.compose import Composer
from opensiddur.importer.siddur_expanded.xml import NS, J, T


def tree(body):
    return E.fromstring(f'<tei:div xmlns:tei="{T}" xmlns:j="{J}">{body}</tei:div>')


class TestUnwrapBeforeHeads(unittest.TestCase):
    def test_expanded_unit_before_a_heading_is_spliced_in(self):
        root = tree(
            '<tei:head>A</tei:head><tei:div><j:transclude target="x"/>'
            '<j:conditional xml:id="c"/><j:transclude target="y"/>'
            '<j:endConditional target="#c"/></tei:div><tei:head>B</tei:head>'
        )
        Composer.unwrap_before_heads(root)
        self.assertEqual(root.xpath("tei:div", namespaces=NS), [])
        self.assertEqual(
            [E.QName(c).localname for c in root],
            [
                "head",
                "transclude",
                "conditional",
                "transclude",
                "endConditional",
                "head",
            ],
        )

    def test_unit_with_an_open_scope_or_heading_stays_whole(self):
        root = tree(
            '<tei:div><j:conditional xml:id="c"/><j:transclude target="y"/></tei:div>'
            "<tei:div><tei:head>H</tei:head></tei:div><tei:head>B</tei:head>"
        )
        Composer.unwrap_before_heads(root)
        self.assertEqual(len(root.xpath("tei:div", namespaces=NS)), 2)

    def test_a_unit_marked_as_a_text_is_spliced_in_too(self):
        root = tree(
            '<tei:div sameAs="urn:x"><j:transclude target="x"/></tei:div>'
            '<tei:div corresp="urn:y"><j:transclude target="y"/></tei:div>'
            "<tei:head>B</tei:head>"
        )
        Composer.unwrap_before_heads(root)
        self.assertEqual(
            [E.QName(c).localname for c in root], ["transclude", "div", "head"]
        )

    def test_unit_with_no_heading_after_it_stays_whole(self):
        root = tree(
            '<tei:head>A</tei:head><tei:div><j:transclude target="x"/></tei:div>'
        )
        Composer.unwrap_before_heads(root)
        self.assertEqual(len(root.xpath("tei:div", namespaces=NS)), 1)
