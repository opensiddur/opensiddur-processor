"""Synthetic service order and contextual scope checks; no real source fixtures."""

import json
import tempfile
import unittest
from pathlib import Path

from lxml import etree

from opensiddur.importer.marmorstein_rosh_hashanah_2.evening import (
    documentary_documents,
    excerpt_header,
    render_sequence,
    sequence_units,
    settings,
)
from opensiddur.importer.marmorstein_rosh_hashanah_2.modules import EXCERPT_EDITION

NS = {"t": "http://www.tei-c.org/ns/1.0", "j": "http://jewishliturgy.org/ns/jlptei/2"}


class EveningSequenceTests(unittest.TestCase):
    def setUp(self):
        self.root = etree.Element("{http://www.tei-c.org/ns/1.0}div")
        self.units = {
            "invented": {
                "stem": "invented",
                "urn": "urn:x-opensiddur:text:prayer:invented",
                "languages": {"he": [{"paragraph": 1, "fragments": []}]},
            }
        }

    def render(self, sequence, *, lang="he", expanded=False):
        render_sequence(self.root, sequence, lang, expanded=expanded, units=self.units)

    def test_missing_documentary_translation_has_no_placeholder_but_expansion_shares_order(
        self,
    ):
        sequence = [{"kind": "module", "file": "invented"}]
        self.render(sequence, lang="en")
        self.assertEqual(len(self.root), 0)
        self.render(sequence, expanded=True)
        self.assertEqual(self.root[0].get("target"), self.units["invented"]["urn"])
        self.assertNotIn("@", self.root[0].get("target"))

    def test_expanded_bilingual_roles_share_one_rubric_with_language_and_role(self):
        self.render(
            [
                {
                    "kind": "note",
                    "readings": {
                        "he": {
                            "text": "ח׳",
                            "language": "he",
                            "role": "reader",
                            "expansion": "חזן",
                        },
                        "en": {"text": "Reader:", "language": "en", "role": "reader"},
                    },
                }
            ],
            expanded=True,
        )
        self.assertEqual(len(self.root), 1)
        phrases = self.root.xpath("t:note/t:foreign", namespaces=NS)
        self.assertEqual(len(phrases), 2)
        self.assertTrue(all(p.get("corresp").endswith("/reader") for p in phrases))
        self.assertEqual(
            phrases[0].xpath("string(t:choice/t:abbr)", namespaces=NS), "ח׳"
        )

    def test_expanded_heading_direction_is_a_structural_heading(self):
        self.render(
            [
                {
                    "kind": "direction",
                    "separate_heading": True,
                    "readings": {"he": {"text": "Heading", "language": "he"}},
                    "targets": ["urn:x-opensiddur:text:poem:invented"],
                }
            ],
            expanded=True,
        )
        self.assertEqual(
            self.root.xpath("string(t:div/t:head)", namespaces=NS), "Heading"
        )
        self.assertEqual(len(self.root), 1)
        self.assertEqual(len(self.root.xpath("t:div/j:transclude", namespaces=NS)), 1)

    def test_motzaei_scope_stops_before_following_blessing(self):
        self.render(
            [
                {
                    "kind": "condition",
                    "id": "boundary",
                    "expressions": [
                        {
                            "type": "opensiddur:holiday-aggregate",
                            "feature": "motzaei-shabbat",
                            "value": True,
                        }
                    ],
                    "items": [{"kind": "module", "file": "invented"}],
                },
                {"kind": "module", "file": "invented"},
            ],
            expanded=True,
        )
        self.assertEqual(
            [etree.QName(n).localname for n in self.root],
            ["conditional", "transclude", "endConditional", "transclude"],
        )
        self.assertEqual(self.root[2].get("target"), "#boundary")
        self.assertEqual(
            self.root.xpath("string(//t:binary/@value)", namespaces=NS), "true"
        )

    def test_documentary_direction_expands_only_at_its_occurrence(self):
        direction = {
            "kind": "direction",
            "readings": {
                "he": {"text": "Source direction.", "language": "he", "scan_page": 23}
            },
            "targets": ["urn:x-opensiddur:text:prayer:invented"],
        }
        self.render([direction])
        self.assertEqual(len(self.root), 1)
        self.assertEqual(self.root[0].get("type"), "instruction")
        self.root.clear()
        self.render([direction], expanded=True)
        self.assertEqual(self.root[0].get("type"), "description")
        self.assertEqual(etree.QName(self.root[1]).localname, "transclude")

    def test_scripture_range_transclusion_uses_exact_end(self):
        self.units["invented"]["urn"] = "urn:x-opensiddur:text:bible:psalms/7/2-/7/3"
        self.units["invented"]["languages"]["he"] = [
            {"corresp": "urn:x-opensiddur:text:bible:psalms/7/2", "fragments": []},
            {"corresp": "urn:x-opensiddur:text:bible:psalms/7/3", "fragments": []},
        ]
        self.render([{"kind": "module", "file": "invented"}], expanded=True)
        self.assertEqual(
            self.root[0].get("target"), "urn:x-opensiddur:text:bible:psalms/7/2"
        )
        self.assertEqual(
            self.root[0].get("targetEnd"), "urn:x-opensiddur:text:bible:psalms/7/3"
        )

    def test_a_single_verse_is_transcluded_by_its_own_identity(self):
        self.units["invented"]["urn"] = "urn:x-opensiddur:text:bible:psalms/7/2"
        self.render([{"kind": "module", "file": "invented"}], expanded=True)
        self.assertEqual(
            self.root[0].get("target"), "urn:x-opensiddur:text:bible:psalms/7/2"
        )
        self.assertIsNone(self.root[0].get("targetEnd"))

    def test_sequence_units_are_the_excerpt_witnesses_of_readings(self):
        readings = {
            "units": [
                {"stem": "excerpt", "urn": "urn:x", "languages": {}},
                {"stem": "module", "urn": "urn:y", "languages": {}},
            ],
            "module_conventions": {"excerpt_witness": ["excerpt"]},
        }
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / "readings.json").write_text(
                json.dumps(readings), encoding="utf-8"
            )
            self.assertEqual(list(sequence_units(Path(directory))), ["excerpt"])

    def test_excerpt_header_names_the_pages_and_has_an_empty_text(self):
        unit = {"urn": "urn:x-opensiddur:text:prayer:invented", "titles": {"he": "א"}}
        root = excerpt_header(
            unit, "he", {"printed_page": "1", "printed_page_end": "3"}
        )
        scope = root.find(".//t:sourceDesc/t:bibl/t:biblScope", NS)
        self.assertEqual((scope.get("from"), scope.get("to")), ("1", "3"))
        self.assertEqual(root.find(".//t:edition", NS).text, EXCERPT_EDITION)
        self.assertEqual(len(root.find("t:text", NS)), 0)

    def test_holiday_day_is_numeric_while_service_selection_is_boolean(self):
        settings(
            self.root,
            [
                {"type": "opensiddur:holiday", "feature": "rosh-hashana", "value": 2},
                {"type": "opensiddur:service-time", "feature": "maariv", "value": True},
            ],
        )
        self.assertEqual(self.root.xpath("//t:numeric/@value", namespaces=NS), ["2"])
        self.assertEqual(self.root.xpath("//t:binary/@value", namespaces=NS), ["true"])

    def test_evening_heading_cannot_be_paired_with_untranslated_entrance(self):
        recipe = {
            "titles": {"he": "בדיקה", "en": "Test"},
            "sequence": [
                {
                    "kind": "section",
                    "id": "entrance",
                    "headings": {"he": "כניסה"},
                    "items": [{"kind": "module", "file": "invented"}],
                },
                {
                    "kind": "section",
                    "id": "service",
                    "headings": {"he": "ערבית", "en": "Evening"},
                    "items": [],
                },
            ],
        }
        wrapper, service = documentary_documents(recipe, self.units, "en")
        self.assertFalse(wrapper.xpath("//t:body//t:head", namespaces=NS))
        self.assertEqual(
            service.xpath("//t:body//t:head/text()", namespaces=NS), ["Evening"]
        )
        self.assertIn(
            "/service@", wrapper.xpath("string(//j:transclude/@target)", namespaces=NS)
        )
        recipe["sequence"].append({"kind": "section"})
        with self.assertRaisesRegex(ValueError, "entrance and service"):
            documentary_documents(recipe, self.units, "en")

    def test_condition_label_is_inside_scope_and_empty_counterpart_is_absent(self):
        sequence = [
            {
                "kind": "condition",
                "id": "optional",
                "expressions": [],
                "rubrics": {"he": {"text": "When selected:", "language": "he"}},
                "items": [{"kind": "module", "file": "invented"}],
            }
        ]
        self.render(sequence, lang="en")
        self.assertEqual(len(self.root), 0)
        self.render(sequence)
        self.assertEqual(self.root[0][0].tag, "{http://www.tei-c.org/ns/1.0}note")
        self.assertEqual(self.root[0][0].text, "When selected:")

    def test_identical_facing_english_rubric_is_expanded_once(self):
        self.render(
            [
                {
                    "kind": "note",
                    "rubric_kind": "description",
                    "readings": {
                        "he": {"text": "Reader:", "language": "en", "scan_page": 12},
                        "en": {"text": "Reader:", "language": "en", "scan_page": 13},
                    },
                }
            ],
            expanded=True,
        )
        self.assertEqual(len(self.root), 1)
        self.assertEqual(self.root[0].get("type"), "description")

    def test_joint_role_keeps_its_abbreviation_and_expansion(self):
        self.render(
            [
                {
                    "kind": "note",
                    "readings": {
                        "he": {
                            "text": "קו״ח",
                            "language": "he",
                            "role": "reader_and_congregation",
                            "expansion": "קהל וחזן",
                        }
                    },
                }
            ]
        )
        self.assertTrue(
            self.root[0].get("corresp").endswith("/reader_and_congregation")
        )
        self.assertEqual(self.root.xpath("string(//t:abbr)", namespaces=NS), "קו״ח")
