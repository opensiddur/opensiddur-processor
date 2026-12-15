"""An in-place printing's page break lives in its home (#453); invented documents."""

import unittest

from lxml import etree

from opensiddur.importer.heidenheim_1965.units import (
    first_target,
    place_printing_breaks,
    printed_wording,
    printing_page,
)
from opensiddur.importer.marmorstein_rosh_hashanah_2.assembly import Spine

TEI = "http://www.tei-c.org/ns/1.0"
J = "http://jewishliturgy.org/ns/jlptei/2"
X = "{http://www.w3.org/XML/1998/namespace}"
NS = {"tei": TEI, "j": J}
URN = "urn:x-opensiddur:text:prayer:invented"
NIGHT = "urn:x-opensiddur:condition:prayer:invented/night_printing"
MORNING = "urn:x-opensiddur:condition:prayer:invented/morning_printing"


def xml(text):
    return etree.fromstring(f'<w xmlns="{TEI}" xmlns:j="{J}">{text}</w>')


def page(n):
    return etree.fromstring(f'<pb xmlns="{TEI}" n="{n}" ed="1965" facs="f{n}"/>')


class TestPrintingPage(unittest.TestCase):
    def test_the_break_is_split_from_the_content(self):
        nodes = list(xml(f'<pb n="3" ed="1965"/><j:transclude target="{URN}"/>'))
        found, rest = printing_page(nodes, "invented")
        self.assertEqual(found.get("n"), "3")
        self.assertEqual([etree.QName(n).localname for n in rest], ["transclude"])

    def test_a_printing_turning_a_page_is_refused(self):
        nodes = list(xml('<pb n="3"/><p>a<pb n="4"/>b</p>'))
        with self.assertRaisesRegex(ValueError, "turns none, not 2"):
            printing_page(nodes, "invented")

    def test_a_break_inside_the_content_is_refused(self):
        nodes = list(xml('<p>a<pb n="4"/>b</p>'))
        with self.assertRaisesRegex(ValueError, "opens its content"):
            printing_page(nodes, "invented")


class TestPrintedWording(unittest.TestCase):
    def test_the_features_declared_true(self):
        nodes = list(
            xml(
                '<j:declare><fs><f name="a"><binary value="true"/></f>'
                '<f name="b"><binary value="false"/></f>'
                '<f name="c"><symbol value="x"/></f></fs></j:declare>'
            )
        )
        self.assertEqual(printed_wording(nodes), {"a"})

    def test_the_first_transclusion_without_its_project(self):
        nodes = list(
            xml(
                f'<p><j:transclude target="{URN}@invented-he"/></p>'
                f'<j:transclude target="{URN}/b"/>'
            )
        )
        self.assertEqual(first_target(nodes, "invented"), URN)


def home(options=False):
    words = (
        f'<choice><j:option corresp="{NIGHT}">אב</j:option>'
        f'<j:option corresp="{MORNING}">אב׳</j:option></choice>'
        if options
        else "אב"
    )
    return etree.fromstring(
        f'<TEI xmlns="{TEI}" xmlns:j="{J}"><text><body><div>'
        f'<p><milestone unit="part" corresp="{URN}"/>{words} גד</p>'
        "</div></body></text></TEI>"
    )


class TestPlacePrintingBreaks(unittest.TestCase):
    def test_a_break_per_printing_opens_the_text(self):
        root = home()
        place_printing_breaks(
            [root],
            [
                ("night", page(1), "day/maariv", URN, set()),
                ("morning", page(8), "day/shacharit", URN, set()),
            ],
        )
        paragraph = root.find(".//tei:p", NS)
        names = [etree.QName(n).localname for n in paragraph]
        self.assertEqual(names, ["milestone", "pb", "pb"])
        breaks = paragraph.findall("tei:pb", NS)
        self.assertEqual(
            [b.get("ed") for b in breaks], ["1965 day/maariv", "1965 day/shacharit"]
        )
        self.assertEqual(
            [b.get(X + "id") for b in breaks], ["printing_night", "printing_morning"]
        )
        self.assertIsNone(paragraph.find("tei:milestone", NS).tail)
        self.assertEqual(breaks[-1].tail, "אב גד")

    def test_printings_that_differ_in_words_keep_their_break_in_their_option(self):
        root = home(options=True)
        place_printing_breaks(
            [root],
            [
                ("night", page(1), "day/maariv", URN, {NIGHT}),
                ("morning", page(8), "day/shacharit", URN, {MORNING}),
            ],
        )
        choices = root.findall(".//tei:p/tei:choice", NS)
        self.assertEqual(len(choices), 2)
        placed = choices[0]
        self.assertEqual(
            [
                (o.get("corresp"), [b.get("n") for b in o.findall("tei:pb", NS)])
                for o in placed.findall("j:option", NS)
            ],
            [(NIGHT, ["1"]), (MORNING, ["8"])],
        )

    def test_printings_in_the_same_words_are_plain_breaks(self):
        root = home(options=True)
        place_printing_breaks(
            [root],
            [
                ("night", page(1), "day/maariv", URN, set()),
                ("morning", page(8), "day/shacharit", URN, set()),
            ],
        )
        self.assertEqual(len(root.findall(".//tei:p/tei:pb", NS)), 2)

    def test_a_text_outside_the_homes_is_refused(self):
        with self.assertRaisesRegex(ValueError, "in 0 homes"):
            place_printing_breaks(
                [home()], [("x", page(1), "day/maariv", URN + "/other", set())]
            )

    def test_a_printing_must_name_its_section(self):
        with self.assertRaisesRegex(ValueError, "named by its siddur: section"):
            place_printing_breaks([home()], [("x", page(1), "maariv", URN, set())])

    def test_a_div_home_holds_the_break_first(self):
        root = etree.fromstring(
            f'<TEI xmlns="{TEI}"><text><body><div corresp="{URN}">'
            "<p>אב</p></div></body></text></TEI>"
        )
        place_printing_breaks([root], [("night", page(1), "day/maariv", URN, set())])
        div = root.find(".//tei:div", NS)
        self.assertEqual(etree.QName(div[0]).localname, "pb")


class TestPrintedIn(unittest.TestCase):
    SIDDUR = "urn:x-opensiddur:text:siddur:"

    def spine(self):
        return etree.fromstring(
            f'<div xmlns="{TEI}" corresp="{self.SIDDUR}day/shacharit">'
            f'<div corresp="{self.SIDDUR}day/shacharit/blessings"><p/></div></div>'
        )

    def test_the_nearest_section_is_the_printing(self):
        paragraph = self.spine().find(".//tei:p", NS)
        Spine.printed_in(
            paragraph, {"stem": "x", "printing": "day/shacharit/blessings"}
        )

    def test_an_enclosing_section_is_not_the_printing(self):
        paragraph = self.spine().find(".//tei:p", NS)
        with self.assertRaisesRegex(ValueError, "printed in day/shacharit/blessings"):
            Spine.printed_in(paragraph, {"stem": "x", "printing": "day/shacharit"})


if __name__ == "__main__":
    unittest.main()
