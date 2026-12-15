"""Daytime documentary output conventions; source recipes retain their evidence."""

from opensiddur.importer.heidenheim_1965.identities import normalize_text_references
from opensiddur.importer.marmorstein_yom_kippur_eve.build import (
    normalize_document_names as normalize_names,
)
from opensiddur.importer.scan.authoring import ROLE, TEI


def normalize_document_names(documents):
    """Keep Name normalization and omit spoken-role analyses from this edition.

    Speaker captions remain local description notes. A legacy caption's role,
    if present in ana, is a correspondence; prayer words never become providers
    for an instruction-role identity. Other analysis URNs are retained.
    """
    documents = normalize_names(documents)
    for _, root in documents:
        normalize_text_references(root)
        omit_spoken_roles(root)
    return documents


def omit_spoken_roles(root):
    """Omit this edition's spoken-role analyses without altering other tokens."""
    for node in root.iter():
        analyses = node.get("ana", "").split()
        roles = [value for value in analyses if value.startswith(ROLE)]
        if not roles:
            continue
        if node.tag == "{" + TEI + "}note":
            if node.get("type") != "description" or len(set(roles)) != 1:
                raise ValueError("Ambiguous legacy speaker caption")
            if node.get("corresp") not in (None, roles[0]):
                raise ValueError("Conflicting speaker caption correspondence")
        retained = [value for value in analyses if value not in roles]
        if retained:
            node.set("ana", " ".join(retained))
        else:
            del node.attrib["ana"]
    return root
