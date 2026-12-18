"""Put the milestones of a unit that is exactly one block outside that block.

A unit that coincides with a whole paragraph, line group, line or anonymous block used to be
written with its milestones inside the block::

    <tei:lg><tei:pb/><tei:milestone unit="stanza" corresp="…/1"/><tei:l>…</tei:l><tei:milestone unit="stanza"/></tei:lg>

That is valid, but a transclusion copies the range between the milestones, so the block itself
is lost: the stanza arrives as loose lines, the paragraph as loose text, and neither is set as a
stanza or a paragraph. With the milestones outside, the block is in the range::

    <tei:pb/><tei:milestone unit="stanza" corresp="…/1"/><tei:lg><tei:l>…</tei:l></tei:lg><tei:milestone unit="stanza"/>

Only a unit of the book's own structure (a stanza, a prayer part, a petition) whose scope is the
*whole* block moves. Where a scope ends is decided as the reference database decides it
(`refdb.milestone_terminates`), so a move never changes what a URN names. A unit that starts or
ends partway through a block is a fragment of it and stays where it is, as do units that run
across blocks. A text's reference systems — verses, chapters, reading divisions — never move:
they are independent of the paragraphing, and a verse that happens to fill a paragraph is no
more a paragraph than one that does not. See schema/JLPTEI-3.md, "A unit that is a whole
paragraph or stanza".
"""

from __future__ import annotations

from lxml import etree

from opensiddur.exporter.refdb import milestone_terminates

TEI = "http://www.tei-c.org/ns/1.0"
_MILESTONE = f"{{{TEI}}}milestone"
_PB = f"{{{TEI}}}pb"
_CHOICE = f"{{{TEI}}}choice"
BLOCKS = frozenset(f"{{{TEI}}}{name}" for name in ("p", "ab", "lg", "l"))

#: Reference systems of a text (its verses and chapters, mishnayot, reading divisions) run
#: independently of how a book sets it in paragraphs, and may cross them. That one of their
#: units happens to fill a paragraph says nothing about the paragraph, so they stay put.
REFERENCE_UNITS = frozenset(
    {"verse", "half-verse", "verse-part", "edition-verse", "chapter", "book", "mishnah"}
)
REFERENCE_UNIT_FAMILIES = ("parsha", "aliyah", "maftir")


def is_reference_unit(unit: str) -> bool:
    return unit in REFERENCE_UNITS or unit.split(".", 1)[0] in REFERENCE_UNIT_FAMILIES


def _blank(text: str | None) -> bool:
    return not (text or "").strip()


def _is_break_choice(element) -> bool:
    """Whether `element` is a choice among page breaks: each option holds page breaks only
    (the pages of one text printed more than once, one option per printing)."""
    if element.tag != _CHOICE or not _blank(element.text) or not len(element):
        return False
    return all(
        _blank(option.text)
        and _blank(option.tail)
        and all(child.tag == _PB and _blank(child.tail) for child in option)
        for option in element
    )


def _is_page_break(element) -> bool:
    return element.tag == _PB or _is_break_choice(element)


def _leading_page_breaks(block):
    """The page breaks a block opens with and the element after them, or None.

    None when the block opens with text, or holds anything but elements. A choice among page
    breaks counts as a page break.
    """
    if not _blank(block.text):
        return None
    children = list(block)
    if any(not isinstance(child.tag, str) for child in children):
        return None  # a comment or processing instruction; leave the block be
    leading = 0
    while leading < len(children) and _is_page_break(children[leading]):
        if not _blank(children[leading].tail):
            return None
        leading += 1
    if leading == len(children):
        return None
    return children[:leading], children[leading]


def _first_milestone_after(block):
    """The first milestone after `block` in document order, if nothing but page breaks and
    whitespace come between them (the block's next sibling, or the head of that sibling when
    it is a block); otherwise None."""
    if not _blank(block.tail):
        return None
    following = block.getnext()
    while following is not None and following.tag == _PB:
        if not _blank(following.tail):
            return None
        following = following.getnext()
    if following is None or not isinstance(following.tag, str):
        return None
    if following.tag == _MILESTONE:
        return following
    if following.tag in BLOCKS:
        found = _leading_page_breaks(following)
        if found is not None and found[1].tag == _MILESTONE:
            return found[1]
    return None


def _whole_block_unit(block):
    """The leading page breaks, start milestone and terminator (or None) of the unit whose
    scope is all of `block`; None if there is no such unit.

    The block's content, ignoring leading page breaks and whitespace, must open with a
    milestone carrying a `corresp`, and that milestone's scope must end exactly where the block
    does: the first milestone that ends it is either the block's closing child (a terminator,
    with nothing after it), or the first thing after the block.
    """
    found = _leading_page_breaks(block)
    if found is None:
        return None
    leading, start = found
    unit = start.get("unit")
    if (
        start.tag != _MILESTONE
        or not unit
        or not start.get("corresp")
        or is_reference_unit(unit)
    ):
        return None
    # Milestones at any depth inside the block, in document order; all follow `start`.
    for inner in block.iter(_MILESTONE):
        if inner is start or not milestone_terminates(start, inner):
            continue
        if inner is block[-1] and inner.get("corresp") is None and _blank(inner.tail):
            return leading, start, inner
        return None  # the scope ends inside the block
    following = _first_milestone_after(block)
    if following is not None and milestone_terminates(start, following):
        return leading, start, None
    return None


def _hoist(block, leading, start, end) -> None:
    # The whitespace the block is indented with, when it stands on a line of its own; the moved
    # milestones are set on lines of their own the same way, as a pretty-printed document would
    # have them. Elsewhere they are joined to their neighbours.
    previous = block.getprevious()
    before = previous.tail if previous is not None else block.getparent().text
    indent = before if before and _blank(before) and "\n" in before else None
    # Before the block: its leading page breaks, then the start milestone, in order. What
    # followed the start milestone inside the block becomes the block's opening text. A choice
    # among page breaks is phrase-level, so it stays at the start of the block.
    staying = [element for element in leading if element.tag != _PB]
    if staying:
        staying[-1].tail = start.tail
    else:
        block.text = start.tail
    for element in (*(e for e in leading if e.tag == _PB), start):
        element.tail = indent
        block.addprevious(element)
    if end is None:
        return  # the next unit's milestone ends this one
    # After the block: the terminator, followed by whatever followed the block. The text
    # before the terminator is its previous sibling's tail (or the block's text), so it stays
    # in the block.
    after = block.tail
    block.tail = indent
    block.addnext(end)
    end.tail = after


def hoist_block_milestones(root) -> int:
    """Move the milestones of every unit that is a whole block outside it, in place.

    Inner blocks are done first, so that a unit hoisted out of a line can go on out of its line
    group when it is the whole group too, and a second call changes nothing. Nested units on the
    same block (a stanza that is exactly one prayer part) all move, the outer one outermost.
    Returns how many units moved.
    """
    moved = 0
    for block in reversed(list(root.iter(*BLOCKS))):
        if block.getparent() is None:
            continue
        while (found := _whole_block_unit(block)) is not None:
            _hoist(block, *found)
            moved += 1
    return moved


def _prolog_end(xml: str) -> int:
    """Where the root element starts: after the XML declaration, comments, processing
    instructions and document type declaration that may precede it."""
    i = 0
    while True:
        while i < len(xml) and xml[i].isspace():
            i += 1
        if xml.startswith("<?", i):
            close, length = xml.find("?>", i + 2), 2
        elif xml.startswith("<!--", i):
            close, length = xml.find("-->", i + 4), 3
        elif xml.startswith("<!DOCTYPE", i):
            bracket, close, length = xml.find("[", i), xml.find(">", i), 1
            if 0 <= bracket < close:  # an internal subset, which may contain ">"
                end_subset = xml.find("]", bracket)
                close = xml.find(">", end_subset) if end_subset >= 0 else -1
        else:
            return i
        if close < 0:
            return i
        i = close + length


def _epilog_start(xml: str) -> int:
    """Where what follows the root element (comments, processing instructions) starts."""
    i = len(xml)
    while True:
        j = i
        while j > 0 and xml[j - 1].isspace():
            j -= 1
        if xml.endswith("?>", 0, j):
            opening = xml.rfind("<?", 0, j - 2)
        elif xml.endswith("-->", 0, j):
            opening = xml.rfind("<!--", 0, j - 3)  # "--" cannot occur inside a comment
        else:
            return j
        if opening < 0:
            return j
        i = opening


def hoist_block_milestones_in_text(xml: str) -> str:
    """:func:`hoist_block_milestones` for a serialized document (see
    :func:`transform_text`)."""
    return transform_text(xml, hoist_block_milestones)


def transform_text(xml: str, transform) -> str:
    """Apply ``transform`` (a function of the root element that changes it in place and
    returns whether it changed anything) to a serialized document.

    The text is returned unchanged, byte for byte, when nothing changes (or when it is not
    well-formed XML), so importers that write strings do not reformat files this has no
    business with. When something changes, whatever stands outside the root element (the
    XML declaration, comments, processing instructions, a document type declaration) is
    kept exactly as it was written.
    """
    try:
        root = etree.fromstring(xml.encode("utf-8"))
    except etree.XMLSyntaxError:
        # Not this function's to report: the writer's validation says what is wrong.
        return xml
    if not transform(root):
        return xml
    prolog = xml[: _prolog_end(xml)]
    epilog = xml[max(_epilog_start(xml), len(prolog)) :]
    return prolog + etree.tostring(root, encoding="unicode") + epilog
