"""The text URNs of the passages the daytime volume first addressed by their place.

A `siddur:` URN names a place in the book's order and holds no words of its own
(`specs/SIDDUR_URN_SCHEME.md`). The daytime recipes address each printed passage by its
place, ``…/daytime/<service>/occurrences/<stem>`` and the like, and each documentary
service row reprints the words of the passage it pairs. This final stage separates the
two:

* :data:`NAMES_FILE` gives each printed passage, by its old address, the text URN it is
  known by. :func:`rename` applies it to every URN the volume writes, so a passage's parts
  keep their paths below the new name.
* Each documentary row (``…/rows/<stem>/row_<n>``) stays a place in the service. Where its
  words are exactly the words of consecutive parts of its passage, the passage gets a
  language-neutral ``row`` milestone ``<text>/row_<n>`` around those parts, and the row
  transcludes it instead of reprinting it. Hebrew and English rows then name the same
  range, so the columns still pair row by row. Captions the row adds before or after its
  words stay in the row; a row with a caption of its own between its words, or whose
  other-language row cannot be transcluded, keeps its words.

The stage runs after every reviewed amendment, so the hash-bound recipe chain is
unchanged; it only renames and deduplicates what that chain produced.
"""

import collections
import re
from copy import deepcopy
from pathlib import Path

from lxml import etree

from opensiddur.common import urn_registry

from . import PROJECTS

NAMES_FILE = Path(__file__).with_name("text_identities.tsv")

TEXT = "urn:x-opensiddur:text:"
SIDDUR = TEXT + "siddur:"
T = "{http://www.tei-c.org/ns/1.0}"
J = "{http://jewishliturgy.org/ns/jlptei/2}"
XML_ID = "{http://www.w3.org/XML/1998/namespace}id"

#: Attributes that hold URNs.
URN_ATTRIBUTES = ("corresp", "target", "targetEnd", "source", "ref", "sameAs")
#: Elements a part's word signature skips: pagination and editorial apparatus.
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
_ROW = re.compile(r"/rows/[a-z0-9_]+/row_([0-9]+)$")
ROW_UNIT = "row"


def load_names(path=NAMES_FILE):
    """Old `siddur:` address (without the URN prefix) -> text URN (``prayer:…``)."""
    names = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        old, new = line.split("\t")[:2]
        if old in names:
            raise ValueError(f"{old} is named twice")
        names[old] = new
    if len(set(names.values())) != len(names):
        seen = collections.Counter(names.values())
        raise ValueError(
            "Two passages share a text URN: "
            + ", ".join(sorted(n for n, c in seen.items() if c > 1))
        )
    return names


def renamer(names):
    """A function rewriting every named address in a string, longest first."""
    if not names:
        return lambda text: text
    pattern = re.compile(
        re.escape(SIDDUR)
        + "("
        + "|".join(re.escape(old) for old in sorted(names, key=len, reverse=True))
        + r")(?![a-z0-9_])(?!/alignment(?:/|$))"
    )
    return lambda text: pattern.sub(lambda m: TEXT + names[m.group(1)], text)


def rename(root, rewrite):
    """Rename URNs in a document's attributes and idno text. True when anything changed."""
    changed = False
    for element in root.iter():
        if not isinstance(element.tag, str):
            continue
        for attribute in URN_ATTRIBUTES:
            value = element.get(attribute)
            if value and SIDDUR in value:
                new = rewrite(value)
                if new != value:
                    element.set(attribute, new)
                    changed = True
        if element.tag == T + "idno" and element.text and SIDDUR in element.text:
            new = rewrite(element.text)
            if new != element.text:
                element.text = new
                changed = True
    return changed


def _token(element):
    """A structural element as a token: a transclusion by target, a conditional or
    declaration by what it states (its xml:id differs between printings), an end
    marker by kind alone."""
    name = element.tag.split("}")[1]
    if element.tag in (J + "conditional", J + "declare"):
        key = " ".join(
            f"{e.get('name') or e.get('type') or ''}={e.get('value') or ''}"
            for e in element.iter()
            if isinstance(e.tag, str) and e is not element
        )
    elif element.tag in (J + "endConditional", J + "endDeclare"):
        key = ""
    else:
        key = element.get("target") or element.get(XML_ID) or ""
    return f"<{name} {key}>"


def parts(container):
    """[(corresp, tokens, notes, marker)] split at prayer-part milestones, in order.

    Tokens are the words and the structural `j:` elements (transclusions, conditionals,
    choices) a part holds; notes are its `tei:note` elements; marker is the milestone
    that opens it (None for what precedes the first).
    """
    out = []
    current = [None, [], [], None]

    def flush():
        if current[1] or current[0] or current[2]:
            out.append((current[0], tuple(current[1]), list(current[2]), current[3]))

    def add(text):
        if text:
            current[1].extend(urn_registry._WORD_RE.findall(text))

    def walk(element):
        if not isinstance(element.tag, str) or element.tag in _SKIP:
            return
        if element.tag == T + "note":
            current[2].append(element)
            return
        if element.tag == T + "milestone" and element.get("unit") == "prayer-part":
            flush()
            current[:] = [element.get("corresp"), [], [], element]
            return
        if current[3] is None and element.tag != container.tag:
            # what precedes the first part marker starts at its first element
            current[3] = element
        if element.tag.startswith(J) and element.tag not in urn_registry._JLPTEI_WORDS:
            current[1].append(_token(element))
            if element.tag in (J + "conditional", J + "declare"):
                return
        if element.tag == T + "choice":
            current[1].append("<choice>")
        add(element.text)
        for child in element:
            walk(child)
            add(child.tail)

    walk(container)
    flush()
    return out


def _note_key(note):
    words = " ".join(urn_registry._WORD_RE.findall("".join(note.itertext())))
    return words + "|" + (note.get("type") or "")


def _insert_before(marker, new):
    """Put ``new`` immediately before ``marker`` (taking over its preceding text)."""
    parent = marker.getparent()
    parent.insert(parent.index(marker), new)


def _words_before(row):
    """{note: how many words of ``row`` precede it}; None maps to all its words."""
    counts, seen = {}, 0

    def walk(element):
        nonlocal seen
        if not isinstance(element.tag, str) or element.tag in _SKIP:
            return
        if element.tag == T + "note":
            counts[element] = seen
            return
        seen += len(urn_registry._WORD_RE.findall(element.text or ""))
        for child in element:
            walk(child)
            seen += len(urn_registry._WORD_RE.findall(child.tail or ""))

    walk(row)
    counts[None] = seen
    return counts


def _provider_text(body):
    """The text URN path a provider's outermost division names, or None."""
    division = body.find(f"{T}div")
    corresp = division.get("corresp") if division is not None else None
    if not corresp or not corresp.startswith(TEXT):
        return None
    return corresp[len(TEXT) :]


def _find_run(candidates, wanted):
    """(start, stop) of the consecutive parts whose tokens together are ``wanted``."""
    for start in range(len(candidates)):
        found = 0
        for stop in range(start, len(candidates)):
            tokens = candidates[stop][1]
            if wanted[found : found + len(tokens)] != tokens:
                break
            found += len(tokens)
            if found == len(wanted) and tokens:
                return start, stop + 1
    return None, None


def _check_scope(opener, end):
    """Fail unless the row milestone ``opener`` keeps its scope up to ``end``.

    A milestone inside the row that the reference database would take as ending the
    row (`refdb.milestone_terminates`) would cut its transclusion short.
    """
    from opensiddur.exporter.refdb import milestone_terminates

    seen = False
    for milestone in opener.getroottree().iter(T + "milestone"):
        if milestone is opener:
            seen = True
            continue
        if not seen:
            continue
        if milestone is end:
            return
        if milestone.get("unit") == ROW_UNIT and not milestone.get("corresp"):
            return
        if milestone_terminates(opener, milestone):
            raise ValueError(
                f"{opener.get('corresp')}: scope ends early at "
                f"{milestone.get('unit')} {milestone.get('corresp')}"
            )


def rows_as_transclusions(documents, texts, project, keep=frozenset(), dry_run=False):
    """Rewrite documentary rows in ``documents`` ({name: root}) of one project.

    Rows named in ``keep`` keep their words (the other language could not transclude
    its side, and a row pairs only when both sides transclude the same text). With
    ``dry_run`` nothing changes. Returns (changed file names, rows rewritten, rows
    left with words).
    """
    providers = {}
    for name, root in documents.items():
        if name.endswith("_service_rows.xml"):
            continue
        body = root.find(f".//{T}body")
        if body is not None:
            every = parts(body)
            providers[name] = (_provider_text(body), [p for p in every if p[1]], every)
    held = {
        name: {e.get("corresp") for e in documents[name].iter() if e.get("corresp")}
        for name in providers
    }
    changed, rewritten, left = set(), 0, []
    # (provider file, first marker id) -> paragraph URN already placed
    placed = {}
    for name in sorted(documents):
        if not name.endswith("_service_rows.xml"):
            continue
        root = documents[name]
        stem = name[: -len("_service_rows.xml")]
        provider = stem + ".xml"
        text, candidates, every = providers.get(provider) or (None, [], [])
        if text is None or text not in texts:
            continue
        for row in [e for e in root.iter(T + "div", T + "lg", T + "p", T + "ab")]:
            match = _ROW.search(row.get("corresp") or "")
            if not match:
                continue
            row_parts = parts(row)
            worded = [p for p in row_parts if p[1]]
            if not any(not t.startswith("<") for p in worded for t in p[1]):
                continue
            wanted = tuple(t for p in worded for t in p[1])
            start, stop = _find_run(candidates, wanted)
            if start is None or row.get("corresp") in keep:
                left.append(row.get("corresp"))
                continue
            run = candidates[start:stop]
            content = []
            for p in row_parts:
                if p[1]:
                    break
                content.extend(deepcopy(n) for n in p[2])
            expected = collections.Counter(_note_key(n) for p in run for n in p[2])
            local_before, local_after, inside = [], [], False
            first_worded = row_parts.index(worded[0])
            words_before = _words_before(row)
            for p in row_parts[first_worded:]:
                for note in p[2]:
                    key_ = _note_key(note)
                    if expected[key_] > 0:
                        expected[key_] -= 1
                    elif words_before[note] == 0:
                        local_before.append(deepcopy(note))
                    elif words_before[note] == words_before[None]:
                        local_after.append(deepcopy(note))
                    else:
                        inside = True
            if inside:
                # a note of this printing between the row's words (a speaker
                # between two half-lines) has no place around one transclusion
                left.append(row.get("corresp"))
                continue
            if dry_run:
                rewritten += 1
                continue
            paragraph = TEXT + text + "/row_" + match.group(1)
            key = (provider, id(run[0][3]))
            if key not in placed:
                if paragraph in held[provider]:
                    raise ValueError(f"{provider}: {paragraph} is already a URN there")
                opener = etree.Element(T + "milestone")
                opener.set("unit", ROW_UNIT)
                opener.set("corresp", paragraph)
                _insert_before(run[0][3], opener)
                last = next(i for i, p in enumerate(every) if p is run[-1])
                following = every[last + 1] if last + 1 < len(every) else None
                if following is not None:
                    closer = etree.Element(T + "milestone")
                    closer.set("unit", ROW_UNIT)
                    _insert_before(following[3], closer)
                # else the row runs to the end of the text, where its scope ends anyway
                _check_scope(opener, following[3] if following is not None else None)
                placed[key] = paragraph
                changed.add(provider)
            paragraph = placed[key]
            content.extend(local_before)
            call = etree.Element(J + "transclude")
            call.set("type", "external")
            call.set("target", paragraph + "@" + project)
            content.append(call)
            content.extend(local_after)
            for child in list(row):
                row.remove(child)
            row.text = None
            # the provider's range brings its own lines and paragraphs
            row.tag = T + "div"
            for node in content:
                node.tail = None
                row.append(node)
            rewritten += 1
            changed.add(name)
    return changed, rewritten, left


def amend_text_identities(project_directory, names=None):
    """Rename the volume's printed passages and make its rows transclude them."""
    from opensiddur.importer.util.validation import validate

    from .roundtrip import write_documents

    names = load_names() if names is None else names
    rewrite = renamer(names)
    texts = set(names.values())
    loaded = {}
    for lang, project in PROJECTS.items():
        directory = Path(project_directory) / project
        if not directory.exists():
            continue
        documents = {
            path.name: etree.fromstring(data)
            for path in sorted(directory.glob("*.xml"))
            # only documents: a placeholder the build has not written yet is no text
            if (data := path.read_bytes()).lstrip().startswith(b"<")
        }
        renamed = {name for name, root in documents.items() if rename(root, rewrite)}
        loaded[lang] = (directory, project, documents, renamed)
    keep = set()
    for _directory, project, documents, _renamed in loaded.values():
        keep |= set(rows_as_transclusions(documents, texts, project, dry_run=True)[2])
    report = {}
    for lang, (directory, project, documents, renamed) in loaded.items():
        rows_changed, rewritten, left = rows_as_transclusions(
            documents, texts, project, keep=keep
        )
        changed = renamed | rows_changed
        write_documents(
            [(directory / name, documents[name]) for name in sorted(changed)],
            validator=validate,
        )
        report[lang] = {"files": len(changed), "rows": rewritten, "left": left}
    return report
