"""Render the Musaf conclusion and Minchah opening from source transcriptions.

Review decisions live with the source evidence. This stage validates its data and
outputs; it does not require an approval status or hash-bound review receipt.
"""

import argparse
from pathlib import Path

from opensiddur.common.constants import PROJECT_DIRECTORY, SOURCETEXTS_ROOT
from opensiddur.importer.util.validation import validate

from . import BOOK, ROOT_URN
from .continuation import (
    append_service as append_service,
)
from .continuation import (
    documentary_grouped_documents,
    load_documentary_recipe,
    validate_service_groups,
)
from .continuation import (
    literal_speaker_captions as literal_speaker_captions,
)
from .continuation import (
    service_recipe as service_recipe,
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
    validate_service_groups(recipe, SERVICES, label="Musaf/Minchah")
    return recipe


@stage_cli
def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, default=SOURCETEXTS_ROOT)
    parser.add_argument("--project-directory", type=Path, default=PROJECT_DIRECTORY)
    args = parser.parse_args(argv)
    batch = args.source_root / BOOK / BATCH
    recipe = load_recipe(batch)
    from .minchah_repetition import preserve_repetition
    from .neilah_close import ROOT_SERVICES, installed_root_witnesses

    witnesses = installed_root_witnesses(args.source_root, args.project_directory)
    following = (ROOT_URN + "/neilah",)
    if witnesses:
        following += ROOT_SERVICES

    obsolete = []
    documents = documentary_grouped_documents(
        recipe,
        batch,
        args.project_directory,
        services=SERVICES,
        predecessors={
            "musaf_close": (MUSAF_PREVIOUS_URN, MUSAF_PREVIOUS_STEM),
            "minchah": (ROOT_URN, "index"),
        },
        source_root=args.source_root,
        preserve_services={"minchah": preserve_repetition},
        following_services={"minchah": following},
        following_witnesses=witnesses,
        obsolete_paths=obsolete,
        label="Musaf/Minchah",
    )
    for path in write_documents(documents, validator=validate, obsolete_paths=obsolete):
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
