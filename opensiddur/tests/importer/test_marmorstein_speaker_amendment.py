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
    amend_reviewed_structural_references,
)
from opensiddur.importer.marmorstein_yom_kippur_day.roundtrip import OWNED_PROJECTS
from opensiddur.importer.scan.authoring import normalized_xml
from opensiddur.tests.importer.scan.metadata_fixtures import metadata_binding


def digest(root):
    return hashlib.sha256(etree.tostring(root, method="c14n")).hexdigest()


class CaptionReplayTests(unittest.TestCase):
    def test_only_structural_amendment_may_update_an_owned_index(self):
        old = "urn:x-opensiddur:text:siddur:yom_kippur/maariv"
        new = "urn:x-opensiddur:text:siddur:yom_kippur/arvit"
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            source, projects = base / "source", base / "project"
            relative = Path(OWNED_PROJECTS[0]) / "index.xml"
            target = projects / relative
            target.parent.mkdir(parents=True)
            root = etree.fromstring(
                f'<TEI xmlns="http://www.tei-c.org/ns/1.0" xml:lang="he">'
                f'<text><body><div corresp="{old}"><p>Source words</p>'
                "</div></body></text></TEI>".encode()
            )
            root = etree.fromstring(normalized_xml(root).encode())
            target.write_bytes(etree.tostring(root))
            record = {
                "path": str(relative),
                "before_c14n_sha256": digest(root),
                "mappings": {old: new},
                "changed_fields": 1,
            }
            root.find(".//{http://www.tei-c.org/ns/1.0}div").set("corresp", new)
            record["after_c14n_sha256"] = digest(
                etree.fromstring(normalized_xml(root).encode())
            )
            folder = source / "encoding"
            folder.mkdir(parents=True)
            (folder / "structural_references.json").write_text(
                json.dumps(
                    {"status": "reviewed_structural_references", "documents": [record]}
                )
            )
            with patch(
                "opensiddur.importer.marmorstein_yom_kippur_day.roundtrip.write_documents"
            ) as writer:
                self.assertEqual(
                    amend_reviewed_structural_references(source, projects), 1
                )
                written = writer.call_args.args[0][0]
                self.assertEqual(written[0], target)
                self.assertEqual(digest(written[1]), record["after_c14n_sha256"])
            (folder / "speaker_captions.json").write_text(
                json.dumps(
                    {
                        "status": "reviewed_speaker_caption_attributes",
                        "documents": [{**record, "bindings": []}],
                    }
                )
            )
            with patch(
                "opensiddur.importer.marmorstein_yom_kippur_day.roundtrip.write_documents"
            ) as writer:
                with self.assertRaisesRegex(ValueError, "non-index"):
                    amend_reviewed_captions(source, projects)
                writer.assert_not_called()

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
                        **metadata_binding(root, list(root.iter()).index(note)),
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
            manifest = source / "encoding/speaker_captions.json"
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
            record["bindings"][0]["caption"] = "differentrole"
            manifest.write_text(json.dumps(payload))
            original = target.read_bytes()
            with patch(
                "opensiddur.importer.marmorstein_yom_kippur_day.roundtrip.write_documents"
            ) as writer:
                with self.assertRaises(ValueError):
                    amend_reviewed_captions(source, projects)
                writer.assert_not_called()
            self.assertEqual(target.read_bytes(), original)
