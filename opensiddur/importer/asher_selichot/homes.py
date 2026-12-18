"""One home for every text the book prints: a ``siddur:`` section holds no words of its own.

Asher prints a service for each day in full, and many of its texts more than once: סְלַח־נָא
and הַטֵּה אֱלֹהַי in every service, the confession on Erev Yom Kippur and the Monday fast, the
verses that close a day's Selichot only there. The readings keep every printing as the scan has
it, under the ``siddur:`` URN of the section printing it. ``specs/SIDDUR_URN_SCHEME.md`` names
places with ``siddur:`` URNs and texts with text URNs, so this pass, run on the built documents,
gives each printed text one home (``homes.yaml`` beside this module):

``texts``
    a section printing a text no other place prints: its division takes the text's URN, and the
    words stay where they are.
``reprints``
    a section printing a text that has a home: the section keeps its ``siddur:`` URN and
    transcludes the home in place of its words.

A reprint's words may differ from its home's in a few words (``פְּקַח``/``פְּקָחָה``, ``shew``/
``show``). Each such place in the home becomes a ``tei:choice`` of ``j:option``\\ s, one for the
home's reading and one for each other wording, named ``urn:x-opensiddur:condition:<text
path>/<wording>``; the reprint declares its wording around the transclusion (JLPTEI-3,
"Printings that differ in wording"), and the home's own wording is the registry's default.
A wording is named by the occasion of its first printing.

Every printing keeps its page breaks: a reprint's breaks move into the home, at the same words,
with the section printing them as their second ``@ed`` token, and the home's own breaks name
its first printing's section, so that ``scan_links`` links the page the book's printing is on.
A home that was itself a section names the section it was, even where it stands directly in a
service: a break naming the whole service would make every unit of that service printed, and
``scan_links`` would then link no page for a text the service only refers to.
"""

import copy
import functools
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path

import yaml
from lxml import etree

TEI = "http://www.tei-c.org/ns/1.0"
J = "http://jewishliturgy.org/ns/jlptei/2"
XML = "{http://www.w3.org/XML/1998/namespace}"
TEXT = "urn:x-opensiddur:text:"
SIDDUR = TEXT + "siddur:"
CONDITION = "urn:x-opensiddur:condition:"
EDITION = "1912"

HOMES = Path(__file__).with_name("homes.yaml")

#: Texts the readings gave two URNs: the second is the first's (its printings transclude it).
DUPLICATES = {
    TEXT + "prayer:kerachem_av": TEXT + "prayer:adonai_boqer_tishma_qoli/repeat",
    TEXT + "prayer:selichot/ki_lo_al_tzidqoteinu": TEXT
    + "prayer:hatteh_elohai_oznekha/repeat",
}

#: A reprint differs from its home in runs of at most this many words; more is another text.
MOST_WORDS_APART = 3

_SKIPPED = {
    f"{{{TEI}}}{name}"
    for name in (
        "note",
        "pb",
        "fw",
        "head",
        "anchor",
        "sic",
        "abbr",
        "milestone",
        "label",
    )
}
_BLOCKS = {f"{{{TEI}}}{name}" for name in ("div", "p", "lg", "l", "ab")}
_OPTION = f"{{{J}}}option"
_JOINERS = "\u05be-"
_PB = f"{{{TEI}}}pb"
_DIV = f"{{{TEI}}}div"
_MILESTONE = f"{{{TEI}}}milestone"
_TRANSCLUDE = f"{{{J}}}transclude"


@functools.cache
def homes():
    """(``texts``, ``reprints``): section path -> text URN, as ``homes.yaml`` names them."""
    data = yaml.safe_load(HOMES.read_text(encoding="utf-8"))
    return (
        {k: TEXT + v for k, v in data["texts"].items()},
        {k: TEXT + v for k, v in data["reprints"].items()},
    )


def letters(text):
    """The letters of ``text``, case-folded: what two printings must share to be one reading."""
    text = unicodedata.normalize("NFD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^\w ]", " ", text).lower().split())


# --- words in a scope ------------------------------------------------------------------------


@dataclass
class _Token:
    key: str  # letters
    start: tuple  # (element, "text" | "tail", offset)
    end: tuple


def _scope_events(root, scope, wording):
    """Text slots ``(element, "text"|"tail")`` in ``scope`` (a division, or a milestone whose
    range runs to the next milestone of its unit), in document order, with ``None`` standing
    for the edge of a block. Options other than ``wording`` are not read."""
    out = []
    milestone = scope.tag == _MILESTONE
    state = {"on": not milestone, "done": False}

    def visible(node):
        if node.tag in _SKIPPED:
            return False
        if node.tag == _OPTION and node.get("corresp") != wording:
            return False
        return True

    def walk(node):
        if state["done"] or not isinstance(node.tag, str):
            return
        if milestone and node.tag == _MILESTONE:
            if node is scope:
                state["on"] = True
            elif state["on"] and node.get("unit") == scope.get("unit"):
                state["on"], state["done"] = False, True
                return
        if visible(node):
            block = node.tag in _BLOCKS
            if block and state["on"]:
                out.append(None)
            if state["on"]:
                out.append((node, "text"))
            for child in node:
                walk(child)
                if state["done"]:
                    return
                if state["on"]:
                    out.append((child, "tail"))
            if block and state["on"]:
                out.append(None)

    if milestone:
        walk(root)
    else:
        if not visible(scope):
            return out
        out.append(None)
        out.append((scope, "text"))
        for child in scope:
            walk(child)
            out.append((child, "tail"))
        out.append(None)
    return out


def _slot_text(slot):
    node, which = slot
    return (node.text if which == "text" else node.tail) or ""


def tokens(root, scope, wording=None):
    """The words of ``scope``, each with where it starts and ends; words without letters (a
    sof pasuq, a stop) are left out."""
    found, current = [], None
    for slot in _scope_events(root, scope, wording):
        if slot is None:
            if current:
                found.append(current)
            current = None
            continue
        text = _slot_text(slot)
        for i, ch in enumerate(text):
            if ch.isspace():
                if current:
                    found.append(current)
                current = None
            elif current is None:
                current = [ch, (*slot, i), (*slot, i + 1)]
            else:
                current[0] += ch
                current[2] = (*slot, i + 1)
            if current and ch in _JOINERS:
                # A maqaf or hyphen ends a word: printings join words differently.
                found.append(current)
                current = None
    if current:
        found.append(current)
    return [_Token(letters(t), s, e) for t, s, e in found if letters(t)]


# --- positions in mixed content ----------------------------------------------------------------


def _container(position):
    node, which, _ = position
    return node if which == "text" else node.getparent()


def _lift_start(position):
    """A start at the very beginning of an inline element is the place before it."""
    node, which, offset = position
    while which == "text" and offset == 0 and node.tag not in _BLOCKS:
        previous = node.getprevious()
        if previous is not None:
            node, which, offset = previous, "tail", len(previous.tail or "")
        else:
            parent = node.getparent()
            node, which, offset = parent, "text", len(parent.text or "")
    return node, which, offset


def _ends_element(node, which, offset):
    """Whether ``offset`` in this slot is the end of all the words of its container."""
    container = node if which == "text" else node.getparent()
    if offset < len(_slot_text((node, which))):
        return None
    if which == "text" and len(node):
        return None
    if which == "tail" and node.getnext() is not None:
        return None
    return container


def _lift_end(position):
    """An end at the very end of an inline element is the place after it."""
    node, which, offset = position
    while True:
        container = _ends_element(node, which, offset)
        if container is None or container.tag in _BLOCKS:
            return node, which, offset
        node, which, offset = container, "tail", 0


def _items(container):
    """``container``'s content as a list: strings and elements, a tail being its own string."""
    out = [container.text or ""]
    for child in container:
        out.append(child)
        out.append(child.tail or "")
    return out


def _index(container, position):
    """The item index and offset of ``position`` in ``_items(container)``."""
    node, which, offset = position
    if which == "text":
        if node is not container:
            raise ValueError("position is not in the container")
        return 0, offset
    return 2 + 2 * list(container).index(node), offset


def _rebuild(container, items):
    for child in list(container):
        container.remove(child)
    container.text = ""
    last = None
    for item in items:
        if isinstance(item, str):
            if last is None:
                container.text += item
            else:
                last.tail = (last.tail or "") + item
        else:
            item.tail = None
            container.append(item)
            last = item
    if not container.text:
        container.text = None


def _split(container, start, end):
    """(before, inside, after) item lists of ``container`` around ``start``..``end``."""
    items = _items(container)
    si, so = _index(container, start)
    ei, eo = _index(container, end)
    before = items[:si] + [items[si][:so]]
    if si == ei:
        inside = [items[si][so:eo]]
    else:
        inside = [items[si][so:]] + items[si + 1 : ei] + [items[ei][:eo]]
    after = [items[ei][eo:]] + items[ei + 1 :]
    return before, inside, after


def _span(first, last):
    """The container and the lifted positions around tokens ``first``..``last``."""
    start, end = _lift_start(first.start), _lift_end(last.end)
    if _container(start) is not _container(end):
        raise ValueError(
            f"words {first.key!r}..{last.key!r} do not share one parent element"
        )
    return _container(start), start, end


def _fragment(first, last):
    """A copy of the content from token ``first`` to token ``last``."""
    container, start, end = _span(first, last)
    _, inside, _ = _split(container, start, end)
    return [x if isinstance(x, str) else copy.deepcopy(x) for x in inside]


def _wrap(first, last, options):
    """Put the content from ``first`` to ``last`` in a ``tei:choice``: ``options`` is a list of
    (corresp, items or None for the content itself)."""
    container, start, end = _span(first, last)
    before, inside, after = _split(container, start, end)
    choice = etree.Element(f"{{{TEI}}}choice")
    for corresp, content in options:
        option = etree.SubElement(choice, _OPTION, corresp=corresp)
        _rebuild(option, inside if content is None else content)
    _rebuild(container, before + [choice] + after)
    return choice


def _insert_at(position, element):
    """Insert ``element`` at ``position``, outside any option or inline element there."""
    node, which, offset = _lift_start(position)
    container = _container((node, which, offset))
    while container.tag == _OPTION or container.tag == f"{{{TEI}}}choice":
        node, which, offset = _lift_start((container, "text", 0))
        if container.tag == _OPTION:
            choice = container.getparent()
            node, which, offset = _before(choice)
        container = _container((node, which, offset))
    before, inside, after = _split(
        container, (node, which, offset), (node, which, offset)
    )
    _rebuild(container, before + [element] + after)


def _before(element):
    previous = element.getprevious()
    if previous is not None:
        return previous, "tail", len(previous.tail or "")
    parent = element.getparent()
    return parent, "text", len(parent.text or "")


# --- the pass --------------------------------------------------------------------------------


def _occasion(section):
    return section.split("/")[1]


def _language(path):
    return path.parent.name.rsplit("-", 1)[-1]


def _divisions(documents):
    """URN -> (root, element) for every division and milestone with a ``corresp``."""
    found = {}
    for _, root in documents:
        for node in root.iter(_DIV, _MILESTONE):
            urn = node.get("corresp")
            if urn and urn not in found:
                found[urn] = (root, node)
    return found


def _siddur_section(node):
    for ancestor in node.iterancestors(_DIV):
        urn = ancestor.get("corresp") or ""
        if urn.startswith(SIDDUR):
            return urn[len(SIDDUR) :]
    return None


def _pages(root):
    return [int(pb.get("n")) for pb in root.iter(_PB) if (pb.get("n") or "").isdigit()]


def _first_page(root, scope):
    if scope.tag == _DIV:
        found = [
            int(pb.get("n")) for pb in scope.iter(_PB) if (pb.get("n") or "").isdigit()
        ]
        return found[0] if found else None
    for pb in scope.itersiblings(_PB, preceding=True):
        if (pb.get("n") or "").isdigit():
            return int(pb.get("n"))
    for pb in scope.iterancestors():
        prev = [p for p in pb.itersiblings(_PB, preceding=True)]
        if prev and (prev[0].get("n") or "").isdigit():
            return int(prev[0].get("n"))
    found = [int(pb.get("n")) for pb in root.iter(_PB) if (pb.get("n") or "").isdigit()]
    return found[0] if found else None


def _home_section(documents, home, root, scope):
    """The section of the home's own printing: around it, if it stands in a service; else
    around the transclusion of it (or of the file it is in) in the earliest service that
    transcludes it -- a home is its text's first printing."""
    section = _siddur_section(scope)
    if section:
        return section
    file_urn = root.find(f".//{{{TEI}}}body/{{{TEI}}}div").get("corresp")
    candidates = []
    for _, service in documents:
        pages = _pages(service)
        if not pages:
            continue
        for node in service.iter(_TRANSCLUDE):
            if node.get("target") in (home, file_urn):
                section = _siddur_section(node)
                if section:
                    candidates.append((min(pages), section))
                    break
    if candidates:
        return min(candidates)[1]
    raise ValueError(f"{home}: no transclusion names the section of its first printing")


def _opcodes(home_keys, keys):
    return SequenceMatcher(None, home_keys, keys, autojunk=False).get_opcodes()


def _map(opcodes, j):
    """The home word index a reprint word index ``j`` falls at."""
    for op, i1, i2, j1, j2 in opcodes:
        if j1 <= j < j2 or (j == j2 and op == "equal" and j2 == j1 == j):
            return i1 + (j - j1) if op == "equal" or i2 - i1 == j2 - j1 else i1
    return opcodes[-1][2] if opcodes else 0


def _boundary(opcodes, i):
    """The reprint word index at home word boundary ``i`` (never inside a site)."""
    for op, i1, i2, j1, j2 in opcodes:
        if i1 <= i < i2 or (i == i2 == i1):
            if op == "equal" or i2 - i1 == j2 - j1:
                return j1 + (i - i1)
            return j1
    return opcodes[-1][4] if opcodes else 0


@dataclass
class _Printing:
    section: str
    root: etree.ElementBase
    div: etree.ElementBase
    words: list


def _sites(home_keys, wordings):
    """Merged home word ranges where any wording differs from the home's."""
    ranges = []
    for keys in wordings:
        for op, i1, i2, j1, j2 in _opcodes(home_keys, keys):
            if op == "equal":
                continue
            if max(i2 - i1, j2 - j1) > MOST_WORDS_APART:
                raise ValueError(
                    f"{home_keys[i1:i2]!r} / {list(keys[j1:j2])!r}: "
                    "too far apart for one text"
                )
            if i2 - i1 == j2 - j1:
                # Word for word: each its own reading, so none spans two lines.
                ranges.extend([i, i + 1] for i in range(i1, i2))
            else:
                ranges.append([i1, i2])
    ranges.sort()
    merged = []
    for r in ranges:
        if (
            merged
            and r[0] < merged[-1][1]
            or (merged and r[0] == merged[-1][1] == r[1])
        ):
            merged[-1][1] = max(merged[-1][1], r[1])
        elif merged and r[0] == merged[-1][0] == merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], r[1])
        else:
            merged.append(r)
    return merged


def _notes_kept(home_root, home_scope, printing):
    """A reprint's notes are its home's, printed again (perhaps abbreviated otherwise: "Lev."
    for "Levit."): none is lost when the reprint transcludes the home."""
    home_notes = (
        list(home_scope.iter(f"{{{TEI}}}note"))
        if home_scope.tag == _DIV
        else [
            n
            for n in home_root.iter(f"{{{TEI}}}note")
            if _in_milestone_scope(home_root, home_scope, n)
        ]
    )
    notes = list(printing.div.iter(f"{{{TEI}}}note"))
    if len(notes) > len(home_notes):
        raise ValueError(
            f"{printing.section} has {len(notes)} notes, its home {len(home_notes)}"
        )


def _declare(identity, feature):
    declaration = etree.Element(f"{{{J}}}declare")
    declaration.set(XML + "id", identity)
    fs = etree.SubElement(declaration, f"{{{TEI}}}fs", type="opensiddur:variant")
    f = etree.SubElement(fs, f"{{{TEI}}}f", name=feature)
    etree.SubElement(f, f"{{{TEI}}}binary", value="true")
    return declaration


def _transclude_in_place(printing, home, feature):
    div = printing.div
    for child in list(div):
        div.remove(child)
    div.text = None
    identity = "wording_" + printing.section.rsplit("/", 1)[-1]
    if feature:
        div.append(_declare(identity, feature))
    etree.SubElement(div, _TRANSCLUDE, target=home)
    if feature:
        etree.SubElement(div, f"{{{J}}}endDeclare", target="#" + identity)


def _retag(scope, root, section):
    pbs = (
        list(scope.iter(_PB))
        if scope.tag == _DIV
        else [pb for pb in root.iter(_PB) if _in_milestone_scope(root, scope, pb)]
    )
    for pb in pbs:
        if (pb.get("ed") or "") == EDITION:
            pb.set("ed", f"{EDITION} {section}")


def _in_milestone_scope(root, scope, target):
    state = {"on": False}
    for node in root.iter():
        if node is scope:
            state["on"] = True
        elif (
            state["on"]
            and node.tag == _MILESTONE
            and node.get("unit") == scope.get("unit")
        ):
            return False
        elif node is target:
            return state["on"]
    return False


def _fold(documents, home, printings, conditions, own_section=None):
    """Fold ``printings`` (of one language) into ``home``; ``own_section`` is the section
    the home's division was before it took the text's URN, if it was one."""
    divisions = _divisions(documents)
    if home not in divisions:
        raise ValueError(f"{home} has no home here")
    root, scope = divisions[home]
    home_section = own_section or _home_section(documents, home, root, scope)
    home_words = tokens(root, scope)
    home_keys = [t.key for t in home_words]
    # Group printings by wording; name each by its first printing's occasion.
    wordings, names = {}, {}
    for printing in printings:
        keys = tuple(t.key for t in printing.words)
        if list(keys) == home_keys:
            continue
        wordings.setdefault(keys, []).append(printing)
    home_name = _occasion(home_section)
    taken = {home_name}
    for keys, group in wordings.items():
        name = _occasion(group[0].section)
        if name in taken:
            name = group[0].section.rsplit("/", 1)[1]
        taken.add(name)
        names[keys] = name
    path = home[len(TEXT) :]
    feature = {keys: CONDITION + path + "/" + name for keys, name in names.items()}
    home_feature = CONDITION + path + "/" + home_name
    if wordings:
        conditions.setdefault(home_feature, True)
        for f in feature.values():
            conditions.setdefault(f, False)
    # Readings: one choice per site, from the last, so earlier words keep their places.
    sites = _sites(home_keys, list(wordings))
    for i1, i2 in reversed(sites):
        options = [(home_feature, None)]
        for keys, group in wordings.items():
            ops = _opcodes(home_keys, list(keys))
            j1, j2 = _boundary(ops, i1), _boundary(ops, i2)
            if list(keys[j1:j2]) == home_keys[i1:i2]:
                continue
            words = group[0].words
            content = _fragment(words[j1], words[j2 - 1]) if j2 > j1 else [""]
            options.append((feature[keys], content))
        if i2 > i1:
            _wrap(home_words[i1], home_words[i2 - 1], options)
        else:
            anchor = etree.Element(f"{{{TEI}}}seg")
            _insert_at(
                home_words[i1].start
                if i1 < len(home_words)
                else _after(home_words[-1]),
                anchor,
            )
            # An empty home reading: a choice in place of the placeholder.
            choice = etree.Element(f"{{{TEI}}}choice")
            for corresp, content in options:
                option = etree.SubElement(choice, _OPTION, corresp=corresp)
                _rebuild(option, [""] if content is None else content)
            choice.tail = anchor.tail
            anchor.getparent().replace(anchor, choice)
    # Page breaks: the home's own name its printing; each reprint's move in at its words.
    if printings:
        _retag(scope, root, home_section)
    for printing in printings:
        _notes_kept(root, scope, printing)
        keys = [t.key for t in printing.words]
        ops = _opcodes(home_keys, keys)
        breaks = _breaks(printing)
        home_words = tokens(root, scope, home_feature)
        for j, pb in breaks:
            i = _map(ops, j)
            moved = copy.deepcopy(pb)
            moved.tail = None
            moved.set("ed", f"{EDITION} {printing.section}")
            position = (
                home_words[i].start if i < len(home_words) else _after(home_words[-1])
            )
            _insert_at(position, moved)
            home_words = tokens(root, scope, home_feature)
        wording = feature.get(tuple(keys))
        _transclude_in_place(printing, home, wording)


def _after(token):
    return token.end


def _events(root):
    """Document-order numbers of every element's start and of every text slot."""
    order, n = {}, 0

    def walk(node):
        nonlocal n
        if not isinstance(node.tag, str):
            return
        order[(node, "open")] = n
        n += 1
        order[(node, "text")] = n
        n += 1
        for child in node:
            walk(child)
            order[(child, "tail")] = n
            n += 1

    walk(root)
    return order


def _breaks(printing):
    """(word index, page break) for each break of a printing: the number of its words that
    start before it."""
    order = _events(printing.root)
    starts = [order[(t.start[0], t.start[1])] for t in printing.words]
    found = []
    for pb in printing.div.iter(_PB):
        at = order[(pb, "open")]
        found.append((sum(1 for s in starts if s < at), pb))
    return found


def place(documents):
    """``documents`` (path, root), every text in one home (see the module's description), and
    the wording conditions it named: condition URN -> whether it is its text's default."""
    texts, reprints = homes()
    conditions = {}
    by_language = defaultdict(list)
    for path, root in documents:
        by_language[_language(path)].append((path, root))
    for lang, docs in sorted(by_language.items()):
        sections = {}
        for _, root in docs:
            for div in root.iter(_DIV):
                urn = div.get("corresp") or ""
                if urn.startswith(SIDDUR):
                    sections[urn[len(SIDDUR) :]] = (root, div)
        for section in list(texts) + list(reprints):
            if section not in sections:
                raise ValueError(f"{lang}: no section {section}")
        # A text's URN replaces its section's wherever another service transcludes it.
        renamed = DUPLICATES | {SIDDUR + k: v for k, v in texts.items()}
        for _, root in docs:
            for node in root.iter(_TRANSCLUDE):
                for attr in ("target", "targetEnd"):
                    target = node.get(attr)
                    if target in renamed:
                        node.set(attr, renamed[target])
        own = {}
        for section, urn in texts.items():
            sections[section][1].set("corresp", urn)
            own.setdefault(urn, section)
        by_home = defaultdict(list)
        for section, home in reprints.items():
            root, div = sections[section]
            by_home[home].append(_Printing(section, root, div, tokens(root, div)))
        for home, printings in sorted(by_home.items()):
            # In the book's order: a wording is named by its first printing.
            printings.sort(key=lambda p: (_first_page(p.root, p.div) or 0, p.section))
            _fold(docs, home, printings, conditions, own.get(home))
        for _, root in docs:
            for node in root.iter(_DIV, _MILESTONE):
                if node.get("corresp") in DUPLICATES:
                    raise ValueError(
                        f"{node.get('corresp')} still has words of its own"
                    )
    return documents, conditions
