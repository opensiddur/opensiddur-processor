"""Current Name policy follows current text, independently of archived reviews."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from lxml import etree

from opensiddur.importer.marmorstein_yom_kippur_day import titles

T = "http://www.tei-c.org/ns/1.0"
J = "http://jewishliturgy.org/ns/jlptei/2"


class TitlePolicyTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.source = self.base / "source"
        self.project = self.base / "project"
        self.target = self.project / titles.OWNED_PROJECTS[1] / "synthetic.xml"
        self.target.parent.mkdir(parents=True)
        self.raw = f'<TEI xmlns="{T}" xmlns:j="{J}" xml:lang="en"><text><body><p>we are Thy people and Thou art our <j:divineName>King</j:divineName>.</p></body></text></TEI>'
        self.target.write_text(self.raw)
        self.enterContext(patch.object(titles, "validate", return_value=(True, [])))

    def apply(self):
        return titles.amend_reviewed_titles(
            self.source,
            self.project,
            generated=[
                p.relative_to(self.project) for p in self.target.parent.glob("*.xml")
            ],
        )

    def test_current_predicate_cleanup_is_idempotent_and_preserves_words(self):
        self.assertEqual(self.apply(), 1)
        root = etree.parse(str(self.target))
        self.assertFalse(root.xpath('//*[local-name()="divineName"]'))
        self.assertEqual(
            " ".join("".join(root.getroot().itertext()).split()),
            "we are Thy people and Thou art our King.",
        )
        self.assertEqual(self.apply(), 0)

    def test_current_wording_correction_does_not_need_an_old_receipt(self):
        self.target.write_text(
            self.raw.replace("<body>", "<body><p>Current corrected words.</p>")
        )
        self.assertEqual(self.apply(), 1)
        self.assertIn("Current corrected words.", self.target.read_text())

    def test_invalid_historical_review_artifacts_are_not_read(self):
        evidence = (
            self.source
            / "encoding_amendments/urns_and_sources_20261214/divine_title_policy"
        )
        evidence.mkdir(parents=True)
        (evidence / "cleanup.json").write_text("not JSON")
        (evidence / "cleanup_preimages.tar.gz").write_bytes(b"not a tar archive")
        self.assertEqual(self.apply(), 1)

    def test_late_malformed_current_tree_prevents_any_first_write(self):
        other = self.target.with_name("zzz.xml")
        other.write_text("<malformed")
        before = self.target.read_bytes()
        with self.assertRaises(etree.XMLSyntaxError):
            self.apply()
        self.assertEqual(self.target.read_bytes(), before)

    def test_missing_outputs_are_not_reconstructed_from_archived_xml(self):
        self.target.unlink()
        self.assertEqual(self.apply(), 0)
        self.assertFalse(self.target.exists())

    def test_unowned_project_is_not_changed(self):
        other = self.project / "unrelated" / "text.xml"
        other.parent.mkdir()
        other.write_text(self.raw)
        self.apply()
        self.assertEqual(other.read_text(), self.raw)

    def test_unmanaged_file_inside_owned_project_is_not_opened_or_changed(self):
        other = self.target.with_name("unmanaged.xml")
        other.write_text("not generated XML")
        self.assertEqual(
            titles.amend_reviewed_titles(
                self.source,
                self.project,
                generated=[self.target.relative_to(self.project)],
            ),
            1,
        )
        self.assertEqual(other.read_text(), "not generated XML")

    def test_actual_name_stays_marked(self):
        self.target.write_text(
            self.raw.replace(
                "we are Thy people and Thou art our <j:divineName>King</j:divineName>",
                "<j:divineName>Lord</j:divineName>",
            )
        )
        self.apply()
        self.assertEqual(
            etree.parse(str(self.target)).xpath(
                '//*[local-name()="divineName"]/text()'
            ),
            ["Lord"],
        )
