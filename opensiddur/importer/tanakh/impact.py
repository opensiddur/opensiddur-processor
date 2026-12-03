"""Compare canonical verse spans and identify transclusion boundaries needing review."""

from __future__ import annotations

import collections
import re
from pathlib import Path

from lxml import etree

from opensiddur.exporter.urn import split_project, split_range
from opensiddur.exporter.xml_id_ref import parse_file_fragment_ref

TEI = "{http://www.tei-c.org/ns/1.0}"
J = "{http://jewishliturgy.org/ns/jlptei/2}"
XML_ID = "{http://www.w3.org/XML/1998/namespace}id"
VERSE = re.compile(r"^(urn:x-opensiddur:text:bible:([^/]+)/(\d+)/(\d+))(?:/.*)?$")


def verse_spans(directory: Path) -> dict[str, str]:
    """Read milestone scopes, including nested markup and significant pointing.

    A new chapter/book ends the previous verse; headers, notes and page numbers
    are not verse text. Duplicate references are rejected by versification validation.
    """
    result = {}
    for path in sorted(directory.glob("*.xml")):
        result.update(_file_spans(path))
    return result


def _file_spans(path: Path) -> dict[str, str]:
    result = {}
    active = None
    pieces = []

    def flush():
        if active is not None:
            result[active] = " ".join("".join(pieces).split())

    def visit(el):
        nonlocal active, pieces
        if el.tag in (TEI + "teiHeader", TEI + "standOff", TEI + "note", TEI + "head"):
            return
        corresp = el.get("corresp", "")
        match = VERSE.fullmatch(corresp)
        if match and corresp == match[1]:
            flush()
            active, pieces = corresp, []
        elif match and active:
            # A moved subverse boundary changes its scope even if whole-verse text
            # is identical. Include the marker position in the comparison signature.
            pieces.append("\0" + corresp + "\0")
        elif el.tag == TEI + "milestone" and el.get("unit") in (
            "verse",
            "chapter",
            "book",
        ):
            flush()
            active, pieces = None, []
        if active and el.text:
            pieces.append(el.text)
        for child in el:
            visit(child)
            if active and child.tail:
                pieces.append(child.tail)

    visit(etree.parse(str(path)).getroot())
    flush()
    return result


def changed_chapters(
    before: dict[str, str], after: dict[str, str]
) -> tuple[list[dict], set[str]]:
    def counts(spans):
        return collections.Counter(urn.rsplit("/", 1)[0] for urn in spans)

    old, new = counts(before), counts(after)
    chapters = {
        chapter for chapter in old.keys() | new.keys() if old[chapter] != new[chapter]
    }
    report = [
        {"chapter": c, "before": old[c], "after": new[c]} for c in sorted(chapters)
    ]
    affected = {
        u
        for u in before.keys() | after.keys()
        if u.rsplit("/", 1)[0] in chapters and before.get(u) != after.get(u)
    }
    return report, affected


def boundary_impacts(
    project_directory: Path, affected: dict[str, set[str]]
) -> list[dict]:
    """Inspect both corpus snapshots, calling this once for each snapshot.

    Unqualified references may select either refreshed witness, so both are checked.
    Edition-qualified references to other witnesses are deliberately excluded.
    """
    findings = []
    for path in sorted(project_directory.glob("*/*.xml")):
        tree = etree.parse(str(path))
        for el in tree.iter(J + "transclude"):
            location = f"{path.parent.name}/{path.name}:{tree.getpath(el)}"
            start = el.get("target", "")
            _, start_edition = split_project(start)
            start_fragment = parse_file_fragment_ref(start)
            if start_fragment:
                start_edition = start_fragment.project
            for attribute in ("target", "targetEnd"):
                value = el.get(attribute)
                if not value:
                    continue
                bare, edition = split_project(value)
                if attribute == "targetEnd" and edition is None:
                    edition = start_edition
                candidates = {
                    p: refs for p, refs in affected.items() if edition in (None, p)
                }
                fragment = parse_file_fragment_ref(value)
                if fragment:
                    refs = affected.get(fragment.project, set())
                    if not refs:
                        continue
                    target_path = (
                        project_directory
                        / fragment.project
                        / (fragment.file_stem + ".xml")
                    )
                    targets = (
                        etree.parse(str(target_path)).xpath(
                            "//*[@xml:id=$id]", id=fragment.fragment
                        )
                        if target_path.is_file()
                        else []
                    )
                    # Only a fragment directly naming a verse/subverse has an exact mapping.
                    # Other fragments could address an arbitrary slice: require inspection.
                    if len(targets) != 1 or not VERSE.fullmatch(
                        targets[0].get("corresp", "")
                    ):
                        findings.append(
                            dict(
                                location=location,
                                target=value,
                                reason="uncertain fragment boundary",
                            )
                        )
                        continue
                    bare, edition = targets[0].get("corresp"), fragment.project
                    candidates = {edition: refs}
                try:
                    endpoints = split_range(bare) or (bare,)
                except ValueError:
                    if any(refs for refs in candidates.values()):
                        findings.append(
                            dict(
                                location=location,
                                target=value,
                                reason="uncertain range boundary",
                            )
                        )
                    continue
                for endpoint in endpoints:
                    match = VERSE.fullmatch(endpoint)
                    if not match:
                        continue
                    for project, refs in candidates.items():
                        if match[1] in refs:
                            findings.append(
                                dict(
                                    location=location,
                                    target=value,
                                    project=project,
                                    verse=match[1],
                                    reason="changed verse at transclusion boundary",
                                )
                            )
    return findings
