"""An electronic book in parts, built on the reader's device as it is read (#423).

A browser builds every element of a page before its scripts run, and a low-memory device runs
out while it does. A book laid out in parts (`electronic.layout: parts`) keeps its text out of
the page: `cut` divides the rendered `main` into parts of about `PART_TARGET` elements, each
stored compressed in the file, and the reader (assets/parts.js) builds only the parts around
the reader's place.

A part is a run of *units*: blocks that are never divided (a paragraph, a parallel row, a
table, a list, a heading). The wrappers a unit stands in (a transclusion's `div.tr`, a section)
are rebuilt around it in each part it reaches, with their classes, so the rules that show and
hide passages by class apply to a part as they do to the whole book. A wrapper that reaches
two parts keeps its id only in the first.

Each part is stored as its own gzip stream, base64-encoded, so the device unpacks only the
parts it shows and keeps the rest as compact text.

A book says the same passages again and again: the expanded siddur reads the same verses of the
Torah on Shabbat afternoon, Monday and Thursday, and its occasions keep their own sections, with
their own headings and aliyot. gzip finds a repeat only within a part, so `store_repeats` stores
a long run of text that an earlier part already holds as a reference to it (`expand` rebuilds
the part). A reference names a run of plain text in the stored form of the earlier part, so the
device rebuilds a part from the parts it names, unpacked, without rebuilding those in turn.
"""

from __future__ import annotations

import base64
import gzip
import json
import re
from dataclasses import dataclass, field
from typing import Any

from lxml import html as lxml_html

#: About how many elements a part holds: three parts in the page stay far below what a
#: low-memory device can build (the Birnbaum siddur's 92,000 elements open on a Kindle Fire).
PART_TARGET = 5000

#: Containers a part may be cut inside: block wrappers holding only blocks.
_CONTAINERS = {"div", "section", "main", "aside", "article", "nav"}
#: Classes of blocks that are never divided, though they are divs.
_UNITS = {"par", "col", "list", "item", "lg", "l", "table", "os-distribution"}
_HEADING = re.compile(r"h([1-6])")
#: The classes the condition rules hide passages by (html.scope_css), but a row's own `r<n>`.
_CONDITION_CLASS = re.compile(r"(?:c|m|sk|hs|hsr)\d+")


@dataclass
class Heading:
    level: int
    text: str
    id: str
    section: int | None
    #: The classes of the heading and of every element around it: the device hides a heading
    #: in a part it has not built when any of these is hidden.
    classes: list[str]


@dataclass
class Part:
    html: str
    elements: int
    headings: list[Heading] = field(default_factory=list)
    ids: list[str] = field(default_factory=list)
    #: When every block of the part stands in a passage that a condition can hide: for each
    #: block, the condition classes around it. The device knows the part shows nothing, without
    #: unpacking it, when each of these holds a hidden class. Empty when some block shows
    #: always.
    covers: list[list[str]] = field(default_factory=list)


def _count(element) -> int:
    return sum(1 for e in element.iter() if isinstance(e.tag, str))


def _counts(element) -> dict:
    """Every element's count of elements, itself included, in one pass."""
    counts: dict = {}

    def walk(e) -> int:
        n = 1 + sum(walk(child) for child in e if isinstance(child.tag, str))
        counts[e] = n
        return n

    walk(element)
    return counts


def _classes(element) -> list[str]:
    return (element.get("class") or "").split()


def _is_container(element) -> bool:
    if element.tag not in _CONTAINERS or _UNITS & set(_classes(element)):
        return False
    if (element.text or "").strip():
        return False
    return all(
        isinstance(child.tag, str) and not (child.tail or "").strip()
        for child in element
    )


def _units(element, chain: tuple, target: int, counts: dict):
    """The book's units in order, each with the wrappers around it (outermost first)."""
    for child in element:
        if not isinstance(child.tag, str):
            continue
        if _is_container(child) and counts[child] > target // 4:
            yield from _units(child, chain + (child,), target, counts)
        else:
            yield chain, child


def _leads_with_heading(element, depth: int) -> bool:
    for e in element.iter():
        if not isinstance(e.tag, str):
            continue
        match = _HEADING.fullmatch(e.tag)
        if match:
            return int(match.group(1)) <= depth
        if e.tag in ("p", "span") or "par" in _classes(e):
            return False
    return False


def _groups(units: list, target: int, depth: int, counts: dict) -> list[list]:
    groups: list[list] = [[]]
    size = 0
    for chain, unit in units:
        n = counts[unit]
        if groups[-1] and (
            (size >= target and _leads_with_heading(unit, depth)) or size >= 3 * target
        ):
            groups.append([])
            size = 0
        groups[-1].append((chain, unit))
        size += n
    return [g for g in groups if g]


def _shell(element) -> Any:
    """A copy of an element without its content."""
    return element.makeelement(element.tag, dict(element.attrib))


def _build(group: list, emitted_ids: set) -> Any:
    """A part: its units, inside rebuilt copies of their wrappers."""
    root = lxml_html.Element("div")
    stack: list[tuple[Any, Any]] = []  # (original wrapper, its copy), outermost first
    for chain, unit in group:
        common = 0
        while (
            common < len(stack)
            and common < len(chain)
            and stack[common][0] is chain[common]
        ):
            common += 1
        del stack[common:]
        for wrapper in chain[common:]:
            shell = _shell(wrapper)
            if shell.get("id"):
                if shell.get("id") in emitted_ids:
                    del shell.attrib["id"]
                else:
                    emitted_ids.add(shell.get("id"))
            (stack[-1][1] if stack else root).append(shell)
            stack.append((wrapper, shell))
        # Moved, not copied: the tree was parsed for the cutting alone.
        unit.tail = None
        (stack[-1][1] if stack else root).append(unit)
    return root


def _block_covers(element, inherited: frozenset, covers: set) -> bool:
    """Add the condition classes that can hide `element`, or those of each of its children
    when it has none itself. False when some of its text shows whatever the conditions."""
    if not element.text_content().strip():
        return True  # shows no text
    own = inherited | {c for c in _classes(element) if _CONDITION_CLASS.fullmatch(c)}
    if own != inherited:
        covers.add(tuple(sorted(own)))
        return True
    if (element.text or "").strip() or any(
        (child.tail or "").strip() for child in element if isinstance(child.tag, str)
    ):
        if own:
            covers.add(tuple(sorted(own)))
            return True
        return False
    return all(
        _block_covers(child, own, covers)
        for child in element
        if isinstance(child.tag, str)
    )


def _covers(group: list, outer: list[str]) -> list[list[str]]:
    covers: set[tuple[str, ...]] = set()
    for chain, unit in group:
        classes = set(outer)
        for element in chain:
            classes.update(_classes(element))
        inherited = frozenset(c for c in classes if _CONDITION_CLASS.fullmatch(c))
        if not _block_covers(unit, inherited, covers):
            return []
    # A block hidden whenever another is (its classes a superset) need not be listed.
    sets = sorted((frozenset(c) for c in covers), key=len)
    kept: list[frozenset] = []
    for cover in sets:
        if not any(k <= cover for k in kept):
            kept.append(cover)
    return sorted(sorted(cover) for cover in kept)


def _outline(
    root, chain_classes: list[str], number: int
) -> tuple[list[Heading], list[str]]:
    """The part's headings and ids. A heading without an id is given one, so that the
    contents can name it before the part is built."""
    headings: list[Heading] = []
    ids: list[str] = []

    def walk(element, inherited: list[str]):
        if not isinstance(element.tag, str):
            return
        match = _HEADING.fullmatch(element.tag)
        if match and not element.get("id"):
            element.set("id", f"os-h{number}-{len(headings)}")
        if element.get("id"):
            ids.append(element.get("id"))
        # A page reference goes to a page label, which may stand more than once.
        if element.get("data-page-label"):
            ids.append(element.get("data-page-label"))
        here = inherited + _classes(element)
        if match:
            section = element.get("data-section")
            headings.append(
                Heading(
                    level=int(match.group(1)),
                    text=" ".join(element.text_content().split()),
                    id=element.get("id") or "",
                    section=int(section) if section is not None else None,
                    classes=sorted(set(here)),
                )
            )
        for child in element:
            walk(child, here)

    for child in root:
        walk(child, chain_classes)
    return headings, ids


def cut(main: str, target: int = PART_TARGET, depth: int = 3) -> tuple[str, list[Part]]:
    """Divide a rendered `<main>` into parts.

    Returns the empty `<main>` (its start and end tags, with its attributes), into which the
    device builds the parts, and the parts in reading order. A heading of level `depth` or
    above starts a part once the part before it holds `target` elements.
    """
    element = lxml_html.fragment_fromstring(main)
    counts = _counts(element)
    units = list(_units(element, (), target, counts))
    emitted: set[str] = set()
    parts: list[Part] = []
    for group in _groups(units, target, depth, counts):
        covers = _covers(group, _classes(element))
        root = _build(group, emitted)
        headings, ids = _outline(root, _classes(element), len(parts))
        body = "".join(lxml_html.tostring(child, encoding="unicode") for child in root)
        parts.append(Part(body, _count(root) - 1, headings, ids, covers))
    return lxml_html.tostring(_shell(element), encoding="unicode"), parts


#: The shortest run of text stored as a reference to an earlier part.
REPEAT_MIN = 200
#: The most earlier parts one part refers to: each one the device unpacks to rebuild it.
REPEAT_SOURCES = 4
#: Runs are found by their first `_KEY` characters, at the start of a tag.
_KEY = 64
#: A reference, `\ue000part,start,length\ue001`: private-use characters, which no book holds.
REF_OPEN, REF_CLOSE = "\ue000", "\ue001"
_REF = re.compile(REF_OPEN + r"(\d+),(\d+),(\d+)" + REF_CLOSE)


@dataclass
class _Run:
    at: int  # where in the part's text
    length: int
    part: int  # the earlier part, and where its stored text holds the run
    start: int


def _extend(source: str, start: int, end: int, text: str, at: int) -> int:
    """How far `text[at:]` goes on agreeing with `source[start:end]`."""
    length = 0
    step = 4096
    while step:
        while (
            start + length + step <= end
            and at + length + step <= len(text)
            and source[start + length : start + length + step]
            == text[at + length : at + length + step]
        ):
            length += step
        step //= 8
    return length


def _runs(
    text: str, index: dict, stored: list[str], allowed: set[int] | None
) -> list[_Run]:
    runs: list[_Run] = []
    done = 0
    at = text.find("<")
    while 0 <= at <= len(text) - _KEY:
        hit = index.get(text[at : at + _KEY])
        if hit is not None and (allowed is None or hit[0] in allowed):
            part, start, segment_start, segment_end = hit
            source = stored[part]
            length = _extend(source, start, segment_end, text, at)
            back = 0
            while (
                at - back > done
                and start - back > segment_start
                and source[start - back - 1] == text[at - back - 1]
            ):
                back += 1
            if length + back >= REPEAT_MIN:
                runs.append(_Run(at - back, length + back, part, start - back))
                done = at + length
                at = text.find("<", done)
                continue
        at = text.find("<", at + 1)
    return runs


def store_repeats(texts: list[str]) -> list[str]:
    """The parts' texts as stored: a run an earlier part holds as a reference to it."""
    if any(REF_OPEN in text or REF_CLOSE in text for text in texts):
        return list(texts)
    index: dict[str, tuple[int, int, int, int]] = {}
    stored: list[str] = []
    for number, text in enumerate(texts):
        runs = _runs(text, index, stored, None)
        weight: dict[int, int] = {}
        for run in runs:
            weight[run.part] = weight.get(run.part, 0) + run.length
        if len(weight) > REPEAT_SOURCES:
            chosen = set(sorted(weight, key=lambda p: -weight[p])[:REPEAT_SOURCES])
            runs = _runs(text, index, stored, chosen)
        pieces: list[str] = []
        plain: list[tuple[int, int]] = []  # runs of plain text in the stored form
        size = 0
        done = 0
        for run in runs:
            if run.at > done:
                plain.append((size, size + run.at - done))
                pieces.append(text[done : run.at])
                size += run.at - done
            ref = f"{REF_OPEN}{run.part},{run.start},{run.length}{REF_CLOSE}"
            pieces.append(ref)
            size += len(ref)
            done = run.at + run.length
        if done < len(text):
            plain.append((size, size + len(text) - done))
            pieces.append(text[done:])
        result = "".join(pieces)
        stored.append(result)
        for segment_start, segment_end in plain:
            at = result.find("<", segment_start)
            while 0 <= at <= segment_end - _KEY:
                index.setdefault(
                    result[at : at + _KEY], (number, at, segment_start, segment_end)
                )
                at = result.find("<", at + 1)
    return stored


def expand(stored: list[str], number: int) -> str:
    """A part's text, rebuilt from its stored form."""

    def run(match: re.Match) -> str:
        part, start, length = (int(g) for g in match.groups())
        return stored[part][start : start + length]

    return _REF.sub(run, stored[number])


def pack(text: str) -> str:
    """One part as the device stores it: gzip, then base64."""
    return base64.b64encode(gzip.compress(text.encode("utf-8"), mtime=0)).decode(
        "ascii"
    )


def unpack(packed: str) -> str:
    return gzip.decompress(base64.b64decode(packed)).decode("utf-8")


def _first_part_of(parts: list[Part]) -> dict[str, int]:
    found: dict[str, int] = {}
    for number, part in enumerate(parts):
        for id_ in part.ids:
            found.setdefault(id_, number)
    return found


#: What a reader without scripts sees after the first part.
NEEDS_SCRIPTS = (
    '<noscript><p class="os-needs-scripts">This book builds its text as it is read, '
    "which needs scripts: only its beginning shows without them. The whole book, which "
    "reads without scripts, is published beside it.</p></noscript>"
)


def layout_main(shell: str, parts: list[Part]) -> str:
    """The `<main>` of a book in parts: its first part written in, for a reader without
    scripts, then a notice that the rest needs them."""
    start, end = shell.rsplit("</", 1)
    first = f'<div class="os-part" data-part="0">{parts[0].html}</div>' if parts else ""
    return f"{start}{first}{NEEDS_SCRIPTS}</{end}"


def parts_json(parts: list[Part]) -> dict[str, Any]:
    """What the book carries for its parts: each one packed, and the outline the device reads
    before it has built them -- the contents, and which part holds each id."""
    return {
        "parts": [pack(text) for text in store_repeats([part.html for part in parts])],
        "outline": [
            {
                "elements": part.elements,
                "covers": part.covers,
                "headings": [
                    {
                        "level": h.level,
                        "text": h.text,
                        "id": h.id,
                        "section": h.section,
                        "classes": h.classes,
                    }
                    for h in part.headings
                ],
            }
            for part in parts
        ],
        # Every id, and the part that holds it: many, so packed too, and read only to follow
        # a link.
        "ids": pack(
            json.dumps(
                _first_part_of(parts),
                ensure_ascii=False,
                separators=(",", ":"),
            )
        ),
    }
