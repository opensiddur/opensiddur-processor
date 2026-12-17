"""Fresh replay drops only approved generated XML and protects other inputs."""

import hashlib
import tempfile
import unittest
from pathlib import Path

from lxml import etree

from opensiddur.importer.scan.roundtrip import (
    seed_managed_stage,
    verify_managed_stage,
)


class ManagedStageTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)
        self.current = self.base / "current"
        self.stage = self.base / "stage"
        self.project = self.current / "example"
        self.project.mkdir(parents=True)
        self.raw = b"<div><p>Accepted words</p></div>"
        (self.project / "words.xml").write_bytes(self.raw)
        (self.project / "unrelated.xml").write_text("<div>Keep this</div>")
        (self.project / "assets").mkdir()
        (self.project / "assets/font.bin").write_bytes(b"\x00\xff")
        self.managed = ["example/words.xml"]
        self.accepted = {
            "example/words.xml": [
                hashlib.sha256(
                    etree.tostring(etree.fromstring(self.raw), method="c14n")
                ).hexdigest()
            ]
        }

    def seed(self, **kwargs):
        return seed_managed_stage(
            self.current,
            self.stage,
            ["example"],
            kwargs.pop("managed", self.managed),
            **kwargs,
        )

    def test_fresh_source_and_rebuild_of_relocated_output_have_no_stale_body(self):
        seed = self.seed()
        self.assertFalse((self.stage / "example/words.xml").exists())
        self.assertEqual(seed.original_xml["example", "words.xml"], self.raw)
        self.assertEqual(
            (self.stage / "example/assets/font.bin").read_bytes(), b"\x00\xff"
        )
        self.assertTrue((self.stage / "example/unrelated.xml").exists())
        (self.stage / "example/words.xml").write_text("<div>New canonical home</div>")
        verify_managed_stage(seed, self.stage, [Path(self.managed[0])])
        self.assertEqual((self.project / "words.xml").read_bytes(), self.raw)

    def test_current_destination_edits_are_captured_without_old_review_hashes(self):
        current = b"<div>Current corrected words</div>"
        (self.project / "words.xml").write_bytes(current)
        seed = self.seed()
        self.assertEqual(seed.original_xml["example", "words.xml"], current)
        self.assertFalse((self.stage / "example/words.xml").exists())

    def test_unmanaged_edit_or_deletion_blocks_promotion(self):
        seed = self.seed()
        protected = self.stage / "example/unrelated.xml"
        original = protected.read_bytes()
        for change in ("edit", "delete"):
            with self.subTest(change=change):
                protected.write_bytes(original)
                if change == "edit":
                    protected.write_text("<div>Changed</div>")
                else:
                    protected.unlink()
                with self.assertRaisesRegex(ValueError, "unmanaged input"):
                    verify_managed_stage(seed, self.stage, [])

    def test_missing_or_extra_generated_ownership_fails(self):
        seed = self.seed()
        for generated in ([], [Path("example/new.xml")]):
            (self.stage / "example/new.xml").write_text("<div/>")
            with self.subTest(generated=generated):
                with self.assertRaisesRegex(ValueError, "ownership differs"):
                    verify_managed_stage(seed, self.stage, generated)

    def test_unrecorded_xml_cannot_bypass_validating_writer_ownership(self):
        seed = self.seed()
        (self.stage / "example/words.xml").write_bytes(self.raw)
        (self.stage / "example/unreviewed.xml").write_text("<div>Not recorded</div>")
        with self.assertRaisesRegex(ValueError, "unrecorded or missing XML"):
            verify_managed_stage(seed, self.stage, [Path(self.managed[0])])

    def test_bad_and_duplicate_owned_paths_fail_before_stage_creation(self):
        for managed in (
            ["example/../escape.xml"],
            ["example//words.xml"],
            ["other/words.xml"],
            ["example/words.xml", "example/words.xml"],
        ):
            with self.subTest(managed=managed), self.assertRaises(ValueError):
                self.seed(managed=managed)
            self.assertFalse(self.stage.exists())


if __name__ == "__main__":
    unittest.main()
