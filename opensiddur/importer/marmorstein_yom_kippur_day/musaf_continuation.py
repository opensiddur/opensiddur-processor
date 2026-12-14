"""Render the reviewed Musaf continuation and Avodah in the existing service."""

import argparse
import unicodedata
from copy import deepcopy
from pathlib import Path

from lxml import etree

from opensiddur.common.constants import PROJECT_DIRECTORY, SOURCETEXTS_ROOT
from opensiddur.importer.scan.authoring import (
    apply_corrections,
    element,
    normalized_xml,
)
from opensiddur.importer.util.divine_names import mark_divine_names
from opensiddur.importer.util.internet_archive import page_image_url
from opensiddur.importer.util.validation import validate

from . import BOOK, IDENTIFIER, PROJECTS, ROOT_URN
from .continuation import (
    approved_recipe,
    rendered_sources,
    validate_amended_batch_isolation,
    validate_batch_isolation,
    validate_documentary_recipe,
)
from .documentary_rows import documentary_rows as render_documentary_rows
from .encoding import normalize_document_names
from .musaf_opening import SERVICE_STEM as PREVIOUS_STEM
from .musaf_opening import SERVICE_URN as PREVIOUS_URN
from .musaf_opening import service_document as render_service
from .musaf_opening import source_witness as render_source_witness
from .musaf_opening import validate_destinations
from .roundtrip import stage_cli, write_documents
from .shacharit_close import NS, T

BATCH = "batches/musaf_continuation_s380_s429"
SERVICE_URN = ROOT_URN + "/musaf/continuation"
SERVICE_STEM = "musaf_continuation_service"


def source_witness(unit, lang):
    """Use the shared marker and verify earlier occurrence-specific name decisions."""
    entries = unit.get("additional_divine_names", {})
    if set(entries) - set(unit["languages"]):
        raise ValueError("Explicit Divine Name configured for an absent language")
    root = render_source_witness(unit, lang)
    unmarked = unit.get("unmarked_optional_conditions", {})
    if set(unmarked) - set(unit["languages"]):
        raise ValueError("Unmarked optional counterpart configured for absent language")
    for condition in unmarked.get(lang, []):
        markers = root.xpath(
            "//j:conditional[.//tei:f[@name=$condition]]",
            namespaces=NS,
            condition=condition,
        )
        if len(markers) != 1 or markers[0].get("type") != "marked":
            raise ValueError(
                "Unmarked optional counterpart requires one exact condition"
            )
        markers[0].attrib.pop("type")
    mark_divine_names(root)
    for entry in unit.get("additional_divine_names", {}).get(lang, []):
        if not {"source_reference", "printed"} <= set(entry) or set(entry) - {
            "source_reference",
            "printed",
            "evidence",
        }:
            raise ValueError("Unexpected explicit Divine Name fields")
        scopes = root.xpath(
            "//tei:text//tei:seg[@type='quotation'][@source=$source]",
            namespaces=NS,
            source=entry["source_reference"],
        )
        if len(scopes) != 1:
            raise ValueError("Explicit Divine Name needs one quotation scope")
        printed = unicodedata.normalize("NFKD", entry["printed"])
        if not printed:
            raise ValueError("Explicit Divine Name cannot be empty")
        matches = [
            mark
            for mark in scopes[0].iter("{" + NS["j"] + "}divineName")
            if unicodedata.normalize("NFKD", "".join(mark.itertext())) == printed
        ]
        if len(matches) != 1:
            raise ValueError(
                "Explicit Divine Name needs one exact occurrence marked by the shared marker"
            )
    return root


def validate_part_instructions(recipe):
    """Reject a local direction whose declared witness would disappear."""
    for item in recipe["order"]:
        for row in item.get("ranges", []):
            for part in row["parts"]:
                witnesses = set(part.get("witnesses", row["witnesses"])) & set(
                    row["witnesses"]
                )
                for field in ("instructions", "instructions_after"):
                    for instruction in part.get(field, []):
                        if not witnesses.intersection(instruction["witnesses"]):
                            raise ValueError(
                                "Local instruction has no matching part witness: "
                                + part["target"]
                            )
                        if not set(instruction["witnesses"]).issubset(witnesses):
                            raise ValueError(
                                "Local instruction names an excluded part witness: "
                                + part["target"]
                            )


def service_document(recipe, lang, *, service_urn=SERVICE_URN):
    validate_part_instructions(recipe)
    root = render_service(recipe, lang, service_urn=service_urn)
    if responsibility := recipe.get("title_resp"):
        titles = root.xpath(
            "./tei:teiHeader/tei:fileDesc/tei:titleStmt/tei:title", namespaces=NS
        )
        if len(titles) != 1:
            raise ValueError("Editorial service title requires one title")
        titles[0].set("resp", responsibility)
    seen = set()
    for item in recipe["order"]:
        group = item.get("group")
        first = group not in seen
        seen.add(group)
        evidence = item.get("source_heading_evidence", {})
        if set(evidence) - set(item.get("heading", {})):
            raise ValueError("Source heading evidence requires its printed language")
        if not (source := evidence.get(lang)):
            continue
        if not first or item.get("heading_resp"):
            raise ValueError(
                "Source heading evidence must own its first uncredited group heading"
            )
        if set(source) - {"scan", "printed_page"}:
            raise ValueError("Unexpected source heading evidence")
        scan = source.get("scan", "")
        if (
            not isinstance(scan, str)
            or not scan.startswith("s")
            or not scan[1:].isdigit()
            or int(scan[1:]) < 1
        ):
            raise ValueError("Source heading requires a positive scan page")
        headings = root.xpath(
            "./tei:text/tei:body/tei:div/tei:div[@corresp=$group]/tei:head",
            namespaces=NS,
            group=group,
        )
        if (
            len(headings) != 1
            or "".join(headings[0].itertext()) != item["heading"][lang]
        ):
            raise ValueError("Source heading requires its exact printed group heading")
        heading = headings[0]
        facs = page_image_url(IDENTIFIER, int(scan[1:]) - 1, size="")
        heading.set("facs", facs)
        attributes = {"ed": "1965", "facs": facs}
        if source.get("printed_page") is not None:
            attributes["n"] = str(source["printed_page"])
        marker = etree.Element(T + "pb", **attributes)
        heading.addprevious(marker)
    return root


def documentary_views(recipe, sources):
    """Derive independent performance rows without changing pure paragraphs.

    A paragraph may contain several responsive calls. Only the documentary
    copy is repacked; canonical providers and their paragraph structure stay
    untouched. All selected source children, including anchors and quotations,
    move together with their exact prayer-part marker.
    """
    from .documentary_rows import validate_partial_source_shape

    validate_part_instructions(recipe)
    selected = deepcopy(recipe)
    views = dict(sources)
    for unit in selected["units"]:
        documentary_poetry = unit.get("documentary_poetry", {})
        if set(documentary_poetry) - set(unit["languages"]) or any(
            type(value) is not bool for value in documentary_poetry.values()
        ):
            raise ValueError("Documentary poetry requires boolean source-witness flags")
        for lang, segments in unit["languages"].items():
            if not any("documentary_row" in part for part in segments):
                continue
            if any(
                type(part.get("documentary_row")) is not int
                or part["documentary_row"] < 1
                for part in segments
            ):
                raise ValueError(
                    "Independent documentary rows require positive row identities"
                )
            # A separately recorded display row that already equals its source
            # paragraph needs no repacking or loss of its opening reference context.
            if (
                unit.get("documentary_preserve_source_rows") is True
                and not unit.get("documentary_mixed_rows")
                and all(
                    part["documentary_row"] == part.get("paragraph", 1)
                    for part in segments
                )
                and lang not in documentary_poetry
            ):
                continue
            source = sources[(lang, unit["stem"])]
            validate_partial_source_shape(unit, source, lang, repacking=True)
            section = source.find(T + "text/" + T + "body/" + T + "div")
            container_ids = {
                node.get("{http://www.w3.org/XML/1998/namespace}id")
                for node in section.iter()
                if node.tag in {T + "p", T + "l", T + "lg", T + "div"}
                and node is not section
                and not any(parent.tag == T + "seg" for parent in node.iterancestors())
                and node.get("{http://www.w3.org/XML/1998/namespace}id")
            }
            for group in section.iter():
                if (
                    group.tag in {T + "lg", T + "div"}
                    and group is not section
                    and not any(
                        parent.tag == T + "seg" for parent in group.iterancestors()
                    )
                ):
                    analyses = [
                        token
                        for token in group.get("ana", "").split()
                        if not token.startswith("urn:x-opensiddur:instruction:role/")
                    ]
                    if (
                        analyses
                        or group.get("source")
                        or group.get("{http://www.w3.org/XML/1998/namespace}lang")
                    ):
                        raise ValueError(
                            "Partial row repacking cannot discard a source group's analysis or provenance scope"
                        )
            if any(
                token.startswith("#") and token[1:] in container_ids
                for node in source.iter()
                for attribute in ("target", "targetEnd")
                for token in node.get(attribute, "").split()
            ):
                raise ValueError(
                    "Partial row repacking cannot discard a referenced source container"
                )
            for scope in source.xpath(
                "//j:declare | //j:endDeclare | //j:conditional | //j:endConditional",
                namespaces=NS,
            ):
                if not any(node.tag == T + "seg" for node in scope.iterancestors()):
                    raise ValueError(
                        "Independent documentary rows cannot split an outer source setting scope"
                    )
            pieces = []
            claimed = set()
            for part in segments:
                markers = source.xpath(
                    "//tei:milestone[@unit='prayer-part'][@corresp=$target]",
                    namespaces=NS,
                    target=part["corresp"],
                )
                if len(markers) != 1 or markers[0].getparent().tag not in {
                    T + "p",
                    T + "l",
                }:
                    raise ValueError(
                        "Independent row requires one directly bounded source part"
                    )
                marker = markers[0]
                container = marker.getparent()
                if (container.text or "").strip():
                    raise ValueError(
                        "Source words before a part must remain explicitly identified"
                    )
                children = list(container)
                start = children.index(marker)
                if start and not any(
                    child.tag == T + "milestone"
                    and child.get("unit") == "prayer-part"
                    and child.get("corresp")
                    for child in children[:start]
                ):
                    if not all(
                        (
                            child.tag == T + "pb"
                            or (
                                child.tag == T + "milestone"
                                and child.get("unit") == "stanza"
                            )
                        )
                        and not (child.text or "").strip()
                        and not (child.tail or "").strip()
                        for child in children[:start]
                    ):
                        raise ValueError(
                            "Source content before the first part must remain explicitly identified"
                        )
                    start = 0
                end = next(
                    (
                        i
                        for i in range(children.index(marker) + 1, len(children))
                        if children[i].tag == T + "milestone"
                        and children[i].get("unit") == "prayer-part"
                        and children[i].get("corresp")
                    ),
                    len(children),
                )
                for child in children[start:end]:
                    if child in claimed:
                        raise ValueError("Independent source parts must not overlap")
                    claimed.add(child)
                attributes = dict(container.attrib)
                section_type = attributes.get("type")
                if section_type not in {
                    kind + "-" + str(n)
                    for kind in ("open", "closed")
                    for n in (1, 2, 3)
                }:
                    section_type = None
                else:
                    attributes.pop("type")
                if end != len(children):
                    section_type = None
                pieces.append(
                    (
                        part["documentary_row"],
                        (
                            T + ("l" if documentary_poetry[lang] else "p")
                            if lang in documentary_poetry
                            else container.tag
                        ),
                        attributes,
                        [deepcopy(node) for node in children[start:end]],
                        container,
                        section_type,
                    )
                )
                part["paragraph"] = part["documentary_row"]
            containers = source.xpath(
                "//tei:text//tei:p | //tei:text//tei:l", namespaces=NS
            )
            if any(
                (node.text or "").strip() or any(child not in claimed for child in node)
                for node in containers
            ):
                raise ValueError(
                    "Independent documentary rows must preserve every source child: "
                    + unit["stem"]
                    + "/"
                    + lang
                )
            root = deepcopy(source)
            section = root.find(T + "text/" + T + "body/" + T + "div")
            if section is None:
                raise ValueError("Independent documentary rows need a source section")
            for child in list(section):
                section.remove(child)
            wrapper = element(section, "div")
            current = None
            seen = set()
            if unit.get("documentary_mixed_rows"):
                # One bilingual occurrence can contain both verse and prose.
                # Keep every original block instead of turning proof texts into
                # verse or joining separate source lines into one paragraph.
                current_row = previous_source = None
                for (
                    row,
                    tag,
                    attributes,
                    children,
                    source_container,
                    section_type,
                ) in pieces:
                    if row != current_row:
                        if row in seen:
                            raise ValueError(
                                "Mixed documentary row members must be contiguous"
                            )
                        seen.add(row)
                        current_row = row
                        row_holder = element(wrapper, "div", type="documentary-row")
                        previous_source = line_group = None
                    if source_container is not previous_source:
                        attributes.pop("{http://www.w3.org/XML/1998/namespace}id", None)
                        if tag == T + "l":
                            if line_group is None:
                                line_group = element(row_holder, "lg")
                            destination = etree.SubElement(
                                line_group, tag, **attributes
                            )
                        else:
                            line_group = None
                            destination = etree.SubElement(
                                row_holder, tag, **attributes
                            )
                        previous_source = source_container
                    for child in children:
                        destination.append(child)
                    if section_type:
                        destination.set("type", section_type)
                views[(lang, unit["stem"])] = root
                continue
            for (
                row,
                tag,
                attributes,
                children,
                _source_container,
                section_type,
            ) in pieces:
                if row != current:
                    if row in seen:
                        raise ValueError(
                            "Independent documentary row members must be contiguous"
                        )
                    seen.add(row)
                    current = row
                    attributes.pop("{http://www.w3.org/XML/1998/namespace}id", None)
                    destination = etree.SubElement(wrapper, tag, **attributes)
                elif tag != destination.tag or {
                    k: v
                    for k, v in attributes.items()
                    if k != "{http://www.w3.org/XML/1998/namespace}id"
                } != dict(destination.attrib):
                    raise ValueError(
                        "Merged documentary row containers must have matching structure"
                    )
                for child in children:
                    destination.append(child)
                if section_type:
                    destination.set("type", section_type)
            views[(lang, unit["stem"])] = root
    return selected, views


def documentary_rows(recipe, sources, project_directory, *, service_urn):
    """Keep canonical stanza scopes only in the pure work providers."""
    result = render_documentary_rows(
        recipe, sources, project_directory, service_urn=service_urn
    )
    for root in result[1].values():
        for marker in root.xpath("//tei:milestone[@unit='stanza']", namespaces=NS):
            if marker.get("corresp") or len(marker) or (marker.text or "").strip():
                raise ValueError(
                    "Structural stanza marker must not own canonical words"
                )
            parent = marker.getparent()
            previous = marker.getprevious()
            if previous is None:
                parent.text = (parent.text or "") + (marker.tail or "")
            else:
                previous.tail = (previous.tail or "") + (marker.tail or "")
            parent.remove(marker)
    return result


def append_to_opening(root, lang):
    """Keep all Musaf under its existing structural root, without duplicate calls."""
    root = deepcopy(root)
    section = root.find(T + "text/" + T + "body/" + T + "div")
    if section is None or section.get("corresp") != PREVIOUS_URN:
        raise ValueError("Musaf continuation requires the opening service provider")
    if root.get("{http://www.w3.org/XML/1998/namespace}lang") != lang:
        raise ValueError("Musaf continuation requires the matching language provider")
    target = SERVICE_URN + "@" + PROJECTS[lang]
    existing = root.xpath(
        ".//j:transclude[@target=$target]", namespaces=NS, target=target
    )
    if existing:
        if (
            len(existing) != 1
            or existing[0].getparent() is not section
            or existing[0] is not section[-1]
            or existing[0].get("type", "external") != "external"
        ):
            raise ValueError("Musaf continuation must occur once at the end")
        return root
    # Preservation can receive a freshly rendered tree, while a later stage
    # receives parsed XML. Append after the same serialization boundary so both
    # paths retain identical interelement whitespace on a full rebuild.
    root = etree.fromstring(normalized_xml(root).encode("utf-8"))
    section = root.find(T + "text/" + T + "body/" + T + "div")
    element(section, "j:transclude", target=target, type="external")
    return root


def preserve_approved_continuation(root, lang, source_root, project_directory):
    """A standalone opening rebuild must retain its reviewed continuation link."""
    directory = project_directory / PROJECTS[lang]
    previous = directory / (PREVIOUS_STEM + ".xml")
    if not previous.is_file():
        return root
    existing = etree.parse(str(previous)).getroot()
    target = SERVICE_URN + "@" + PROJECTS[lang]
    if not existing.xpath(
        ".//j:transclude[@target=$target]", namespaces=NS, target=target
    ):
        return root
    append_to_opening(existing, lang)
    receipt = source_root / BOOK / BATCH
    try:
        approved_recipe(receipt)
    except FileNotFoundError as error:
        raise ValueError(
            "Missing approved Musaf continuation receipt: " + str(receipt)
        ) from error
    provider = directory / (SERVICE_STEM + ".xml")
    if not provider.is_file():
        raise ValueError("Reviewed Musaf continuation provider is missing")
    check_service_provider(etree.parse(str(provider)).getroot(), lang, SERVICE_URN)
    return append_to_opening(root, lang)


def check_service_provider(root, lang, expected):
    section = root.find(T + "text/" + T + "body/" + T + "div")
    publication = root.xpath(
        "./tei:teiHeader/tei:fileDesc/tei:publicationStmt/tei:idno[@type='urn']/text()",
        namespaces=NS,
    )
    if (
        root.get("{http://www.w3.org/XML/1998/namespace}lang") != lang
        or section is None
        or section.get("corresp") != expected
        or publication != [expected + "@" + PROJECTS[lang]]
    ):
        raise ValueError("Musaf structural provider has the wrong identity or language")


def validate_output_ownership(documents):
    paths = [path for path, _ in documents]
    if len(paths) != len(set(paths)):
        raise ValueError("Duplicate Musaf continuation output destination")
    source_documents = [
        (path, root)
        for path, root in documents
        if path.stem not in {SERVICE_STEM, PREVIOUS_STEM}
    ]
    validate_destinations(source_documents, allow_apparatus=True)
    for path, root in documents:
        if path.stem not in {SERVICE_STEM, PREVIOUS_STEM}:
            continue
        lang = next(
            (
                language
                for language, project in PROJECTS.items()
                if project == path.parent.name
            ),
            None,
        )
        if lang is None:
            raise ValueError("Unknown Musaf destination project")
        expected = SERVICE_URN if path.stem == SERVICE_STEM else PREVIOUS_URN
        check_service_provider(root, lang, expected)
        if not path.exists():
            continue
        old = etree.parse(str(path)).getroot()
        for query in [
            "./tei:teiHeader/tei:fileDesc/tei:publicationStmt/tei:idno[@type='urn']/text()",
            "./tei:text/tei:body/tei:div/@corresp",
        ]:
            previous = old.xpath(query, namespaces=NS)
            if len(previous) != 1 or previous != root.xpath(query, namespaces=NS):
                raise ValueError(
                    "Musaf structural output belongs to another source: " + path.name
                )


@stage_cli
def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, default=SOURCETEXTS_ROOT)
    parser.add_argument("--project-directory", type=Path, default=PROJECT_DIRECTORY)
    args = parser.parse_args(argv)
    batch = args.source_root / BOOK / BATCH
    recipe = approved_recipe(batch)
    if recipe.get("canonical_wrappers") or recipe.get("canonical_verse_projections"):
        raise ValueError(
            "Musaf continuation does not render canonical wrapper or projection amendments"
        )
    for lang, project in PROJECTS.items():
        previous = args.project_directory / project / (PREVIOUS_STEM + ".xml")
        if not previous.is_file():
            raise ValueError("Musaf continuation requires the opening service provider")
        check_service_provider(etree.parse(str(previous)).getroot(), lang, PREVIOUS_URN)
    documents, sources = rendered_sources(
        recipe, args.project_directory, source_witness
    )
    validate_documentary_recipe(recipe, sources)
    validate_batch_isolation(recipe, batch, args.project_directory, sources)
    row_recipe, row_sources = documentary_views(recipe, sources)
    row_documents, rows, service_recipe, _ = documentary_rows(
        row_recipe, row_sources, args.project_directory, service_urn=SERVICE_URN
    )
    documents.extend(row_documents)
    validate_documentary_recipe(service_recipe, {**sources, **rows})
    for lang, project in PROJECTS.items():
        directory = args.project_directory / project
        documents.append(
            (
                directory / (SERVICE_STEM + ".xml"),
                service_document(service_recipe, lang),
            )
        )
        documents.append(
            (
                directory / (PREVIOUS_STEM + ".xml"),
                append_to_opening(
                    etree.parse(str(directory / (PREVIOUS_STEM + ".xml"))).getroot(),
                    lang,
                ),
            )
        )
    # A standalone rebuild must not truncate an already accepted later stage.
    from .musaf_selichot import preserve_approved_selichot

    documents = [
        (
            path,
            preserve_approved_selichot(
                root, lang, args.source_root, args.project_directory
            )
            if path.stem == SERVICE_STEM
            else root,
        )
        for path, root in documents
        for lang in [next(k for k, v in PROJECTS.items() if v == path.parent.name)]
    ]
    apply_corrections(
        {
            str(path.relative_to(args.project_directory)): root
            for path, root in documents
            if path.stem == SERVICE_STEM
        },
        recipe.get("service_corrections", []),
    )
    # The isolation helper keys members by the recipe's original source stems.
    # Check corrected trees before the shared naming pass changes those paths.
    validate_amended_batch_isolation(
        service_recipe, batch, args.project_directory, documents
    )
    documents = normalize_document_names(documents)
    validate_output_ownership(documents)
    for path in write_documents(documents, validator=validate):
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
