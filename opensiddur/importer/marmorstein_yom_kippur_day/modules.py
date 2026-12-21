"""Yom Kippur day's ``modules`` stage: the shared stage
(:mod:`opensiddur.importer.heidenheim_1965.modules`) over this volume's readings.json.

The units of readings.json were extracted once from the files the volume's
former build (its section builders and the amendment passes after them) had
written, and are now the volume's readings of its passages: every module of the
volume (scans 5–703). A passage printed more than once keeps each printing's page
breaks (``printing_pages``). The service spines, the index and the passages read
back as they were encoded are the ``assembly`` stage's (:mod:`.assembly`).

``--check`` writes nothing. It compares each generated module with the
committed project file and reports the ones that differ.
"""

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


def stage():
    """Yom Kippur day's ``modules`` stage."""
    from .index import index_document

    return Stage(book=BOOK, volume=volume(), index_document=index_document)


def documents(source, project_directory):
    """(path, root) for every module of readings.json."""
    return shared.documents(source, project_directory, stage())


def main(argv=None):
    return shared.main(stage(), argv, description=__doc__)


if __name__ == "__main__":
    raise SystemExit(main())
