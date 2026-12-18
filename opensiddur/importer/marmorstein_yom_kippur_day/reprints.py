"""Reprinted passages of the daytime volume transclude the passage's first printing.

The volume prints many short passages more than once: the confession at each service,
the closing verses of each Amidah, the invocation before each selichah. The text
identity stage (:mod:`.text_identities`) gives each printing its own passage file,
named under its place (``prayer:sarnu/musaf_yom_kippur``). Where a later printing has
the words of an earlier one, it is the same text printed again, so
:data:`REPRINTS_FILE` folds it into the earlier printing, its *home*, as Birnbaum's
reprints were folded:

* The reprint's page breaks move into the home, before the same words, and every
  break of the home's text names its printing in ``@ed``: the edition, then the
  ``siddur:`` place that prints it (``ed="1965 yom_kippur/daytime/neilah/rows/…"``).
  :mod:`opensiddur.exporter.scan_links` then links, wherever the book sets the text,
  the scans of the printing it sets (see ``specs/SIDDUR_URN_SCHEME.md``).
* The call that set the reprint sets the home instead, and the reprint's passage file
  is removed, with every URN it named.
* A reprint whose Hebrew differs from the home's only in its pointing or its maqaf
  (the English the same) is the same text in another spelling. Each printing's
  spelling becomes a wording of the home (``tei:choice``/``j:option``, one option per
  printing, ``urn:x-opensiddur:condition:<home>/<printing>``), and the reprint's place
  declares its printing's wording around its call. The home's own wording is the
  registry default, so a place that declares nothing sets the first printing's words.

Any other difference is an error: the table lists only reprints.
"""

import re
from pathlib import Path

from lxml import etree

from opensiddur.importer.heidenheim_1965 import reprints as _shared

from . import PROJECTS

REPRINTS_FILE = Path(__file__).with_name("reprints.tsv")
#: The place qualifier of a printing's own text name (``…/musaf_yom_kippur_selichot_2``).
_PRINTING = re.compile(
    r"(?:shacharit|musaf|minchah|neilah|arvit)_yom_kippur"
    r"(?:_repetition|_selichot)?(?:_[0-9]+)?|yom_kippur_appendices(?:_[0-9]+)?"
)


def load_reprints(path=REPRINTS_FILE):
    """{home: [reprint, …]}, text URN paths without the URN prefix, in table order."""
    return _shared.load_reprints(path)


def printing_name(text, place):
    """The wording name of one printing: its text name's place qualifier, or its
    service's (``musaf_yom_kippur``) for a text named without one."""
    found = _PRINTING.findall(text)
    if found:
        return found[-1]
    parts = place.split("/")
    return f"{parts[2] if len(parts) > 2 else parts[-1]}_yom_kippur"


def fold_group(documents, home, reprints, project):
    """Fold a home's reprints into it within one language's documents.

    Returns (reprint files to remove, files changed, {wording condition: is the
    default}), or None when the home is not printed in this language.
    """
    return _shared.fold_group(documents, home, reprints, project, printing_name)


def fold_reprints(project_directory, groups=None):
    """Fold every listed reprint into its home, in both languages."""
    from opensiddur.importer.util.validation import validate

    from .roundtrip import write_documents

    groups = load_reprints() if groups is None else groups
    report = {}
    for lang, project in PROJECTS.items():
        directory = Path(project_directory) / project
        if not directory.exists():
            continue
        documents = {
            path.name: etree.fromstring(data)
            for path in sorted(directory.glob("*.xml"))
            if (data := path.read_bytes()).lstrip().startswith(b"<")
        }
        removed, changed, conditions = [], set(), {}
        for home, reprints in groups.items():
            folded = fold_group(documents, home, reprints, project)
            if folded is None:
                continue
            gone, touched, wordings = folded
            removed += gone
            changed |= touched
            conditions.update(wordings)
            for name in gone:
                del documents[name]
        write_documents(
            [(directory / name, documents[name]) for name in sorted(changed)],
            validator=validate,
            obsolete_paths=[directory / name for name in removed],
        )
        report[lang] = {"folded": len(removed), "files": len(changed)}
    return report
