"""Source scopes survive nested interpretations and reordered performance places."""

import unittest
from copy import deepcopy

from lxml import etree

from opensiddur.importer.marmorstein_yom_kippur_day import ROOT_URN
from opensiddur.importer.marmorstein_yom_kippur_day.shacharit_close import (
    NS,
    J,
    T,
    service_document,
    source_witness,
    structured_fragment,
)


class TestStructuredFragments(unittest.TestCase):
    def test_whole_divine_name_encloses_acrostic_grapheme(self):
        text = "אֱלֹהִים אַחֵרִים אֱלֹהֵינוּ"
        parent = etree.Element(T + "p")
        start = text.index("אֱלֹהֵינוּ")
        structured_fragment(
            parent,
            text,
            [{"kind": "acrostic", "printed": "אֱ", "text_chars": [start, start + 2]}],
            "he",
            "names",
        )
        self.assertEqual(text, "".join(parent.itertext()))
        names = parent.xpath(".//j:divineName", namespaces=NS)
        self.assertEqual(["אֱלֹהֵינוּ"], ["".join(n.itertext()) for n in names])
        self.assertEqual("אֱ", names[0].find(T + "seg").text)

    def test_scripture_keeps_intrinsic_shabbat_and_acrostic(self):
        text = "אב (שבת) גד"
        parent = etree.Element(T + "p")
        structured_fragment(
            parent,
            text,
            [
                {
                    "kind": "quote",
                    "text": text,
                    "source_reference": "urn:x-opensiddur:text:bible:psalms/1/1",
                    "chapter_corresp": ROOT_URN + "/test/chapter",
                    "source_reference_corresp": ROOT_URN + "/test/verse",
                },
                {"kind": "shabbat", "printed": "(שבת)"},
                {"kind": "acrostic", "printed": "א", "text_chars": [0, 1]},
            ],
            "he",
            "nested",
        )
        self.assertEqual("אב שבת גד", "".join(parent.itertext()))
        self.assertEqual(
            1, len(parent.xpath('.//tei:seg[@type="quotation"]', namespaces=NS))
        )
        self.assertEqual(
            1, len(parent.xpath('.//tei:seg[@type="acrostic"]', namespaces=NS))
        )
        condition = parent.find(".//" + J + "conditional")
        self.assertIsNotNone(
            condition.find(".//" + T + 'fs[@type="opensiddur:holiday-aggregate"]')
        )
        self.assertEqual("true", condition.find(".//" + T + "binary").get("value"))
        self.assertEqual(
            "verse", parent.xpath(".//tei:milestone", namespaces=NS)[-2].get("unit")
        )

    def test_quotation_range_contains_its_exact_scan_provenance(self):
        parent = etree.Element(T + "p")
        structured_fragment(
            parent,
            "prefix quoted suffix",
            [
                {
                    "kind": "quote",
                    "text": "quoted",
                    "source_reference": "urn:x-opensiddur:text:bible:psalms/1/1",
                    "chapter_corresp": ROOT_URN + "/test/chapter",
                    "source_reference_corresp": ROOT_URN + "/test/verse",
                    "source_page": {"n": "7", "facs": "https://scan.example/leaf6"},
                }
            ],
            "en",
            "provenance",
        )
        quoted = parent.find(T + "seg")
        self.assertEqual(
            [
                T + "milestone",
                T + "milestone",
                T + "pb",
                T + "milestone",
                T + "milestone",
            ],
            [n.tag for n in quoted],
        )
        self.assertEqual("quoted", quoted.find(T + "pb").tail)
        self.assertEqual(
            "https://scan.example/leaf6", quoted.find(T + "pb").get("facs")
        )

    def test_subverse_quotation_keeps_its_actual_biblical_chapter(self):
        parent = etree.Element(T + "p")
        reference = "urn:x-opensiddur:text:bible:exodus/19/19/vayehi_qol"
        structured_fragment(
            parent,
            "quoted",
            [
                {
                    "kind": "quote",
                    "text": "quoted",
                    "source_reference": reference,
                    "chapter_corresp": ROOT_URN + "/test/chapter",
                    "source_reference_corresp": ROOT_URN + "/test/verse",
                }
            ],
            "en",
            "subverse",
        )
        self.assertEqual(reference, parent[0].get("source"))
        self.assertEqual(
            "urn:x-opensiddur:text:bible:exodus/19",
            parent.xpath(".//tei:milestone[@unit='chapter'][@corresp]", namespaces=NS)[
                0
            ].get("source"),
        )

    def test_repeated_and_overlapping_literals_require_exact_coordinates(self):
        for text, printed in [("אב אב", "אב"), ("aaa", "aa")]:
            with (
                self.subTest(text=text),
                self.assertRaisesRegex(ValueError, "requires coordinates"),
            ):
                structured_fragment(
                    etree.Element(T + "p"),
                    text,
                    [{"kind": "acrostic", "printed": printed}],
                    "he",
                    "x",
                )
        parent = etree.Element(T + "p")
        structured_fragment(
            parent,
            "אב אב",
            [{"kind": "acrostic", "printed": "אב", "text_chars": [3, 5]}],
            "he",
            "x",
        )
        self.assertEqual("אב ", parent.text)
        self.assertEqual("אב", parent.find(T + "seg").text)
        for coords in [[-2, 0], [0, 9], [2, 1]]:
            with self.subTest(coords=coords), self.assertRaises(ValueError):
                structured_fragment(
                    etree.Element(T + "p"),
                    "אב",
                    [{"kind": "acrostic", "printed": "אב", "text_chars": coords}],
                    "he",
                    "x",
                )

    def test_crossing_interpretations_fail_without_losing_text(self):
        with self.assertRaisesRegex(ValueError, "Crossing"):
            structured_fragment(
                etree.Element(T + "p"),
                "abcdef",
                [
                    {"kind": "acrostic", "printed": "abcd"},
                    {"kind": "acrostic", "printed": "cdef"},
                ],
                "en",
                "x",
            )


class TestSourceAndPerformanceScopes(unittest.TestCase):
    def test_source_condition_encloses_complete_paragraph_containers(self):
        context = ROOT_URN + "/synthetic_close"
        segments = [
            {
                "paragraph": i,
                "corresp": context + "/" + str(i),
                "fragments": [{"scan": "s1", "text": word}],
            }
            for i, word in enumerate(["ראשון", "שני", "סיום"], 1)
        ]
        segments[0]["conditions"] = [
            {"type": "opensiddur:holiday-aggregate", "features": {"shabbat": True}}
        ]
        segments[0]["condition_end_corresp"] = segments[1]["corresp"]
        unit = {
            "stem": "example",
            "urn": context,
            "publication_context": context,
            "map_root": False,
            "title": {"he": "Test"},
            "languages": {"he": segments},
        }
        root = source_witness(unit, "he")
        start = root.find(".//" + J + "conditional")
        end = root.find(".//" + J + "endConditional")
        self.assertIs(start.getparent(), end.getparent())
        siblings = list(start.getparent())
        governed = siblings[siblings.index(start) + 1 : siblings.index(end)]
        self.assertEqual(2, len([x for x in governed if x.tag == T + "p"]))
        self.assertNotIn("סיום", "".join("".join(x.itertext()) for x in governed))

    def test_after_first_part_stays_before_second_part_and_repeated_occurrence(self):
        context = ROOT_URN + "/synthetic_service"
        unit = {
            "stem": "example",
            "urn": context,
            "title": {"he": "Test"},
            "languages": {"he": [{"fragments": [{"text": "x"}]}]},
        }
        order = []
        for occurrence in range(2):
            order.append(
                {
                    "key": "example",
                    "witnesses": ["he"],
                    "prose_range": True,
                    "ranges": [
                        {
                            "target": context + "/a",
                            "witnesses": ["he"],
                            "parts": [
                                {
                                    "target": context + "/a",
                                    "instructions_after": [
                                        {
                                            "text": "after-" + str(occurrence),
                                            "witnesses": ["he"],
                                            "language": "en",
                                        }
                                    ],
                                },
                                {"target": context + "/b"},
                            ],
                        }
                    ],
                }
            )
        recipe = {"title": {"he": "Test"}, "units": [unit], "order": order}
        before = deepcopy(recipe)
        root = service_document(recipe, "he")
        paragraphs = root.findall(".//" + T + "p")
        self.assertEqual(2, len(paragraphs))
        for i, p in enumerate(paragraphs):
            self.assertEqual(
                [J + "transclude", T + "note", J + "transclude"], [n.tag for n in p]
            )
            self.assertEqual("after-" + str(i), p[1].text)
        self.assertEqual(before, recipe)

    def test_marginal_anchor_follows_written_choice_instead_of_verse_opening(self):
        context = ROOT_URN + "/marginal_example"
        part = context + "/part"
        unit = {
            "stem": "marginal_example",
            "urn": context,
            "publication_context": context,
            "map_root": False,
            "title": {"he": "Test"},
            "languages": {
                "he": [
                    {
                        "paragraph": 1,
                        "corresp": part,
                        "fragments": [
                            {
                                "scan": "s1",
                                "text": "ראש יָדוֹ סוף",
                                "qere_ketiv": [{"written": "יָדוֹ", "read": "ידיו"}],
                            }
                        ],
                    }
                ]
            },
            "citations": {
                "he": [
                    {
                        "scan": "s1",
                        "text": "ידיו ק׳.",
                        "note_type": "commentary",
                        "target": part,
                        "source_placement": "footnote",
                        "source_exact_word": "יָדוֹ",
                    }
                ]
            },
        }
        root = source_witness(unit, "he")
        anchor = root.find(".//" + T + "anchor")
        self.assertEqual(T + "choice", anchor.getprevious().tag)
        self.assertEqual(
            "#" + anchor.get("{http://www.w3.org/XML/1998/namespace}id"),
            root.find(T + "standOff/" + T + "note").get("target"),
        )
        self.assertIn("סוף", anchor.tail)

    def test_source_heading_has_semantic_head_before_bounded_body(self):
        context = ROOT_URN + "/heading_example"
        unit = {
            "stem": "example",
            "urn": context,
            "title": {"he": "Test"},
            "languages": {"he": [{"fragments": [{"text": "x"}]}]},
        }
        recipe = {
            "title": {"he": "Test"},
            "units": [unit],
            "order": [
                {
                    "key": "example",
                    "witnesses": ["he"],
                    "prose_range": True,
                    "ranges": [
                        {
                            "target": context + "/part",
                            "witnesses": ["he"],
                            "parts": [
                                {
                                    "target": context + "/part",
                                    "instructions": [
                                        {
                                            "text": "כותרת",
                                            "language": "he",
                                            "witnesses": ["he"],
                                            "semantic_heading": True,
                                        }
                                    ],
                                }
                            ],
                        }
                    ],
                }
            ],
        }
        root = service_document(recipe, "he")
        [head] = root.xpath("//tei:head", namespaces=NS)
        self.assertEqual(T + "div", head.getparent().tag)
        self.assertFalse(root.xpath("//tei:p//tei:head", namespaces=NS))
        self.assertEqual("כותרת", head.text)
        self.assertEqual(T + "milestone", head.getnext().tag)
        self.assertEqual(T + "div", head.getnext().getnext().tag)
        self.assertTrue(head.getnext().getnext().get("corresp").endswith("/content"))


if __name__ == "__main__":
    unittest.main()
