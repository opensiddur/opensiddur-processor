"""Live attribution selectors preserve source corrections and reject misbinding."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from lxml import etree

from opensiddur.importer.marmorstein_yom_kippur_day import attributions
from opensiddur.importer.marmorstein_yom_kippur_day.roundtrip import OWNED_PROJECTS
from opensiddur.tests.importer.scan.metadata_fixtures import metadata_binding

T = "http://www.tei-c.org/ns/1.0"


class FinalAttributionTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.source = self.base / "source"
        self.projects = self.base / "project"
        self.relative = OWNED_PROJECTS[0] + "/synthetic.xml"
        self.target = self.projects / self.relative
        self.target.parent.mkdir(parents=True)
        self.target.write_text(
            f'<TEI xmlns="{T}"><text><body><p><seg type="prayer" source="urn:x-opensiddur:text:prayer:example">Invented words</seg></p></body></text></TEI>'
        )
        root = etree.parse(str(self.target)).getroot()
        node = root.find(f".//{{{T}}}seg")
        self.record = {
            "path": self.relative,
            "bindings": [
                {
                    "source": node.get("source"),
                    **metadata_binding(root, list(root.iter()).index(node)),
                }
            ],
        }
        self.manifest = self.source / attributions.AMENDMENT
        self.enterContext(
            patch.object(attributions, "validate", return_value=(True, []))
        )

    def write_manifest(self, records=None):
        self.manifest.parent.mkdir(parents=True, exist_ok=True)
        self.manifest.write_text(json.dumps({"documents": records or [self.record]}))

    def test_finalization_keeps_all_words(self):
        self.write_manifest()
        self.assertEqual(
            attributions.amend_final_attributions(self.source, self.projects), 1
        )
        root = etree.parse(str(self.target))
        self.assertEqual(
            " ".join("".join(root.getroot().itertext()).split()), "Invented words"
        )
        self.assertFalse(root.xpath("//*[@source]"))

    def test_no_configuration_is_a_noop(self):
        before = self.target.read_bytes()
        self.assertEqual(
            attributions.amend_final_attributions(self.source, self.projects), 0
        )
        self.assertEqual(self.target.read_bytes(), before)

    def test_current_reading_change_does_not_require_reapproving_old_hash(self):
        self.write_manifest()
        self.target.write_text(self.target.read_text().replace("Invented", "Corrected"))
        self.assertEqual(
            attributions.amend_final_attributions(self.source, self.projects), 1
        )
        self.assertIn("Corrected words", self.target.read_text())

    def test_missing_generated_source_fails_instead_of_restoring_old_xml(self):
        self.write_manifest()
        self.target.unlink()
        with self.assertRaises(OSError):
            attributions.amend_final_attributions(self.source, self.projects)

    def test_unowned_noncanonical_and_duplicate_paths_fail_before_writing(self):
        before = self.target.read_bytes()
        project, name = self.relative.split("/")
        for records in [
            [{**self.record, "path": "unrelated/text.xml"}],
            [self.record, {**self.record, "path": project + "/./" + name}],
            [self.record, self.record],
        ]:
            self.write_manifest(records)
            with self.assertRaises(ValueError):
                attributions.amend_final_attributions(self.source, self.projects)
            self.assertEqual(self.target.read_bytes(), before)

    def test_old_review_status_and_digests_do_not_control_current_decisions(self):
        self.record.update(before_c14n_sha256="stale", after_c14n_sha256="wrong")
        self.write_manifest()
        historical = (
            self.source
            / "encoding_amendments/urns_and_sources_20261214/identity_sources.json"
        )
        historical.parent.mkdir(parents=True)
        historical.write_text("not JSON")
        self.assertEqual(
            attributions.amend_final_attributions(self.source, self.projects), 1
        )
