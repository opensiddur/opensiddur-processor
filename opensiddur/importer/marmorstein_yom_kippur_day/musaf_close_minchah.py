"""Render the Musaf conclusion and Minchah opening from source transcriptions.

Review decisions live with the source evidence. This stage validates its data and
outputs; it does not require an approval status or hash-bound review receipt.
"""

import argparse
import json
from copy import deepcopy
from pathlib import Path

from lxml import etree

from opensiddur.common.constants import PROJECT_DIRECTORY, SOURCETEXTS_ROOT
from opensiddur.importer.scan.authoring import normalized_xml
from opensiddur.importer.util.validation import validate

from . import BOOK, PROJECTS, ROOT_URN
from .continuation import (
    rendered_sources,
    validate_batch_isolation,
    validate_documentary_recipe,
)
from .encoding import normalize_document_names
from .musaf_continuation import (
    check_service_provider,
    documentary_rows,
    documentary_views,
    service_document,
    source_witness,
)
from .musaf_opening import validate_destinations
from .musaf_selichot import SERVICE_STEM as MUSAF_PREVIOUS_STEM
from .musaf_selichot import SERVICE_URN as MUSAF_PREVIOUS_URN
from .roundtrip import stage_cli, write_documents
from .shacharit_close import NS, T

BATCH = "batches/musaf_close_minchah_s486_s541"
SERVICES = {
    "musaf_close": (ROOT_URN + "/musaf/conclusion", "musaf_conclusion_service"),
    "minchah": (ROOT_URN + "/minchah", "minchah_service"),
}


def load_recipe(batch):
    """Read authoring data without consulting historical review records."""
    recipe = json.loads((batch / "encoding_recipe.json").read_text(encoding="utf-8"))
    allowed = {
        "status",
        "scope",
        "title",
        "service_titles",
        "units",
        "order",
        "corrections",
        "draft_pending",
        "draft_requirements",
        "inputs",
        "guidelines",
        "source_model",
        "source_span_ledger",
        "identity_evidence",
        "authoring_notes",
    }
    if set(recipe) - allowed:
        raise ValueError(
            "Unsupported Musaf/Minchah recipe fields: "
            + ", ".join(sorted(set(recipe) - allowed))
        )
    titles = recipe.get("service_titles", {})
    if set(titles) != set(SERVICES) or any(
        set(title) != set(PROJECTS)
        or any(
            not isinstance(value, str) or not value.strip() for value in title.values()
        )
        for title in titles.values()
    ):
        raise ValueError(
            "Musaf/Minchah requires a title in each language for both services"
        )
    units = {unit["stem"]: unit for unit in recipe["units"]}
    if len(units) != len(recipe["units"]):
        raise ValueError("Duplicate source filename in Musaf/Minchah recipe")
    phases = {}
    for item in recipe["order"]:
        phase = item["service"]
        if phase not in SERVICES or item["key"] not in units:
            raise ValueError("Unknown service or source in Musaf/Minchah order")
        if phases.setdefault(item["key"], phase) != phase:
            raise ValueError("A documentary source occurrence belongs to one service")
    if set(phases) != set(units) or set(phases.values()) != set(SERVICES):
        raise ValueError("Musaf/Minchah must account for every source in both services")
    sequence = [item["service"] for item in recipe["order"]]
    first_minchah = sequence.index("minchah")
    if "musaf_close" in sequence[first_minchah:]:
        raise ValueError("Musaf conclusion cannot follow Minchah")
    return recipe


def service_recipe(recipe, phase):
    """Select one structural service without changing its source unit order."""
    selected = deepcopy(recipe)
    selected["title"] = selected["service_titles"][phase]
    selected["order"] = [item for item in selected["order"] if item["service"] == phase]
    stems = {item["key"] for item in selected["order"]}
    selected["units"] = [unit for unit in selected["units"] if unit["stem"] in stems]
    return selected


def literal_speaker_captions(documents):
    """Keep this batch's printed captions local rather than substitutable roles."""
    for _, root in documents:
        for note in root.xpath(
            "//tei:note[@type='description'][@corresp]", namespaces=NS
        ):
            identities = [
                identity
                for identity in note.get("corresp").split()
                if not identity.startswith("urn:x-opensiddur:instruction:role/")
            ]
            if identities:
                note.set("corresp", " ".join(identities))
            else:
                note.attrib.pop("corresp")
    return documents


def append_service(root, lang, expected_root, target):
    """Append one edition-qualified call, preserving existing words and scope."""
    check_service_provider(root, lang, expected_root)
    root = etree.fromstring(normalized_xml(deepcopy(root)).encode("utf-8"))
    section = root.find(T + "text/" + T + "body/" + T + "div")
    if section is None or section.get("corresp") != expected_root:
        raise ValueError("Service append requires its exact structural provider")
    destination = target + "@" + PROJECTS[lang]
    calls = root.xpath(
        ".//j:transclude[@target=$target]", namespaces=NS, target=destination
    )
    if calls:
        if (
            len(calls) != 1
            or calls[0].getparent() is not section
            or calls[0] is not section[-1]
            or calls[0].get("type", "external") != "external"
        ):
            raise ValueError("Appended service must occur exactly once at the end")
        return root
    etree.SubElement(
        section, "{" + NS["j"] + "}transclude", target=destination, type="external"
    )
    return root


def validate_output_ownership(documents):
    """Check exact source/structural identities before overwriting any file."""
    paths = [path for path, _ in documents]
    if len(paths) != len(set(paths)):
        raise ValueError("Duplicate Musaf/Minchah output path")
    structural = {stem: urn for urn, stem in SERVICES.values()}
    structural.update({MUSAF_PREVIOUS_STEM: MUSAF_PREVIOUS_URN, "index": ROOT_URN})
    validate_destinations(
        [(path, root) for path, root in documents if path.stem not in structural],
        allow_apparatus=True,
    )
    for path, root in documents:
        if path.stem not in structural:
            continue
        lang = next(
            (lang for lang, project in PROJECTS.items() if project == path.parent.name),
            None,
        )
        if lang is None:
            raise ValueError("Unknown Musaf/Minchah destination project")
        expected = structural[path.stem]
        check_service_provider(root, lang, expected)
        if path.exists():
            check_service_provider(etree.parse(str(path)).getroot(), lang, expected)


@stage_cli
def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, default=SOURCETEXTS_ROOT)
    parser.add_argument("--project-directory", type=Path, default=PROJECT_DIRECTORY)
    args = parser.parse_args(argv)
    batch = args.source_root / BOOK / BATCH
    recipe = load_recipe(batch)
    previous_documents = []
    documents, sources = rendered_sources(
        recipe, args.project_directory, source_witness
    )
    validate_documentary_recipe(recipe, sources)
    validate_batch_isolation(recipe, batch, args.project_directory, sources)
    for phase, (urn, stem) in SERVICES.items():
        selected = service_recipe(recipe, phase)
        for unit in selected["units"]:
            unit["documentary_preserve_source_rows"] = True
        views_recipe, views = documentary_views(selected, sources)
        row_documents, rows, order, _ = documentary_rows(
            views_recipe, views, args.project_directory, service_urn=urn
        )
        documents.extend(row_documents)
        validate_documentary_recipe(order, {**sources, **rows})
        for lang, project in PROJECTS.items():
            directory = args.project_directory / project
            documents.append(
                (
                    directory / (stem + ".xml"),
                    service_document(order, lang, service_urn=urn),
                )
            )
            previous_stem, previous_urn = (
                (MUSAF_PREVIOUS_STEM, MUSAF_PREVIOUS_URN)
                if phase == "musaf_close"
                else ("index", ROOT_URN)
            )
            path = directory / (previous_stem + ".xml")
            if not path.is_file():
                raise ValueError("Missing preceding structural provider: " + str(path))
            previous_documents.append(
                (
                    path,
                    append_service(
                        etree.parse(str(path)).getroot(), lang, previous_urn, urn
                    ),
                )
            )
    # Local captions belong to new sources/rows/services only. Never rewrite
    # captions in the earlier providers merely because they acquire a final call.
    documents = literal_speaker_captions(documents) + previous_documents
    documents = normalize_document_names(documents)
    validate_output_ownership(documents)
    for path in write_documents(documents, validator=validate):
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
