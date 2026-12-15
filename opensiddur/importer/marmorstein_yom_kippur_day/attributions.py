"""Replay the reviewed final attribution amendment around the recipe pipeline."""

import hashlib
import json
from pathlib import Path

from lxml import etree

from opensiddur.importer.scan.amendments import amend_identity_sources

from .roundtrip import OWNED_PROJECTS

AMENDMENT = Path("encoding_amendments/urns_and_sources_20261214/identity_sources.json")


def amend_final_attributions(source, project_directory, *, restore=False):
    path = source / AMENDMENT
    if not path.exists():
        return 0
    amendment = json.loads(path.read_text(encoding="utf-8"))
    if amendment.get("status") != "reviewed_identity_source_bindings":
        raise ValueError("Final attribution bindings are not reviewed")
    documents, selected = [], []
    paths = set()
    # The original recipes retain the association metadata used by all stages.
    # Restore only a known amended preimage before replay; after replay every
    # selected file must exist and match the exact original canonical XML.
    for record in amendment["documents"]:
        relative = Path(record["path"])
        if (
            str(relative) != record["path"]
            or len(relative.parts) != 2
            or relative.parts[0] not in OWNED_PROJECTS
            or relative.suffix != ".xml"
        ):
            raise ValueError("Attribution amendment names an unowned document")
        if relative in paths:
            raise ValueError("Duplicate attribution amendment path")
        paths.add(relative)
        target = project_directory / relative
        if restore and not target.exists():
            continue
        root = etree.parse(str(target)).getroot()
        digest = hashlib.sha256(etree.tostring(root, method="c14n")).hexdigest()
        if restore and digest == record["before_c14n_sha256"]:
            continue
        documents.append((record["path"], root))
        selected.append(record)
    count = amend_identity_sources(documents, selected, restore=restore)
    # This serializer adds no normalization: the reviewed change is only the
    # selected optional source attributes. The shared API verifies both images.
    for relative, root in documents:
        target = project_directory / relative
        target.write_bytes(etree.tostring(root, encoding="utf-8") + b"\n")
    return count
