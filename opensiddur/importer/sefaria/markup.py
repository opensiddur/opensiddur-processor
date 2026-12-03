"""The HTML inside a Sefaria segment, as inline nodes, and what kind of segment it is.

Sefaria's Metsudah segments use a handful of tags:

========================================  ====================================================
markup                                    meaning
========================================  ====================================================
``<b>``                                   the opening words of a prayer, an emphasized line,
                                          or (unpointed, the whole segment) a heading
``<small>``                               Hebrew: a quieter line, a seasonal insertion, or
                                          (unpointed) a label; English: a rubric
``<i>``                                   English: a transliterated word, or a rubric
``<big>``                                 a larger heading
``<span>`` (no class)                     Hebrew words inside the English
``<br>``                                  a line break
``<sup class="footnote-marker">`` then    a footnote: its marker, then its text, which may
``<i class="footnote">``                  hold ``<i>`` and ``<br>`` of its own
========================================  ====================================================

:func:`parse_segment` reads a segment into :class:`Text`, :class:`Styled`, :class:`Break` and
:class:`Footnote` nodes; :func:`hebrew_kind` and :func:`english_kind` say what a segment is,
which is what decides where it goes (``blocks.py``). Pointing decides between a Hebrew heading
and Hebrew text that happens to be bold: Metsudah's headings (``אבות``) are unpointed, its
liturgy pointed.
"""

from __future__ import annotations

import enum
import logging
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from functools import cache

from lxml import etree, html

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Text:
    text: str


@dataclass(frozen=True)
class Styled:
    """``style`` is one of bold, italic, small, large, foreign (Hebrew inside English) or
    superscript."""

    style: str
    children: tuple[Node, ...]


@dataclass(frozen=True)
class Break:
    pass


@dataclass(frozen=True)
class Correction:
    """A misprint and its correction (``corrections.yaml``): the corrected words are the text's
    words wherever words are compared, and both are written, as ``tei:sic`` and ``tei:corr``."""

    sic: str
    corr: str


@dataclass(frozen=True)
class Footnote:
    marker: str
    children: tuple[Node, ...]
    #: the note's kind in the standoff: ``commentary`` (the book's numbered footnotes), or
    #: ``instruction`` for a rubric the book ties to a word with a reference asterisk
    #: (``align.pair_reference_notes``)
    kind: str = "commentary"


Node = Text | Styled | Break | Footnote | Correction

_TAG_STYLES = {
    "b": "bold",
    "strong": "bold",
    "i": "italic",
    "em": "italic",
    "small": "small",
    "big": "large",
    "span": "foreign",
    "sup": "superscript",
}


def _classes(element: etree._Element) -> set[str]:
    return set((element.get("class") or "").split())


def _children(element: etree._Element) -> tuple[Node, ...]:
    nodes: list[Node] = []
    if element.text:
        nodes.append(Text(element.text))
    children = list(element)
    i = 0
    while i < len(children):
        child = children[i]
        if not isinstance(child.tag, str):  # a comment or processing instruction
            if child.tail:
                nodes.append(Text(child.tail))
            i += 1
            continue
        tag = child.tag.lower()
        if tag == "sup" and "footnote-marker" in _classes(child):
            marker = child.text_content().strip()
            body: tuple[Node, ...] = ()
            nxt = children[i + 1] if i + 1 < len(children) else None
            # The note follows its marker directly; text between the two would be lost.
            if (
                nxt is not None
                and isinstance(nxt.tag, str)
                and nxt.tag.lower() == "i"
                and "footnote" in _classes(nxt)
                and not (child.tail or "").strip()
            ):
                body = _children(nxt)
                nodes.append(Footnote(marker, body))
                if nxt.tail:
                    nodes.append(Text(nxt.tail))
                i += 2
                continue
            logger.warning("a footnote marker %r has no footnote after it", marker)
            nodes.append(Footnote(marker, body))
        elif tag == "i" and "footnote" in _classes(child):
            logger.warning("a footnote with no marker: %r", child.text_content()[:40])
            nodes.append(Footnote("", _children(child)))
        elif tag == "br":
            nodes.append(Break())
        elif tag in _TAG_STYLES:
            nodes.append(Styled(_TAG_STYLES[tag], _children(child)))
        else:
            logger.warning("unknown tag <%s> in a segment; its text is kept", tag)
            nodes.extend(_children(child))
        if child.tail:
            nodes.append(Text(child.tail))
        i += 1
    return tuple(nodes)


@cache
def parse_segment(segment: str) -> tuple[Node, ...]:
    if not segment.strip():
        return ()
    root = html.fragment_fromstring(segment, create_parent="div")
    return _children(root)


#: A position or reference asterisk at the start of a segment (``*Blessed are You``, ``(*Between
#: Rosh Hashanah``, ``*During the Ten Days``, ``* If you forgot``) and at its end (``for a
#: blessing*``). The book uses them to mark where to continue and what a note refers to; the
#: files' conditionals and anchored notes do that, so none is kept.
_LEADING_ASTERISK = re.compile(r"^(\s*\(?)\*+\s?")
_TRAILING_ASTERISK = re.compile(r"\*+(\s*)$")


def strip_asterisks(nodes: tuple[Node, ...]) -> tuple[tuple[Node, ...], bool, bool]:
    """``nodes`` without a position or reference asterisk at the segment's start or end, and
    whether each was there. Only the first and the last words are looked at: an asterisk in
    the middle of a segment is left as it is (the write check reports it)."""
    first = _edge_text(nodes, last=False)
    last = _edge_text(nodes, last=True)
    leading = first is not None and _LEADING_ASTERISK.search(first.text) is not None
    trailing = last is not None and _TRAILING_ASTERISK.search(last.text) is not None
    if not leading and not trailing:
        return nodes, False, False

    def edit(node: Node) -> Node:
        if node is first and leading:
            node = Text(_LEADING_ASTERISK.sub(r"\1", node.text))
        if node is last and trailing:
            node = Text(_TRAILING_ASTERISK.sub(r"\1", node.text))
        return node

    return _map_text(nodes, edit), leading, trailing


def _edge_text(nodes: tuple[Node, ...], *, last: bool) -> Text | None:
    """The first (or last) text node with a word in it, at any depth of styling, if it comes
    before (after) every other word."""
    content = [
        n
        for n in nodes
        if not isinstance(n, Break) and not (isinstance(n, Text) and not n.text.strip())
    ]
    if not content:
        return None
    node = content[-1 if last else 0]
    if isinstance(node, Text):
        return node
    if isinstance(node, Styled):
        return _edge_text(node.children, last=last)
    return None


def _map_text(nodes: tuple[Node, ...], edit) -> tuple[Node, ...]:
    out: list[Node] = []
    for node in nodes:
        if isinstance(node, Text):
            out.append(edit(node))
        elif isinstance(node, Styled):
            out.append(Styled(node.style, _map_text(node.children, edit)))
        else:
            out.append(node)
    return tuple(out)


def walk(nodes: Iterable[Node], *, footnotes: bool = False) -> Iterator[Node]:
    """Every node, depth first; a footnote's text only when ``footnotes``."""
    for node in nodes:
        yield node
        if isinstance(node, Styled):
            yield from walk(node.children, footnotes=footnotes)
        elif isinstance(node, Footnote) and footnotes:
            yield from walk(node.children, footnotes=footnotes)


def plain_text(nodes: Iterable[Node]) -> str:
    """The words of a segment, without its footnotes, whitespace collapsed."""
    parts: list[str] = []
    for node in walk(nodes):
        if isinstance(node, Text):
            parts.append(node.text)
        elif isinstance(node, Correction):
            parts.append(node.corr)
        elif isinstance(node, Break):
            parts.append(" ")
    return " ".join("".join(parts).split())


_POINTING = re.compile("[ְ-ׇּׁׂ]")
_HEBREW_LETTER = re.compile("[א-ת]")


def is_pointed(text: str) -> bool:
    return bool(_POINTING.search(text))


def has_hebrew(text: str) -> bool:
    return bool(_HEBREW_LETTER.search(text))


def _content(nodes: tuple[Node, ...]) -> tuple[Node, ...]:
    """The nodes that carry words: without footnotes, breaks and blank text."""
    return tuple(
        n
        for n in nodes
        if not isinstance(n, (Footnote, Break))
        and not (isinstance(n, Text) and not n.text.strip())
    )


def wholly(nodes: tuple[Node, ...], styles: set[str]) -> bool:
    """Whether every word of the segment is inside one of ``styles``, at any depth."""
    content = _content(nodes)
    if not content:
        return False
    for node in content:
        if not isinstance(node, Styled):
            return False
        if node.style not in styles and not wholly(node.children, styles):
            return False
    return True


def opens_with(nodes: tuple[Node, ...], style: str) -> bool:
    """Whether the segment's first words are in ``style`` (possibly inside another style)."""
    content = _content(nodes)
    if not content:
        return False
    first = content[0]
    if not isinstance(first, Styled):
        return False
    return first.style == style or opens_with(first.children, style)


class HebrewKind(enum.Enum):
    EMPTY = "empty"
    #: an unpointed label printed whole in bold or small: a heading or a rubric
    LABEL = "label"
    #: pointed text whose first words are bold: the opening of a prayer
    BOLD_OPENING = "bold_opening"
    TEXT = "text"


class EnglishKind(enum.Enum):
    EMPTY = "empty"
    #: printed whole in bold: a heading
    HEADING = "heading"
    #: printed whole in small or italic: a rubric (or, beside Hebrew, a translated label)
    RUBRIC = "rubric"
    TEXT = "text"


#: A label is a few words; a long unpointed bold or small passage is text.
MAX_LABEL_WORDS = 8


#: A text's number, as the Selichot numbers its selichot: a Hebrew numeral and a stop
#: (``א.`` to ``ק.``) before the selichah's description, title or nothing.
NUMBER = re.compile(r"\s*[\u05d0-\u05ea]{1,3}\.(\s|$)")


def is_numbered(nodes: tuple[Node, ...]) -> bool:
    """A segment that numbers the text after it: ``יא. <small>חתום שמעון בר יצחק</small>``,
    ``ד. <b>במוצאי מנוחה</b>``, ``נז.`` -- the numeral, then nothing pointed."""
    text = plain_text(nodes)
    return bool(NUMBER.match(text)) and not is_pointed(text)


def _unbolded(nodes: tuple[Node, ...]) -> tuple[Node, ...]:
    """The nodes without the words printed in bold."""
    out: list[Node] = []
    for node in nodes:
        if isinstance(node, Styled):
            if node.style != "bold":
                out.append(Styled(node.style, _unbolded(node.children)))
        else:
            out.append(node)
    return tuple(out)


def _instruction_quoting(nodes: tuple[Node, ...], text: str) -> bool:
    """A halachic note in small print that quotes the words it is about, pointed (``אם שכח לומר
    טַל וּמָטָר ונזכר ...``): unpointed at its start and mostly unpointed."""
    found = text.split()
    return (
        has_hebrew(text)
        and wholly(nodes, {"small"})
        and len(found) >= 4
        and not any(is_pointed(word) for word in found[:2])
        and sum(1 for word in found if not is_pointed(word)) * 2 >= len(found)
    )


def hebrew_kind(nodes: tuple[Node, ...]) -> HebrewKind:
    text = plain_text(nodes)
    if not text:
        return HebrewKind.EMPTY
    if is_numbered(nodes):
        return HebrewKind.LABEL
    if _instruction_quoting(nodes, text):
        return HebrewKind.LABEL
    if (
        has_hebrew(text)
        and wholly(nodes, {"small"})
        and not is_pointed(plain_text(_unbolded(nodes)))
    ):
        # (Its pointed words, if any, quoted in bold: "... אומרים הקהל <b>וִיהִי נֹֽעַם</b>")
        # An instruction in small print, however long ("ש"ץ מתחיל בקול רם והצבור עונין
        # אחריו פסוק אחר פסוק ..."): the book prints its texts pointed.
        return HebrewKind.LABEL
    if (
        has_hebrew(text)
        and not is_pointed(text)
        and len(text.split()) <= MAX_LABEL_WORDS
        and wholly(nodes, {"bold", "small", "large"})
    ):
        return HebrewKind.LABEL
    if opens_with(nodes, "bold"):
        return HebrewKind.BOLD_OPENING
    return HebrewKind.TEXT


def english_kind(nodes: tuple[Node, ...]) -> EnglishKind:
    if not plain_text(nodes):
        return EnglishKind.EMPTY
    if wholly(nodes, {"bold", "large"}):
        return EnglishKind.HEADING
    if wholly(nodes, {"small", "italic"}):
        return EnglishKind.RUBRIC
    return EnglishKind.TEXT


def split_leading(
    nodes: tuple[Node, ...], styles: set[str], *, hebrew: bool
) -> tuple[tuple[Node, ...], tuple[Node, ...]] | None:
    """A paragraph that opens with a label or instruction and goes on with the words it governs
    (``<small>בחורף:</small> מַשִּׁיב הָרֽוּחַ``, ``<i>In winter:</i> Who causes the wind``):
    the leading run printed in ``styles`` (unpointed, in Hebrew), and the rest; None when the
    paragraph does not open so, or is nothing else."""
    position = 0
    while position < len(nodes) and (
        isinstance(nodes[position], Break)
        or (isinstance(nodes[position], Text) and not nodes[position].text.strip())
    ):
        position += 1
    first = nodes[position] if position < len(nodes) else None
    if hebrew and isinstance(first, Styled) and first.style in styles:
        # The label and the words in one run of small print, a line between them
        # (<small>בחנוכה ופורים אומרים כאן ועל הנסים<br><b>עַל הַנִּסִּים</b> ...</small>)
        breaks = [
            k for k, child in enumerate(first.children) if isinstance(child, Break)
        ]
        if (
            breaks
            and plain_text(first.children[: breaks[0]])
            and not is_pointed(plain_text(first.children[: breaks[0]]))
            and is_pointed(plain_text(first.children[breaks[0] + 1 :]))
        ):
            return (
                (Styled(first.style, first.children[: breaks[0]]),),
                (Styled(first.style, first.children[breaks[0] + 1 :]),)
                + nodes[position + 1 :],
            )
        # ... or after a colon (<small>לתענית ציבור: <b>שִׂים שָׁלוֹם</b> ...</small>)
        opening = first.children[0] if first.children else None
        if not breaks and isinstance(opening, Text) and ":" in opening.text:
            at = opening.text.index(":") + 1
            label, words = opening.text[:at], opening.text[at:]
            rest = ((Text(words),) if words.strip() else ()) + first.children[1:]
            if (
                label.strip(" :")
                and not is_pointed(label)
                and is_pointed(plain_text(rest))
            ):
                return (
                    (Styled(first.style, (Text(label),)),),
                    (Styled(first.style, rest),) + nodes[position + 1 :],
                )
    end = position
    while end < len(nodes):
        node = nodes[end]
        if (
            isinstance(node, Styled)
            and node.style in styles
            and not (hebrew and is_pointed(plain_text(node.children)))
        ):
            end += 1
        elif isinstance(node, (Break, Footnote)) or (
            isinstance(node, Text) and not node.text.strip()
        ):
            end += 1
        else:
            break
    while end > position and not isinstance(nodes[end - 1], Styled):
        end -= 1
    while (
        not hebrew
        and end > position
        and plain_text(nodes[position:end]).rstrip().endswith(("[", "("))
    ):
        # An English instruction with a name set in roman inside brackets (<i>From the evening
        # service [</i>Maariv<i>] on December 4 ... we say the following line.</i>): it runs on
        # through the run that closes the bracket.
        close = "]" if plain_text(nodes[position:end]).rstrip().endswith("[") else ")"
        closing = next(
            (
                k + 1
                for k in range(end, len(nodes))
                if isinstance(nodes[k], Styled)
                and nodes[k].style in styles
                and close in plain_text(nodes[k].children)
            ),
            None,
        )
        if closing is None or not all(
            isinstance(n, (Text, Break)) for n in nodes[end : closing - 1]
        ):
            break
        end = closing
    if (
        not hebrew
        and end > position
        and not plain_text(nodes[position:end]).rstrip().endswith(":")
    ):
        # An English instruction with names set in roman inside it (<i>From the Musaf of </i>
        # Shemini Atzeres<i> until ... you should say:</i>): it runs to its first italic words
        # that end with a colon, so that a second instruction is not taken with the first.
        ends = [
            k + 1
            for k in range(end, len(nodes))
            if isinstance(nodes[k], Styled)
            and nodes[k].style in styles
            and plain_text(nodes[k].children).rstrip().endswith(":")
        ]
        if ends and all(
            isinstance(n, (Text, Break, Footnote))
            or (isinstance(n, Styled) and n.style in styles | {"foreign"})
            for n in nodes[position : ends[0]]
        ):
            end = ends[0]
    label, rest = nodes[:end], nodes[end:]
    if end == position or not plain_text(rest):
        return None
    if hebrew and not is_pointed(plain_text(rest)):
        return None
    return label, rest


#: A label set before the words it governs ("לְר"ח:") is a word or two and a colon.
MAX_LEADING_LABEL_WORDS = 3


def leading_label(nodes: tuple[Node, ...]) -> tuple[Node | None, tuple[Node, ...]]:
    """A Hebrew segment that opens with an unpointed small label ending in a colon
    (``<small>לְר"ח:</small> רֹאשׁ הַחֹדֶשׁ הַזֶּה``): the label, and the rest."""
    content = _content(nodes)
    if not content:
        return None, nodes
    first = content[0]
    if isinstance(first, Styled) and first.style == "small":
        label = plain_text(first.children)
        if label.endswith(":") and len(label.split()) <= MAX_LEADING_LABEL_WORDS:
            index = nodes.index(first)
            rest = nodes[index + 1 :]
            if plain_text(rest):
                return first, rest
    return None, nodes


#: The marks a verse of scripture ends with: a colon, as the Metsudah volumes print sof pasuq,
#: and sof pasuq itself.
VERSE_ENDINGS = (":", "׃")


#: Where else a verse can open: after a full stop, which some texts print between verses
#: (Nehemiah 9:6-11) and others inside one (Genesis 2:2), so that it never ends one by itself.
VERSE_BREAKS = (*VERSE_ENDINGS, ".")


#: The words a text quotes scripture with, as consonant skeletons (``util.incipit.words``, which
#: drops a word's inner vav and yod: כָּאָמוּר is ``כאמר``): a verse can open after one of them,
#: though no sof pasuq or full stop precedes it (אָמַר רַבִּי אֶלְעָזָר's שֶׁנֶּאֱמַר וְכָל בָּנַיִךְ, Isaiah
#: 54:13 whole). Not וְאוֹמֵר or וּכְתִיב, whose skeletons are those of scripture's own וְאָמַר
#: (Isaiah 6:3), Kaddish's וְאִמְרוּ and the Amidah's וּכְתוֹב.
CITATION_FORMULAS = frozenset(
    {"שנאמר", "ונאמר", "כאמר", "ככתב", "וככתב", "שכתב", "דכתב", "כדכתב"}
)


def verse_segments(nodes: tuple[Node, ...]) -> list[str]:
    """A Hebrew phrase's words (after its label), split after each sof pasuq or full stop that
    more words follow, and after a citation formula (:data:`CITATION_FORMULAS`): the places inside
    it where a verse of scripture can open. A phrase that prints a run of verses (a whole psalm, in
    a paragraph volume) is one segment per verse."""
    from opensiddur.importer.util.incipit import words

    segments: list[str] = []
    current: list[str] = []
    for token in plain_text(leading_label(nodes)[1]).split():
        current.append(token)
        if (
            token.endswith(VERSE_BREAKS)
            or words(token)
            and words(token)[-1] in CITATION_FORMULAS
        ):
            segments.append(" ".join(current))
            current = []
    if current or not segments:
        segments.append(" ".join(current))
    return segments
