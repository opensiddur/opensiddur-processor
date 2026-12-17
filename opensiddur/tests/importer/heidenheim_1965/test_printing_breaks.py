"""An in-place printing's page breaks live in its home (#453); invented documents."""

import unittest

from lxml import etree

from opensiddur.importer.heidenheim_1965.canonical_printings import in_place_breaks
from opensiddur.importer.heidenheim_1965.units import (
    _place_inside,
    in_place_unit,
    place_printing_breaks,
    printed_wording,
    printing_pages,
    printing_turns,
)
from opensiddur.importer.heidenheim_1965.volume import Volume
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


class TestPrintingPages(unittest.TestCase):
    def test_the_break_is_split_from_the_content(self):
        nodes = list(xml(f'<pb n="3" ed="1965"/><j:transclude target="{URN}@x-he"/>'))
        pages, rest = printing_pages(nodes, "invented")
        self.assertEqual([(p.get("n"), t) for p, t in pages], [("3", URN)])
        self.assertEqual([etree.QName(n).localname for n in rest], ["transclude"])

    def test_each_page_turn_opens_the_text_after_it(self):
        nodes = list(
            xml(
                f'<pb n="3"/><j:declare/><j:transclude target="{URN}/a"/>'
                f'<p><j:transclude target="{URN}/b"/><pb n="4"/>'
                f'<j:transclude target="{URN}/c"/></p>'
            )
        )
        pages, rest = printing_pages(nodes, "invented")
        self.assertEqual(
            [(p.get("n"), t) for p, t in pages], [("3", URN + "/a"), ("4", URN + "/c")]
        )
        self.assertEqual(len(rest), 3)
        self.assertIsNone(rest[2].find(f"{{{TEI}}}pb"))

    def test_a_break_inside_the_content_is_refused(self):
        nodes = list(xml(f'<j:transclude target="{URN}"/><pb n="4"/>'))
        with self.assertRaisesRegex(ValueError, "opens its content"):
            printing_pages(nodes, "invented")

    def test_a_page_after_the_last_text_is_refused(self):
        nodes = list(xml(f'<pb n="3"/><j:transclude target="{URN}"/><pb n="4"/>'))
        with self.assertRaisesRegex(ValueError, "opens a text"):
            printing_pages(nodes, "invented")


class TestPlaceInside(unittest.TestCase):
    def test_a_turn_is_found_at_its_word_whatever_order_its_marks_are_in(self):
        # The home's words keep the scan's mark order (dagesh before hiriq); the
        # printing names the word in NFC.
        stored = "\u05e9\u05c1\u05b8\u05dd \u05e4\u05bc\u05b4\u05ea"
        root = xml(f'<p><milestone unit="prayer"/>{stored}</p>')
        marker = page(24)
        _place_inside(
            root,
            root[0][0],
            "\u05e9\u05c1\u05b8\u05dd",
            "\u05e4\u05b4\u05bc\u05ea",
            marker,
            "invented",
        )
        self.assertIs(root[0][1], marker)
        self.assertEqual(marker.tail, "\u05e4\u05bc\u05b4\u05ea")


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
                ("night", [(page(1), URN)], "day/maariv", set()),
                ("morning", [(page(8), URN)], "day/shacharit", set()),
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
                ("night", [(page(1), URN)], "day/maariv", {NIGHT}),
                ("morning", [(page(8), URN)], "day/shacharit", {MORNING}),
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
                ("night", [(page(1), URN)], "day/maariv", set()),
                ("morning", [(page(8), URN)], "day/shacharit", set()),
            ],
        )
        self.assertEqual(len(root.findall(".//tei:p/tei:pb", NS)), 2)

    def test_a_lone_printing_in_its_own_words_keeps_its_break_in_its_option(self):
        # A book setting the home's own words (night) then links none of its pages: the
        # other wording has an empty option, since a choice needs two.
        root = home(options=True)
        place_printing_breaks(
            [root], [("morning", [(page(8), URN)], "day/shacharit", {MORNING})]
        )
        (placed, _) = root.findall(".//tei:p/tei:choice", NS)
        self.assertEqual(
            [
                (o.get("corresp"), [b.get("n") for b in o.findall("tei:pb", NS)])
                for o in placed.findall("j:option", NS)
            ],
            [(MORNING, ["8"]), (NIGHT, [])],
        )

    def test_a_printing_of_several_wordings_is_named_by_the_widest_choice(self):
        # Its spelling of one word it shares with a third printing; its punctuation,
        # one of three, is its own.
        shared = "urn:x-opensiddur:condition:prayer:invented/without_maqaf"
        root = etree.fromstring(
            f'<TEI xmlns="{TEI}" xmlns:j="{J}"><text><body><div>'
            f'<p><milestone unit="part" corresp="{URN}"/>'
            f'<choice><j:option corresp="{NIGHT}">א־ב</j:option>'
            f'<j:option corresp="{shared}">א ב</j:option></choice> '
            f'<choice><j:option corresp="{NIGHT}">גד</j:option>'
            f'<j:option corresp="{MORNING}">גד,</j:option>'
            f'<j:option corresp="{NIGHT}x">גד.</j:option></choice></p>'
            "</div></body></text></TEI>"
        )
        place_printing_breaks(
            [root],
            [("morning", [(page(8), URN)], "day/shacharit", {MORNING, shared})],
        )
        placed = root.find(".//tei:p/tei:choice", NS)
        self.assertEqual(placed.find("j:option", NS).get("corresp"), MORNING)

    def two_part_home(self):
        a = [f"urn:x-opensiddur:condition:prayer:invented/a/{n}" for n in "123"]
        b = [f"urn:x-opensiddur:condition:prayer:invented/b/{n}" for n in "123"]

        def choice(names, words):
            return (
                "<choice>"
                + "".join(
                    f'<j:option corresp="{n}">{words}{"׳" * i}</j:option>'
                    for i, n in enumerate(names)
                )
                + "</choice>"
            )

        root = etree.fromstring(
            f'<TEI xmlns="{TEI}" xmlns:j="{J}"><text><body><div>'
            f'<p><milestone unit="part" corresp="{URN}"/>'
            f"{choice(a, 'אב')} {choice(b, 'גד')}</p>"
            "</div></body></text></TEI>"
        )
        return root, a, b

    @staticmethod
    def placed(choice):
        return [
            (
                o.get("corresp"),
                [b.get("n") for b in o.iter(f"{{{TEI}}}pb")],
                [c.get("corresp") for c in o.iter(f"{{{J}}}option") if c is not o],
            )
            for o in choice.findall("j:option", NS)
        ]

    def test_a_printing_sharing_each_wording_is_named_by_two_together(self):
        # Its first words are another printing's, its last a third's: its break is
        # set only where both of its wordings are.
        root, a, b = self.two_part_home()
        place_printing_breaks(
            [root],
            [
                ("repetition", [(page(76), URN)], "day/shacharit", {a[1], b[1]}),
                ("musaf", [], None, {a[1], b[0]}),
                ("shacharit", [], None, {a[0], b[1]}),
            ],
        )
        placed = root.find(".//tei:p/tei:choice", NS)
        self.assertEqual(
            self.placed(placed),
            [(a[1], ["76"], [b[1], b[0], b[2]]), (a[0], [], []), (a[2], [], [])],
        )

    def test_a_printing_opening_in_shared_words_is_named_by_a_later_texts(self):
        # Its first text is worded as another printing's; its second, its own.
        a = [f"urn:x-opensiddur:condition:prayer:invented/a/{n}" for n in "12"]
        b = [f"urn:x-opensiddur:condition:prayer:invented/b/{n}" for n in "12"]
        root = etree.fromstring(
            f'<TEI xmlns="{TEI}" xmlns:j="{J}"><text><body><div><p>'
            f'<milestone unit="part" corresp="{URN}/a"/>'
            f'<choice><j:option corresp="{a[0]}">אב</j:option>'
            f'<j:option corresp="{a[1]}">אב׳</j:option></choice> '
            f'<milestone unit="part" corresp="{URN}/b"/>'
            f'<choice><j:option corresp="{b[0]}">גד</j:option>'
            f'<j:option corresp="{b[1]}">גד׳</j:option></choice>'
            "</p></div></body></text></TEI>"
        )
        place_printing_breaks(
            [root],
            [
                ("night", [(page(8), URN + "/a")], "day/maariv", {a[0], b[0]}),
                ("morning", [], None, {a[0], b[1]}),
            ],
        )
        placed = root.find(".//tei:p/tei:choice", NS)
        self.assertEqual(
            [o.get("corresp") for o in placed.findall("j:option", NS)], [b[0], b[1]]
        )
        self.assertEqual(placed.find("j:option/tei:pb", NS).get("n"), "8")

    def test_breaks_named_by_wordings_of_different_texts_are_separate_choices(self):
        # A book sets one option of each text's choice; one choice holding both
        # would set two.
        root, a, b = self.two_part_home()
        place_printing_breaks(
            [root],
            [
                ("night", [(page(1), URN)], "day/maariv", {a[1]}),
                ("appendix", [(page(21), URN)], "day/appendix", {b[2]}),
            ],
        )
        choices = root.findall(".//tei:p/tei:choice", NS)[:2]
        self.assertEqual(
            [[o.get("corresp") for o in c.findall("j:option", NS)] for c in choices],
            [[a[1], a[0], a[2]], [b[2], b[0], b[1]]],
        )

    def test_a_turn_in_a_printing_of_its_own_words_is_in_its_option(self):
        root = verses_home()
        pages = printing_turns([(page(2), URN)], host(), "he", "invented")
        root.find(".//tei:p", NS).append(
            etree.fromstring(
                f'<choice xmlns="{TEI}" xmlns:j="{J}">'
                f'<j:option corresp="{NIGHT}">טי</j:option>'
                f'<j:option corresp="{MORNING}">טי׳</j:option></choice>'
            )
        )
        place_printing_breaks([root], [("verses", pages, "day/shacharit", {MORNING})])
        turn = root.find(".//tei:pb[@n='3']", NS)
        self.assertEqual(turn.getparent().get("corresp"), MORNING)
        self.assertEqual(
            turn.getparent().getparent().getnext().tag, f"{{{J}}}divineName"
        )

    def test_a_translation_printed_twice_is_told_apart_by_the_wording_it_translates(
        self,
    ):
        # The English home has no options; each place declares its Hebrew printing.
        he_night = "urn:x-opensiddur:condition:prayer:invented/he/night_printing"
        he_morning = "urn:x-opensiddur:condition:prayer:invented/he/morning_printing"
        root = home()
        place_printing_breaks(
            [root],
            [
                ("night", [(page(1), URN)], "day/maariv", {he_night}),
                ("morning", [(page(8), URN)], "day/shacharit", {he_morning}),
            ],
        )
        choice = root.find(".//tei:p/tei:choice", NS)
        self.assertEqual(
            [
                (o.get("corresp"), [b.get("n") for b in o.findall("tei:pb", NS)])
                for o in choice.findall("j:option", NS)
            ],
            [(he_night, ["1"]), (he_morning, ["8"])],
        )

    def test_a_wording_with_no_other_to_choose_is_a_plain_break(self):
        root = etree.fromstring(
            f'<TEI xmlns="{TEI}" xmlns:j="{J}"><text><body><div>'
            f'<p><milestone unit="part" corresp="{URN}"/>'
            f'<choice><j:option corresp="{NIGHT}">אב</j:option></choice> גד</p>'
            "</div></body></text></TEI>"
        )
        place_printing_breaks(
            [root], [("night", [(page(1), URN)], "day/maariv", {NIGHT})]
        )
        self.assertEqual(root.find(".//tei:pb", NS).getparent().tag, f"{{{TEI}}}p")

    def test_a_turn_in_its_own_option_is_a_bare_break_there(self):
        root = etree.fromstring(
            f'<TEI xmlns="{TEI}" xmlns:j="{J}"><text><body><div corresp="{URN}">'
            f'<p><milestone unit="verse" corresp="{FRAGMENT}"/>אב '
            f'<choice><j:option corresp="{NIGHT}">גד הו</j:option>'
            f'<j:option corresp="{MORNING}">גד הו׳</j:option></choice> '
            f'<milestone unit="verse" corresp="{SECOND}"/>זח</p>'
            "</div></body></text></TEI>"
        )
        pages = printing_turns([(page(2), URN)], host(), "he", "invented")
        place_printing_breaks([root], [("verses", pages, "day/shacharit", {MORNING})])
        turn = root.find(".//tei:pb[@n='3']", NS)
        self.assertEqual(turn.getparent().get("corresp"), MORNING)
        self.assertEqual(turn.tail, "גד הו׳")
        night = root.find(f".//j:option[@corresp='{NIGHT}']", NS)
        self.assertEqual(len(night), 0)

    def test_a_text_outside_the_homes_is_refused(self):
        with self.assertRaisesRegex(ValueError, "in 0 homes"):
            place_printing_breaks(
                [home()], [("x", [(page(1), URN + "/other")], "day/maariv", set())]
            )

    def test_a_printing_must_name_its_section(self):
        with self.assertRaisesRegex(ValueError, "named by its siddur: section"):
            place_printing_breaks([home()], [("x", [(page(1), URN)], "maariv", set())])

    def test_a_div_home_holds_the_break_first(self):
        root = etree.fromstring(
            f'<TEI xmlns="{TEI}"><text><body><div corresp="{URN}">'
            "<p>אב</p></div></body></text></TEI>"
        )
        place_printing_breaks(
            [root], [("night", [(page(1), URN)], "day/maariv", set())]
        )
        div = root.find(".//tei:div", NS)
        self.assertEqual(etree.QName(div[0]).localname, "pb")


class TestPageTurns(unittest.TestCase):
    def test_a_page_turn_opens_its_text_in_the_home(self):
        root = etree.fromstring(
            f'<TEI xmlns="{TEI}"><text><body><div>'
            f'<p><milestone unit="part" corresp="{URN}/a"/>אב '
            f'<milestone unit="part" corresp="{URN}/b"/>גד</p>'
            "</div></body></text></TEI>"
        )
        place_printing_breaks(
            [root],
            [("night", [(page(1), URN + "/a"), (page(2), URN + "/b")], "day/x", set())],
        )
        breaks = root.findall(".//tei:pb", NS)
        self.assertEqual(
            [
                (b.get(X + "id"), b.get("ed"), b.getprevious().get("corresp"))
                for b in breaks
            ],
            [
                ("printing_night", "1965 day/x", URN + "/a"),
                ("printing_night_2", "1965 day/x", URN + "/b"),
            ],
        )

    def test_the_breaks_expected_in_the_home(self):
        def fragment(scan, page):
            return {"scan": scan, "printed_page": page, "text": "x"}

        readings = {
            "units": [
                {
                    "stem": "night",
                    "in_place": True,
                    "printing": "day/x",
                    "languages": {
                        "he": [
                            {"fragments": [fragment("s5", "1")]},
                            {"fragments": [fragment("s5", "1")]},
                            {"fragments": [fragment("s7", "2")]},
                        ]
                    },
                },
                {"stem": "module", "languages": {"he": []}},
            ]
        }
        volume = Volume("invented_item", {"he": "invented-he"}, None)
        found = in_place_breaks(readings, "he", volume)
        self.assertEqual(
            sorted((i, ed, n) for i, ed, n, _ in found),
            [
                ("printing_night", "1965 day/x", "1"),
                ("printing_night_2", "1965 day/x", "2"),
            ],
        )

    def test_a_page_already_open_is_numbered_either_way(self):
        """Day one leaves out the break of a page open in the spine; day two
        opens every printing with one. The home may hold either numbering."""
        readings = {
            "units": [
                {
                    "stem": "night",
                    "in_place": True,
                    "printing": "day/x",
                    "languages": {
                        "he": [
                            {
                                "fragments": [
                                    {
                                        "scan": "s5",
                                        "printed_page": "1",
                                        "page_start": False,
                                    },
                                    {"scan": "s6", "printed_page": "2"},
                                ]
                            }
                        ]
                    },
                }
            ]
        }
        volume = Volume("invented_item", {"he": "invented-he"}, None)
        found = in_place_breaks(readings, "he", volume)
        self.assertEqual(
            sorted((i, n) for i, _, n, _ in found),
            [
                ("printing_night", "1"),
                ("printing_night", "2"),
                ("printing_night_2", "2"),
            ],
        )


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


FRAGMENT = "urn:x-opensiddur:text:bible:invented/1"
SECOND = "urn:x-opensiddur:text:bible:invented/2"


def host(**extra):
    """An in-place host printing two verses, the first across a page turn."""
    return {
        "stem": "verses",
        "urn": URN,
        "printing": "day/shacharit",
        "in_place": True,
        "canonical_home": {"file": "verses_home", "urn": URN, "title": {"he": "x"}},
        "languages": {
            "he": [
                {
                    "paragraph": 1,
                    "canonical": FRAGMENT,
                    "fragments": [
                        {"scan": "s4", "printed_page": "2", "text": "אב"},
                        {"scan": "s6", "printed_page": "3", "text": "גד הו"},
                    ],
                },
                {
                    "paragraph": 1,
                    "canonical": SECOND,
                    "fragments": [{"scan": "s6", "printed_page": "3", "text": "זח"}],
                },
            ]
        },
        **extra,
    }


def verses_home():
    return etree.fromstring(
        f'<TEI xmlns="{TEI}" xmlns:j="{J}"><text><body><div corresp="{URN}">'
        f'<p><milestone unit="verse" corresp="{FRAGMENT}"/>אב <note>אב גד</note>'
        f'<j:divineName>גד</j:divineName> הו <milestone unit="verse" corresp="{SECOND}"/>'
        "זח</p></div></body></text></TEI>"
    )


class TestPageTurnsInsideAText(unittest.TestCase):
    def test_a_host_naming_its_printing_transcludes_its_whole_home(self):
        unit = in_place_unit(host())
        (segment,) = unit["languages"]["he"]
        self.assertEqual(segment["canonical"], URN)
        self.assertEqual(len(segment["fragments"]), 1)
        self.assertTrue(segment["fragments"][0]["page_start"])

    def test_its_opening_is_its_first_text_and_its_turns_follow(self):
        pages = printing_turns([(page(2), URN)], host(), "he", "invented")
        self.assertEqual([p[1] for p in pages], [FRAGMENT, FRAGMENT])
        self.assertEqual(pages[1][0].get("n"), "3")
        self.assertEqual(pages[1][2:], ("אב", "גד הו"))

    def test_a_caller_keeps_turns_between_texts_in_the_spine(self):
        caller = host()
        del caller["canonical_home"]
        pages = printing_turns(
            [(page(2), FRAGMENT), (page(3), SECOND)], caller, "he", "invented"
        )
        self.assertEqual([len(p) for p in pages], [2, 4, 2])

    def test_the_turn_is_set_at_its_word_in_the_home(self):
        root = verses_home()
        pages = printing_turns([(page(2), URN)], host(), "he", "invented")
        place_printing_breaks([root], [("verses", pages, "day/shacharit", set())])
        breaks = root.findall(".//tei:pb", NS)
        self.assertEqual(
            [b.get(X + "id") for b in breaks], ["printing_verses", "printing_verses_2"]
        )
        self.assertEqual(breaks[1].getnext().tag, f"{{{J}}}divineName")
        self.assertEqual(breaks[1].getprevious().tail, None)
        self.assertEqual(root.find(".//tei:note", NS).text, "אב גד")

    def test_a_turn_inside_optional_words_is_refused(self):
        root = etree.fromstring(
            f'<TEI xmlns="{TEI}" xmlns:j="{J}"><text><body><div corresp="{URN}">'
            f'<p><milestone unit="verse" corresp="{FRAGMENT}"/>אב '
            f'<choice><j:option corresp="{NIGHT}">גד הו</j:option></choice></p>'
            "</div></body></text></TEI>"
        )
        pages = printing_turns([(page(2), URN)], host(), "he", "invented")
        with self.assertRaisesRegex(ValueError, "inside optional words"):
            place_printing_breaks([root], [("verses", pages, "day/shacharit", set())])


if __name__ == "__main__":
    unittest.main()
