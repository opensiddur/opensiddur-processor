"""Synthetic authenticated title-cleanup transactions."""

import hashlib
import io
import json
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from lxml import etree

from opensiddur.importer.marmorstein_yom_kippur_day import titles
from opensiddur.importer.util import (
    divine_name_context_data,
    divine_name_title_context_data,
)
from opensiddur.importer.util.divine_names import unwrap_rejected_titles


class TitleReplayTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        base = Path(temporary.name)
        self.source = base / "source"
        self.project = base / "project"
        relative = Path(titles.OWNED_PROJECTS[0]) / "synthetic.xml"
        self.target = self.project / relative
        self.target.parent.mkdir(parents=True)
        self.before = b'<TEI xmlns="http://www.tei-c.org/ns/1.0" xmlns:j="http://jewishliturgy.org/ns/jlptei/2" xml:lang="en"><text><body><p>we are Thy people and Thou art our <j:divineName>King</j:divineName>.</p></body></text></TEI>'
        from opensiddur.importer.scan.authoring import normalized_xml

        self.before = normalized_xml(etree.fromstring(self.before)).encode().strip()
        self.after = etree.fromstring(self.before)
        self.assertEqual(unwrap_rejected_titles(self.after), 1)
        self.target.write_bytes(self.before)
        self.manifest = self.source / titles.AMENDMENT
        self.manifest.parent.mkdir(parents=True)
        archive = self.manifest.with_name("cleanup_preimages.tar.gz")
        with tarfile.open(archive, "w:gz") as stream:
            member = tarfile.TarInfo(str(relative))
            member.size = len(self.before)
            stream.addfile(member, io.BytesIO(self.before))
        self.record = {
            "status": "reviewed_divine_title_cleanup",
            "preimages_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
            "documents": [
                {
                    "path": str(relative),
                    "before_c14n_sha256": titles._digest(etree.fromstring(self.before)),
                    "after_c14n_sha256": titles._digest(self.after),
                    "removed_wrappers": 1,
                }
            ],
        }
        for key, module in (
            ("positive_catalog_sha256", divine_name_context_data),
            ("rejected_catalog_sha256", divine_name_title_context_data),
        ):
            self.record[key] = hashlib.sha256(
                Path(module.__file__).read_bytes()
            ).hexdigest()
        self.save()
        validator = patch.object(titles, "validate", return_value=(True, []))
        validator.start()
        self.addCleanup(validator.stop)

    def save(self):
        self.manifest.write_text(json.dumps(self.record))

    def apply(self, **kwargs):
        return titles.amend_reviewed_titles(self.source, self.project, **kwargs)

    def test_forward_inverse_idempotence(self):
        self.assertEqual(self.apply(), 1)
        self.assertEqual(self.apply(), 0)
        self.assertEqual(
            titles._digest(etree.parse(str(self.target))), titles._digest(self.after)
        )
        self.assertEqual(self.apply(restore=True), 1)
        self.assertEqual(self.target.read_bytes().strip(), self.before)
        self.assertEqual(self.apply(restore=True), 0)
        self.assertEqual(self.apply(), 1)

    def test_stale_input_is_not_written(self):
        self.target.write_bytes(self.before.replace(b"people", b"children"))
        prior = self.target.read_bytes()
        with self.assertRaisesRegex(ValueError, "Unknown title cleanup preimage"):
            self.apply()
        self.assertEqual(self.target.read_bytes(), prior)

    def test_catalogs_and_archive_are_authenticated_before_restore(self):
        for key in (
            "positive_catalog_sha256",
            "rejected_catalog_sha256",
            "preimages_sha256",
        ):
            with self.subTest(key=key):
                saved = self.record[key]
                self.record[key] = "0" * 64
                self.save()
                with self.assertRaises(ValueError):
                    self.apply(restore=True)
                self.assertEqual(self.target.read_bytes(), self.before)
                self.record[key] = saved

    def test_result_hash_and_count_are_exact(self):
        for key, value in (("after_c14n_sha256", "0" * 64), ("removed_wrappers", 2)):
            with self.subTest(key=key):
                saved = self.record["documents"][0][key]
                self.record["documents"][0][key] = value
                self.save()
                with self.assertRaises(ValueError):
                    self.apply()
                self.assertEqual(self.target.read_bytes(), self.before)
                self.record["documents"][0][key] = saved

    def test_unmanifested_wrapper_blocks_all_writes(self):
        other = self.target.with_name("unexpected.xml")
        other.write_bytes(self.before)
        with self.assertRaisesRegex(ValueError, "Unreviewed remaining"):
            self.apply()
        self.assertEqual(self.target.read_bytes(), self.before)
        self.assertEqual(other.read_bytes(), self.before)

    def test_missing_contract_does_not_enable_compatibility(self):
        self.manifest.unlink()
        self.assertEqual(self.apply(), 0)
        self.assertEqual(self.target.read_bytes(), self.before)

    def test_missing_file_allowed_only_during_fresh_restore(self):
        self.target.unlink()
        self.assertEqual(self.apply(restore=True), 0)
        with self.assertRaises(OSError):
            self.apply()
