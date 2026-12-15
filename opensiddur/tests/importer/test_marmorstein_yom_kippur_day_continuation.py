"""Review guards and range semantics for responsive daytime source witnesses."""

import hashlib
import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import MagicMock, patch

from lxml import etree

from opensiddur.exporter.external_compiler import ExternalCompilerProcessor
from opensiddur.exporter.linear import LinearData
from opensiddur.exporter.refdb import find_end_of_mapping
from opensiddur.importer.marmorstein_yom_kippur_day import BOOK, PROJECTS, ROOT_URN
from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
    BATCH,
    main,
    source_witness,
)

T = "{http://www.tei-c.org/ns/1.0}"
N = {"tei": T[1:-1]}


class TestContinuationApproval(unittest.TestCase):
    def test_matching_digest_cannot_authorize_changed_words_or_directions(self):
        resolved = {
            "title": {"he": "Reviewed"},
            "units": [],
            "order": [],
            "corrections": [],
        }
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            batch = root / BOOK / BATCH
            batch.mkdir(parents=True)
            raw = json.dumps(resolved).encode()
            digest = hashlib.sha256(raw).hexdigest()
            (batch / "resolved.json").write_bytes(raw)
            (batch / "source_approval.json").write_text(
                json.dumps(
                    {
                        "status": "approved_source_only",
                        "working_readings_sha256": digest,
                    }
                ),
                encoding="utf-8",
            )
            for changed in resolved:
                with self.subTest(changed=changed):
                    recipe = {
                        **resolved,
                        "resolved_sha256": digest,
                        changed: [{"text": "unreviewed"}],
                    }
                    (batch / "encoding_recipe.json").write_text(
                        json.dumps(recipe), encoding="utf-8"
                    )
                    output = root / "project"
                    with self.assertRaisesRegex(
                        ValueError, "differs from the adjudicated source"
                    ):
                        main(
                            [
                                "--source-root",
                                str(root),
                                "--project-directory",
                                str(output),
                            ]
                        )
                    self.assertFalse(output.exists())


class TestResponsiveSourceRanges(unittest.TestCase):
    def test_recurring_response_and_reader_have_independent_complete_ranges(self):
        urn = "urn:x-opensiddur:text:poem:synthetic_response"
        unit = {
            "stem": "synthetic_response",
            "urn": urn,
            "responsive": True,
            "response_source": "urn:x-opensiddur:text:prayer:synthetic_refrain",
            "title": {"he": "Example"},
            "languages": {
                "he": [
                    {
                        "corresp": urn + "/" + str(i),
                        "response_corresp": ROOT_URN
                        + "/shacharit/responsive_occurrences/synthetic_response/response_"
                        + str(i),
                        "responsive_parts": {"reader": word, "congregation": "תגובה."},
                        "fragments": [
                            {
                                "scan": "s" + str(20 + i),
                                "printed_page": "1",
                                "text": word + " תגובה.",
                            }
                        ],
                    }
                    for i, word in enumerate(("ראשון.", "שני."), 1)
                ]
            },
        }
        source = source_witness(unit, "he")
        contexts = [
            ROOT_URN
            + "/shacharit/responsive_occurrences/synthetic_response/response_"
            + str(i)
            for i in (1, 2)
        ]
        mappings = [
            (urn + "/1", "ראשון."),
            (contexts[0], "תגובה."),
            (urn + "/2", "שני."),
            (contexts[1], "תגובה."),
        ]
        self.assertFalse(source.xpath("//tei:text//tei:note", namespaces=N))
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            directory = base / PROJECTS["he"]
            directory.mkdir()
            (directory / "poem.xml").write_bytes(
                etree.tostring(source, encoding="UTF-8")
            )
            for identity, expected in mappings:
                with self.subTest(identity=identity):
                    (marker,) = source.xpath(
                        "//tei:milestone[@corresp=$identity]",
                        identity=identity,
                        namespaces=N,
                    )
                    end, include_tail = find_end_of_mapping(marker)
                    state = LinearData()
                    state.xml_cache.base_path = base
                    processor = ExternalCompilerProcessor(
                        PROJECTS["he"],
                        "poem.xml",
                        source.getroottree().getpath(marker),
                        end,
                        include_tail_after_end=include_tail,
                        linear_data=state,
                        reference_database=MagicMock(),
                    )
                    result = processor.process()
                    actual = " ".join(
                        "".join(node.itertext()).strip() for node in result
                    ).strip()
                    self.assertEqual(expected, actual)
        self.assertEqual(2, len(set(source.xpath("//tei:pb/@facs", namespaces=N))))
        self.assertEqual(2, len(set(contexts)))


class TestContinuationService(unittest.TestCase):
    def recipe(self):
        urn = "urn:x-opensiddur:text:poem:example"
        return {
            "title": {"he": "Example", "en": "Example"},
            "units": [
                {"stem": "example", "urn": urn, "languages": {"he": [], "en": []}}
            ],
            "order": [
                {
                    "key": "example",
                    "conditions": [
                        {
                            "type": "opensiddur:holiday-aggregate",
                            "features": {"shabbat": True},
                        }
                    ],
                    "marked": True,
                    "poetry_wrapper": ["he"],
                    "continuous_prose": ["en"],
                    "instructions": [
                        {
                            "witnesses": ["he"],
                            "language": "he",
                            "text": "הוראה",
                            "before_target": urn + "/intro",
                        }
                    ],
                    "ranges": [
                        {"target": urn + "/intro", "witnesses": ["he", "en"]},
                        {"target": urn + "/mercy", "witnesses": ["he"]},
                        {
                            "target": urn + "/light",
                            "witnesses": ["he", "en"],
                            "parts": [
                                {
                                    "target": urn + "/call",
                                    "role": "urn:x-opensiddur:instruction:role/reader",
                                },
                                {
                                    "target": urn + "/response",
                                    "role": "urn:x-opensiddur:instruction:role/congregation",
                                },
                            ],
                            "instructions_after": [
                                {"witnesses": ["he"], "language": "he", "text": "סיום"}
                            ],
                        },
                    ],
                    "instructions_after": [
                        {"witnesses": ["en"], "language": "en", "text": "After"}
                    ],
                }
            ],
        }

    def test_paired_heading_range_ends_before_either_opening_preface(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            service_document,
        )
        from opensiddur.importer.util.validation import validate

        recipe = self.recipe()
        group = ROOT_URN + "/synthetic_section"
        identity = group + "/heading"
        item = recipe["order"][0]
        item.update(
            group=group,
            heading={"he": "כותרת", "en": "Heading"},
            heading_alignment_corresp=identity,
            condition_labels=[
                {
                    "text": "Opening preface",
                    "language": "en",
                    "witnesses": ["he"],
                    "type": "instruction",
                }
            ],
        )
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            for lang in ("he", "en"):
                with self.subTest(lang=lang):
                    source = service_document(recipe, lang)
                    self.assertEqual(
                        validate(etree.tostring(source, encoding="unicode")), (True, [])
                    )
                    (container,) = source.xpath(
                        "//tei:div[@corresp=$group]", group=group, namespaces=N
                    )
                    # No heading-only division; words stay in this same group.
                    self.assertEqual(
                        [node.tag for node in list(container)[:3]],
                        [T + "milestone", T + "head", T + "milestone"],
                    )
                    self.assertTrue(container.xpath(".//*[local-name()='transclude']"))
                    marker = container[0]
                    self.assertEqual(marker.get("unit"), "heading")
                    self.assertEqual(container[2].get("unit"), "heading")
                    self.assertIsNone(container[2].get("corresp"))
                    directory = base / PROJECTS[lang]
                    directory.mkdir()
                    (directory / "service.xml").write_bytes(
                        etree.tostring(source, encoding="UTF-8")
                    )
                    end, include_tail = find_end_of_mapping(marker)
                    state = LinearData()
                    state.xml_cache.base_path = base
                    processor = ExternalCompilerProcessor(
                        PROJECTS[lang],
                        "service.xml",
                        source.getroottree().getpath(marker),
                        end,
                        include_tail_after_end=include_tail,
                        linear_data=state,
                        reference_database=MagicMock(),
                    )
                    nodes = processor.process()
                    actual = "".join(
                        "".join(node.itertext()) + (node.tail or "") for node in nodes
                    ).strip()
                    self.assertEqual(actual, item["heading"][lang])
                    self.assertNotIn("Opening preface", actual)
                    self.assertTrue(any(node.tag == T + "head" for node in nodes))

    def test_actual_parallel_compile_pairs_both_heads_before_opening_rubric(self):
        from opensiddur.exporter.cache import XMLCache
        from opensiddur.exporter.refdb import ReferenceDatabase
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            service_document,
        )
        from opensiddur.importer.marmorstein_yom_kippur_day.morning import (
            witness_header,
        )

        group = ROOT_URN + "/synthetic_heading_section"
        prayer = "urn:x-opensiddur:text:prayer:synthetic_heading_words"
        recipe = {
            "title": {"he": "כותרת", "en": "Heading"},
            "units": [
                {"stem": "example", "urn": prayer, "languages": {"he": [], "en": []}}
            ],
            "order": [
                {
                    "key": "example",
                    "group": group,
                    "heading": {"he": "כותרת", "en": "Heading"},
                    "heading_alignment_corresp": group + "/heading",
                    "instructions": [
                        {
                            "text": "Opening preface",
                            "language": "en",
                            "witnesses": ["he"],
                            "type": "instruction",
                        }
                    ],
                    "ranges": [{"target": prayer, "witnesses": ["he", "en"]}],
                }
            ],
        }
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            with ReferenceDatabase(base / "private.sqlite") as db:
                for lang, project in PROJECTS.items():
                    directory = base / project
                    directory.mkdir()
                    service = service_document(recipe, lang)
                    (directory / "service.xml").write_bytes(etree.tostring(service))
                    source, body = witness_header(lang, project, "Words", prayer)
                    div = etree.SubElement(body, T + "div", corresp=prayer)
                    etree.SubElement(div, T + "p").text = (
                        "מלים" if lang == "he" else "Prayer words"
                    )
                    (directory / "words.xml").write_bytes(etree.tostring(source))
                    for name in ("service.xml", "words.xml"):
                        db.index_file(directory / name, project, name)
                state = LinearData(
                    xml_cache=XMLCache(base),
                    project_priority=[PROJECTS["he"], PROJECTS["en"]],
                )
                state.parallel_projects = [PROJECTS["en"]]
                nodes = ExternalCompilerProcessor(
                    PROJECTS["he"],
                    "service.xml",
                    linear_data=state,
                    reference_database=db,
                ).process()
                output = etree.Element("output")
                output.extend(nodes)
                processing = "{http://jewishliturgy.org/ns/processing}"
                rows = list(output.iter(processing + "parallel"))
                heading_rows = [row for row in rows if row.findall(".//" + T + "head")]
                self.assertTrue(heading_rows)
                self.assertEqual(
                    [
                        "".join(h.itertext())
                        for row in heading_rows
                        for h in row.iter(T + "head")
                    ],
                    ["כותרת", "Heading"],
                )
                for row in heading_rows:
                    self.assertNotIn("Opening preface", "".join(row.itertext()))
                body_rows = [
                    row for row in rows if "Opening preface" in "".join(row.itertext())
                ]
                self.assertTrue(body_rows)
                self.assertGreater(
                    rows.index(body_rows[0]), rows.index(heading_rows[-1])
                )
                self.assertIn("מלים", "".join(output.itertext()))
                self.assertIn("Prayer words", "".join(output.itertext()))

    def test_role_ranges_get_a_legal_paragraph_without_prose_configuration(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            service_document,
        )
        from opensiddur.importer.util.validation import validate

        recipe = self.recipe()
        recipe["order"][0].pop("continuous_prose")
        recipe["order"][0].pop("poetry_wrapper")
        root = service_document(recipe, "en")
        self.assertTrue(root.xpath("//tei:p/tei:seg[@ana]", namespaces=N))
        self.assertEqual(validate(etree.tostring(root, encoding="unicode")), (True, []))

    def test_next_installment_keeps_its_identity_and_follows_prior_sequence(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            SERVICE_URN,
            append_sequence,
            service_document,
        )
        from opensiddur.importer.marmorstein_yom_kippur_day.repetition import (
            SERVICE_URN as REPETITION,
        )

        root = etree.Element(T + "TEI")
        morning = etree.SubElement(root, T + "div")
        morning.set("{http://www.w3.org/XML/1998/namespace}id", "morning_blessings")
        for lang in ("he", "en"):
            with self.subTest(lang=lang):
                first = append_sequence(root, lang)
                complete = append_sequence(first, lang, service_urn=REPETITION)
                self.assertEqual(
                    [
                        SERVICE_URN + "@" + PROJECTS[lang],
                        REPETITION + "@" + PROJECTS[lang],
                    ],
                    complete.xpath('//*[local-name()="transclude"]/@target'),
                )
                with self.assertRaisesRegex(ValueError, "already appended"):
                    append_sequence(complete, lang, service_urn=REPETITION)
                source = service_document(self.recipe(), lang, service_urn=REPETITION)
                self.assertEqual(
                    [REPETITION],
                    source.xpath("//tei:body/tei:div/@corresp", namespaces=N),
                )
                self.assertNotIn(
                    SERVICE_URN, etree.tostring(source, encoding="unicode")
                )

    def test_section_scopes_have_distinct_ids_and_close_their_own_openers(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            service_document,
        )
        from opensiddur.importer.marmorstein_yom_kippur_day.repetition import (
            SERVICE_URN as REPETITION,
        )

        ns = {**N, "j": "http://jewishliturgy.org/ns/jlptei/2"}
        first = service_document(self.recipe(), "he")
        second = service_document(self.recipe(), "he", service_urn=REPETITION)
        first_ids = first.xpath("//j:conditional/@xml:id", namespaces=ns)
        second_ids = second.xpath("//j:conditional/@xml:id", namespaces=ns)
        self.assertTrue(first_ids)
        self.assertTrue(second_ids)
        self.assertFalse(set(first_ids) & set(second_ids))
        self.assertEqual(
            ["#" + identity for identity in second_ids],
            second.xpath("//j:endConditional/@target", namespaces=ns),
        )

    def test_partial_translation_and_role_ranges_keep_scoped_directions(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            service_document,
        )
        from opensiddur.importer.util.validation import validate

        ns = {**N, "j": "http://jewishliturgy.org/ns/jlptei/2"}
        for lang in ("he", "en"):
            with self.subTest(lang=lang):
                root = service_document(self.recipe(), lang)
                targets = root.xpath("//j:transclude/@target", namespaces=ns)
                self.assertEqual(4 if lang == "he" else 3, len(targets))
                self.assertEqual(
                    lang == "he", any("/mercy@" in target for target in targets)
                )
                (opener,) = root.xpath('//j:conditional[@type="marked"]', namespaces=ns)
                (closer,) = root.xpath("//j:endConditional", namespaces=ns)
                self.assertEqual(
                    "#" + opener.get("{http://www.w3.org/XML/1998/namespace}id"),
                    closer.get("target"),
                )
                self.assertEqual(
                    2, len(root.xpath("//tei:seg[@ana]/j:transclude", namespaces=ns))
                )
                notes = root.xpath("//tei:text//tei:note/text()", namespaces=ns)
                self.assertEqual(
                    ["הוראה", "סיום"] if lang == "he" else ["After"], notes
                )
                ok, errors = validate(etree.tostring(root, encoding="unicode"))
                self.assertTrue(ok, errors)

    def test_an_untranslated_item_does_not_create_empty_line_or_paragraph(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            service_document,
        )

        recipe = self.recipe()
        recipe["units"][0]["languages"].pop("en")
        for span in recipe["order"][0]["ranges"]:
            span["witnesses"] = ["he"]
        root = service_document(recipe, "en")
        self.assertFalse(
            root.xpath("//tei:text//tei:p|//tei:text//tei:lg", namespaces=N)
        )
        self.assertEqual(
            ["After"], root.xpath("//tei:text//tei:note/text()", namespaces=N)
        )

    def test_unsafe_layout_and_missing_direction_destinations_fail_loudly(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            service_document,
        )

        for extra in ({"prose_range": True}, {"poetry_wrapper": ["en"]}):
            with self.subTest(extra=extra):
                recipe = self.recipe()
                recipe["order"][0].update(extra)
                with self.assertRaisesRegex(ValueError, "Conflicting"):
                    service_document(recipe, "en")
        recipe = self.recipe()
        recipe["order"][0]["instructions"][0]["before_target"] = (
            "urn:x-opensiddur:text:poem:example/absent"
        )
        with self.assertRaisesRegex(ValueError, "before_target"):
            service_document(recipe, "he")

    def test_groups_cannot_reorder_the_approved_sequence_or_drop_headings(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            service_document,
        )

        recipe = self.recipe()
        recipe["order"] = [
            {"key": "example", "group": name} for name in ("a", "b", "a")
        ]
        with self.assertRaisesRegex(ValueError, "contiguous"):
            service_document(recipe, "he")
        recipe["order"] = [
            {"key": "example", "group": "a"},
            {"key": "example", "group": "a", "heading": {"he": "Late"}},
        ]
        with self.assertRaisesRegex(ValueError, "first item"):
            service_document(recipe, "he")


class TestResponsiveTranslationGaps(unittest.TestCase):
    def test_missing_middle_english_stanza_does_not_shift_response_identities(self):
        urn = "urn:x-opensiddur:text:poem:example"
        unit = {
            "stem": "example",
            "urn": urn,
            "title": {"he": "Example", "en": "Example"},
            "responsive": True,
            "response_source": "urn:x-opensiddur:text:prayer:example_response",
            "languages": {},
        }
        for lang, numbers in (("he", (1, 2, 3)), ("en", (1, 3))):
            unit["languages"][lang] = [
                {
                    "corresp": urn + "/" + str(i),
                    "response_corresp": ROOT_URN + "/response_" + str(i),
                    "responsive_parts": {
                        "reader": "call" + str(i),
                        "congregation": "response",
                    },
                    "fragments": [
                        {"scan": "s1", "text": "call" + str(i) + " response"}
                    ],
                }
                for i in numbers
            ]
        for lang, expected in (("he", [1, 2, 3]), ("en", [1, 3])):
            root = source_witness(unit, lang)
            responses = root.xpath(
                "//tei:milestone[starts-with(@corresp,$prefix)]/@corresp",
                prefix=ROOT_URN + "/response_",
                namespaces=N,
            )
            self.assertEqual(
                [ROOT_URN + "/response_" + str(i) for i in expected], responses
            )
        unit["languages"]["en"][0]["fragments"][0]["text"] = "different approved words"
        with self.assertRaisesRegex(ValueError, "reproduce the source"):
            source_witness(unit, "en")

    def test_printed_abbreviation_and_variant_note_keep_distinct_reading_layers(self):
        from opensiddur.importer.util.validation import validate

        urn = "urn:x-opensiddur:text:poem:example"
        unit = {
            "stem": "example",
            "urn": urn,
            "title": {"he": "Example"},
            "responsive": True,
            "response_source": "urn:x-opensiddur:text:prayer:example_response",
            "citations": {"he": [{"target": urn + "/1", "text": "(נ״א אחר)"}]},
            "languages": {
                "he": [
                    {
                        "corresp": urn + "/1",
                        "response_corresp": ROOT_URN + "/response_1",
                        "responsive_parts": {"reader": "דבור", "congregation": "ר״ש"},
                        "abbreviation": {"printed": "ר״ש", "expansion": "תגובה שלמה"},
                        "fragments": [{"scan": "s1", "text": "דבור ר״ש"}],
                    }
                ]
            },
        }
        root = source_witness(unit, "he")
        self.assertEqual(["ר״ש"], root.xpath("//tei:abbr/text()", namespaces=N))
        self.assertEqual(["תגובה שלמה"], root.xpath("//tei:expan/text()", namespaces=N))
        self.assertFalse(root.xpath("//tei:text//tei:note", namespaces=N))
        self.assertEqual(
            ["נ״א אחר"], root.xpath("//tei:standOff//tei:seg/text()", namespaces=N)
        )
        ok, errors = validate(etree.tostring(root, encoding="unicode"))
        self.assertTrue(ok, errors)


class TestContinuationAppendAndApproval(unittest.TestCase):
    def test_append_requires_exactly_one_shacharit_and_cannot_repeat(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            append_sequence,
        )

        for count in (0, 2):
            root = etree.Element(T + "TEI")
            for _i in range(count):
                etree.SubElement(root, T + "div").set(
                    "{http://www.w3.org/XML/1998/namespace}id", "morning_blessings"
                )
            with self.assertRaisesRegex(ValueError, "unique"):
                append_sequence(root, "he")
        root = etree.Element(T + "TEI")
        etree.SubElement(root, T + "div").set(
            "{http://www.w3.org/XML/1998/namespace}id", "morning_blessings"
        )
        once = append_sequence(root, "he")
        with self.assertRaisesRegex(ValueError, "already appended"):
            append_sequence(once, "he")
        self.assertEqual(0, len(root.xpath('//*[local-name()="transclude"]')))

    def test_each_stale_or_unapproved_source_case_leaves_output_untouched(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            batch = root / BOOK / BATCH
            batch.mkdir(parents=True)
            raw = b'{"units":[],"order":[],"corrections":[]}'
            digest = hashlib.sha256(raw).hexdigest()
            (batch / "resolved.json").write_bytes(raw)
            for recipe_hash, approval_hash, status in (
                ("bad", digest, "approved_source_only"),
                (digest, "bad", "approved_source_only"),
                (digest, digest, "pending"),
            ):
                with self.subTest(
                    recipe_hash=recipe_hash, approval_hash=approval_hash, status=status
                ):
                    (batch / "encoding_recipe.json").write_text(
                        json.dumps({"resolved_sha256": recipe_hash}), encoding="utf-8"
                    )
                    (batch / "source_approval.json").write_text(
                        json.dumps(
                            {"status": status, "working_readings_sha256": approval_hash}
                        ),
                        encoding="utf-8",
                    )
                    with self.assertRaisesRegex(
                        ValueError, "approval is missing or stale"
                    ):
                        main(
                            [
                                "--source-root",
                                str(root),
                                "--project-directory",
                                str(root / "output"),
                            ]
                        )
                    self.assertFalse((root / "output").exists())


class TestDocumentaryRecipeValidation(unittest.TestCase):
    def fixture(self):
        urn = "urn:x-opensiddur:text:poem:synthetic_pair"
        unit = {
            "stem": "synthetic_pair",
            "urn": urn,
            "title": {"he": "Example", "en": "Example"},
            "responsive": True,
            "response_source": "urn:x-opensiddur:text:prayer:synthetic_response",
            "languages": {},
        }
        for lang in ("he", "en"):
            unit["languages"][lang] = [
                {
                    "corresp": urn + "/1",
                    "response_corresp": urn + "/response_1",
                    "responsive_parts": {"reader": "Call", "congregation": "Response"},
                    "fragments": [{"scan": "s1", "text": "Call Response"}],
                }
            ]
        recipe = {
            "units": [unit],
            "order": [
                {
                    "key": unit["stem"],
                    "ranges": [
                        {
                            "target": urn + "/1",
                            "witnesses": ["he", "en"],
                            "parts": [
                                {"target": urn + "/1"},
                                {"target": urn + "/response_1"},
                            ],
                        }
                    ],
                }
            ],
        }
        return recipe

    def sources(self, recipe):
        return {
            (lang, unit["stem"]): source_witness(unit, lang)
            for unit in recipe["units"]
            for lang in unit["languages"]
        }

    def validate(self, recipe):
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            validate_documentary_recipe,
        )

        validate_documentary_recipe(recipe, self.sources(recipe))

    def test_partial_reader_translation_preserves_response_and_language_gaps(self):
        recipe = self.fixture()
        segment = recipe["units"][0]["languages"]["en"][0]
        segment["responsive_parts"]["reader"] = None
        segment["fragments"][0]["text"] = "Response"
        recipe["order"][0]["ranges"][0]["parts"][0]["witnesses"] = ["he"]
        self.validate(recipe)
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            service_document,
        )

        recipe["title"] = {"he": "Example", "en": "Example"}
        root = service_document(recipe, "en")
        targets = root.xpath('//*[local-name()="transclude"]/@target')
        self.assertEqual(1, len(targets))
        self.assertIn("/response_1@", targets[0])

    def test_cross_language_response_reassignment_is_rejected(self):
        recipe = self.fixture()
        recipe["units"][0]["languages"]["en"][0]["response_corresp"] += "_wrong"
        with self.assertRaisesRegex(ValueError, "does not match its Hebrew"):
            self.validate(recipe)

    def test_duplicate_identity_across_files_is_rejected(self):
        from copy import deepcopy

        recipe = self.fixture()
        other = deepcopy(recipe["units"][0])
        other["stem"] += "_other"
        recipe["units"].append(other)
        with self.assertRaisesRegex(ValueError, "Duplicate source identity"):
            self.validate(recipe)

    def test_missing_targets_and_false_translation_omissions_are_rejected(self):
        recipe = self.fixture()
        recipe["order"][0]["ranges"][0]["parts"][0]["target"] += "_absent"
        with self.assertRaisesRegex(ValueError, "absent from its source"):
            self.validate(recipe)
        for level in ("part", "range"):
            with self.subTest(level=level):
                recipe = self.fixture()
                span = recipe["order"][0]["ranges"][0]
                excluded = span["parts"][0] if level == "part" else span
                excluded["witnesses"] = ["he"]
                with self.assertRaisesRegex(ValueError, "silently omits printed"):
                    self.validate(recipe)
                excluded["omission_by_language"] = {
                    "en": "Reviewed documentary omission"
                }
                self.validate(recipe)

    def test_a_range_cannot_claim_an_absent_language(self):
        recipe = self.fixture()
        recipe["units"][0]["languages"].pop("en")
        with self.assertRaisesRegex(ValueError, "claims an absent source witness"):
            self.validate(recipe)

    def test_all_parts_absent_do_not_create_any_layout_wrapper(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            service_document,
        )

        for layout in (
            {"continuous_prose": ["en"]},
            {"poetry_wrapper": ["en"]},
            {"prose_range": True},
        ):
            with self.subTest(layout=layout):
                recipe = self.fixture()
                recipe["title"] = {"he": "Example", "en": "Example"}
                item = recipe["order"][0]
                item.update(layout)
                for part in item["ranges"][0]["parts"]:
                    part["witnesses"] = ["he"]
                    part["omission_by_language"] = {
                        "en": "Reviewed documentary omission"
                    }
                self.validate(recipe)
                root = service_document(recipe, "en")
                self.assertFalse(
                    root.xpath(
                        "//tei:text//tei:p|//tei:text//tei:lg|//tei:text//tei:l",
                        namespaces=N,
                    )
                )
                from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
                    service_has_content,
                )

                self.assertFalse(service_has_content(root))
                self.assertEqual(1, len(root.findall(".//" + T + "div")))
                from opensiddur.importer.util.validation import validate

                ok, errors = validate(etree.tostring(root, encoding="unicode"))
                self.assertTrue(ok, errors)
                item["ranges"][0]["instructions"] = [
                    {"witnesses": ["en"], "language": "en", "text": "Stranded"}
                ]
                with self.assertRaisesRegex(ValueError, "strand a printed direction"):
                    service_document(recipe, "en")

    def test_variant_notes_keep_inner_parentheses_and_require_real_targets(self):
        recipe = self.fixture()
        unit = recipe["units"][0]
        unit["citations"] = {
            "en": [{"target": unit["urn"] + "/1", "text": "(variant (nested))"}]
        }
        self.validate(recipe)
        root = self.sources(recipe)[("en", unit["stem"])]
        self.assertEqual(
            ["variant (nested)"],
            root.xpath("//tei:standOff//tei:seg/text()", namespaces=N),
        )
        unit["citations"]["en"][0]["target"] += "_missing"
        with self.assertRaisesRegex(ValueError, "note targets an absent"):
            self.validate(recipe)

    def test_source_note_project_suffix_is_bound_to_its_witness(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            validate_documentary_recipe,
        )

        for lang in ("he", "en"):
            recipe = self.fixture()
            unit = recipe["units"][0]
            identity = unit["urn"] + "/1"
            unit["citations"] = {lang: [{"target": identity, "text": "Variant"}]}
            sources = self.sources(recipe)
            note = sources[(lang, unit["stem"])].find(T + "standOff/" + T + "note")
            note.set("targetEnd", identity)
            validate_documentary_recipe(recipe, sources)
            note.set("target", identity + "@" + PROJECTS[lang])
            note.set("targetEnd", identity + "@" + PROJECTS[lang])
            validate_documentary_recipe(recipe, sources)
            for attribute in ("target", "targetEnd"):
                for suffix in (
                    PROJECTS["en" if lang == "he" else "he"],
                    "another_project",
                    "",
                ):
                    with self.subTest(lang=lang, attribute=attribute, suffix=suffix):
                        broken = deepcopy(sources)
                        broken_note = broken[(lang, unit["stem"])].find(
                            T + "standOff/" + T + "note"
                        )
                        broken_note.set(attribute, identity + "@" + suffix)
                        with self.assertRaisesRegex(
                            ValueError, "absent source identity"
                        ):
                            validate_documentary_recipe(recipe, broken)
                broken = deepcopy(sources)
                broken_note = broken[(lang, unit["stem"])].find(
                    T + "standOff/" + T + "note"
                )
                broken_note.set(attribute, identity + "_missing@" + PROJECTS[lang])
                with self.assertRaisesRegex(ValueError, "absent source identity"):
                    validate_documentary_recipe(recipe, broken)

    def test_qualified_note_cannot_target_an_identity_in_another_source_file(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            validate_documentary_recipe,
        )

        for lang in ("he", "en"):
            recipe = self.fixture()
            unit = recipe["units"][0]
            other_identity = unit["urn"] + "/other_file"
            unit["citations"] = {
                lang: [
                    {"target": other_identity + "@" + PROJECTS[lang], "text": "Variant"}
                ]
            }
            sources = self.sources(recipe)
            other = etree.fromstring(
                f'<TEI xmlns="{T[1:-1]}"><text><body>'
                f'<div corresp="{other_identity}"><p>Other words</p></div>'
                "</body></text></TEI>"
            )
            sources[(lang, "other_file")] = other
            with self.assertRaisesRegex(ValueError, "absent source identity"):
                validate_documentary_recipe(recipe, sources)

    def test_validation_runs_on_the_final_corrected_source_trees(self):
        from unittest.mock import patch

        recipe = self.fixture()
        recipe["title"] = {"he": "Example", "en": "Example"}
        recipe["corrections"] = []
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            batch = root / BOOK / BATCH
            batch.mkdir(parents=True)
            raw = json.dumps(recipe).encode()
            digest = hashlib.sha256(raw).hexdigest()
            (batch / "resolved.json").write_bytes(raw)
            (batch / "encoding_recipe.json").write_text(
                json.dumps({**recipe, "resolved_sha256": digest}), encoding="utf-8"
            )
            (batch / "source_approval.json").write_text(
                json.dumps(
                    {
                        "status": "approved_source_only",
                        "working_readings_sha256": digest,
                    }
                ),
                encoding="utf-8",
            )

            def alter_identity(documents, corrections):
                # Simulate a future correction helper changing a referenced boundary.
                for document in documents.values():
                    for node in document.xpath(
                        "//tei:milestone[@corresp]", namespaces=N
                    ):
                        node.attrib.pop("corresp")

            with patch(
                "opensiddur.importer.marmorstein_yom_kippur_day.continuation.apply_corrections",
                side_effect=alter_identity,
            ):
                with self.assertRaisesRegex(ValueError, "absent from its source"):
                    main(
                        [
                            "--source-root",
                            str(root),
                            "--project-directory",
                            str(root / "output"),
                        ]
                    )
            self.assertFalse((root / "output").exists())

    def test_responsive_service_cannot_drop_or_swap_printed_parts(self):
        for change in ("drop", "swap"):
            with self.subTest(change=change):
                recipe = self.fixture()
                parts = recipe["order"][0]["ranges"][0]["parts"]
                if change == "drop":
                    parts.pop()
                else:
                    parts.reverse()
                with self.assertRaisesRegex(ValueError, "omit or reorder"):
                    self.validate(recipe)

    def test_omitted_reader_part_cannot_discard_its_printed_instruction(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            service_document,
        )

        recipe = self.fixture()
        recipe["title"] = {"he": "Example", "en": "Example"}
        part = recipe["order"][0]["ranges"][0]["parts"][0]
        part["witnesses"] = ["he"]
        part["omission_by_language"] = {"en": "Reviewed documentary omission"}
        part["instructions"] = [
            {"witnesses": ["en"], "language": "en", "text": "Reader:"}
        ]
        with self.assertRaisesRegex(ValueError, "strand a printed direction"):
            service_document(recipe, "en")
        unit = recipe["units"][0]
        unit["citations"] = {
            "en": [{"target": unit["urn"] + "/1", "text": "(first) (second)"}]
        }
        root = source_witness(unit, "en")
        self.assertEqual(
            ["(first) (second)"],
            root.xpath("//tei:standOff//tei:seg/text()", namespaces=N),
        )

    def test_excluded_ranges_cannot_discard_any_of_their_directions(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            service_document,
        )

        for absent in (False, True):
            for location in ("instructions", "instructions_after", "part"):
                with self.subTest(absent=absent, location=location):
                    recipe = self.fixture()
                    recipe["title"] = {"he": "Example", "en": "Example"}
                    if absent:
                        recipe["units"][0]["languages"].pop("en")
                    span = recipe["order"][0]["ranges"][0]
                    span["witnesses"] = ["he"]
                    note = {"witnesses": ["en"], "language": "en", "text": "Direction"}
                    if location == "part":
                        span["parts"][0]["instructions"] = [note]
                    else:
                        span[location] = [note]
                    with self.assertRaisesRegex(
                        ValueError, "strand a printed direction"
                    ):
                        service_document(recipe, "en")

    def test_condition_labels_live_inside_their_governing_marker(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            service_document,
        )
        from opensiddur.importer.util.validation import validate

        recipe = self.fixture()
        recipe["title"] = {"he": "Example", "en": "Example"}
        item = recipe["order"][0]
        item["conditions"] = [
            {"type": "opensiddur:holiday-aggregate", "features": {"shabbat": True}}
        ]
        item["condition_labels"] = [
            {"witnesses": ["en"], "language": "en", "text": "On Shabbat"}
        ]
        root = service_document(recipe, "en")
        labels = root.xpath(
            "//j:conditional/tei:note/text()",
            namespaces={**N, "j": "http://jewishliturgy.org/ns/jlptei/2"},
        )
        self.assertEqual(["On Shabbat"], labels)
        self.assertFalse(
            root.xpath(
                "//tei:note[not(parent::j:conditional)]",
                namespaces={**N, "j": "http://jewishliturgy.org/ns/jlptei/2"},
            )
        )
        ok, errors = validate(etree.tostring(root, encoding="unicode"))
        self.assertTrue(ok, errors)
        item.pop("conditions")
        with self.assertRaisesRegex(ValueError, "requires its governing condition"):
            service_document(recipe, "en")

    def test_multiple_condition_labels_keep_metadata_children_and_order(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            service_document,
        )
        from opensiddur.importer.util.validation import validate

        recipe = self.fixture()
        recipe["title"] = {"he": "Example", "en": "Example"}
        item = recipe["order"][0]
        item["conditions"] = [
            {"type": "opensiddur:holiday-aggregate", "features": {"shabbat": True}}
        ]
        item["condition_labels"] = [
            {
                "witnesses": ["en"],
                "language": "he",
                "text": "ק׳ אומר",
                "abbreviations": [{"abbr": "ק׳", "expan": "קהל"}],
                "facs": "https://example.org/page/1",
                "resp": "urn:x-opensiddur:contributor:opensiddur.org/codex",
                "corresp": "urn:x-opensiddur:instruction:role/congregation",
            },
            {
                "witnesses": ["en"],
                "language": "en",
                "text": "Continue here",
                "reference": "urn:x-opensiddur:text:poem:synthetic_pair/1",
            },
        ]
        root = service_document(recipe, "en")
        notes = root.xpath(
            "//j:conditional/tei:note",
            namespaces={**N, "j": "http://jewishliturgy.org/ns/jlptei/2"},
        )
        self.assertEqual(1, len(notes))
        paragraphs = notes[0].findall(T + "p")
        self.assertEqual(
            ["he", "en"],
            [n.get("{http://www.w3.org/XML/1998/namespace}lang") for n in paragraphs],
        )
        self.assertEqual("https://example.org/page/1", paragraphs[0].get("facs"))
        self.assertEqual(item["condition_labels"][0]["resp"], paragraphs[0].get("resp"))
        self.assertEqual(
            item["condition_labels"][0]["corresp"], paragraphs[0].get("corresp")
        )
        self.assertEqual(
            ["ק׳"], paragraphs[0].xpath(".//tei:abbr/text()", namespaces=N)
        )
        self.assertTrue("".join(paragraphs[0].itertext()).endswith(" אומר"))
        self.assertEqual("Continue here", "".join(paragraphs[1].itertext()))
        self.assertTrue(
            paragraphs[1].find(T + "ref").get("target").endswith("@" + PROJECTS["en"])
        )
        ok, errors = validate(etree.tostring(root, encoding="unicode"))
        self.assertTrue(ok, errors)
        item["condition_labels"][0]["type"] = "description"
        with self.assertRaisesRegex(ValueError, "not descriptions"):
            service_document(recipe, "en")


class TestConditionalPageResumption(unittest.TestCase):
    def test_page_transition_is_inside_optional_words_and_repeated_after_scope(self):
        from opensiddur.importer.util.validation import validate

        unit = {
            "stem": "synthetic_pages",
            "urn": "urn:x-opensiddur:text:prayer:synthetic_pages",
            "title": {"he": "Example"},
            "languages": {
                "he": [
                    {
                        "paragraph": 1,
                        "marked": True,
                        "conditions": [
                            {
                                "type": "opensiddur:holiday-aggregate",
                                "features": {"shabbat": True},
                            }
                        ],
                        "fragments": [
                            {
                                "scan": "s1",
                                "printed_page": "1",
                                "page_start": True,
                                "text": "(ראשון",
                            },
                            {
                                "scan": "s2",
                                "printed_page": "2",
                                "page_start": True,
                                "text": "שני)",
                            },
                        ],
                    },
                    {
                        "paragraph": 1,
                        "fragments": [
                            {
                                "scan": "s2",
                                "printed_page": "2",
                                "page_start": False,
                                "text": "המשך",
                            }
                        ],
                    },
                ]
            },
            "page_resumptions": {
                "he": [{"conditional_id": "synthetic_pages_segment_0", "scan": "s2"}]
            },
        }
        root = source_witness(unit, "he")
        nodes = list(root.iter())
        pages = root.xpath('//tei:pb[@n="2"]', namespaces=N)
        self.assertEqual(2, len(pages))
        closer = next(n for n in nodes if n.tag.endswith("}endConditional"))
        self.assertLess(nodes.index(pages[0]), nodes.index(closer))
        self.assertIs(pages[1], closer.getnext())
        self.assertEqual(pages[0].get("facs"), pages[1].get("facs"))
        self.assertTrue((pages[0].tail or "").startswith("שני"))
        self.assertIn("המשך", pages[1].tail or "")
        ok, errors = validate(etree.tostring(root, encoding="unicode"))
        self.assertTrue(ok, errors)
        unit["page_resumptions"]["he"][0]["scan"] = "s3"
        with self.assertRaisesRegex(ValueError, "actual page marker"):
            source_witness(unit, "he")
        unit["page_resumptions"]["he"][0]["conditional_id"] = "absent"
        with self.assertRaisesRegex(ValueError, "one matching conditional"):
            source_witness(unit, "he")

    def test_resumption_uses_only_the_final_page_and_preserves_unique_anchors(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            resume_source_pages,
        )

        j = "{http://jewishliturgy.org/ns/jlptei/2}"
        root = etree.Element(T + "p")
        etree.SubElement(root, j + "conditional").set(
            "{http://www.w3.org/XML/1998/namespace}id", "scope"
        )
        pages = []
        for scan in (2, 3):
            node = etree.SubElement(
                root,
                T + "pb",
                facs="https://archive.org/download/mahzor-lyom-kipur-jenny-marmorstein-1965/page/n"
                + str(scan - 1)
                + ".jpg",
            )
            node.set("{http://www.w3.org/XML/1998/namespace}id", "page_" + str(scan))
            node.tail = "page words"
            pages.append(node)
        closer = etree.SubElement(root, j + "endConditional", target="#scope")
        closer.tail = "following words"
        with self.assertRaisesRegex(ValueError, "last page inside"):
            resume_source_pages(root, [{"conditional_id": "scope", "scan": "s2"}])
        with self.assertRaisesRegex(ValueError, "Duplicate conditional"):
            resume_source_pages(
                root,
                [
                    {"conditional_id": "scope", "scan": "s2"},
                    {"conditional_id": "scope", "scan": "s3"},
                ],
            )
        resume_source_pages(root, [{"conditional_id": "scope", "scan": "s3"}])
        duplicate = closer.getnext()
        self.assertEqual(pages[-1].get("facs"), duplicate.get("facs"))
        self.assertEqual(
            "page_3", pages[-1].get("{http://www.w3.org/XML/1998/namespace}id")
        )
        self.assertIsNone(duplicate.get("{http://www.w3.org/XML/1998/namespace}id"))
        self.assertEqual("following words", duplicate.tail)
        self.assertIsNone(closer.tail)

    def test_unsupported_or_absent_language_events_cannot_be_ignored(self):
        unit = {
            "languages": {"he": []},
            "responsive": True,
            "page_resumptions": {"he": []},
        }
        with self.assertRaisesRegex(ValueError, "Responsive sources"):
            source_witness(unit, "he")
        unit["responsive"] = False
        unit["page_resumptions"] = {"en": []}
        with self.assertRaisesRegex(ValueError, "absent source language"):
            source_witness(unit, "he")


class TestPresentationEncoding(unittest.TestCase):
    def test_labelled_condition_covers_its_whole_adjacent_run(self):
        from copy import deepcopy

        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            service_document,
        )
        from opensiddur.importer.util.validation import validate

        recipe = TestContinuationService().recipe()
        first = recipe["order"][0]
        first["marked"] = False
        first["condition_labels"] = [
            {"witnesses": ["en"], "language": "en", "text": "On Shabbat"}
        ]
        recipe["order"] = [first, deepcopy(first), deepcopy(first)]
        for item in recipe["order"][1:]:
            item.pop("condition_labels")
        root = service_document(recipe, "en")
        nodes = list(root.iter())
        openers = [n for n in nodes if n.tag.endswith("}conditional")]
        closers = [n for n in nodes if n.tag.endswith("}endConditional")]
        self.assertEqual((1, 1), (len(openers), len(closers)))
        last_call = [n for n in nodes if n.tag.endswith("}transclude")][-1]
        self.assertGreater(nodes.index(closers[0]), nodes.index(last_call))
        ok, errors = validate(etree.tostring(root, encoding="unicode"))
        self.assertTrue(ok, errors)
        recipe["order"][1]["condition_labels"] = [
            {"witnesses": ["en"], "language": "en", "text": "A separate instruction"}
        ]
        root = service_document(recipe, "en")
        self.assertEqual(2, len(root.xpath('//*[local-name()="conditional"]')))
        recipe["order"][2]["marked"] = True
        root = service_document(recipe, "en")
        self.assertEqual(3, len(root.xpath('//*[local-name()="conditional"]')))

    def test_obsolete_line_navigation_becomes_optional_generated_page_reference(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            source_instruction,
        )

        root = etree.Element(T + "div")
        instruction = {
            "witnesses": ["en"],
            "language": "en",
            "text": "Follow the order below the line.",
            "page_navigation": {
                "phrase": "below the line",
                "prefix": "on page ",
                "target": "urn:x-opensiddur:text:prayer:synthetic",
            },
        }
        source_instruction(root, instruction, "en")
        self.assertEqual("Follow the order on page .", "".join(root.itertext()))
        (reference,) = root.xpath(
            '//tei:seg[@type="optional-page-reference"]/tei:ref', namespaces=N
        )
        self.assertEqual("page", reference.get("type"))
        self.assertIsNone(reference.text)
        self.assertTrue(reference.get("target").endswith("@" + PROJECTS["en"]))
        self.assertIn("below the line", instruction["text"])
        self.assertEqual(
            "urn:x-opensiddur:contributor:opensiddur.org/codex",
            reference.getparent().get("resp"),
        )
        instruction["page_navigation"]["phrase"] = "missing"
        with self.assertRaisesRegex(ValueError, "exactly once"):
            source_instruction(root, instruction, "en")

    def test_source_scan_link_is_not_qualified_as_an_internal_publication(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            source_instruction,
        )

        for target in (
            "https://archive.example/item/page/n20.jpg",
            "HTTPS://archive.example/item/page/n20.jpg",
            "urn:x-opensiddur:text:prayer:synthetic",
        ):
            with self.subTest(target=target):
                root = etree.Element(T + "div")
                source_instruction(
                    root,
                    {
                        "witnesses": ["en"],
                        "language": "en",
                        "text": "Read the alternative.",
                        "reference": target,
                        "resp": "urn:x-opensiddur:contributor:opensiddur.org/codex",
                    },
                    "en",
                )
                reference = root.find(T + "note").find(T + "ref")
                expected = (
                    target
                    if target.lower().startswith("https://")
                    else target + "@" + PROJECTS["en"]
                )
                self.assertEqual(expected, reference.get("target"))
                self.assertEqual("Read the alternative.", reference.text)
                self.assertEqual(
                    "urn:x-opensiddur:contributor:opensiddur.org/codex",
                    reference.getparent().get("resp"),
                )

    def test_navigation_suffix_stays_in_optional_clause_with_its_prefix(self):
        from opensiddur.exporter.page_references import resolve_page_references
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            source_instruction,
        )

        target = "urn:x-opensiddur:text:prayer:synthetic"
        instruction = {
            "witnesses": ["en"],
            "language": "en",
            "text": "Continue as on page 12.",
            "page_navigation": {
                "phrase": "as on page 12.",
                "prefix": "as on page ",
                "suffix": ".",
                "target": target,
            },
        }
        for present in (True, False):
            with self.subTest(present=present):
                root = etree.Element(T + "div")
                root.set(
                    "{http://jewishliturgy.org/ns/processing}project", PROJECTS["en"]
                )
                source_instruction(root, instruction, "en")
                clause = root.find(".//" + T + "seg")
                self.assertEqual("as on page .", "".join(clause.itertext()))
                if present:
                    destination = etree.SubElement(root, T + "p", corresp=target)
                    destination.text = "Destination"
                resolve_page_references(root)
                if present:
                    self.assertEqual("as on page .", "".join(clause.itertext()))
                    self.assertTrue(
                        clause.find(T + "ref").get("target").startswith("os-page-")
                    )
                else:
                    self.assertFalse(root.findall(".//" + T + "seg"))
                    self.assertEqual("Continue ", "".join(root.itertext()))

    def test_navigation_preserves_foreign_titles_on_each_side(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            source_instruction,
        )

        instruction = {
            "witnesses": ["en"],
            "language": "en",
            "text": "Read שלום on the old page before אור.",
            "language_spans": [
                {"text": "שלום", "language": "he"},
                {"text": "אור", "language": "he"},
            ],
            "page_navigation": {
                "phrase": "on the old page",
                "prefix": "on page ",
                "target": "urn:x-opensiddur:text:prayer:synthetic",
            },
        }
        root = etree.Element(T + "div")
        source_instruction(root, instruction, "en")
        self.assertEqual("Read שלום on page  before אור.", "".join(root.itertext()))
        self.assertEqual(
            ["שלום", "אור"],
            [x.text for x in root.xpath("//tei:foreign[@xml:lang='he']", namespaces=N)],
        )
        instruction["language_spans"] = [{"text": "שלום on", "language": "he"}]
        with self.assertRaisesRegex(ValueError, "overlaps navigation"):
            source_instruction(etree.Element(T + "div"), instruction, "en")
        instruction["text"] = "שלום on the old page; שלום on the way."
        with self.assertRaisesRegex(ValueError, "overlaps navigation"):
            source_instruction(etree.Element(T + "div"), instruction, "en")

    def test_navigation_clause_language_preserves_its_hebrew_caption(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            source_instruction,
        )

        root = etree.Element(T + "div")
        instruction = {
            "witnesses": ["he"],
            "language": "he",
            "text": "תפלה לשליח צבור זיעהע זייטע 164.",
            "page_navigation": {
                "phrase": "זיעהע זייטע 164",
                "prefix": "זיעהע זייטע ",
                "language": "de-Hebr",
                "target": "urn:x-opensiddur:text:prayer:synthetic",
            },
        }
        source_instruction(root, instruction, "he")
        note = root.find(T + "note")
        clause = note.find(T + "seg")
        self.assertEqual(note.get("{http://www.w3.org/XML/1998/namespace}lang"), "he")
        self.assertEqual(
            clause.get("{http://www.w3.org/XML/1998/namespace}lang"), "de-Hebr"
        )
        self.assertEqual("".join(root.itertext()), "תפלה לשליח צבור זיעהע זייטע .")
        self.assertEqual(clause.find(T + "ref").get("type"), "page")

    def test_responsive_row_boundaries_pair_both_languages_in_actual_compilation(self):
        import json

        from opensiddur.exporter.refdb import ReferenceDatabase
        from opensiddur.exporter.settings import load_settings
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            service_document,
        )
        from opensiddur.importer.util.validation import validate

        recipe = TestDocumentaryRecipeValidation().fixture()
        recipe["title"] = {"he": "Example", "en": "Example"}
        unit = recipe["units"][0]
        for lang in ("he", "en"):
            first = unit["languages"][lang][0]
            from copy import deepcopy

            second = deepcopy(first)
            second["corresp"] = unit["urn"] + "/2"
            second["response_corresp"] = unit["urn"] + "/response_2"
            unit["languages"][lang].append(second)
        item = recipe["order"][0]
        item["poetry_wrapper"] = ["he"]
        item["continuous_prose"] = ["en"]
        item["instructions"] = [
            {"witnesses": ["he"], "language": "he", "text": "כותרת"}
        ]
        item["ranges"] = [
            {
                "target": unit["urn"] + "/" + str(i),
                "witnesses": ["he", "en"],
                "alignment_corresp": ROOT_URN + "/test_rows/" + str(i),
                "parts": [
                    {
                        "target": unit["urn"] + "/" + str(i),
                        "role": "urn:x-opensiddur:instruction:role/reader",
                    },
                    {
                        "target": unit["urn"] + "/response_" + str(i),
                        "role": "urn:x-opensiddur:instruction:role/congregation",
                    },
                ],
            }
            for i in (1, 2)
        ]
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            for lang, name in PROJECTS.items():
                folder = base / name
                folder.mkdir()
                service = service_document(recipe, lang)
                ok, errors = validate(etree.tostring(service, encoding="unicode"))
                self.assertTrue(ok, errors)
                (folder / "index.xml").write_bytes(etree.tostring(service))
                (folder / (unit["stem"] + ".xml")).write_bytes(
                    etree.tostring(source_witness(unit, lang))
                )
            settings = base / "settings.yaml"
            settings.write_text(
                json.dumps(
                    {
                        "parallel": {"projects": [PROJECTS["en"]]},
                        "priority": {"transclusion": [PROJECTS["he"]]},
                    }
                )
            )
            with ReferenceDatabase(base / "refs.sqlite") as db:
                for name in PROJECTS.values():
                    db.sync_project(name, base)
                state = LinearData()
                load_settings(settings, linear_data=state, project_directory=base)
                compiled = ExternalCompilerProcessor(
                    PROJECTS["he"],
                    "index.xml",
                    linear_data=state,
                    reference_database=db,
                ).process()[0]
            for i in (1, 2):
                identity = ROOT_URN + "/test_rows/" + str(i)
                rows = compiled.xpath(
                    '//*[local-name()="parallel" and .//tei:milestone[@corresp=$identity]]',
                    namespaces=N,
                    identity=identity,
                )
                self.assertEqual(1, len(rows))
                self.assertEqual(
                    2,
                    len(
                        rows[0].xpath(
                            './*[local-name()="parallelItem"]//tei:milestone[@corresp=$identity]',
                            namespaces=N,
                            identity=identity,
                        )
                    ),
                )
                for column in rows[0]:
                    text = " ".join("".join(column.itertext()).split())
                    self.assertEqual("Call Response", text)
        item["ranges"][1]["alignment_corresp"] = item["ranges"][0]["alignment_corresp"]
        with self.assertRaisesRegex(ValueError, "unique edition context"):
            service_document(recipe, "he")

    def test_alignment_rows_reject_mixed_or_language_specific_ranges(self):
        from copy import deepcopy

        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            service_document,
        )

        recipe = TestDocumentaryRecipeValidation().fixture()
        recipe["title"] = {"he": "Example", "en": "Example"}
        item = recipe["order"][0]
        span = item["ranges"][0]
        span["alignment_corresp"] = ROOT_URN + "/test_rows/1"
        other = deepcopy(span)
        del other["alignment_corresp"]
        item["ranges"].append(other)
        with self.assertRaisesRegex(ValueError, "all ranges"):
            service_document(recipe, "he")
        item["ranges"].pop()
        span["witnesses"] = ["he"]
        with self.assertRaisesRegex(ValueError, "matching language"):
            service_document(recipe, "he")

    def test_aligned_row_rejects_all_parts_omitted_in_one_language(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            service_document,
        )

        recipe = TestDocumentaryRecipeValidation().fixture()
        recipe["title"] = {"he": "Example", "en": "Example"}
        span = recipe["order"][0]["ranges"][0]
        span["alignment_corresp"] = ROOT_URN + "/test_rows/1"
        for part in span["parts"]:
            part["witnesses"] = ["he"]
            part["omission_by_language"] = {"en": "Reviewed omission"}
        with self.assertRaisesRegex(ValueError, "emit content in every witness"):
            service_document(recipe, "en")

    def test_variant_note_uses_unique_word_anchor_without_changing_text(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            validate_documentary_recipe,
        )
        from opensiddur.importer.util.validation import validate

        unit = {
            "stem": "synthetic_variant",
            "urn": ROOT_URN + "/synthetic_variant",
            "title": {"en": "Example"},
            "languages": {
                "en": [
                    {
                        "paragraph": 1,
                        "fragments": [
                            {
                                "scan": "s1",
                                "printed_page": "1",
                                "text": "Before word. After.",
                            }
                        ],
                    }
                ]
            },
        }
        before = source_witness(unit, "en")
        unit["citations"] = {
            "en": [
                {
                    "scan": "s1",
                    "text": "Variant",
                    "target": unit["urn"],
                    "anchor_after": "word",
                    "note_type": "commentary",
                }
            ]
        }
        root = source_witness(unit, "en")
        body = root.find(T + "text/" + T + "body")
        self.assertEqual(
            "".join(before.find(T + "text/" + T + "body").itertext()),
            "".join(body.itertext()),
        )
        (anchor,) = body.findall(".//" + T + "anchor")
        self.assertTrue(anchor.getparent().text.endswith("word"))
        self.assertEqual(". After. ", anchor.tail)
        note = root.find(T + "standOff/" + T + "note")
        self.assertEqual(
            "#" + anchor.get("{http://www.w3.org/XML/1998/namespace}id"),
            note.get("target"),
        )
        recipe = {"units": [unit], "order": [{"key": unit["stem"]}]}
        validate_documentary_recipe(recipe, {("en", unit["stem"]): root})
        ok, errors = validate(etree.tostring(root, encoding="unicode"))
        self.assertTrue(ok, errors)
        anchor.getparent().remove(anchor)
        with self.assertRaisesRegex(ValueError, "absent source identity"):
            validate_documentary_recipe(recipe, {("en", unit["stem"]): root})
        for text in ("Missing.", "word word", "swords"):
            unit["languages"]["en"][0]["fragments"][0]["text"] = text
            with (
                self.subTest(text=text),
                self.assertRaisesRegex(ValueError, "one exact"),
            ):
                source_witness(unit, "en")

    def test_citation_anchor_ignores_unprinted_expansion_words(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            attach_citation_anchors,
        )

        unit = {"stem": "synthetic", "citations": {"en": [{"anchor_after": "word"}]}}
        for visible, expected in [("word", True), ("Other", False)]:
            with self.subTest(visible=visible):
                root = etree.fromstring(
                    f'''<tei:TEI xmlns:tei="{T[1:-1]}"><tei:standOff type="notes"><tei:note/></tei:standOff><tei:text><tei:body><tei:p>{visible}<tei:choice><tei:abbr>abbr</tei:abbr><tei:expan>word</tei:expan></tei:choice></tei:p></tei:body></tei:text></tei:TEI>'''
                )
                if not expected:
                    with self.assertRaisesRegex(ValueError, "one exact"):
                        attach_citation_anchors(root, unit, "en")
                else:
                    attach_citation_anchors(root, unit, "en")
                    self.assertFalse(
                        root.xpath("//tei:expan//tei:anchor", namespaces=N)
                    )
                    self.assertEqual(
                        1, len(root.xpath("//tei:p/tei:anchor", namespaces=N))
                    )

    def test_separator_stays_before_the_following_canonical_range(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            separate_conditional_words,
        )
        from opensiddur.importer.util.validation import validate

        unit = {
            "stem": "synthetic_separator",
            "urn": ROOT_URN + "/synthetic_separator",
            "title": {"en": "Example"},
            "join_source_fragments": True,
            "languages": {
                "en": [
                    {
                        "paragraph": 1,
                        "corresp": ROOT_URN + "/optional",
                        "conditions": [
                            {
                                "type": "opensiddur:holiday-aggregate",
                                "features": {"shabbat": True},
                            }
                        ],
                        "marked": True,
                        "fragments": [
                            {
                                "scan": "s1",
                                "printed_page": "1",
                                "text": "(rest)",
                                "join_next": True,
                            }
                        ],
                    },
                    {
                        "paragraph": 1,
                        "corresp": ROOT_URN + "/following",
                        "fragments": [
                            {"scan": "s1", "printed_page": "1", "text": "sanctify"}
                        ],
                    },
                ]
            },
            "word_separators": {"en": ["synthetic_separator_segment_0"]},
        }
        root = source_witness(unit, "en")
        (closer,) = root.xpath('//*[local-name()="endConditional"]')
        self.assertEqual(" ", closer.tail)
        (following,) = root.xpath(
            "//tei:milestone[@corresp=$urn]", namespaces=N, urn=ROOT_URN + "/following"
        )
        self.assertIs(closer.getnext(), following)
        self.assertFalse((following.getnext().tail or "").startswith(" "))
        ok, errors = validate(etree.tostring(root, encoding="unicode"))
        self.assertTrue(ok, errors)
        for identities, message in [
            (["missing"], "one matching"),
            (["same", "same"], "Duplicate"),
            (["synthetic_separator_segment_0"], "already present"),
        ]:
            with (
                self.subTest(identities=identities),
                self.assertRaisesRegex(ValueError, message),
            ):
                separate_conditional_words(root, identities)


class TestMultipleSourceReferences(unittest.TestCase):
    def test_hebrew_link_caption_inside_english_rubric_retains_direction(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            source_instruction,
        )
        from opensiddur.tests.exporter.test_reledmac_xslt import _transform

        instruction = {
            "text": "Read שלום.",
            "language": "en",
            "witnesses": ["en"],
            "references": [
                {
                    "text": "שלום",
                    "target": "urn:x-opensiddur:text:prayer:synthetic",
                    "language": "he",
                }
            ],
        }
        parent = etree.Element(T + "div")
        source_instruction(parent, instruction, "en")
        foreign = parent.find(".//" + T + "ref/" + T + "foreign")
        self.assertEqual(
            "he", foreign.get("{http://www.w3.org/XML/1998/namespace}lang")
        )
        self.assertEqual("שלום", "".join(foreign.itertext()))
        self.assertEqual("Read שלום.", "".join(parent.itertext()))
        tex = _transform(etree.tostring(parent, encoding="unicode"))
        self.assertIn(r"\texthebrew", tex)
        for value in ("bad", "", None, ["he"]):
            instruction["references"][0]["language"] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                source_instruction(etree.Element(T + "div"), instruction, "en")

    def test_one_literal_note_retains_punctuation_and_three_ordered_links(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            source_instruction,
        )

        original = {
            "text": "Kaddish, Aleinu; Yatom.",
            "language": "en",
            "witnesses": ["he", "en"],
            "facs": "https://archive.example/scan",
            "resp": "urn:x-opensiddur:contributor:opensiddur.org/codex",
            "references": [
                {
                    "text": "Kaddish",
                    "target": "urn:x-opensiddur:text:prayer:kaddish/shalem",
                },
                {
                    "text": "Aleinu",
                    "target": "urn:x-opensiddur:text:siddur:chol/shacharit/conclusion/aleinu",
                },
                {
                    "text": "Yatom",
                    "target": "urn:x-opensiddur:text:prayer:kaddish/yatom@explicit-edition",
                },
            ],
        }
        before = deepcopy(original)
        for language in ("he", "en"):
            with self.subTest(language=language):
                parent = etree.Element(T + "div")
                source_instruction(parent, original, language)
                restored = etree.fromstring(etree.tostring(parent))
                self.assertEqual(len(restored), 1)
                self.assertEqual("".join(restored.itertext()), original["text"])
                note = restored.find(T + "note")
                self.assertEqual(note.get("facs"), original["facs"])
                self.assertEqual(note.get("resp"), original["resp"])
                self.assertEqual(
                    [r.text for r in note.findall(T + "ref")],
                    ["Kaddish", "Aleinu", "Yatom"],
                )
                self.assertEqual(
                    [r.get("target") for r in note.findall(T + "ref")],
                    [
                        original["references"][0]["target"] + "@" + PROJECTS[language],
                        original["references"][1]["target"] + "@" + PROJECTS[language],
                        original["references"][2]["target"],
                    ],
                )
        self.assertEqual(original, before)

    def test_valid_link_fragments_follow_project_and_malformed_destinations_fail(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            source_instruction,
        )

        urn = "urn:x-opensiddur:text:prayer:kaddish/shalem"
        for target, expected in (
            (urn + "#place", urn + "@" + PROJECTS["en"] + "#place"),
            (urn + "@explicit-edition#place", urn + "@explicit-edition#place"),
            ("HTTPS://example.org/scan#place", "HTTPS://example.org/scan#place"),
        ):
            with self.subTest(target=target):
                parent = etree.Element(T + "div")
                source_instruction(
                    parent,
                    {
                        "text": "printed",
                        "language": "en",
                        "witnesses": ["en"],
                        "references": [{"text": "printed", "target": target}],
                    },
                    "en",
                )
                self.assertEqual(
                    parent.find(T + "note/" + T + "ref").get("target"), expected
                )
        for target in (
            "urn:x-opensiddur:text:",
            "urn:x-opensiddur:text:prayer:",
            "urn:x-opensiddur:text::word",
            "urn:x-opensiddur:instruction:role/reader",
            "urn:x-opensiddur:text:prayer:one//two",
            "urn:x-opensiddur:text:prayer:Uppercase",
            urn + "#",
            urn + "@",
            urn + "#bad#fragment",
            "https://",
            "https:///missing-host",
            "https://example.org:bad",
            "https://exa mple.org",
        ):
            with self.subTest(target=target), self.assertRaises(ValueError):
                source_instruction(
                    etree.Element(T + "div"),
                    {
                        "text": "printed",
                        "language": "en",
                        "witnesses": ["en"],
                        "references": [{"text": "printed", "target": target}],
                    },
                    "en",
                )

    def test_invalid_overlapping_reordered_or_mixed_interpretations_fail(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            source_instruction,
        )

        base = {
            "text": "first, second.",
            "language": "en",
            "witnesses": ["en"],
            "references": [
                {"text": "first", "target": "urn:x-opensiddur:text:prayer:synthetic"},
                {"text": "second", "target": "https://example.org/second"},
            ],
        }
        invalids = []
        for refs in (
            [],
            "first",
            [None],
            [{"text": "missing", "target": "urn:x-opensiddur:text:prayer:synthetic"}],
            list(reversed(base["references"])),
            [base["references"][0], base["references"][0]],
            [
                {"text": "first, second", "target": "https://example.org"},
                base["references"][1],
            ],
            [{"text": "first", "target": "javascript:bad"}],
            [{"text": "first", "target": "https://example.org", "extra": True}],
        ):
            item = deepcopy(base)
            item["references"] = refs
            invalids.append(item)
        for key in (
            "reference",
            "reference_occurrence",
            "page_navigation",
            "source_pages",
            "language_spans",
            "abbreviations",
            "numbers",
            "uncertain_characters",
        ):
            invalids.append({**deepcopy(base), key: []})
        for item in invalids:
            with self.subTest(item=item), self.assertRaises(ValueError):
                source_instruction(etree.Element(T + "div"), item, "en")


class TestBatchIsolation(unittest.TestCase):
    def test_refuses_previous_filename_and_duplicate_canonical_provider(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            validate_batch_isolation,
        )

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            batch = root / "batches/new"
            batch.mkdir(parents=True)
            previous = root / "batches/old/encoding_recipe.json"
            previous.parent.mkdir()
            previous.write_text(
                json.dumps({"units": [{"stem": "previous"}]}), encoding="utf-8"
            )
            with self.assertRaisesRegex(ValueError, "another batch"):
                validate_batch_isolation(
                    {"units": [{"stem": "previous"}]}, batch, root, {}
                )
            canonical = "urn:x-opensiddur:text:prayer:synthetic_shared"
            witness = etree.Element(T + "TEI")
            etree.SubElement(witness, T + "div", corresp=canonical)
            project = root / PROJECTS["he"]
            project.mkdir()
            old = project / "old_witness.xml"
            old.write_bytes(etree.tostring(witness))
            recipe = {"units": [{"stem": "new_witness"}]}
            proposed = {("he", "new_witness"): witness}
            with self.assertRaisesRegex(ValueError, "identity already exists"):
                validate_batch_isolation(recipe, batch, root, proposed)
            old.rename(project / "new_witness.xml")
            validate_batch_isolation(recipe, batch, root, proposed)

    def test_isolation_compares_normalized_filenames_and_urns(self):
        from opensiddur.common.validate_names import Spellings
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            validate_batch_isolation,
        )

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            batch = root / "batches/new"
            batch.mkdir(parents=True)
            project = root / PROJECTS["he"]
            project.mkdir()
            canonical = "urn:x-opensiddur:text:prayer:standard"
            old = etree.Element(T + "TEI")
            etree.SubElement(old, T + "div", corresp=canonical)
            (project / "standard.xml").write_bytes(etree.tostring(old))
            proposed = etree.Element(T + "TEI")
            etree.SubElement(
                proposed, T + "div", corresp="urn:x-opensiddur:text:prayer:variant"
            )
            recipe = {"units": [{"stem": "variant"}]}
            with patch(
                "opensiddur.importer.marmorstein_yom_kippur_day.continuation.load_spellings",
                return_value=Spellings(frozenset(), {"variant": "standard"}),
            ):
                validate_batch_isolation(
                    recipe, batch, root, {("he", "variant"): proposed}
                )
                (project / "standard.xml").rename(project / "different.xml")
                with self.assertRaisesRegex(ValueError, "identity already exists"):
                    validate_batch_isolation(
                        recipe, batch, root, {("he", "variant"): proposed}
                    )

    def test_repetition_reads_its_own_pending_approval(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.repetition import (
            BATCH as NEXT_BATCH,
        )
        from opensiddur.importer.marmorstein_yom_kippur_day.repetition import (
            main as build_next,
        )

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            resolved = {
                "title": {"he": "Example", "en": "Example"},
                "units": [],
                "order": [],
            }
            raw = json.dumps(resolved).encode()
            digest = hashlib.sha256(raw).hexdigest()
            for name, status in (
                (BATCH, "approved_source_only"),
                (NEXT_BATCH, "pending"),
            ):
                batch = root / BOOK / name
                batch.mkdir(parents=True)
                (batch / "resolved.json").write_bytes(raw)
                (batch / "encoding_recipe.json").write_text(
                    json.dumps({**resolved, "resolved_sha256": digest}),
                    encoding="utf-8",
                )
                (batch / "source_approval.json").write_text(
                    json.dumps({"status": status, "working_readings_sha256": digest}),
                    encoding="utf-8",
                )
            output = root / "projects"
            with self.assertRaisesRegex(ValueError, "approval is missing or stale"):
                build_next(
                    ["--source-root", str(root), "--project-directory", str(output)]
                )
            self.assertFalse(output.exists())

    def test_repetition_requires_the_prior_installment_to_be_last(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            SERVICE_URN,
            append_sequence,
        )
        from opensiddur.importer.marmorstein_yom_kippur_day.repetition import (
            SERVICE_URN as NEXT,
        )

        root = etree.Element(T + "TEI")
        parent = etree.SubElement(root, T + "div")
        parent.set("{http://www.w3.org/XML/1998/namespace}id", "morning_blessings")
        with self.assertRaisesRegex(ValueError, "present and last"):
            append_sequence(root, "he", service_urn=NEXT, after=SERVICE_URN)
        ready = append_sequence(root, "he")
        result = append_sequence(ready, "he", service_urn=NEXT, after=SERVICE_URN)
        self.assertEqual(
            NEXT + "@" + PROJECTS["he"], list(result.iter())[-1].get("target")
        )
        etree.SubElement(
            ready[0],
            "{http://jewishliturgy.org/ns/jlptei/2}transclude",
            target="urn:x-opensiddur:text:poem:synthetic@" + PROJECTS["he"],
        )
        with self.assertRaisesRegex(ValueError, "present and last"):
            append_sequence(ready, "he", service_urn=NEXT, after=SERVICE_URN)
