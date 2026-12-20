"""Day two's ``modules`` stage: the shared stage (:mod:`opensiddur.importer.heidenheim_1965.modules`)
over this volume's readings.json.

It builds the evening excerpts of scans 5–24, the morning witnesses and Pesuqei
deZimrah of scans 25–81, the modules of scans 82–385, and the first-day modules
this volume reprints (``reprinted_modules``, built by :mod:`.reprints`). Its
units listed under ``module_conventions.row_witness`` are presented by
:mod:`.row_witness`.

``--check`` writes nothing. It compares each generated module with the
committed project file and reports the ones that differ.
"""

from opensiddur.importer.heidenheim_1965 import modules as shared
from opensiddur.importer.heidenheim_1965.modules import (  # noqa: F401
    Stage,
    guard_translation,
    load_readings,
    range_source_pages,
    source_corrections,
)
from opensiddur.importer.heidenheim_1965.volume import Volume

from . import BOOK, EXPANDED, IDENTIFIER, PROJECTS

EDITION = (
    "JLPTEI source witness. Exact review scope and complete-scan acceptance "
    "are recorded in sources/marmorstein_rosh_hashanah_2/batches/."
)

#: The edition statement of an ``excerpt_witness`` module.
EXCERPT_EDITION = (
    "JLPTEI witness of this edition. Batch scope, review status and acceptance "
    "evidence are recorded in sources/marmorstein_rosh_hashanah_2/batches/."
)

#: The batch records that give printed pages pages.json leaves out.
PAGE_RECORDS = (
    "batches/minchah_and_shabbat_teshuvah_s313_s356/inventory_candidate.json",
    "batches/appendices_s357_s385/scan_evidence.json",
)


def folios(book):
    """Printed page of each scan, from ``pages.json`` and the batch page records."""
    return shared.folios(book, PAGE_RECORDS)


def header_factory():
    """A first-day ``document_factory`` that writes this volume's module header."""
    return shared.header_factory(EDITION, "day_two_source_bibl")


def volume():
    """Day two as a Heidenheim–Marmorstein volume, with its module header."""
    return Volume(IDENTIFIER, PROJECTS, header_factory(), EXPANDED)


def _owned_paths(source, project_directory):
    from .assembly import owned_paths

    return owned_paths(source, project_directory)


def _reprints(source, project_directory, readings):
    from .reprints import reprinted_documents

    return reprinted_documents(
        source,
        project_directory,
        readings.get("reprinted_modules", []),
        folios(source),
    )


def _index_document(lang, source):
    import json

    from .build import opening_document

    front = json.loads((source / "front_resolved.json").read_text(encoding="utf-8"))
    layouts = json.loads((source / "front_layout.json").read_text(encoding="utf-8"))
    return opening_document(lang, front["pages"], layouts)


def _placed(source, project_directory, readings, pages):
    from .reprints import reprinted_documents

    return reprinted_documents(
        source,
        project_directory,
        readings.get("reprinted_modules", []),
        pages,
        placed=True,
    )


def _row_document(context, lang):
    from .row_witness import row_document

    return row_document(context, lang)


def stage():
    """Day two's ``modules`` stage."""
    return Stage(
        book=BOOK,
        volume=volume(),
        excerpt_edition=EXCERPT_EDITION,
        translation_settings=(
            PROJECTS["he"] + "/documentary_parallel.yaml",
            EXPANDED + "/second_day_morning.yaml",
        ),
        owned_paths=_owned_paths,
        extra_documents=_reprints,
        witnesses=(("row_witness", _row_document),),
        page_records=PAGE_RECORDS,
        index_document=_index_document,
        placed_documents=_placed,
    )


def module_document(unit, lang, **conventions):
    """One language of one unit, in this volume's module conventions."""
    return shared.module_document(unit, lang, stage(), **conventions)


def placed(unit, readings, lang):
    """The content an in-place occurrence puts in a spine (`shared.placed`)."""
    return shared.placed(unit, readings, lang, stage())


def placed_printing(unit, readings, lang):
    """(its pages, the content it places) for an in-place occurrence."""
    return shared.placed_printing(unit, readings, lang, stage())


def witness_header(lang, project, title, urn):
    """Use this physical volume's credits and index, never a donor's header."""
    return shared.witness_header(volume())(lang, project, title, urn)


def retain_range_provenance(root, pages):
    """Keep provenance inside a selected milestone range, preserving text tails."""
    return shared.retain_range_provenance(root, pages, IDENTIFIER)


def witness_document(unit, lang):
    """Render a source witness's actual words (`shared.witness_document`)."""
    return shared.witness_document(unit, lang, volume())


def translation_scopes(built, readings, project_directory):
    """Guard or withhold the English of repeated verses (`shared.translation_scopes`)."""
    return shared.translation_scopes(built, readings, project_directory, stage())


def resolves_elsewhere(path, target, project_directory):
    """Whether every book compiling ``path`` resolves ``target`` to another volume."""
    return shared.resolves_elsewhere(path, target, project_directory, stage())


def documents(source, project_directory):
    """(path, root) for every module of readings.json, and the reprints."""
    return shared.documents(source, project_directory, stage())


def check(source, project_directory, *, show_diff=False):
    """Compare every generated module with its committed file; return the counts."""
    return shared.check(source, project_directory, stage(), show_diff=show_diff)


def main(argv=None):
    return shared.main(stage(), argv, description=__doc__)


if __name__ == "__main__":
    raise SystemExit(main())
