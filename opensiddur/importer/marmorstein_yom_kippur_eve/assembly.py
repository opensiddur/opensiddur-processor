"""Yom Kippur eve's ``assembly`` stage: the shared stage
(:mod:`opensiddur.importer.heidenheim_1965.assembly`) over this volume's
``assembly.json``, with Yom Kippur eve's ``Stage`` (:func:`.modules.stage`).

It writes the service spines, Minchah and the evening service (``maariv.xml``), and the index (front matter by :mod:`.index`). ``--check`` compares each built file with the committed one.
"""

from opensiddur.importer.heidenheim_1965 import assembly as shared


def _stage():
    from .modules import stage

    return stage()


def documents(source, project_directory):
    """(path, root) for every file the manifest describes."""
    return shared.documents(source, project_directory, _stage())


def owned_paths(source, project_directory):
    """Every file the assembly stage writes: other stages leave these alone."""
    return shared.owned_paths(source, project_directory, _stage())


def main(argv=None):
    return shared.main(_stage(), argv, description=__doc__)


if __name__ == "__main__":
    raise SystemExit(main())
