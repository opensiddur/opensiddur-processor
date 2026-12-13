"""Regression coverage for independently optional source additions."""

import tempfile
import unittest
from pathlib import Path

from lxml import etree

from opensiddur.exporter.external_compiler import ExternalCompilerProcessor
from opensiddur.exporter.linear import LinearData
from opensiddur.exporter.refdb import ReferenceDatabase
from opensiddur.importer.heidenheim_1965 import units
from opensiddur.importer.marmorstein_rosh_hashanah_1 import PROJECTS
from opensiddur.importer.marmorstein_rosh_hashanah_1 import build as b
from opensiddur.importer.marmorstein_rosh_hashanah_1.build import VOLUME as DAY_ONE


def unit_document(unit, lang):
    """Render with day one's volume."""
    return units.unit_document(unit, lang, DAY_ONE)


ROOT = "urn:x-opensiddur:text:poem:hymn_of_divine_unity_for_the_fourth_day_paytan"
OUTER = ROOT.replace(":text:", ":condition:") + "/additional_couplet"
INNER = OUTER + "/divine_name"
NS = {"t": b.TEI, "j": b.J}


class SourceEncodingTests(unittest.TestCase):
    def unit(self):
        return {
            "stem": "example",
            "urn": ROOT,
            "title": {"he": "דוגמה"},
            "poetry": {"he": True},
            "languages": {
                "he": [
                    {
                        "paragraph": 1,
                        "corresp": ROOT + "/1",
                        "reference_unit": "stanza",
                        "end_reference": True,
                        "fragments": [
                            {
                                "scan": "s1",
                                "printed_page": "1",
                                "text": "(אָב (יְיָ) גַּד)",
                                "optional_spans": [
                                    {
                                        "printed": "(אָב (יְיָ) גַּד)",
                                        "text": "אָב (יְיָ) גַּד",
                                        "condition": OUTER,
                                    }
                                ],
                            }
                        ],
                    },
                    {
                        "paragraph": 2,
                        "corresp": ROOT + "/2",
                        "reference_unit": "stanza",
                        "fragments": [
                            {"scan": "s1", "printed_page": "1", "text": "סוֹף"}
                        ],
                    },
                ]
            },
            "source_encoding": {
                "he": {
                    "reference_terminators_outside_container": True,
                    "interpretations": [
                        {
                            "stem": "example",
                            "kind": "optional",
                            "xml_id": "example_optional",
                            "condition": OUTER,
                            "inner_condition": INNER,
                            "missing_opener": False,
                        }
                    ],
                }
            },
        }

    def compile(self, document, features, target=ROOT, annotations=False):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            project = PROJECTS["he"]
            path = directory / project
            path.mkdir()
            (path / "example.xml").write_bytes(etree.tostring(document))
            database = ReferenceDatabase(directory / "references.db")
            self.addCleanup(database.close)
            database.sync_project(project, directory)
            root, body = b.document("he", project, "QA", ROOT)
            idno = root.find(".//{" + b.TEI + "}publicationStmt/{" + b.TEI + "}idno")
            idno.getparent().remove(idno)
            declaration = b.element(body, "j:declare")
            declaration.set(b.XML + "id", "settings")
            b.feature_structures(
                declaration, [{"type": "opensiddur:variant", "features": features}]
            )
            b.element(
                body, "j:transclude", type="external", target=target + "@" + project
            )
            b.element(body, "j:endDeclare", target="#settings")
            (path / "caller.xml").write_bytes(etree.tostring(root))
            data = LinearData()
            data.xml_cache.base_path = directory
            if annotations:
                data.annotation_projects = [project]
            return ExternalCompilerProcessor(
                project, "caller.xml", linear_data=data, reference_database=database
            ).process()[0]

    def words(self, root):
        return " ".join("".join(root.find(".//{" + b.TEI + "}body").itertext()).split())

    def test_explicit_divine_name_marks_only_the_named_source_span(self):
        unit = self.unit()
        unit["languages"]["he"] = [
            {
                "paragraph": 1,
                "fragments": [
                    {"scan": "s1", "printed_page": "1", "text": "ברוך ה׳ אחד"}
                ],
            }
        ]
        unit["source_encoding"]["he"] = {"divine_names": ["ה׳"]}
        document = unit_document(unit, "he")
        names = document.xpath(
            "//j:divineName", namespaces={"j": "http://jewishliturgy.org/ns/jlptei/2"}
        )
        self.assertEqual([node.text for node in names], ["ה׳"])
        self.assertEqual(self.words(document), "ברוך ה׳ אחד")
        unit["languages"]["he"][0]["fragments"][0]["text"] += " ה׳"
        with self.assertRaisesRegex(
            ValueError, "expected 1 marked by the shared marker"
        ):
            unit_document(unit, "he")
        unit["source_encoding"]["he"]["divine_names"] = [""]
        with self.assertRaisesRegex(ValueError, "nonempty"):
            unit_document(unit, "he")

    def test_counted_divine_names_preserve_repeated_text_and_mixed_slots(self):
        for text in ("ברוך ה׳ אחד ה׳ סוף", "ברוך ה׳ ויי ה׳ סוף"):
            with self.subTest(text=text):
                unit = self.unit()
                unit["languages"]["he"] = [
                    {
                        "paragraph": 1,
                        "fragments": [
                            {"scan": "s1", "printed_page": "1", "text": text}
                        ],
                    }
                ]
                unit["source_encoding"]["he"] = {
                    "divine_names": [{"text": "ה׳", "count": 2}]
                }
                document = unit_document(unit, "he")
                names = document.xpath("//j:divineName", namespaces={"j": b.J})
                self.assertEqual(sum(node.text == "ה׳" for node in names), 2)
                self.assertEqual(self.words(document), text)

    def test_counted_divine_names_reject_stale_or_invalid_counts(self):
        for count in (0, 1, 3, True, "2"):
            with self.subTest(count=count):
                unit = self.unit()
                unit["languages"]["he"] = [
                    {
                        "paragraph": 1,
                        "fragments": [
                            {"scan": "s1", "printed_page": "1", "text": "א ה׳ ב ה׳ ג"}
                        ],
                    }
                ]
                unit["source_encoding"]["he"] = {
                    "divine_names": [{"text": "ה׳", "count": count}]
                }
                with self.assertRaises(ValueError):
                    unit_document(unit, "he")

    def test_outer_omission_does_not_swallow_next_stanza(self):
        document = unit_document(self.unit(), "he")
        result = self.compile(document, {OUTER: False, INNER: True})
        self.assertEqual(self.words(result), "סוֹף")

    def test_inner_divine_name_is_independently_optional(self):
        document = unit_document(self.unit(), "he")
        result = self.compile(document, {OUTER: True, INNER: False})
        self.assertEqual(self.words(result), "אָב גַּד סוֹף")
        result = self.compile(document, {OUTER: True, INNER: True})
        self.assertEqual(self.words(result), "אָב יְיָ גַּד סוֹף")

    def test_false_part_still_resolves_without_neighbor(self):
        document = unit_document(self.unit(), "he")
        result = self.compile(document, {OUTER: False, INNER: True}, target=ROOT + "/1")
        self.assertEqual(self.words(result), "")
        terminators = document.xpath(
            '//t:milestone[@unit="stanza"][not(@corresp)]', namespaces=NS
        )
        self.assertTrue(terminators)
        self.assertTrue(
            all(
                element.getparent().tag == "{" + b.TEI + "}lg"
                for element in terminators
            )
        )

    def test_unknown_encoding_directive_is_rejected(self):
        unit = self.unit()
        unit["source_encoding"]["he"]["misspelled_directive"] = True
        with self.assertRaisesRegex(ValueError, "source interpretation"):
            unit_document(unit, "he")

    def test_malformed_interpretations_fail_closed(self):
        for change in [
            {"stem": "different"},
            {"kind": "unknown"},
            {"inner_conditions": INNER},
        ]:
            with self.subTest(change=change):
                unit = self.unit()
                unit["source_encoding"]["he"]["interpretations"][0].update(change)
                with self.assertRaises(ValueError):
                    unit_document(unit, "he")

    def test_nested_name_must_be_inside_its_outer_scope(self):
        unit = self.unit()
        fragment = unit["languages"]["he"][0]["fragments"][0]
        fragment.update(text="יְיָ (אָב)")
        fragment["optional_spans"][0].update(printed="(אָב)", text="אָב")
        with self.assertRaisesRegex(ValueError, "inside its outer scope"):
            unit_document(unit, "he")

    def test_nested_scope_rejects_two_divine_names(self):
        unit = self.unit()
        fragment = unit["languages"]["he"][0]["fragments"][0]
        fragment.update(text="(אָב (יְיָ) וְ(יְיָ) גַּד)")
        fragment["optional_spans"][0].update(
            printed=fragment["text"], text=fragment["text"][1:-1]
        )
        with self.assertRaisesRegex(ValueError, "inside its outer scope"):
            unit_document(unit, "he")

    def test_footnote_removal_cannot_change_a_word(self):
        unit = self.unit()
        unit["source_encoding"]["he"]["remove_prayer_footnote_marker"] = {
            "printed": "אָב*",
            "text": "גַּד",
        }
        with self.assertRaisesRegex(ValueError, "Only the printed footnote"):
            unit_document(unit, "he")

    def test_missing_opener_note_keeps_and_drops_with_its_words(self):
        unit = self.unit()
        fragment = unit["languages"]["he"][0]["fragments"][0]
        fragment.update(text="אָב גַּד)")
        fragment["optional_spans"][0].update(printed=fragment["text"], text="אָב גַּד")
        rule = unit["source_encoding"]["he"]["interpretations"][0]
        rule.pop("inner_condition")
        rule.update(missing_opener=True, whole_line=True, text=fragment["text"])
        document = unit_document(unit, "he")
        self.assertEqual(
            len(document.xpath("//t:choice[t:sic and t:corr]", namespaces=NS)), 1
        )
        for included in (True, False):
            with self.subTest(included=included):
                result = self.compile(document, {OUTER: included}, annotations=True)
                notes = result.xpath('//t:note[@type="commentary"]', namespaces=NS)
                self.assertEqual(len(notes), int(included))

    def test_alternate_colon_and_annotation_are_not_prayer_words(self):
        unit = self.unit()
        fragment = unit["languages"]["he"][0]["fragments"][0]
        choices = [
            {"text": "אָב", "corresp": OUTER + "/main"},
            {"text": "גַּד", "corresp": OUTER + "/alternate"},
        ]
        fragment.clear()
        fragment.update(
            scan="s1",
            printed_page="1",
            text="אָב (נ״א גַּד:)",
            alternatives=[
                {
                    "printed": "אָב (נ״א גַּד:)",
                    "readings": choices,
                    "xml_id": "source_alternate",
                }
            ],
        )
        unit["source_encoding"]["he"]["interpretations"] = [
            {
                "stem": "example",
                "kind": "alternate",
                "xml_id": "source_alternate",
                "choices": choices,
                "printed_annotation": "(נ״א גַּד:)",
                "colon_after_choice": True,
            }
        ]
        document = unit_document(unit, "he")
        choice = document.xpath("//t:choice[j:option]", namespaces=NS)[0]
        self.assertTrue(choice.tail.startswith(":"))
        self.assertEqual(
            len(document.xpath('//t:standOff[@type="notes"]', namespaces=NS)), 1
        )
        result = self.compile(
            document, {OUTER + "/main": False, OUTER + "/alternate": True}
        )
        self.assertEqual(self.words(result), "גַּד: סוֹף")

    def test_quotation_cannot_discard_existing_semantics(self):
        from opensiddur.importer.heidenheim_1965.source_encoding import (
            apply_source_encoding,
        )

        for problem in ("chapter", "span", "prefix"):
            with self.subTest(problem=problem):
                root, body = b.document("he", PROJECTS["he"], "QA", ROOT)
                paragraph = b.element(body, "p")
                if problem == "prefix":
                    paragraph.text = "outside words"
                b.element(
                    paragraph,
                    "milestone",
                    unit="chapter",
                    **({"corresp": ROOT + "/other"} if problem == "chapter" else {}),
                )
                b.element(
                    paragraph,
                    "seg",
                    "words",
                    source=ROOT,
                    **({"type": "example"} if problem == "span" else {}),
                )
                unit = {
                    "stem": "example",
                    "source_encoding": {
                        "he": {
                            "continuous_quotation_chapter": {
                                "n": "1",
                                "paragraphs": 1,
                                "corresp": ROOT + "/quotation",
                            }
                        }
                    },
                }
                with self.assertRaises(ValueError):
                    apply_source_encoding(root, unit, "he", identifier="sample_item")
