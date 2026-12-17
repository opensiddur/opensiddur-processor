"""Apply the current shared Divine Name policy to generated edition witnesses."""

from pathlib import Path

from lxml import etree

from opensiddur.importer.util.divine_names import (
    mark_divine_names,
    unwrap_rejected_titles,
)
from opensiddur.importer.util.validation import validate

from .roundtrip import OWNED_PROJECTS, write_documents


def amend_reviewed_titles(source, project_directory, *, generated):
    """Normalize current trees; old catalog hashes and archived XML are QA only."""
    documents = []
    for relative in sorted(generated):
        relative = Path(relative)
        if (
            len(relative.parts) != 2
            or relative.parent.name not in OWNED_PROJECTS
            or relative.suffix != ".xml"
        ):
            raise ValueError(
                "Name policy requires an explicitly generated edition XML path"
            )
        path = Path(project_directory) / relative
        if not path.is_file():
            continue
        root = etree.parse(str(path)).getroot()
        before = etree.tostring(root)
        unwrap_rejected_titles(root, project=relative.parent.name)
        mark_divine_names(root, project=relative.parent.name)
        if etree.tostring(root) != before:
            documents.append((path, root))
    write_documents(documents, validator=validate)
    return len(documents)
