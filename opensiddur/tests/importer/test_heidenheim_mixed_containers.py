"""Synthetic source works that alternate poetry and prose proof texts."""

import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from lxml import etree

from opensiddur.importer.heidenheim_1965.units import unit_document
from opensiddur.importer.heidenheim_1965.volume import Volume
from opensiddur.importer.scan.authoring import TEI, element, tei_document

T = "{" + TEI + "}"


def header(lang, project, title, urn):
    root, source = tei_document(lang, project, urn, title, "Synthetic source")
    element(source, "bibl", "Synthetic source")
    return (root, element(element(root, "text"), "body"))


VOLUME = Volume("synthetic-volume", {"he": "synthetic-editor-2000-he"}, header)


def unit():
    return {
        "stem": "mixed",
        "urn": "urn:x-opensiddur:text:poem:synthetic_mixed",
        "title": {"he": "Synthetic"},
        "poetry": {"he": True},
        "languages": {
            "he": [
                {
                    "paragraph": 1,
                    "source_container": "l",
                    "fragments": [{"scan": "s1", "text": "שִׁיר אֶחָד"}],
                },
                {
                    "paragraph": 2,
                    "source_container": "p",
                    "fragments": [
                        {"scan": "s1", "text": "מִשְׁפָּט שָׁלֵם"},
                        {"scan": "s2", "text": " וְהֶמְשֵׁכוֹ"},
                    ],
                },
                {
                    "paragraph": 3,
                    "source_container": "l",
                    "fragments": [{"scan": "s2", "text": "שִׁיר אַחֵר"}],
                },
            ]
        },
    }


def referenced_unit():
    data = unit()
    for i, segment in enumerate(data["languages"]["he"], 1):
        segment.update(
            corresp=data["urn"] + "/part_" + str(i),
            reference_unit="prayer-part",
            source="urn:x-opensiddur:text:prayer:synthetic",
            source_type="prayer",
        )
    return data


def documentary_recipe(data, row_members):
    return {
        "units": [data],
        "title": {"he": "Synthetic"},
        "order": [
            {
                "key": data["stem"],
                "witnesses": ["he"],
                "ranges": [
                    {
                        "target": members[0],
                        "witnesses": ["he"],
                        "parts": [
                            {"target": member, "witnesses": ["he"]}
                            for member in members
                        ],
                    }
                    for members in row_members
                ],
            }
        ],
    }


def anchored_source():
    data = referenced_unit()
    data["publication_context"] = (
        "urn:x-opensiddur:text:siddur:yom_kippur/daytime/synthetic_anchor_ids"
    )
    data["map_root"] = False
    for part in data["languages"]["he"]:
        for fragment in part["fragments"]:
            fragment["text"] = "קְרִיאַת"
    return data


class TestMixedSourceContainers(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.tmp_path = Path(temporary.name)

    def test_complete_work_keeps_prose_between_two_poetic_groups(self):
        root = unit_document(unit(), "he", VOLUME)
        source = root.find(T + "text/" + T + "body/" + T + "div")
        blocks = [node for node in source if node.tag in {T + "p", T + "lg"}]
        self.assertEqual(
            [etree.QName(node).localname for node in blocks], ["lg", "p", "lg"]
        )
        self.assertEqual(" ".join("".join(blocks[0].itertext()).split()), "שִׁיר אֶחָד")
        self.assertEqual(
            " ".join("".join(blocks[1].itertext()).split()), "מִשְׁפָּט שָׁלֵם וְהֶמְשֵׁכוֹ"
        )
        self.assertEqual(" ".join("".join(blocks[2].itertext()).split()), "שִׁיר אַחֵר")
        self.assertEqual(len(blocks[1].findall(T + "pb")), 1)

    def test_unannotated_older_units_keep_their_existing_poetry_default(self):
        data = unit()
        for segment in data["languages"]["he"]:
            segment.pop("source_container")
        root = unit_document(data, "he", VOLUME)
        self.assertEqual(len(root.findall(".//" + T + "lg")), 1)
        self.assertEqual(len(root.findall(".//" + T + "l")), 3)
        self.assertTrue(not root.findall(".//" + T + "p"))

    def test_one_continuous_prose_paragraph_can_have_several_reference_parts(self):
        data = unit()
        parts = data["languages"]["he"]
        parts[1]["paragraph"] = 1
        for part in parts[:2]:
            part["source_container"] = "p"
        root = unit_document(data, "he", VOLUME)
        self.assertEqual(len(root.findall(".//" + T + "p")), 1)
        self.assertIn("וְהֶמְשֵׁכוֹ", "".join(root.find(".//" + T + "p").itertext()))

    def test_unsupported_or_inconsistent_source_containers_are_rejected(self):
        for value in ["div", "note", None]:
            with self.subTest(value=value):
                data = unit()
                data["languages"]["he"][1]["source_container"] = value
                with self.assertRaisesRegex(ValueError, "Source container"):
                    unit_document(data, "he", VOLUME)
                data = deepcopy(unit())
                data["languages"]["he"][1]["paragraph"] = 1
                with self.assertRaisesRegex(ValueError, "cannot change"):
                    unit_document(data, "he", VOLUME)

    def test_invalid_parashah_type_is_rejected(self):
        for kind in ["closed-4", "other", None]:
            with self.subTest(kind=kind):
                data = unit()
                data["languages"]["he"][1]["source_paragraph_type"] = kind
                with self.assertRaisesRegex(ValueError, "paragraph type"):
                    unit_document(data, "he", VOLUME)
