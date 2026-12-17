"""Configure shared documentary conversion for the volume's conclusion."""

import argparse
from functools import partial
from pathlib import Path

from opensiddur.common.constants import PROJECT_DIRECTORY, SOURCETEXTS_ROOT
from opensiddur.importer.util.validation import validate

from . import BOOK, ROOT_URN, continuation
from .expanded_closing import plan as expanded_closing_plan
from .roundtrip import stage_cli, write_documents, write_settings

BATCH = "batches/neilah_close_evening_appendices_s660_s703"
SERVICES = {
    "neilah_close": (ROOT_URN + "/neilah/conclusion", "neilah_conclusion_service"),
    "maariv": (ROOT_URN + "/maariv", "maariv_after_yom_kippur_service"),
    "moon": (ROOT_URN + "/appendices/moon_blessing", "moon_blessing_service"),
    "kaddish": (ROOT_URN + "/appendices/kaddish", "kaddish_appendix_service"),
    "memorial": (ROOT_URN + "/appendices/memorial", "memorial_service"),
}
ROOT_SERVICES = tuple(
    urn for phase, (urn, _) in SERVICES.items() if phase != "neilah_close"
)
PREDECESSORS = {
    phase: (ROOT_URN + "/neilah", "neilah_service")
    if phase == "neilah_close"
    else (ROOT_URN, "index")
    for phase in SERVICES
}
FOLLOWING_SERVICES = {
    phase: ROOT_SERVICES[ROOT_SERVICES.index(urn) + 1 :]
    for phase, (urn, _) in SERVICES.items()
    if phase != "neilah_close"
}


def load_recipe(batch):
    """Load source authoring without depending on historical review receipts."""
    recipe = continuation.load_documentary_recipe(
        batch,
        extra_fields={
            "service_titles",
            "canonical_wrappers",
            "canonical_verse_projections",
            "expanded_closing",
        },
        label="Neilah conclusion and appendices",
    )
    continuation.validate_service_groups(
        recipe, SERVICES, label="Neilah conclusion and appendices"
    )
    return recipe


def installed_root_witnesses(source_root, project_directory):
    """A partially installed tail must satisfy the complete reviewed source recipe."""
    from lxml import etree

    installed = any(
        (project_directory / project / (stem + ".xml")).exists()
        for project in continuation.PROJECTS.values()
        for _, stem in SERVICES.values()
    ) or any(
        node.get("target", "").partition("@")[0] in ROOT_SERVICES
        for project in continuation.PROJECTS.values()
        if (path := project_directory / project / "index.xml").exists()
        for node in etree.parse(str(path)).iter(
            "{http://jewishliturgy.org/ns/jlptei/2}transclude"
        )
    )
    if not installed:
        return {}
    recipe = load_recipe(source_root / BOOK / BATCH)
    roots = {
        phase: value for phase, value in SERVICES.items() if phase != "neilah_close"
    }
    return continuation.reviewed_following_witnesses(recipe, roots, project_directory)


preserve_conclusion = partial(
    continuation.preserve_documentary_continuation,
    batch_name=BATCH,
    service_urn=SERVICES["neilah_close"][0],
    service_stem=SERVICES["neilah_close"][1],
    previous_urn=ROOT_URN + "/neilah",
    previous_stem="neilah_service",
    recipe_loader=load_recipe,
)


@stage_cli
def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, default=SOURCETEXTS_ROOT)
    parser.add_argument("--project-directory", type=Path, default=PROJECT_DIRECTORY)
    args = parser.parse_args(argv)
    batch = args.source_root / BOOK / BATCH
    recipe = load_recipe(batch)
    obsolete = []
    documents = continuation.documentary_grouped_documents(
        recipe,
        batch,
        args.project_directory,
        services=SERVICES,
        predecessors=PREDECESSORS,
        source_root=args.source_root,
        following_services=FOLLOWING_SERVICES,
        obsolete_paths=obsolete,
        label="Neilah conclusion and appendices",
    )
    expanded_documents, expanded_settings = expanded_closing_plan(
        recipe, args.project_directory
    )
    documents.extend(expanded_documents)
    if len({path for path, _ in documents}) != len(documents):
        raise ValueError("Expanded closing collides with another generated document")
    for path in write_documents(documents, validator=validate, obsolete_paths=obsolete):
        print(path)
    for path, text in expanded_settings:
        write_settings(path, text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
