"""Render source-bound morning witnesses with volume-two bibliography and scans.

The recipe owns identities and interpretations.
"""

import argparse
import json
import re
from copy import deepcopy
from pathlib import Path

from opensiddur.common.constants import PROJECT_DIRECTORY, SOURCETEXTS_ROOT
from opensiddur.importer.marmorstein_rosh_hashanah_1.build import unit_document
from opensiddur.importer.scan.authoring import (
    TEI,
    apply_corrections,
    element,
    page_break,
    write_documents,
)
from opensiddur.importer.util.internet_archive import page_image_url
from opensiddur.importer.util.validation import validate

from . import BOOK, IDENTIFIER, PROJECTS
from .build import opening_document


def witness_header(lang, project, title, urn):
    """Use this physical volume's credits and index, never a donor's header."""
    if project != PROJECTS[lang]:
        raise ValueError("Morning witness project disagrees with its language")
    root = opening_document(lang, [], {})
    desc = root.find(f"{{{TEI}}}teiHeader/{{{TEI}}}fileDesc")
    desc.find(f"{{{TEI}}}titleStmt/{{{TEI}}}title").text = title
    desc.find(f"{{{TEI}}}publicationStmt/{{{TEI}}}idno").text = urn + "@" + project
    desc.find(f"{{{TEI}}}editionStmt/{{{TEI}}}edition").text = (
        # The edition statement of the committed witnesses; rewording it is a data
        # change to every witness this volume has.
        "Draft source witness. Exact review scope and complete-scan acceptance are recorded in "
        "sources/marmorstein_rosh_hashanah_2/batches/."
    )
    source = desc.find(f"{{{TEI}}}sourceDesc")
    source.clear()
    element(
        element(source, "bibl"), "ptr", target=f"/{project}/index#day_two_source_bibl"
    )
    text = root.find(f"{{{TEI}}}text")
    text.clear()
    return root, element(text, "body")


def range_source_pages(unit, lang):
    """Bind each independently selectable identity to its first actual fragment."""
    pages = {}

    def bind(value, page, *, segment=False):
        for key in ("corresp", "chapter_corresp", "source_reference_corresp"):
            if value.get(key):
                pages.setdefault(value[key], page)
        # Top-level segment rendering emits this fallback. Nested quotation
        # rendering never does: a half-verse's parent verse is context only.
        if (
            segment
            and value.get("source_reference")
            and not value.get("source_reference_corresp")
        ):
            pages.setdefault(value["source_reference"], page)
        part = value.get("source_reference_part")
        if part:
            pages.setdefault(part["corresp"], page)

    def visit(value, page):
        if isinstance(value, dict):
            if value.get("scan"):
                page = value
            for key, child in value.items():
                if key == "quotations":
                    for quotation in child:
                        bind(quotation, page)
                visit(child, page)
        elif isinstance(value, list):
            for child in value:
                visit(child, page)

    for segment in unit["languages"][lang]:
        page = segment["fragments"][0]
        bind(segment, page, segment=True)
        visit(segment, page)
    for instruction in unit.get("instructions", []):
        if lang in instruction.get("witnesses", [lang]):
            visit(instruction, unit["languages"][lang][0]["fragments"][0])
    return pages


def retain_range_provenance(root, pages):
    """Keep provenance inside a selected milestone range, preserving text tails."""
    for marker in list(root.iter(f"{{{TEI}}}milestone")):
        if marker.get("corresp") not in pages:
            continue
        source = pages[marker.get("corresp")]
        facs = page_image_url(IDENTIFIER, int(source["scan"][1:]) - 1, size="")
        following = marker.getnext()
        if (
            following is not None
            and following.tag == f"{{{TEI}}}pb"
            and following.get("facs") == facs
            and not (marker.tail or "").strip()
        ):
            continue
        page = page_break(
            marker.getparent(),
            IDENTIFIER,
            int(source["scan"][1:]),
            printed=source.get("printed_page"),
            ed="1965",
            size="",
        )
        marker.addnext(page)
        page.tail, marker.tail = marker.tail, None
    return root


def witness_document(unit, lang):
    """Render actual words; explicit recipes decide reuse, scopes and variants."""
    if unit.get("reuse", {}).get(lang) or any(
        segment.get(key)
        for segment in unit["languages"][lang]
        for key in ("canonical", "transclude", "repeat")
    ):
        raise ValueError("Literal morning witnesses must retain their own source words")
    unit = deepcopy(unit)
    unit.setdefault("opening_page", {})[lang] = True
    root = unit_document(
        unit,
        lang,
        projects=PROJECTS,
        identifier=IDENTIFIER,
        document_factory=witness_header,
    )
    return retain_range_provenance(root, range_source_pages(unit, lang))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, default=SOURCETEXTS_ROOT)
    parser.add_argument("--project-directory", type=Path, default=PROJECT_DIRECTORY)
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="replace existing files that differ from the generated ones (by default the "
        "stage refuses, because the committed projects hold more than it generates)",
    )
    parser.add_argument(
        "--recipe",
        type=Path,
        default=Path("batches/morning_s25_s45/morning_units.json"),
    )
    args = parser.parse_args(argv)
    source = args.source_root / BOOK
    recipe = json.loads((source / args.recipe).read_text(encoding="utf-8"))
    protected = set(recipe["protected_files"])
    documents, seen = [], set()
    for unit in recipe["units"]:
        stem = unit["stem"]
        if (
            not re.fullmatch(r"[a-z]+(?:_[a-z0-9]+)*", stem)
            or stem == "index"
            or stem in seen
        ):
            raise ValueError("Unsafe or repeated morning file stem")
        seen.add(stem)
        for lang in unit["languages"]:
            relative = PROJECTS[lang] + "/" + stem + ".xml"
            if relative in protected:
                raise ValueError(
                    "Morning recipe would overwrite a protected file: " + relative
                )
            documents.append(
                (
                    args.project_directory / relative,
                    witness_document(unit, lang),
                )
            )
    apply_corrections(
        {
            str(path.relative_to(args.project_directory)): root
            for path, root in documents
        },
        recipe.get("corrections", []),
    )
    for path in write_documents(
        documents, validator=validate, overwrite=args.overwrite
    ):
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
