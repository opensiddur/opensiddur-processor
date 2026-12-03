"""Build the JLPTEI files of a Sefaria work's Hebrew and English projects.

Each language's project is laid out as the house style lays out a siddur (Birnbaum, Asher):

- ``index.xml``: the full header, with the source bibl, and a ``siddur:siddur`` division that
  transcludes each top-level part of the book.
- **Structure files**, one for each node of Sefaria's schema, named by the node's ``siddur:``
  URN (``structure/<work>.yaml``). An inner node transcludes its children. A leaf holds its
  heading, the rubrics between its texts and a transclusion of each text, in order: a
  ``siddur:`` division holds no words of its own besides headings and rubrics.
- **Text files**, one for each text the work sets (``match.py``), named by its URN: a
  ``tei:div`` with that URN, the text's heading, and the text with a phrase milestone
  (``metsudah:<text path>/<n>``, ``phrases.py``) before each phrase. A text printed again later
  in the book is transcluded from its first printing and has no second file.

Both projects have the same files and the same URNs, so the English sets beside the Hebrew,
phrase by phrase. A rubric Metsudah gives only in English, opposite an empty Hebrew segment, is
in the English project only.

Rendering:

- Hebrew is stored decomposed (``util/hebrew.to_nfkd``).
- Bold, the opening words of a prayer, is presentation and is dropped.
- Small Hebrew print (a quieter line, a seasonal insertion) is ``tei:hi rend="small"``; an
  unpointed label before the words it governs (``לְר"ח:``) is an instruction.
- English italic is ``tei:hi rend="italic"``; ``<span>`` (Hebrew inside English) is
  ``tei:foreign xml:lang="he"``; a line break is a space.
- A footnote is a ``tei:anchor`` in the text and a ``tei:note type="commentary"`` in the file's
  ``tei:standOff``; inside a rubric, its anchor follows the rubric.
"""

from __future__ import annotations

import dataclasses
import html
import re
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any

from lxml import etree

from opensiddur.importer.sefaria.align import Pair
from opensiddur.importer.sefaria.blocks import (
    Heading,
    Item,
    Rubric,
    TextBlock,
    is_heading,
    is_phrase,
)
from opensiddur.importer.sefaria.conditions import (
    Conditions,
    ConditionsError,
    Insertion,
    InsidePart,
    LeafGate,
    condition_xml,
    negated_xml,
)
from opensiddur.importer.sefaria.later import LaterEnglish, LaterRubric
from opensiddur.importer.sefaria.markup import (
    VERSE_ENDINGS,
    Break,
    Correction,
    EnglishKind,
    Footnote,
    HebrewKind,
    Node,
    Styled,
    Text,
    english_kind,
    leading_label,
    plain_text,
    split_leading,
    verse_segments,
)
from opensiddur.importer.sefaria.phrases import phrase_urn
from opensiddur.importer.sefaria.works import Work
from opensiddur.importer.util.hebrew import to_nfkd
from opensiddur.importer.util.incipit import TEXT_PREFIX, words
from opensiddur.importer.util.tei_project import PROJECT_SOURCE_BIBL_ID, tei_document

SIDDUR_PREFIX = f"{TEXT_PREFIX}siddur:"
LICENCE_NAMES = {
    "https://creativecommons.org/licenses/by/3.0/": "Creative Commons Attribution 3.0 Unported",
}
SEFARIA_URL = "https://www.sefaria.org"


def esc(text: str) -> str:
    return html.escape(text, quote=False)


def attr(text: str) -> str:
    return html.escape(text, quote=True)


def siddur_urn(path: str) -> str:
    return f"{SIDDUR_PREFIX}{path}"


def file_stem(urn: str, clashes: Collection[str] = frozenset()) -> str:
    """A file named by a URN's path: ``prayer:amidah/avot`` -> ``amidah_avot``; a ``siddur:``
    URN keeps the prefix ``siddur_`` so that it can never meet a text's file. A path two text
    namespaces use (``clashes``) is told apart as its phrases are: ``poem_hamavdil_...``."""
    namespace, _, path = urn[len(TEXT_PREFIX) :].partition(":")
    if path in clashes and namespace != "prayer":
        path = f"{namespace}/{path}"
    stem = path.replace("/", "_").replace("-", "_")  # a run of verses: psalms_3_2_9
    return f"siddur_{stem}" if namespace == "siddur" else stem


# --------------------------------------------------------------------------------------------
# Inline content
# --------------------------------------------------------------------------------------------


@dataclass
class Notes:
    """The footnotes a file anchors, numbered within the file. A note set only at some printings
    of its text (``later.py``) carries the condition deciding where, as its ``j:condition``."""

    prefix: str
    entries: list[tuple[str, tuple[Node, ...]]] = field(default_factory=list)
    #: note id -> the XML of its ``j:condition``'s content
    conditions: dict[str, str] = field(default_factory=dict)
    #: note id -> its kind (``Footnote.kind``), where not ``commentary``
    kinds: dict[str, str] = field(default_factory=dict)
    #: the condition a footnote anchored next takes, by its words (``later.english_words``):
    #: the first printing's instruction footnote, where later printings leave it out
    pending: dict[tuple[str, ...], str] = field(default_factory=dict)

    def anchor(self, note: Footnote, condition: str | None = None) -> str:
        """The note's anchor. A commentary note set only under ``condition`` carries it as its
        ``j:condition``; an instruction (or description) is conditioned with ``j:conditional``
        around its anchor instead, as the schema has it."""
        xml_id = f"{self.prefix}_{len(self.entries) + 1}"
        self.entries.append((xml_id, note.children))
        if condition is None and self.pending:
            from opensiddur.importer.sefaria.later import english_words

            condition = self.pending.pop(english_words(note.children), None)
        anchor = f'<tei:anchor xml:id="{xml_id}"/>'
        if note.kind != "commentary":
            self.kinds[xml_id] = note.kind
            if condition:
                return f'<j:conditional xml:id="{xml_id}_when">{condition}</j:conditional>{anchor}<j:endConditional target="#{xml_id}_when"/>'
        elif condition:
            self.conditions[xml_id] = condition
        return anchor


def _text(text: str, lang: str) -> str:
    return esc(to_nfkd(text) if lang == "he" else text)


def render(
    nodes: Iterable[Node], lang: str, notes: Notes | None, *, in_note: bool = False
) -> str:
    """Inline nodes as TEI. In a note (``in_note``) a footnote's anchor cannot be set, and the
    caller sets it after the note (:func:`footnotes_in`)."""
    out: list[str] = []
    for node in nodes:
        if isinstance(node, Text):
            out.append(_text(node.text, lang))
        elif isinstance(node, Correction):
            out.append(
                f"<tei:choice><tei:sic>{_text(node.sic, lang)}</tei:sic>"
                f"<tei:corr>{_text(node.corr, lang)}</tei:corr></tei:choice>"
            )
        elif isinstance(node, Break):
            out.append(" ")
        elif isinstance(node, Footnote):
            if notes is not None and not in_note:
                out.append(notes.anchor(node))
        elif isinstance(node, Styled):
            inner = render(node.children, lang, notes, in_note=in_note)
            if node.style == "bold":
                out.append(inner)
            elif node.style == "italic":
                out.append(
                    f'<tei:hi rend="italic">{inner}</tei:hi>' if lang != "he" else inner
                )
            elif node.style in ("small", "large"):
                out.append(
                    f'<tei:hi rend="{node.style}">{inner}</tei:hi>'
                    if not in_note
                    else inner
                )
            elif node.style == "superscript":
                out.append(f'<tei:hi rend="superscript">{inner}</tei:hi>')
            elif node.style == "foreign":
                hebrew = render(node.children, "he", notes, in_note=in_note)
                out.append(f'<tei:foreign xml:lang="he">{hebrew}</tei:foreign>')
            else:  # pragma: no cover - markup.py produces no other style
                out.append(inner)
    return "".join(out)


def footnotes_in(nodes: Iterable[Node]) -> list[Footnote]:
    found: list[Footnote] = []
    for node in nodes:
        if isinstance(node, Footnote):
            found.append(node)
        elif isinstance(node, Styled):
            found.extend(footnotes_in(node.children))
    return found


def _trim(xml: str) -> str:
    return " ".join(xml.split())


def instruction(
    nodes: tuple[Node, ...],
    lang: str,
    notes: Notes | None,
    *,
    kind: str = "instruction",
) -> str:
    """A rubric: its words as a note, then the anchors of its footnotes."""
    body = _trim(render(nodes, lang, notes, in_note=True))
    if not body:
        return ""
    anchors = (
        "".join(notes.anchor(n) for n in footnotes_in(nodes))
        if notes is not None
        else ""
    )
    return f'<tei:note type="{kind}" xml:lang="{lang}">{body}</tei:note>{anchors}'


def conditional_open(xml_id: str, note: str, condition: str) -> str:
    """A ``j:conditional`` whose note is a rubric (``instruction``): the anchors of the rubric's
    footnotes, which the conditional cannot hold, follow it."""
    head, end, anchors = note.rpartition("</tei:note>")
    return f'<j:conditional xml:id="{xml_id}">{head}{end}{condition}</j:conditional>{anchors}'


def rubric_xml(pair: Pair, lang: str, notes: Notes | None) -> str:
    """A rubric pair in one language: English printed whole in bold is a description (what
    the text is, "1) the existence of God"), anything else an instruction."""
    nodes = pair.he if lang == "he" else pair.en
    if not plain_text(nodes):
        return ""
    # A heading inside a text (the text joined across it) names the passage after it.
    kind = (
        "description"
        if is_heading(pair)
        or (lang == "en" and english_kind(nodes) is EnglishKind.HEADING)
        else "instruction"
    )
    return instruction(nodes, lang, notes, kind=kind)


def phrase_xml(
    pair: Pair,
    lang: str,
    notes: Notes,
    milestone: str | None,
    *,
    label: bool = True,
    cuts: list[tuple[int, int, str]] | None = None,
) -> str:
    """A phrase in one language. Its Hebrew label (``לְר"ח:``) is an instruction before it,
    unless ``label`` is false: the label is then the note of the phrase's conditional. ``cuts``
    are milestones set inside its words (:func:`_insert_cuts`): the verses that open and end
    inside it."""
    nodes = pair.he if lang == "he" else pair.en
    mark = (
        f'<tei:milestone unit="phrase" corresp="{attr(milestone)}"/>'
        if milestone
        else ""
    )
    if not plain_text(nodes) and not footnotes_in(nodes):
        return mark + "".join(m for _, _, m in cuts or ())
    prefix = ""
    if lang == "he":
        found, nodes = leading_label(nodes)
        if found is not None and label:
            prefix = instruction((found,), lang, notes) + " "
    body = _trim(render(nodes, lang, notes))
    if cuts:
        body = _insert_cuts(
            body, cuts, lang, verse_segments(pair.he) if lang != "he" else None
        )
    return f"{mark}{prefix}{body}"


def english_instruction(
    nodes: tuple[Node, ...],
) -> tuple[tuple[Node, ...], tuple[Node, ...]] | None:
    """An English phrase that opens with its instruction, the English of a Hebrew label
    (``<i>During the Ten Days of Penitence:</i> Blessed are You``): the instruction, and the
    words; None when it does not open so."""
    split = split_leading(nodes, {"italic", "small"}, hebrew=False)
    if split is not None and plain_text(split[0]).rstrip().endswith(":"):
        return split
    return None


def rubric_condition(table: Conditions, pair: Pair):
    """The condition a rubric gives, if it is a condition rubric: an English rubric known by its
    words, a Hebrew one known by its label (``בחול קודם ברכת המזון אומרים``), or a label standing
    on its own line before the words it governs (<b>לפסח</b>, "On Pesach"), known by its Hebrew
    or else by its English."""
    if pair.he_kind is HebrewKind.EMPTY:
        return table.for_rubric(plain_text(pair.en))
    label = table.for_label(plain_text(pair.he))
    if label is None and pair.he_kind is HebrewKind.LABEL:
        return table.for_rubric(plain_text(pair.en))
    if label is not None and plain_text(pair.en).strip():
        # A label whose English is a rubric for the same days that says how far it governs
        # (לסכות, "On Sukkos say:" through סֻכַּת דָּוִד הַנּוֹפָלֶת): the rubric.
        rubric = table.for_rubric(plain_text(pair.en))
        if rubric is not None and rubric.through and rubric.when == label.when:
            return rubric
    return label


def rubric_note(pair: Pair, lang: str, notes: Notes | None) -> str:
    """A condition rubric as its conditional's note, in the project's language."""
    return instruction(pair.he if lang == "he" else pair.en, lang, notes)


def head_xml(
    pair: Pair, lang: str, notes: Notes | None, *, element: str = "head"
) -> str:
    """A heading (or, in a structure file, a ``tei:label``), with its footnotes anchored."""
    nodes = pair.he if lang == "he" else pair.en
    if not plain_text(nodes):
        return ""
    return f'<tei:{element} xml:lang="{lang}">{_trim(render(nodes, lang, notes))}</tei:{element}>'


#: Closes a phrase's scope without opening another (SIDDUR_URN_SCHEME.md, "Ending a scope").
PHRASE_END = '<tei:milestone unit="phrase"/>'
#: Closes a verse's scope.
VERSE_END = '<tei:milestone unit="verse"/>'


#: A piece of an XML fragment: a tag, an entity (one character of text) or a character.
_XML_PIECE = re.compile(r"<[^>]*>|&[^;]*;|[^<&]", re.DOTALL)
#: The punctuation an English verse milestone is set after, strongest first: a sentence's end,
#: then a clause's.
_SENTENCE_ENDS, _CLAUSE_ENDS = ".;:!?", ",—"
#: How far (as a share of the phrase) an English cut moves to stand after a sentence's end rather
#: than a clause's, or after a clause's rather than between two words.
_CLAUSE_PENALTY, _WORD_PENALTY = 0.05, 0.15
#: What may follow a sentence's end and still end it (``…is Mine.”``).
_CLOSING_QUOTES = frozenset(
    {'"', "'", "’", "”", ")", "]", "&quot;", "&apos;", "&#8217;", "&#8221;"}
)


def _word_starts(xml: str) -> tuple[list[tuple[int, int, int]], str]:
    """Where each word but the first of an XML fragment's text may be cut before -- (the text
    offset of its first character, the fragment offset just after the whitespace before it,
    whether that whitespace follows a sentence's end (0), a clause's (1) or neither (2)) -- and
    the text, an entity as one character. The text of a ``tei:sic`` is not the phrase's (``plain_text`` reads
    the correction), so it is passed over."""
    starts: list[tuple[int, int, int]] = []
    text = 0
    characters: list[str] = []
    in_sic = 0
    previous = " "  # the last text character
    punctuation = ""  # the last text character but a closing quote or bracket
    before_space = ""  # that character, before the last run of whitespace
    after_space = 0  # the fragment offset after the last run of whitespace
    words = False  # whether a word has begun
    for match in _XML_PIECE.finditer(xml):
        piece = match.group()
        if piece.startswith("<"):
            in_sic += piece.startswith("<tei:sic") - piece.startswith("</tei:sic")
            continue
        if in_sic:
            continue
        if piece.isspace():
            if not previous.isspace():
                before_space = punctuation
            after_space = match.end()
        elif previous.isspace() and words:
            kind = (
                0
                if before_space in _SENTENCE_ENDS
                else 1
                if before_space in _CLAUSE_ENDS
                else 2
            )
            starts.append((text, after_space, kind))
        if not piece.isspace():
            words = True
            if piece not in _CLOSING_QUOTES:
                punctuation = piece
        previous = piece
        text += 1
        characters.append(piece if len(piece) == 1 else "\ufffc")
    return starts, "".join(characters)


#: Gale and Church's costs (-log of how often each is seen) of one bead of an alignment of
#: sentences: (Hebrew sentences, English sentences) -> cost.
_BEADS = {
    (1, 1): 0.0,
    (1, 2): 2.3,
    (2, 1): 2.3,
    (2, 2): 4.4,
    (1, 3): 4.6,
    (3, 1): 4.6,
    (1, 0): 4.6,
    (0, 1): 4.6,
}


#: How far a sentence's length in translation varies, per letter (Gale and Church's s²).
_LENGTH_VARIANCE = 4.0


def _hebrew_letters(text: str) -> int:
    return sum("\u05d0" <= c <= "\u05ea" for c in text)


def align_sentences(
    hebrew: list[int], english: list[int]
) -> list[tuple[int, int, int, int]]:
    """Gale and Church's alignment of a phrase's Hebrew sentences with its English ones, by their
    lengths (in letters): beads (first Hebrew, last Hebrew + 1, first English, last English + 1),
    in order, covering both. Lengths are compared in proportion to the whole, so that the
    alignment comes back into step at every sentence rather than drifting over a long paragraph."""
    ratio = sum(english) / max(1, sum(hebrew))
    n, m = len(hebrew), len(english)
    inf = float("inf")
    cost = [[inf] * (m + 1) for _ in range(n + 1)]
    back: list[list[tuple[int, int] | None]] = [[None] * (m + 1) for _ in range(n + 1)]
    cost[0][0] = 0.0
    for i in range(n + 1):
        for j in range(m + 1):
            if cost[i][j] == inf:
                continue
            for (di, dj), prior in _BEADS.items():
                if i + di > n or j + dj > m:
                    continue
                he, en = ratio * sum(hebrew[i : i + di]), sum(english[j : j + dj])
                delta = (en - he) / ((he + en) / 2 * _LENGTH_VARIANCE + 1) ** 0.5
                total = cost[i][j] + prior + delta * delta / 2
                if total < cost[i + di][j + dj]:
                    cost[i + di][j + dj] = total
                    back[i + di][j + dj] = (di, dj)
    beads = []
    i, j = n, m
    while i or j:
        di, dj = back[i][j]  # type: ignore[misc]
        beads.append((i - di, i, j - dj, j))
        i, j = i - di, j - dj
    return beads[::-1]


def _insert_cuts(
    xml: str,
    cuts: list[tuple[int, int, str]],
    lang: str,
    hebrew: list[str] | None = None,
) -> str:
    """Set milestones inside a phrase's words: each cut is (the words of the phrase's Hebrew before
    it, all its Hebrew words, the milestone). In Hebrew, before that word. English has no word of
    the Hebrew's: given the phrase's ``hebrew`` sentences (``verse_segments``), the English
    sentences are aligned with them (:func:`align_sentences`), and a cut is set where the
    sentences it falls between meet, or inside the English of its sentence, at the punctuation
    nearest the same share of it; else at the punctuation nearest the same share of the phrase."""
    starts, text = _word_starts(xml)
    length = len(text)
    if not starts:
        return xml + "".join(milestone for _, _, milestone in cuts)
    penalty = (0.0, _CLAUSE_PENALTY, _WORD_PENALTY)
    spans = _english_spans(starts, text, hebrew) if lang != "he" and hebrew else None
    chosen: list[tuple[int, str]] = []
    last = -1
    for before, total, milestone in cuts:
        candidates = [i for i in range(len(starts)) if i > last]
        if not candidates:
            chosen.append((len(xml), milestone))
            continue
        if lang == "he":
            # the word ``before`` words in: the start after ``before - 1`` word starts
            best = min(candidates, key=lambda i: abs(i + 1 - before))
        elif spans is not None:
            # the bead the cut falls in: its Hebrew words, and the English text that is theirs
            he_start, he_end, en_start, en_end = next(
                (span for span in spans if span[0] <= before < span[1]), spans[-1]
            )
            target = en_start + (before - he_start) / max(1, he_end - he_start) * (
                en_end - en_start
            )
            inside = [
                i for i in candidates if en_start <= starts[i][0] <= en_end
            ] or candidates
            best = min(
                inside,
                key=lambda i: (
                    abs(starts[i][0] - target) / max(1, en_end - en_start)
                    + penalty[starts[i][2]]
                ),
            )
        else:
            share = before / max(1, total)
            best = min(
                candidates,
                key=lambda i: (
                    abs(starts[i][0] / max(1, length) - share) + penalty[starts[i][2]]
                ),
            )
        last = best
        chosen.append((starts[best][1], milestone))
    for position, _, milestone in sorted(
        ((p, i, m) for i, (p, m) in enumerate(chosen)), reverse=True
    ):
        xml = xml[:position] + milestone + xml[position:]
    return xml


def _english_letters(text: str) -> int:
    """The letters of English text that translate words: not the words the translator adds in
    brackets (``there is [long] life``)."""
    return sum(c.isalpha() for c in re.sub(r"\[[^\]]*\]", "", text))


def _english_spans(
    starts: list[tuple[int, int, int]], text: str, hebrew: list[str]
) -> list[tuple[int, int, int, int]] | None:
    """The beads of the alignment of a phrase's Hebrew sentences with its English: (first Hebrew
    word, last Hebrew word + 1, first English text offset, last English text offset); None where
    either has one sentence, or the English has none of its own."""
    english_breaks = (
        [0] + [offset for offset, _, kind in starts if kind == 0] + [len(text)]
    )
    if len(hebrew) < 2 or len(english_breaks) < 3:
        return None
    english = [
        _english_letters(text[a:b]) for a, b in zip(english_breaks, english_breaks[1:])
    ]
    hebrew_words = [0]
    for sentence in hebrew:
        hebrew_words.append(hebrew_words[-1] + len(sentence.split()))
    spans = []
    for he_first, he_last, en_first, en_last in align_sentences(
        [_hebrew_letters(t) for t in hebrew], english
    ):
        spans.append(
            (
                hebrew_words[he_first],
                hebrew_words[he_last],
                english_breaks[en_first],
                english_breaks[en_last],
            )
        )
    return spans


# --------------------------------------------------------------------------------------------
# Documents
# --------------------------------------------------------------------------------------------


def standoff(notes: Notes, lang: str) -> str:
    if not notes.entries:
        return ""
    entries = "".join(
        f'<tei:note type="{notes.kinds.get(xml_id, "commentary")}" target="#{xml_id}" xml:lang="{lang}">'
        + (
            f"<j:condition>{notes.conditions[xml_id]}</j:condition>"
            if xml_id in notes.conditions
            else ""
        )
        + f"<tei:p>{_trim(render(body, lang, None, in_note=True))}</tei:p></tei:note>"
        for xml_id, body in notes.entries
    )
    return f'<tei:standOff type="notes">{entries}</tei:standOff>'


CONDITION_PREFIX = "urn:x-opensiddur:condition:"


def variant_urn(text_urn: str, name: str) -> str:
    """The condition URN of one variant of a text (``schema/JLPTEI-3.md``, textual variants):
    the text's path with the variant's name, in the ``condition:`` namespace."""
    return text_urn.replace(TEXT_PREFIX, CONDITION_PREFIX, 1) + f"/{name}"


def variant_fs(features: list[tuple[str, bool]]) -> str:
    fs = "".join(
        f'<tei:f name="{attr(name)}"><tei:binary value="{"true" if value else "false"}"/></tei:f>'
        for name, value in features
    )
    return f'<tei:fs type="opensiddur:variant">{fs}</tei:fs>'


@dataclass(frozen=True)
class VariantPrinting:
    """A later printing of a text with words of its own (``match.py``, kind "variant")."""

    name: str
    block: TextBlock
    numbers: list[int]
    #: texts the collection names among the variant's own words: first phrase number -> URN
    parts: dict[int, str] = field(default_factory=dict)


class _TextWriter:
    """A text's phrases, rubrics and conditional passages, in one language.

    A condition rubric (``conditions.yaml``) opens a conditional, its note the rubric, which the
    next rubric closes, or the end of the passage it is in -- or, where the passage opens with a
    parenthesis, the phrase that closes it."""

    def __init__(
        self,
        urn: str,
        lang: str,
        notes: Notes,
        conditions: Conditions | None = None,
        clashes: Collection[str] = frozenset(),
        later: LaterEnglish | None = None,
    ):
        self.urn, self.lang, self.notes = urn, lang, notes
        #: what the text's later printings print in English that its first printing does not
        self.later = later or LaterEnglish()
        #: the conditionals the later printings' English takes, numbered apart from the two
        #: languages' shared conditionals: the Hebrew document has none of them
        self.later_count = 0
        #: the paths more than one text namespace uses (``phrases.clashing_paths``)
        self.clashes = clashes
        self.table = conditions or Conditions()
        self.parts: list[str] = []
        self.phrase_open = False
        self.verse_open = False
        self.conditions = 0
        #: the Hebrew document's inline conditionals, numbered apart, so that the two languages'
        #: other conditionals have the same ids
        self.inline = 0
        #: the variant conditionals open, innermost last
        self.open_variants: list[str] = []
        #: the condition rubrics' conditionals open, innermost last: [id, how many variant
        #: conditionals were open when it opened, whether its passage is in parentheses (None:
        #: not known until its first phrase), whether it is to close once it can]
        self.calendars: list[list] = []
        #: an inline alternative that ended the last phrase, and replaces words the next opens
        #: with: (its condition's XML, the replacement)
        self.pending: tuple[str, Any] | None = None
        #: where in ``parts`` the last phrase's words begin
        self.last_phrase_at: int | None = None
        self.last_phrase_words: list[
            str
        ] = []  # the Hebrew words of that phrase, in either language
        #: the editors' insertions (``Conditions.insertions``) a phrase has taken, by id
        self.inserted: set[int] = set()

    def next_id(self, kind: str) -> str:
        if kind == "inline":
            self.inline += 1
            return f"inline_{self.inline}"
        self.conditions += 1
        return f"{kind}_{self.conditions}"

    @property
    def calendar(self) -> list | None:
        """The innermost condition rubric's conditional, when it was opened at this level."""
        if self.calendars and self.calendars[-1][1] == len(self.open_variants):
            return self.calendars[-1]
        return None

    def open_calendar(
        self,
        pair: Pair,
        when,
        through: tuple[str, ...] = (),
        otherwise: tuple[int, int, str, Any, str] | None = None,
        source: str = "",
        rewordings: Sequence[LaterRubric] = (),
        *,
        navigation: bool = False,
        condition: str | None = None,
    ) -> None:
        self.close_calendar()
        xml_id = self.next_id("when")
        # The rubric is the conditional's note: in Hebrew, its label (<small>בשבועות:</small>).
        # A rubric that only says where to continue (``navigation``) is the conditional itself,
        # and takes no note. A later printing's label for the same condition that says something
        # else (``rewordings``) stands beside the first printing's inside the note, each
        # conditional on its printings, as the wordings of a phrase do. ``condition`` is the
        # conditional's content where it is not ``when`` alone (a later printing's gate).
        note = "" if navigation else self._condition_note(pair, rewordings)
        self.parts.append(
            conditional_open(xml_id, note, condition or condition_xml(when))
        )
        # [id, depth, parenthesized, to close, the words that end it, the words so far,
        #  the paragraph a paragraph's label governs: the first after it, "next" until known,
        #  the phrase before said instead of the passage, if it ends alike (``_said_otherwise``),
        #  where the passage begins and the editorial note of its source, its condition]
        self.calendars.append(
            [
                xml_id,
                len(self.open_variants),
                None,
                False,
                through,
                [],
                "next" if pair.paragraph_label else None,
                otherwise,
                (len(self.parts), source),
                when,
            ]
        )

    def close_calendar(self, *, everything: bool = False) -> None:
        """Close the condition rubric's conditional opened at this level (or, with
        ``everything``, every one): one opened outside a variant conditional that is open closes
        when that one does, so that the conditionals nest."""
        depth = len(self.open_variants)
        while self.calendars and (everything or self.calendars[-1][1] >= depth):
            self.end_phrase()
            self.verse(None)
            self._end_calendar()
        if self.calendars and not everything:
            self.calendars[-1][3] = (
                True  # an outer one: to close when its level is reached
            )

    def end_phrase(self) -> None:
        if self.phrase_open:
            self.parts.append(PHRASE_END)
            self.phrase_open = False

    def verse(self, urn: str | None) -> None:
        """Open a verse's scope, or close it (``None``)."""
        if urn is not None:
            self.parts.append(f'<tei:milestone unit="verse" corresp="{attr(urn)}"/>')
            self.verse_open = True
        elif self.verse_open:
            self.parts.append(VERSE_END)
            self.verse_open = False

    def phrase(
        self,
        pair: Pair,
        number: int,
        cuts: list[tuple[int, int, str]] | None = None,
        verse_open: bool | None = None,
    ) -> None:
        # The Hebrew makes the phrase, so both languages mark it, the English even where it
        # leaves the phrase untranslated: the row is then set with an empty English cell,
        # rather than the Hebrew running on into the row before.
        hebrew = plain_text(pair.he)
        current = self.calendar
        # A paragraph's label governs one paragraph: the rest of its own, or the next -- which
        # may be printed inside a variant's conditional opened after the label.
        governing = self.calendars[-1] if self.calendars else None
        if governing is not None and governing[6] == "next":
            governing[6] = pair.he_index
        elif (
            governing is not None
            and governing[6] is not None
            and pair.he_index != governing[6]
        ):
            if governing is current:
                self.close_calendar()
                current = self.calendar
            else:
                governing[3] = True  # to close when the variant's conditional does
        if current is not None and current[2] is None:
            current[2] = hebrew.lstrip().startswith("(")
        label, _ = leading_label(pair.he)
        labelled = (
            self.table.for_label(plain_text((label,))) if label is not None else None
        )
        xml_id = None
        if labelled is not None:
            # The phrase is said when its label says (לְר"ח: רֹאשׁ הַחֹדֶשׁ הַזֶּה): the label is
            # the conditional's note.
            self.end_phrase()
            xml_id = self.next_id("when")
            if self.lang == "he":
                note = instruction((label,), "he", self.notes)
            elif (split := english_instruction(pair.en)) is not None:
                # ... and in English, the instruction the phrase opens with.
                note = instruction(split[0], "en", self.notes)
                pair = dataclasses.replace(pair, en=split[1])
            else:
                note = ""
            self.parts.append(
                conditional_open(xml_id, note, condition_xml(labelled.when))
            )
        elif pair.otherwise is not None:
            # A blessing's ending that another, after its label, replaces: said otherwise.
            self.end_phrase()
            xml_id = self.next_id("when")
            self.parts.append(conditional_open(xml_id, "", negated_xml(pair.otherwise)))
        if number in (unprinted := self.later.unprinted_footnotes_in(self.lang)):
            # (an instruction the first printing anchors here, in this language, that later
            # printings leave out)
            self.notes.pending = {
                words_: self._not_printed_at(names)
                for words_, names in unprinted[number].items()
            }
        if self.lang != "he" and (
            number in self.later.wordings
            or number in self.later.absorbed
            or number in self.later.footnotes
        ):
            xml = self._later_english(pair, number, cuts)
        else:
            xml = phrase_xml(
                pair,
                self.lang,
                self.notes,
                phrase_urn(self.urn, number, self.clashes),
                label=labelled is None,
                cuts=cuts,
            )
        if (
            self.lang != "he"
            and self.table is not None
            and not plain_text(pair.en).strip()
            and (
                supplied := self.table.translation(
                    plain_text(leading_label(pair.he)[1])
                )
            )
            is not None
        ):
            # (a phrase the English leaves untranslated, whose English the table gives)
            xml += f"{editorial_note(supplied.note)}{esc(supplied.english)}"
        if self.lang == "he":
            xml = self.inline_conditions(self._carried(xml))
        else:
            xml = self._untranslated(xml, hebrew)
        xml = self._inserted(xml)
        self.notes.pending = {}
        self.last_phrase_at = len(self.parts)
        self.last_phrase_words = words(hebrew)
        self.parts.append(xml)
        if verse_open is not None:
            # the verse state after the phrase's own cuts, before anything after it closes a verse
            self.verse_open = verse_open
        self.phrase_open = True
        if xml_id is not None:
            self.end_phrase()
            self.parts.append(f'<j:endConditional target="#{xml_id}"/>')
        if current is not None:
            current[5].extend(words(hebrew))
        if (
            current is not None
            and current[4]
            and tuple(current[5][-len(current[4]) :]) == current[4]
        ):
            self.close_calendar()
        elif current is not None and current[2] and ")" in hebrew:
            self.close_calendar()
        elif self.calendars and self.calendars[-1][2] and ")" in hebrew:
            self.calendars[-1][3] = (
                True  # its passage ended inside a variant's conditional
            )

    def _condition_note(self, pair: Pair, rewordings: Sequence[LaterRubric]) -> str:
        """A condition rubric as its conditional's note, with the later printings' labels for
        the same condition (``LaterEnglish.rewordings`` of a condition rubric): the first
        printing's under the negation of the printings that label it otherwise, each other label
        under its printings, inside the one note (the conditional note may hold conditionals:
        ``schema/JLPTEI-3.md``)."""
        others = [
            r
            for r in rewordings
            if self.lang != "he" and rubric_xml(r.pair, self.lang, None)
        ]
        if not others:
            return rubric_note(pair, self.lang, self.notes)
        nodes = pair.he if self.lang == "he" else pair.en
        names = list(dict.fromkeys(name for r in others for name in r.printings))
        anchors = "".join(self.notes.anchor(n) for n in footnotes_in(nodes))
        bodies = [
            self._conditional(
                self._not_printed_at(names),
                _trim(render(nodes, self.lang, None, in_note=True)),
            )
        ]
        for r in others:
            condition = self._printed_at(r.printings)
            bodies.append(
                self._conditional(
                    condition, _trim(render(r.pair.en, self.lang, None, in_note=True))
                )
            )
            anchors += "".join(
                self.notes.anchor(n, condition) for n in footnotes_in(r.pair.en)
            )
        body = "\n".join(b for b in bodies if b)
        return f'<tei:note type="instruction" xml:lang="{self.lang}">{body}</tei:note>{anchors}'

    def _later_id(self) -> str:
        self.later_count += 1
        return f"later_{self.later_count}"

    def _printed_at(self, names: Sequence[str]) -> str:
        """The condition that one of the printings ``names`` is the one printed."""
        features = [variant_fs([(variant_urn(self.urn, name), True)]) for name in names]
        return (
            features[0] if len(features) == 1 else f"<j:any>{''.join(features)}</j:any>"
        )

    def _not_printed_at(self, names: Sequence[str]) -> str:
        """The condition that none of the printings ``names`` is the one printed."""
        return variant_fs([(variant_urn(self.urn, name), False) for name in names])

    def _conditional(self, condition: str, body: str) -> str:
        if not body.strip():
            return ""
        xml_id = self._later_id()
        return f'<j:conditional xml:id="{xml_id}">{condition}</j:conditional>{body}<j:endConditional target="#{xml_id}"/>'

    def _later_english(
        self, pair: Pair, number: int, cuts: list[tuple[int, int, str]] | None
    ) -> str:
        """An English phrase its text's later printings word otherwise, set footnotes in, or absorb
        into an earlier phrase (``later.py``): its milestone, then the first printing's words
        conditional on none of those printings being the one printed, then each other wording
        conditional on its printings. A verse milestone set inside the words (``cuts``) is set
        once, between the wordings' pieces on either side of it; a later printing's footnote is
        anchored after the word its marker follows, its note conditional on its printings."""
        mark = f'<tei:milestone unit="phrase" corresp="{attr(phrase_urn(self.urn, number, self.clashes))}"/>'
        first = phrase_xml(pair, self.lang, self.notes, None, cuts=cuts)
        for note in self.later.footnotes.get(number, []):
            first = _anchor_after(
                first,
                note.after,
                self.notes.anchor(note.note, self._printed_at(note.printings)),
            )
        differing = self.later.differing(number)
        if not differing:
            return mark + first
        markers = [milestone for _, _, milestone in cuts or ()]
        wordings = [(self._not_printed_at(differing), _split_at(first, markers))]
        for wording in self.later.wordings.get(number, []):
            body = phrase_xml(
                dataclasses.replace(pair, en=wording.en),
                self.lang,
                self.notes,
                None,
                cuts=cuts,
            )
            wordings.append(
                (self._printed_at(wording.printings), _split_at(body, markers))
            )
        out = [mark]
        for k in range(len(markers) + 1):
            # (whitespace between the wordings' conditionals: a transclusion that declares none
            # of the printings compiles every wording, and their words must not run together)
            out.append(
                "\n".join(
                    c
                    for c in (
                        self._conditional(condition, pieces[k])
                        for condition, pieces in wordings
                    )
                    if c
                )
            )
            if k < len(markers):
                out.append(markers[k])
        return "".join(out)

    def later_rubrics(self, before: int | None) -> None:
        """The rubrics later printings print before the shared phrase ``before`` (None: after the
        last) that the first printing prints no rubric for, each inside a conditional on its
        printings; in Hebrew, not one whose Hebrew the first printing prints there. The phrase
        before is closed in both languages, as a rubric closes it, whichever language prints it.
        A verse stays open across it, as across any rubric (:meth:`rubric`)."""
        found = [
            r
            for r in self.later.rubrics.get(before, [])
            if not (self.lang == "he" and r.same_hebrew)
        ]
        notes = self.later.rubric_footnotes.get(before, []) if self.lang != "he" else []
        gates = self.later.gates.get(before, []) if before is not None else []
        if not found and not notes and not gates:
            return
        self.end_phrase()
        for rubric in found:
            xml = rubric_xml(rubric.pair, self.lang, self.notes)
            if xml:
                self.parts.append(
                    self._conditional(self._printed_at(rubric.printings), xml)
                )
        # (a footnote on a rubric the first printing prints here too: its anchor after the rubric)
        for note in notes:
            self.parts.append(
                self.notes.anchor(note.note, self._printed_at(note.printings))
            )
        for gate in gates:
            # A later printing's navigation rubric: the shared phrases after it, to the next
            # rubric, are said unless this is one of its printings and its condition is false
            # (``later.LaterGate``). The conditional takes no note, in both languages alike.
            self.open_calendar(
                gate.pair,
                gate.when,
                navigation=True,
                condition=f"<j:any>{self._not_printed_at(gate.printings)}{condition_xml(gate.when)}</j:any>",
            )

    def inline_conditions(self, xml: str) -> str:
        """A phrase's parenthesized alternatives that open with an abbreviation the table knows
        (``(בעשי"ת הַשָּׁלוֹם)``), or that the table's replacements give a condition for: each a marked
        conditional, its abbreviation (if any) the note, and the words it replaces, where it replaces
        some, conditional on the opposite."""

        def wrap(match: re.Match[str]) -> str:
            inner_xml = match.group(1)
            inner = html.unescape(re.sub(r"<[^>]*>", "", inner_xml))
            found = self.table.for_inline(inner)
            if found is None:
                # An alternative in parentheses with no abbreviation, whose condition the table gives.
                replacement = self.table.replaced(inner)
                if replacement is None or replacement.when is None:
                    return match.group(0)
                if any(entry[9] == replacement.when for entry in self.calendars):
                    # (a condition rubric for the same days governs it already: the book's
                    # parenthesis is its rubric's passage, not a second condition)
                    return match.group(0)
                xml_id = self.next_id("inline")
                return (
                    f'<j:conditional xml:id="{xml_id}" type="marked">{condition_xml(replacement.when)}'
                    f'</j:conditional>{inner_xml}<j:endConditional target="#{xml_id}"/>'
                )
            tokens = inner.split()
            label = " ".join(tokens[: len(found.label)]).rstrip(":")
            # The alternative's own markup, without the label (which may be set in small type).
            at = inner_xml.find(esc(label))
            alternative = (
                inner_xml[at + len(esc(label)) :]
                if at >= 0
                else esc(" ".join(tokens[len(found.label) :]))
            )
            alternative = re.sub(
                r"<(tei:\w+)[^>]*></\1>", "", alternative.lstrip(":")
            ).strip()
            alternative = re.sub(r"^</tei:hi>\s*", "", alternative).lstrip(": ")
            xml_id = self.next_id("inline")
            note = f'<tei:note type="instruction" xml:lang="he">{esc(label)}</tei:note>'
            return (
                f'<j:conditional xml:id="{xml_id}" type="marked">{note}{condition_xml(found.when)}</j:conditional>'
                f'{alternative}<j:endConditional target="#{xml_id}"/>'
            )

        saved = self.inline
        # (a parenthesis set wholly in small type is read as one in parentheses)
        xml_in = re.sub(
            r'<tei:hi rend="small">\(([^()<]*)\)</tei:hi>',
            lambda m: (
                m.group(0)
                if getattr(self.table.replaced(html.unescape(m.group(1))), "when", None)
                is None
                else f'(<tei:hi rend="small">{m.group(1)}</tei:hi>)'
            ),
            xml,
        )
        out = re.sub(r"\(((?:[^()<]|<[^>]*>)*)\)", wrap, xml_in)
        if out == xml_in:
            out = xml
        for replacement in self.table.replacements:
            while True:
                again = self._replace(out, replacement)
                if again == out:
                    break
                out = again
        if out != xml and not _well_formed(out):
            # Markup that straddles the parenthesis: the phrase is left as the book prints it.
            self.inline = saved
            return xml
        self.pending = self._unreplaced_at_end(out)
        return self._sources(out)

    def _inserted(self, xml: str) -> str:
        """A phrase with the editors' insertions into its text (``Conditions.insertions``): each
        after the words it follows, as printed, a conditional on its condition, after the
        editorial note of where it comes from. Not ``marked``: the book does not print it. The
        space before the inserted words is inside the conditional, so that the printing without
        them reads as the book does. An insertion no phrase takes is reported by
        :meth:`missed_insertions`."""
        for insertion in (
            self.table.insertions_for(self.urn) if self.table is not None else ()
        ):
            after = esc(insertion.after if self.lang == "he" else insertion.after_en)
            at = xml.find(after)
            if at < 0:
                continue
            # (``after`` may end with the punctuation that follows the words, to tell this printing
            # from another that goes on: the insertion is set before it)
            at += len(after) - (len(after) - len(after.rstrip(":.,;")))
            xml_id = self.next_id("inline")
            words_ = esc(insertion.hebrew if self.lang == "he" else insertion.english)
            space = "" if words_[:1] in ",.;:" else " "
            xml = (
                f'{xml[:at]}<j:conditional xml:id="{xml_id}">{condition_xml(insertion.when)}</j:conditional>'
                f'{editorial_note(insertion.note)}{space}{words_}<j:endConditional target="#{xml_id}"/>{xml[at:]}'
            )
            self.inserted.add(id(insertion))
        return xml

    def missed_insertions(self) -> list[Insertion]:
        """The editors' insertions into this text, in this table's leaf, that no phrase took: the
        words they follow (``after``, ``after_en``) are not printed as the table gives them."""
        return [
            i
            for i in (
                self.table.insertions_for(self.urn) if self.table is not None else ()
            )
            if id(i) not in self.inserted
        ]

    def _untranslated(self, xml: str, hebrew: str) -> str:
        """An English phrase, with the English the table gives (``Replacement.english``) of each
        alternative its Hebrew prints and the English does not translate -- after its words, a
        marked conditional on the alternative's condition, with the editors' note that the
        English is theirs."""
        found = tuple(words(hebrew))
        for replacement in self.table.replacements if self.table is not None else ():
            n = len(replacement.alternative)
            if (
                not replacement.english
                or replacement.when is None
                or esc(replacement.english) in xml
                or not any(
                    found[k : k + n] == replacement.alternative
                    for k in range(len(found) - n + 1)
                )
            ):
                continue
            xml_id = self.next_id("inline")
            note = (
                editorial_note(replacement.english_note)
                if replacement.english_note
                else ""
            )
            xml += (
                f' <j:conditional xml:id="{xml_id}" type="marked">{condition_xml(replacement.when)}'
                f'</j:conditional>{note}{esc(replacement.english)}<j:endConditional target="#{xml_id}"/>'
            )
        return xml

    def _sources(self, xml: str) -> str:
        """An editorial note of the source of each inline alternative whose replacement names one,
        inside its conditional, and of the words it replaces, inside theirs (the negated
        conditional nearest it)."""
        inserts: list[tuple[int, str]] = []
        negated = [
            m
            for m in re.finditer(
                r'<j:conditional xml:id="inline_\d+"><j:none>.*?</j:none></j:conditional>',
                xml,
            )
        ]
        for match in _INLINE.finditer(xml):
            alternative = tuple(
                words(html.unescape(re.sub(r"<[^>]*>", "", match.group(3))))
            )
            replacement = next(
                (r for r in self.table.replacements if r.alternative == alternative),
                None,
            )
            if replacement is None:
                continue
            if replacement.source:
                inserts.append((match.end(1), editorial_note(replacement.source)))
            if replacement.replaces_source and negated:
                nearest = min(
                    negated,
                    key=lambda m: min(
                        abs(m.start() - match.end()), abs(match.start() - m.end())
                    ),
                )
                inserts.append(
                    (nearest.end(), editorial_note(replacement.replaces_source))
                )
        for at, note in sorted(inserts, reverse=True):
            xml = xml[:at] + note + xml[at:]
        return xml

    def _unreplaced_at_end(self, xml: str) -> tuple[str, Any] | None:
        """The inline alternative the phrase ends with, when it replaces words and none beside it
        were: the next phrase may open with them."""
        matches = list(_INLINE.finditer(xml))
        last = matches[-1] if matches else None
        if last is None or re.sub(r"<[^>]*>|[\s,.:;]", "", xml[last.end() :]):
            return None
        if re.search(
            r'</j:none></j:conditional>[^<]*<j:endConditional target="#inline_\d+"/>\s*$',
            xml[: last.start()],
        ):
            return None  # the words it replaces were found before it
        replacement = self.table.replaced(
            html.unescape(re.sub(r"<[^>]*>", "", last.group(3)))
        )
        if replacement is None:
            return None
        when = _inline_when(last.group(1))
        return when, replacement

    def _carried(self, xml: str) -> str:
        """The words the last phrase's closing alternative replaces, where this phrase opens with
        them, conditional on its condition being false."""
        if self.pending is None:
            return xml
        when, replacement = self.pending
        self.pending = None
        opening = re.match(r"((?:\s|<tei:milestone[^>]*/>)*)([^<]*)", xml)
        text = opening.group(2)
        lead = len(text) - len(text.lstrip())
        taken = _leading_words(text[lead:], replacement.replaces)
        if taken is None:
            return xml
        begin = opening.start(2) + lead
        return xml[:begin] + self._negated(when, taken) + xml[begin + len(taken) :]

    def _replace(self, xml: str, replacement) -> str:
        """The words an inline alternative replaces, beside it -- after it or before it --
        conditional on its condition being false."""
        if not replacement.replaces:
            return xml  # (an alternative said in addition, or whose replaced words are not printed)
        for match in _INLINE.finditer(xml):
            if (
                xml[match.end() :].lstrip().startswith('<j:conditional xml:id="inline_')
                and "<j:none>"
                in xml[match.end() : match.end() + 400].split("</j:conditional>", 1)[0]
            ):
                continue  # its replaced words are conditional already
            alternative = html.unescape(re.sub(r"<[^>]*>", "", match.group(3)))
            if tuple(words(alternative)) != replacement.alternative:
                continue
            when = _inline_when(match.group(1))
            after = re.match(r"\s*([^<]*)", xml[match.end() :])
            taken = _leading_words(after.group(1), replacement.replaces)
            if taken is not None:
                begin = match.end() + after.start(1)
                return (
                    xml[:begin] + self._negated(when, taken) + xml[begin + len(taken) :]
                )
            before = re.search(r"([^<>]*?)(\s*)$", xml[: match.start()])
            taken = _trailing_words(before.group(1), replacement.replaces)
            if taken is not None:
                end = before.start(1) + len(before.group(1))
                return xml[: end - len(taken)] + self._negated(when, taken) + xml[end:]
        return xml

    def _negated(self, when: str, words_xml: str) -> str:
        xml_id = self.next_id("inline")
        return (
            f'<j:conditional xml:id="{xml_id}"><j:none>{when}</j:none></j:conditional>'
            f'{words_xml}<j:endConditional target="#{xml_id}"/>'
        )

    def rubric(
        self,
        pair: Pair,
        rewordings: Sequence[LaterRubric] = (),
        unprinted: Sequence[str] = (),
    ) -> None:
        """A rubric of the text's own (its first printing's). ``rewordings`` are the later
        printings' wordings of it (``later.LaterEnglish.rewordings``), ``unprinted`` the later
        printings that print no rubric where it stands (``LaterEnglish.unprinted``): it is then
        written under the negation of those printings, each wording after it under its printings.

        A rubric is not the phrase before it. The phrase is closed in both languages, whichever
        the rubric is printed in, so that the two divide alike; a verse is not: the verses and
        the book's directions are hierarchies of their own (Psalm 148:13 runs on through the
        congregation's הודו על ארץ ושמים), and a verse ends by its length or sof pasuq."""
        self.end_phrase()
        found = rubric_condition(self.table, pair)
        current = self.calendar
        if found is None and current is not None and (current[2] is None or current[4]):
            # A rubric between a condition rubric and the first words it governs ("Chazzan:",
            # an explanation) leads into the passage: the conditional stays open. So does one
            # inside a passage the table ends with its last words (``through``: Lecha Dodi's
            # "Refrain:" among the stanzas the festivals skip).
            xml = self._rubric_xml(pair, rewordings, unprinted)
            if xml:
                self.parts.append(xml)
            return
        self.close_calendar()
        self.pending = None
        if found is not None:
            otherwise = None
            at = self.last_phrase_at
            if (
                getattr(found, "instead_of_previous", False)
                and at is not None
                and all(
                    part in (PHRASE_END, VERSE_END) for part in self.parts[at + 1 :]
                )
            ):
                # (the Hebrew phrase's words: an English phrase is compared by the Hebrew it translates)
                if last := self.last_phrase_words:
                    otherwise = (
                        at,
                        len(self.parts),
                        last[-1],
                        found.when,
                        getattr(found, "otherwise_source", ""),
                    )
            self.open_calendar(
                pair,
                found.when,
                getattr(found, "through", ()),
                otherwise,
                getattr(found, "source", ""),
                rewordings,
                navigation=getattr(found, "navigation", False),
            )
            return
        xml = self._rubric_xml(pair, rewordings, unprinted)
        if xml:
            self.parts.append(xml)

    def _rubric_xml(
        self,
        pair: Pair,
        rewordings: Sequence[LaterRubric],
        unprinted: Sequence[str] = (),
    ) -> str:
        """A rubric in this language, with the later printings' wordings of it: the first
        printing's under the negation of the printings that word it otherwise in this language
        and of those that print no rubric there (``unprinted``), each wording under its
        printings, whitespace between. In Hebrew, a wording whose Hebrew is the first printing's
        is not a wording, and the rubric stays as printed."""
        xml = rubric_xml(pair, self.lang, self.notes)
        others = [
            r
            for r in rewordings
            if not (self.lang == "he" and r.same_hebrew)
            and rubric_xml(r.pair, self.lang, self.notes)
        ]
        if not others and not (unprinted and xml):
            return xml
        names = list(
            dict.fromkeys([*unprinted, *(name for r in others for name in r.printings)])
        )
        parts = [self._conditional(self._not_printed_at(names), xml)] if xml else []
        parts += [
            self._conditional(
                self._printed_at(r.printings), rubric_xml(r.pair, self.lang, self.notes)
            )
            for r in others
        ]
        return "\n".join(parts)

    def _end_calendar(self) -> None:
        entry = self.calendars.pop()
        self.parts.append(f'<j:endConditional target="#{entry[0]}"/>')
        # (the sources are noted only where the passage is the one named, ending with its words:
        # the Haftarah's closing follows the same rubric as Grace's מִגְדּוֹל)
        named = bool(entry[4]) and tuple(entry[5][-len(entry[4]) :]) == entry[4]
        at, source = entry[8]
        if named and source:
            self.parts.insert(at, editorial_note(source))
        self._said_otherwise(entry, named)

    def _said_otherwise(self, entry: list, named: bool = False) -> None:
        """The phrase before a rubric whose passage is said instead of it (Grace's מַגְדִּיל, before
        "On Shabbos and Yom Tov say: מִגְדּוֹל ... מַלְכּוֹ"; the Haftarah's מְקַדֵּשׁ יִשְׂרָאֵל וְהַזְּמַנִּים):
        conditional on the opposite, where the two end alike -- else the phrase is not the one the
        passage replaces (the Shabbos volume prints מַגְדִּיל after it, under its own rubric)."""
        otherwise = entry[7]
        if otherwise is None or not entry[5] or entry[5][-1] != otherwise[2]:
            return
        start, end, _, when, source = otherwise
        xml_id = self.next_id("when")
        self.parts.insert(end, f'<j:endConditional target="#{xml_id}"/>')
        self.parts.insert(
            start,
            conditional_open(xml_id, "", negated_xml(when))
            + (editorial_note(source) if source and named else ""),
        )

    def open_condition(self, features: list[tuple[str, bool]]) -> str:
        self.end_phrase()
        self.conditions += 1
        xml_id = f"variant_{self.conditions}"
        self.parts.append(
            f'<j:conditional xml:id="{xml_id}">{variant_fs(features)}</j:conditional>'
        )
        self.open_variants.append(xml_id)
        return xml_id

    def close_condition(self, xml_id: str) -> None:
        # A condition rubric inside the variant's passage governs it to its end, and no further.
        depth = len(self.open_variants)
        while self.calendars and self.calendars[-1][1] >= depth:
            self.end_phrase()
            self.verse(None)
            self._end_calendar()
        self.end_phrase()
        self.parts.append(f'<j:endConditional target="#{xml_id}"/>')
        if self.open_variants and self.open_variants[-1] == xml_id:
            self.open_variants.pop()
        # One outside it whose passage ended inside it closes now.
        if (
            self.calendars
            and self.calendars[-1][3]
            and self.calendars[-1][1] == len(self.open_variants)
        ):
            self.end_phrase()
            self.verse(None)
            self._end_calendar()


#: an inline alternative: its conditional (1), id (2), words (3) and end (4)
def editorial_note(text: str) -> str:
    """The editors' note (not the book's) of where words come from."""
    return f'<tei:note type="editorial" xml:lang="en">{esc(text)}</tei:note>'


def _inline_when(conditional: str) -> str:
    """The condition of an inline conditional, after its note if it has one."""
    return re.search(
        r'(?:</tei:note>|type="marked">)((?:(?!</tei:note>).)*)</j:conditional>$',
        conditional,
    ).group(1)


_INLINE = re.compile(
    r'(<j:conditional xml:id="(inline_\d+)" type="marked">.*?</j:conditional>)'
    r'(.*?)(<j:endConditional target="#\2"/>)'
)


def _split_at(xml: str, markers: Sequence[str]) -> list[str]:
    """The pieces of an XML fragment on either side of each of ``markers`` in turn (each of which
    ``_insert_cuts`` set in it once): one more piece than markers."""
    pieces: list[str] = []
    rest = xml
    for marker in markers:
        head, found, rest = rest.partition(marker)
        pieces.append(head)
        if not found:
            rest = ""
    pieces.append(rest)
    return pieces


def _anchor_after(xml: str, count: int, anchor: str) -> str:
    """``anchor`` set after the first ``count`` words of an XML fragment's text (before the
    whitespace that follows them), or at its end."""
    if count <= 0:
        return anchor + xml
    starts, _ = _word_starts(xml)
    if count - 1 >= len(starts):
        return xml + anchor
    at = starts[count - 1][1]
    while at > 0 and xml[at - 1].isspace():
        at -= 1
    return xml[:at] + anchor + xml[at:]


def _well_formed(xml: str) -> bool:
    try:
        etree.fromstring(
            f'<x xmlns:tei="http://www.tei-c.org/ns/1.0" xmlns:j="http://jewishliturgy.org/ns/jlptei/2">'
            f"{xml}</x>"
        )
    except etree.XMLSyntaxError:
        return False
    return True


def _leading_words(text: str, wanted: tuple[str, ...]) -> str | None:
    """The opening of ``text`` that is ``wanted`` (compared as the index compares words, a maqaf
    separating them), or None."""
    for match in re.finditer(r"\S+", text):
        found = tuple(words(text[: match.end()]))
        if found == wanted:
            return text[: match.end()]
        if len(found) >= len(wanted):
            return None
    return None


def _trailing_words(text: str, wanted: tuple[str, ...]) -> str | None:
    """The end of ``text`` that is ``wanted``, or None."""
    starts = [m.start() for m in re.finditer(r"\S+", text)]
    for start in reversed(starts):
        found = tuple(words(text[start:]))
        if found == wanted:
            return text[start:].rstrip()
        if len(found) >= len(wanted):
            return None
    return None


def variant_passages(
    variant: VariantPrinting, base: set[int]
) -> dict[int | None, list[tuple[Pair, int | None]]]:
    """A variant's own words, by the phrase of the first printing they follow (None: before
    the first): each run of its new phrases, with the rubrics that lead into them."""
    passages: dict[int | None, list[tuple[Pair, int | None]]] = {}
    numbers = iter(variant.numbers)
    anchor: int | None = None
    run: list[tuple[Pair, int | None]] = []
    pending: list[tuple[Pair, int | None]] = []
    for pair in variant.block.pairs:
        if not is_phrase(pair):
            pending.append((pair, None))
            continue
        number = next(numbers)
        if number in base:
            if run:
                passages.setdefault(anchor, []).extend(run)
                run = []
            pending = []  # a rubric before the shared words is the first printing's to give
            anchor = number
        else:
            run.extend(pending)
            pending = []
            run.append((pair, number))
    if run:
        passages.setdefault(anchor, []).extend(run)
    return passages


#: How many words a verse's length, counted in another document, may be off by: a sof pasuq
#: that near it ends the verse, and the verse waits for one that near.
LENGTH_SLACK = 2


def _opens_like(tokens: Sequence[str], verse_text: Sequence[str]) -> bool:
    """Whether the words ``tokens`` open with a verse's first words (``verse_text``, as the index
    holds them: consonant skeletons), up to four of them."""
    if not verse_text:
        return False
    k = min(4, len(verse_text))
    return tuple(words(" ".join(tokens))[:k]) == tuple(verse_text[:k])


def _verse_ended(
    text: str,
    verse_words: int,
    verse_length: int | None,
    following: Sequence[str] = (),
    verse_text: Sequence[str] = (),
) -> bool:
    """Whether a verse ends after ``text`` (its last words; ``following``, the words after it in
    the phrase, or the next phrase's where it ends one). Where its length is known, at its length
    -- a colon before a quotation (Isaiah 6:3's וְאָמַר:) does not end it -- or at a sof pasuq near
    it; else at a sof pasuq. Not at a sof pasuq short of its length when the words after go on with
    the verse's own (``verse_text``, as the index holds it): Psalm 146:10's הַלְלוּיָהּ, a phrase of
    its own after the sof pasuq the book sets before it."""
    at_sof_pasuq = text.endswith(VERSE_ENDINGS)
    if verse_length is None:
        return at_sof_pasuq
    if at_sof_pasuq:
        if verse_words < verse_length and following and verse_words < len(verse_text):
            if words(following[0])[:1] == [verse_text[verse_words]]:
                return False
        return verse_words >= verse_length - LENGTH_SLACK
    if verse_words < verse_length:
        return False
    # (at its length, a full stop ends it: the words after are the book's, וּכְתִיב בַּתְרֵהּ:)
    return text.endswith(".") or not any(
        word.endswith(VERSE_ENDINGS) for word in following[:LENGTH_SLACK]
    )


def _next_phrase_tokens(block: TextBlock, at: int) -> list[str]:
    """The words of the phrase straight after the pair at ``at``, if a phrase follows it."""
    if at + 1 < len(block.pairs) and is_phrase(block.pairs[at + 1]):
        return plain_text(block.pairs[at + 1].he).split()
    return []


def _ends_among_absent(
    block: TextBlock,
    at: int,
    phrase_numbers: list[int],
    position: int,
    absent: dict[int, list[str]],
    names: list[str],
    verse_words: int,
    verse_length: int | None,
    verse_text: Sequence[str] = (),
) -> bool:
    """Whether a verse open after the phrase at ``at`` (``verse_words`` words into it) ends among
    the phrases straight after it that the same variants (``names``) leave out: at its length, or
    at a sof pasuq, a rubric or the text's end where its length is not known."""
    for k, pair in enumerate(block.pairs[at + 1 :], start=at + 1):
        if not is_phrase(pair):
            if verse_length is None:
                return True  # (a rubric ends a verse of unknown length)
            continue
        position += 1
        if (
            position >= len(phrase_numbers)
            or (absent.get(phrase_numbers[position]) or []) != names
        ):
            return False
        tokens = [
            token for segment in verse_segments(pair.he) for token in segment.split()
        ]
        for index, token in enumerate(tokens):
            if index and _verse_ended(
                tokens[index - 1], verse_words, verse_length, tokens[index:], verse_text
            ):
                return True
            verse_words += len(words(token))
        if _verse_ended(
            plain_text(pair.he).rstrip(),
            verse_words,
            verse_length,
            _next_phrase_tokens(block, k),
            verse_text,
        ):
            return True
    return True  # (the text ends inside the verse, which is closed with it)


def text_body(
    urn: str,
    block: TextBlock,
    phrase_numbers: list[int],
    lang: str,
    notes: Notes,
    variants: tuple[VariantPrinting, ...] = (),
    verses: dict[tuple[int, int], str] | None = None,
    verse_lengths: dict[str, int] | None = None,
    conditions: Conditions | None = None,
    clashes: Collection[str] = frozenset(),
    opening: tuple[str, int] | None = None,
    verse_texts: dict[str, Sequence[str]] | None = None,
    later: LaterEnglish | None = None,
    *,
    pending_verses: Sequence[str] = (),
) -> str:
    """A text's division: its heading, then its phrases and the rubrics among them.
    ``pending_verses`` (a text named by its run of verses) are verses no place a verse opens
    holds, in order: each is marked where the verse before it ends and its words open -- inside a
    phrase, or at a phrase's start.

    With ``variants``, the one text of every printing: the first printing's words, a phrase a
    variant leaves out conditional on that variant being false, and each variant's own words,
    after the phrase they follow, conditional on it being true.

    ``verses`` (``match.scripture_verses``) gives the verse of scripture each place that opens
    one opens -- (phrase position, ``verse_segments`` segment), or (phrase position, segment, word
    in the segment) for one that opens at a word inside it: its ``bible:`` URN is set there,
    in both languages, and its scope closed where it ends -- at a sof pasuq, or by its length in
    words where ``verse_lengths`` knows it (``verse_texts``, its words as the index holds them,
    carry it past a sof pasuq the book sets inside it) -- across any rubric in between (one of
    unknown length, no further than a rubric), and at the latest where the text ends. A verse
    that opens or ends inside a phrase is marked inside it: in Hebrew at the sof pasuq, in
    English at the punctuation nearest the same place. A verse that opens in a phrase variants
    leave out, where a variant's own words stand instead, opens before those words, so that every
    printing's scope holds the whole verse.

    With ``opening`` -- a text's URN and a number of phrases -- the text opens with that text,
    transcluded in place of its first phrases and the rubrics among them (the full Kaddish, with
    the half Kaddish it opens with).

    With ``later`` (``later.later_english``), what the text's later printings print in English
    that the first printing does not, conditional on the printing: a phrase's other wordings in
    its scope, a footnote's anchor at its word (its note's ``j:condition`` in the standoff), and a
    rubric before the shared phrase it comes before.

    Raises :class:`ConditionsError` for an insertion (``conditions.insertions``) into this text
    that no phrase takes: its ``after`` words are not printed so."""
    verses = verses or {}
    verse_lengths = verse_lengths or {}
    verse_texts = verse_texts or {}
    verse_words = 0
    verse_length: int | None = None
    verse_text: Sequence[str] = ()
    #: the variants whose conditionals a verse was opened inside, when it was
    verse_inside: list[str] | None = None
    #: a verse opened before a variant's own words, which stand for the phrase that opens it
    preopened: str | None = None
    head = head_xml(block.head, lang, notes) if block.head is not None else ""
    writer = _TextWriter(urn, lang, notes, conditions, clashes, later)
    if head and lang != "he" and later is not None and later.head_footnotes:
        # (a later printing's footnotes on the heading: anchored at its end)
        anchors = "".join(
            notes.anchor(n.note, writer._printed_at(n.printings))
            for n in later.head_footnotes
        )
        head = head.replace("</tei:head>", anchors + "</tei:head>")
    base = set(phrase_numbers)
    passages = [(v, variant_passages(v, base)) for v in variants]
    absent = {
        n: [v.name for v in variants if n not in set(v.numbers)] for n in phrase_numbers
    }
    # A document carries a URN once: a text a variant names among its own words is marked
    # unless the text's own words, or another variant's, already mark it (two printings of the
    # Shema lining שְׁמַע יִשְׂרָאֵל otherwise, each naming Deuteronomy 6:4).
    skip = opening[1] if opening else 0
    marked = {verse for place, verse in verses.items() if place[0] >= skip}
    pending = list(pending_verses)

    #: how many of a variant's pairs at an anchor are written already, before a verse opened
    #: after them (``preopen``): (variant name, anchor) -> count
    written: dict[tuple[str, int | None], int] = {}

    def write_passage(
        variant: VariantPrinting, passage: list[tuple[Pair, int | None]]
    ) -> None:
        xml_id = writer.open_condition([(variant_urn(urn, variant.name), True)])
        part_open = False
        for pair, number in passage:
            if number is None:
                writer.rubric(pair)
                continue
            if number in variant.parts and variant.parts[number] not in marked:
                # A text the collection names, inside this text: its URN on a
                # milestone (the next part's ends it), its scope closed with the passage.
                marked.add(variant.parts[number])
                writer.end_phrase()
                writer.parts.append(
                    f'<tei:milestone unit="prayer" corresp="{attr(variant.parts[number])}"/>'
                )
                part_open = True
            elif number in variant.parts and part_open:
                # A part already marked ends the one before it, unmarked here.
                writer.end_phrase()
                writer.parts.append('<tei:milestone unit="prayer"/>')
                part_open = False
            writer.phrase(pair, number)
        if part_open:
            writer.end_phrase()
            writer.parts.append('<tei:milestone unit="prayer"/>')
        writer.close_condition(xml_id)

    def insert(anchor: int | None) -> None:
        for variant, by_anchor in passages:
            if anchor in by_anchor:
                passage = by_anchor[anchor][written.pop((variant.name, anchor), 0) :]
                if passage:
                    write_passage(variant, passage)

    def stands_for(
        variant: VariantPrinting,
        passage: list[tuple[Pair, int | None]],
        next_position: int,
        length: int | None,
    ) -> bool:
        """Whether the variant's own words in ``passage`` are the words of the phrases it leaves
        out from ``next_position`` on, lined otherwise (Uva Letziyyon's כְּבוֹד מַלְכוּתְךָ יֹאמֵרוּ as
        one phrase; the Shabbat Shema's שְׁמַע יִשְׂרָאֵל יְהֹוָה אֱלֹהֵינוּ), and no more than the
        verse's ``length`` -- not words of its own (the bedtime Shema's own וַיֹּאמֶר, which runs on
        past the words it leaves out), nor a whole psalm lined as one phrase (Birkat Halevanah's
        Psalm 150), whose verses the scope of the first could not tell apart."""
        own = [
            w
            for pair, number in passage
            if number is not None
            for w in words(plain_text(pair.he))
        ]
        left_out: list[str] = []
        base_pairs = iter(p for p in block.pairs if is_phrase(p))
        for k, base_pair in enumerate(base_pairs):
            if k < next_position:
                continue
            if variant.name not in (absent.get(phrase_numbers[k]) or []):
                break
            left_out.extend(words(plain_text(base_pair.he)))
        return (
            bool(own)
            and (length is None or len(own) <= length)
            and left_out[: len(own)] == own
        )

    def heads_before(
        variant: VariantPrinting,
        passage: list[tuple[Pair, int | None]],
        next_position: int,
        stands_in: bool,
        length: int | None,
    ) -> int | None:
        """How many of the variant's pairs at an anchor come before the verse the next phrase
        opens: for a variant that leaves that phrase out (``stands_in``), the fewest after which
        its remaining words stand for the phrases it leaves out (none, where they do from its
        first word; the bedtime Shema's אֵל מֶלֶךְ נֶאֱמָן before its שְׁמַע יִשְׂרָאֵל), or ``None`` where
        they never do; for one that prints it, all of them."""
        if not stands_in or all(number is None for _, number in passage):
            return len(passage)
        for k in range(len(passage)):
            if passage[k][1] is not None and stands_for(
                variant, passage[k:], next_position, length
            ):
                return k
        return None

    def preopen(anchor: int | None, next_position: int) -> str | None:
        """Open the verse the next phrase opens before the variants' own words set after
        ``anchor``, where those words stand for the phrases the variants leave out, lined
        otherwise, so that their printing's scope holds the verse too (the weekday Ashrei's Psalm
        145:11, Uva Letziyyon's printing lining כְּבוֹד מַלְכוּתְךָ יֹאמֵרוּ as one phrase). Only where
        every printing's words from the verse on are the verse's: a variant's words before it that
        are not (the bedtime Shema's אֵל מֶלֶךְ נֶאֱמָן before Deuteronomy 6:4) are written first, in
        a conditional of their own, and the verse opens after them; where a variant's words
        stand in for the verse's phrases with words of its own among them, no verse opens here."""
        nonlocal verse_words, verse_length, verse_text
        if (
            next_position < skip
            or next_position >= len(phrase_numbers)
            or writer.verse_open
        ):
            return None
        verse = verses.get((next_position, 0))
        if verse is None:
            return None
        names = absent.get(phrase_numbers[next_position]) or []
        heads: list[tuple[VariantPrinting, list[tuple[Pair, int | None]], int]] = []
        stood_in = False
        for variant, by_anchor in passages:
            if anchor not in by_anchor:
                continue
            stands_in = variant.name in names
            k = heads_before(
                variant,
                by_anchor[anchor],
                next_position,
                stands_in,
                verse_lengths.get(verse),
            )
            if k is None:
                return None
            stood_in = stood_in or (stands_in and k < len(by_anchor[anchor]))
            heads.append((variant, by_anchor[anchor], k))
        if not stood_in:
            return None
        for variant, passage, k in heads:
            if k:
                write_passage(variant, passage[:k])
                written[(variant.name, anchor)] = k
        writer.end_phrase()
        writer.verse(verse)
        verse_words, verse_length, verse_text = (
            0,
            verse_lengths.get(verse),
            verse_texts.get(verse, ()),
        )
        return verse

    preopened = preopen(None, 0)
    insert(None)
    numbers = iter(phrase_numbers)
    position = -1
    # (the shared phrase each of the text's own rubrics comes before, as ``later.py`` keys them)
    anchors: dict[int, int | None] = {}
    following: int | None = None
    for at in range(len(block.pairs) - 1, -1, -1):
        if is_phrase(block.pairs[at]):
            following = phrase_numbers[sum(is_phrase(p) for p in block.pairs[:at])]
        else:
            anchors[at] = following
    for at, pair in enumerate(block.pairs):
        if not is_phrase(pair):
            if position + 1 >= skip:
                if writer.verse_open and verse_length is None:
                    # (a verse of unknown length, which no sof pasuq ended: the rubric ends it)
                    writer.end_phrase()
                    writer.verse(None)
                writer.rubric(
                    pair,
                    writer.later.rewordings_of(anchors[at], pair),
                    writer.later.unprinted_at(anchors[at], pair),
                )
            continue
        number = next(numbers)
        position += 1
        if position < skip:
            insert(
                number
            )  # (the transcluded text's own words: only after its last, a variant's)
            continue
        writer.later_rubrics(number)
        verse_here = verses.get((position, 0))
        if (
            verse_here is None
            and pending
            and not writer.verse_open
            and _opens_like(
                plain_text(pair.he).split(), verse_texts.get(pending[0], ())
            )
        ):
            verse_here = pending.pop(0)
        # (opened already, before the variants' words that stand for this phrase)
        already = verse_here is not None and verse_here == preopened
        preopened = None
        if verse_here is not None and not already:
            verse_words, verse_length, verse_text = (
                0,
                verse_lengths.get(verse_here),
                verse_texts.get(verse_here, ()),
            )
        # A verse that opens or ends inside the phrase: its milestone is set before the word. A
        # verse ends at its length (in the index's words), or, where that is not known, at a sof
        # pasuq; one opens at a sof pasuq or full stop (``verse_segments``).
        segments = verse_segments(pair.he)
        tokens = [token for segment in segments for token in segment.split()]
        opens: dict[int, str] = {}
        boundary = 0
        for segment, text in enumerate(segments):
            if segment and (position, segment) in verses:
                opens[boundary] = verses[(position, segment)]
            # (a verse that opens at a word inside the segment: ``match.word_places``)
            for k in range(1, len(text.split())):
                if (position, segment, k) in verses:
                    opens[boundary + k] = verses[(position, segment, k)]
            boundary += len(text.split())
        cuts: list[tuple[int, int, str]] = []
        # (the writer's state changes only once the phrase is written: writing it may first close
        # a condition, and with it a verse open before the phrase; and it changes before anything
        # after the phrase closes a condition, and with it a verse open after the phrase)
        verse_open = writer.verse_open or verse_here is not None
        for index, token in enumerate(tokens):
            if index and index in opens:
                cuts.append(
                    (
                        index,
                        len(tokens),
                        f'<tei:milestone unit="verse" corresp="{attr(opens[index])}"/>',
                    )
                )
                verse_open = True
                verse_words, verse_length = 0, verse_lengths.get(opens[index])
                verse_text = verse_texts.get(opens[index], ())
            elif (
                index
                and verse_open
                and _verse_ended(
                    tokens[index - 1],
                    verse_words,
                    verse_length,
                    tokens[index:],
                    verse_text,
                )
            ):
                if pending and _opens_like(
                    tokens[index:], verse_texts.get(pending[0], ())
                ):
                    # (the run's next verse, which no place holds, opens where this one ends)
                    following = pending.pop(0)
                    cuts.append(
                        (
                            index,
                            len(tokens),
                            f'<tei:milestone unit="verse" corresp="{attr(following)}"/>',
                        )
                    )
                    verse_words, verse_length = 0, verse_lengths.get(following)
                    verse_text = verse_texts.get(following, ())
                else:
                    cuts.append((index, len(tokens), VERSE_END))
                    verse_open = False
            verse_words += len(words(token))
        ended = _verse_ended(
            plain_text(pair.he).rstrip(),
            verse_words,
            verse_length,
            _next_phrase_tokens(block, at),
            verse_text,
        )
        # A phrase that variants leave out is conditional. A verse it opens and ends -- in it, or in
        # the phrases straight after it that the same variants leave out -- opens inside the
        # conditional, so it is not opened where they print their own words instead; one that
        # runs on into phrases they print opens before it, so that they still carry it.
        names = absent.get(number) or []
        absent_here = [(variant_urn(urn, name), False) for name in names]
        inside = (
            bool(absent_here)
            and verse_here is not None
            and not already
            and (
                bool(cuts or ended)
                or _ends_among_absent(
                    block,
                    at,
                    phrase_numbers,
                    position,
                    absent,
                    names,
                    verse_words,
                    verse_length,
                    verse_text,
                )
            )
        )
        if inside:
            verse_inside = names
        elif verse_here is not None:
            verse_inside = None
        xml_id = writer.open_condition(absent_here) if inside else None
        if verse_here is not None and not already:
            if absent_here and not inside:
                writer.end_phrase()  # (the phrase before ends before the verse, not inside it)
            writer.verse(verse_here)
        if absent_here and not inside:
            xml_id = writer.open_condition(absent_here)
        writer.phrase(pair, number, cuts, verse_open if cuts else None)
        if xml_id is not None and writer.verse_open and ended and verse_inside == names:
            # (a verse opened inside the conditionals of the phrases these variants leave out
            # closes inside them too)
            writer.end_phrase()
            writer.verse(None)
        if xml_id is not None:
            writer.close_condition(xml_id)
        # (a verse ended here is closed here, unless the next phrase, straight after, opens one,
        # whose milestone ends it: not across a heading or rubric between them, nor across a
        # variant's own words set after this phrase)
        # (nor into a phrase variants leave out, whose verse milestone they do not print)
        straight_on = (
            at + 1 < len(block.pairs)
            and is_phrase(block.pairs[at + 1])
            and not any(number in by_anchor for _, by_anchor in passages)
            and not (
                position + 1 < len(phrase_numbers)
                and absent.get(phrase_numbers[position + 1])
            )
        )
        if (
            writer.verse_open
            and ended
            and not ((position + 1, 0) in verses and straight_on)
        ):
            writer.end_phrase()
            writer.verse(None)
        if not writer.verse_open:
            verse_inside = None
        preopened = preopen(number, position + 1)
        insert(number)
    writer.close_calendar(everything=True)
    if writer.verse_open:
        writer.end_phrase()
        writer.verse(None)  # (a verse the text ends inside)
    writer.later_rubrics(None)
    if missed := writer.missed_insertions():
        raise ConditionsError(
            f"{urn}: in leaf {missed[0].leaf!r}, no phrase prints the words the insertion follows: "
            + "; ".join(repr(i.after if lang == "he" else i.after_en) for i in missed)
        )
    content = "\n".join(writer.parts)
    paragraph = f"<tei:p>{content}</tei:p>" if content else ""
    transclusion = (
        f'<j:transclude type="external" target="{attr(opening[0])}"/>'
        if opening
        else ""
    )
    return f'<tei:body><tei:div corresp="{attr(urn)}">{head}{transclusion}{paragraph}</tei:div></tei:body>'


def gate_note(note: str) -> str:
    """A gate's note (``conditions.yaml`` leaves and texts), as its conditional's instruction in
    both projects: the editors' English, as Birnbaum's Hebrew project carries its gates' notes
    ("The following chapter is omitted on festivals.", qabbalat_study), or nothing."""
    return (
        f'<tei:note type="instruction" xml:lang="en">{esc(note)}</tei:note>'
        if note
        else ""
    )


def _text_gate(text_gates: dict[str, Any], urn: str) -> Any:
    """The gate of a text, or of the text it is part of (Birnbaum's אתה חוננתנו holds the words
    the Metsudah text is, ``prayer:amidah/attah_chonantanu/text``)."""
    while urn:
        if urn in text_gates:
            return text_gates[urn]
        head, _, tail = urn.rpartition("/")
        urn = head if tail and ":" in head[len(TEXT_PREFIX) :] else ""
    return None


def borrowed_body(
    urn: str,
    titles: tuple[str, str],
    borrowed: Any,
    lang: str,
    text_gates: dict[str, Any] | None = None,
) -> str:
    """A leaf given from another project's texts (``equivalents.yaml`` borrowed): its heading
    (unless the texts carry their own, ``heading: false``), the editorial note saying whose they
    are, and a transclusion of each -- gated by its text gate (``conditions.yaml`` texts), where
    it has one: Bameh Madlikin's Mishnah chapter, omitted on a festival as Birnbaum omits it."""
    title = titles[1] if lang == "he" else titles[0]
    head = (
        f'<tei:head xml:lang="{lang}">{_text(title, lang)}</tei:head>'
        if title and borrowed.heading
        else ""
    )
    parts = []
    for n, text in enumerate(borrowed.texts, start=1):
        transclude = f'<j:transclude type="external" target="{attr(text)}"/>'
        gate = _text_gate(text_gates or {}, text)
        if gate is not None:
            note = gate_note(gate.note)
            transclude = (
                conditional_open(f"when_{n}", note, condition_xml(gate.when))
                + f'{transclude}<j:endConditional target="#when_{n}"/>'
            )
        parts.append(transclude)
    return (
        f'<tei:body><tei:div corresp="{attr(urn)}">{head}{editorial_note(borrowed.note)}{"".join(parts)}'
        "</tei:div></tei:body>"
    )


@dataclass(frozen=True)
class Inserted:
    """A part of another leaf said inside this one (``conditions.yaml`` inside): its place's
    URN, the condition, and where it goes (``InsidePart``)."""

    urn: str
    when: Any
    part: InsidePart


def leaf_body(
    urn: str,
    titles: tuple[str, str],
    items: list[Item],
    text_urns: dict[int, str],
    lang: str,
    notes: Notes,
    declarations: dict[int, list[tuple[str, bool]]] | None = None,
    conditions: Conditions | None = None,
    leading: dict[int, Pair] | None = None,
    text_gates: dict[str, Any] | None = None,
    labels: dict[int, Pair] | None = None,
    inserted: Sequence[Inserted] = (),
    *,
    heading: bool = True,
    printed: Collection[str] | None = None,
) -> str:
    """A leaf's structure division: its heading, then its rubrics, headings and texts.
    ``text_urns`` maps each text block (by ``id``) to its URN; ``declarations``, to the
    variants of its text that are and are not printed here, declared around its transclusion;
    ``labels``, for a later printing of a text, to the heading the book prints it under here,
    which its file (the first printing's) does not have: a ``tei:label`` before its transclusion,
    as a heading with no text of its own is written.

    A condition rubric (``conditions``) between texts gates the next text's transclusion --
    or, for a rubric that governs a section, everything to the next heading -- its words the
    conditional's note. ``leading`` gives, for a text printed before (whose own file is the first
    printing's), the condition rubric it opens with, which then gates its transclusion here.
    ``text_gates`` (``conditions.yaml`` texts) gates each transclusion of a text by its URN.

    ``inserted`` are the parts of another leaf said inside this one (``conditions.yaml``
    inside): each is transcluded under its condition where the book's rubric for it stands
    (``rubric``, which becomes the conditional's note) or after a text (``after``, with the
    editors' note), and the text it stands in for (``instead_of``) is conditional on the
    opposite, as Birnbaum's festival Musaf sets the Kohanim's blessing. A rubric the table holds
    as paratext (an essay) is set only under the paratext condition; a navigation rubric's
    conditional takes no note. Without ``heading``, the leaf's title is left off (a part of a
    leaf that is not the one at the leaf's own place).

    A rubric that says texts are said where it stands (``says``: the Chazzan's Aneinu after
    Geulah) is the note of a conditional that holds their transclusions -- those the volume
    prints (``printed``, its texts' URNs; every one, if None) -- and gates nothing else. A text
    opened by a ``moved`` rubric (the Chazzan's seal of Aneinu, printed inside Shema Koleinu) is
    said there instead: neither the rubric nor its transclusion is written where it is printed."""
    leading = leading or {}
    declarations = declarations or {}
    labels = labels or {}
    table = conditions or Conditions()
    declared = 0
    gates = 0
    gate: str | None = None
    section = False
    until = None
    until_included = False
    count = 0
    #: where in ``parts`` the last transclusion is, while nothing has followed it
    previous: int | None = None
    texts = 0
    #: the next text is said where a rubric says it, not here (a ``moved`` rubric before it)
    moved_next = False
    title = titles[1] if lang == "he" else titles[0]
    parts = (
        [f'<tei:head xml:lang="{lang}">{_text(title, lang)}</tei:head>']
        if title and heading
        else []
    )

    def close_gate() -> None:
        nonlocal gate
        if gate is not None:
            parts.append(f'<j:endConditional target="#{gate}"/>')
            gate = None

    def insert(entry: Inserted, note: str) -> None:
        nonlocal gates
        gates += 1
        parts.append(
            conditional_open(f"when_{gates}", note, condition_xml(entry.when))
            + f'<j:transclude type="external" target="{attr(entry.urn)}"/><j:endConditional target="#when_{gates}"/>'
        )

    for item in items:
        if isinstance(item, Rubric):
            for pair in item.pairs:
                found = rubric_condition(table, pair)
                if found is None:
                    ends = (
                        gate is not None
                        and until is not None
                        and bool(until.search(" ".join(plain_text(pair.en).split())))
                    )
                    if ends and not until_included:
                        close_gate()  # the rubric the section's condition runs to
                    at_rubric = next(
                        (
                            e
                            for e in inserted
                            if e.part.rubric is not None
                            and e.part.rubric.search(
                                " ".join(plain_text(pair.en).split())
                            )
                        ),
                        None,
                    )
                    if at_rubric is not None:
                        # The book's rubric for the part said here is its conditional's note.
                        insert(at_rubric, rubric_note(pair, lang, notes))
                        continue
                    xml = rubric_xml(pair, lang, notes)
                    if xml and table.is_paratext(plain_text(pair.en)):
                        gates += 1
                        xml = (
                            f'<j:conditional xml:id="when_{gates}">{condition_xml(table.paratext_when)}</j:conditional>'
                            f'{xml}<j:endConditional target="#when_{gates}"/>'
                        )
                    if xml:
                        parts.append(xml)
                    if ends and until_included:
                        close_gate()  # ... and ends with
                    continue
                close_gate()
                if getattr(found, "says", ()):
                    here = urn not in getattr(found, "not_at", ())
                    said = [
                        u
                        for u in found.says
                        if here and (printed is None or u in printed)
                    ]
                    if here and not said:
                        raise ConditionsError(
                            f"{urn}: the rubric {plain_text(pair.en)!r} says texts the volume "
                            f"does not print: {', '.join(found.says)}"
                        )
                    if len(said) == len(found.says):
                        note, said_xml = rubric_note(pair, lang, notes), ""
                    else:
                        # (a condition note is dropped once true: the words saying what is not
                        # transcluded are an instruction, under the condition)
                        note, said_xml = "", rubric_xml(pair, lang, notes)
                    previous = None
                    if not said and not said_xml:
                        continue  # (a reprint in a language that prints no rubric: nothing to write)
                    gates += 1
                    parts.append(
                        conditional_open(
                            f"when_{gates}", note, condition_xml(found.when)
                        )
                        + said_xml
                        + "".join(
                            f'<j:transclude type="external" target="{attr(u)}"/>'
                            for u in said
                        )
                        + f'<j:endConditional target="#when_{gates}"/>'
                    )
                    continue
                if getattr(found, "moved", False):
                    moved_next = (
                        True  # (said where a rubric says it; the rubric is navigation)
                    )
                    continue
                if (
                    found.instead_of_previous
                    and previous is not None
                    and all(
                        p.startswith("<j:endConditional") for p in parts[previous + 1 :]
                    )
                ):
                    # (inside a gate of its own that has closed: the conditionals nest)
                    gates += 1
                    parts[previous] = (
                        f'<j:conditional xml:id="when_{gates}">{negated_xml(found.when)}</j:conditional>'
                        f'{parts[previous]}<j:endConditional target="#when_{gates}"/>'
                    )
                gates += 1
                gate, section, until, texts = (
                    f"when_{gates}",
                    found.section,
                    found.until,
                    0,
                )
                until_included = found.until_included
                count = getattr(found, "count", 0)
                if getattr(found, "instruction", False):
                    xml = rubric_xml(pair, lang, notes)
                    if xml:
                        parts.append(xml)
                    note = ""
                elif getattr(found, "navigation", False):
                    note = ""
                else:
                    note = rubric_note(pair, lang, notes)
                parts.append(conditional_open(gate, note, condition_xml(found.when)))
        elif isinstance(item, Heading):
            if gate is not None and section and until is None and texts:
                close_gate()
            label = head_xml(item.pair, lang, notes, element="label")
            if label:
                parts.append(label)
        elif isinstance(item, TextBlock):
            if (
                gate is not None
                and section
                and until is None
                and texts
                and item.head is not None
            ):
                close_gate()  # a text under a heading of its own begins the next section
            transclude = (
                f'<j:transclude type="external" target="{attr(text_urns[id(item)])}"/>'
            )
            if declarations.get(id(item)):
                declared += 1
                xml_id = f"variants_{declared}"
                transclude = (
                    f'<j:declare xml:id="{xml_id}">{variant_fs(declarations[id(item)])}</j:declare>'
                    f'{transclude}<j:endDeclare target="#{xml_id}"/>'
                )
            lead = leading.get(id(item))
            found = rubric_condition(table, lead) if lead is not None else None
            # The rubric a section's condition runs to may open the next text's block, or be its
            # heading.
            opening = item.pairs[
                : next((k for k, p in enumerate(item.pairs) if is_phrase(p)), 0)
            ]
            ends = (
                gate is not None
                and until is not None
                and any(
                    until.search(" ".join(plain_text(pair.en).split()))
                    for pair in ([item.head] if item.head is not None else [])
                    + list(opening)
                )
            )
            if ends and not until_included:
                close_gate()
            if lead is not None:
                # The rubrics before the condition the text opens with are the place's: they
                # close the text before ("(Deliver us...; Mourner's Kaddish.)" after one day's
                # psalm, before the next day's rubric).
                for pair in item.pairs:
                    if pair is lead or is_phrase(pair):
                        break
                    if rubric_condition(table, pair):
                        continue  # an earlier condition, overridden by the one the text opens with
                    xml = rubric_xml(pair, lang, notes)
                    if xml:
                        parts.append(xml)
            if ends and until_included:
                close_gate()
            if moved_next or getattr(found, "moved", False):
                moved_next = False
                if text_urns[id(item)] not in table.said_texts():
                    raise ConditionsError(
                        f"{urn}: a moved rubric opens {text_urns[id(item)]}, which no rubric "
                        "says, and it would be dropped"
                    )
                continue  # said where a rubric says it (``says``), not where the book prints it
            if id(item) in labels:
                label = head_xml(labels[id(item)], lang, notes, element="label")
                if label:
                    parts.append(label)
            if found is not None and found.section:
                # A condition over a section (one day's introduction and psalm) gates every text
                # to its end, as the same rubric between texts does.
                close_gate()
                gates += 1
                gate, section, until, texts = (
                    f"when_{gates}",
                    found.section,
                    found.until,
                    0,
                )
                until_included = found.until_included
                note = (
                    ""
                    if getattr(found, "navigation", False)
                    else rubric_note(lead, lang, notes)
                )
                parts.append(conditional_open(gate, note, condition_xml(found.when)))
            elif found is not None:
                # (inside a section's gate that is open, the conditionals nest: the condition the
                # text opens with is never dropped)
                gates += 1
                note = (
                    ""
                    if getattr(found, "navigation", False)
                    else rubric_note(lead, lang, notes)
                )
                transclude = (
                    conditional_open(f"when_{gates}", note, condition_xml(found.when))
                    + f'{transclude}<j:endConditional target="#when_{gates}"/>'
                )
            elif lead is not None:
                raise ConditionsError(
                    f"{urn}: the condition rubric {plain_text(lead.en)!r} that "
                    f"{text_urns[id(item)]} opens with is not in the table, and would be dropped"
                )
            text_gate = _text_gate(text_gates or {}, text_urns[id(item)])
            if text_gate is not None:
                gates += 1
                note = gate_note(text_gate.note)
                transclude = (
                    conditional_open(
                        f"when_{gates}", note, condition_xml(text_gate.when)
                    )
                    + f'{transclude}<j:endConditional target="#when_{gates}"/>'
                )
            instead = next(
                (e for e in inserted if e.part.instead_of == text_urns[id(item)]), None
            )
            if instead is not None:
                # (said when the inserted part is not: Birnbaum's festival_musaf_ordinary_retzeh)
                gates += 1
                transclude = (
                    conditional_open(
                        f"when_{gates}",
                        gate_note(instead.part.otherwise_note),
                        negated_xml(instead.when),
                    )
                    + f'{transclude}<j:endConditional target="#when_{gates}"/>'
                )
            parts.append(transclude)
            previous = len(parts) - 1
            texts += 1
            for entry in inserted:
                if entry.part.after == text_urns[id(item)]:
                    insert(entry, gate_note(entry.part.note))
            if gate is not None and not section and texts >= max(count, 1):
                close_gate()  # (the next text, or as many as the rubric says)
    close_gate()
    return f'<tei:body><tei:div corresp="{attr(urn)}">{"".join(parts)}</tei:div></tei:body>'


def node_body(
    urn: str,
    titles: tuple[str, str],
    children: list[str],
    lang: str,
    gates: dict[str, LeafGate] | None = None,
) -> str:
    """An inner node's division: its heading and a transclusion of each child -- conditional,
    for a child ``gates`` names (``conditions.yaml`` leaves)."""
    title = titles[1] if lang == "he" else titles[0]
    head = (
        f'<tei:head xml:lang="{lang}">{_text(title, lang)}</tei:head>' if title else ""
    )
    transclusions = _transclusions(children, lang, gates)
    return f'<tei:body><tei:div corresp="{attr(urn)}">{head}{transclusions}</tei:div></tei:body>'


def _transclusions(
    children: list[str], lang: str, gates: dict[str, LeafGate] | None
) -> str:
    gates = gates or {}
    parts = []
    for n, child in enumerate(children, start=1):
        transclude = f'<j:transclude type="external" target="{attr(child)}"/>'
        gate = gates.get(child)
        if gate is not None:
            note = gate_note(gate.note)
            transclude = (
                f'<j:conditional xml:id="leaf_{n}">{note}{condition_xml(gate.when)}</j:conditional>'
                f'{transclude}<j:endConditional target="#leaf_{n}"/>'
            )
        parts.append(transclude)
    return "".join(parts)


def index_body(
    work: Work, children: list[str], lang: str, gates: dict[str, LeafGate] | None = None
) -> str:
    title = work.title_he if lang == "he" else work.title_en
    head = f'<tei:head xml:lang="{lang}">{_text(title, lang)}</tei:head>'
    transclusions = _transclusions(children, lang, gates)
    return (
        f'<tei:body><tei:div corresp="{SIDDUR_PREFIX}siddur">{head}{transclusions}</tei:div>'
        "</tei:body>"
    )


# --------------------------------------------------------------------------------------------
# Headers
# --------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class SourceInfo:
    """What the header says about the copy imported (from the download's manifest)."""

    last_export: str
    version_url: dict[str, str]
    md5: dict[str, str]
    #: the md5 of each language's supplement (``Work.supplements``)
    supplement_md5: dict[str, str] = field(default_factory=dict)


def _publication(work: Work) -> str:
    name = LICENCE_NAMES.get(work.licence, work.licence)
    return (
        "<tei:publicationStmt>"
        '<tei:distributor><tei:ref target="https://opensiddur.org">Open Siddur Project</tei:ref></tei:distributor>'
        '<tei:availability status="free">'
        f'<tei:licence target="{attr(work.licence)}">{esc(name)}</tei:licence>'
        "<tei:p>Published by Sefaria under CC-BY, which Sefaria defines as Creative Commons "
        "Attribution 3.0.</tei:p>"
        "</tei:availability>"
        "</tei:publicationStmt>"
    )


def _titles(work: Work, lang: str) -> str:
    if lang == "he":
        return (
            f'<tei:title type="main" xml:lang="he">{esc(work.title_he)}</tei:title>'
            f'<tei:title type="alt" xml:lang="en">{esc(work.title_en)}</tei:title>'
        )
    return (
        f'<tei:title type="main" xml:lang="en">{esc(work.title_en)}</tei:title>'
        '<tei:title type="sub" xml:lang="en">English translation</tei:title>'
        f'<tei:title type="alt" xml:lang="he">{esc(work.title_he)}</tei:title>'
    )


def source_bibl(work: Work, lang: str, info: SourceInfo) -> str:
    version_title = work.versions[lang]
    # The translation is the book's own, as Birnbaum's is his: its translator is the bibl's
    # author, not a contributor to the encoding (a tei:respStmt, which needs a contributor URN).
    translator = f"<tei:author>{esc(work.translator)}</tei:author>"
    place = f"<tei:pubPlace>{esc(work.place)}</tei:pubPlace>" if work.place else ""
    accessed = info.last_export[:10]
    other = "en" if lang == "he" else "he"
    linear = work.layout == "linear"
    translation = work.translation_note or (
        f"The English is {work.translator}’s translation, printed in the book’s linear layout "
        "opposite the Hebrew."
        if linear
        else f"The English is {work.translator}’s translation."
    )
    unit = (
        "one phrase of the linear layout to a phrase milestone"
        if linear
        else "one paragraph to a phrase milestone"
    )
    supplement = ""
    if lang in work.supplements:
        supplement = (
            f'<tei:idno type="sefaria">{esc(work.supplements[lang])}</tei:idno>'
            f"<tei:note>Texts the version “{esc(version_title)}” leaves empty are from the "
            f"version “{esc(work.supplements[lang])}” (md5 {esc(info.supplement_md5.get(lang, ''))}), "
            "with no translation.</tei:note>"
        )
    return (
        f'<tei:bibl xml:id="{PROJECT_SOURCE_BIBL_ID}">'
        f'<tei:title xml:lang="en">{esc(work.title_en)}</tei:title>'
        f'<tei:title xml:lang="he">{esc(work.title_he)}</tei:title>'
        f"{translator}"
        f"<tei:publisher>{esc(work.publisher)}</tei:publisher>{place}"
        f'<tei:date when="{attr(work.date)}">{esc(work.date)}</tei:date>'
        f'<tei:distributor><tei:ref target="{SEFARIA_URL}">Sefaria</tei:ref></tei:distributor>'
        f'<tei:date type="accessed" when="{attr(accessed)}">{esc(accessed)}</tei:date>'
        f'<tei:idno type="url">{esc(info.version_url[lang])}</tei:idno>'
        f'<tei:idno type="sefaria">{esc(version_title)}</tei:idno>{supplement}'
        f"<tei:note>Rite: {esc(work.rite)}</tei:note>"
        f'<tei:note xml:lang="en">{esc(translation)}</tei:note>'
        f"<tei:note>Digitized by Sefaria as the {'Hebrew' if lang == 'he' else 'English'} version "
        f"“{esc(version_title)}” of {esc(work.title)}; its "
        f"{'English translation' if lang == 'he' else 'Hebrew text'} is the project "
        f"{esc(work.projects[other])}.</tei:note>"
        '<tei:note type="encoding">Converted from the Sefaria export of '
        f"{esc(info.last_export)} (md5 {esc(info.md5[lang])}), {unit}. "
        "See specs/SEFARIA_IMPORT.md in opensiddur-processor.</tei:note>"
        "</tei:bibl>"
    )


def index_header(work: Work, lang: str, info: SourceInfo) -> str:
    return (
        "<tei:teiHeader><tei:fileDesc>"
        f"<tei:titleStmt>{_titles(work, lang)}</tei:titleStmt>"
        f"{_publication(work)}"
        f"<tei:sourceDesc>{source_bibl(work, lang, info)}</tei:sourceDesc>"
        "</tei:fileDesc></tei:teiHeader>"
    )


def document_header(work: Work, lang: str, title: str) -> str:
    project = work.projects[lang]
    return (
        "<tei:teiHeader><tei:fileDesc>"
        f'<tei:titleStmt><tei:title type="main" xml:lang="{lang}">{_text(title, lang)}</tei:title></tei:titleStmt>'
        f"{_publication(work)}"
        f'<tei:sourceDesc><tei:bibl><tei:ptr target="/{project}/index#{PROJECT_SOURCE_BIBL_ID}"/>'
        "</tei:bibl></tei:sourceDesc>"
        "</tei:fileDesc></tei:teiHeader>"
    )


def document(header: str, body: str, lang: str, notes: Notes | None = None) -> str:
    return tei_document(
        header, body, lang=lang, standoff_xml=standoff(notes, lang) if notes else ""
    )
