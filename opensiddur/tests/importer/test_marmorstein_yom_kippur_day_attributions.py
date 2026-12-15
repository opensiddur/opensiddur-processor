"""Reviewed final metadata stays outside the original recipe association passes."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from lxml import etree

from opensiddur.importer.marmorstein_yom_kippur_day import attributions
from opensiddur.importer.scan.authoring import TEI


class FinalAttributionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.source = self.base / "source"
        self.projects = self.base / "project"
        self.relative = attributions.OWNED_PROJECTS[0] + "/synthetic.xml"
        self.target = self.projects / self.relative
        self.target.parent.mkdir(parents=True)
        self.target.write_text(
            f'<TEI xmlns="{TEI}"><text><body><p><seg type="prayer" '
            'source="urn:x-opensiddur:text:prayer:example">Invented words</seg>'
            "</p></body></text></TEI>\n"
        )
        root = etree.parse(str(self.target)).getroot()
        node = next(e for e in root.iter() if e.get("source"))
        binding = {
            "element": list(root.iter()).index(node),
            "source": node.get("source"),
        }
        before = hashlib.sha256(etree.tostring(root, method="c14n")).hexdigest()
        del node.attrib["source"]
        self.record = {
            "path": self.relative,
            "before_c14n_sha256": before,
            "after_c14n_sha256": hashlib.sha256(
                etree.tostring(root, method="c14n")
            ).hexdigest(),
            "bindings": [binding],
        }
        self.manifest = self.source / attributions.AMENDMENT

    def write_manifest(self, records=None, status="reviewed_identity_source_bindings"):
        self.manifest.parent.mkdir(parents=True, exist_ok=True)
        self.manifest.write_text(
            json.dumps({"status": status, "documents": records or [self.record]})
        )

    def test_full_finalization_and_restore_keep_all_words(self):
        self.write_manifest()
        self.assertEqual(
            attributions.amend_final_attributions(
                self.source, self.projects, restore=True
            ),
            0,
        )
        self.assertEqual(
            attributions.amend_final_attributions(self.source, self.projects), 1
        )
        root = etree.parse(str(self.target))
        self.assertEqual("".join(root.getroot().itertext()), "Invented words")
        self.assertFalse(root.xpath("//*[@source]"))
        self.assertEqual(
            attributions.amend_final_attributions(
                self.source, self.projects, restore=True
            ),
            1,
        )
        self.assertTrue(etree.parse(str(self.target)).xpath("//*[@source]"))
        self.assertEqual(
            attributions.amend_final_attributions(self.source, self.projects), 1
        )

    def test_old_source_without_amendment_is_unchanged(self):
        before = self.target.read_bytes()
        self.assertEqual(
            attributions.amend_final_attributions(self.source, self.projects), 0
        )
        self.assertEqual(self.target.read_bytes(), before)

    def test_unreviewed_and_unowned_bindings_fail(self):
        before = self.target.read_bytes()
        self.write_manifest(status="candidate")
        with self.assertRaisesRegex(ValueError, "not reviewed"):
            attributions.amend_final_attributions(self.source, self.projects)
        self.write_manifest([{**self.record, "path": "unrelated/synthetic.xml"}])
        with self.assertRaisesRegex(ValueError, "unowned"):
            attributions.amend_final_attributions(self.source, self.projects)
        self.assertEqual(self.target.read_bytes(), before)

    def test_changed_preimage_is_not_overwritten(self):
        self.write_manifest()
        self.target.write_text(self.target.read_text().replace("Invented", "Changed"))
        before = self.target.read_bytes()
        with self.assertRaisesRegex(ValueError, "Stale"):
            attributions.amend_final_attributions(
                self.source, self.projects, restore=True
            )
        self.assertEqual(self.target.read_bytes(), before)

    def test_fresh_replay_can_start_without_the_old_outputs(self):
        self.write_manifest()
        self.target.unlink()
        self.assertEqual(
            attributions.amend_final_attributions(
                self.source, self.projects, restore=True
            ),
            0,
        )
        with self.assertRaises(OSError):
            attributions.amend_final_attributions(self.source, self.projects)

    def test_noncanonical_and_duplicate_paths_are_rejected_before_writing(self):
        before = self.target.read_bytes()
        project, name = self.relative.split("/")
        for records in [
            [self.record, {**self.record, "path": project + "/./" + name}],
            [self.record, self.record],
        ]:
            with self.subTest(records=records):
                self.write_manifest(records)
                with self.assertRaises(ValueError):
                    attributions.amend_final_attributions(self.source, self.projects)
                self.assertEqual(self.target.read_bytes(), before)
