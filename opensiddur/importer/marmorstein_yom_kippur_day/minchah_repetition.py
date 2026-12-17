"""Batch configuration for the shared documentary continuation pipeline."""

from functools import partial

from opensiddur.importer.util.validation import validate

from . import ROOT_URN, continuation
from .roundtrip import stage_cli

BATCH = "batches/minchah_repetition_s542_s601"
SERVICE_URN = ROOT_URN + "/minchah/repetition"
SERVICE_STEM = "minchah_repetition_service"
PREVIOUS_URN = ROOT_URN + "/minchah"
PREVIOUS_STEM = "minchah_service"
CONFIG = {
    "batch_name": BATCH,
    "service_urn": SERVICE_URN,
    "service_stem": SERVICE_STEM,
    "previous_urn": PREVIOUS_URN,
    "previous_stem": PREVIOUS_STEM,
}
load_recipe = partial(
    continuation.load_documentary_recipe,
    extra_fields=("canonical_verse_projections",),
)
append_service = continuation.append_service


def preserve_repetition(root, lang, source_root, project_directory):
    """Use the shared continuation guard when rebuilding the preceding service."""
    return continuation.preserve_documentary_continuation(
        root, lang, source_root, project_directory, recipe_loader=load_recipe, **CONFIG
    )


def preserve_conclusion(root, lang, source_root, project_directory):
    from .minchah_close_neilah import preserve_conclusion as preserve

    return preserve(root, lang, source_root, project_directory)


@stage_cli
def main(argv=None):
    return continuation.main(
        argv,
        **CONFIG,
        documentary=True,
        recipe_loader=load_recipe,
        preserve_service=preserve_conclusion,
        validator=validate,
    )


if __name__ == "__main__":
    raise SystemExit(main())
