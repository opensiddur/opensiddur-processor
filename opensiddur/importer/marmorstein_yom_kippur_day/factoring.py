"""Apply explicit reviewed canonical-part transactions after rich recipe replay."""

import json
from pathlib import Path

from lxml import etree

from opensiddur.importer.heidenheim_1965.factoring import (
    factor_complete_container,
    factor_marked_spans,
    factor_whole_blocks,
    factor_whole_work,
)
from opensiddur.importer.heidenheim_1965.scripture_factoring import (
    align_partial_scripture_verse,
    factor_scripture_half_row,
    factor_scripture_printings,
    factor_scripture_range_row,
    factor_scripture_work,
)
from opensiddur.importer.scan.authoring import normalized_xml
from opensiddur.importer.util.validation import validate

from .roundtrip import OWNED_PROJECTS, write_documents

AMENDMENT = Path("encoding/canonical_factors.json")
SCRIPTURE_FACTORS = Path("encoding/scripture_factors.json")
COMPOSITION_FACTORS = Path("encoding/composition_factors.json")


def _owned_path(value, *, allow_index=False):
    if not isinstance(value, str):
        raise ValueError("Factoring output path must be a string")
    path = Path(value)
    if (
        str(path) != value
        or len(path.parts) != 2
        or path.parent.name not in OWNED_PROJECTS
        or path.suffix != ".xml"
        or (path.name == "index.xml" and not allow_index)
    ):
        raise ValueError("Factoring output is not an owned non-index XML document")
    return path


def include_factored_outputs(generated, factored, managed):
    """Admit new providers only through explicitly configured file ownership."""
    new = {_owned_path(str(path)) for path in factored - generated}
    if new and (managed is None or not new <= {Path(p) for p in managed}):
        raise ValueError("Canonical factoring changed an ungenerated document")
    generated.update(new)


def apply_reviewed_factors(
    source, project_directory, corpus_directory, *, manifest=AMENDMENT
):
    """Apply semantic factoring contracts to freshly generated current witnesses.

    Unrelated corpus providers supply collision and incoming-reference checks.
    All operations preflight before the validating writer publishes private output.
    """
    if manifest not in {AMENDMENT, SCRIPTURE_FACTORS, COMPOSITION_FACTORS}:
        raise ValueError("Unsupported factoring authoring input")
    manifest = Path(source) / manifest
    if not manifest.exists():
        return 0
    record = json.loads(manifest.read_text(encoding="utf-8"))
    transactions = record.get("transactions")
    if not isinstance(transactions, list) or not transactions:
        raise ValueError("Canonical factoring requires transactions")
    for transaction in transactions:
        if transaction.get("contract") in {"scripture-half-row", "scripture-range-row"}:
            for role in ("provider", "row"):
                _owned_path(transaction[role]["path"])
        if transaction.get("contract") == "scripture-partial":
            for binding in transaction["witnesses"].values():
                _owned_path(binding["path"])
        if transaction.get("contract") == "scripture-printings":
            witnesses = transaction.get("witnesses")
            if not isinstance(witnesses, dict) or not witnesses:
                raise ValueError("Scripture printings require bound edition witnesses")
            for binding in witnesses.values():
                _owned_path(binding["provider"])
                if transaction.get("shape") == "paired_groups":
                    _owned_path(binding["source"])
                    if alternate := binding.get("default_reading"):
                        _owned_path(alternate["source"])
                    continue
                keys = (
                    ("primary", "alternate")
                    if transaction["extent"]["kind"] == "scalar_verse"
                    else ("primary", "alternate", "rows")
                )
                for key in keys:
                    _owned_path(binding[key]["path"])
                if binding.get("shape") == "continuous":
                    _owned_path(binding["primary"]["caller"])
        for kind in ("providers", "callers", "documentary_callers"):
            if kind not in transaction:
                continue
            for binding in transaction[kind].values():
                _owned_path(binding["path"])
                if "source_path" in binding:
                    _owned_path(binding["source_path"])
    project_directory, corpus_directory = (
        Path(project_directory),
        Path(corpus_directory),
    )
    documents = {
        path.relative_to(corpus_directory): etree.parse(str(path)).getroot()
        for project in sorted(corpus_directory.iterdir())
        if project.is_dir() and project.name not in OWNED_PROJECTS
        # Enter a project root explicitly: a whole-corpus rglob would silently
        # skip linked dependency projects in isolated worktrees and fixtures.
        for path in sorted(project.rglob("*.xml"))
    }
    documents.update(
        (path.relative_to(project_directory), etree.parse(str(path)).getroot())
        for project in OWNED_PROJECTS
        for path in sorted((project_directory / project).rglob("*.xml"))
    )
    changed = {}
    for transaction in transactions:
        contracts = {
            "whole-blocks": factor_whole_blocks,
            "marked-spans": factor_marked_spans,
            "whole-work": factor_whole_work,
            "complete-container": factor_complete_container,
            "scripture-work": factor_scripture_work,
            "scripture-printings": factor_scripture_printings,
            "scripture-partial": align_partial_scripture_verse,
            "scripture-half-row": factor_scripture_half_row,
            "scripture-range-row": factor_scripture_range_row,
        }
        contract = transaction.get("contract", "whole-blocks")
        if contract not in contracts:
            raise ValueError("Unsupported reviewed canonical factoring contract")
        outputs, _ = contracts[contract](documents.items(), transaction)
        for path, root in outputs:
            # Bind the actual validating writer's serialized image, including
            # shared milestone, Unicode and divine-name normalization.
            root = etree.fromstring(
                normalized_xml(root, project=path.parent.name).encode("utf-8")
            )
            documents[path] = changed[path] = root
    write_documents(
        [(project_directory / path, root) for path, root in sorted(changed.items())],
        validator=validate,
    )
    return len(changed)
