"""Yom Kippur eve's modules stage: the shared stage with this volume's Stage."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from opensiddur.importer.marmorstein_yom_kippur_eve import (
    BOOK,
    IDENTIFIER,
    PROJECTS,
    modules,
)
from opensiddur.importer.scan.authoring import TEI

NS = {"t": TEI}


def unit():
    return {
        "stem": "invented",
        "urn": "urn:x-opensiddur:text:prayer:invented",
        "title": {"he": "בדיקה"},
        "head": {"he": "בדיקה"},
        "languages": {
            "he": [
                {
                    "paragraph": 1,
                    "instructions": [{"language": "en", "text": "Say:"}],
                    "fragments": [{"scan": "s7", "printed_page": "3", "text": "אב גד"}],
                }
            ]
        },
    }


class StageTests(unittest.TestCase):
    def test_the_stage_is_this_volume(self):
        stage = modules.stage()
        self.assertEqual(BOOK, stage.book)
        self.assertEqual(IDENTIFIER, stage.identifier)
        self.assertEqual(PROJECTS, stage.projects)

    def build(self, readings, owned=frozenset()):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "sources" / BOOK
            source.mkdir(parents=True)
            (source / "readings.json").write_text(
                json.dumps(readings), encoding="utf-8"
            )
            projects = Path(directory) / "project"
            with patch(
                "opensiddur.importer.marmorstein_yom_kippur_eve.assembly.owned_paths",
                return_value={p.resolve() for p in owned(projects)} if owned else set(),
            ):
                return projects, modules.documents(source, projects)

    def test_a_unit_is_written_with_the_volume_module_header(self):
        projects, [(path, root)] = self.build({"units": [unit()]})
        self.assertEqual(projects / PROJECTS["he"] / "invented.xml", path)
        pointer = root.find(".//t:sourceDesc/t:bibl/t:ptr", NS)
        self.assertEqual(
            f"/{PROJECTS['he']}/index#eve_source_bibl", pointer.get("target")
        )
        self.assertIn("marmorstein_yom_kippur_eve", root.find(".//t:edition", NS).text)

    def test_a_unit_cannot_overwrite_a_file_the_assembly_stage_writes(self):
        with self.assertRaisesRegex(ValueError, "would overwrite"):
            self.build(
                {"units": [unit()]},
                owned=lambda projects: {projects / PROJECTS["he"] / "invented.xml"},
            )

    def test_a_footnote_is_set_at_its_callout(self):
        readings = {
            "units": [unit()],
            "notes": [
                {
                    "id": "s7_note",
                    "file": f"{PROJECTS['he']}/invented.xml",
                    "before": "אב",
                    "anchor": "invented_note",
                    "type": "commentary",
                    "text": "A note.",
                }
            ],
        }
        _, [(_, root)] = self.build(readings)
        note = root.find('t:standOff[@type="notes"]/t:note', NS)
        self.assertEqual(
            ("commentary", "#invented_note"), (note.get("type"), note.get("target"))
        )
