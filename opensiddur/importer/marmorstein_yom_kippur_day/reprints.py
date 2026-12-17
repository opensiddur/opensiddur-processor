"""Reprinted passages of the daytime volume transclude the passage's first printing.

The volume prints many short passages more than once: the confession at each service,
the closing verses of each Amidah, the invocation before each selichah. The text
identity stage (:mod:`.text_identities`) gives each printing its own passage file,
named under its place (``prayer:sarnu/musaf_yom_kippur``). Where a later printing has
exactly the words of an earlier one, in Hebrew and in English, it is the same text
printed again, so :data:`REPRINTS_FILE` folds it into the earlier printing, its
*home*, as Birnbaum's reprints were folded:

* The reprint's page breaks move into the home, at the same words, and every break
  of the home's text names its printing in ``@ed``: the edition, then the
  ``siddur:`` place that prints it (``ed="1965 yom_kippur/daytime/neilah/rows/…"``).
  :mod:`opensiddur.exporter.scan_links` then links, wherever the book sets the text,
  the scans of the printing it sets (see ``specs/SIDDUR_URN_SCHEME.md``).
* The call that set the reprint sets the home instead, and the reprint's passage file
  is removed, with every URN it named.

A pair whose words differ is an error: the table lists only exact reprints.
"""

import collections
import re
import unicodedata
from copy import deepcopy
from pathlib import Path

from lxml import etree

from opensiddur.common import urn_registry

from . import PROJECTS
from .text_identities import _SKIP, SIDDUR, TEXT, XML_ID, J, T, _place_inside

REPRINTS_FILE = Path(__file__).with_name("reprints.tsv")
EDITION = "1965"
_ROW_PLACE = re.compile(r"(?:row_)?[0-9]+")


def load_reprints(path=REPRINTS_FILE):
    """[(home, reprint)], text URN paths without the URN prefix, in table order."""
    pairs, seen = [], set()
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        home, reprint = line.split("\t")[:2]
        if reprint in seen:
            raise ValueError(f"{reprint} is folded twice")
        seen.add(reprint)
        pairs.append((home, reprint))
    reprints = {reprint for _, reprint in pairs}
    for home, _ in pairs:
        if home in reprints:
            raise ValueError(f"{home} is a home and a reprint")
    return pairs


def _root(document):
    body = document.find(f"{T}text/{T}body")
    division = body.find(f"{T}div") if body is not None else None
    return division


def _providers(documents):
    """Text path -> name of the file whose outermost division names it."""
    providers = {}
    for name, document in documents.items():
        division = _root(document)
        corresp = division.get("corresp") if division is not None else None
        if corresp and corresp.startswith(TEXT) and not corresp.startswith(SIDDUR):
            providers[corresp[len(TEXT) :]] = name
    return providers


def _rows(division):
    return [
        milestone
        for milestone in division.iter(f"{T}milestone")
        if milestone.get("unit") == "row" and milestone.get("corresp")
    ]


def _walk(element, started, visit):
    """Visit text and page breaks in document order from the element ``started`` names."""
    if element is started[1]:
        started[0] = True
    if not isinstance(element.tag, str):
        return
    if element.tag == f"{T}pb":
        if started[0]:
            visit("pb", element)
        return
    if element.tag in _SKIP or element.tag in (f"{T}note", f"{T}anchor"):
        return
    if started[0]:
        visit("text", element.text or "")
    for child in element:
        _walk(child, started, visit)
        if started[0]:
            visit("text", child.tail or "")


def _scan(division, marker):
    """(normalized text, [(page break, words before it)]) from ``marker`` on."""
    pieces, breaks, words = [], [], 0

    def visit(kind, value):
        nonlocal words
        if kind == "pb":
            breaks.append((value, words))
        else:
            pieces.append(value)
            words += len(urn_registry._WORD_RE.findall(value))

    _walk(division, [marker is None, marker], visit)
    text = " ".join(unicodedata.normalize("NFC", "".join(pieces)).split())
    return text, breaks


def _context(calls):
    """The `siddur:` place that sets these calls: their nearest common division."""
    places = None
    for call in calls:
        chain = [
            ancestor.get("corresp")[len(SIDDUR) :]
            for ancestor in call.iterancestors(f"{T}div")
            if (ancestor.get("corresp") or "").startswith(SIDDUR)
        ]
        places = chain if places is None else [p for p in places if p in chain]
    if not places:
        raise ValueError("No siddur: place sets " + calls[0].get("target"))
    # a row of its own is too narrow: the printing is the place the rows belong to
    for place in places:
        if not _ROW_PLACE.fullmatch(place.rsplit("/", 1)[-1]):
            return place
    return places[-1]


def _owner(target, providers):
    """The passage a target lies in: the longest provided path it names or lies below."""
    path = target.split("@")[0]
    if not path.startswith(TEXT):
        return None
    path = path[len(TEXT) :]
    while path:
        if path in providers:
            return path
        path = path.rpartition("/")[0]
    return None


def _calls(documents, path, providers):
    """[(document name, call)] of every j:transclude whose target lies in ``path``."""
    return [
        (name, call)
        for name, document in documents.items()
        for call in document.iter(f"{J}transclude")
        if _owner(call.get("target") or "", providers) == path
    ]


def _ed(place):
    return f"{EDITION} {place}"


def _insert_after(previous, new):
    parent = previous.getparent()
    parent.insert(parent.index(previous) + 1, new)
    new.tail, previous.tail = previous.tail, None


def _row_starts(division, rows):
    """Words of the passage before each row milestone."""
    starts, words = {}, 0
    wanted = set(rows)

    def visit(kind, value):
        nonlocal words
        if kind == "text":
            words += len(urn_registry._WORD_RE.findall(value))

    def walk(element):
        if element in wanted:
            starts[element] = words
        if not isinstance(element.tag, str) or element.tag in _SKIP:
            return
        if element.tag in (f"{T}note", f"{T}anchor"):
            return
        visit("text", element.text or "")
        for child in element:
            walk(child)
            visit("text", child.tail or "")

    walk(division)
    return [starts[row] for row in rows]


def fold(documents, home, reprint, project, places=None):
    """Fold one reprint into its home within one language's documents.

    ``places`` remembers the place that sets each home before any reprint joined it.
    Returns the name of the reprint's passage file (to remove) and the files changed,
    or None when neither printing is in this language.
    """
    places = {} if places is None else places
    providers = _providers(documents)
    home_file, reprint_file = providers.get(home), providers.get(reprint)
    if home_file is None and reprint_file is None:
        return None
    if home_file is None or reprint_file is None:
        raise ValueError(f"{project}: only one of {home}, {reprint} is printed")
    home_root = _root(documents[home_file])
    reprint_root = _root(documents[reprint_file])
    home_rows, reprint_rows = _rows(home_root), _rows(reprint_root)
    home_start = home_rows[0] if home_rows else None
    reprint_start = reprint_rows[0] if reprint_rows else None
    home_text, home_breaks = _scan(home_root, home_start)
    reprint_text, reprint_breaks = _scan(reprint_root, reprint_start)
    if home_text != reprint_text:
        raise ValueError(f"{project}: {reprint} does not reprint {home} exactly")

    # each call of the reprint sets a whole row, or the whole passage
    if (home, project) not in places:
        home_calls = [c for _, c in _calls(documents, home, providers)]
        if not home_calls:
            raise ValueError(f"{home} is not set anywhere")
        places[home, project] = _context(home_calls)
    home_place = places[home, project]
    reprint_calls = _calls(documents, reprint, providers)
    if not reprint_calls:
        raise ValueError(f"{reprint} is not set anywhere")
    row_of = {m.get("corresp"): index for index, m in enumerate(reprint_rows)}
    if len(reprint_rows) > 1:
        if _row_starts(reprint_root, reprint_rows) != _row_starts(home_root, home_rows):
            raise ValueError(f"{reprint} is not set in the rows of {home}")
    retarget = []
    for _, call in reprint_calls:
        target, _, edition = call.get("target").partition("@")
        if call.get("targetEnd") or (target != TEXT + reprint and target not in row_of):
            raise ValueError(f"{reprint} is set in part, by {call.get('target')}")
        if len(reprint_rows) > 1 and target not in row_of:
            raise ValueError(f"{reprint} is set whole across rows")
        retarget.append((call, row_of.get(target), edition))
    reprint_place = _context([call for _, call in reprint_calls])

    # the home's breaks name their printing, unless they already do
    for brk, _ in home_breaks:
        if brk.get("ed") == EDITION:
            brk.set("ed", _ed(home_place))
    # the reprint's breaks join them, at the same words
    at = collections.defaultdict(list)
    for brk, words in home_breaks:
        at[words].append(brk)
    for brk, words in reprint_breaks:
        new = deepcopy(brk)
        new.attrib.pop(XML_ID, None)
        new.tail = None
        new.set("ed", _ed(reprint_place))
        if at[words]:
            _insert_after(at[words][-1], new)
        else:
            marker = home_start if home_start is not None else home_root
            _place_inside(marker, words, 0, new)
        at[words].append(new)

    # its calls set the home
    for call, row, edition in retarget:
        if row is not None and len(reprint_rows) > 1:
            call.set("target", home_rows[row].get("corresp") + "@" + edition)
        elif home_rows:
            call.set("target", home_rows[0].get("corresp") + "@" + edition)
            if len(home_rows) > 1:
                call.set("targetEnd", home_rows[-1].get("corresp") + "@" + edition)
        else:
            call.set("target", TEXT + home + "@" + edition)
    callers = {name for name, _ in reprint_calls}
    return reprint_file, {home_file} | callers


def fold_reprints(project_directory, pairs=None):
    """Fold every listed reprint into its home, in both languages."""
    from opensiddur.importer.util.validation import validate

    from .roundtrip import write_documents

    pairs = load_reprints() if pairs is None else pairs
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
        removed, changed, places = [], set(), {}
        for home, reprint in pairs:
            folded = fold(documents, home, reprint, project, places)
            if folded is None:
                continue
            gone, touched = folded
            removed.append(gone)
            changed |= touched
            del documents[gone]
        write_documents(
            [(directory / name, documents[name]) for name in sorted(changed)],
            validator=validate,
            obsolete_paths=[directory / name for name in removed],
        )
        report[lang] = {"folded": len(removed), "files": len(changed)}
    return report
