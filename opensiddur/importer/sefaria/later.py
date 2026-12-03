"""What a later printing of a text prints in English that its first printing does not.

A text printed more than once is written once, from its first printing; a later printing -- a
repeat, or a variant with Hebrew words of its own -- transcludes that file. The book's English at
the later printing may still differ: a phrase worded otherwise, a footnote the first printing has
no note for, an instruction printed only there ("If you forgot to say this see page 000"). None of
that is Hebrew, so none of it is a variant of the text as ``match.py`` decides them; it is kept in
the first printing's English file all the same, each piece conditional on the printing that has it
(``tei_builder.text_body``):

- a phrase worded otherwise: the first printing's words under the negation of every printing that
  words it otherwise, each other wording under the printings that share it (``wordings``);
- a footnote in a phrase whose words are the same: anchored at the same word, its standoff note
  beginning with a ``j:condition`` on its printings (``footnotes``);
- a rubric before a shared phrase, or after the last, where the first printing prints none: in
  place, inside a ``j:conditional`` on its printings (``rubrics``). Where the first printing
  prints a rubric at the same place, worded otherwise, the later printing's is a wording of
  that rubric (``rewordings``): the first printing's goes under the negation of the printings
  that reword it, each other wording under its printings, as a phrase's wordings do. Two
  rubrics are the same when their words compare alike (``rubric_key``: case, punctuation,
  pointing and the book's own spelling variants, Chazan and Chazzan, set aside), and the
  Hebrew of a later rubric that is the first printing's Hebrew is never written again. A
  condition rubric (``conditions.yaml``) is not kept: it would govern the first printing's
  phrases, which are not conditional there; the coverage check tells the ones the first
  printing's own condition gates from the ones it does not;
- a footnote on the text's heading, or on a rubric the first printing prints too: anchored
  after the heading, or where the rubric stands (``head_footnotes``, ``rubric_footnotes``);
- a repeat that lines the text otherwise (a paragraph where the first printing went phrase by
  phrase, or phrase by phrase where it went in paragraphs) and words it otherwise: its English
  for the run of phrases it lines otherwise stands in the scope of the run's first phrase, and
  the run's other phrases' English is conditional on it being false (``absorbed``).

Each printing is named as a variant is (``match.variant_name``: its ``siddur:`` place), its
feature ``tei_builder.variant_urn``; the place that prints it declares it true, every other place
that transcludes the text declares it false, so each compiles as its own printing.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from typing import Any

from opensiddur.importer.sefaria.align import Pair
from opensiddur.importer.sefaria.blocks import TextBlock, is_phrase
from opensiddur.importer.sefaria.conditions import Conditions
from opensiddur.importer.sefaria.markup import (
    Footnote,
    HebrewKind,
    Node,
    Styled,
    Text,
    plain_text,
)
from opensiddur.importer.sefaria.phrases import skeleton


def english_words(nodes: Iterable[Node]) -> tuple[str, ...]:
    """A segment's English as compared, footnotes apart: runs of letters and digits, lower-cased,
    Hebrew words inside it as the matcher's skeletons (as ``coverage.tokens`` compares)."""
    from opensiddur.importer.sefaria.coverage import tokens

    return tuple(tokens(plain_text(nodes)))


#: Spellings the book varies between from one printing to the next, folded to one.
_SPELLINGS = {"chazzan": "chazan", "chazzon": "chazan", "chazon": "chazan"}


def rubric_key(nodes: Iterable[Node]) -> tuple[str, ...]:
    """A rubric's words as compared between printings: :func:`english_words` (case, punctuation
    and pointing set aside), the spellings the book varies between folded (``_SPELLINGS``). Two
    rubrics with the same key are one rubric, not two wordings."""
    return tuple(_SPELLINGS.get(word, word) for word in english_words(nodes))


@dataclass(frozen=True)
class Printing:
    """A later printing of a text: a repeat or a variant (``match.py``), named as its variant
    feature is. ``numbers`` are a variant's phrase numbers (its record's); None for a repeat."""

    name: str
    block: TextBlock
    numbers: Sequence[int] | None = None
    #: the conditions table scoped to the printing's leaf (``Conditions.in_leaf``); None: the
    #: first printing's
    conditions: Conditions | None = None


@dataclass(frozen=True)
class Wording:
    """English a later printing words otherwise for one phrase of the first printing (or, lined
    otherwise, a run of phrases, ``numbers``): the printings that word it so, and the words."""

    printings: tuple[str, ...]
    en: tuple[Node, ...]
    numbers: tuple[int, ...]


@dataclass(frozen=True)
class LaterFootnote:
    """A footnote a later printing sets in a phrase worded as the first printing's: after how many
    of the phrase's English words its marker stands, the note, and the printings that set it."""

    after: int
    note: Footnote
    printings: tuple[str, ...]


@dataclass(frozen=True)
class LaterRubric:
    """A rubric a later printing prints before a shared phrase, and the printings that print it.
    ``rewords`` is the first printing's rubric at the same place that it is a wording of, if
    any (``LaterEnglish.rewordings``); ``same_hebrew``, whether the first printing prints a
    rubric with its Hebrew there, so that the Hebrew document does not print it again."""

    pair: Pair
    printings: tuple[str, ...]
    rewords: Pair | None = None
    same_hebrew: bool = False


@dataclass(frozen=True)
class LaterGate:
    """A navigation rubric a later printing prints before a shared phrase ("Continue: 'The sprout
    of David'", after Nachem's seal at Minchah on Tisha b'Av, before Boneh Yerushalayim's own):
    the shared phrases after it, to the next rubric, are conditional at that printing on its
    condition -- said unless this is one of its printings and the condition is false."""

    pair: Pair
    printings: tuple[str, ...]
    when: Any


@dataclass
class LaterEnglish:
    """Everything the later printings of one text print in English that its first printing does
    not, by the first printing's phrase numbers."""

    #: the printings with any such content, in book order
    printings: list[str] = field(default_factory=list)
    #: first phrase number -> the other wordings of that phrase (the first printing's is not one)
    wordings: dict[int, list[Wording]] = field(default_factory=dict)
    #: phrase number -> the printings whose English for it stands in an earlier phrase's scope
    absorbed: dict[int, list[str]] = field(default_factory=dict)
    #: phrase number -> the footnotes later printings set in it
    footnotes: dict[int, list[LaterFootnote]] = field(default_factory=dict)
    #: the shared phrase number a rubric comes before (None: after the last) -> the rubrics the
    #: first printing prints no rubric for there
    rubrics: dict[int | None, list[LaterRubric]] = field(default_factory=dict)
    #: the shared phrase number a rubric comes before -> the key (``rubric_key``) of a rubric
    #: the first printing prints there -> the later printings' wordings of it
    rewordings: dict[int | None, dict[tuple[str, ...], list[LaterRubric]]] = field(
        default_factory=dict
    )
    #: the shared phrase number a rubric the first printing prints comes before -> its key -> the
    #: later printings that print the shared phrase before it and that one, with no rubric between
    unprinted: dict[int, dict[tuple[str, ...], list[str]]] = field(default_factory=dict)
    #: the footnotes later printings set on the text's heading (``after`` unused)
    head_footnotes: list[LaterFootnote] = field(default_factory=list)
    #: the shared phrase number a rubric the first printing prints too comes before -> the
    #: footnotes later printings set on it, which the first printing does not
    rubric_footnotes: dict[int | None, list[LaterFootnote]] = field(
        default_factory=dict
    )
    #: phrase number -> the words of an instruction footnote the first printing anchors there
    #: (a reference asterisk's note) -> the later printings that print the phrase without it
    unprinted_footnotes: dict[int, dict[tuple[str, ...], list[str]]] = field(
        default_factory=dict
    )
    #: the same for the Hebrew: a note the book ties to a word in both languages is anchored in
    #: both, and a printing that prints the note as a rubric instead leaves it out in both
    unprinted_hebrew_footnotes: dict[int, dict[tuple[str, ...], list[str]]] = field(
        default_factory=dict
    )
    #: the shared phrase number a later printing's navigation rubric comes before -> those gates
    gates: dict[int, list[LaterGate]] = field(default_factory=dict)

    def __bool__(self) -> bool:
        return bool(
            self.wordings
            or self.absorbed
            or self.footnotes
            or self.rubrics
            or self.head_footnotes
            or self.rubric_footnotes
            or self.rewordings
            or self.unprinted
            or self.unprinted_footnotes
            or self.unprinted_hebrew_footnotes
            or self.gates
        )

    def unprinted_footnotes_in(
        self, lang: str
    ) -> dict[int, dict[tuple[str, ...], list[str]]]:
        return (
            self.unprinted_hebrew_footnotes
            if lang == "he"
            else self.unprinted_footnotes
        )

    def rewordings_of(self, before: int | None, pair: Pair) -> list[LaterRubric]:
        """The later printings' wordings of ``pair``, a rubric the first printing prints before
        the shared phrase ``before``."""
        return self.rewordings.get(before, {}).get(rubric_key(pair.en), [])

    def unprinted_at(self, before: int | None, pair: Pair) -> list[str]:
        """The later printings that print no rubric where the first printing prints ``pair``,
        before the shared phrase ``before`` (``unprinted``)."""
        if before is None:
            return []
        return self.unprinted.get(before, {}).get(rubric_key(pair.en), [])

    def differing(self, number: int) -> list[str]:
        """The printings that word phrase ``number`` otherwise, or absorb it into an earlier one."""
        found = [p for w in self.wordings.get(number, []) for p in w.printings]
        found += self.absorbed.get(number, [])
        return list(dict.fromkeys(found))


def _flatten(nodes: Iterable[Node]) -> Iterator[Node]:
    """The nodes in order, styling opened: text, breaks, corrections and footnotes."""
    for node in nodes:
        if isinstance(node, Styled):
            yield from _flatten(node.children)
        else:
            yield node


def _footnotes(nodes: Iterable[Node]) -> list[tuple[int, Footnote]]:
    """Each footnote in the nodes, with how many words stand before its marker -- words as
    ``tei_builder._anchor_after`` counts them when it sets the anchor, whitespace apart
    (``Adonoy's`` is one), not as the matcher compares them."""
    found: list[tuple[int, Footnote]] = []
    before: list[Node] = []
    for node in _flatten(nodes):
        if isinstance(node, Footnote):
            found.append((len(plain_text(before).split()), node))
        else:
            before.append(node)
    return found


def _note_words(note: Footnote) -> tuple[str, ...]:
    return english_words(note.children)


def pair_phrases(
    printing: Printing, first: TextBlock, first_numbers: Sequence[int]
) -> list[tuple[int, ...]] | None:
    """For each phrase of the printing's block, the first printing's phrase numbers it stands for:
    one, for a phrase both print; none, for a variant's own phrase; for a repeat that lines the
    words otherwise (``match.regrouped_length``), every phrase of the first printing its words
    overlap -- several, where it lines a run as one; one shared with its neighbours, where it
    divides a phrase. A phrase whose words run on past the first printing's (a paragraph that
    holds the half Kaddish and the words after it) stands for the phrases it holds. None when a
    repeat's words are not the first printing's from its start."""
    phrases = printing.block.phrases
    if printing.numbers is not None:
        base = set(first_numbers)
        return [(n,) if n in base else () for n in printing.numbers]
    own = [skeleton(plain_text(p.he)).split() for p in phrases]
    theirs = [skeleton(plain_text(p.he)).split() for p in first.phrases]
    if [" ".join(w) for w in theirs[: len(own)]] == [" ".join(w) for w in own]:
        return [(n,) for n in first_numbers[: len(own)]]
    flat_own = [w for p in own for w in p]
    flat_theirs = [w for p in theirs for w in p]
    shorter = min(len(flat_own), len(flat_theirs))
    if not flat_own or flat_theirs[:shorter] != flat_own[:shorter]:
        return None
    ranges: list[tuple[int, int, int]] = []
    at = 0
    for number, phrase in zip(first_numbers, theirs):
        ranges.append((at, at + len(phrase), number))
        at += len(phrase)
    out: list[tuple[int, ...]] = []
    at = 0
    for phrase in own:
        end = at + len(phrase)
        out.append(tuple(number for c, d, number in ranges if c < end and at < d))
        at = end
    return out


def _groups(
    pairs: Sequence[Pair], pairing: Sequence[tuple[int, ...]]
) -> list[tuple[list[Pair], tuple[int, ...]]]:
    """The block's shared phrases, grouped with their neighbours where they stand for the same
    phrases of the first printing (a repeat lined otherwise): each group's pairs, and the first
    printing's numbers they stand for, in order."""
    groups: list[tuple[list[Pair], list[int]]] = []
    for pair, numbers in zip(pairs, pairing):
        if not numbers:
            continue
        if groups and set(groups[-1][1]) & set(numbers):
            groups[-1][0].append(pair)
            groups[-1][1].extend(n for n in numbers if n not in groups[-1][1])
        else:
            groups.append(([pair], list(numbers)))
    return [(pairs_, tuple(numbers)) for pairs_, numbers in groups]


def _joined(pairs: Sequence[Pair], lang: str = "en") -> tuple[Node, ...]:
    """The English (or, with ``lang`` "he", the Hebrew) of several pairs as one, a space between."""
    out: list[Node] = []
    for pair in pairs:
        nodes = pair.he if lang == "he" else pair.en
        if out and nodes:
            out.append(Text(" "))
        out.extend(nodes)
    return tuple(out)


def _rubrics_before(
    block: TextBlock, pairing: list[tuple[int, ...]]
) -> dict[int | None, list[Pair]]:
    """The block's rubrics, by the shared phrase they come before (None: after the last). A rubric
    before a variant's own phrase leads into its passage, which ``tei_builder`` writes with it."""
    out: dict[int | None, list[Pair]] = {}
    pending: list[Pair] = []
    numbers = iter(pairing)
    for pair in block.pairs:
        if not is_phrase(pair):
            pending.append(pair)
            continue
        shared = next(numbers)
        if shared:
            out.setdefault(shared[0], []).extend(pending)
        pending = []
    if pending:
        out.setdefault(None, []).extend(pending)
    return out


def _omitted_before(
    pairing: Sequence[tuple[int, ...]], first_numbers: Sequence[int]
) -> dict[int | None, list[int]]:
    """For each shared phrase a printing's rubric may come before (as ``_rubrics_before`` keys
    them; None: after the last), the first printing's phrase numbers just before it that the
    printing does not print -- a variant's omitted phrases, in order. A rubric the printing
    prints before the shared phrase stands where the first printing prints a rubric before any of
    them, since those rubrics are written outside the omitted phrases' conditionals."""
    out: dict[int | None, list[int]] = {}
    last: int | None = None
    for numbers in pairing:
        if not numbers:
            continue
        out[numbers[0]] = [
            n for n in first_numbers if (last is None or n > last) and n < numbers[0]
        ]
        last = max(numbers) if last is None else max(last, *numbers)
    out[None] = [n for n in first_numbers if last is None or n > last]
    return out


def _adjacent_to_previous(
    block: TextBlock, pairing: Sequence[tuple[int, ...]], first_numbers: Sequence[int]
) -> list[int]:
    """The shared phrase numbers before which the printing visibly prints no rubric: the pair
    just before the phrase in the printing's block is the first printing's phrase just before
    it, each standing for that one phrase alone (a repeat lined otherwise, or a variant's own
    words between, are not this). A rubric the first printing prints before such a phrase is
    not printed at this printing."""
    before: dict[int, int] = {
        n: first_numbers[k - 1] for k, n in enumerate(first_numbers) if k
    }
    out: list[int] = []
    numbers = iter(pairing)
    previous: tuple[int, ...] | None = None
    for pair in block.pairs:
        if not is_phrase(pair):
            previous = None
            continue
        shared = next(numbers)
        if (
            len(shared) == 1
            and previous is not None
            and len(previous) == 1
            and before.get(shared[0]) == previous[0]
        ):
            out.append(shared[0])
        previous = shared
    return out


def _omitted_at(
    pairing: Sequence[tuple[int, ...]], first_numbers: Sequence[int], printing: Printing
) -> list[int]:
    """The first printing's phrase numbers a variant leaves out -- between two phrases it shares
    (with or without words of its own between) or after the last. Each is conditional on the
    variant being false, so a rubric the first printing prints before it, written outside that
    conditional, would stand at the variant with no phrase after it. A repeat leaves none out:
    it transcludes the first printing's file whole."""
    if printing.numbers is None:
        return []
    printed = {n for numbers in pairing for n in numbers}
    return [n for n in first_numbers if n not in printed]


def _add(groups: dict, key, printing: str) -> None:
    groups.setdefault(key, []).append(printing)


def _overlap(a: tuple[str, ...], b: tuple[str, ...]) -> float:
    """How alike two rubrics' words are: the share of their words they have in common."""
    return len(set(a) & set(b)) / len(set(a) | set(b)) if a or b else 0.0


def later_english(
    first: TextBlock,
    first_numbers: Sequence[int],
    printings: Iterable[Printing],
    conditions: Conditions | None = None,
) -> LaterEnglish:
    """What ``printings`` (the text's later printings, in book order) print in English that
    ``first`` (its first printing, its phrases numbered ``first_numbers``) does not. A footnote the
    first printing has (the same words, in the same phrase) is not added again; a rubric it prints
    before the same phrase is not either, and one it prints there worded otherwise is a wording of
    it (``rewordings``); a condition rubric is never."""
    table = conditions or Conditions()
    from opensiddur.importer.sefaria.tei_builder import rubric_condition

    by_number = dict(zip(first_numbers, first.phrases))
    first_rubric_pairs = _rubrics_before(first, [(n,) for n in first_numbers])
    first_head_notes = (
        {_note_words(n) for _, n in _footnotes(first.head.en)}
        if first.head is not None
        else set()
    )
    wordings: dict[tuple[tuple[int, ...], tuple[str, ...]], list[str]] = {}
    wording_nodes: dict[tuple[tuple[int, ...], tuple[str, ...]], tuple[Node, ...]] = {}
    footnotes: dict[tuple[int, int, tuple[str, ...]], list[str]] = {}
    footnote_nodes: dict[tuple[int, int, tuple[str, ...]], Footnote] = {}
    rubrics: dict[tuple[int | None, tuple[str, ...]], list[str]] = {}
    rubric_pairs: dict[tuple[int | None, tuple[str, ...]], Pair] = {}
    #: (anchor, the first printing's rubric's key, the wording's key) -> its printings
    rewordings: dict[
        tuple[int | None, tuple[str, ...], tuple[str, ...]], list[str]
    ] = {}
    rewording_pairs: dict[
        tuple[int | None, tuple[str, ...], tuple[str, ...]], tuple[Pair, Pair]
    ] = {}
    #: (anchor, a later rubric's key) -> whether the first printing prints its Hebrew there
    hebrew_printed: dict[tuple[int | None, tuple[str, ...]], bool] = {}
    head_notes: dict[tuple[str, ...], list[str]] = {}
    head_note_nodes: dict[tuple[str, ...], Footnote] = {}
    rubric_notes: dict[tuple[int | None, tuple[str, ...]], list[str]] = {}
    #: (anchor, the first printing's rubric's key) -> the printings that print no rubric there
    unprinted: dict[tuple[int, tuple[str, ...]], list[str]] = {}
    rubric_note_nodes: dict[tuple[int | None, tuple[str, ...]], Footnote] = {}
    order: list[str] = []
    #: (phrase number, an instruction footnote's words) -> the printings that print the phrase
    #: without it
    unprinted_notes: dict[tuple[int, tuple[str, ...]], list[str]] = {}
    unprinted_hebrew_notes: dict[tuple[int, tuple[str, ...]], list[str]] = {}
    #: (the shared phrase a navigation rubric comes before, its key) -> its printings
    gates: dict[tuple[int, tuple[str, ...]], list[str]] = {}
    gate_pairs: dict[tuple[int, tuple[str, ...]], tuple[Pair, Any]] = {}
    for printing in printings:
        pairing = pair_phrases(printing, first, first_numbers)
        if pairing is None:
            continue
        own_table = printing.conditions or table
        groups = _groups(printing.block.phrases, pairing)
        for k, (pairs, numbers) in enumerate(groups):
            en = _joined(pairs)
            mine = english_words(en)
            theirs = tuple(w for n in numbers for w in english_words(by_number[n].en))
            # (an instruction the first printing anchors at a word -- a reference asterisk's
            # note -- that this printing does not print there: not set at this printing)
            printed_notes = {_note_words(n) for _, n in _footnotes(en)}
            for number in numbers:
                for _, note in _footnotes(by_number[number].en):
                    if (
                        note.kind == "instruction"
                        and (words_ := _note_words(note)) not in printed_notes
                    ):
                        _add(unprinted_notes, (number, words_), printing.name)
            # ... and the Hebrew's, where the book prints the note in Hebrew too (the Ashkenaz
            # siddur's אם שכח לומר טל ומטר, a rubric at Maariv, where the word has no asterisk)
            printed_hebrew_notes = {
                _note_words(n) for _, n in _footnotes(_joined(pairs, "he"))
            }
            for number in numbers:
                for _, note in _footnotes(by_number[number].he):
                    if (
                        note.kind == "instruction"
                        and (words_ := _note_words(note)) not in printed_hebrew_notes
                    ):
                        _add(unprinted_hebrew_notes, (number, words_), printing.name)
            if (
                k == len(groups) - 1
                and len(mine) > len(theirs)
                and mine[: len(theirs)] == theirs
            ):
                # (the last group's words run on past the first printing's, in one phrase: the
                # first printing's English, then words that are not its; a footnote in its words
                # is kept, the rest is another text's)
                mine = theirs
            if mine != theirs and mine:
                key = (numbers, mine)
                _add(wordings, key, printing.name)
                wording_nodes.setdefault(key, en)
                continue
            if mine != theirs:
                continue
            # The same words, in one phrase or lined otherwise (a paragraph for a run of the
            # first printing's phrases): a footnote stands in the phrase its word is in.
            had = {
                _note_words(n)
                for number in numbers
                for _, n in _footnotes(by_number[number].en)
            }
            bounds = []
            count = 0
            for number in numbers:
                count += len(plain_text(by_number[number].en).split())
                bounds.append((number, count))
            for after, note in _footnotes(en):
                text = _note_words(note)
                if text and text not in had:
                    number, start = numbers[-1], bounds[-2][1] if len(bounds) > 1 else 0
                    for k, (n, end) in enumerate(bounds):
                        if after <= end:
                            number, start = n, bounds[k - 1][1] if k else 0
                            break
                    key = (number, after - start, text)
                    _add(footnotes, key, printing.name)
                    footnote_nodes.setdefault(key, note)
        omitted = _omitted_before(pairing, first_numbers)
        #: the first printing's rubrics this printing prints, as they are or worded otherwise:
        #: (anchor, the rubric's key)
        claimed: set[tuple[int | None, tuple[str, ...]]] = set()
        for before, pairs in _rubrics_before(printing.block, pairing).items():
            # The first printing's rubrics here -- before this shared phrase, or before any of
            # the first printing's phrases just before it that this printing omits, which are
            # written outside those phrases' conditionals -- each with the anchor it stands at.
            # Those that are not condition rubrics are each a wording one of this printing's
            # rubrics may stand for, once. A rubric this printing also prints as it is is not a
            # wording of another.
            anchors: list[int | None] = [*omitted.get(before, []), before]
            here = [
                (anchor, p)
                for anchor in anchors
                for p in first_rubric_pairs.get(anchor, [])
            ]
            own = {rubric_key(p.en) for p in pairs}
            unclaimed = [
                (anchor, p)
                for anchor, p in here
                if rubric_key(p.en)
                and rubric_key(p.en) not in own
                and rubric_condition(table, p) is None
            ]
            for pair in pairs:
                text = rubric_key(pair.en)
                if not text:
                    continue
                condition = rubric_condition(own_table, pair)
                if condition is not None:
                    # A condition rubric: the first printing's for the same condition at this
                    # place gates the phrase. One matched by the same entry says what it says,
                    # worded otherwise, and is not kept; one matched by another entry says
                    # something else, and is this printing's label of that conditional.
                    if pair.he_kind is not HebrewKind.EMPTY:
                        continue
                    gated = [
                        (anchor, p, c)
                        for anchor, p in here
                        if (c := rubric_condition(table, p)) is not None
                        and c.when == condition.when
                    ]
                    if (
                        not gated
                        and getattr(condition, "navigation", False)
                        and before is not None
                    ):
                        # A navigation rubric of this printing's own before shared phrases the
                        # first printing says unconditionally: at this printing, they are said
                        # only when its condition holds (the ordinary seal of Boneh Yerushalayim
                        # after Nachem's, "Continue: 'The sprout of David'").
                        _add(gates, (before, text), printing.name)
                        gate_pairs.setdefault((before, text), (pair, condition.when))
                        continue
                    if gated and not any(condition.same_entry(c) for _, _, c in gated):
                        anchor, first_pair, _ = gated[0]
                        key = (anchor, rubric_key(first_pair.en), text)
                        _add(rewordings, key, printing.name)
                        rewording_pairs.setdefault(key, (first_pair, pair))
                        hebrew_printed[(anchor, text)] = False
                    continue
                hebrew = rubric_key(pair.he)
                same = next(
                    ((anchor, p) for anchor, p in here if rubric_key(p.en) == text),
                    None,
                )
                if same is not None:
                    # (the first printing's rubric, with a footnote of this printing's)
                    anchor, same_pair = same
                    claimed.add((anchor, text))
                    had = {_note_words(n) for _, n in _footnotes(same_pair.en)}
                    for _, note in _footnotes(pair.en):
                        words_ = _note_words(note)
                        if words_ and words_ not in had:
                            _add(rubric_notes, (anchor, words_), printing.name)
                            rubric_note_nodes.setdefault((anchor, words_), note)
                    continue
                anchor, first_pair = max(
                    unclaimed,
                    key=lambda item: _overlap(rubric_key(item[1].en), text),
                    default=(before, None),
                )
                if (
                    first_pair is not None
                    and _overlap(rubric_key(first_pair.en), text) > 0
                ):
                    # Worded otherwise: a wording of the first printing's rubric that shares
                    # most words with it, anchored where the first printing's is.
                    unclaimed.remove((anchor, first_pair))
                    claimed.add((anchor, rubric_key(first_pair.en)))
                    key = (anchor, rubric_key(first_pair.en), text)
                    _add(rewordings, key, printing.name)
                    rewording_pairs.setdefault(key, (first_pair, pair))
                else:
                    anchor = before
                    key = (before, text)
                    _add(rubrics, key, printing.name)
                    rubric_pairs.setdefault(key, pair)
                hebrew_printed[(anchor, text)] = bool(hebrew) and any(
                    rubric_key(p.he) == hebrew
                    for p in first_rubric_pairs.get(anchor, [])
                )
        # The first printing's rubrics before a phrase this printing prints right after the
        # phrase before it, with no rubric between, and those before a phrase a variant leaves
        # out (written outside the phrase's conditional, they would stand there all the same):
        # not printed at this printing, unless it prints one of them, as it is or worded
        # otherwise, before the next phrase it shares (``claimed``) -- a condition rubric
        # apart, which gates the first printing's phrases.
        absent = [
            *_adjacent_to_previous(printing.block, pairing, first_numbers),
            *_omitted_at(pairing, first_numbers, printing),
        ]
        for anchor in absent:
            for p in first_rubric_pairs.get(anchor, []):
                text = rubric_key(p.en)
                if (
                    text
                    and rubric_condition(table, p) is None
                    and (anchor, text) not in claimed
                ):
                    _add(unprinted, (anchor, text), printing.name)
        head = printing.block.head
        if (
            head is not None
            and first.head is not None
            and english_words(head.en) == english_words(first.head.en)
        ):
            for _, note in _footnotes(head.en):
                words_ = _note_words(note)
                if words_ and words_ not in first_head_notes:
                    _add(head_notes, words_, printing.name)
                    head_note_nodes.setdefault(words_, note)
        order.append(printing.name)
    found = LaterEnglish()
    for key, names in head_notes.items():
        found.head_footnotes.append(
            LaterFootnote(0, head_note_nodes[key], tuple(names))
        )
    for key, names in rubric_notes.items():
        found.rubric_footnotes.setdefault(key[0], []).append(
            LaterFootnote(0, rubric_note_nodes[key], tuple(names))
        )
    for key, names in wordings.items():
        numbers = key[0]
        found.wordings.setdefault(numbers[0], []).append(
            Wording(tuple(names), wording_nodes[key], numbers)
        )
        for n in numbers[1:]:
            found.absorbed.setdefault(n, []).extend(names)
    for key, names in footnotes.items():
        found.footnotes.setdefault(key[0], []).append(
            LaterFootnote(key[1], footnote_nodes[key], tuple(names))
        )
    for key, names in rubrics.items():
        found.rubrics.setdefault(key[0], []).append(
            LaterRubric(
                rubric_pairs[key],
                tuple(names),
                same_hebrew=hebrew_printed[(key[0], key[1])],
            )
        )
    for key, names in unprinted.items():
        found.unprinted.setdefault(key[0], {})[key[1]] = names
    for key, names in unprinted_notes.items():
        found.unprinted_footnotes.setdefault(key[0], {})[key[1]] = names
    for key, names in unprinted_hebrew_notes.items():
        found.unprinted_hebrew_footnotes.setdefault(key[0], {})[key[1]] = names
    for key, names in gates.items():
        pair, when = gate_pairs[key]
        found.gates.setdefault(key[0], []).append(LaterGate(pair, tuple(names), when))
    for key, names in rewordings.items():
        first_pair, pair = rewording_pairs[key]
        found.rewordings.setdefault(key[0], {}).setdefault(key[1], []).append(
            LaterRubric(
                pair, tuple(names), first_pair, hebrew_printed[(key[0], key[2])]
            )
        )
    involved = {p for w in found.wordings.values() for x in w for p in x.printings}
    involved |= {p for f in found.footnotes.values() for x in f for p in x.printings}
    involved |= {p for r in found.rubrics.values() for x in r for p in x.printings}
    involved |= {
        p
        for by_key in found.rewordings.values()
        for r in by_key.values()
        for x in r
        for p in x.printings
    }
    involved |= {
        p
        for by_key in found.unprinted.values()
        for names in by_key.values()
        for p in names
    }
    involved |= {p for x in found.head_footnotes for p in x.printings}
    involved |= {
        p for r in found.rubric_footnotes.values() for x in r for p in x.printings
    }
    involved |= {
        p
        for by_words in found.unprinted_footnotes.values()
        for names in by_words.values()
        for p in names
    }
    involved |= {
        p
        for by_words in found.unprinted_hebrew_footnotes.values()
        for names in by_words.values()
        for p in names
    }
    involved |= {
        p for gates_ in found.gates.values() for g in gates_ for p in g.printings
    }
    found.printings = [name for name in order if name in involved]
    return found
