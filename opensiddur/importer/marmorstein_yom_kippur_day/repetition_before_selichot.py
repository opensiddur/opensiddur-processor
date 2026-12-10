"""Render the reviewed repetition continuation before the Shacharit Selichot."""

import hashlib
import json
from functools import partial
from pathlib import Path

from opensiddur.common.validate_names import load_spellings, respell
from opensiddur.importer.marmorstein_yom_kippur_eve.build import (
    normalize_document_names,
)
from opensiddur.importer.scan.authoring import normalized_xml

from . import PROJECTS, ROOT_URN
from .continuation import (
    approved_recipe,
    rendered_sources,
    service_document,
)
from .continuation import main as build_continuation
from .printed_reprises import (
    amend_documents,
    normalized_snapshot,
    verified_initial_paths,
)
from .repetition import SERVICE_URN as PREVIOUS_SERVICE
from .repetition import source_witness

BATCH = "batches/repetition_s152_s205"
SERVICE_URN = ROOT_URN + "/shacharit/repetition_before_selichot"
SERVICE_STEM = "repetition_before_selichot_service"


def verified_initial_printings(source, project_directory, sources):
    batch = source / BATCH
    if not (batch / "encoding_recipe.json").is_file():
        return set()
    return verified_initial_paths(approved_recipe(batch), project_directory, sources)


def verify_regenerated_originals(source, project_directory, entries):
    """Check the exact output of each owning earlier stage before the full build writes."""
    from . import continuation, morning, pesuqei, repetition

    renderers = {
        Path(morning.BATCH).name: morning.literal_witness,
        Path(pesuqei.BATCH).name: pesuqei.source_witness,
        Path(continuation.BATCH).name: continuation.source_witness,
        Path(repetition.BATCH).name: repetition.source_witness,
    }
    spellings = load_spellings()
    wanted = {entry["current_stem"]: entry for entry in entries}
    found = set()
    for directory_name, renderer in renderers.items():
        batch = source / "batches" / directory_name
        path = batch / "encoding_recipe.json"
        if not path.is_file():
            continue
        candidate = json.loads(path.read_text(encoding="utf-8"))
        eligible = {
            respell(unit["stem"], spellings) for unit in candidate["units"]
        } & wanted.keys()
        if not eligible:
            continue
        if eligible & found:
            raise ValueError("Original printing has multiple owning source recipes")
        found.update(eligible)
        # The two older portfolios store their layout in the recipe separately
        # from the source transcription. Match their own approved-input contract.
        prior = approved_recipe(
            batch,
            literal_source=directory_name
            not in {Path(morning.BATCH).name, Path(pesuqei.BATCH).name},
        )
        if directory_name == Path(pesuqei.BATCH).name:
            prior = pesuqei.edition_contexts(prior)
        documents, _ = rendered_sources(prior, project_directory, renderer)
        regenerated = dict(normalize_document_names(documents))
        for stem in eligible:
            for lang, project in PROJECTS.items():
                original = wanted[stem]["original"][lang]
                snapshot = original["xml"].encode("utf-8")
                root = regenerated.get(project_directory / project / (stem + ".xml"))
                if (
                    hashlib.sha256(snapshot).hexdigest() != original["sha256"]
                    or root is None
                    or normalized_xml(root).encode("utf-8")
                    != normalized_snapshot(snapshot)
                ):
                    raise ValueError(
                        "Regenerated original printing differs from its reviewed snapshot"
                    )
    if found != wanted.keys():
        raise ValueError("Original printing requires a reviewed owning source recipe")


def verify_regenerated_callers(source, project_directory, recipe):
    """The two reviewed Nisḥmat callers must regenerate from their own service recipe."""
    from . import continuation

    callers = recipe["printing_initial_callers"]
    if any(
        item["stem"] != "nishmat_service"
        for language in callers.values()
        for item in language
    ):
        raise ValueError(
            "Unsupported earlier caller requires a reviewed owning service renderer"
        )
    earlier = approved_recipe(source / continuation.BATCH)
    for lang, snapshots in callers.items():
        for snapshot in snapshots:
            raw = snapshot["xml"].encode("utf-8")
            path = project_directory / PROJECTS[lang] / "nishmat_service.xml"
            root = continuation.service_document(earlier, lang)
            [(_, regenerated)] = normalize_document_names([(path, root)])
            if hashlib.sha256(raw).hexdigest() != snapshot["sha256"] or normalized_xml(
                regenerated
            ).encode("utf-8") != normalized_snapshot(raw):
                raise ValueError(
                    "Regenerated earlier caller differs from its reviewed snapshot"
                )


def preflight_existing_printings(source, project_directory):
    """Verify a consolidated project before earlier stages can rewrite its witnesses."""
    batch = source / BATCH
    if not (batch / "encoding_recipe.json").is_file():
        return
    recipe = approved_recipe(batch)
    entries = recipe.get("printing_reuses", [])
    if not entries:
        return
    verify_regenerated_originals(source, project_directory, entries)
    verify_regenerated_callers(source, project_directory, recipe)
    if not any(
        (project_directory / project / (entry["initial_stem"] + ".xml")).exists()
        or (project_directory / project / (SERVICE_STEM + ".xml")).exists()
        for entry in entries
        for project in PROJECTS.values()
    ):
        return
    documents, _ = rendered_sources(recipe, project_directory, source_witness)
    for lang, project in PROJECTS.items():
        base = project_directory / project
        documents.append(
            (
                base / (SERVICE_STEM + ".xml"),
                service_document(recipe, lang, service_urn=SERVICE_URN),
            )
        )
    # This reconstructs the reviewed wrapper, initial module and each changed
    # caller, and compares their bytes in memory. The preflight writes nothing.
    amend_documents(documents, recipe, project_directory, service_stem=SERVICE_STEM)


def main(argv=None):
    return build_continuation(
        argv,
        batch_name=BATCH,
        service_urn=SERVICE_URN,
        service_stem=SERVICE_STEM,
        after=PREVIOUS_SERVICE,
        source_renderer=source_witness,
        document_amender=partial(amend_documents, service_stem=SERVICE_STEM),
    )


if __name__ == "__main__":
    raise SystemExit(main())
