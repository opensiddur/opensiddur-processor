"""Yom Kippur eve's ``modules`` stage: the shared stage
(:mod:`opensiddur.importer.heidenheim_1965.modules`) over this volume's readings.json.

It builds every module of the volume's services from its units: the preparation
rites (scans 5–9), Minchah (scans 10–31) and the evening service with its closing
hymns and appendices (scans 32–216). The ``assembly`` stage writes the services'
spines and the index. No unit may overwrite them.

``--check`` writes nothing. It compares each generated module with the
committed project file and reports the ones that differ.
"""

from pathlib import Path

from opensiddur.importer.heidenheim_1965 import modules as shared
from opensiddur.importer.heidenheim_1965.modules import Stage
from opensiddur.importer.heidenheim_1965.text_urns import load_names, rename, renamer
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


#: Each passage the readings address by its place, by that old address, and its text URN
#: (the rules of :mod:`opensiddur.importer.heidenheim_1965.text_urns`).
NAMES_FILE = Path(__file__).with_name("text_urns.tsv")


def text_names(targets, names_file=NAMES_FILE):
    """``targets`` with every passage's old `siddur:` address renamed to its text URN.

    A `siddur:` URN names a place and holds no words (`specs/SIDDUR_URN_SCHEME.md`); the
    readings keep the addresses they were reviewed under.
    """
    rewrite = renamer(load_names(names_file))
    projects = frozenset(PROJECTS.values())
    for _, root in targets:
        rename(root, rewrite, projects)
    return targets


def _owned_paths(source, project_directory):
    """What the ``assembly`` stage writes."""
    from . import assembly

    return assembly.owned_paths(source, project_directory)


def _text_names(documents):
    """The readings keep the old addresses they were reviewed under; what the stages
    write names each passage by its text URN (``text_urns.tsv``)."""
    return text_names(list(documents))


def _index_document(lang, source):
    from .index import index_document

    return index_document(lang, source)


def stage():
    """Yom Kippur eve's ``modules`` stage."""
    return Stage(
        book=BOOK,
        volume=volume(),
        owned_paths=_owned_paths,
        rename=_text_names,
        index_document=_index_document,
    )


def documents(source, project_directory):
    """(path, root) for every module of readings.json."""
    return shared.documents(source, project_directory, stage())


def main(argv=None):
    return shared.main(stage(), argv, description=__doc__)


if __name__ == "__main__":
    raise SystemExit(main())
