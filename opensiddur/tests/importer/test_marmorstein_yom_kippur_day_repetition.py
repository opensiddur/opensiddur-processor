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
            "languages": {
                "en": [
                    {
                        "fragments": [
                            {"text": "First.", "scan": "s2", "printed_page": "1"}
                        ]
                    }
                ]
            },
            "printed_occurrences": {
                "he": [
                    {
                        "condition": "urn:x-opensiddur:condition:synthetic_printing/first",
                        "text": "ראשון",
                        "scan": "s2",
                    },
                    {
                        "condition": "urn:x-opensiddur:condition:synthetic_printing/reprise",
                        "text": "שני",
                        "scan": "s4",
                    },
                ],
                "en": [
                    {
                        "condition": "urn:x-opensiddur:condition:synthetic_printing/first",
                        "text": "First.",
                        "scan": "s2",
                        "printed_page": "1",
                    },
                    {
                        "condition": "urn:x-opensiddur:condition:synthetic_printing/reprise",
                        "text": "First,",
                        "scan": "s4",
                        "printed_page": "2",
                    },
                ],
            },
        }
        return root, unit

    def test_reprise_preserves_its_own_punctuation_and_facsimile(self):
        root, unit = self.source()
        printed_occurrences(root, unit, "en")
        options = root.xpath("//j:option", namespaces=N)
        self.assertEqual(["".join(n.itertext()) for n in options], ["First.", "First,"])
        self.assertEqual(
            [n.get("corresp") for n in options],
            [
                "urn:x-opensiddur:condition:synthetic_printing/first",
                "urn:x-opensiddur:condition:synthetic_printing/reprise",
            ],
        )
        self.assertTrue(options[0].find(T + "pb").get("facs").endswith("n1.jpg"))
        self.assertTrue(options[1].find(T + "pb").get("facs").endswith("n3.jpg"))
        self.assertEqual(
            root.xpath("count(//tei:div[@corresp='prayer'])", namespaces=N), 1
        )

    def test_reprise_keeps_bounded_quotation_without_invented_numerals(self):
        root, unit = self.source()
        verse = "urn:x-opensiddur:text:bible:psalms/1/1"
        for index, occurrence in enumerate(unit["printed_occurrences"]["en"]):
            context = "urn:x-opensiddur:text:siddur:example/printing_" + str(index)
            occurrence["quotations"] = [
                {
                    "text": "First",
                    "source_reference": verse,
                    "chapter_corresp": context + "/chapter",
                    "source_reference_corresp": context + "/verse",
                    "inline_scope": True,
                }
            ]
        unit["languages"]["en"][0]["fragments"][0]["quotations"] = unit[
            "printed_occurrences"
        ]["en"][0]["quotations"]
        for occurrence in unit["printed_occurrences"]["en"]:
            occurrence["fragments"] = [
                {
                    key: occurrence[key]
                    for key in ("text", "scan", "printed_page", "quotations")
                }
            ]
        printed_occurrences(root, unit, "en")
        options = root.xpath("//j:option", namespaces=N)
        self.assertEqual(["".join(n.itertext()) for n in options], ["First.", "First,"])
        for index, option in enumerate(options):
            quote = option.find(T + "seg")
            self.assertEqual(quote.get("source"), verse)
            self.assertEqual("".join(quote.itertext()), "First")
            markers = list(option.iter(T + "milestone"))
            self.assertEqual(
                [m.get("unit") for m in markers],
                ["chapter", "verse", "verse", "chapter"],
            )
            self.assertTrue(all(m.get("n") is None for m in markers))
            self.assertTrue(markers[1].get("corresp").endswith(str(index) + "/verse"))
            self.assertIsNone(markers[2].get("corresp"))
            self.assertEqual(quote.tail, "." if index == 0 else ",")

    def test_source_and_occurrence_fragments_preserve_the_same_quotation(self):
        from copy import deepcopy

        verse = "urn:x-opensiddur:text:bible:psalms/1/1"
        citation = {
            "text": "First",
            "source_reference": verse,
            "chapter_corresp": "urn:x-opensiddur:text:siddur:example/chapter",
            "source_reference_corresp": "urn:x-opensiddur:text:siddur:example/verse",
            "inline_scope": True,
        }
        for case in ["identical", "changed source attribution", "extra alternate page"]:
            with self.subTest(case=case):
                root, unit = self.source()
                first, alternate = unit["printed_occurrences"]["en"]
                source = unit["languages"]["en"][0]["fragments"][0]
                source["quotations"] = [deepcopy(citation)]
                first["quotations"] = [deepcopy(citation)]
                first["fragments"] = [deepcopy(source)]
                if case == "changed source attribution":
                    source["quotations"][0]["source_reference"] = verse + "/a"
                if case == "extra alternate page":
                    alternate["fragments"] = [
                        {"text": "First", "scan": "s4"},
                        {"text": ",", "scan": "s6"},
                    ]
                if case == "identical":
                    printed_occurrences(root, unit, "en")
                    quotes = root.xpath("//j:option/tei:seg", namespaces=N)
                    self.assertEqual([q.get("source") for q in quotes], [verse])
                    self.assertEqual("".join(quotes[0].itertext()), "First")
                else:
                    before = etree.tostring(root)
                    with self.assertRaises(ValueError):
                        printed_occurrences(root, unit, "en")
                    self.assertEqual(etree.tostring(root), before)

    def test_stale_initial_or_duplicate_setting_is_rejected(self):
        for changed in ("words", "condition"):
            root, unit = self.source()
            if changed == "words":
                unit["printed_occurrences"]["en"][0]["text"] = "Changed"
            else:
                unit["printed_occurrences"]["en"][1]["condition"] = (
                    "urn:x-opensiddur:condition:synthetic_printing/first"
                )
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                printed_occurrences(root, unit, "en")

    def sole_translation(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.morning import (
            witness_header,
        )

        identity = "urn:x-opensiddur:text:prayer:synthetic_printing"
        flag = "urn:x-opensiddur:condition:synthetic_printing/translated"
        other = "urn:x-opensiddur:condition:synthetic_printing/untranslated"
        root, body = witness_header("en", PROJECTS["en"], "Synthetic prayer", identity)
        element(element(body, "div", corresp=identity), "p", "Printed translation.")
        unit = {
            "urn": identity,
            "stem": "synthetic_printing",
            "languages": {
                "en": [
                    {
                        "fragments": [
                            {
                                "text": "Printed translation.",
                                "scan": "s4",
                                "printed_page": "2",
                            }
                        ]
                    }
                ]
            },
            "printed_occurrences": {
                "he": [
                    {"condition": flag, "text": "ראשון", "scan": "s4"},
                    {"condition": other, "text": "שני", "scan": "s6"},
                ],
                "en": [
                    {
                        "condition": flag,
                        "text": "Printed translation.",
                        "scan": "s4",
                        "printed_page": "2",
                    }
                ],
            },
        }
        return root, unit, flag

    def test_sole_translation_is_conditional_not_one_option_choice(self):
        root, unit, flag = self.sole_translation()
        printed_occurrences(root, unit, "en")
        self.assertFalse(root.xpath("//tei:choice | //j:option", namespaces=N))
        (condition,) = root.xpath("//j:conditional", namespaces=N)
        (feature,) = condition.xpath("./tei:fs/tei:f", namespaces=N)
        self.assertEqual(feature.getparent().get("type"), "opensiddur:variant")
        self.assertEqual(feature.get("name"), flag)
        self.assertEqual(feature[0].get("value"), "true")
        (end,) = root.xpath("//j:endConditional", namespaces=N)
        self.assertEqual(
            end.get("target"),
            "#" + condition.get("{http://www.w3.org/XML/1998/namespace}id"),
        )

    def test_two_sole_translations_keep_distinct_conditional_ranges(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.morning import (
            witness_header,
        )
        from opensiddur.importer.scan.authoring import normalized_xml

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            project = PROJECTS["en"]
            directory = base / project
            directory.mkdir()
            service, body = witness_header(
                "en", project, "Service", "urn:x-opensiddur:text:siddur:example"
            )
            paragraph = element(body, "p")
            with ReferenceDatabase(base / "references.sqlite") as database:
                for stem in ("first_text", "second_text"):
                    root, unit, _ = self.sole_translation()
                    previous = unit["urn"]
                    unit["stem"] = stem
                    unit["urn"] = "urn:x-opensiddur:text:prayer:" + stem
                    root.find(".//" + T + "div[@corresp]").set("corresp", unit["urn"])
                    idno = root.find(".//" + T + "publicationStmt/" + T + "idno")
                    idno.text = idno.text.replace(previous, unit["urn"])
                    printed_occurrences(root, unit, "en")
                    path = directory / (stem + ".xml")
                    path.write_text(normalized_xml(root), encoding="utf-8")
                    database.index_file(path, project, path.name)
                    element(
                        paragraph, "j:transclude", target=unit["urn"] + "@" + project
                    )
                path = directory / "service.xml"
                path.write_text(normalized_xml(service), encoding="utf-8")
                database.index_file(path, project, path.name)
                output = ExternalCompilerProcessor(
                    project,
                    path.name,
                    linear_data=LinearData(xml_cache=XMLCache(base)),
                    reference_database=database,
                ).process()[0]
                ids = output.xpath("//j:conditional/@xml:id", namespaces=N)
                ends = output.xpath("//j:endConditional/@target", namespaces=N)
                self.assertEqual(
                    [identity.rsplit("_", 1)[0] for identity in ids],
                    [
                        "first_text_translated_printing",
                        "second_text_translated_printing",
                    ],
                )
                self.assertEqual(ends, ["#" + i for i in ids])

    def test_printing_requires_real_scan_and_text_but_allows_unnumbered_pages(self):
        for case in (
            "missing source scan",
            "missing printed page",
            "Hebrew flag only",
            "malformed Hebrew scan",
            "empty Hebrew text",
            "unnumbered",
        ):
            with self.subTest(case=case):
                root, unit, _ = self.sole_translation()
                fragment = unit["languages"]["en"][0]["fragments"][0]
                part = unit["printed_occurrences"]["en"][0]
                hebrew = unit["printed_occurrences"]["he"][0]
                if case == "missing source scan":
                    fragment.pop("scan")
                elif case == "missing printed page":
                    fragment.pop("printed_page")
                elif case == "Hebrew flag only":
                    unit["printed_occurrences"]["he"][0] = {
                        "condition": hebrew["condition"]
                    }
                elif case == "malformed Hebrew scan":
                    hebrew["scan"] = "s0"
                elif case == "empty Hebrew text":
                    hebrew["text"] = " "
                else:
                    fragment["printed_page"] = None
                    part.pop("printed_page")
                    printed_occurrences(root, unit, "en")
                    self.assertIsNone(root.find(".//" + T + "pb").get("n"))
                    continue
                with self.assertRaises(ValueError):
                    printed_occurrences(root, unit, "en")

    def test_sole_translation_compiles_only_at_its_printing_with_own_page(self):
        from opensiddur.exporter.linear import ConditionalSettingEntry

        for available in (True, False, None):
            with (
                self.subTest(available=available),
                tempfile.TemporaryDirectory() as tmp,
            ):
                root, unit, flag = self.sole_translation()
                printed_occurrences(root, unit, "en")
                base = Path(tmp)
                directory = base / PROJECTS["en"]
                directory.mkdir()
                path = directory / "source.xml"
                path.write_bytes(etree.tostring(root))
                original = path.read_bytes()
                state = LinearData()
                state.xml_cache.base_path = base
                if available is not None:
                    state.conditional_settings.append(
                        ConditionalSettingEntry(
                            declare_id="synthetic-local-printing",
                            fs_type="opensiddur:variant",
                            feature_name=flag,
                            value=available,
                            source="init",
                        )
                    )
                (division,) = root.xpath("//tei:body/tei:div", namespaces=N)
                end, tail = find_end_of_mapping(division)
                result = ExternalCompilerProcessor(
                    PROJECTS["en"],
                    "source.xml",
                    root.getroottree().getpath(division),
                    end,
                    include_tail_after_end=tail,
                    linear_data=state,
                    reference_database=MagicMock(),
                ).process()
                output = etree.Element("output")
                output.extend(result)
                words = "".join(output.itertext()).strip()
                pages = output.xpath(".//tei:pb", namespaces=N)
                if available is False:
                    self.assertEqual(words, "")
                    self.assertEqual(pages, [])
                else:
                    self.assertEqual(words, "Printed translation.")
                    self.assertEqual(len(pages), 1)
                    self.assertTrue(pages[0].get("facs").endswith("n3.jpg"))
                    self.assertEqual(pages[0].get("n"), "2")
                if available is None:
                    self.assertTrue(output.xpath(".//j:conditional", namespaces=N))
                else:
                    self.assertFalse(output.xpath(".//j:conditional", namespaces=N))
                self.assertEqual(path.read_bytes(), original)

    def test_sole_translation_requires_evidence_of_another_printing(self):
        root, unit, _ = self.sole_translation()
        unit["printed_occurrences"].pop("he")
        with self.assertRaisesRegex(ValueError, "evidenced other occurrences"):
            printed_occurrences(root, unit, "en")

    def test_sole_translation_with_complete_header_passes_schema(self):
        from opensiddur.importer.util.validation import validate

        root, unit, _ = self.sole_translation()
        printed_occurrences(root, unit, "en")
        valid, errors = validate(etree.tostring(root, encoding="unicode"))
        self.assertTrue(valid, errors)

    def test_printing_rejects_source_structure_it_cannot_reconstruct(self):
        from copy import deepcopy

        cases = (
            "two_fragments_one_page",
            "two_pages",
            "two_segments",
            "segment_correspondence",
            "segment_condition",
            "fragment_optional_words",
            "page_resumption",
            "word_separator",
            "wrong_initial_scan",
        )
        for case in cases:
            root, unit, _ = self.sole_translation()
            segment = unit["languages"]["en"][0]
            fragment = segment["fragments"][0]
            if case in ("two_fragments_one_page", "two_pages"):
                fragment["text"] = "Printed"
                second = {**deepcopy(fragment), "text": "translation."}
                if case == "two_pages":
                    second.update(scan="s6", printed_page="3")
                segment["fragments"].append(second)
            elif case == "two_segments":
                fragment["text"] = "Printed"
                second = deepcopy(segment)
                second["fragments"][0]["text"] = "translation."
                unit["languages"]["en"].append(second)
            elif case == "segment_correspondence":
                segment["corresp"] = unit["urn"] + "/part"
            elif case == "segment_condition":
                segment["conditions"] = [
                    {
                        "type": "opensiddur:holiday-aggregate",
                        "features": {"shabbat": True},
                    }
                ]
            elif case == "fragment_optional_words":
                fragment["optional_spans"] = [
                    {
                        "printed": "translation.",
                        "text": "translation.",
                        "condition": "urn:x-opensiddur:condition:synthetic_printing/optional",
                    }
                ]
            elif case == "page_resumption":
                unit["page_resumptions"] = {"en": [{"scan": "s6"}]}
            elif case == "word_separator":
                unit["word_separators"] = {"en": ["translation."]}
            elif case == "wrong_initial_scan":
                fragment["scan"] = "s6"
            before = etree.tostring(root)
            with self.subTest(case=case):
                with self.assertRaises(ValueError):
                    printed_occurrences(root, unit, "en")
                self.assertEqual(etree.tostring(root), before)

    def test_translation_selectors_must_belong_to_hebrew_printings(self):
        for count in (1, 2):
            root, unit, _ = self.sole_translation()
            unit["printed_occurrences"]["en"][0]["condition"] = (
                "urn:x-opensiddur:condition:synthetic_printing/unrelated"
            )
            if count == 2:
                unit["printed_occurrences"]["en"].append(
                    {
                        "condition": "urn:x-opensiddur:condition:synthetic_printing/translated",
                        "text": "Another translation.",
                        "scan": "s6",
                        "printed_page": "3",
                    }
                )
            with self.subTest(count=count), self.assertRaises(ValueError):
                printed_occurrences(root, unit, "en")

    def test_hebrew_printing_preserves_poetry_line_structure(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.morning import (
            witness_header,
        )

        _, unit, _ = self.sole_translation()
        unit["poetry"] = {"he": True}
        unit["languages"]["he"] = [
            {
                "paragraph": 1,
                "fragments": [{"text": "ראשון.", "scan": "s2", "printed_page": "1"}],
            }
        ]
        for occurrence, text, scan, page in zip(
            unit["printed_occurrences"]["he"],
            ["ראשון.", "שני."],
            ["s2", "s4"],
            ["1", "2"],
        ):
            occurrence.update(text=text, scan=scan, printed_page=page)
        root, body = witness_header("he", PROJECTS["he"], "דוגמה", unit["urn"])
        division = element(body, "div", corresp=unit["urn"])
        element(element(division, "lg"), "l", "ראשון.")
        printed_occurrences(root, unit, "he")
        options = root.xpath("//tei:lg/tei:l/tei:choice/j:option", namespaces=N)
        self.assertEqual(["".join(n.itertext()) for n in options], ["ראשון.", "שני."])
        self.assertFalse(root.xpath("//tei:body//tei:p", namespaces=N))
        self.assertEqual([n.find(T + "pb").get("n") for n in options], ["1", "2"])
        from opensiddur.importer.util.validation import validate

        valid, errors = validate(etree.tostring(root, encoding="unicode"))
        self.assertTrue(valid, errors)

    def test_service_requires_complete_exclusive_printing_selection(self):
        from copy import deepcopy

        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            service_document,
            validate_documentary_recipe,
        )

        root, unit, flag = self.sole_translation()
        unit["stem"] = "synthetic_printing"
        unit["title"] = {"en": "Synthetic", "he": "דוגמה"}
        printed_occurrences(root, unit, "en")
        other = unit["printed_occurrences"]["he"][1]["condition"]
        valid = {
            "title": {"en": "Example", "he": "דוגמה"},
            "units": [unit],
            "order": [
                {
                    "key": unit["stem"],
                    "declarations": [
                        {
                            "type": "opensiddur:variant",
                            "features": {flag: True, other: False},
                        }
                    ],
                }
            ],
        }
        second = deepcopy(valid["order"][0])
        second["declarations"][0]["features"] = {flag: False, other: True}
        valid["order"].append(second)
        sources = {("en", unit["stem"]): root}
        service = service_document(valid, "en")
        calls = service.xpath(
            "//j:declare/following-sibling::j:transclude[1]", namespaces=N
        )
        self.assertEqual(
            [n.get("target") for n in calls], [unit["urn"] + "@" + PROJECTS["en"]] * 2
        )
        for call in calls:
            self.assertEqual(call.getnext().tag, f"{{{N['j']}}}endDeclare")
        for bad in ("empty", "missing"):
            broken = deepcopy(valid)
            if bad == "empty":
                broken["order"][0]["ranges"] = []
            else:
                broken["order"].pop()
            with self.assertRaises(ValueError):
                service_document(broken, "en")
        validate_documentary_recipe(valid, sources)
        for case in (
            "absent",
            "missing_flag",
            "both_false",
            "both_true",
            "nonboolean",
            "duplicate",
        ):
            recipe = deepcopy(valid)
            item = recipe["order"][0]
            features = item["declarations"][0]["features"]
            if case == "absent":
                item.pop("declarations")
            elif case == "missing_flag":
                features.pop(other)
            elif case == "both_false":
                features[flag] = False
            elif case == "both_true":
                features[other] = True
            elif case == "nonboolean":
                features[other] = "false"
            else:
                item["declarations"].append(
                    {"type": "opensiddur:variant", "features": {flag: False}}
                )
            for validator in (
                lambda recipe=recipe: service_document(recipe, "en"),
                lambda recipe=recipe: validate_documentary_recipe(recipe, sources),
            ):
                with (
                    self.subTest(case=case, validator=validator),
                    self.assertRaises(ValueError),
                ):
                    validator()

    def test_printing_cannot_add_unsupported_quotation_facts(self):
        from copy import deepcopy

        for alternate in (False, True):
            root, unit = self.source()
            occurrence = unit["printed_occurrences"]["en"][int(alternate)]
            if alternate:
                occurrence["fragments"] = [
                    deepcopy(
                        {k: occurrence[k] for k in ("text", "scan", "printed_page")}
                    )
                ]
            occurrence["quotations"] = [
                {
                    "text": "First",
                    "source_reference": "urn:x-opensiddur:text:bible:psalms/1/1",
                    "chapter_corresp": "example/chapter",
                    "source_reference_corresp": "example/verse",
                    "inline_scope": True,
                }
            ]
            before = etree.tostring(root)
            with (
                self.subTest(alternate=alternate),
                self.assertRaisesRegex(
                    ValueError, "differs from its source quotations"
                ),
            ):
                printed_occurrences(root, unit, "en")
            self.assertEqual(etree.tostring(root), before)

    def test_ordinary_service_cannot_silently_emit_empty_explicit_range(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            service_document,
            validate_documentary_recipe,
        )

        root, unit = self.source()
        unit.pop("printed_occurrences")
        unit["stem"] = "ordinary"
        recipe = {
            "title": {"en": "Example", "he": "דוגמה"},
            "units": [unit],
            "order": [{"key": "ordinary", "ranges": []}],
        }
        for check in (
            lambda: service_document(recipe, "en"),
            lambda: validate_documentary_recipe(recipe, {("en", "ordinary"): root}),
        ):
            with self.assertRaisesRegex(
                ValueError, "explicit service range list must contain a range"
            ):
                check()
