"""Hash-bound final metadata amendments, after source association is complete.

The caller supplies reviewed bindings; this module does not infer provenance
from namespaces or silently repair an identity. A stale document rejects the
whole amendment before any tree is changed.
"""

import hashlib
import re

from lxml import etree

from .authoring import remove_identity_source_attributes


def remap_text_references(root, mappings, *, exact=False):
    """Apply explicit canonical identity changes to XML reference fields only.

    This does not infer genre, change words, or authenticate a snapshot. Callers
    must verify historical bytes before normalizing them. Descendants and witness
    qualifiers retain their suffixes; unrelated longer incipits are untouched.
    Reject ambiguous or chained rules before changing any field.
    """
    from opensiddur.common.urn_registry import COMPONENT_RE, parse_urn

    rules = tuple(mappings.items())
    for old, new in rules:
        for value in (old, new):
            if not isinstance(value, str):
                raise ValueError("Identity amendment URNs must be strings")
            urn = parse_urn(value)
            if (
                urn.type != "text"
                or urn.namespace not in {"prayer", "poem"}
                or not urn.path
                or any(not COMPONENT_RE.fullmatch(part) for part in urn.path)
                or str(urn) != value
                or urn.project is not None
                or urn.fragment is not None
                or value.endswith("/")
            ):
                raise ValueError("Identity amendment requires plain liturgical URNs")
    for old, new in rules:
        for other, _ in rules:
            if not exact and old != other and old.startswith(other + "/"):
                raise ValueError("Overlapping identity amendment roots")
            if new == other or new.startswith(other + "/"):
                raise ValueError("Chained identity amendments are ambiguous")

    def token(value):
        condition = value.startswith("urn:x-opensiddur:condition:")
        text = value.replace(":condition:", ":text:", 1) if condition else value
        for old, new in rules:
            if text == old or (
                text.startswith(old)
                and text[len(old) : len(old) + 1]
                in ({"@", "#"} if exact else {"/", "@", "#"})
            ):
                text = new + text[len(old) :]
                break
        return text.replace(":text:", ":condition:", 1) if condition else text

    def references(value):
        return re.sub(r"\S+", lambda match: token(match.group()), value)

    count = 0
    for node in root.iter():
        for key in ("corresp", "target", "targetEnd", "source", "ref", "ana"):
            before = node.get(key)
            if before is not None and (after := references(before)) != before:
                node.set(key, after)
                count += 1
        if (
            node.tag == "{http://www.tei-c.org/ns/1.0}idno"
            and node.get("type") == "urn"
            and node.text
            and (after := references(node.text)) != node.text
        ):
            node.text = after
            count += 1
    return count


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


def amend_caption_attributes(documents, records):
    """Apply reviewed role/type corrections while retaining reusable captions.

    Full document pre/postimages bind every word, choice, source link and scope.
    Only an inline speaker note's role identity or normative description type
    can change. No role deletion, spoken-word annotation or namespace inference
    is supported. Check all records on copies before mutating any input tree.
    """
    documents = list(documents)
    roots = {str(path): root for path, root in documents}
    if len(roots) != len(documents) or len({id(r) for r in roots.values()}) != len(
        roots
    ):
        raise ValueError("Duplicate caption amendment document")
    prepared, selected = [], set()
    t = "{http://www.tei-c.org/ns/1.0}"
    role = re.compile(r"urn:x-opensiddur:instruction:role/[a-z][a-z_]*")
    for record in records:
        key = record["path"]
        if key in selected or key not in roots:
            raise ValueError("Duplicate or missing caption amendment document")
        selected.add(key)
        root = roots[key]
        if root.getparent() is not None:
            raise ValueError("Caption amendment requires a whole document")
        if (
            hashlib.sha256(etree.tostring(root, method="c14n")).hexdigest()
            != record["before_c14n_sha256"]
        ):
            raise ValueError("Stale caption amendment preimage")
        probe = etree.fromstring(etree.tostring(root))
        nodes = list(probe.iter())
        changes, seen = [], set()
        for binding in record["bindings"]:
            index, attribute = binding["element"], binding["attribute"]
            if (
                type(index) is not int
                or index < 0
                or index >= len(nodes)
                or (index, attribute) in seen
            ):
                raise ValueError("Invalid or duplicate caption amendment binding")
            seen.add((index, attribute))
            node = nodes[index]
            before, after = binding["before"], binding["after"]
            if (
                node.tag != t + "note"
                or node.get("type") not in {"description", "instruction"}
                or not any(a.tag == t + "body" for a in node.iterancestors())
                or any(a.tag == t + "standOff" for a in node.iterancestors())
                or not role.fullmatch(node.get("corresp", ""))
                or not "".join(node.itertext()).strip()
                or node.get("target") is not None
                or node.get("targetEnd") is not None
                or any(
                    child.tag
                    not in {
                        t + name
                        for name in (
                            "choice",
                            "abbr",
                            "expan",
                            "sic",
                            "corr",
                            "orig",
                            "reg",
                            "foreign",
                            "seg",
                            "hi",
                            "lb",
                            "pc",
                            "num",
                        )
                    }
                    for child in node.iterdescendants()
                )
                or node.get(attribute) != before
                or before == after
            ):
                raise ValueError("Unsafe or stale speaker caption binding")
            if attribute == "corresp":
                if not isinstance(after, str) or not role.fullmatch(after):
                    raise ValueError(
                        "Speaker caption requires a reusable role identity"
                    )
            elif attribute == "type":
                if (before, after) != ("instruction", "description"):
                    raise ValueError("Unsupported speaker caption type correction")
            else:
                raise ValueError("Unsupported speaker caption attribute")
            changes.append((index, attribute, after))
        for index, attribute, after in changes:
            nodes[index].set(attribute, after)
        if (
            hashlib.sha256(etree.tostring(probe, method="c14n")).hexdigest()
            != record["after_c14n_sha256"]
        ):
            raise ValueError("Caption amendment differs from its reviewed result")
        prepared.append((root, changes))
    count = 0
    for root, changes in prepared:
        nodes = list(root.iter())
        for index, attribute, after in changes:
            nodes[index].set(attribute, after)
            count += 1
    return count
