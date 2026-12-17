"""Musaf is a separate service and cannot overwrite the accepted morning sequence."""

import hashlib
import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from lxml import etree

from opensiddur.importer.marmorstein_yom_kippur_day import PROJECTS, ROOT_URN
from opensiddur.importer.marmorstein_yom_kippur_day.musaf_opening import (
    SERVICE_URN,
    append_to_index,
    validate_completed_morning,
    validate_destinations,
)
from opensiddur.importer.marmorstein_yom_kippur_day.shacharit_close import (
    NS,
    T,
    service_document,
)


class TestMusafStructure(unittest.TestCase):
    def test_index_append_is_idempotent_and_preserves_the_earlier_sequence(self):
        root = etree.fromstring(
            f'<tei:TEI xmlns:tei="{T[1:-1]}" xmlns:j="http://jewishliturgy.org/ns/jlptei/2"><tei:text><tei:body><tei:div corresp="{ROOT_URN}"><j:transclude target="{ROOT_URN}/shacharit@{PROJECTS["he"]}"/></tei:div></tei:body></tei:text></tei:TEI>'
        )
        original = etree.tostring(root)
        result = append_to_index(root, "he")
        self.assertEqual(original, etree.tostring(root))
        calls = result.xpath("//j:transclude/@target", namespaces=NS)
        self.assertEqual(
            [
                ROOT_URN + "/shacharit@" + PROJECTS["he"],
                SERVICE_URN + "@" + PROJECTS["he"],
            ],
            calls,
        )
        self.assertEqual(
            etree.tostring(result), etree.tostring(append_to_index(result, "he"))
        )
        bad = deepcopy(root)
        bad.find(".//" + T + "div")[0].set(
            "target", "urn:x-opensiddur:text:prayer:other"
        )
        with self.assertRaisesRegex(ValueError, "completed morning service"):
            append_to_index(bad, "he")

    def test_service_identity_and_bounded_group_heading_are_local(self):
        part = ROOT_URN + "/synthetic_musaf/text"
        group = SERVICE_URN + "/silent_amidah"
        recipe = {
            "title": {"he": "Musaf"},
            "units": [
                {
                    "stem": "example",
                    "urn": part,
                    "title": {"he": "Example"},
                    "languages": {"he": [{"fragments": [{"text": "example"}]}]},
                }
            ],
            "order": [
                {
                    "key": "example",
                    "witnesses": ["he"],
                    "group": group,
                    "heading": {"he": "Heading"},
                    "heading_alignment_corresp": group + "/heading",
                    "prose_range": True,
                    "ranges": [
                        {
                            "target": part,
                            "witnesses": ["he"],
                            "parts": [{"target": part}],
                        }
                    ],
                }
            ],
        }
        result = service_document(recipe, "he", service_urn=SERVICE_URN)
        section = result.find(T + "text/" + T + "body/" + T + "div")
        self.assertEqual(SERVICE_URN, section.get("corresp"))
        content = section.find(T + "div/" + T + "div")
        self.assertEqual(group + "/content", content.get("corresp"))
        self.assertTrue(
            content[0].get("corresp").startswith(SERVICE_URN + "/service_occurrences/")
        )
        self.assertEqual(
            [part + "@" + PROJECTS["he"]],
            result.xpath("//j:transclude/@target", namespaces=NS),
        )


class TestMusafPreflight(unittest.TestCase):
    def index(self, targets):
        root = etree.fromstring(
            f'<tei:TEI xmlns:tei="{T[1:-1]}" xmlns:j="http://jewishliturgy.org/ns/jlptei/2"><tei:text><tei:body><tei:div corresp="{ROOT_URN}"/></tei:body></tei:text></tei:TEI>'
        )
        parent = root.find(".//" + T + "div")
        for target in targets:
            etree.SubElement(
                parent,
                "{http://jewishliturgy.org/ns/jlptei/2}transclude",
                target=target,
            )
        return root

    def test_idempotent_path_also_checks_the_preceding_service(self):
        prior = ROOT_URN + "/shacharit@" + PROJECTS["he"]
        target = SERVICE_URN + "@" + PROJECTS["he"]
        for order in [[target], [target, prior], [prior, prior, target]]:
            with self.subTest(order=order), self.assertRaises(ValueError):
                append_to_index(self.index(order), "he")

    def test_existing_structural_files_and_duplicate_destinations_are_protected(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "shacharit_close_torah_service.xml"
            existing = self.index(["urn:x-opensiddur:text:prayer:example"])
            path.write_bytes(etree.tostring(existing))
            before = path.read_bytes()
            with self.assertRaisesRegex(ValueError, "existing structural service"):
                validate_destinations([(path, etree.Element(T + "TEI"))])
            self.assertEqual(before, path.read_bytes())
            for stem in ["index", "musaf_opening_service"]:
                target = path.with_name(stem + ".xml")
                with (
                    self.subTest(stem=stem),
                    self.assertRaisesRegex(ValueError, "Duplicate"),
                ):
                    validate_destinations([(target, existing), (target, existing)])

    def test_actual_morning_closing_call_and_matching_provider_are_required(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            with self.assertRaisesRegex(ValueError, "completed morning"):
                validate_completed_morning(directory, "he")
            close = ROOT_URN + "/shacharit/close_and_torah"
            morning = self.index([close + "@" + PROJECTS["he"]])
            (directory / "morning_prayers_service.xml").write_bytes(
                etree.tostring(morning)
            )
            with self.assertRaisesRegex(ValueError, "completed morning"):
                validate_completed_morning(directory, "he")
            provider = self.index([])
            provider.set("{http://www.w3.org/XML/1998/namespace}lang", "he")
            path = directory / "shacharit_close_torah_service.xml"
            path.write_bytes(etree.tostring(provider))
            with self.assertRaisesRegex(ValueError, "matching closing"):
                validate_completed_morning(directory, "he")
            provider.find(".//" + T + "div").set("corresp", close)
            path.write_bytes(etree.tostring(provider))
            validate_completed_morning(directory, "he")
            morning.find(".//{http://jewishliturgy.org/ns/jlptei/2}transclude").set(
                "target", "urn:x-opensiddur:text:prayer:other"
            )
            (directory / "morning_prayers_service.xml").write_bytes(
                etree.tostring(morning)
            )
            with self.assertRaisesRegex(ValueError, "final call"):
                validate_completed_morning(directory, "he")

    def test_full_book_failure_preserves_both_existing_indexes(self):
        from opensiddur.importer.marmorstein_yom_kippur_day import BOOK, build
        from opensiddur.importer.marmorstein_yom_kippur_day.musaf_opening import BATCH

        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            source = base / "sources"
            batch = source / BOOK / BATCH
            batch.mkdir(parents=True)
            (batch / "encoding_recipe.json").write_text("{}", encoding="utf-8")
            if not (batch / "resolved.json").exists():
                (batch / "resolved.json").write_text("{}", encoding="utf-8")
            projects = base / "projects"
            for project in PROJECTS.values():
                directory = projects / project
                directory.mkdir(parents=True)
                (directory / "index.xml").write_bytes(b"<original/>")

            def failed_build(args):
                self.assertNotEqual(args.project_directory, projects)
                for project in PROJECTS.values():
                    (args.project_directory / project / "index.xml").write_bytes(
                        b"<incomplete/>"
                    )
                raise ValueError("late render failure")

            argv = ["--source-root", str(source), "--project-directory", str(projects)]
            with (
                patch(
                    "opensiddur.importer.marmorstein_yom_kippur_day.continuation.current_recipe",
                    return_value={},
                ),
                patch.object(build, "_build", side_effect=failed_build),
            ):
                with self.assertRaisesRegex(ValueError, "late render"):
                    build.main(argv)
            for project in PROJECTS.values():
                self.assertEqual(
                    b"<original/>", (projects / project / "index.xml").read_bytes()
                )
            with (
                patch(
                    "opensiddur.importer.marmorstein_yom_kippur_day.continuation.current_recipe",
                    side_effect=ValueError("stale approval"),
                ),
                patch.object(build, "_build") as render,
            ):
                with self.assertRaisesRegex(ValueError, "stale approval"):
                    build.main(argv)
                render.assert_not_called()
            for project in PROJECTS.values():
                self.assertEqual(
                    b"<original/>", (projects / project / "index.xml").read_bytes()
                )

    def test_junction_instructions_are_outside_the_correct_musaf_condition(self):
        part = ROOT_URN + "/synthetic_musaf/part"
        recipe = {
            "title": {"he": "Musaf", "en": "Musaf"},
            "units": [
                {"stem": "example", "urn": part, "languages": {"he": [], "en": []}}
            ],
            "order": [
                {
                    "key": "example",
                    "witnesses": ["he", "en"],
                    "conditions": [
                        {
                            "type": "opensiddur:holiday-aggregate",
                            "features": {"shabbat": True},
                        }
                    ],
                    "prose_range": True,
                    "ranges": [
                        {
                            "target": part,
                            "witnesses": ["he", "en"],
                            "parts": [{"target": part}],
                        }
                    ],
                    "junction_instructions": [
                        {
                            "text": "before",
                            "witnesses": ["he", "en"],
                            "language": "en",
                            "type": "instruction",
                            "source_target": part,
                            "source_placement": "before",
                        },
                        {
                            "text": "after",
                            "witnesses": ["he", "en"],
                            "language": "en",
                            "type": "instruction",
                            "source_target": part,
                            "source_placement": "after",
                        },
                    ],
                }
            ],
        }
        for lang in PROJECTS:
            with self.subTest(lang=lang):
                result = service_document(recipe, lang, service_urn=SERVICE_URN)
                section = result.find(T + "text/" + T + "body/" + T + "div")
                nodes = list(section)
                start = section.find(
                    "{http://jewishliturgy.org/ns/jlptei/2}conditional"
                )
                end = section.find(
                    "{http://jewishliturgy.org/ns/jlptei/2}endConditional"
                )
                self.assertEqual(
                    "before", "".join(nodes[nodes.index(start) - 1].itertext())
                )
                self.assertEqual(
                    "after", "".join(nodes[nodes.index(end) + 1].itertext())
                )


class MusafFixtures:
    def fixture(self, base, stem="musaf_example"):
        from opensiddur.importer.marmorstein_yom_kippur_day import BOOK
        from opensiddur.importer.marmorstein_yom_kippur_day.musaf_opening import BATCH

        source = base / "sources"
        batch = source / BOOK / BATCH
        batch.mkdir(parents=True)
        projects = base / "projects"
        context = ROOT_URN + "/synthetic_musaf/example"
        part = context + "/part"
        unit = {
            "stem": stem,
            "urn": context,
            "publication_context": context,
            "map_root": False,
            "title": {"he": "בדיקה", "en": "Example"},
            "languages": {},
        }
        for lang, text in [("he", "בדיקה"), ("en", "Example")]:
            unit["languages"][lang] = [
                {
                    "paragraph": 1,
                    "corresp": part,
                    "source": "urn:x-opensiddur:text:prayer:synthetic",
                    "source_type": "prayer",
                    "fragments": [{"scan": "s324", "text": text}],
                }
            ]
        recipe = {
            "title": {"he": "Musaf", "en": "Musaf"},
            "units": [unit],
            "order": [
                {
                    "key": stem,
                    "witnesses": ["he", "en"],
                    "prose_range": True,
                    "ranges": [
                        {
                            "target": part,
                            "witnesses": ["he", "en"],
                            "parts": [{"target": part}],
                        }
                    ],
                }
            ],
        }
        raw = json.dumps(recipe, ensure_ascii=False).encode("utf-8")
        digest = hashlib.sha256(raw).hexdigest()
        (batch / "resolved.json").write_bytes(raw)
        (batch / "encoding_recipe.json").write_text(
            json.dumps(dict(recipe, resolved_sha256=digest), ensure_ascii=False),
            encoding="utf-8",
        )
        if not (batch / "resolved.json").exists():
            (batch / "resolved.json").write_text(
                json.dumps(dict(recipe, resolved_sha256=digest), ensure_ascii=False),
                encoding="utf-8",
            )
        (batch / "source_approval.json").write_text(
            json.dumps(
                {"status": "approved_source_only", "working_readings_sha256": digest}
            ),
            encoding="utf-8",
        )
        for lang, project in PROJECTS.items():
            directory = projects / project
            directory.mkdir(parents=True)
            prior = ROOT_URN + "/shacharit@" + project
            root = TestMusafPreflight().index([prior])
            root.set("{http://www.w3.org/XML/1998/namespace}lang", lang)
            (directory / "index.xml").write_bytes(etree.tostring(root))
            close = ROOT_URN + "/shacharit/close_and_torah"
            root = TestMusafPreflight().index([close + "@" + project])
            (directory / "morning_prayers_service.xml").write_bytes(
                etree.tostring(root)
            )
            root = TestMusafPreflight().index([])
            root.set("{http://www.w3.org/XML/1998/namespace}lang", lang)
            root.find(".//" + T + "div").set("corresp", close)
            (directory / "shacharit_close_torah_service.xml").write_bytes(
                etree.tostring(root)
            )
            (directory / "unrelated.txt").write_bytes(b"keep")
        return source, batch, projects

    def snapshot(self, projects):
        return {
            str(path.relative_to(projects)): path.read_bytes()
            for path in projects.rglob("*")
            if path.is_file()
        }


class TestMusafEntryPoints(MusafFixtures, unittest.TestCase):
    def test_standalone_rebuild_is_byte_identical_and_rejects_collisions_without_writes(
        self,
    ):
        from opensiddur.importer.marmorstein_yom_kippur_day import musaf_opening

        with tempfile.TemporaryDirectory() as temporary:
            source, batch, projects = self.fixture(Path(temporary))
            args = ["--source-root", str(source), "--project-directory", str(projects)]
            # Schema behavior is covered separately. Exercise real rendering,
            # approval, isolation, normalized destinations and file writes here.
            with patch.object(musaf_opening, "validate", return_value=(True, [])):
                self.assertEqual(0, musaf_opening.main(args))
                first = self.snapshot(projects)
                self.assertEqual(0, musaf_opening.main(args))
                self.assertEqual(first, self.snapshot(projects))
            for project in PROJECTS.values():
                self.assertTrue((projects / project / "musaf_example.xml").is_file())
                self.assertEqual(
                    b"keep", (projects / project / "unrelated.txt").read_bytes()
                )
        for stem in [
            "index",
            "musaf_opening_service",
            "shacharit_close_torah_service",
            "unowned",
        ]:
            with self.subTest(stem=stem), tempfile.TemporaryDirectory() as temporary:
                source, batch, projects = self.fixture(Path(temporary), stem)
                if stem == "unowned":
                    for project in PROJECTS.values():
                        (projects / project / "unowned.xml").write_bytes(b"<other/>")
                before = self.snapshot(projects)
                with (
                    patch.object(musaf_opening, "validate", return_value=(True, [])),
                    self.assertRaises(ValueError),
                ):
                    musaf_opening.main(
                        [
                            "--source-root",
                            str(source),
                            "--project-directory",
                            str(projects),
                        ]
                    )
                self.assertEqual(before, self.snapshot(projects))

    def test_standalone_missing_predecessor_or_stale_receipt_writes_nothing(self):
        from opensiddur.importer.marmorstein_yom_kippur_day import musaf_opening

        for failure in ["stale", "missing-provider", "wrong-language"]:
            with (
                self.subTest(failure=failure),
                tempfile.TemporaryDirectory() as temporary,
            ):
                source, batch, projects = self.fixture(Path(temporary))
                provider = (
                    projects / PROJECTS["en"] / "shacharit_close_torah_service.xml"
                )
                if failure == "stale":
                    (batch / "resolved.json").write_text("{}", encoding="utf-8")
                elif failure == "missing-provider":
                    provider.unlink()
                else:
                    root = etree.parse(str(provider)).getroot()
                    root.set("{http://www.w3.org/XML/1998/namespace}lang", "he")
                    provider.write_bytes(etree.tostring(root))
                before = self.snapshot(projects)
                with self.assertRaises(ValueError):
                    musaf_opening.main(
                        [
                            "--source-root",
                            str(source),
                            "--project-directory",
                            str(projects),
                        ]
                    )
                self.assertEqual(before, self.snapshot(projects))

    def test_full_build_real_stale_receipt_and_successful_promotion(self):
        from opensiddur.importer.marmorstein_yom_kippur_day import build

        with tempfile.TemporaryDirectory() as temporary:
            source, batch, projects = self.fixture(Path(temporary))
            argv = ["--source-root", str(source), "--project-directory", str(projects)]
            before = self.snapshot(projects)
            original = (batch / "resolved.json").read_bytes()
            (batch / "resolved.json").write_text("{}", encoding="utf-8")
            with (
                patch.object(build, "_build") as stage,
                self.assertRaisesRegex(ValueError, "units"),
            ):
                build.main(argv)
            stage.assert_not_called()
            self.assertEqual(before, self.snapshot(projects))
            (batch / "resolved.json").write_bytes(original)

            def rendered(args):
                for project in PROJECTS.values():
                    (args.project_directory / project / "new_source.xml").write_bytes(
                        b"<words/>"
                    )
                    (args.project_directory / project / "index.xml").write_bytes(
                        b"<new-index/>"
                    )
                return 0

            with patch.object(build, "_build", side_effect=rendered):
                self.assertEqual(0, build.main(argv))
                first = self.snapshot(projects)
                self.assertEqual(0, build.main(argv))
                self.assertEqual(first, self.snapshot(projects))
            for project in PROJECTS.values():
                self.assertEqual(
                    b"<words/>", (projects / project / "new_source.xml").read_bytes()
                )
                self.assertEqual(
                    b"<new-index/>", (projects / project / "index.xml").read_bytes()
                )
                self.assertEqual(
                    b"keep", (projects / project / "unrelated.txt").read_bytes()
                )

    def test_junction_placement_at_both_ends_of_merged_conditions(self):
        part = ROOT_URN + "/synthetic_musaf/part"
        for service in [SERVICE_URN, ROOT_URN + "/shacharit/close_and_torah"]:
            for at in [0, 1]:
                for lang in PROJECTS:
                    with self.subTest(service=service, at=at, lang=lang):
                        item = {
                            "key": "example",
                            "witnesses": ["he", "en"],
                            "merge_condition_continuations": True,
                            "conditions": [
                                {
                                    "type": "opensiddur:holiday-aggregate",
                                    "features": {"shabbat": True},
                                }
                            ],
                            "prose_range": True,
                            "ranges": [
                                {
                                    "target": part,
                                    "witnesses": ["he", "en"],
                                    "parts": [{"target": part}],
                                }
                            ],
                        }
                        order = [deepcopy(item), deepcopy(item)]
                        order[at]["junction_instructions"] = [
                            {
                                "text": "after",
                                "witnesses": ["he", "en"],
                                "language": "en",
                                "type": "instruction",
                                "source_target": part,
                                "source_placement": "after",
                            }
                        ]
                        recipe = {
                            "title": {"he": "Test", "en": "Test"},
                            "units": [
                                {
                                    "stem": "example",
                                    "urn": part,
                                    "languages": {"he": [], "en": []},
                                }
                            ],
                            "order": order,
                        }
                        result = service_document(recipe, lang, service_urn=service)
                        note = result.xpath(
                            "//tei:note[normalize-space(.)='after']", namespaces=NS
                        )[0]
                        self.assertEqual(
                            "{http://jewishliturgy.org/ns/jlptei/2}endConditional",
                            note.getprevious().tag,
                        )
                        if at == 0:
                            self.assertEqual(
                                "{http://jewishliturgy.org/ns/jlptei/2}conditional",
                                note.getnext().tag,
                            )


class TestMusafReviewRegressions(MusafFixtures, unittest.TestCase):
    def test_differently_owned_service_is_not_replaced(self):
        from opensiddur.importer.marmorstein_yom_kippur_day import musaf_opening

        with tempfile.TemporaryDirectory() as temporary:
            source, _, projects = self.fixture(Path(temporary))
            for project in PROJECTS.values():
                (projects / project / "musaf_opening_service.xml").write_bytes(
                    b"<different-owner/>"
                )
            before = self.snapshot(projects)
            with (
                patch.object(musaf_opening, "validate", return_value=(True, [])),
                self.assertRaisesRegex(ValueError, "belongs to another source"),
            ):
                musaf_opening.main(
                    ["--source-root", str(source), "--project-directory", str(projects)]
                )
            self.assertEqual(before, self.snapshot(projects))

    def test_unmodified_staged_file_does_not_revert_a_concurrent_edit(self):
        from opensiddur.importer.marmorstein_yom_kippur_day import build

        with tempfile.TemporaryDirectory() as temporary:
            source, _, projects = self.fixture(Path(temporary))
            target = projects / PROJECTS["he"] / "unrelated.xml"
            target.write_bytes(b"<original/>")

            def concurrent_edit(args):
                target.write_bytes(b"<edited/>")
                return 0

            with patch.object(build, "_build", side_effect=concurrent_edit):
                build.main(
                    ["--source-root", str(source), "--project-directory", str(projects)]
                )
            self.assertEqual(b"<edited/>", target.read_bytes())

    def test_modified_output_conflict_is_detected_before_any_promotion(self):
        from opensiddur.importer.marmorstein_yom_kippur_day import build

        with tempfile.TemporaryDirectory() as temporary:
            source, _, projects = self.fixture(Path(temporary))
            index = projects / PROJECTS["en"] / "index.xml"

            def conflicting_edit(args):
                for project in PROJECTS.values():
                    (args.project_directory / project / "new.xml").write_bytes(
                        b"<new/>"
                    )
                    (args.project_directory / project / "index.xml").write_bytes(
                        b"<generated/>"
                    )
                index.write_bytes(b"<user-edit/>")
                return 0

            with (
                patch.object(build, "_build", side_effect=conflicting_edit),
                self.assertRaisesRegex(ValueError, "changed during staged build"),
            ):
                build.main(
                    ["--source-root", str(source), "--project-directory", str(projects)]
                )
            self.assertEqual(b"<user-edit/>", index.read_bytes())
            self.assertFalse(list(projects.rglob("new.xml")))

    def test_after_junction_instructions_retain_source_order(self):
        part = ROOT_URN + "/synthetic_musaf/part"
        item = {
            "key": "example",
            "conditions": [
                {"type": "opensiddur:holiday-aggregate", "features": {"shabbat": True}}
            ],
            "prose_range": True,
            "ranges": [
                {"target": part, "witnesses": ["he"], "parts": [{"target": part}]}
            ],
            "junction_instructions": [
                {
                    "text": text,
                    "witnesses": ["he"],
                    "language": "en",
                    "type": "instruction",
                    "source_target": part,
                    "source_placement": "after",
                }
                for text in ["first", "second"]
            ],
        }
        recipe = {
            "title": {"he": "Test"},
            "units": [{"stem": "example", "urn": part, "languages": {"he": []}}],
            "order": [item],
        }
        root = service_document(recipe, "he", service_urn=SERVICE_URN)
        closer = root.find(".//{http://jewishliturgy.org/ns/jlptei/2}endConditional")
        self.assertEqual("first", "".join(closer.getnext().itertext()))
        self.assertEqual("second", "".join(closer.getnext().getnext().itertext()))

    def test_different_target_rows_keep_their_own_after_instructions(self):
        context = ROOT_URN + "/synthetic_musaf"
        parts = [context + "/one", context + "/two"]
        recipe = {
            "title": {"he": "Test", "en": "Test"},
            "units": [
                {"stem": "example", "urn": context, "languages": {"he": [], "en": []}}
            ],
            "order": [
                {
                    "key": "example",
                    "prose_range": True,
                    "ranges": [
                        {
                            "target": part,
                            "witnesses": ["he", "en"],
                            "parts": [{"target": part}],
                        }
                        for part in parts
                    ],
                    "junction_instructions": [
                        {
                            "text": text,
                            "witnesses": ["he", "en"],
                            "language": "en",
                            "type": "instruction",
                            "source_target": part,
                            "source_placement": "after",
                        }
                        for part, text in zip(parts, ["after one", "after two"])
                    ],
                }
            ],
        }
        for lang in PROJECTS:
            with self.subTest(lang=lang):
                root = service_document(recipe, lang, service_urn=SERVICE_URN)
                sequence = [
                    node.get("target")
                    if node.tag == "{http://jewishliturgy.org/ns/jlptei/2}transclude"
                    else "".join(node.itertext())
                    for node in root.xpath(
                        ".//j:transclude | .//tei:note", namespaces=NS
                    )
                ]
                self.assertEqual(
                    [
                        parts[0] + "@" + PROJECTS[lang],
                        "after one",
                        parts[1] + "@" + PROJECTS[lang],
                        "after two",
                    ],
                    sequence,
                )

    def test_source_misprint_in_service_rubric_keeps_sic_and_corr(self):
        from opensiddur.importer.marmorstein_yom_kippur_day import musaf_opening

        with tempfile.TemporaryDirectory() as temporary:
            source, batch, projects = self.fixture(Path(temporary))
            recipe = json.loads((batch / "resolved.json").read_text(encoding="utf-8"))
            recipe["order"][0]["instructions"] = [
                {
                    "text": "The folowing is recited.",
                    "language": "en",
                    "witnesses": ["he"],
                    "type": "instruction",
                }
            ]
            recipe["service_corrections"] = [
                {
                    "id": "rubric_typo",
                    "file": PROJECTS["he"] + "/musaf_opening_service.xml",
                    "sic": "folowing",
                    "corr": "following",
                }
            ]
            raw = json.dumps(recipe, ensure_ascii=False).encode("utf-8")
            digest = hashlib.sha256(raw).hexdigest()
            (batch / "resolved.json").write_bytes(raw)
            (batch / "encoding_recipe.json").write_text(
                json.dumps(dict(recipe, resolved_sha256=digest), ensure_ascii=False),
                encoding="utf-8",
            )
            if not (batch / "resolved.json").exists():
                (batch / "resolved.json").write_text(
                    json.dumps(
                        dict(recipe, resolved_sha256=digest), ensure_ascii=False
                    ),
                    encoding="utf-8",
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
            with patch.object(musaf_opening, "validate", return_value=(True, [])):
                musaf_opening.main(
                    ["--source-root", str(source), "--project-directory", str(projects)]
                )
            root = etree.parse(
                str(projects / PROJECTS["he"] / "musaf_opening_service.xml")
            )
            self.assertEqual(
                ["folowing"], root.xpath("//tei:choice/tei:sic/text()", namespaces=NS)
            )
            self.assertEqual(
                ["following"], root.xpath("//tei:choice/tei:corr/text()", namespaces=NS)
            )

    def test_canonical_core_excludes_documentary_prefix_and_coda(self):
        from unittest.mock import MagicMock

        from opensiddur.exporter.external_compiler import ExternalCompilerProcessor
        from opensiddur.exporter.linear import LinearData
        from opensiddur.exporter.refdb import find_end_of_mapping
        from opensiddur.importer.marmorstein_yom_kippur_day.musaf_opening import (
            source_witness,
        )

        context = ROOT_URN + "/synthetic_work"
        main = context + "/canonical_core"
        parts = [context + "/part_" + str(i) for i in range(4)]
        unit = {
            "stem": "example",
            "urn": context,
            "publication_context": context,
            "map_root": False,
            "title": {"he": "Test"},
            "poetry": {"he": True},
            "languages": {
                "he": [
                    {
                        "paragraph": i + 1,
                        "corresp": part,
                        "fragments": [{"scan": "s324", "text": text}],
                    }
                    for i, (part, text) in enumerate(
                        zip(parts, ["prefix", "first", "second", "coda"])
                    )
                ]
            },
            "canonical_scopes": {"he": [{"urn": main, "members": parts[1:3]}]},
        }
        root = source_witness(unit, "he")
        wrapper = root.xpath("//*[@corresp=$urn]", urn=main)[0]
        self.assertEqual(T + "lg", wrapper.tag)
        self.assertEqual(["first", "second"], " ".join(wrapper.itertext()).split())
        self.assertEqual(
            ["prefix", "first", "second", "coda"],
            " ".join(root.find(T + "text").itertext()).split(),
        )
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary) / PROJECTS["he"]
            directory.mkdir()
            (directory / "example.xml").write_bytes(etree.tostring(root))
            end, include_tail = find_end_of_mapping(wrapper)
            state = LinearData()
            state.xml_cache.base_path = Path(temporary)
            processor = ExternalCompilerProcessor(
                PROJECTS["he"],
                "example.xml",
                root.getroottree().getpath(wrapper),
                end,
                include_tail_after_end=include_tail,
                linear_data=state,
                reference_database=MagicMock(),
            )
            nodes = processor.process()
            actual = " ".join(
                "".join(node.itertext()) + (node.tail or "") for node in nodes
            ).split()
            self.assertEqual(["first", "second"], actual)
        bad = deepcopy(unit)
        bad["canonical_scopes"]["he"][0]["members"] = [parts[1], parts[3]]
        with self.assertRaisesRegex(ValueError, "skip intervening"):
            source_witness(bad, "he")

    def test_prose_core_uses_valid_division_structure_and_rejects_foreign_segments(
        self,
    ):
        from opensiddur.importer.marmorstein_yom_kippur_day.musaf_opening import (
            source_witness,
        )

        context = ROOT_URN + "/synthetic_prose_core"
        parts = [context + "/part_" + str(i) for i in range(4)]
        unit = {
            "stem": "example",
            "urn": context,
            "publication_context": context,
            "map_root": False,
            "title": {"he": "Test"},
            "languages": {
                "he": [
                    {
                        "paragraph": i + 1,
                        "corresp": part,
                        "fragments": [{"scan": "s324", "text": text}],
                    }
                    for i, (part, text) in enumerate(
                        zip(parts, ["prefix", "first", "second", "coda"])
                    )
                ]
            },
            "canonical_scopes": {
                "he": [{"urn": context + "/core", "members": parts[1:3]}]
            },
        }
        root = source_witness(unit, "he")
        wrapper = root.xpath("//*[@corresp=$urn]", urn=context + "/core")[0]
        self.assertEqual(T + "div", wrapper.tag)
        self.assertEqual(["first", "second"], " ".join(wrapper.itertext()).split())
        self.assertFalse(wrapper.getparent().findall(T + "p"))
        self.assertEqual(
            ["prefix", "first", "second", "coda"],
            " ".join(root.find(T + "text").itertext()).split(),
        )
        for poetry in [False, True]:
            bad = deepcopy(unit)
            bad["poetry"] = {"he": poetry}
            bad["languages"]["he"][0]["paragraph"] = 2
            bad["languages"]["he"][0]["reference_unit"] = "verse"
            with (
                self.subTest(poetry=poetry),
                self.assertRaisesRegex(ValueError, "extra source words"),
            ):
                source_witness(bad, "he")


class TestBibleProjections(unittest.TestCase):
    def test_full_and_partial_verse_contexts_bound_exact_words_across_paragraphs(self):
        from unittest.mock import MagicMock

        from opensiddur.exporter.external_compiler import ExternalCompilerProcessor
        from opensiddur.exporter.linear import LinearData
        from opensiddur.exporter.refdb import find_end_of_mapping
        from opensiddur.exporter.settings import load_settings
        from opensiddur.importer.marmorstein_yom_kippur_day.musaf_opening import (
            source_witness,
        )

        for suffix, expected in [
            ("1", "verse"),
            ("1/a", "half-verse"),
            ("1/example", "verse-part"),
        ]:
            with (
                self.subTest(suffix=suffix),
                tempfile.TemporaryDirectory() as temporary,
            ):
                context = SERVICE_URN + "/synthetic_bible_projection"
                target = "urn:x-opensiddur:text:bible:psalms/1/" + suffix
                unit = {
                    "stem": "example",
                    "urn": context,
                    "publication_context": context,
                    "map_root": False,
                    "source_projection_only": True,
                    "projection_reference": target,
                    "title": {"he": "Projection"},
                    "languages": {
                        "he": [
                            {
                                "paragraph": 1,
                                "corresp": target,
                                "source": target,
                                "source_type": "quotation",
                                "fragments": [{"scan": "s1", "text": "first"}],
                            },
                            {
                                "paragraph": 2,
                                "source": target,
                                "source_type": "quotation",
                                "fragments": [{"scan": "s2", "text": "second"}],
                            },
                        ]
                    },
                }
                for wrong in ["source", "corresp"]:
                    bad = deepcopy(unit)
                    bad["languages"]["he"][1][wrong] = (
                        "urn:x-opensiddur:text:bible:psalms/2/1"
                    )
                    with self.assertRaisesRegex(ValueError, "continuations"):
                        source_witness(bad, "he")
                root = source_witness(unit, "he")
                marker = root.xpath(
                    "//tei:milestone[@corresp=$urn]", namespaces=NS, urn=target
                )[0]
                self.assertEqual(expected, marker.get("unit"))
                chapter = root.xpath(
                    "//tei:milestone[@unit='chapter'][@corresp]", namespaces=NS
                )[0]
                self.assertEqual(
                    "urn:x-opensiddur:text:bible:psalms/1", chapter.get("source")
                )
                self.assertEqual(context + "/chapter_context", chapter.get("corresp"))
                if expected != "verse":
                    verse = marker.getprevious()
                    self.assertEqual("verse", verse.get("unit"))
                    self.assertEqual(
                        "urn:x-opensiddur:text:bible:psalms/1/1", verse.get("source")
                    )
                directory = Path(temporary) / PROJECTS["he"]
                directory.mkdir()
                (directory / "example.xml").write_bytes(etree.tostring(root))
                settings = Path(temporary) / "settings.yaml"
                settings.write_text(
                    "book:\n  project: "
                    + PROJECTS["he"]
                    + "\n  file_name: example.xml\n",
                    encoding="utf-8",
                )
                state = LinearData()
                load_settings(
                    settings, linear_data=state, project_directory=Path(temporary)
                )
                end, tail = find_end_of_mapping(marker)
                compiled = ExternalCompilerProcessor(
                    PROJECTS["he"],
                    "example.xml",
                    root.getroottree().getpath(marker),
                    end,
                    include_tail_after_end=tail,
                    linear_data=state,
                    reference_database=MagicMock(),
                ).process()
                words = " ".join(
                    "".join(node.itertext()) + (node.tail or "") for node in compiled
                ).split()
                self.assertEqual(["first", "second"], words)
                self.assertTrue(
                    any(node.tag == T + "pb" for node in compiled[0].iter())
                )


class TestWitnessConditionalDelimiters(unittest.TestCase):
    def test_source_and_service_keep_only_the_printed_witness_delimiters(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.musaf_opening import (
            service_document,
            source_witness,
        )

        context = SERVICE_URN + "/synthetic_marked_passage"
        condition = [
            {"type": "opensiddur:holiday-aggregate", "features": {"shabbat": True}}
        ]
        unit = {
            "stem": "example",
            "urn": context,
            "publication_context": context,
            "map_root": False,
            "title": {"he": "Test", "en": "Test"},
            "conditions": condition,
            "marked_languages": ["he"],
            "languages": {
                lang: [
                    {
                        "paragraph": 1,
                        "corresp": context + "/" + lang,
                        "fragments": [{"scan": "s1", "text": "words"}],
                    }
                ]
                for lang in ["he", "en"]
            },
        }
        recipe = {
            "title": {"he": "Test", "en": "Test"},
            "units": [unit],
            "order": [
                {
                    "key": "example",
                    "witnesses": ["he", "en"],
                    "conditions": condition,
                    "marked_languages": ["he"],
                    "prose_range": True,
                    "ranges": [
                        {
                            "target": context + "/he",
                            "alignment_corresp": context + "/alignment",
                            "witnesses": ["he", "en"],
                            "parts": [
                                {"target": context + "/" + lang, "witnesses": [lang]}
                                for lang in ["he", "en"]
                            ],
                        }
                    ],
                }
            ],
        }
        original = deepcopy(recipe)
        for lang in ["he", "en"]:
            for rendered in [
                source_witness(unit, lang),
                service_document(recipe, lang),
            ]:
                conditions = rendered.xpath("//j:conditional", namespaces=NS)
                self.assertEqual(1, len(conditions))
                self.assertEqual(
                    "marked" if lang == "he" else None, conditions[0].get("type")
                )
        self.assertEqual(original, recipe)
        bad = deepcopy(recipe)
        bad["order"][0]["marked_languages"] = "he"
        with self.assertRaisesRegex(ValueError, "witness languages"):
            service_document(bad, "he")
        bad_unit = deepcopy(unit)
        bad_unit["marked_languages"] = ["unknown"]
        with self.assertRaisesRegex(ValueError, "witness languages"):
            source_witness(bad_unit, "he")


class TestStanzaEntryMetadata(unittest.TestCase):
    def test_stanza_stops_before_next_page_and_conditional_entry(self):
        from unittest.mock import MagicMock

        from opensiddur.exporter.external_compiler import ExternalCompilerProcessor
        from opensiddur.exporter.linear import LinearData
        from opensiddur.exporter.refdb import find_end_of_mapping
        from opensiddur.exporter.settings import load_settings
        from opensiddur.importer.marmorstein_yom_kippur_day.musaf_opening import (
            source_witness,
        )

        context = SERVICE_URN + "/synthetic_page_boundary"
        first, second, stanza = [
            context + "/" + x for x in ["first", "second", "stanza"]
        ]
        unit = {
            "stem": "example",
            "urn": context,
            "publication_context": context,
            "map_root": False,
            "title": {"he": "Boundary"},
            "languages": {
                "he": [
                    {
                        "paragraph": 1,
                        "corresp": first,
                        "fragments": [{"scan": "s1", "text": "first"}],
                    },
                    {
                        "paragraph": 2,
                        "corresp": second,
                        "conditions": [
                            {
                                "type": "opensiddur:holiday-aggregate",
                                "features": {"shabbat": True},
                            }
                        ],
                        "fragments": [{"scan": "s2", "text": "second"}],
                    },
                ]
            },
            "reference_groups": {"he": [{"corresp": stanza, "members": [first]}]},
        }
        root = source_witness(unit, "he")
        marker = root.xpath(
            "//tei:milestone[@corresp=$urn]", namespaces=NS, urn=stanza
        )[0]
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary) / PROJECTS["he"]
            directory.mkdir()
            (directory / "example.xml").write_bytes(etree.tostring(root))
            settings = Path(temporary) / "settings.yaml"
            settings.write_text(
                "book:\n  project: " + PROJECTS["he"] + "\n  file_name: example.xml\n",
                encoding="utf-8",
            )
            state = LinearData()
            load_settings(
                settings, linear_data=state, project_directory=Path(temporary)
            )
            end, tail = find_end_of_mapping(marker)
            compiled = ExternalCompilerProcessor(
                PROJECTS["he"],
                "example.xml",
                root.getroottree().getpath(marker),
                end,
                include_tail_after_end=tail,
                linear_data=state,
                reference_database=MagicMock(),
            ).process()
            text = " ".join(
                "".join(node.itertext()) + (node.tail or "") for node in compiled
            ).split()
            self.assertEqual(["first"], text)
            pages = [
                node.get("facs") for item in compiled for node in item.iter(T + "pb")
            ]
            self.assertTrue(pages)
            self.assertEqual(
                {
                    "https://archive.org/download/mahzor-lyom-kipur-jenny-marmorstein-1965/page/n0.jpg"
                },
                set(pages),
            )


class TestDirectRoleParagraphs(unittest.TestCase):
    def test_untranslated_single_call_keeps_role_on_the_paragraph(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.musaf_opening import (
            service_document,
        )

        context = SERVICE_URN + "/synthetic_untranslated"
        role = "urn:x-opensiddur:instruction:role/congregation"
        recipe = {
            "title": {"he": "Test"},
            "units": [
                {
                    "stem": "example",
                    "urn": context,
                    "title": {"he": "Test"},
                    "languages": {"he": [{"fragments": [{"text": "words"}]}]},
                }
            ],
            "order": [
                {
                    "key": "example",
                    "witnesses": ["he"],
                    "prose_range": True,
                    "ranges": [
                        {
                            "target": context,
                            "alignment_corresp": context + "/alignment",
                            "witnesses": ["he"],
                            "parts": [
                                {"target": context, "witnesses": ["he"], "role": role}
                            ],
                        }
                    ],
                }
            ],
        }
        root = service_document(recipe, "he")
        paragraphs = root.xpath(
            "//tei:p[@ana=$role][j:transclude]", namespaces=NS, role=role
        )
        self.assertEqual(1, len(paragraphs))
        self.assertFalse(paragraphs[0].findall(T + "seg"))
        two = deepcopy(recipe)
        part = deepcopy(two["order"][0]["ranges"][0]["parts"][0])
        part["target"] += "/second"
        two["order"][0]["ranges"][0]["parts"].append(part)
        root = service_document(two, "he")
        self.assertEqual(
            2, len(root.xpath("//tei:p/tei:seg[@ana]/j:transclude", namespaces=NS))
        )

    def test_existing_call_punctuation_is_not_dropped_and_whitespace_survives(self):
        from opensiddur.importer.marmorstein_yom_kippur_day import musaf_opening

        for tail in [" Printed punctuation.", " "]:
            with self.subTest(tail=tail):
                root = etree.fromstring(
                    '<tei:TEI xmlns:tei="http://www.tei-c.org/ns/1.0" xmlns:j="http://jewishliturgy.org/ns/jlptei/2"><tei:text><tei:body><tei:p><tei:seg ana="role"><j:transclude target="example"/></tei:seg></tei:p></tei:body></tei:text></tei:TEI>'
                )
                wrapper = root.find(".//" + T + "seg")
                wrapper[0].tail = tail
                wrapper.tail = "\n"
                original = "".join(root.itertext())
                with patch.object(musaf_opening, "render_service", return_value=root):
                    actual = musaf_opening.service_document({"order": []}, "he")
                self.assertEqual(original, "".join(actual.itertext()))
                self.assertEqual(
                    bool(tail.strip()), bool(actual.findall(".//" + T + "seg"))
                )
