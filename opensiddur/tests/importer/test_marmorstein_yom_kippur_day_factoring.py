"""Reviewed structural amendments run after replay and fail before any write."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from lxml import etree

from opensiddur.importer.heidenheim_1965.factoring import factor_whole_blocks
from opensiddur.importer.marmorstein_yom_kippur_day import PROJECTS
from opensiddur.importer.marmorstein_yom_kippur_day.factoring import (
    AMENDMENT,
    COMPOSITION_FACTORS,
    SCRIPTURE_FACTORS,
    apply_reviewed_factors,
)
from opensiddur.importer.scan.authoring import normalized_xml
from opensiddur.tests.importer.heidenheim_1965 import test_factoring as fixtures

MODULE = "opensiddur.importer.marmorstein_yom_kippur_day.factoring"


class ReviewedFactoringTests(unittest.TestCase):
    def fixture(self, base):
        source, projects = base / "source", base / "project"
        source.mkdir()
        projects.mkdir()
        documents, specification = fixtures.FactoringTests().fixture()
        owned = []
        for path, root in documents:
            language = root.get("{http://www.w3.org/XML/1998/namespace}lang")
            project = PROJECTS[language]
            for node in root.iter():
                if node.get("target"):
                    node.set(
                        "target", node.get("target").replace(path.parent.name, project)
                    )
            new_path = Path(project) / path.name
            destination = projects / new_path
            destination.parent.mkdir(exist_ok=True)
            destination.write_bytes(etree.tostring(root))
            owned.append((new_path, root))
            kind = "providers" if path.name == "words.xml" else "callers"
            specification[kind][language] = {
                "path": str(new_path),
                "before_c14n_sha256": fixtures.digest(root),
            }
        changed, _ = factor_whole_blocks(owned, specification)
        record = {
            "status": "reviewed_canonical_factoring",
            "transactions": [specification],
            "after_c14n_sha256": {
                str(path): hashlib.sha256(
                    etree.tostring(
                        etree.fromstring(normalized_xml(root).encode()), method="c14n"
                    )
                ).hexdigest()
                for path, root in changed
            },
        }
        manifest = source / AMENDMENT
        manifest.parent.mkdir(parents=True)
        manifest.write_text(json.dumps(record))
        return source, projects, record

    def test_no_manifest_keeps_older_source_sets_unchanged(self):
        with tempfile.TemporaryDirectory() as directory:
            for manifest in (AMENDMENT, SCRIPTURE_FACTORS, COMPOSITION_FACTORS):
                with self.subTest(manifest=manifest):
                    self.assertEqual(
                        apply_reviewed_factors(
                            Path(directory),
                            Path("absent"),
                            Path("absent"),
                            manifest=manifest,
                        ),
                        0,
                    )

    def test_unrecognized_manifest_cannot_select_an_arbitrary_authoring_file(self):
        with self.assertRaisesRegex(ValueError, "Unsupported factoring authoring"):
            apply_reviewed_factors(
                Path("absent"),
                Path("absent"),
                Path("absent"),
                manifest=Path("../arbitrary.json"),
            )

    def test_real_factor_and_writer_match_all_reviewed_final_images(self):
        with tempfile.TemporaryDirectory() as directory:
            source, projects, record = self.fixture(Path(directory))
            with patch(MODULE + ".validate", return_value=(True, [])):
                self.assertEqual(apply_reviewed_factors(source, projects, projects), 4)
            for path, expected in record["after_c14n_sha256"].items():
                root = etree.parse(str(projects / path)).getroot()
                self.assertEqual(fixtures.digest(root), expected)

    def test_late_compositions_use_the_same_semantic_dispatcher_and_writer(self):
        with tempfile.TemporaryDirectory() as directory:
            source, projects, record = self.fixture(Path(directory))
            (source / AMENDMENT).rename(source / COMPOSITION_FACTORS)
            with patch(MODULE + ".validate", return_value=(True, [])):
                self.assertEqual(
                    apply_reviewed_factors(
                        source, projects, projects, manifest=COMPOSITION_FACTORS
                    ),
                    4,
                )
            for path, expected in record["after_c14n_sha256"].items():
                self.assertEqual(
                    fixtures.digest(etree.parse(str(projects / path)).getroot()),
                    expected,
                )

    def test_unrelated_incoming_reference_writes_nothing(self):
        with tempfile.TemporaryDirectory() as directory:
            source, projects, record = self.fixture(Path(directory))
            other = projects / "other"
            other.mkdir()
            target = record["transactions"][0]["parts"][0]["source"]
            (other / "incoming.xml").write_text(f'<ptr target="{target}"/>')
            before = {p: p.read_bytes() for p in projects.glob("*/*.xml")}
            with (
                patch(MODULE + ".write_documents") as writer,
                self.assertRaises(ValueError),
            ):
                apply_reviewed_factors(source, projects, projects)
            writer.assert_not_called()
            self.assertEqual(
                {p: p.read_bytes() for p in projects.glob("*/*.xml")}, before
            )

    def test_shared_index_cannot_be_amended_by_a_factoring_manifest(self):
        with tempfile.TemporaryDirectory() as directory:
            source, projects, record = self.fixture(Path(directory))
            record["transactions"][0]["providers"]["he"]["path"] = (
                PROJECTS["he"] + "/index.xml"
            )
            (source / AMENDMENT).write_text(json.dumps(record))
            with self.assertRaisesRegex(ValueError, "owned non-index"):
                apply_reviewed_factors(source, projects, projects)

    def test_new_provider_cannot_replace_shared_index_as_source_occurrence(self):
        with tempfile.TemporaryDirectory() as directory:
            source, projects, record = self.fixture(Path(directory))
            binding = record["transactions"][0]["providers"]["he"]
            binding["source_path"] = PROJECTS["he"] + "/index.xml"
            (source / AMENDMENT).write_text(json.dumps(record))
            with self.assertRaisesRegex(ValueError, "owned non-index"):
                apply_reviewed_factors(source, projects, projects)

    def test_linked_foreign_project_is_checked_for_incoming_references(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            source, projects, record = self.fixture(base)
            corpus, foreign = base / "corpus", base / "foreign"
            corpus.mkdir()
            foreign.mkdir()
            (corpus / "linked_project").symlink_to(foreign, target_is_directory=True)
            target = record["transactions"][0]["parts"][0]["source"]
            (foreign / "incoming.xml").write_text(f'<ptr copyOf="{target}"/>')
            before = {p: p.read_bytes() for p in projects.glob("*/*.xml")}
            with (
                patch(MODULE + ".write_documents") as writer,
                self.assertRaisesRegex(ValueError, "incoming retired reference"),
            ):
                apply_reviewed_factors(source, projects, corpus)
            writer.assert_not_called()
            self.assertEqual(
                {p: p.read_bytes() for p in projects.glob("*/*.xml")}, before
            )


class FactoredOwnershipTests(unittest.TestCase):
    def test_only_explicitly_managed_new_provider_is_admitted(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.factoring import (
            include_factored_outputs,
        )
        from opensiddur.importer.marmorstein_yom_kippur_day.roundtrip import (
            OWNED_PROJECTS,
        )

        old = Path(OWNED_PROJECTS[0]) / "occurrence.xml"
        new = Path(OWNED_PROJECTS[0]) / "provider.xml"
        for managed in (None, [str(old)]):
            generated = {old}
            with self.assertRaises(ValueError):
                include_factored_outputs(generated, {old, new}, managed)
            self.assertEqual(generated, {old})
        generated = {old}
        include_factored_outputs(
            generated, {old, new}, [str(old), str(new), str(old.parent / "index.xml")]
        )
        self.assertEqual(generated, {old, new})
