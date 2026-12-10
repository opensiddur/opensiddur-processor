"""Explicit numeric annotations prevent number letters becoming Divine Names."""

import unittest

from lxml import etree

from opensiddur.importer.marmorstein_rosh_hashanah_1.build import rubric_words
from opensiddur.importer.scan.authoring import TEI, J, normalized_xml, numbered_words


class TestNumberedWords(unittest.TestCase):
    def test_exact_repeated_meter_counts_preserve_text_and_skip_name_marker(self):
        root = etree.Element(f"{{{TEI}}}p")
        text = "משקל ה׳ ה׳ תנועות"
        numbered_words(root, text, [{"text": "ה׳", "value": 5, "count": 2}])
        self.assertEqual("".join(root.itertext()), text)
        self.assertEqual(root.xpath("count(//*[local-name()='num'])"), 2)
        self.assertEqual(
            len(
                etree.fromstring(normalized_xml(root).encode()).findall(
                    f"{{{J}}}divineName"
                )
            ),
            0,
        )

    def test_number_and_unrelated_actual_name_remain_distinct(self):
        root = etree.Element(f"{{{TEI}}}p")
        rubric_words(
            root,
            {"text": "ד׳ אבנים; ברוך ה׳", "numbers": [{"text": "ד׳", "value": 4}]},
            "he",
        )
        output = etree.fromstring(normalized_xml(root).encode())
        self.assertEqual("".join(output.itertext()), "ד׳ אבנים; ברוך ה׳")
        self.assertEqual(output.find(f"{{{TEI}}}num").get("value"), "4")
        self.assertEqual(
            output.find(f"{{{J}}}divineName").get("type"), "circumlocution"
        )

    def test_wrong_count_partial_token_and_overlaps_fail_closed(self):
        for text, decisions in [
            ("ה׳ ה׳", [{"text": "ה׳", "value": 5}]),
            ("ה׳תשפ״ז", [{"text": "ה׳", "value": 5}]),
            ("ה׳", [{"text": "ה׳", "value": 5}, {"text": "ה׳", "value": 5}]),
            ("ה׳", [{"text": "ה׳", "value": True}]),
        ]:
            with self.subTest(text=text, decisions=decisions):
                with self.assertRaises(ValueError):
                    numbered_words(etree.Element(f"{{{TEI}}}p"), text, decisions)

    def test_number_decisions_are_not_silently_lost_in_paginated_rubric(self):
        with self.assertRaises(ValueError):
            rubric_words(
                etree.Element(f"{{{TEI}}}p"),
                {
                    "text": "ד׳ אבנים",
                    "numbers": [{"text": "ד׳", "value": 4}],
                    "source_pages": [
                        {"scan": "s1", "text": "ד׳"},
                        {"scan": "s2", "text": "אבנים"},
                    ],
                },
                "he",
                documentary_pages=True,
            )
