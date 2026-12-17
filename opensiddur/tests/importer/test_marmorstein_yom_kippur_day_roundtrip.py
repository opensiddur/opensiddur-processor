"""Synthetic regressions for published roles and consolidated-stage roundtrips."""

import argparse
import contextlib
import importlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from lxml import etree

from opensiddur.importer.marmorstein_yom_kippur_day import (
    BOOK,
    PROJECTS,
    encoding,
    roundtrip,
)
from opensiddur.importer.scan.authoring import ROLE, TEI, element, normalized_xml


def paragraph(text):
    node = etree.Element("{" + TEI + "}p", nsmap={"tei": TEI})
    node.text = text
    return node


class TestPublishedRoles(unittest.TestCase):
    def test_remove_spoken_roles_preserves_other_analysis_and_prayer_identity(self):
        root = paragraph("First words ")
        note = element(
            root, "note", "Reader", type="description", corresp=ROLE + "reader"
        )
        words = element(
            root,
            "seg",
            "prayer words",
            ana=ROLE + "reader" + " urn:analysis:other",
            corresp="urn:prayer:example",
        )
        before = "".join(root.itertext())
        with patch.object(encoding, "normalize_names", side_effect=lambda docs: docs):
            encoding.normalize_document_names([(Path("sample.xml"), root)])
        self.assertEqual("".join(root.itertext()), before)
        self.assertEqual(note.get("corresp"), ROLE + "reader")
        self.assertEqual(words.get("ana"), "urn:analysis:other")
        self.assertEqual(words.get("corresp"), "urn:prayer:example")

    def test_local_caption_does_not_acquire_a_shared_role_identity(self):
        root = paragraph("")
        note = element(
            root,
            "note",
            "A local caption",
            type="description",
            ana=ROLE + "congregation",
        )
        with patch.object(encoding, "normalize_names", side_effect=lambda docs: docs):
            encoding.normalize_document_names([(Path("sample.xml"), root)])
        self.assertIsNone(note.get("corresp"))
        self.assertIsNone(note.get("ana"))
        self.assertEqual(note.text, "A local caption")

    def test_conflicting_caption_identity_is_refused(self):
        root = paragraph("")
        element(
            root,
            "note",
            "Reader",
            type="description",
            ana=ROLE + "reader",
            corresp=ROLE + "congregation",
        )
        with patch.object(encoding, "normalize_names", side_effect=lambda docs: docs):
            with self.assertRaisesRegex(ValueError, "Conflicting"):
                encoding.normalize_document_names([(Path("sample.xml"), root)])


class TestConsolidatedRoundtrip(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.projects = self.base / "project"
        self.project = PROJECTS["he"]
        self.target = self.projects / self.project / "sample.xml"
        self.target.parent.mkdir(parents=True)
        self.target.write_text(normalized_xml(paragraph("Final words")))
        self.args = argparse.Namespace(
            source_root=self.base / "sources",
            project_directory=self.projects,
            diff=False,
        )

    def replay(self, argv):
        destination = (
            Path(argv[argv.index("--project-directory") + 1])
            / self.project
            / "sample.xml"
        )
        # A later recipe amends this same earlier-stage service provider.
        for text in ["Intermediate words", "Final words"]:
            roundtrip.write_documents(
                [(destination, paragraph(text))], validator=lambda _: (True, [])
            )
        return 0

    def test_final_amendment_is_compared_and_committed_input_is_never_written(self):
        before = self.target.read_bytes()
        with (
            patch(
                "opensiddur.importer.marmorstein_yom_kippur_day.build.main",
                side_effect=self.replay,
            ),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(roundtrip.check_pipeline(self.args, label="synthetic"), 0)
        self.assertEqual(self.target.read_bytes(), before)

    def test_check_preserves_current_foreign_corpus_without_claiming_ownership(self):
        foreign = self.base / "foreign"
        foreign.mkdir()
        dependency = foreign / "reference.xml"
        dependency.write_text("<reference>Current canonical dependency</reference>")
        (self.projects / "reference-project").symlink_to(
            foreign, target_is_directory=True
        )

        def replay(argv):
            staged = Path(argv[argv.index("--project-directory") + 1])
            linked = staged / "reference-project"
            self.assertTrue(linked.is_symlink())
            self.assertEqual(
                (linked / "reference.xml").read_bytes(), dependency.read_bytes()
            )
            return self.replay(argv)

        with (
            patch(
                "opensiddur.importer.marmorstein_yom_kippur_day.build.main",
                side_effect=replay,
            ),
            patch.object(
                roundtrip.roundtrip, "check", wraps=roundtrip.roundtrip.check
            ) as checker,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(roundtrip.check_pipeline(self.args, label="synthetic"), 0)
        outputs = checker.call_args.args[0]
        self.assertEqual([path for path, _ in outputs], [self.target])
        self.assertEqual(
            dependency.read_text(),
            "<reference>Current canonical dependency</reference>",
        )

    def test_changed_committed_words_fail_and_diff_is_read_only(self):
        self.target.write_text(normalized_xml(paragraph("Corrupt words")))
        before = self.target.read_bytes()
        self.args.diff = True
        output = io.StringIO()
        with (
            patch(
                "opensiddur.importer.marmorstein_yom_kippur_day.build.main",
                side_effect=self.replay,
            ),
            contextlib.redirect_stdout(output),
        ):
            self.assertEqual(roundtrip.check_pipeline(self.args, label="synthetic"), 1)
        self.assertIn("Corrupt words", output.getvalue())
        self.assertIn("Final words", output.getvalue())
        self.assertEqual(self.target.read_bytes(), before)

    def test_copied_files_without_generated_outputs_cannot_pass(self):
        with patch(
            "opensiddur.importer.marmorstein_yom_kippur_day.build.main", return_value=0
        ):
            with self.assertRaisesRegex(ValueError, "no owned"):
                roundtrip.check_pipeline(self.args, label="synthetic")

    def test_copied_but_unwritten_settings_are_not_reported_as_generated(self):
        path = self.base / "settings" / self.project / "unrelated.yaml"
        path.parent.mkdir(parents=True)
        path.write_text("an input, not a generated file")
        with (
            patch(
                "opensiddur.importer.marmorstein_yom_kippur_day.build.main",
                side_effect=self.replay,
            ),
            patch.object(
                roundtrip.roundtrip, "check", wraps=roundtrip.roundtrip.check
            ) as checker,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(roundtrip.check_pipeline(self.args, label="synthetic"), 0)
        self.assertEqual(checker.call_args.kwargs["files"], [])

    def test_tracked_settings_difference_and_missing_file_fail_read_only(self):
        path = self.base / "settings" / self.project / "profile.yaml"

        def replay(argv):
            self.replay(argv)
            staged = Path(argv[argv.index("--project-directory") + 1]).parent
            roundtrip.write_settings(
                staged / "settings" / self.project / "profile.yaml", "expected settings"
            )
            return 0

        for present in [False, True]:
            if present:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("different settings")
            with (
                self.subTest(present=present),
                patch(
                    "opensiddur.importer.marmorstein_yom_kippur_day.build.main",
                    side_effect=replay,
                ),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                self.assertEqual(
                    roundtrip.check_pipeline(self.args, label="synthetic"), 1
                )
            self.assertEqual(
                path.read_text() if present else path.exists(),
                "different settings" if present else False,
            )

    def test_removed_intermediate_is_reported_obsolete_without_writing_input(self):
        obsolete = self.target.parent / "empty_service.xml"
        obsolete.write_text(normalized_xml(paragraph("")))
        unrelated = self.target.parent / "unrelated.xml"
        unrelated.write_text(normalized_xml(paragraph("Genuine English")))
        before = {p: p.read_bytes() for p in self.projects.rglob("*.xml")}

        def replay(argv):
            self.replay(argv)
            directory = Path(argv[argv.index("--project-directory") + 1]) / self.project
            # Earlier stages can write an empty counterpart before a later stage
            # discovers that it has no translated content and removes it.
            roundtrip.write_documents(
                [(directory / obsolete.name, paragraph(""))],
                validator=lambda _: (True, []),
            )
            roundtrip.write_documents(
                [],
                obsolete_paths=[directory / obsolete.name],
                validator=lambda _: (True, []),
            )
            return 0

        with (
            patch(
                "opensiddur.importer.marmorstein_yom_kippur_day.build.main",
                side_effect=replay,
            ),
            patch.object(
                roundtrip.roundtrip, "check", wraps=roundtrip.roundtrip.check
            ) as checker,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(1, roundtrip.check_pipeline(self.args, label="synthetic"))
        self.assertEqual([obsolete], checker.call_args.kwargs["obsolete"])
        self.assertEqual([self.target], [path for path, _ in checker.call_args.args[0]])
        self.assertEqual(
            before, {p: p.read_bytes() for p in self.projects.rglob("*.xml")}
        )

    def test_diff_without_check_stops_before_building(self):
        with patch(
            "opensiddur.importer.marmorstein_yom_kippur_day.build.main"
        ) as builder:

            @roundtrip.stage_cli
            def unused(argv=None):
                raise AssertionError("Must not build")

            with (
                contextlib.redirect_stderr(io.StringIO()),
                self.assertRaises(SystemExit) as caught,
            ):
                unused(["--diff"])
            self.assertEqual(caught.exception.code, 2)
            builder.assert_not_called()

    def test_old_amendment_presence_does_not_change_stage_dispatch(self):
        amendment = (
            self.args.source_root
            / BOOK
            / "encoding_amendments/urns_and_sources_20261214/identity_sources.json"
        )
        amendment.parent.mkdir(parents=True)
        amendment.write_text("not JSON")
        called = []

        @roundtrip.stage_cli
        def synthetic_stage(argv=None):
            called.append(True)
            return 9

        arguments = ["--source-root", str(self.args.source_root)]
        self.assertEqual(synthetic_stage(arguments), 9)
        amendment.unlink()
        self.assertEqual(synthetic_stage(arguments), 9)
        self.assertEqual(called, [True, True])

    def test_every_xml_stage_uses_the_shared_check_interface(self):
        stages = [
            "build",
            "morning",
            "pesuqei",
            "continuation",
            "repetition",
            "repetition_before_selichot",
            "selichot_opening",
            "shacharit_close",
            "musaf_opening",
            "musaf_continuation",
            "musaf_selichot",
        ]
        for name in stages:
            module = importlib.import_module(
                "opensiddur.importer.marmorstein_yom_kippur_day." + name
            )
            batch = getattr(module, "BATCH", None)
            if batch:
                recipe = self.args.source_root / BOOK / batch / "encoding_recipe.json"
                recipe.parent.mkdir(parents=True, exist_ok=True)
                recipe.write_text("{}")
            with (
                self.subTest(stage=name),
                patch.object(roundtrip, "check_pipeline", return_value=7) as checker,
            ):
                self.assertEqual(
                    module.main(
                        [
                            "--source-root",
                            str(self.args.source_root),
                            "--project-directory",
                            str(self.projects),
                            "--check",
                            "--diff",
                        ]
                    ),
                    7,
                )
                self.assertTrue(checker.call_args.args[0].diff)
