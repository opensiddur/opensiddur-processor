"""In-place occurrences: a printing of other texts has no module and no URN of its own.

The spine that prints it places its page break, declarations and transclusions,
under the texts' own URNs. Invented units and documents.
"""

import unittest

from lxml import etree

from opensiddur.importer.heidenheim_1965.canonical_corrections import prints_part
from opensiddur.importer.heidenheim_1965.canonical_printings import bindings
from opensiddur.importer.heidenheim_1965.realizations import prepare_documents
from opensiddur.importer.heidenheim_1965.units import (
    in_place_unit,
    placed_content,
    prints_whole_home,
)
from opensiddur.importer.marmorstein_rosh_hashanah_2 import PROJECTS
from opensiddur.importer.marmorstein_rosh_hashanah_2.assembly import Spine
from opensiddur.importer.marmorstein_rosh_hashanah_2.evening import render_sequence
from opensiddur.importer.marmorstein_rosh_hashanah_2.modules import placed

T = "{http://www.tei-c.org/ns/1.0}"
J = "{http://jewishliturgy.org/ns/jlptei/2}"
P = "urn:x-opensiddur:text:prayer:example"
PAGE = "https://archive.org/download/invented/page/n{}.jpg"


def readings(*, in_place=True, context_urn=None):
    host = {
        "stem": "night_example",
        "urn": P,
        "title": {"en": "Example"},
        "languages": {
            "en": [
                {
                    "paragraph": 1,
                    "corresp": P + "/part",
                    "fragments": [
                        {"scan": "s2", "printed_page": "1", "text": "Blessed be."}
                    ],
                }
            ]
        },
        "canonical_home": {
            "file": "example_words",
            "urn": P,
            "title": {"en": "Example"},
            "map_root": False,
        },
    }
    if in_place:
        host["in_place"] = True
    if context_urn:
        host["canonical_home"]["context_urn"] = context_urn
    caller = {
        "stem": "morning_example",
        "title": {"en": "Example"},
        "in_place": True,
        "languages": {
            "en": [
                {
                    "paragraph": 1,
                    "canonical": P + "/part",
                    "fragments": [
                        {"scan": "s9", "printed_page": "8", "text": "Blessed be."}
                    ],
                }
            ]
        },
    }
    return {"units": [host, caller]}


def rendered(*content):
    return etree.fromstring(
        f'<TEI xmlns="http://www.tei-c.org/ns/1.0" '
        f'xmlns:j="http://jewishliturgy.org/ns/jlptei/2"><text><body>'
        f"{''.join(content)}</body></text></TEI>"
    )


class InPlaceUnitTests(unittest.TestCase):
    def test_a_caller_renders_under_the_text_it_prints(self):
        caller = readings()["units"][1]
        copy = in_place_unit(caller)
        self.assertEqual(copy["urn"], P + "/part")
        self.assertFalse(copy["map_root"])
        self.assertNotIn("urn", caller)

    def test_a_caller_has_no_urn_of_its_own(self):
        caller = dict(readings()["units"][1], urn="urn:x-opensiddur:text:siddur:x/y")
        with self.assertRaisesRegex(ValueError, "has no URN"):
            in_place_unit(caller)

    def test_only_a_printing_of_other_texts_is_in_place(self):
        host = readings()["units"][0]
        own_words = {k: v for k, v in host.items() if k != "canonical_home"}
        with self.assertRaisesRegex(ValueError, "prints other texts"):
            in_place_unit(own_words)


class PrintingHostTests(unittest.TestCase):
    def host(self, *, instructions=False, in_context=False):
        host = readings()["units"][0]
        host["printing"] = "x/y"
        host["languages"]["en"][0]["canonical"] = P + "/part"
        host["languages"]["en"].append(
            {
                "paragraph": 2,
                "corresp": P + "/amen",
                "fragments": [{"scan": "s2", "printed_page": "1", "text": "Amen."}],
            }
        )
        if instructions:
            host["languages"]["en"][1]["instructions"] = [{"text": "All respond:"}]
        if in_context:
            host["canonical_home"]["instructions_in_context"] = True
        return host

    def test_a_printing_host_transcludes_its_whole_home(self):
        host = self.host()
        self.assertTrue(prints_whole_home(host))
        copy = in_place_unit(host)
        self.assertEqual([s["canonical"] for s in copy["languages"]["en"]], [P])

    def test_instructions_between_its_texts_keep_each_part(self):
        host = self.host(instructions=True, in_context=True)
        self.assertFalse(prints_whole_home(host))
        copy = in_place_unit(host)
        self.assertEqual(
            [s["canonical"] for s in copy["languages"]["en"]],
            [P + "/part", P + "/amen"],
        )

    def test_instructions_alone_do_not_split_the_home(self):
        self.assertTrue(prints_whole_home(self.host(instructions=True)))
        self.assertTrue(prints_whole_home(self.host(in_context=True)))

    def test_a_host_without_a_printing_is_not_whole(self):
        self.assertFalse(prints_whole_home(readings()["units"][0]))


class PrintsPartTests(unittest.TestCase):
    def test_a_part_prints_itself_and_what_it_holds(self):
        part = {"canonical": P + "/modim"}
        self.assertTrue(prints_part(part, P + "/modim"))
        self.assertTrue(prints_part(part, P + "/modim/opening"))
        self.assertFalse(prints_part(part, P + "/modim_derabbanan"))
        self.assertFalse(prints_part({"corresp": P + "/modim"}, P + "/modim"))


class InPlaceHostTests(unittest.TestCase):
    def test_its_context_names_no_structure(self):
        r = readings()
        context, home = prepare_documents(r["units"][0], r)
        self.assertNotIn("publication_context", context)
        self.assertEqual(home["file"], "example_words")

    def test_it_takes_no_context_urn(self):
        r = readings(context_urn="urn:x-opensiddur:text:siddur:x/night")
        with self.assertRaisesRegex(ValueError, "no URN of its own"):
            prepare_documents(r["units"][0], r)

    def test_a_published_context_still_needs_one(self):
        r = readings(in_place=False)
        with self.assertRaisesRegex(ValueError, "structural context URN"):
            prepare_documents(r["units"][0], r)


class PlacedContentTests(unittest.TestCase):
    def test_divisions_drop_and_page_breaks_lose_their_printing(self):
        root = rendered(
            '<div corresp="urn:x-opensiddur:text:siddur:x/y"><div>'
            '<j:declare xml:id="d"><fs type="opensiddur:variant"><f name="a">'
            '<binary value="true"/></f></fs></j:declare>'
            f'<pb ed="1965 x/y" n="8" facs="{PAGE.format(9)}"/>'
            f'<p><j:transclude type="inline" target="{P}@p"/></p>'
            '<j:endDeclare target="#d"/></div></div>'
        )
        nodes = placed_content(root, "y")
        # The paragraph held only the text it prints: that text, whole.
        self.assertEqual(
            [etree.QName(n).localname for n in nodes],
            ["declare", "pb", "transclude", "endDeclare"],
        )
        self.assertEqual(nodes[1].get("ed"), "1965")
        self.assertEqual(nodes[2].get("type"), "external")

    def test_its_rubrics_and_conditions_are_the_places(self):
        root = rendered(
            "<div>"
            '<j:conditional xml:id="c"><fs type="opensiddur:holiday">'
            '<f name="shabbat"><binary value="true"/></f></fs></j:conditional>'
            '<note type="instruction">Say <hi>quietly</hi></note>'
            '<p><note type="description" '
            'corresp="urn:x-opensiddur:instruction:role/reader">Reader:</note> '
            f'<j:transclude type="inline" target="{P}@p"/> </p>'
            '<j:endConditional target="#c"/></div>'
        )
        nodes = placed_content(root, "y")
        self.assertEqual(
            [etree.QName(n).localname for n in nodes],
            ["conditional", "note", "note", "transclude", "endConditional"],
        )

    def test_words_of_its_own_keep_a_module(self):
        for content in [
            "<p>Words of the place</p>",
            '<note type="instruction" corresp="urn:x-opensiddur:text:siddur:x">'
            + "Say quietly</note>",
            '<head>A heading</head><j:transclude target="x"/>',
            '<div corresp="urn:x-opensiddur:text:siddur:x/y"/><pb n="1"/>',
            '<p corresp="urn:x-opensiddur:text:siddur:x/y"><j:transclude target="x"/></p>',
        ]:
            with self.subTest(content=content):
                with self.assertRaisesRegex(ValueError, "holds only"):
                    placed_content(rendered(f"<div>{content}</div>"), "y")

    def test_it_is_one_division(self):
        with self.assertRaisesRegex(ValueError, "one division"):
            placed_content(rendered("<div/><div/>"), "y")


class DayTwoPlacementTests(unittest.TestCase):
    def test_a_caller_places_its_page_and_the_text_it_prints(self):
        r = readings()
        nodes = placed(r["units"][1], r, "en")
        pages = [n for n in nodes if n.tag == T + "pb"]
        self.assertEqual([(p.get("ed"), p.get("n")) for p in pages], [("1965", "8")])
        self.assertEqual(
            [
                (t.get("target"), t.get("type"))
                for n in nodes
                for t in n.iter(J + "transclude")
            ],
            [(P + "/part@" + PROJECTS["en"], "external")],
        )

    def test_the_spine_marks_only_a_new_page(self):
        spine = Spine("en", {}, {}, {})
        body = etree.SubElement(etree.Element(T + "TEI"), T + "body")
        etree.SubElement(
            body, T + "pb", facs=PAGE.format(9).replace(".jpg", "_medium.jpg")
        )
        same = etree.Element(T + "pb", facs=PAGE.format(9))
        new = etree.Element(T + "pb", facs=PAGE.format(10))
        spine.place(body, [same, etree.Element(T + "p"), new])
        self.assertEqual([etree.QName(n).localname for n in body], ["pb", "p", "pb"])
        self.assertIs(body[2], new)


class PrintedInTests(unittest.TestCase):
    SIDDUR = "urn:x-opensiddur:text:siddur:"

    def parent(self, section):
        div = etree.Element(T + "div", corresp=self.SIDDUR + section)
        return etree.SubElement(div, T + "div")

    def test_a_printing_is_placed_in_its_section(self):
        Spine.printed_in(self.parent("a/b"), {"stem": "x", "printing": "a/b"})

    def test_or_in_a_coarser_section_that_holds_it(self):
        Spine.printed_in(self.parent("a"), {"stem": "x", "printing": "a/b"})

    def test_not_in_another_section(self):
        for section in ["a/b/c", "a/bc", "z"]:
            with self.subTest(section=section):
                with self.assertRaisesRegex(ValueError, "printed in"):
                    Spine.printed_in(
                        self.parent(section), {"stem": "x", "printing": "a/b"}
                    )


class HomeCitationTests(unittest.TestCase):
    NIGHT = "urn:x-opensiddur:condition:prayer:example/night_printing"

    def citation(self, **extra):
        return {"scan": "s2", "text": "Example 1:1", "reference": P, **extra}

    def test_a_homes_citation_is_one_printings(self):
        r = readings()
        conditions = [{"type": "opensiddur:variant", "features": {self.NIGHT: True}}]
        r["units"][0]["canonical_home"]["citations"] = {
            "en": [self.citation(conditions=conditions)]
        }
        _, home = prepare_documents(r["units"][0], r)
        self.assertEqual(home["citations"]["en"][0]["conditions"], conditions)

    def test_an_unconditioned_citation_would_be_set_at_every_printing(self):
        r = readings()
        r["units"][0]["canonical_home"]["citations"] = {"en": [self.citation()]}
        with self.assertRaisesRegex(ValueError, "under its condition"):
            prepare_documents(r["units"][0], r)

    def test_only_for_a_language_the_home_has(self):
        r = readings()
        conditions = [{"type": "opensiddur:variant", "features": {self.NIGHT: True}}]
        r["units"][0]["canonical_home"]["citations"] = {
            "he": [self.citation(conditions=conditions)]
        }
        with self.assertRaisesRegex(ValueError, "language the home lacks"):
            prepare_documents(r["units"][0], r)


class SourceTypeTests(unittest.TestCase):
    def test_the_home_keeps_its_kind_of_quotation_and_the_context_points(self):
        r = readings()
        segment = r["units"][0]["languages"]["en"][0]
        segment.update(source="urn:x-opensiddur:text:bible:psalms/95/6")
        segment["source_type"] = "adaptation"
        context, home = prepare_documents(r["units"][0], r)
        self.assertEqual(home["languages"]["en"][0]["source_type"], "adaptation")
        pointer = context["languages"]["en"][0]
        self.assertEqual(pointer["canonical"], P + "/part")
        self.assertNotIn("source_type", pointer)


class EveningPlacementTests(unittest.TestCase):
    def test_an_expanded_sequence_transcludes_the_home_a_caller_prints(self):
        root = etree.Element(T + "div")
        host = {
            "stem": "morning_example",
            "urn": P,
            "in_place": True,
            "canonical_home": {"file": "example", "urn": P},
            "languages": {"he": [{"corresp": P + "/a"}, {"corresp": P + "/b"}]},
        }
        caller = {
            "stem": "night_example",
            "in_place": True,
            "languages": {
                "he": [
                    {"canonical": P + "/a", "fragments": []},
                    {"canonical": P + "/b", "fragments": []},
                ]
            },
        }
        render_sequence(
            root,
            [{"kind": "module", "file": "night_example"}],
            "he",
            expanded=True,
            units={"night_example": caller, "morning_example": host},
        )
        self.assertEqual(
            [
                (t.get("target"), t.get("targetEnd"))
                for t in root.iter(J + "transclude")
            ],
            [(P, None)],
        )


class InPlaceLimitTests(unittest.TestCase):
    def test_a_caller_with_a_page_turn_inside_the_text_keeps_a_module(self):
        r = readings()
        r["canonical_printings"] = [
            {
                "id": "turn",
                "host": "night_example",
                "lang": "en",
                "identity": P + "/part",
                "caller": "morning_example",
                "fragment": 1,
                "scan": "s10",
                "printed_page": "9",
                "before": "be.",
            }
        ]
        with self.assertRaisesRegex(ValueError, "cannot have canonical printings"):
            bindings(r)

    def test_a_placed_page_is_the_spines_current_page(self):
        spine = Spine("en", {}, {}, {})
        body = etree.SubElement(etree.Element(T + "TEI"), T + "body")
        spine.page = 8
        spine.place(body, [etree.Element(T + "pb", facs=PAGE.format(9))])
        self.assertEqual(spine.page, 10)
        spine.place(body, [etree.Element(T + "p")])
        self.assertEqual(spine.page, 10)


if __name__ == "__main__":
    unittest.main()
