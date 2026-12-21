"""Yom Kippur day's ``modules`` stage: the shared stage
(:mod:`opensiddur.importer.heidenheim_1965.modules`) over this volume's readings.json.

The units of readings.json were extracted from the files the ``build`` stage's
recipe chain wrote (its builders and the amendments after them: factoring,
captions, scripture alignment, text identities and reprint folding), and are now
the volume's readings of those passages. They hold the modules of the whole
volume (scans 5–703), except the service spines and the passages whose markup has
no unit key yet (wordings that differ between printings, standoff notes and a
few others). A passage printed more than once keeps each printing's page breaks
(``printing_pages``), as reprint folding left them;
``build`` writes the rest of the volume and leaves every file a unit names to
this stage (:func:`module_files`).

``--check`` writes nothing. It compares each generated module with the
committed project file and reports the ones that differ.
"""

import json

from opensiddur.importer.heidenheim_1965 import modules as shared
from opensiddur.importer.heidenheim_1965.modules import Stage
from opensiddur.importer.heidenheim_1965.volume import Volume

from . import BOOK, EXPANDED, IDENTIFIER, PROJECTS

EDITION = (
    "Daytime source witness. Exact acceptance scope is recorded in "
    "sources/marmorstein_yom_kippur_day/progress.json."
)


def volume():
    """Yom Kippur day as a Heidenheim–Marmorstein volume, with its module header."""
    return Volume(
        IDENTIFIER,
        PROJECTS,
        shared.header_factory(EDITION, "daytime_source_bibl"),
        EXPANDED,
    )


def module_files(source):
    """``(project, file name)`` of every module a unit of readings.json writes,
    which the ``build`` stage leaves to this stage."""
    path = source / "readings.json"
    if not path.is_file():
        return set()
    readings = json.loads(path.read_text(encoding="utf-8"))
    return {
        (PROJECTS[lang], unit["stem"] + ".xml")
        for unit in readings["units"]
        for lang in unit.get("languages", {})
        if unit["languages"][lang]
    }


def stage():
    """Yom Kippur day's ``modules`` stage."""
    return Stage(book=BOOK, volume=volume())


def documents(source, project_directory):
    """(path, root) for every module of readings.json."""
    return shared.documents(source, project_directory, stage())


def main(argv=None):
    return shared.main(stage(), argv, description=__doc__)


if __name__ == "__main__":
    raise SystemExit(main())
