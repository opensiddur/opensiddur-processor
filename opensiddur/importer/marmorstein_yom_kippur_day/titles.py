"""Replay reviewed title-wrapper corrections after documentary recipe guards."""

import hashlib
import io
import json
import tarfile
from pathlib import Path

from lxml import etree

from opensiddur.importer.util.divine_names import unwrap_rejected_titles
from opensiddur.importer.util.validation import validate

from .factoring import _owned_path
from .roundtrip import OWNED_PROJECTS, write_documents

AMENDMENT = Path(
    "encoding_amendments/urns_and_sources_20261214/divine_title_policy/cleanup.json"
)


def _digest(root):
    return hashlib.sha256(etree.tostring(root, method="c14n")).hexdigest()


def amend_reviewed_titles(source, project_directory, *, restore=False):
    """Require exact pre/postimages and preserve historical recipe inputs.

    Restoration uses only authenticated preimages that independently reproduce
    the approved cleanup. No unreviewed annotation or unrelated file is touched.
    Every record is checked before any output is written.
    """
    manifest = Path(source) / AMENDMENT
    if not manifest.exists():
        return 0
    record = json.loads(manifest.read_text(encoding="utf-8"))
    if record.get("status") != "reviewed_divine_title_cleanup":
        raise ValueError("Title cleanup is not reviewed")
    records = record.get("documents")
    if not isinstance(records, list) or not records:
        raise ValueError("Title cleanup requires documents")
    from opensiddur.importer.util import (
        divine_name_context_data,
        divine_name_title_context_data,
    )

    for key, module in (
        ("positive_catalog_sha256", divine_name_context_data),
        ("rejected_catalog_sha256", divine_name_title_context_data),
    ):
        if hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest() != record.get(
            key
        ):
            raise ValueError("Title replay catalog differs from reviewed code")
    archive_bytes = manifest.with_name("cleanup_preimages.tar.gz").read_bytes()
    if hashlib.sha256(archive_bytes).hexdigest() != record.get("preimages_sha256"):
        raise ValueError("Title preimages differ from reviewed archive")
    prepared, paths = [], set()
    with tarfile.open(fileobj=io.BytesIO(archive_bytes), mode="r:gz") as archive:
        members = archive.getmembers()
        if any(not member.isfile() for member in members):
            raise ValueError("Title preimage archive contains non-files")
        if len({member.name for member in members}) != len(members):
            raise ValueError("Duplicate title preimage archive entry")
        if {member.name for member in members} != {r["path"] for r in records}:
            raise ValueError("Title archive ownership differs from manifest")
        for binding in records:
            relative = _owned_path(binding["path"])
            if relative in paths:
                raise ValueError("Duplicate title cleanup path")
            paths.add(relative)
            before = etree.fromstring(archive.extractfile(str(relative)).read())
            if _digest(before) != binding["before_c14n_sha256"]:
                raise ValueError("Title preimage hash mismatch")
            after = etree.fromstring(etree.tostring(before))
            removed = unwrap_rejected_titles(after, project=relative.parent.name)
            if type(binding["removed_wrappers"]) is not int or removed < 1:
                raise ValueError("Title cleanup requires a positive wrapper count")
            if removed != binding["removed_wrappers"]:
                raise ValueError("Title cleanup count differs from reviewed result")
            if _digest(after) != binding["after_c14n_sha256"]:
                raise ValueError("Title postimage differs from reviewed result")
            target = Path(project_directory) / relative
            if restore and not target.exists():
                continue
            current = etree.parse(str(target)).getroot()
            expected, result = (after, before) if restore else (before, after)
            if _digest(current) == _digest(result):
                continue
            if _digest(current) != _digest(expected):
                raise ValueError("Unknown title cleanup preimage: " + str(relative))
            prepared.append((target, result))
    if restore:
        for target, root in prepared:
            target.write_bytes(etree.tostring(root, encoding="utf-8") + b"\n")
    else:
        # The ordinary serializer must agree with the reviewed postimage too.
        from opensiddur.importer.scan.authoring import normalized_xml

        for target, root in prepared:
            relative = target.relative_to(project_directory)
            binding = next(r for r in records if r["path"] == str(relative))
            serialized = etree.fromstring(normalized_xml(root).encode())
            if _digest(serialized) != binding["after_c14n_sha256"]:
                raise ValueError("Title serializer changed the reviewed result")
        # Reject any newly introduced rejected title outside the exact transaction.
        # All checks precede writes and the build's atomic promotion.
        from opensiddur.importer.util.divine_names import rejected_title_marks

        replacements = {target: root for target, root in prepared}
        for project in OWNED_PROJECTS:
            for target in (Path(project_directory) / project).glob("*.xml"):
                root = replacements.get(target)
                if root is None:
                    root = etree.parse(str(target)).getroot()
                if rejected_title_marks(root, project=project):
                    raise ValueError(
                        "Unreviewed remaining title wrapper: " + str(target)
                    )
        write_documents(prepared, validator=validate)
    return len(prepared)
