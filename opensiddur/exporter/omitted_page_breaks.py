"""The page breaks of a passage a compile leaves out (#412).

A ``tei:pb`` with ``@facs`` says where a page of a scanned edition begins, and everything after
it, up to the next one, is on that page. When a page begins inside a passage that a compile
leaves out -- a ``j:conditional`` whose condition is false, such as Monday's psalm in a book
for Thursday -- the break goes with the passage, and what follows the passage is credited to
the last break that survived, a page or more too early.

The break cannot simply be moved out of the passage: it belongs mid-text, often in a file
other books transclude whole. So the compiler keeps it instead: :func:`page_breaks_in` finds
the breaks a left-out passage holds, following its transclusions, and the compiler sets the
last of each edition and printing, empty, where the passage ends. The page state then carries
forward; only the break's place in the left-out words is lost, as they are.

Breaks inside a ``j:option`` are not carried: which wording a left-out passage would have set
is not known (its declarations are left out with it), and the breaks of a wording the book
does not set are left out on purpose (#451). For the same reason, nothing is kept from a
false scope whose condition reads ``opensiddur:variant``, the printing or wording a text is
set in. Nor are breaks inside notes, which do not mark the running text.
"""

from collections.abc import Callable, Iterable, Iterator

from lxml.etree import ElementBase

from opensiddur.exporter.constants import JLPTEI_NAMESPACE, TEI_NS, is_element_node

_PB = f"{{{TEI_NS}}}pb"
_TRANSCLUDE = f"{{{JLPTEI_NAMESPACE}}}transclude"
_NOT_RUNNING = frozenset(
    {
        f"{{{JLPTEI_NAMESPACE}}}option",
        f"{{{TEI_NS}}}note",
        f"{{{TEI_NS}}}standOff",
        f"{{{TEI_NS}}}teiHeader",
    }
)

#: Given a ``j:transclude``, the first and last elements of the range it names (the range
#: runs on through the last one's descendants), or None if it cannot be resolved.
Resolve = Callable[[ElementBase], tuple[ElementBase, ElementBase] | None]


def page_breaks_in(element: ElementBase, resolve: Resolve) -> list[ElementBase]:
    """The scan page breaks in ``element`` and what it transcludes, in document order."""
    found: list[ElementBase] = []
    _scan(element.iter(), resolve, found, seen=set())
    return found


def _scan(nodes: Iterable, resolve: Resolve, found: list, seen: set) -> None:
    for node in nodes:
        if not is_element_node(node) or node.tag not in (_PB, _TRANSCLUDE):
            continue
        if node.tag in _NOT_RUNNING or any(
            ancestor.tag in _NOT_RUNNING for ancestor in node.iterancestors()
        ):
            continue
        if node.tag == _PB:
            if node.get("facs"):
                found.append(node)
            continue
        key = (node.get("target"), node.get("targetEnd"))
        if key in seen:
            continue
        bounds = resolve(node)
        if bounds is None:
            continue
        seen.add(key)
        try:
            _scan(range_nodes(*bounds), resolve, found, seen)
        finally:
            seen.discard(key)


def range_nodes(start: ElementBase, end: ElementBase) -> Iterator[ElementBase]:
    """Every element from ``start`` through ``end`` and its descendants, in document order.

    A milestone range runs from its milestone to the last element before the next one, often
    in another parent, so the range is read off the document order, not one subtree.
    """
    started = past_end = False
    for node in start.getroottree().getroot().iter():
        if node is start:
            started = True
        if not started:
            continue
        if past_end and not any(a is end for a in node.iterancestors()):
            return
        if node is end:
            past_end = True
        yield node
