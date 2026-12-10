"""Writing JLPTEI projects: the document skeleton, validate-then-write, and pruning.

Shared by importers that build their TEI as strings. Every file is validated against the
RelaxNG and Schematron before it is written, so a project directory never holds an invalid
file.
"""

from __future__ import annotations

import tempfile
from collections.abc import Callable, Collection
from pathlib import Path

from opensiddur.importer.util.block_milestones import hoist_block_milestones_in_text
from opensiddur.importer.util.divine_names import mark_divine_names_in_text
from opensiddur.importer.util.prettify import prettify_xml
from opensiddur.importer.util.validation import (
    relaxng_validate_files,
    schematron_validate,
    validate,
)

#: The ``xml:id`` of the ``tei:bibl`` in a project's index that every document cites as its
#: source. See ``schema/JLPTEI-3.md``.
PROJECT_SOURCE_BIBL_ID = "project_source_bibl"


def tei_document(
    header_xml: str,
    body_xml: str,
    *,
    lang: str,
    front_xml: str = "",
    standoff_xml: str = "",
) -> str:
    front = f"{front_xml}\n" if front_xml else ""
    standoff = f"\n{standoff_xml}" if standoff_xml else ""
    return f"""<tei:TEI xml:lang="{lang}" xmlns:tei="http://www.tei-c.org/ns/1.0" xmlns:j="http://jewishliturgy.org/ns/jlptei/2">
{header_xml}
<tei:text>
{front}{body_xml}
</tei:text>{standoff}
</tei:TEI>"""


def xml_id_ref(project_id: str, file_stem: str, fragment: str) -> str:
    """A project-root-relative pointer to one ``xml:id`` in one file: ``/{project}/{file}#{id}``.

    Use this, not a ``urn:x-opensiddur:`` URN, when the thing referenced is a single, constant
    position in a single file with no notion of "which variant" — e.g. the one specific
    ``tei:bibl`` entry a project's documents cite as their source, which will never be swapped
    for an alternate source. URNs are for the opposite case: referencing *a text* that may have
    several variant representations, where ``@project`` selects one of those possibilities.
    """
    return f"/{project_id}/{file_stem}#{fragment}"


def _pretty(
    tei_content: str, *, keep_blank_text: bool, keep_blank_text_in: Collection[str]
) -> str:
    # A unit that is a whole paragraph or stanza keeps its block when transcluded only when
    # its milestones are outside it (see block_milestones).
    return prettify_xml(
        hoist_block_milestones_in_text(tei_content),
        remove_xml_declaration=True,
        keep_blank_text=keep_blank_text,
        keep_blank_text_in=keep_blank_text_in,
    )


def validate_and_write(
    tei_content: str,
    file_name: str,
    project_dir: Path,
    *,
    keep_blank_text: bool = False,
    keep_blank_text_in: Collection[str] = (),
    divine_names: bool = False,
) -> Path:
    """Validate, then write. See :func:`prettify_xml` for ``keep_blank_text`` and
    ``keep_blank_text_in``. With ``divine_names``, every name of God is marked by the shared
    marker, after formatting: formatting drops whitespace-only text, which would join two
    names that are all an element holds. The file written is exactly the text validated."""
    out_path = project_dir / f"{file_name}.xml"
    pretty_xml = _pretty(
        tei_content,
        keep_blank_text=keep_blank_text,
        keep_blank_text_in=keep_blank_text_in,
    )
    if divine_names:
        pretty_xml = mark_divine_names_in_text(pretty_xml)
    is_valid, errors = validate(pretty_xml)
    if not is_valid:
        raise RuntimeError(f"JLPTEI validation failed for {file_name}: {errors}")
    out_path.write_text(pretty_xml, encoding="utf-8")
    return out_path


def validate_and_write_all(
    documents: list[tuple[Path, str, str]],
    *,
    keep_blank_text: bool = False,
    keep_blank_text_in: Collection[str] = (),
    make_directories: bool = False,
    after_formatting: Callable[[str], str] | None = None,
) -> list[Path]:
    """:func:`validate_and_write` for several ``(project_dir, file_name, tei_content)`` at once,
    with one RelaxNG run for all of them. Nothing is written unless every document is valid;
    ``make_directories`` then creates the project directories that do not exist yet.
    ``after_formatting`` changes each formatted document before it is validated: marking names
    of God there, not before, keeps the formatter from indenting a mark that is all an element
    holds (``<tei:l><j:divineName>ה׳</j:divineName></tei:l>``) onto a line of its own."""
    pretty = [
        (
            project_dir,
            file_name,
            _pretty(
                content,
                keep_blank_text=keep_blank_text,
                keep_blank_text_in=keep_blank_text_in,
            ),
        )
        for project_dir, file_name, content in documents
    ]
    if after_formatting is not None:
        pretty = [(d, name, after_formatting(text)) for d, name, text in pretty]
    failures: list[str] = []
    with tempfile.TemporaryDirectory() as scratch:
        paths = []
        for number, (_, file_name, text) in enumerate(pretty):
            # One directory each: two projects may write files of the same name.
            path = Path(scratch) / str(number) / f"{file_name}.xml"
            path.parent.mkdir()
            path.write_text(text, encoding="utf-8")
            paths.append(path)
        relaxng = relaxng_validate_files(paths)
        for path, (project_dir, file_name, text) in zip(paths, pretty):
            _, schematron_errors = schematron_validate(text)
            errors = relaxng[path] + schematron_errors
            if errors:
                failures.append(f"{project_dir.name}/{file_name}: {errors}")
    if failures:
        raise RuntimeError(f"JLPTEI validation failed for {'; '.join(failures)}")
    written = []
    for project_dir, file_name, text in pretty:
        if make_directories:
            project_dir.mkdir(parents=True, exist_ok=True)
        out_path = project_dir / f"{file_name}.xml"
        out_path.write_text(text, encoding="utf-8")
        written.append(out_path)
    return written


def validate_project_directory(project_dir: Path) -> None:
    """Validate every XML file in a project directory against RelaxNG and Schematron."""
    xml_files = sorted(project_dir.glob("*.xml"))
    if not xml_files:
        raise RuntimeError(f"No XML files found in {project_dir}")

    failures: dict[str, list[str]] = {}
    for path in xml_files:
        is_valid, errors = validate(path)
        if not is_valid:
            failures[path.name] = errors

    if failures:
        summary = "; ".join(
            f"{name}: {errs[0]}" for name, errs in sorted(failures.items())
        )
        raise RuntimeError(
            f"JLPTEI validation failed for {len(failures)} file(s) in {project_dir.name}: {summary}"
        )


def prune_stale_files(project_dir: Path, written: set[str]) -> list[Path]:
    """Delete generated files that this conversion no longer produces.

    A leftover file from an earlier run is not harmless: it still validates, still carries the
    URNs it was written with, and so quietly duplicates them across the project.
    """
    stale = [
        path for path in sorted(project_dir.glob("*.xml")) if path.stem not in written
    ]
    for path in stale:
        path.unlink()
    return stale
