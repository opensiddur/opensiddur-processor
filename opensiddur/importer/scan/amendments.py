"""Hash-bound final metadata amendments, after source association is complete.

The caller supplies reviewed bindings; this module does not infer provenance
from namespaces or silently repair an identity. A stale document rejects the
whole amendment before any tree is changed.
"""

import hashlib

from lxml import etree

from .authoring import remove_identity_source_attributes


def amend_identity_sources(documents, records, *, restore=False):
    """Apply reviewed identity-source removals to (relative path, root) pairs.

    Each record has ``path``, ``before_c14n_sha256`` and ``bindings`` containing
    zero-based ``element`` ordinals and exact ``source`` values. Ordinals alone
    are insufficient: the canonical XML preimage binds the complete document,
    including words, pointing, scope markers and attribute values.
    ``restore=True`` requires a reviewed ``after_c14n_sha256`` too, and restores
    the intermediate association attributes before replaying the original recipe.
    Neither direction is allowed to accept an unrelated or partly changed tree.
    """
    documents = list(documents)
    roots = {}
    root_ids = set()
    for path, root in documents:
        if root.getparent() is not None:
            raise ValueError("Amendment requires complete document roots")
        key = str(path)
        if key in roots:
            raise ValueError(f"Duplicate amendment document: {key}")
        if id(root) in root_ids:
            raise ValueError("Duplicate amendment root")
        root_ids.add(id(root))
        roots[key] = root
    prepared = []
    selected = set()
    for record in records:
        key = record["path"]
        if key in selected:
            raise ValueError(f"Duplicate amendment record: {key}")
        selected.add(key)
        if key not in roots:
            raise ValueError(f"Missing amendment document: {key}")
        root = roots[key]
        digest = hashlib.sha256(etree.tostring(root, method="c14n")).hexdigest()
        expected = "after_c14n_sha256" if restore else "before_c14n_sha256"
        if digest != record[expected]:
            raise ValueError(f"Stale source-amendment preimage: {key}")
        elements = list(root.iter())
        bindings = []
        for binding in record["bindings"]:
            index = binding["element"]
            if type(index) is not int or index < 0 or index >= len(elements):
                raise ValueError(f"Invalid source-amendment ordinal: {key}")
            bindings.append((elements[index], binding["source"]))
        # Validate on a copy so a later bad binding cannot partially amend the
        # caller's trees. The helper checks ownership and protected provenance.
        probe = etree.fromstring(etree.tostring(root))
        probe_elements = list(probe.iter())
        probe_bindings = [
            (probe_elements[b["element"]], b["source"]) for b in record["bindings"]
        ]
        if restore:
            for node, source in probe_bindings:
                if node.get("source") is not None:
                    raise ValueError(f"Source already present in restoration: {key}")
                node.set("source", source)
            # Validate restored provenance with exactly the forward safeguards.
            restored = etree.tostring(probe, method="c14n")
            remove_identity_source_attributes(probe, probe_bindings)
            if hashlib.sha256(restored).hexdigest() != record["before_c14n_sha256"]:
                raise ValueError(f"Restoration differs from reviewed preimage: {key}")
        else:
            remove_identity_source_attributes(probe, probe_bindings)
            if (
                "after_c14n_sha256" in record
                and hashlib.sha256(etree.tostring(probe, method="c14n")).hexdigest()
                != record["after_c14n_sha256"]
            ):
                raise ValueError(f"Amendment differs from reviewed result: {key}")
        prepared.append((root, bindings))
    count = 0
    for root, bindings in prepared:
        if restore:
            for node, source in bindings:
                node.set("source", source)
            count += len(bindings)
        else:
            count += remove_identity_source_attributes(root, bindings)
    return count
