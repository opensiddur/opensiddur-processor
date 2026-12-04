"""Synthetic scope and documentary printing checks for repetition sources."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

from lxml import etree

from opensiddur.exporter.cache import XMLCache
from opensiddur.exporter.external_compiler import ExternalCompilerProcessor
from opensiddur.exporter.linear import LinearData
from opensiddur.exporter.refdb import ReferenceDatabase, find_end_of_mapping
from opensiddur.importer.marmorstein_yom_kippur_day import PROJECTS
from opensiddur.importer.marmorstein_yom_kippur_day.repetition import (
    apparatus_transclusions,
    citation_punctuation,
    part_source_pages,
    printed_occurrences,
    source_witness,
    stanza_boundaries,
)
from opensiddur.importer.scan.authoring import element

T = "{http://www.tei-c.org/ns/1.0}"
N = {"tei": T[1:-1], "j": "http://jewishliturgy.org/ns/jlptei/2"}


class TestStanzaScopes(unittest.TestCase):
    def source(self):
        root = etree.Element(T + "TEI")
        group = element(element(root, "text"), "body")
        for name, text in [
            ("whole/a", "First"),
            ("whole/b", "Response"),
            ("whole/c", "Unrelated"),
        ]:
            p = element(group, "p")
            element(p, "milestone", unit="prayer-part", corresp=name).tail = text
        return root

    def test_outer_scope_closes_before_unrelated_part(self):
        root = self.source()
        stanza_boundaries(
            root, [{"corresp": "whole", "members": ["whole/a", "whole/b"]}]
        )
        markers = root.xpath("//tei:milestone", namespaces=N)
        self.assertEqual(
            [(n.get("unit"), n.get("corresp")) for n in markers],
            [
                ("stanza", "whole"),
                ("prayer-part", "whole/a"),
                ("prayer-part", "whole/b"),
                ("stanza", None),
                ("prayer-part", "whole/c"),
            ],
        )
        self.assertEqual("".join(root.itertext()), "FirstResponseUnrelated")

    def test_compiled_outer_stanza_and_inner_part_have_exact_extent(self):
        root = self.source()
        stanza_boundaries(
            root, [{"corresp": "whole", "members": ["whole/a", "whole/b"]}]
        )
        for identity, expected in [
            ("whole", "FirstResponse"),
            ("whole/a", "First"),
            ("whole/b", "Response"),
        ]:
            with self.subTest(identity=identity):
                self.assert_compiled_range(root, identity, expected)

    def assert_compiled_range(self, root, identity, expected):
        (marker,) = root.xpath("//*[@corresp=$identity]", identity=identity)
        end, tail = find_end_of_mapping(marker)
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            directory = base / PROJECTS["he"]
            directory.mkdir()
            (directory / "source.xml").write_bytes(etree.tostring(root))
            state = LinearData()
            state.xml_cache.base_path = base
            compiler = ExternalCompilerProcessor(
                PROJECTS["he"],
                "source.xml",
                root.getroottree().getpath(marker),
                end,
                include_tail_after_end=tail,
                linear_data=state,
                reference_database=MagicMock(),
            )
            result = compiler.process()
            self.assertEqual(
                "".join(
                    "".join(node.itertext()) + (node.tail or "") for node in result
                ).strip(),
                expected,
            )

    def test_separate_alternate_verse_range_excludes_siglum_and_main_reading(self):
        context = "urn:x-opensiddur:text:siddur:yom_kippur/daytime/repetition_alternatives/example"
        verse = "urn:x-opensiddur:text:bible:psalms/1/1"
        unit = {
            "stem": "example",
            "urn": context,
            "title": {"he": "Alternate"},
            "languages": {
                "he": [
                    {
                        "paragraph": 1,
                        "corresp": context + "/text",
                        "fragments": [
                            {
                                "text": "Prefix Quoted words Suffix",
                                "scan": "s2",
                                "printed_page": "1",
                                "page_start": True,
                                "quotations": [
                                    {
                                        "text": "Quoted words",
                                        "source_reference": verse,
                                        "chapter_corresp": context + "/chapter",
                                        "source_reference_corresp": context + "/verse",
                                        "inline_scope": True,
                                    }
                                ],
                            }
                        ],
                    }
                ]
            },
        }
        root = source_witness(unit, "he")
        self.assert_compiled_range(root, context + "/verse", "Quoted words")

    def test_page_change_belongs_to_the_new_part_not_the_previous_range(self):
        context = "urn:x-opensiddur:text:poem:example"
        unit = {
            "stem": "example",
            "urn": context,
            "title": {"he": "Example"},
            "languages": {
                "he": [
                    {
                        "paragraph": 1,
                        "corresp": context + "/first",
                        "fragments": [
                            {
                                "text": "First",
                                "scan": "s2",
                                "printed_page": "1",
                                "page_start": True,
                            }
                        ],
                    },
                    {
                        "paragraph": 1,
                        "corresp": context + "/second",
                        "fragments": [
                            {
                                "text": "Second",
                                "scan": "s4",
                                "printed_page": "2",
                                "page_start": True,
                            }
                        ],
                    },
                ]
            },
        }
        root = source_witness(unit, "he")
        marker = root.xpath("//*[@corresp=$identity]", identity=context + "/first")[0]
        end, _ = find_end_of_mapping(marker)
        endpoint = root.xpath(end, namespaces=root.nsmap)[0]
        self.assertFalse(endpoint.tag == T + "pb" and endpoint.get("n") == "2")
        # No marker for the second page may occur before its opening part marker.
        second = root.xpath("//*[@corresp=$identity]", identity=context + "/second")[0]
        self.assertFalse(
            second.xpath("preceding-sibling::tei:pb[@n='2']", namespaces=N)
        )
        self.assert_compiled_range(root, context + "/first", "First")
        self.assert_compiled_range(root, context + "/second", "Second")

    def test_genuine_page_positions_are_not_removed_as_redundant(self):
        for case in ("before_words", "marker_words", "different_page", "interior"):
            with self.subTest(case=case):
                root = etree.Element(T + "p")
                before = element(root, "pb", facs="first", n="1")
                marker = element(
                    root, "milestone", unit="prayer-part", corresp="example"
                )
                after = element(root, "pb", facs="first", n="1")
                if case == "before_words":
                    before.tail = "First words"
                elif case == "marker_words":
                    marker.tail = "First words"
                elif case == "different_page":
                    after.set("facs", "second")
                else:
                    marker.set("unit", "verse")
                part_source_pages(root)
                self.assertEqual(len(root.findall(T + "pb")), 2)

    def test_nonconsecutive_or_backwards_members_fail(self):
        for members in (
            ["whole/a", "whole/c"],
            ["whole/b", "whole/a"],
            ["whole/a", "absent"],
        ):
            with self.subTest(members=members), self.assertRaises(ValueError):
                stanza_boundaries(
                    self.source(), [{"corresp": "whole", "members": members}]
                )


class TestApparatusScopes(unittest.TestCase):
    def source(self):
        root = etree.Element(T + "TEI")
        note = element(element(root, "standOff"), "note")
        element(element(note, "p"), "seg", "NA Alternate words", type="variant")
        element(element(element(root, "text"), "body"), "p", "Main reading")
        return root

    def test_note_transcludes_only_actual_alternate_source(self):
        root = self.source()
        apparatus_transclusions(
            root,
            [
                {
                    "note": 0,
                    "label": "NA",
                    "text": "Alternate words",
                    "target": "alternate",
                }
            ],
            "en",
        )
        p = root.find(T + "standOff/" + T + "note/" + T + "p")
        self.assertEqual(p.find(T + "seg").text, "NA")
        self.assertEqual(p.findall(T + "milestone"), [])
        self.assertTrue(
            p.find("j:transclude", N).get("target").startswith("alternate@")
        )
        self.assertEqual("".join(root.find(T + "text").itertext()), "Main reading")

    def test_stale_alternate_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "exactly reproduce"):
            apparatus_transclusions(
                self.source(),
                [
                    {
                        "note": 0,
                        "label": "NA",
                        "text": "Changed words",
                        "target": "alternate",
                    }
                ],
                "en",
            )


class TestCitationPunctuation(unittest.TestCase):
    def test_only_annotation_separator_before_punctuation_is_removed(self):
        root = etree.Element(T + "TEI")
        element(element(root, "standOff"), "note", target="#citation")
        p = element(element(element(root, "text"), "body"), "p", "Days")
        anchor = element(p, "anchor")
        anchor.set("{http://www.w3.org/XML/1998/namespace}id", "citation")
        for tail, expected in [
            (" . Untouched .", ". Untouched ."),
            ("\t:", ":"),
            (" next word", " next word"),
            ("\n.", "\n."),
        ]:
            with self.subTest(tail=tail):
                anchor.tail = tail
                citation_punctuation(root)
                self.assertEqual(anchor.tail, expected)

    def test_repeat_reference_selects_visible_occurrence_without_changing_label(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            source_instruction,
        )

        root = etree.Element(T + "p")
        instruction = {
            "text": "Repeat",
            "language": "en",
            "witnesses": ["en"],
            "reference": "urn:x-opensiddur:text:prayer:example",
            "reference_occurrence": "urn:x-opensiddur:text:siddur:yom_kippur/daytime/example",
        }
        source_instruction(root, instruction, "en")
        ref = root.find(T + "note/" + T + "ref")
        self.assertEqual(ref.text, "Repeat")
        self.assertTrue(
            ref.get("target").startswith(instruction["reference_occurrence"] + "@")
        )
        self.assertEqual(
            instruction["reference"], "urn:x-opensiddur:text:prayer:example"
        )

    def test_explicit_foreign_rubric_paragraph_keeps_its_language(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            source_instruction,
        )

        root = etree.Element(T + "div")
        source_instruction(
            root,
            {
                "text": "Source instruction",
                "language": "en",
                "witnesses": ["he"],
                "paragraph": True,
            },
            "he",
        )
        paragraph = root.find(T + "note/" + T + "p")
        self.assertEqual(
            paragraph.get("{http://www.w3.org/XML/1998/namespace}lang"), "en"
        )
        self.assertEqual("".join(paragraph.itertext()), "Source instruction")


class TestPartAlignment(unittest.TestCase):
    def recipe(self):
        from opensiddur.importer.marmorstein_yom_kippur_day import ROOT_URN

        context = ROOT_URN + "/synthetic/response"
        unit = {
            "stem": "synthetic_response",
            "urn": "urn:x-opensiddur:text:poem:synthetic_response",
            "title": {"he": "Example", "en": "Example"},
            "languages": {},
            "poetry": {"he": True},
        }
        for lang, words in {
            "he": ["קורא קצר", "תשובת קהל"],
            "en": ["Reader words " * 30, "Congregation response"],
        }.items():
            unit["languages"][lang] = [
                {
                    "paragraph": 1,
                    "corresp": context + "/" + name,
                    "fragments": [
                        {
                            "text": word.strip(),
                            "scan": "s2",
                            "printed_page": "1",
                            "page_start": True,
                        }
                    ],
                }
                for name, word in zip(["reader", "response"], words)
            ]
        span = {
            "target": context + "/reader",
            "alignment_corresp": context + "/alignment",
            "witnesses": ["he", "en"],
            "parts": [
                {"target": context + "/reader", "witnesses": ["he", "en"]},
                {"target": context + "/response", "witnesses": ["he", "en"]},
            ],
        }
        return {
            "title": {"he": "Example", "en": "Example"},
            "units": [unit],
            "order": [
                {
                    "key": unit["stem"],
                    "align_parts": True,
                    "poetry_wrapper": ["he"],
                    "continuous_prose": ["en"],
                    "ranges": [span],
                }
            ],
        }

    def test_responsive_counterparts_get_separate_actual_parallel_rows(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            service_document,
        )

        recipe = self.recipe()
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            with ReferenceDatabase(base / "references.sqlite") as db:
                for lang, project in PROJECTS.items():
                    directory = base / project
                    directory.mkdir()
                    for name, root in [
                        ("source.xml", source_witness(recipe["units"][0], lang)),
                        ("index.xml", service_document(recipe, lang)),
                    ]:
                        path = directory / name
                        path.write_bytes(etree.tostring(root))
                        db.index_file(path, project, name)
                state = LinearData(
                    xml_cache=XMLCache(base),
                    parallel_projects=[PROJECTS["en"]],
                    project_priority=[PROJECTS["he"]],
                )
                compiled = ExternalCompilerProcessor(
                    PROJECTS["he"],
                    "index.xml",
                    linear_data=state,
                    reference_database=db,
                ).process()[0]
                ns = {"p": "http://jewishliturgy.org/ns/processing"}
                rows = compiled.xpath(
                    "//p:parallel[p:parallelItem[@role='primary'][contains(.,'תשובת קהל')]]",
                    namespaces=ns,
                )
                self.assertEqual(len(rows), 1)
                counterpart = rows[0].find("p:parallelItem[@role='parallel']", ns)
                self.assertIsNotNone(counterpart)
                self.assertIn("Congregation response", "".join(counterpart.itertext()))
                self.assertNotIn("Reader words", "".join(counterpart.itertext()))

    def test_missing_counterpart_and_colliding_structural_keys_fail(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            service_document,
        )

        for case in ["missing", "unaligned", "collision"]:
            recipe = self.recipe()
            item = recipe["order"][0]
            span = item["ranges"][0]
            if case == "missing":
                span["parts"][1]["witnesses"] = ["he"]
            elif case == "unaligned":
                span.pop("alignment_corresp")
            else:
                import copy

                extra = copy.deepcopy(span)
                extra["alignment_corresp"] += "/part_1"
                item["ranges"].append(extra)
            with self.subTest(case=case), self.assertRaises(ValueError):
                service_document(recipe, "he")


class TestPrintedOccurrences(unittest.TestCase):
    def source(self):
        root = etree.Element(T + "TEI")
        header = element(root, "teiHeader")
        element(element(element(header, "fileDesc"), "sourceDesc"), "bibl")
        element(
            element(element(element(root, "text"), "body"), "div", corresp="prayer"),
            "p",
            "First.",
        )
        unit = {
            "urn": "prayer",
            "languages": {"en": [{"fragments": [{"text": "First."}]}]},
            "printed_occurrences": {
                "en": [
                    {
                        "condition": "first",
                        "text": "First.",
                        "scan": "s2",
                        "printed_page": "1",
                    },
                    {
                        "condition": "reprise",
                        "text": "First,",
                        "scan": "s4",
                        "printed_page": "2",
                    },
                ]
            },
        }
        return root, unit

    def test_reprise_preserves_its_own_punctuation_and_facsimile(self):
        root, unit = self.source()
        printed_occurrences(root, unit, "en")
        options = root.xpath("//j:option", namespaces=N)
        self.assertEqual(["".join(n.itertext()) for n in options], ["First.", "First,"])
        self.assertEqual([n.get("corresp") for n in options], ["first", "reprise"])
        self.assertTrue(options[0].find(T + "pb").get("facs").endswith("n1.jpg"))
        self.assertTrue(options[1].find(T + "pb").get("facs").endswith("n3.jpg"))
        self.assertEqual(
            root.xpath("count(//tei:div[@corresp='prayer'])", namespaces=N), 1
        )

    def test_stale_initial_or_duplicate_setting_is_rejected(self):
        for changed in ("words", "condition"):
            root, unit = self.source()
            if changed == "words":
                unit["printed_occurrences"]["en"][0]["text"] = "Changed"
            else:
                unit["printed_occurrences"]["en"][1]["condition"] = "first"
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                printed_occurrences(root, unit, "en")
