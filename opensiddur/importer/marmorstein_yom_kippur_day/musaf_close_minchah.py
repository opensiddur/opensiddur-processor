"""Render the Musaf conclusion and Minchah opening from source transcriptions.

Review decisions live with the source evidence. This stage validates its data and
outputs; it does not require an approval status or hash-bound review receipt.
"""

import argparse
from copy import deepcopy
from pathlib import Path

from lxml import etree

from opensiddur.common.constants import PROJECT_DIRECTORY, SOURCETEXTS_ROOT
from opensiddur.importer.util.validation import validate

from . import BOOK, PROJECTS, ROOT_URN
from .continuation import (
    append_service,
    literal_speaker_captions,
    load_documentary_recipe,
    rendered_sources,
    validate_batch_isolation,
    validate_documentary_destinations,
    validate_documentary_recipe,
)
from .encoding import normalize_document_names
from .musaf_continuation import (
    documentary_rows,
    documentary_views,
    service_document,
    source_witness,
)
from .musaf_selichot import SERVICE_STEM as MUSAF_PREVIOUS_STEM
from .musaf_selichot import SERVICE_URN as MUSAF_PREVIOUS_URN
from .roundtrip import stage_cli, write_documents

BATCH = "batches/musaf_close_minchah_s486_s541"
SERVICES = {
    "musaf_close": (ROOT_URN + "/musaf/conclusion", "musaf_conclusion_service"),
    "minchah": (ROOT_URN + "/minchah", "minchah_service"),
}


def load_recipe(batch):
    """Read authoring data without consulting historical review records."""
    recipe = load_documentary_recipe(
        batch,
        extra_fields={"service_titles", "draft_pending", "draft_requirements"},
        label="Musaf/Minchah",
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


def validate_output_ownership(documents):
    """Check exact source/structural identities before overwriting any file."""
    structural = {stem: urn for urn, stem in SERVICES.values()}
    structural.update({MUSAF_PREVIOUS_STEM: MUSAF_PREVIOUS_URN, "index": ROOT_URN})
    validate_documentary_destinations(documents, structural, label="Musaf/Minchah")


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
            service_root = service_document(order, lang, service_urn=urn)
            if phase == "minchah":
                from .minchah_repetition import preserve_repetition

                service_root = preserve_repetition(
                    service_root, lang, args.source_root, args.project_directory
                )
            documents.append(
                (
                    directory / (stem + ".xml"),
                    service_root,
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
