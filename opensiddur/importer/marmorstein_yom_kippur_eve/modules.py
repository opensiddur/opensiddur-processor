"""Yom Kippur eve's ``modules`` stage: the shared stage
(:mod:`opensiddur.importer.heidenheim_1965.modules`) over this volume's readings.json.

It builds every module of the volume's services from its units: the preparation
rites (scans 5–9), Minchah (scans 10–31) and the evening service with its closing
hymns and appendices (scans 32–216). The ``assembly`` stage writes the services'
spines; the ``build`` stage writes the index. No unit may overwrite them.

``--check`` writes nothing. It compares each generated module with the
committed project file and reports the ones that differ.
"""

from opensiddur.importer.heidenheim_1965 import modules as shared
from opensiddur.importer.heidenheim_1965.modules import Stage
from opensiddur.importer.heidenheim_1965.volume import Volume

from . import BOOK, EXPANDED, IDENTIFIER, PROJECTS

EDITION = (
    "JLPTEI source witness. Per-scan acceptance and review evidence are recorded "
    "in sources/marmorstein_yom_kippur_eve/batches/."
)


def volume():
    """Yom Kippur eve as a Heidenheim–Marmorstein volume, with its module header."""
    return Volume(
        IDENTIFIER,
        PROJECTS,
        shared.header_factory(EDITION, "eve_source_bibl"),
        EXPANDED,
    )


def _owned_paths(source, project_directory):
    """What the ``build`` and ``assembly`` stages write."""
    from . import assembly, build

    return build.owned_paths(source, project_directory) | assembly.owned_paths(
        source, project_directory
    )


def _text_names(documents):
    """The readings keep the old addresses they were reviewed under; what the stages
    write names each passage by its text URN (``text_urns.tsv``), as ``build`` does."""
    from .build import text_names

    return text_names(list(documents))


def stage():
    """Yom Kippur eve's ``modules`` stage."""
    return Stage(
        book=BOOK, volume=volume(), owned_paths=_owned_paths, rename=_text_names
    )


def documents(source, project_directory):
    """(path, root) for every module of readings.json."""
    return shared.documents(source, project_directory, stage())


def main(argv=None):
    return shared.main(stage(), argv, description=__doc__)


if __name__ == "__main__":
    raise SystemExit(main())
