"""Configure the shared pipeline for Minchah's conclusion and Neilah."""

import argparse
from functools import partial
from pathlib import Path

from opensiddur.common.constants import PROJECT_DIRECTORY, SOURCETEXTS_ROOT
from opensiddur.importer.util.validation import validate

from . import BOOK, ROOT_URN, continuation
from .minchah_repetition import SERVICE_STEM as PREVIOUS_STEM
from .minchah_repetition import SERVICE_URN as PREVIOUS_URN
from .roundtrip import stage_cli, write_documents

BATCH = "batches/minchah_close_neilah_s602_s659"
SERVICES = {
    "minchah_close": (
        ROOT_URN + "/minchah/repetition/conclusion",
        "minchah_conclusion_service",
    ),
    "neilah": (ROOT_URN + "/neilah", "neilah_service"),
}
PREDECESSORS = {
    "minchah_close": (PREVIOUS_URN, PREVIOUS_STEM),
    "neilah": (ROOT_URN, "index"),
}


def load_recipe(batch):
    """Load transcription authoring data, independently of review receipts."""
    recipe = continuation.load_documentary_recipe(
        batch,
        extra_fields={
            "service_titles",
            "canonical_wrappers",
            "canonical_verse_projections",
        },
        label="Minchah/Neilah",
    )
    continuation.validate_service_groups(recipe, SERVICES, label="Minchah/Neilah")
    return recipe


preserve_conclusion = partial(
    continuation.preserve_documentary_continuation,
    batch_name=BATCH,
    service_urn=SERVICES["minchah_close"][0],
    service_stem=SERVICES["minchah_close"][1],
    previous_urn=PREVIOUS_URN,
    previous_stem=PREVIOUS_STEM,
    recipe_loader=load_recipe,
)


@stage_cli
def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, default=SOURCETEXTS_ROOT)
    parser.add_argument("--project-directory", type=Path, default=PROJECT_DIRECTORY)
    args = parser.parse_args(argv)
    batch = args.source_root / BOOK / BATCH
    from .neilah_close import (
        ROOT_SERVICES,
        installed_root_witnesses,
        preserve_conclusion,
    )

    obsolete = []
    documents = continuation.documentary_grouped_documents(
        load_recipe(batch),
        batch,
        args.project_directory,
        services=SERVICES,
        predecessors=PREDECESSORS,
        source_root=args.source_root,
        preserve_services={"neilah": preserve_conclusion},
        following_services={"neilah": ROOT_SERVICES},
        following_witnesses=installed_root_witnesses(
            args.source_root, args.project_directory
        ),
        obsolete_paths=obsolete,
        label="Minchah/Neilah",
    )
    for path in write_documents(documents, validator=validate, obsolete_paths=obsolete):
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
