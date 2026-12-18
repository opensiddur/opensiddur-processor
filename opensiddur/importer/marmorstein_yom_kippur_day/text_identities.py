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
  words stay in the row. A caption of its own between its words (a speaker between two
  half-lines) becomes a call-local caption: the passage gets an anchor there and the
  row's call carries the note. A row whose other-language row cannot be transcluded
  keeps its words.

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
    # conditionals and declarations opened after the part's last word: they
    # scope what follows, so they open the next part when one starts there
    opening = []

    def flush():
        if current[1] or current[0] or current[2]:
            out.append((current[0], tuple(current[1]), list(current[2]), current[3]))

    def add(text):
        if text:
            found = urn_registry._WORD_RE.findall(text)
            if found:
                opening.clear()
            current[1].extend(found)

    def walk(element):
        if not isinstance(element.tag, str) or element.tag in _SKIP:
            return
        if element.tag == T + "note":
            current[2].append(element)
            return
        if element.tag == T + "milestone" and element.get("unit") == "prayer-part":
            carried = current[1][len(current[1]) - len(opening) :] if opening else []
            if opening:
                del current[1][len(current[1]) - len(opening) :]
            flush()
            current[:] = [
                element.get("corresp"),
                carried,
                [],
                opening[0] if opening else element,
            ]
            opening.clear()
            return
        if current[3] is None and element.tag != container.tag:
            # what precedes the first part marker starts at its first element
            current[3] = element
        if element.tag.startswith(J) and element.tag not in urn_registry._JLPTEI_WORDS:
            current[1].append(_token(element))
            if element.tag in (J + "conditional", J + "declare"):
                opening.append(element)
                return
            opening.clear()
        if element.tag == T + "choice":
            current[1].append("<choice>")
            opening.clear()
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
        if element.tag in (T + "note", T + "anchor"):
            counts[element] = seen
            return
        seen += len(urn_registry._WORD_RE.findall(element.text or ""))
        for child in element:
            walk(child)
            seen += len(urn_registry._WORD_RE.findall(child.tail or ""))

    walk(row)
    counts[None] = seen
    return counts


def _place_inside(marker, words, notes_before, note):
    """Put ``note`` after the ``words``-th word that follows ``marker`` in its document,
    and after the ``notes_before`` notes or note anchors that follow that word with no
    word between.

    Words are counted as :func:`_words_before` counts them in a row: pagination and
    apparatus hold none, notes hold none.
    """
    events = []  # ("text", element, attribute) or ("note", element)
    started = False

    def walk(element):
        nonlocal started
        if element is marker:
            started = True
        if not isinstance(element.tag, str) or element.tag in _SKIP:
            return
        if element.tag in (T + "note", T + "anchor"):
            # an anchor is where a standoff note is set: keep the order of both
            if started:
                events.append(("note", element))
            return
        if started:
            events.append(("text", element, "text"))
        for child in element:
            walk(child)
            if started:
                events.append(("text", child, "tail"))

    walk(marker.getroottree().getroot())

    def insert(event, cut):
        _, element, attribute = event
        text = getattr(element, attribute) or ""
        if attribute == "text":
            element.text = text[:cut] or None
            element.insert(0, note)
        else:
            element.tail = text[:cut] or None
            parent = element.getparent()
            parent.insert(parent.index(element) + 1, note)
        note.tail = text[cut:] or None

    # the event and offset right after the word (its punctuation and space too)
    seen, start = 0, None
    for index, event in enumerate(events):
        if event[0] != "text":
            continue
        text = getattr(event[1], event[2]) or ""
        matches = list(urn_registry._WORD_RE.finditer(text))
        if words == 0 and matches:
            start = (index, matches[0].start())
            break
        if words and seen + len(matches) >= words:
            following = words - seen
            cut = matches[following].start() if following < len(matches) else len(text)
            start = (index, cut)
            break
        seen += len(matches)
    if start is None:
        raise ValueError(f"no word {words} after {marker.get('corresp')}")
    index, cut = start
    text = getattr(events[index][1], events[index][2]) or ""
    if notes_before == 0:
        insert(events[index], cut)
        return
    # after the notes printed at this point before this one
    skipped = 0
    if words == 0:
        scan = events
    elif cut == len(text):
        scan = events[index + 1 :]
    else:
        scan = []
    for later in scan:
        if later[0] == "note":
            skipped += 1
            if skipped == notes_before:
                anchor = later[1]
                parent = anchor.getparent()
                parent.insert(parent.index(anchor) + 1, note)
                note.tail, anchor.tail = anchor.tail, None
                return
        elif urn_registry._WORD_RE.search(getattr(later[1], later[2]) or ""):
            break
    raise ValueError(f"no note {notes_before} after word {words}")


def _provider_text(body, inner=False):
    """The text URN path a provider's outermost division names, or None.

    With ``inner``, a division that names nothing but holds one named block (a
    poem's line group) is named by that block.
    """
    division = body.find(f"{T}div")
    corresp = division.get("corresp") if division is not None else None
    if inner and division is not None and not corresp:
        named = [child for child in division if isinstance(child.tag, str)]
        if len(named) == 1 and named[0].tag in _BLOCKS | {T + "div"}:
            corresp = named[0].get("corresp")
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


def rows_as_transclusions(documents, project, keep=frozenset(), dry_run=False):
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
            providers[name] = (
                _provider_text(body, inner=True),
                [p for p in every if p[1]],
                every,
                # a provider whose words are factored into printed blocks the rows
                # flow in (its division names nothing) is not a range to transclude
                _provider_text(body) is not None,
            )
    held = {
        name: {e.get("corresp") for e in documents[name].iter() if e.get("corresp")}
        for name in providers
    }
    changed, rewritten, left = set(), 0, []
    # (provider file, first marker id) -> paragraph URN already placed
    placed = {}
    # (provider file, first marker id) -> the call's own interior captions
    placed_captions = {}
    for name in sorted(documents):
        if not name.endswith("_service_rows.xml"):
            continue
        root = documents[name]
        stem = name[: -len("_service_rows.xml")]
        provider = stem + ".xml"
        text, candidates, every, ranges = providers.get(provider) or (
            None,
            [],
            [],
            False,
        )
        if text is None or text.startswith("siddur:"):
            # a place, not a text: its rows keep their words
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
            start, stop = _find_run(candidates, wanted) if ranges else (None, None)
            if start is None or row.get("corresp") in keep:
                left.append(row.get("corresp"))
                if not dry_run:
                    paragraph = TEXT + text + "/row_" + match.group(1)
                    if paragraph in held[provider]:
                        raise ValueError(
                            f"{provider}: {paragraph} is already a URN there"
                        )
                    _name_own_words(row, paragraph, stem)
                    changed.add(name)
                continue
            run = candidates[start:stop]
            content = []
            for p in row_parts:
                if p[1]:
                    break
                content.extend(deepcopy(n) for n in p[2])
            expected = collections.Counter(_note_key(n) for p in run for n in p[2])
            local_before, local_after, inside = [], [], []
            first_worded = row_parts.index(worded[0])
            words_before = _words_before(row)
            mine = {n for p in row_parts[first_worded:] for n in p[2]}
            # what the passage holds: its notes and note anchors, and what moves in
            in_passage = []
            for note in row.iter(T + "note", T + "anchor"):
                at = words_before.get(note)
                if note not in mine:
                    if note.tag == T + "anchor" and at is not None:
                        in_passage.append(note)
                    continue
                key_ = _note_key(note)
                if expected[key_] > 0:
                    expected[key_] -= 1
                    in_passage.append(note)
                    continue
                before = sum(1 for n in in_passage if words_before[n] == at)
                if at == 0 and not before:
                    local_before.append(deepcopy(note))
                elif at == words_before[None] and not before:
                    local_after.append(deepcopy(note))
                else:
                    inside.append((at, before, note))
                    in_passage.append(note)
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
                # a note of this printing between the row's words (a speaker
                # between two half-lines) stays with this call; the passage
                # only gets an anchor where it is set
                captions = []
                for words, before, note in inside:
                    anchor = etree.Element(T + "anchor")
                    anchor.set(
                        XML_ID,
                        f"{Path(provider).stem}_row_{match.group(1)}_caption_"
                        f"{len(captions) + 1}",
                    )
                    _place_inside(opener, words, before, anchor)
                    caption = deepcopy(note)
                    caption.attrib.pop(XML_ID, None)
                    caption.set(
                        "target",
                        f"/{project}/{Path(provider).stem}#{anchor.get(XML_ID)}",
                    )
                    caption.tail = None
                    captions.append(caption)
                placed_captions[key] = captions
                _check_scope(opener, following[3] if following is not None else None)
                placed[key] = paragraph
                changed.add(provider)
            paragraph = placed[key]
            content.extend(local_before)
            call = etree.Element(J + "transclude")
            call.set("type", "external")
            call.set("target", paragraph + "@" + project)
            if placed_captions.get(key):
                notes = etree.SubElement(call, T + "standOff")
                notes.set("type", "notes")
                notes.extend(deepcopy(c) for c in placed_captions[key])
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
            _line_groups_as_divisions(row)
            rewritten += 1
            changed.add(name)
        if name in changed:
            _check_divisions(name, root)
    return changed, rewritten, left


_BLOCKS = {T + "lg", T + "l", T + "p", T + "ab"}


def _name_own_words(row, paragraph, stem):
    """Name the words a row prints of its own as ``paragraph``, the row's text range.

    A row that prints words its passage lacks (a refrain or invocation the passage
    itself does not print) or that its other-language row cannot transclude keeps
    them. They are still words of the passage, not of the place, so the row (a place)
    gets an inner division or line group of the same kind that names them, in both
    languages alike, and the quotation milestones inside the row
    (``…/rows/<stem>/<lang>/quotation_<k>``) move below that name.
    """
    if row.tag not in (T + "div", T + "lg"):
        raise ValueError(f"{row.get('corresp')}: a {row.tag} row cannot be named")
    inner = etree.Element(row.tag)
    inner.set("corresp", paragraph)
    inner.text, row.text = row.text, None
    for child in list(row):
        inner.append(child)
    row.append(inner)
    own = re.compile(re.escape(SIDDUR) + r"[a-z0-9_/]*/rows/" + re.escape(stem) + "/")
    for element in inner.iter():
        corresp = element.get("corresp") if isinstance(element.tag, str) else None
        if corresp and own.match(corresp) and not _ROW.search(corresp):
            element.set("corresp", paragraph + "/" + own.sub("", corresp))


def _line_groups_as_divisions(row):
    """Make the line groups that held a row (now a division) divisions too.

    A row printed as a stanza of a stanza group was a ``tei:lg``; as a division
    transcluding its passage's lines it cannot stay inside one. The groups around it
    only grouped rows, so they become divisions, which is what they now hold.
    """
    group = row.getparent()
    while group is not None and group.tag == T + "lg":
        if group.find(T + "l") is not None:
            raise ValueError(f"{row.get('corresp')}: its line group also holds lines")
        group.tag = T + "div"
        group = group.getparent()


def _check_divisions(name, root):
    """No line group or other block holds a division."""
    for division in root.iter(T + "div"):
        parent = division.getparent()
        if parent.tag in _BLOCKS:
            raise ValueError(
                f"{name}: a division inside a {etree.QName(parent).localname}"
            )


def amend_text_identities(project_directory, names=None):
    """Rename the volume's printed passages and make its rows transclude them."""
    from opensiddur.importer.util.validation import validate

    from .roundtrip import write_documents

    names = load_names() if names is None else names
    rewrite = renamer(names)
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
        keep |= set(rows_as_transclusions(documents, project, dry_run=True)[2])
    report = {}
    for lang, (directory, project, documents, renamed) in loaded.items():
        rows_changed, rewritten, left = rows_as_transclusions(
            documents, project, keep=keep
        )
        changed = renamed | rows_changed
        write_documents(
            [(directory / name, documents[name]) for name in sorted(changed)],
            validator=validate,
        )
        report[lang] = {"files": len(changed), "rows": rewritten, "left": left}
    return report
