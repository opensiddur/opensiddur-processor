"""Day two's ``assembly`` stage: the shared stage
(:mod:`opensiddur.importer.heidenheim_1965.assembly`) over this volume's
``assembly.json``, with day two's ``Stage`` (:func:`.modules.stage`).

It writes the service spines, both indexes, the heading modules, the expanded
entries, the extracts and the day-two settings. ``--check`` compares each built
file with the committed one.
"""

from opensiddur.importer.heidenheim_1965 import assembly as shared
from opensiddur.importer.heidenheim_1965.assembly import (  # noqa: F401
    extract_document,
    fragment,
    load,
    place_nodes,
    repeated_ids,
    resolve,
    settings_files,
)


def _stage():
    from .modules import stage

    return stage()


class Spine(shared.Spine):
    """One language of one day-two spine (`shared.Spine` with day two's stage)."""

    def __init__(self, *arguments, stage=None, **keywords):
        super().__init__(*arguments, stage=stage or _stage(), **keywords)


def spine_document(
    spec, lang, recipes, units, pages, headings, source=None, placed=None
):
    return shared.spine_document(
        spec, lang, recipes, units, pages, headings, source, placed, stage=_stage()
    )


def heading_document(heading, lang):
    return shared.heading_document(heading, lang, _stage())


def documents(source, project_directory):
    """(path, root) for every file the manifest describes."""
    return shared.documents(source, project_directory, _stage())


def owned_paths(source, project_directory):
    """Every file the assembly stage writes: other stages leave these alone."""
    return shared.owned_paths(source, project_directory, _stage())


def without_owned(targets, source, project_directory):
    """``targets`` ((path, ...) pairs) less the files the assembly stage writes."""
    return shared.without_owned(targets, source, project_directory, _stage())


def check(source, project_directory, *, show_diff=False):
    """Compare the settings files and spines with the committed ones; the counts."""
    return shared.check(source, project_directory, _stage(), show_diff=show_diff)


def main(argv=None):
    return shared.main(_stage(), argv, description=__doc__)


if __name__ == "__main__":
    raise SystemExit(main())
