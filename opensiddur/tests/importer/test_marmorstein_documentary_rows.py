"""Documentary alignment retains parts and roles inside a complete paired row."""

import unittest
from copy import deepcopy
from pathlib import Path

from lxml import etree

from opensiddur.importer.marmorstein_yom_kippur_day.documentary_rows import (
    documentary_rows,
)
from opensiddur.importer.marmorstein_yom_kippur_day.shacharit_close import NS, T


class TestDocumentaryRows(unittest.TestCase):
    def fixture(self):
        unit = {
            "stem": "prayer",
            "urn": "urn:x-opensiddur:text:prayer:synthetic",
            "languages": {},
        }
        sources, parts = {}, []
        for lang, words in {"he": ["one", "two"], "en": ["translation"]}.items():
            segments = []
            root = etree.fromstring(
                f'<TEI xmlns="{T[1:-1]}" xml:lang="{lang}"><teiHeader><fileDesc><publicationStmt><idno type="urn">original</idno></publicationStmt></fileDesc></teiHeader><standOff type="notes"><note target="#anchor"><p>variant</p></note></standOff><text><body><div corresp="{unit["urn"]}"><div><p/></div></div></body></text></TEI>'
            )
            paragraph = root.find(
                T + "text/" + T + "body/" + T + "div/" + T + "div/" + T + "p"
            )
            for number, word in enumerate(words):
                target = unit["urn"] + f"/{lang}/part_{number}"
                etree.SubElement(
                    paragraph, T + "milestone", unit="prayer-part", corresp=target
                )
                etree.SubElement(paragraph, T + "pb", facs="https://example.org/page/1")
                etree.SubElement(paragraph, T + "seg", source=unit["urn"]).text = word
                segments.append({"paragraph": 1, "corresp": target})
                parts.append(
                    {
                        "target": target,
                        "witnesses": [lang],
                        "role": "urn:x-opensiddur:instruction:role/reader",
                    }
                )
            etree.SubElement(
                paragraph,
                T + "anchor",
                attrib={"{http://www.w3.org/XML/1998/namespace}id": "anchor"},
            )
            unit["languages"][lang] = segments
            sources[(lang, "prayer")] = root
        recipe = {
            "units": [unit],
            "order": [
                {
                    "key": "prayer",
                    "ranges": [
                        {
                            "target": parts[0]["target"],
                            "witnesses": ["he", "en"],
                            "parts": parts,
                        }
                    ],
                }
            ],
        }
        return recipe, sources

    def test_complete_parallel_row_keeps_words_anchors_and_sources_without_role_analysis(
        self,
    ):
        recipe, sources = self.fixture()
        before = {key: etree.tostring(root) for key, root in sources.items()}
        docs, derived, service, records = documentary_rows(
            recipe,
            sources,
            Path("/synthetic"),
            service_urn="urn:x-opensiddur:text:siddur:synthetic",
        )
        self.assertEqual(2, len(docs))
        self.assertEqual(
            before, {key: etree.tostring(root) for key, root in sources.items()}
        )
        target = service["order"][0]["ranges"][0]["target"]
        self.assertEqual(
            [{"target": target, "witnesses": ["he", "en"]}],
            service["order"][0]["ranges"][0]["parts"],
        )
        for lang, expected in [("he", ["one", "two"]), ("en", ["translation"])]:
            root = derived[(lang, "prayer_service_rows")]
            self.assertEqual(expected, root.xpath("//tei:seg/text()", namespaces=NS))
            self.assertEqual(
                [target],
                root.xpath(
                    "//tei:div[@corresp=$target]/@corresp", namespaces=NS, target=target
                ),
            )
            self.assertEqual(
                len(expected),
                len(root.xpath("//tei:seg[@source]", namespaces=NS)),
            )
            self.assertFalse(root.xpath("//*[@ana]"))
            self.assertEqual(
                ["#documentary_row_anchor"],
                root.xpath("//tei:note/@target", namespaces=NS),
            )
            self.assertEqual(
                ["documentary_row_anchor"],
                root.xpath("//tei:anchor/@xml:id", namespaces=NS),
            )
            self.assertNotIn(recipe["units"][0]["urn"], root.xpath("//@corresp"))
        self.assertEqual([2, 1], [len(record["members"]) for record in records])

    def test_reprise_points_to_the_displayed_row_and_keeps_literal_direction(self):
        recipe, sources = self.fixture()
        part = recipe["order"][0]["ranges"][0]["parts"][0]
        part["instructions"] = [
            {
                "text": "Repeat here",
                "language": "en",
                "witnesses": ["he"],
                "reference": part["target"],
            }
        ]
        _, derived, service, _ = documentary_rows(
            recipe,
            sources,
            Path("/synthetic"),
            service_urn="urn:x-opensiddur:text:siddur:synthetic",
        )
        refs = derived[("he", "prayer_service_rows")].xpath("//tei:ref", namespaces=NS)
        self.assertEqual("Repeat here", refs[0].text)
        self.assertTrue(
            refs[0]
            .get("target")
            .startswith(service["order"][0]["ranges"][0]["target"] + "@")
        )

    def test_rejects_a_row_that_skips_another_paragraph(self):
        recipe, sources = self.fixture()
        recipe["units"][0]["languages"]["he"][1]["paragraph"] = 2
        with self.assertRaisesRegex(ValueError, "complete source row"):
            documentary_rows(
                recipe,
                sources,
                Path("/synthetic"),
                service_urn="urn:x-opensiddur:text:siddur:synthetic",
            )

    def test_rejects_conflicting_roles_for_a_repeated_occurrence(self):
        recipe, sources = self.fixture()
        second = deepcopy(recipe["order"][0])
        second["ranges"][0]["parts"][0]["role"] = "other"
        recipe["order"].append(second)
        with self.assertRaisesRegex(ValueError, "separate occurrences"):
            documentary_rows(
                recipe,
                sources,
                Path("/synthetic"),
                service_urn="urn:x-opensiddur:text:siddur:synthetic",
            )

    def test_rejects_reversed_duplicated_or_missing_parts(self):
        for change in ("reverse", "duplicate", "missing"):
            with self.subTest(change=change):
                recipe, sources = self.fixture()
                parts = recipe["order"][0]["ranges"][0]["parts"]
                if change == "reverse":
                    parts[0], parts[1] = parts[1], parts[0]
                elif change == "duplicate":
                    parts.insert(0, deepcopy(parts[0]))
                else:
                    parts.pop(0)
                with self.assertRaisesRegex(ValueError, "every source part in order"):
                    documentary_rows(
                        recipe,
                        sources,
                        Path("/synthetic"),
                        service_urn="urn:x-opensiddur:text:siddur:synthetic",
                    )
