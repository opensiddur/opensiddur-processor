"""Yom Kippur day's modules stage names the files the build stage leaves to it."""

import json
import tempfile
import unittest
from pathlib import Path

from opensiddur.importer.marmorstein_yom_kippur_day import PROJECTS
from opensiddur.importer.marmorstein_yom_kippur_day.modules import module_files


class ModuleFilesTests(unittest.TestCase):
    def test_each_language_a_unit_writes(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory)
            (source / "readings.json").write_text(
                json.dumps(
                    {
                        "units": [
                            {"stem": "both", "languages": {"he": [{}], "en": [{}]}},
                            {"stem": "hebrew", "languages": {"he": [{}], "en": []}},
                        ]
                    }
                ),
                encoding="utf-8",
            )
            self.assertEqual(
                {
                    (PROJECTS["he"], "both.xml"),
                    (PROJECTS["en"], "both.xml"),
                    (PROJECTS["he"], "hebrew.xml"),
                },
                module_files(source),
            )

    def test_no_readings_no_modules(self):
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(set(), module_files(Path(directory)))


if __name__ == "__main__":
    unittest.main()
