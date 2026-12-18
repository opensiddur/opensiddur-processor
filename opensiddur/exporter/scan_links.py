"""Choose which page breaks link to the scan of their page.

A ``tei:pb`` with ``@facs`` records where a page of a scanned edition begins, and the output
stages can set a symbol there that links to the scan (``typography.markers.scan_links``). Not
every such break belongs where the compiled book uses the text. A book that prints one text
in several places -- Birnbaum prints Ashrei at Shacharit and again at Minchah -- keeps the one
text in one file, with a page break for each printing. ``@ed`` tells them apart: its first
token is the edition and any further tokens name the printing, by the ``siddur:`` path of the
unit that prints it (``ed="1949 chol/minchah/opening"``; see ``specs/SIDDUR_URN_SCHEME.md``).

:func:`mark_scan_links` marks the breaks that belong to the context the compiled tree puts
them in, with ``p:scan-link="true"``, and removes nothing. The context is read from the
transclusions around the text: the compiler wraps each transcluded text in a
``p:transclude`` whose ``@target`` names it, so the wrappers *above* a text's own wrapper say
where the book uses it. A ``tei:div/@corresp`` inside the text names only the text's own home,
not where it is being used, so it is read only above the text's wrapper too.

The rule, for the breaks of one edition directly inside one transclusion (their *group*):

1. A break with no printing token is marked outright. A multi-word printing with no slash
   (``"1949 sukkot rites"``) is read whole, as one printing in words; a single token is a
   path, though it may have only one segment (``"1949 purim"``).
2. Otherwise the context is read nearest first: the ``siddur:`` paths of the enclosing
   transclusions and divisions. The nearest unit the edition prints anywhere in the book (a
   printing equal to it, or of a unit enclosing it) decides: the group's breaks of
   that printing are linked (the closest match, then the first in document order), and if it
   has none -- no page of that printing begins inside this text -- none are. A unit decides
   so only once the book is on the edition's pages: its context has linked one of them
   before. Until then a group with no break of the unit is a text the book borrows (Shabbat
   Shuvah's Mah tovu, from the second day of Rosh Hashanah, where the edition's own
   Shabbat Shuvah section prints only Modim), and the next rule links it. Failing a unit,
   the printing of the nearest earlier page break in an enclosing group chooses among the
   group's own. Printings named in words are compared with nothing, and link outright.
3. If the edition prints none of the context, the printing sharing the longest leading path
   with it is chosen, and failing any shared path, the first printing in document order:
   the book arranges the text as the edition does not, and one scan of the same words is
   linked, never every printing's. A text whose printings differ in wording keeps each
   printing's break in that printing's ``j:option``, so that only the printings of the
   words the book sets are left to choose from.

A parallel compile divides the book's divisions around each transclusion, and leaves the
transclusion beside the pieces (``p:part``) rather than inside them. The divisions still open
where a transclusion stands, read from the pieces before it, are its context too; a division
whose pieces beside it were empty, and so pruned, is named on the transclusion instead
(``p:sections``).

A break within a visible instruction or description links within that rubric. Such breaks
never alter printing selection elsewhere. A preceding break never moves past them.

A marked break is then moved forward to just before the next words it precedes, so that the
symbol stands in a line of text: a page break between two paragraphs, or before a heading,
would otherwise be set in a paragraph of its own -- in a parallel text, a paragraph the other
column has no partner for. A break that no words follow, in its own column, is unmarked, as
is a break followed directly by another of its printing, or by one linking the same scan
page (breaks between them that link nothing do not count): the words are on the later page.
A break moved up to words that other breaks already stand before goes before all of them.
Repeated links to the same source page across paragraphs and transclusions are suppressed
until that column changes source page.

A passage the compile leaves out keeps the last page break of each printing it held, empty,
where it ends (``p:omitted``; see :mod:`opensiddur.exporter.omitted_page_breaks`), so that what
follows links the page it is on. Such a break is chosen among its group's like any other, but
like a rubric's it is never the context for another. It is unmarked unless its edition's pages
are the ones the book was on (the edition its column last linked) and its page is another, and
when the edition's next break, of any printing, follows it before any words.

A transclusion that begins inside another project's file sets, before its first words, the
last break of each printing in force where its range begins (``p:opening``; see
:func:`opensiddur.exporter.omitted_page_breaks.page_in_force`), so a book whose own files
carry no pages (an expanded book) links the page each text it sets begins on, at the point
the page source changes. Such a break is chosen like an omitted one, is never the context
for another, and is unmarked when the text's own next break follows it before any words.
"""

import json
from collections.abc import Iterable
from dataclasses import dataclass

from lxml import etree

from opensiddur.exporter.constants import (
    JLPTEI_NAMESPACE,
    PROCESSING_NAMESPACE,
    TEI_NS,
    XML_NS,
)

#: Set on each page break that links to its scan.
SCAN_LINK = f"{{{PROCESSING_NAMESPACE}}}scan-link"
#: Set by the compiler on a page break kept from a passage it left out (`omitted_page_breaks`).
_OMITTED = f"{{{PROCESSING_NAMESPACE}}}omitted"
#: Set by the compiler on a page break in force where a transcluded range begins.
_OPENING = f"{{{PROCESSING_NAMESPACE}}}opening"

_PB = f"{{{TEI_NS}}}pb"
_DIV = f"{{{TEI_NS}}}div"
_SEG = f"{{{TEI_NS}}}seg"
_TRANSCLUDE = f"{{{PROCESSING_NAMESPACE}}}transclude"
#: Ordinary notes, standoff annotations and headers do not mark the running text.
#: Visible instruction/description notes are handled explicitly by _candidates.
_EXCLUDED = frozenset(
    {f"{{{TEI_NS}}}note", f"{{{TEI_NS}}}standOff", f"{{{TEI_NS}}}teiHeader"}
)
_SIDDUR = "urn:x-opensiddur:text:siddur:"
_PARALLEL_ITEM = f"{{{PROCESSING_NAMESPACE}}}parallelItem"
_PROJECT = f"{{{PROCESSING_NAMESPACE}}}project"
_PARALLEL = f"{{{PROCESSING_NAMESPACE}}}parallel"
#: Set on each piece of an element a parallel compile divided (first, middle, last).
_PART = f"{{{PROCESSING_NAMESPACE}}}part"
#: Divisions around a transclusion whose pieces beside it were empty and pruned
#: (`marker_reconstruct.P_SECTIONS`).
_SECTIONS = f"{{{PROCESSING_NAMESPACE}}}sections"
#: Words inside these are not the running text a page break can be moved up to.
_NOT_RUNNING = _EXCLUDED | {f"{{{TEI_NS}}}head", f"{{{TEI_NS}}}label"}
#: Elements that are set as blocks: a break before one goes inside, to its first words.
_BLOCKS = frozenset(
    [
        f"{{{TEI_NS}}}{name}"
        for name in (
            "p",
            "div",
            "lg",
            "l",
            "ab",
            "head",
            "list",
            "item",
            "label",
            "titlePage",
            "docTitle",
            "titlePart",
            "docImprint",
            "docEdition",
            "docAuthor",
            "byline",
            "epigraph",
            "imprimatur",
            "front",
            "body",
            "back",
            "table",
            "row",
            "cell",
        )
    ]
    + [
        f"{{{PROCESSING_NAMESPACE}}}{name}"
        for name in ("parallel", "parallelItem", "transclude")
    ]
)


@dataclass(frozen=True)
class _Break:
    element: etree.ElementBase
    edition: str
    printings: frozenset[str]


def _parse(pb: etree.ElementBase) -> _Break:
    tokens = (pb.get("ed") or "").split()
    printings = tokens[1:]
    if printings and not any("/" in token for token in printings):
        # A sigil in words ("sukkot rites") names one printing, not one per word.
        printings = [" ".join(printings)]
    return _Break(pb, tokens[0] if tokens else "", frozenset(printings))


def _is_rubric(element: etree.ElementBase) -> bool:
    return element.tag == f"{{{TEI_NS}}}note" and element.get("type") in {
        "instruction",
        "description",
    }


def _candidates(root: etree.ElementBase) -> list[_Break]:
    found = []
    for pb in root.iter(_PB):
        if not pb.get("facs"):
            continue
        if any(
            ancestor.tag in _EXCLUDED and not _is_rubric(ancestor)
            for ancestor in pb.iterancestors()
        ):
            continue
        found.append(_parse(pb))
    return found


def _group(element: etree.ElementBase) -> etree.ElementBase | None:
    """The nearest enclosing transclusion, or None for the document itself."""
    return next(element.iterancestors(_TRANSCLUDE), None)


def _siddur_path(element: etree.ElementBase) -> str | None:
    if element.tag == _TRANSCLUDE:
        urn = element.get("target") or ""
    elif element.tag == _DIV:
        # A book that sets one section twice in a file names it once; the later setting
        # says it is the same place (`@sameAs`).
        urn = element.get("corresp") or element.get("sameAs") or ""
    else:
        return None
    return _urn_path(urn)


def _urn_path(urn: str) -> str | None:
    if not urn.startswith(_SIDDUR):
        return None
    # A target pinned to a project (`…@project`) names the same unit.
    return urn[len(_SIDDUR) :].split("#")[0].split("@")[0].strip("/") or None


def _segments(path: str) -> list[str]:
    return path.split("/")


def _shared(printing: str, context: str) -> int:
    """How many leading path segments two paths share."""
    count = 0
    for a, b in zip(_segments(printing), _segments(context)):
        if a != b:
            break
        count += 1
    return count


def _matches(printing: str, context: str) -> bool:
    return (
        printing == context
        or printing.startswith(context + "/")
        or context.startswith(printing + "/")
    )


def _prints(printing: str, context: str) -> bool:
    """Whether a printing is of the unit `context`, or of a unit enclosing it."""
    return printing == context or context.startswith(printing + "/")


def _is_path(printing: str) -> bool:
    """A printing named by a `siddur:` path (`purim`, `chol/arvit`), not in words
    (`sukkot rites`)."""
    return " " not in printing


def _best(printings: list[str], contexts: set[str]) -> str | None:
    """The printing matching a context most closely, the first in document order on a tie.

    Of printings sharing as much of a context, the context's own printing comes before
    a printing of a unit inside it (a service's own page before its repetition's).
    """
    matched = [
        (
            max(_shared(p, c) for c in contexts if _matches(p, c)),
            p in contexts,
            -i,
            p,
        )
        for i, p in enumerate(printings)
        if any(_matches(p, c) for c in contexts)
    ]
    return max(matched)[3] if matched else None


def _page_number(brk: _Break) -> int | None:
    n = brk.element.get("n") or ""
    return int(n) if n.isdigit() else None


def _behind(selection: list[_Break], latest: _Break | None) -> set[str]:
    """The printings whose every break in `selection` is a page well before the page the
    book is on (`latest`): an earlier place in the edition, not this text's next page.
    A facing translation's page is one off, so a page or two back is not behind."""
    current = _page_number(latest) if latest is not None else None
    if current is None:
        return set()
    pages: dict[str, list[int | None]] = {}
    for brk in selection:
        for printing in brk.printings:
            pages.setdefault(printing, []).append(_page_number(brk))
    return {
        printing
        for printing, numbers in pages.items()
        if all(n is not None and n < current - 2 for n in numbers)
    }


def _deciding_unit(
    paths: list[str], units: list[set[str]], edition: set[str], entered: bool = True
) -> set[str] | None:
    """The nearest context unit whose printing decides a group's links, or None.

    A unit decides when the edition prints it (a printing of it, or of a unit enclosing
    it; a printing somewhere inside a broad unit, a whole service, does not make it one)
    and either the group has a break of it, or of a unit inside it, or the book has
    `entered` the edition's pages: its context has linked a page of the edition before
    the group, so a text with no break of the unit's printing began on a page already
    open. A book that has not yet borrowed by context from the edition sets the text as
    the edition does not print it there (the edition's unit of that name is another
    text), and the unit says nothing about which printing to link.
    """
    printed = {p for p in edition if _is_path(p)}
    for level in units:
        if not any(_prints(p, c) for p in printed for c in level):
            continue
        if entered or any(
            _prints(p, c) or p.startswith(c + "/") for p in paths for c in level
        ):
            return level
    return None


def _choose(
    printings: list[str],
    units: Iterable[set[str]],
    earlier: set[str] = frozenset(),
    edition: set[str] = frozenset(),
    entered: bool = True,
    current: set[str] = frozenset(),
    behind: set[str] = frozenset(),
) -> set[str] | None:
    """The printings the context chooses (possibly none), or None for printings in words.

    `printings` are the group's, in document order. `units` are the ``siddur:`` paths of the
    units around the group, nearest first; `earlier` the printings of the nearest earlier
    break in an enclosing group; `edition` every printing the edition's breaks name anywhere
    in the book; `entered` whether the context has linked a page of the edition before.

    The nearest unit that the edition prints decides (:func:`_deciding_unit`). Its own
    printing is the group's choice, and if the group has no break of it -- no page of that
    printing begins inside this text -- the group links none: a break of another printing
    would be a page of some other place in the book, among the pages of this one. Only a
    unit decides that; an earlier break says which of the group's printings is meant, never
    that none is.

    Printings named in words are not paths and are compared with nothing: a group of them
    cannot be told apart by its context, and links them all.
    """
    paths = [p for p in printings if _is_path(p)]
    if not paths:
        return None
    units = [level for level in units if level]
    level = _deciding_unit(paths, units, edition, entered)
    if level is not None:
        # A unit the edition prints by its own name (a service's repetition) is not
        # where a printing of the unit enclosing it (the service) stands: once the book
        # is on that unit's own pages, an enclosing printing whose pages are behind
        # them is the service's earlier place, not this one. Birnbaum also names a
        # unit's later pages by the section around it (a wedding's grace): those are
        # ahead of the page the book is on, and still its pages.
        candidates = paths
        if any(p == c or p.startswith(c + "/") for p in current for c in level):
            candidates = [
                p
                for p in paths
                if p not in behind
                or any(p == c or p.startswith(c + "/") for c in level)
            ]
        best = _best(candidates, level)
        return {best} if best else set()
    best = _best(paths, set(earlier))
    if best:
        return {best}
    # The edition prints none of the context: the book arranges the text its own way, and
    # the scan of the nearest printing shows the same words.
    # Failing any shared path, the first printing: one scan of the same words, not all.
    contexts = set().union(*units, earlier)
    scored = [
        (max((_shared(p, c) for c in contexts), default=0), -i, p)
        for i, p in enumerate(paths)
    ]
    return {max(scored)[2]}


def _context(
    group: etree.ElementBase | None, earlier: Iterable[_Break]
) -> tuple[list[set[str]], set[str]]:
    """The context of a group: the enclosing units, nearest first; and an earlier break's
    printings."""
    units: list[set[str]] = []
    node = group
    while node is not None:
        parent = node.getparent()
        for urn in (node.get(_SECTIONS) or "").split():
            if path := _urn_path(urn):
                units.append({path})
        for enclosing in [*_open_pieces(node), parent]:
            path = _siddur_path(enclosing) if enclosing is not None else None
            if path:
                units.append({path})
        node = parent
    enclosing = set(group.iterancestors()) if group is not None else set()
    for brk in earlier:
        brk_group = _group(brk.element)
        if brk.printings and (brk_group is None or brk_group in enclosing):
            return units, set(brk.printings)
    return units, set()


def _open_pieces(element: etree.ElementBase) -> list[etree.ElementBase]:
    """The divided elements still open where `element` stands beside their pieces, nearest
    first.

    A parallel compile closes each enclosing division before a transclusion and reopens it
    after (``p:part``): the last piece before the transclusion says which are open. Inside a
    ``p:parallel`` the pieces are reproduced in each column, so its first column says. A
    ``p:parallel`` with no piece and no words (empty rows between two transclusions, or
    rows of bare markers: a page break, the end of a conditional) says nothing, and the
    search goes on before it.
    """
    for sibling in element.itersiblings(preceding=True):
        if not isinstance(sibling.tag, str):
            continue
        if sibling.get(_PART):
            return _open_chain(sibling)
        if sibling.tag == _PARALLEL:
            columns = list(sibling.iterchildren(_PARALLEL_ITEM))
            if (
                not any(child.get(_PART) for column in columns for child in column)
                and not "".join(
                    "".join(column.itertext()) for column in columns
                ).strip()
            ):
                continue
            column = columns[0] if columns else None
            pieces = [c for c in column if c.get(_PART)] if column is not None else []
            return _open_chain(pieces[-1]) if pieces else []
    return []


def _open_chain(piece: etree.ElementBase | None) -> list[etree.ElementBase]:
    """A piece and its last pieces inside it, while each continues later; nearest first."""
    chain = []
    while piece is not None and piece.get(_PART) in ("first", "middle"):
        chain.append(piece)
        inner = [c for c in piece if isinstance(c.tag, str) and c.get(_PART)]
        piece = inner[-1] if inner else None
    return chain[::-1]


def mark_scan_links(root: etree.ElementBase) -> None:
    """Mark, in place, each page break that links to its scan where the tree uses it."""
    candidates = _candidates(root)
    rubric = [brk for brk in candidates if _within_rubric(brk.element)]
    omitted = [brk for brk in candidates if brk.element.get(_OMITTED) == "true"]
    opening = [
        brk
        for brk in candidates
        if brk.element.get(_OPENING) == "true" and not _within_rubric(brk.element)
    ]
    ordinary = [
        brk
        for brk in candidates
        if not _within_rubric(brk.element)
        and brk.element.get(_OMITTED) != "true"
        and brk.element.get(_OPENING) != "true"
    ]
    position = {id(brk.element): i for i, brk in enumerate(candidates)}
    # Newly eligible rubric breaks use existing context, without redefining the
    # edition's printings or becoming earlier-printing hints for ordinary text. So do
    # breaks kept from a passage the book leaves out: the book does not set their pages.
    _mark_choices(ordinary, ordinary, position)
    _mark_choices(rubric, ordinary, position, candidates)
    _mark_choices(omitted, ordinary, position, candidates)
    _mark_choices(opening, ordinary, position, candidates)
    _unmark_omitted_off_edition(candidates)
    columns = _Columns(root)
    rubric_ids = {id(brk.element) for brk in rubric}
    for brk in reversed(candidates):
        if brk.element.get(SCAN_LINK):
            _attach(brk.element, columns, rubric_ids)
    # Attachment can reorder breaks when their shared first word is inside an
    # inline wrapper. Collapse the moved chain in its current document order;
    # the original candidate order can unmark its middle before its predecessor
    # is visited, leaving two links to the same scan beside one word. Breaks kept from
    # left-out passages go first: one the book's next break supersedes must not take the
    # link of a break of the book's own before it.
    for pb in root.iter(_PB):
        if pb.get(_OMITTED) == "true" or pb.get(_OPENING) == "true":
            _unmark_if_empty_page(pb)
    for pb in root.iter(_PB):
        _unmark_if_empty_page(pb)
    _suppress_repeated_pages(root)


def _unmark_omitted_off_edition(candidates: list[_Break]) -> None:
    """Unmark a kept break of a left-out passage unless the book is on its edition's pages.

    A left-out passage may hold the pages of texts it borrows from other editions (the
    Kaddish of a siddur, left out of a book of selichot): the book is not on those pages
    after it, and those breaks say nothing about the page it is on. The book is on the
    pages of the edition its column linked last. A kept break of the page it is on already
    says nothing new either.
    """
    last: dict[str, tuple[str, str | None]] = {}
    for brk in candidates:
        if not brk.element.get(SCAN_LINK) or _within_rubric(brk.element):
            continue
        column = next(brk.element.iterancestors(_PARALLEL_ITEM), None)
        role = column.get("role") if column is not None else "primary"
        page = (brk.edition, brk.element.get("facs"))
        if brk.element.get(_OMITTED) == "true":
            on = last.get(role)
            if on is None or on[0] != brk.edition or on == page:
                del brk.element.attrib[SCAN_LINK]
                continue
        last[role] = page


def _suppress_repeated_pages(root: etree.ElementBase) -> None:
    """Link only when a column's source page changes, across module boundaries.

    A conditional or rubric may be skipped by the electronic reader. At its end,
    retain both possible page states; suppress a later marker only if every path
    has already linked that page. Source page breaks themselves remain intact.
    """
    states = {}
    scopes = []
    rubrics = {}
    opening = f"{{{JLPTEI_NAMESPACE}}}conditional"
    closing = f"{{{JLPTEI_NAMESPACE}}}endConditional"
    xml_id = f"{{{XML_NS}}}id"
    # Match occurrences, not just identifiers. A sliced copy can lack the
    # end marker even when another copy of that same scope still has one.
    pending = {}
    pairs = {}
    for node in root.iter(opening, closing):
        if node.tag == opening and (identity := node.get(xml_id)):
            pending.setdefault(identity, []).append(node)
        elif node.tag == closing:
            identity = (node.get("target") or "").removeprefix("#")
            if candidates := pending.get(identity):
                pairs[node] = candidates.pop()
    explicitly_closed = set(pairs.values())

    def lane(node, column):
        group = _group(node)
        project = (column.get(_PROJECT) if column is not None else None) or (
            group.get(_PROJECT) if group is not None else None
        )
        return project, column.get("role") if column is not None else "primary"

    def merge(before, scope_project=None):
        for key in states.keys() | before.keys():
            if scope_project is None or key[0] == scope_project:
                states[key] = states.get(key, frozenset({None})) | before.get(
                    key, frozenset({None})
                )

    def column_project(node):
        column = next(node.iterancestors(_PARALLEL_ITEM), None)
        return column.get(_PROJECT) if column is not None else None

    for event, node in etree.iterwalk(root, events=("start", "end")):
        if event == "end":
            # Explicit pairs can span several compiled blocks or parallel rows.
            for index in range(len(scopes) - 1, -1, -1):
                start, parent, before = scopes[index]
                if parent is node and start not in explicitly_closed:
                    merge(before)
                    del scopes[index]
            if node in rubrics:
                merge(rubrics.pop(node))
            continue
        if _is_rubric(node):
            # Even an instruction without j:condition can be hidden by settings.
            rubrics[node] = dict(states)
        if node.tag == opening:
            scopes.append((node, node.getparent(), dict(states)))
        elif node.tag == closing:
            start = pairs.get(node)
            index = next(
                (i for i in range(len(scopes) - 1, -1, -1) if scopes[i][0] is start),
                None,
            )
            if index is None:
                states.clear()
            else:
                # The next scope may belong to the other column, not be nested here.
                _, _, before = scopes.pop(index)
                # Limit a parallel scope to its edition only when both ends
                # identify it. Include that project's full-width passages.
                project = column_project(node)
                merge(before, project if project == column_project(start) else None)
        elif node.tag == _PB and node.get(SCAN_LINK):
            column = next(node.iterancestors(_PARALLEL_ITEM), None)
            # Unpaired text continues the primary reading stream. Leaving its
            # role unset would give it a fresh page state whenever a translation
            # gap switches the layout between columns and full width.
            key = (*lane(node, column), _parse(node).edition)
            node.set(f"{{{PROCESSING_NAMESPACE}}}scan-lane", json.dumps(key))
            page = node.get("facs")
            if states.get(key) == frozenset({page}):
                del node.attrib[SCAN_LINK]
            states[key] = frozenset({page})


def _within_rubric(element: etree.ElementBase) -> bool:
    return any(_is_rubric(a) for a in element.iterancestors())


def _mark_choices(
    candidates: list[_Break],
    context: list[_Break],
    position: dict[int, int],
    choices: list[_Break] | None = None,
) -> None:
    choice_groups: dict[tuple[etree.ElementBase | None, str], list[_Break]] = {}
    for brk in choices if choices is not None else candidates:
        choice_groups.setdefault((_group(brk.element), brk.edition), []).append(brk)
    groups: dict[tuple[int, str], list[_Break]] = {}
    group_elements: dict[int, etree.ElementBase | None] = {}
    for brk in candidates:
        group = _group(brk.element)
        group_elements[id(group)] = group
        groups.setdefault((id(group), brk.edition), []).append(brk)

    editions: dict[str, set[str]] = {}
    for brk in context:
        editions.setdefault(brk.edition, set()).update(brk.printings)

    borrowed: set[int] = set()
    for (group_id, edition), breaks in groups.items():
        selection = choice_groups[(group_elements[group_id], edition)]
        sets = {brk.printings for brk in selection if brk.printings}
        if not sets:
            chosen = None
        else:
            printings = list(
                dict.fromkeys(p for brk in selection for p in sorted(brk.printings))
            )
            first = position[id(selection[0].element)]
            units, earlier = _context(
                group_elements[group_id],
                (brk for brk in reversed(context) if position[id(brk.element)] < first),
            )
            # Whether the context has linked a page of the edition before: a text
            # the book borrows (no unit of the context decided) does not count.
            latest = next(
                (
                    brk
                    for brk in reversed(context)
                    if position[id(brk.element)] < first
                    and brk.edition == edition
                    and brk.printings
                    and brk.element.get(SCAN_LINK)
                    and id(brk.element) not in borrowed
                ),
                None,
            )
            # The page the book is on, and whether it has reached the edition's pages
            # at all: a text it borrows (no unit of the context decided) counts for
            # neither.
            current = set(latest.printings) if latest is not None else set()
            entered = bool(earlier) or latest is not None
            known = editions.get(edition, set())
            behind = _behind(selection, latest)
            chosen = _choose(printings, units, earlier, known, entered, current, behind)
            paths = [p for p in printings if _is_path(p)]
            if paths and _deciding_unit(paths, units, known, entered) is None:
                borrowed.update(id(brk.element) for brk in breaks)
        for brk in breaks:
            if chosen is None or not brk.printings or brk.printings & chosen:
                brk.element.set(SCAN_LINK, "true")


def _unmark_if_empty_page(pb: etree.ElementBase) -> None:
    """A page whose words begin on the next page links nothing: the next one is linked.

    Two breaks of one printing moved up to the same words, or a source's blank page, would
    otherwise set two symbols in one place for one line; so would a unit's own break and
    the break of the text it opens with, when both are the one page of the scan; so would
    a break of every printing of an edition before one printing's break. Breaks of
    different printings or editions side by side are otherwise not consecutive pages,
    and each keeps its link.
    """
    if not pb.get(SCAN_LINK) or (pb.tail or "").strip():
        return
    # Breaks that link nothing (another printing's pages) set no symbol between them.
    following = pb.getnext()
    while (
        following is not None
        and following.tag == _PB
        and not following.get(SCAN_LINK)
        and not (following.tail or "").strip()
    ):
        following = following.getnext()
    if not (
        following is not None and following.tag == _PB and following.get(SCAN_LINK)
    ):
        return
    this, that = _parse(pb), _parse(following)
    same_printing = (this.edition, this.printings) == (that.edition, that.printings)
    # A break naming no printing is a page of every printing of its edition, so a
    # printing's break beside it is that printing's later page.
    every_printing = this.edition == that.edition and not this.printings
    # A break kept from a passage the book leaves out stands for whatever page that passage
    # ended on, which the edition's next break, of any printing, supersedes.
    omitted = this.edition == that.edition and (
        pb.get(_OMITTED) == "true" or pb.get(_OPENING) == "true"
    )
    if (
        same_printing
        or every_printing
        or omitted
        or pb.get("facs") == following.get("facs")
    ):
        del pb.attrib[SCAN_LINK]


def _in_title_page(element: etree.ElementBase) -> bool:
    return any(a.tag == f"{{{TEI_NS}}}titlePage" for a in element.iterancestors())


class _Columns:
    """The parallel items of a tree, in document order, to find the next one in a column."""

    def __init__(self, root: etree.ElementBase):
        self.items = list(root.iter(_PARALLEL_ITEM))
        self.index = {id(item): i for i, item in enumerate(self.items)}

    def following(self, item: etree.ElementBase):
        """The later items of the same column (role), in document order."""
        role = item.get("role")
        for later in self.items[self.index[id(item)] + 1 :]:
            if later.get("role") == role:
                yield later


def _attach(pb: etree.ElementBase, columns: _Columns, rubric_ids: set[int]) -> None:
    """Move a marked page break to just before the next words in its column."""
    if _in_title_page(pb) or _rubric_words_follow(pb):
        return
    target = _next_words(pb, columns)
    if target is None:
        del pb.attrib[SCAN_LINK]
    elif not _in_line(pb, *target) and not _crosses_rubric_break(
        pb, target, rubric_ids
    ):
        _move(pb, *target)


def _crosses_rubric_break(pb: etree.ElementBase, target, rubric_ids: set[int]) -> bool:
    """Do not move an earlier page past a visible rubric's later page boundary."""
    column = next(pb.iterancestors(_PARALLEL_ITEM), None)
    group = _group(pb)
    project = (column.get(_PROJECT) if column is not None else None) or (
        group.get(_PROJECT) if group is not None else None
    )
    for element, where in _positions_after(pb, None, project):
        if element is target[0] and where == target[1]:
            return False
        if (
            where != "text"
            or element.tag != _PB
            or not element.get(SCAN_LINK)
            or id(element) not in rubric_ids
        ):
            continue
        other = next(element.iterancestors(_PARALLEL_ITEM), None)
        if (
            column is not None
            and other is not None
            and column.get("role") != other.get("role")
        ):
            continue
        return True
    return False


def _rubric_words_follow(pb: etree.ElementBase) -> bool:
    """Keep a page boundary inside the visible rubric whose words it precedes.

    Ordinary notes remain excluded. A break outside a rubric still seeks running
    prayer words, preserving the existing placement and column behaviour.
    """
    rubric = next((a for a in pb.iterancestors() if _is_rubric(a)), None)
    if rubric is None:
        return False
    for element, where in _positions_after(pb, rubric):
        words = element.text if where == "text" else element.tail
        if not (words or "").strip():
            continue
        container = element if where == "text" else element.getparent()
        if container is None:
            continue
        for ancestor in (container, *container.iterancestors()):
            if ancestor is rubric:
                return True
            if ancestor.tag in _NOT_RUNNING and not _is_rubric(ancestor):
                break
    return False


def _in_line(pb: etree.ElementBase, element: etree.ElementBase, where: str) -> bool:
    """Whether the words are already in the break's own line, so it need not move.

    They are when they follow it in the same element: in its tail, a later sibling's
    tail, or the text of a later sibling that is not a block of its own (a highlight, a
    quotation; not a paragraph).
    """
    if where == "tail":
        return element is pb or element.getparent() is pb.getparent()
    return element.getparent() is pb.getparent() and element.tag not in _BLOCKS


def _next_words(pb: etree.ElementBase, columns: _Columns):
    """Where the next running words after a page break begin, in its own book.

    (element, "text") is the element's text, (element, "tail") its tail; None when no
    words follow. The search starts in the text the break belongs to -- its nearest
    transclusion, and its column -- and goes on into an enclosing text only while that is
    of the same project: a page that begins at the end of one of an edition's texts has
    its words in the edition's next one, but never in another book's. A parallel text is
    cut into blocks at its alignment points, and a page often begins at a cut: its words
    are then in the column's next block. A break outside the columns enters only the
    column of its own project.
    """
    column = next(pb.iterancestors(_PARALLEL_ITEM), None)
    text = _group(pb)
    text_project = text.get(_PROJECT) if text is not None else None
    # The break's own project: its column's, in a parallel text, whose wrapper names the
    # primary text's project for both columns.
    project = (column.get(_PROJECT) if column is not None else None) or text_project
    while True:
        found = _words_within(pb, column, text, project, columns)
        if found is not None or text is None:
            return found
        enclosing = _group(text)
        if enclosing is None or enclosing.get(_PROJECT) != text_project:
            return None
        text = enclosing


def _words_within(pb, column, text, project, columns):
    """The next words after a break that are inside `text` (None: the whole document)."""
    inside_text = column is not None and (text is None or _is_inside(column, text))
    found = _first_words(_positions_after(pb, column if inside_text else text, project))
    if found is None and inside_text:
        for later in columns.following(column):
            if text is not None and not _is_inside(later, text):
                break
            found = _first_words(_positions_within(later, project))
            if found is not None:
                break
    return found


def _is_inside(element: etree.ElementBase, ancestor: etree.ElementBase) -> bool:
    return any(a is ancestor for a in element.iterancestors())


def _first_words(positions):
    for element, where in positions:
        if where == "text":
            if (
                isinstance(element.tag, str)
                and (element.text or "").strip()
                and _running(element)
            ):
                return element, where
        else:
            parent = element.getparent()
            if (element.tail or "").strip() and parent is not None and _running(parent):
                return element, where
    return None


def _positions_after(
    node: etree.ElementBase, scope: etree.ElementBase | None, project: str | None = None
):
    """Each place text can be, in document order, after a node and within `scope`."""
    current = node
    while current is not None and current is not scope:
        yield current, "tail"
        following = current.getnext()
        if following is not None:
            yield from _positions_within(following, project)
            current = following
        else:
            current = current.getparent()


def _positions_within(element: etree.ElementBase, project: str | None = None):
    """Each place text can be, in document order, within an element. A column of another
    project than `project` is passed over: its words are another text's."""
    if (
        element.tag == _PARALLEL_ITEM
        and project is not None
        and element.get(_PROJECT) not in (None, project)
    ):
        return
    yield element, "text"
    for child in element:
        yield from _positions_within(child, project)
        yield child, "tail"


def _running(element: etree.ElementBase) -> bool:
    return not any(e.tag in _NOT_RUNNING for e in (element, *element.iterancestors()))


def _remove(pb: etree.ElementBase) -> None:
    parent = pb.getparent()
    previous = pb.getprevious()
    if previous is None:
        parent.text = (parent.text or "") + (pb.tail or "")
    else:
        previous.tail = (previous.tail or "") + (pb.tail or "")
    parent.remove(pb)
    pb.tail = None


def _move(pb: etree.ElementBase, element: etree.ElementBase, where: str) -> None:
    """Put a break just before the words at (element, where).

    Words inside inline elements (a link, a highlight, a divine name, one reading of a
    choice) take the break before the outermost of them, never inside: a link would nest
    in a link, a superscript would raise the symbol. Words opening a block take it as the
    block's first content, without the block's leading layout space, which the break would
    otherwise turn into a space at the start of the line.
    """
    host = element if where == "text" else element.getparent()
    # A flow transclusion projects source paragraphs to ordinary seg carriers. Do
    # not lift a break out of a carrier that already encloses both the break
    # and its next word: that would put it before the carrier's earlier words.
    # Only stop within unstyled segment ancestors of the same projected call;
    # links, choices, highlights and names still need to be escaped intact.
    common_carriers = set()
    call = next(pb.iterancestors(_TRANSCLUDE), None)
    if call is None or call.get("type") != "flow":
        # Likewise a plain segment that holds the break as well as its next words (a
        # break in one printing's reading, before words after the choice): lifted out
        # of it, the break would stand before the segment's earlier words.
        for carrier in pb.iterancestors():
            if carrier.tag in _BLOCKS or carrier is call:
                break
            if carrier.tag == _SEG and not any(
                carrier.get(attr) for attr in ("rend", "rendition", "style")
            ):
                common_carriers.add(carrier)
    else:
        for carrier in pb.iterancestors():
            if carrier is call:
                break
            if carrier.tag != _SEG or any(
                carrier.get(attr) for attr in ("rend", "rendition", "style")
            ):
                common_carriers.clear()
            else:
                common_carriers.add(carrier)
    outermost_inline = None
    for candidate in (host, *host.iterancestors()):
        if candidate.tag in _BLOCKS or candidate in common_carriers:
            break
        outermost_inline = candidate
    _remove(pb)
    if where == "tail" and element.tag == _PB:
        # Moved up to a break moved there before it: the earlier page goes first, before
        # every break that stands with it at those words.
        first = element
        while (previous := first.getprevious()) is not None:
            if previous.tag != _PB or (previous.tail or "").strip():
                break
            first = previous
        first.addprevious(pb)
    elif outermost_inline is not None:
        # Breaks are attached in reverse source order. Prepend this earlier one
        # before the chain already attached to the same inline first word;
        # appending would reverse the chain and let an unqualified ancestor
        # break override the authored edition used by the following line.
        first = outermost_inline
        while (previous := first.getprevious()) is not None:
            if previous.tag != _PB or (previous.tail or "").strip():
                break
            first = previous
        first.addprevious(pb)
    elif where == "text":
        pb.tail, element.text = (element.text or "").lstrip(), None
        element.insert(0, pb)
    else:
        pb.tail, element.tail = element.tail, None
        element.addnext(pb)
