"""Reviewed speaker metadata is replayed atomically after source generation."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from lxml import etree

from opensiddur.importer.marmorstein_yom_kippur_day.encoding import (
    amend_reviewed_captions,
)
from opensiddur.importer.marmorstein_yom_kippur_day.roundtrip import OWNED_PROJECTS
from opensiddur.importer.scan.authoring import normalized_xml


def digest(root):
    return hashlib.sha256(etree.tostring(root, method="c14n")).hexdigest()


class CaptionReplayTests(unittest.TestCase):
    def test_reviewed_manifest_applies_only_after_full_hash_and_serializer_checks(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            source = base / "source"
            projects = base / "project"
            relative = Path(OWNED_PROJECTS[0]) / "service.xml"
            target = projects / relative
            target.parent.mkdir(parents=True)
            root = etree.fromstring(
                normalized_xml(
                    etree.fromstring(
                        b'<TEI xmlns="http://www.tei-c.org/ns/1.0" xml:lang="he"><text><body><p><note type="instruction" corresp="urn:x-opensiddur:instruction:role/reader">Reader</note> present text</p></body></text></TEI>'
                    )
                ).encode()
            )
            target.write_bytes(etree.tostring(root))
            note = root.find(".//{http://www.tei-c.org/ns/1.0}note")
            record = {
                "path": str(relative),
                "before_c14n_sha256": digest(root),
                "bindings": [
                    {
                        "element": list(root.iter()).index(note),
                        "attribute": "type",
                        "before": "instruction",
                        "after": "description",
                    }
                ],
            }
            note.set("type", "description")
            record["after_c14n_sha256"] = digest(
                etree.fromstring(normalized_xml(root).encode())
            )
            manifest = (
                source
                / "encoding_amendments/urns_and_sources_20261214/speaker_captions.json"
            )
            manifest.parent.mkdir(parents=True)
            payload = {
                "status": "reviewed_speaker_caption_attributes",
                "documents": [record],
            }
            manifest.write_text(json.dumps(payload))
            with patch(
                "opensiddur.importer.marmorstein_yom_kippur_day.roundtrip.write_documents"
            ) as writer:
                self.assertEqual(amend_reviewed_captions(source, projects), 1)
                selected = writer.call_args.args[0][0][1]
                self.assertEqual(
                    selected.find(".//{http://www.tei-c.org/ns/1.0}note").get(
                        "corresp"
                    ),
                    "urn:x-opensiddur:instruction:role/reader",
                )
            record["after_c14n_sha256"] = "wrong"
            manifest.write_text(json.dumps(payload))
            original = target.read_bytes()
            with patch(
                "opensiddur.importer.marmorstein_yom_kippur_day.roundtrip.write_documents"
            ) as writer:
                with self.assertRaises(ValueError):
                    amend_reviewed_captions(source, projects)
                writer.assert_not_called()
            self.assertEqual(target.read_bytes(), original)
