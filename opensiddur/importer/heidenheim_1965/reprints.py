"""Fold a passage's reprints into its first printing (shared by the 1965 volumes).

A volume of the Heidenheim–Marmorstein Mahzor prints many passages more than once.
Once every printing has its own text name (``prayer:…/<service>_<occasion>``), a
printing with the words of an earlier one is the same text printed again, and
:func:`fold_group` folds it into the earlier printing, its *home*:

* The reprint's page breaks move into the home, before the same words, and every
  break of the home's text names its printing in ``@ed``: the edition, then the
  ``siddur:`` place that prints it (``ed="1965 <place>"``).
  :mod:`opensiddur.exporter.scan_links` then links, wherever the book sets the text,
  the scans of the printing it sets (see ``specs/SIDDUR_URN_SCHEME.md``).
* The call that set the reprint sets the home instead, and the reprint's passage
  file is removed, with every URN it named.
* A reprint whose Hebrew differs from the home's only in its pointing or its maqaf
  (the English the same) is the same text in another spelling. Each printing's
  spelling becomes a wording of the home (``tei:choice``/``j:option``, one option per
  printing, ``urn:x-opensiddur:condition:<home>/<printing>``), and the reprint's place
  declares its printing's wording around its call. The home's own wording is the
  registry default, so a place that declares nothing sets the first printing's words.

Any other difference is an error: a table lists only reprints.
"""

import collections
import re
import unicodedata
from copy import deepcopy
from pathlib import Path

from lxml import etree

TEXT = "urn:x-opensiddur:text:"
SIDDUR = TEXT + "siddur:"
T = "{http://www.tei-c.org/ns/1.0}"
J = "{http://jewishliturgy.org/ns/jlptei/2}"
XML_ID = "{http://www.w3.org/XML/1998/namespace}id"
#: Elements a passage's words skip: pagination and editorial apparatus.
_SKIP = {
    T + name
    for name in (
        "fw",
        "label",
        "figDesc",
        "pb",
        "fs",
        "teiHeader",
        "standOff",
        "head",
        "trailer",
        "ref",
    )
}
EDITION = "1965"
CONDITION = "urn:x-opensiddur:condition:"
_ROW_PLACE = re.compile(r"(?:row_)?[0-9]+")
#: Hebrew points and accents: part of a word (maqaf, paseq and sof pasuq are not).
_POINTS = "\u0591-\u05bd\u05bf\u05c1\u05c2\u05c4\u05c5\u05c7"
#: A word: letters with their points, so that a reprint's pointing keeps its count.
WORD = re.compile(rf"[\w{_POINTS}]+")
_POINT = re.compile(rf"[{_POINTS}]")


def load_reprints(path):
    """{home: [reprint, …]}, text URN paths without the URN prefix, in table order."""
    groups, seen = {}, set()
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        home, reprint = line.split("\t")[:2]
        if reprint in seen:
            raise ValueError(f"{reprint} is folded twice")
        seen.add(reprint)
        groups.setdefault(home, []).append(reprint)
    for home in groups:
        if home in seen:
            raise ValueError(f"{home} is a home and a reprint")
    return groups


def _root(document):
    body = document.find(f"{T}text/{T}body")
    return body.find(f"{T}div") if body is not None else None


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


def _note(element):
    """A note, or an anchor's standoff notes, as words that can be compared."""
    notes = [element]
    if element.tag == f"{T}anchor":
        target = "#" + (element.get(XML_ID) or "")
        notes = [
            note
            for note in element.getroottree().iter(f"{T}note")
            if target in (note.get("target") or "").split()
        ]
    return tuple(
        (note.get("type"), " ".join("".join(note.itertext()).split())) for note in notes
    )


def _count(starts, at):
    return sum(1 for start in starts if start < at)


class _Text:
    """A passage's words from a marker on: its text slots, page breaks and words."""

    def __init__(self, division, marker=None):
        self.slots, breaks, marks, self.notes = [], [], {}, []
        pieces, length = [], 0
        started = marker is None

        def add(element, attribute):
            nonlocal length
            value = getattr(element, attribute) or ""
            self.slots.append((element, attribute, length))
            pieces.append(value)
            length += len(value)

        def walk(element):
            nonlocal started
            if element is marker:
                started = True
            if not isinstance(element.tag, str):
                return
            if element.tag == f"{T}milestone" and element.get("unit") == "row":
                marks[element] = length
            if element.tag == f"{T}pb":
                if started:
                    breaks.append((element, length))
                return
            if element.tag in (f"{T}note", f"{T}anchor"):
                if started:
                    self.notes.append(_note(element))
                return
            if element.tag in _SKIP:
                return
            if started:
                add(element, "text")
            for child in element:
                walk(child)
                if started:
                    add(child, "tail")

        walk(division)
        self.string = "".join(pieces)
        self.words = [(m.start(), m.end()) for m in WORD.finditer(self.string)]
        starts = [start for start, _ in self.words]
        # a break stands before the words that begin at or after it
        self.breaks = [(brk, _count(starts, at)) for brk, at in breaks]
        self.row_starts = {row: _count(starts, at) for row, at in marks.items()}

    def text(self):
        return " ".join(unicodedata.normalize("NFC", self.string).split())

    def word(self, index):
        start, end = self.words[index]
        return unicodedata.normalize("NFC", self.string[start:end])

    def gap(self, index):
        """What separates word ``index`` from the next, spaces folded."""
        start, end = self.words[index][1], self.words[index + 1][0]
        return " ".join(self.string[start:end].split())

    def trailing(self):
        """The punctuation that closes the last word (``:`` or ``׃``)."""
        if not self.words:
            return ""
        return self.punctuation(len(self.words) - 1)

    def punctuation(self, index):
        """The punctuation written right after word ``index``, before any space."""
        return re.match(r"[^\s\w]*", self.string[self.words[index][1] :]).group()

    def end(self, last, trailing=False):
        """Where word ``last`` ends, with the punctuation after it if ``trailing``."""
        end = self.words[last][1]
        if trailing:
            end += len(self.punctuation(last))
        return end

    def start(self, first):
        """Where word ``first`` begins; past the last word, where the closing
        punctuation begins."""
        if first == len(self.words):
            return self.words[-1][1]
        return self.words[first][0]

    def span(self, first, last, trailing=False):
        start, end = self.start(first), self.end(last, trailing)
        return " ".join(unicodedata.normalize("NFC", self.string[start:end]).split())

    def offset(self, word):
        """Where word ``word`` begins (the end, past the last word)."""
        return self.words[word][0] if word < len(self.words) else len(self.string)

    def slot(self, offset, end=None):
        """(element, attribute, offset within it) holding ``offset`` to ``end``."""
        end = offset if end is None else end
        for element, attribute, start in reversed(self.slots):
            if start <= offset:
                value = getattr(element, attribute) or ""
                if end > start + len(value):
                    return None
                return element, attribute, offset - start
        return None


def _unpointed(text):
    return " ".join(_POINT.sub("", text).replace("\u05be", " ").split())


def _put(slot, new, length=0):
    """Insert ``new`` at a slot offset, replacing ``length`` characters there."""
    element, attribute, cut = slot
    value = getattr(element, attribute) or ""
    setattr(element, attribute, value[:cut] or None)
    new.tail = value[cut + length :] or None
    if attribute == "text":
        element.insert(0, new)
    else:
        parent = element.getparent()
        parent.insert(parent.index(element) + 1, new)


def _insert_after(previous, new):
    parent = previous.getparent()
    parent.insert(parent.index(previous) + 1, new)
    new.tail, previous.tail = previous.tail, None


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


def _passage(documents, providers, path):
    root = _root(documents[providers[path]])
    rows = _rows(root)
    return root, rows, _Text(root, rows[0] if rows else None)


class _Printing:
    """One reprint within one language: where it is, what it says, who sets it."""

    def __init__(self, documents, providers, home, reprint, project):
        self.name, self.file = reprint, providers[reprint]
        home_root, home_rows, home_text = _passage(documents, providers, home)
        _, self.rows, self.text = _passage(documents, providers, reprint)
        if self.text.text() == home_text.text():
            self.spelled = False
        elif _unpointed(self.text.text()) == _unpointed(home_text.text()):
            self.spelled = True
        else:
            raise ValueError(f"{project}: {reprint} does not reprint {home}")
        if self.text.notes != home_text.notes:
            raise ValueError(f"{project}: {reprint} has other notes than {home}")
        if len(self.text.words) != len(home_text.words):
            raise ValueError(f"{project}: {reprint} divides {home}'s words otherwise")
        self.calls = _calls(documents, reprint, providers)
        if not self.calls:
            raise ValueError(f"{reprint} is not set anywhere")
        self.place = _context([call for _, call in self.calls])
        self.row_of = {m.get("corresp"): index for index, m in enumerate(self.rows)}
        if len(self.rows) > 1 and [self.text.row_starts[r] for r in self.rows] != [
            home_text.row_starts.get(r) for r in home_rows
        ]:
            raise ValueError(f"{reprint} is not set in the rows of {home}")
        for _, call in self.calls:
            target = call.get("target").partition("@")[0]
            if call.get("targetEnd") or (
                target != TEXT + reprint and target not in self.row_of
            ):
                raise ValueError(f"{reprint} is set in part, by {call.get('target')}")
            if len(self.rows) > 1 and target not in self.row_of:
                raise ValueError(f"{reprint} is set whole across rows")


def _place_breaks(home_text, home_place, printings):
    """Every printing's page breaks in the home, before the same words, by place."""
    for brk, _ in home_text.breaks:
        if brk.get("ed") == EDITION:
            brk.set("ed", _ed(home_place))
    at = collections.defaultdict(list)
    for brk, words in home_text.breaks:
        at[words].append(brk)
    new = collections.defaultdict(list)
    for printing in printings:
        for brk, words in printing.text.breaks:
            copy = deepcopy(brk)
            copy.attrib.pop(XML_ID, None)
            copy.tail = None
            copy.set("ed", _ed(printing.place))
            new[words].append(copy)
    # first a break before words the home has none before, right to left, so the
    # text slots found before any insertion stay true; then each after its fellows
    for words in sorted((w for w in new if not at[w]), reverse=True):
        first = new[words].pop(0)
        _put(home_text.slot(home_text.offset(words)), first)
        at[words].append(first)
    for words, breaks in new.items():
        for brk in breaks:
            _insert_after(at[words][-1], brk)
            at[words].append(brk)


def _runs(home, printings):
    """[(first word, last word, with the punctuation after it)] where a printing
    spells the home's words otherwise.

    Each differing word is a run of its own; words joined otherwise (a maqaf for a
    space) are one run. A word a printing punctuates otherwise (a colon for a
    period) takes its punctuation along, as does a run that ends the text where a
    printing closes it otherwise.
    """
    differ, joined, punctuated = set(), set(), set()
    for printing in printings:
        other = printing.text
        if home.words and home.trailing() != other.trailing():
            punctuated.add(len(home.words) - 1)
        for index in range(len(home.words)):
            if home.word(index) != other.word(index):
                differ.add(index)
            if index + 1 < len(home.words) and home.gap(index) != other.gap(index):
                if (
                    _spaced(home, index)
                    and _spaced(other, index)
                    and _after(home, index) == _after(other, index)
                ):
                    differ.add(index)
                    punctuated.add(index)
                else:
                    differ.update((index, index + 1))
                    joined.add(index)
    runs = []
    for index in sorted(differ):
        if runs and runs[-1][1] == index - 1 and index - 1 in joined:
            runs[-1][1] = index
        else:
            runs.append([index, index])
    last_word = len(home.words) - 1
    if last_word in punctuated and not (runs and runs[-1][1] == last_word):
        # only the closing punctuation differs: a run of no words after the last
        runs.append([last_word + 1, last_word])
    return [
        (first, last, last in punctuated or (last == last_word and first > last))
        for first, last in runs
    ]


def _spaced(text, index):
    """Whether a space parts word ``index`` from the next, after its punctuation."""
    start = text.words[index][1] + len(text.punctuation(index))
    return start < text.words[index + 1][0] and text.string[start].isspace()


def _after(text, index):
    """What parts word ``index`` from the next, past its punctuation."""
    start = text.words[index][1] + len(text.punctuation(index))
    return " ".join(text.string[start : text.words[index + 1][0]].split())


def _wordings(home_text, printings, conditions, project, max_run=None):
    """Set each printing's spelling of the home's words as options of the home."""
    for first, last, trailing in reversed(_runs(home_text, printings)):
        if max_run is not None and last - first + 1 > max_run:
            raise ValueError(
                f"{project}: a wording longer than {max_run} words: "
                + home_text.span(first, last)
            )
        start, end = home_text.start(first), home_text.end(last, trailing)
        slot = home_text.slot(start, end)
        if slot is None:
            raise ValueError(
                f"{project}: a spelling crosses markup: {home_text.span(first, last)}"
            )
        choice = etree.Element(f"{T}choice")
        spellings = [home_text] + [p.text for p in printings]
        for text, condition in zip(spellings, conditions, strict=True):
            option = etree.SubElement(choice, f"{J}option", corresp=condition)
            option.text = text.span(first, last, trailing)
        _put(slot, choice, end - start)


def _declare(call, identifier, conditions, own):
    """Declare ``own`` the printing's wording around ``call``."""
    declare = etree.Element(f"{J}declare")
    declare.set(XML_ID, identifier)
    fs = etree.SubElement(declare, f"{T}fs", type="opensiddur:variant")
    for condition in conditions:
        f = etree.SubElement(fs, f"{T}f", name=condition)
        etree.SubElement(f, f"{T}binary", value="true" if condition == own else "false")
    end = etree.Element(f"{J}endDeclare", target="#" + identifier)
    parent = call.getparent()
    parent.insert(parent.index(call), declare)
    end.tail, call.tail = call.tail, None
    parent.insert(parent.index(call) + 1, end)


def fold_group(documents, home, reprints, project, printing_name):
    """Fold a home's reprints into it within one language's documents.

    ``printing_name(text, place)`` names a printing's wording. A reprint may differ
    from the home only in its pointing and maqaf.

    Returns (reprint files to remove, files changed, {wording condition: is the
    default}), or None when the home is not printed in this language.
    """
    providers = _providers(documents)
    printed = [r for r in reprints if r in providers]
    if home not in providers:
        if printed:
            raise ValueError(f"{project}: {printed[0]} is printed without {home}")
        return None
    if len(printed) != len(reprints):
        missing = sorted(set(reprints) - set(printed))
        raise ValueError(f"{project}: {home} is printed without {missing[0]}")
    home_file = providers[home]
    home_calls = [call for _, call in _calls(documents, home, providers)]
    if not home_calls:
        raise ValueError(f"{home} is not set anywhere")
    home_place = _context(home_calls)
    printings = [
        _Printing(documents, providers, home, reprint, project) for reprint in reprints
    ]
    home_root, home_rows, home_text = _passage(documents, providers, home)
    _place_breaks(home_text, home_place, printings)

    # spellings: one wording per printing, the home's the default
    spelled = [p for p in printings if p.spelled]
    conditions, own = {}, {}
    if spelled:
        names = [printing_name(home, home_place)] + [
            printing_name(p.name, p.place) for p in spelled
        ]
        if len(set(names)) != len(names):
            raise ValueError(f"{home}: two printings share a wording name: {names}")
        urns = [f"{CONDITION}{home}/{name}" for name in names]
        conditions = {urn: index == 0 for index, urn in enumerate(urns)}
        own = {p.name: urn for p, urn in zip(spelled, urns[1:], strict=True)}
        home_text = _Text(home_root, home_rows[0] if home_rows else None)
        _wordings(home_text, spelled, urns, project)

    # each reprint's calls set the home, declaring its wording
    changed = {home_file}
    for printing in printings:
        for number, (caller, call) in enumerate(printing.calls, start=1):
            target, _, edition = call.get("target").partition("@")
            row = printing.row_of.get(target)
            if row is not None and len(printing.rows) > 1:
                call.set("target", home_rows[row].get("corresp") + "@" + edition)
            elif home_rows:
                call.set("target", home_rows[0].get("corresp") + "@" + edition)
                if len(home_rows) > 1:
                    call.set("targetEnd", home_rows[-1].get("corresp") + "@" + edition)
            else:
                call.set("target", TEXT + home + "@" + edition)
            if printing.name in own:
                stem = caller.removesuffix(".xml")
                identifier = f"{stem}_wording_{number}"
                _declare(call, identifier, list(conditions), own[printing.name])
            changed.add(caller)
    return [p.file for p in printings], changed, conditions
