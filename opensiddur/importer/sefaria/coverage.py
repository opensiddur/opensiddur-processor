"""Check that every word of a work's source is in the projects written from it.

A Sefaria leaf is converted into a place file (``siddur:``) that transcludes the file of each
text the leaf prints, and a text printed again is transcluded from its first printing. A
decision that gets a block's extent wrong -- a stale ``repeat`` record over a block that holds
more than its first printing -- would leave the rest of the block in no file at all, and nothing
downstream would notice: the place file is well formed and every transclusion resolves.

So, after a work is written, every Hebrew and English segment of each placed leaf is looked for
in the text reachable from that leaf's place file: the file's own words, and those of every file
it transcludes, followed through any project (Birnbaum's Mishnah chapter in a borrowed leaf),
with every ``tei:sic`` and ``tei:corr``, and the files' standoff notes (the footnotes). The
place declares which printing of each text it prints (``j:declare`` of the text's variant
features), and the stream is read as that printing: a conditional, or a note's ``j:condition``,
that the declarations decide false is passed over, so that the place's own wording of a phrase
stands in the stream and no other printing's (whose words would hide a missing run, or break a
run in two); a condition the declarations do not decide (the calendar's) keeps every branch.
Words are compared as the matcher compares them (consonant skeletons for Hebrew, lower-case
letters for English), each segment aligned to the place in the stream where most of its words
stand in order; the words that are not there are reported as runs. A run is reported when it is
two words or longer, or the whole segment: a word the encoding spells otherwise (a divine name,
a word divided by a maqaf) is noise, two words in a row are text.

Leaves the structure table does not place, and leaves given from another project's texts
(``equivalents.yaml`` borrowed, whose Sefaria text is set aside) are not checked. A Hebrew run is
always an error: a later printing's Hebrew is its first printing's, or its own words are written
as a variant's. So is an English run, with one exception, reported apart: the words of a
condition rubric (``conditions.yaml``) a later printing prints before a shared phrase, which is
not written (``later.py``) because the first printing's own condition rubric, for the same
condition, gates that phrase in the shared file -- the phrase is gated where it is said, in the
first printing's words. A condition rubric that is not gated so is missing, like any other
words. A later printing's other English -- a phrase worded otherwise, a footnote, a rubric -- is
kept in the first printing's file, conditional on the printing, and is checked like any other.

    uv run python -m opensiddur.importer.sefaria.coverage [--work KEY ...]

decides each work as the conversion would (writing nothing) and checks its written projects.
"""

from __future__ import annotations

import argparse
import re
import sys
import unicodedata
from bisect import bisect_right
from collections import Counter
from collections.abc import Collection, Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from lxml import etree

from opensiddur.common.constants import PROJECT_DIRECTORY
from opensiddur.importer.sefaria.blocks import Rubric, TextBlock, is_phrase
from opensiddur.importer.sefaria.markup import (
    Footnote,
    parse_segment,
    plain_text,
    walk,
)
from opensiddur.importer.sefaria.source import Leaf
from opensiddur.importer.sefaria.tei_builder import rubric_condition, siddur_urn
from opensiddur.importer.sefaria.works import LANGUAGES, Work
from opensiddur.importer.util.incipit import words

if TYPE_CHECKING:  # pragma: no cover - convert imports this module
    from opensiddur.importer.sefaria.convert import WorkPlan

TEI = "http://www.tei-c.org/ns/1.0"
J = "http://jewishliturgy.org/ns/jlptei/2"
NS = {"tei": TEI, "j": J}

#: Elements whose text runs on with the text around them: a word may be split across them
#: (``לַ<j:divineName>יהוה</j:divineName>``). Every other element bounds a word.
INLINE = frozenset(
    {
        f"{{{TEI}}}hi",
        f"{{{J}}}divineName",
        f"{{{TEI}}}foreign",
        f"{{{TEI}}}seg",
        f"{{{TEI}}}ref",
        f"{{{TEI}}}anchor",
        f"{{{TEI}}}milestone",
        f"{{{TEI}}}w",
        f"{{{TEI}}}title",
        f"{{{TEI}}}name",
        f"{{{TEI}}}date",
        f"{{{TEI}}}abbr",
        f"{{{TEI}}}expan",
        f"{{{TEI}}}emph",
        f"{{{TEI}}}pc",
    }
)
#: Elements whose content is not the text: the header, and the markers inside a ``choice``
#: are each their own words (``sic`` and ``corr`` both).
SKIPPED = frozenset({f"{{{TEI}}}teiHeader"})

#: How many words of the output may stand between two consecutive words of a segment: a
#: correction's other reading, a label's note, an insertion, an alternative set beside its words.
GAP = 12
#: How many places a segment's rarest word may be tried at.
CANDIDATES = 200
#: How far from the rest of its segment a run the files move whole may stand: a label's note
#: before a paragraph and the variant passages set between, a footnote in the standoff notes
#: after a text's words.
RESCUE_WINDOW = 400
#: A run of missing words this long is reported; a shorter one only when it is the whole segment.
MIN_RUN = 2

#: A run of Hebrew -- letters (the presentation forms too), points, a maqaf or paseq between
#: words, and inside it a quotation mark (an abbreviation's gershayim) or a zero-width joiner --
#: or a run of Latin letters and digits: a dash or a tag between a Latin word and a Hebrew one
#: separates them.
_RUN = re.compile(
    "[\u0590-\u05ff\ufb1d-\ufb4f][\u0590-\u05ff\ufb1d-\ufb4f\u200c\u200d\"']*|[a-z0-9]+"
)


def tokens(text: str) -> list[str]:
    """A text's words as compared: Hebrew words as the matcher's skeletons (``incipit.words``),
    everything else as runs of lower-case letters and digits."""
    out: list[str] = []
    # (the source has letters in presentation forms, FB2A for a shin with its dot; the files
    # have them composed)
    for run in _RUN.finditer(unicodedata.normalize("NFKC", text).lower()):
        piece = run.group()
        if piece[0] >= "\u0590":
            out.extend(words(piece))
        else:
            out.append(piece)
    return out


@dataclass(frozen=True)
class Segment:
    """One source segment's words: ``kind`` is ``text`` or ``footnote``."""

    lang: str
    index: int  # 1-based, as the decision files count
    kind: str
    words: tuple[str, ...]


def leaf_segments(leaf: Leaf) -> list[Segment]:
    """The words of each segment of the leaf, in each language, a footnote's apart from its
    segment's: the files set footnotes in a standoff division."""
    out: list[Segment] = []
    for lang in LANGUAGES:
        for n, raw in enumerate(getattr(leaf, lang), start=1):
            nodes = parse_segment(raw)
            if found := tokens(plain_text(nodes)):
                out.append(Segment(lang, n, "text", tuple(found)))
            for node in walk(nodes):
                if isinstance(node, Footnote) and (
                    found := tokens(plain_text(node.children))
                ):
                    out.append(Segment(lang, n, "footnote", tuple(found)))
    return out


@dataclass(frozen=True)
class Missing:
    """A run of a segment's words that the place's reachable text does not have."""

    work: str
    leaf: str
    lang: str
    index: int
    kind: str
    words: tuple[str, ...]
    #: the segment's words, for the report
    segment: tuple[str, ...]
    #: why the files transform the run rather than keep it (``Coverage.transformed``): a
    #: ``navigation`` rubric, or the ``wording`` of a condition rubric; empty for a missing run
    reason: str = ""

    def describe(self) -> str:
        where = f"{self.lang} {self.index}" + (
            f" ({self.kind})" if self.kind != "text" else ""
        )
        why = f" [{self.reason}]" if self.reason else ""
        return f"{self.work} / {self.leaf} / {where}: missing {' '.join(self.words)!r}{why}"


# --------------------------------------------------------------------------------------------
# The written projects
# --------------------------------------------------------------------------------------------


class Projects:
    """The project files, read once each, and every ``@corresp`` they set, for following
    transclusions. The project directory is scanned for a URN only when a file of the work's own
    projects does not hold it."""

    def __init__(self, project_directory: Path):
        self.project_directory = Path(project_directory)
        self._trees: dict[Path, etree._ElementTree | None] = {}
        #: each project's URNs: project directory -> URN -> (file, element)
        self._where: dict[Path, dict[str, tuple[Path, etree._Element]]] = {}
        self._everything_scanned = False

    def tree(self, path: Path) -> etree._ElementTree | None:
        if path not in self._trees:
            try:
                self._trees[path] = etree.parse(str(path))
            except (OSError, etree.XMLSyntaxError):
                self._trees[path] = None
        return self._trees[path]

    def scan(self, project: Path) -> None:
        """Index every ``@corresp`` in the project's files: the first division to set one wins,
        and a milestone only where no division sets it."""
        if project in self._where:
            return
        where = self._where[project] = {}
        for path in sorted(project.glob("*.xml")):
            tree = self.tree(path)
            if tree is None:
                continue
            for element in tree.getroot().iter(
                f"{{{TEI}}}div", f"{{{TEI}}}milestone", f"{{{TEI}}}ab", f"{{{TEI}}}seg"
            ):
                urn = element.get("corresp")
                # A division named by the URN is the text; a milestone with it marks the text
                # inside another's words (a variant's own passage), and is taken only failing one.
                if urn and (
                    urn not in where
                    or (
                        where[urn][1].tag == f"{{{TEI}}}milestone"
                        and element.tag != f"{{{TEI}}}milestone"
                    )
                ):
                    where[urn] = (path, element)

    def find(
        self, urn: str, preferred: Iterable[Path] = ()
    ) -> tuple[Path, etree._Element] | None:
        """Where ``urn`` is set: in one of ``preferred`` projects first, then anywhere."""
        urn = urn.split("@", 1)[0]
        for project in preferred:
            self.scan(project)
            if urn in self._where[project]:
                return self._where[project][urn]
        if not self._everything_scanned:
            self._everything_scanned = True
            for index in sorted(self.project_directory.glob("*/index.xml")):
                self.scan(index.parent)
        for project in sorted(self._where):
            if urn in self._where[project]:
                return self._where[project][urn]
        return None


def _scope(element: etree._Element) -> list[etree._Element | str]:
    """What a ``@corresp`` names: a division's content, or, for a milestone, everything from it
    to the next milestone of its unit (or the end of its parent)."""
    if element.tag != f"{{{TEI}}}milestone":
        return [element]
    unit = element.get("unit")
    out: list[etree._Element | str] = [element.tail or ""]
    for sibling in element.itersiblings():
        if sibling.tag == f"{{{TEI}}}milestone" and sibling.get("unit") == unit:
            break
        out.append(sibling)
        out.append(sibling.tail or "")
    return out


XML_ID = "{http://www.w3.org/XML/1998/namespace}id"
VARIANT = "opensiddur:variant"


class Reader:
    """The words reachable from a place, in order, transclusions followed, read as the printing
    the place declares: a ``j:declare`` of variant features (``tei_builder.variant_urn``) around
    a transclusion holds while it is followed, and a conditional whose condition those features
    decide false -- or a standoff note whose ``j:condition`` they do -- is passed over. A
    condition on anything else, or on a feature no declaration gives, is not decided, and its
    words are read."""

    def __init__(self, projects: Projects, preferred: Collection[Path]):
        self.projects = projects
        self.preferred = list(preferred)
        self.unresolved: list[str] = []
        #: the variant features declared around what is being read, innermost last
        self.declared: list[dict[str, bool]] = []
        #: the ``j:endConditional`` target that ends the conditional being passed over, if one is
        self.skipping: str | None = None

    def stream(self, urn: str) -> list[str]:
        pieces: list[str] = []
        self._element(urn, pieces, ())
        return tokens(
            "".join(pieces)
        )  # (a word split across inline elements is one word)

    def _element(self, urn: str, pieces: list[str], stack: tuple[str, ...]) -> None:
        if urn in stack:
            return  # a cycle
        found = self.projects.find(urn, self.preferred)
        if found is None:
            self.unresolved.append(urn)
            return
        path, element = found
        skipping, declared = self.skipping, len(self.declared)
        for item in _scope(element):
            if isinstance(item, str):
                if self.skipping is None:
                    pieces.append(item)
            else:
                self._walk(item, pieces, stack + (urn,))
        # The file's standoff notes (footnotes, commentary) belong to its text.
        if element.tag != f"{{{TEI}}}milestone":
            tree = self.projects.tree(path)
            assert tree is not None
            for standoff in tree.getroot().iter(f"{{{TEI}}}standOff"):
                if (
                    standoff not in element.iterancestors()
                    and element not in standoff.iterancestors()
                ):
                    self._walk(standoff, pieces, stack + (urn,))
        # (a scope a file opens and does not close ends with the file)
        self.skipping = skipping
        del self.declared[declared:]

    def declared_value(self, name: str) -> bool | None:
        for scope in reversed(self.declared):
            if name in scope:
                return scope[name]
        return None

    def decide(self, element: etree._Element) -> bool | None:
        """A condition's value under the declarations, or None where they do not decide it: a
        feature structure (its features all as declared), or ``j:all``, ``j:any``, ``j:none`` or
        ``j:one`` over its children; a ``j:conditional`` or ``j:condition`` is all of its
        conditions (its note aside)."""
        tag = element.tag
        if tag == f"{{{TEI}}}fs":
            if element.get("type") != VARIANT:
                return None
            values: list[bool] = []
            for feature in element.findall(f"{{{TEI}}}f"):
                binary = feature.find(f"{{{TEI}}}binary")
                declared = self.declared_value(feature.get("name", ""))
                if binary is None or declared is None:
                    return None
                values.append(declared == (binary.get("value") == "true"))
            return all(values)
        if tag not in (
            f"{{{J}}}conditional",
            f"{{{J}}}condition",
            f"{{{J}}}all",
            f"{{{J}}}any",
            f"{{{J}}}none",
            f"{{{J}}}one",
        ):
            return None
        values = [
            self.decide(child)
            for child in element
            if not isinstance(child, etree._Comment) and child.tag != f"{{{TEI}}}note"
        ]
        if not values:
            return None
        if tag == f"{{{J}}}any" or tag == f"{{{J}}}none":
            found = True if True in values else None if None in values else False
            return found if tag == f"{{{J}}}any" or found is None else not found
        if tag == f"{{{J}}}one":
            return None if None in values else values.count(True) == 1
        return False if False in values else None if None in values else True

    def _walk(
        self, element: etree._Element, pieces: list[str], stack: tuple[str, ...]
    ) -> None:
        if element.tag in SKIPPED or isinstance(element, etree._Comment):
            return
        if self.skipping is not None:
            if (
                element.tag == f"{{{J}}}endConditional"
                and element.get("target") == self.skipping
            ):
                self.skipping = None
            else:
                for child in element:  # (the end may stand deeper)
                    self._walk(child, pieces, stack)
            return
        if element.tag == f"{{{J}}}declare":
            self.declared.append(
                {
                    feature.get("name", ""): feature.find(f"{{{TEI}}}binary").get(
                        "value"
                    )
                    == "true"
                    for fs in element.findall(f"{{{TEI}}}fs")
                    if fs.get("type") == VARIANT
                    for feature in fs.findall(f"{{{TEI}}}f")
                    if feature.find(f"{{{TEI}}}binary") is not None
                }
            )
            return
        if element.tag == f"{{{J}}}endDeclare":
            if self.declared:
                self.declared.pop()
            return
        if (
            element.tag == f"{{{J}}}conditional"
            and element.get(XML_ID)
            and self.decide(element) is False
        ):
            self.skipping = "#" + element.get(XML_ID)
            return
        if (
            element.tag == f"{{{TEI}}}note"
            and len(element)
            and element[0].tag == f"{{{J}}}condition"
            and self.decide(element[0]) is False
        ):
            return
        if element.tag == f"{{{J}}}transclude":
            target = element.get("target")
            if target:
                pieces.append(" ")
                self._element(target, pieces, stack)
                pieces.append(" ")
            return
        inline = element.tag in INLINE
        if not inline:
            pieces.append(" ")
        if element.text:
            pieces.append(element.text)
        for child in element:
            self._walk(child, pieces, stack)
            if child.tail and self.skipping is None:
                pieces.append(child.tail)
        if not inline:
            pieces.append(" ")


# --------------------------------------------------------------------------------------------
# Matching
# --------------------------------------------------------------------------------------------


@dataclass
class Stream:
    """A place's words, indexed by word."""

    words: list[str]
    positions: dict[str, list[int]] = field(init=False)

    def __post_init__(self) -> None:
        self.positions = {}
        for k, word in enumerate(self.words):
            self.positions.setdefault(word, []).append(k)

    def _next(self, word: str, after: int, within: int) -> int | None:
        found = self.positions.get(word)
        if not found:
            return None
        k = bisect_right(found, after)
        if k < len(found) and found[k] <= after + within:
            return found[k]
        return None

    def _previous(self, word: str, before: int, within: int) -> int | None:
        found = self.positions.get(word)
        if not found:
            return None
        k = bisect_right(found, before - 1) - 1
        if k >= 0 and found[k] >= before - within:
            return found[k]
        return None

    def align(self, segment: tuple[str, ...]) -> list[bool]:
        """Which of the segment's words stand in the stream, in the segment's order, at the
        place where most of them do: anchored on the segment's rarest word, the words after it
        found forwards and the words before it backwards, each within ``GAP`` of the last found
        (a word further for every word not found between)."""
        counts = [(len(self.positions.get(w, ())), k) for k, w in enumerate(segment)]
        anchors = sorted((n, k) for n, k in counts if n)
        if not anchors:
            return [False] * len(segment)
        _, a = anchors[0]
        best: list[bool] = [False] * len(segment)
        span = (0, len(self.words))
        for start in self.positions[segment[a]][:CANDIDATES]:
            matched = [False] * len(segment)
            matched[a] = True
            cursor, missed = start, 0
            low = high = start
            for k in range(a + 1, len(segment)):
                at = self._next(segment[k], cursor, GAP + missed)
                if at is None:
                    missed += 1
                else:
                    matched[k], cursor, missed, high = True, at, 0, at
            cursor, missed = start, 0
            for k in range(a - 1, -1, -1):
                at = self._previous(segment[k], cursor, GAP + missed)
                if at is None:
                    missed += 1
                else:
                    matched[k], cursor, missed, low = True, at, 0, at
            if sum(matched) > sum(best):
                best, span = matched, (low, high)
                if all(best):
                    break
        if not all(best) and len(segment) > MIN_RUN:
            self._align_runs(segment, best, span)
        return best

    def _align_runs(
        self, segment: tuple[str, ...], matched: list[bool], span: tuple[int, int]
    ) -> None:
        """Look for each run of unmatched words on its own, near the rest of the segment
        (``span``, within ``RESCUE_WINDOW``): the files move a run whole -- a label to its
        conditional's note before the words, a footnote to the standoff notes, an alternative
        beside the words it replaces -- and a run found whole there is not missing. Whole means
        word for word, nothing between, and near: a run of common words that occur, apart or
        elsewhere in the place (the formula a dropped tail opens with), is still missing."""
        k = 0
        while k < len(segment):
            if matched[k]:
                k += 1
                continue
            end = k
            while end < len(segment) and not matched[end]:
                end += 1
            run = segment[k:end]
            if MIN_RUN <= len(run) < len(segment) and self.contains(
                run, (span[0] - RESCUE_WINDOW, span[1] + RESCUE_WINDOW)
            ):
                for j in range(k, end):
                    matched[j] = True
            k = end

    def contains(
        self, run: tuple[str, ...], within: tuple[int, int] | None = None
    ) -> bool:
        """Whether ``run`` stands in the stream word for word, starting inside ``within``
        (anywhere, if None)."""
        counts = [(len(self.positions.get(w, ())), k) for k, w in enumerate(run)]
        n, a = min(counts)
        if n == 0:
            return False
        low, high = within or (0, len(self.words))
        return any(
            self.words[p - a : p - a + len(run)] == list(run)
            for p in self.positions[run[a]]
            if p >= a and low <= p - a <= high
        )


def missing_runs(segment: Segment, matched: list[bool]) -> Iterator[tuple[str, ...]]:
    """The runs of the segment's words not matched that are reported: ``MIN_RUN`` words or
    longer, or the whole segment."""
    run: list[str] = []
    for word, ok in zip(segment.words, matched):
        if ok:
            if len(run) >= MIN_RUN:
                yield tuple(run)
            run = []
        else:
            run.append(word)
    if run and (len(run) >= MIN_RUN or len(run) == len(segment.words)):
        yield tuple(run)


# --------------------------------------------------------------------------------------------
# The check
# --------------------------------------------------------------------------------------------


class CoverageError(RuntimeError):
    """Words of the source are in no file reachable from their leaf's place."""


@dataclass
class Coverage:
    #: runs of words in no file: errors
    missing: list[Missing] = field(default_factory=list)
    #: runs the files transform rather than keep, each with its reason: a later printing's
    #: condition rubric that says what the first printing's says (``wording``), whose phrase the
    #: first printing's gates in the shared file; a rubric that says where to continue
    #: (``navigation``), which its conditional does. Reported, not errors
    transformed: list[Missing] = field(default_factory=list)
    #: transclusion targets no project file sets, by leaf
    unresolved: dict[str, list[str]] = field(default_factory=dict)
    #: segments checked, by language
    checked: Counter = field(default_factory=Counter)

    def report(self, *, transformed: bool = True) -> str:
        lines = [m.describe() for m in self.missing]
        for leaf, urns in sorted(self.unresolved.items()):
            lines.append(
                f"{leaf}: transclusion target(s) found in no project: "
                + ", ".join(sorted(set(urns)))
            )
        if transformed and self.transformed:
            lines.append(
                f"transformed, not kept ({len(self.transformed)}): [wording] a later printing's condition "
                "rubric saying what the first printing's says, which gates the phrase; [navigation] a "
                "rubric saying where to continue, which its conditional does:"
            )
            lines += [m.describe() for m in self.transformed]
        return "\n".join(lines)


#: By leaf, then by (language, 1-based segment index): the words of each rubric in that segment
#: that the files transform rather than keep, with the reason (``Missing.reason``).
Transformed = dict[str, dict[tuple[str, int], list[tuple[tuple[str, ...], str]]]]


def transformed_segments(plan: WorkPlan) -> Transformed:
    """The words the files transform rather than keep, by leaf and (language, 1-based segment
    index), each with its reason:

    - ``wording``: a condition rubric (``conditions.yaml``, ``tei_builder.rubric_condition``) a
      later printing of a text prints before a shared phrase, where the first printing prints a
      condition rubric for the same condition before the same phrase, matched by the same entry
      of the table -- the same label, worded otherwise -- or where the condition rubric the
      printing opens with, which gates its whole transclusion in the place, is that entry (the
      festival Amidah's "(On Shabbos, add:" before Retzeh Vimnuchatenu, and again inside it). The
      later printing's is not written (``later.py``); the conditional that is written gates the
      phrase where it is said, in the first printing's words. A rubric for the same condition
      matched by another entry says something else, and is kept as the printing's label inside
      the conditional's note, so it is not here.
    - ``navigation``: a rubric that says where to continue ("continue at the asterisk (*)
      below"; ``navigation: true``), wherever it is printed: its conditional does that, and takes
      no note.

    Nothing else: a later printing's other English is kept, conditional on the printing; the
    condition rubric a text opens with gates its transclusion in the place, in its own words;
    and a condition rubric a later printing prints where nothing gates the phrase is missing,
    like any other words."""
    from opensiddur.importer.sefaria.convert import (
        first_printings,
        later_printings,
        leading_condition,
        opening_transclusions,
        text_printings,
    )
    from opensiddur.importer.sefaria.later import _rubrics_before, pair_phrases

    found: Transformed = {}

    def add(leaf_path: str, pair, reason: str) -> None:
        if pair.en_index is not None and (words_ := tokens(plain_text(pair.en))):
            found.setdefault(leaf_path, {}).setdefault(
                ("en", pair.en_index), []
            ).append((tuple(words_), reason))

    for leaf_path, items in plan.items.items():
        table = plan.conditions.in_leaf(leaf_path)
        for item in items:
            for pair in item.pairs if isinstance(item, (Rubric, TextBlock)) else ():
                if is_phrase(pair):
                    continue
                condition = rubric_condition(table, pair)
                if condition is not None and getattr(condition, "navigation", False):
                    add(leaf_path, pair, "navigation")
    leaf_of = {
        id(item): leaf_path
        for leaf_path, items in plan.items.items()
        for item in items
        if isinstance(item, TextBlock)
    }
    first = first_printings(plan)
    printings = later_printings(
        plan, opening_transclusions(plan, text_printings(plan), first), first
    )
    for urn, later in printings.items():
        block = first.get(urn)
        if block is None or id(block) not in leaf_of:
            continue
        first_leaf = leaf_of[id(block)]
        numbers = plan.record(first_leaf, block).phrases or list(
            range(1, len(block.phrases) + 1)
        )
        first_table = plan.conditions.in_leaf(first_leaf)
        gates = {
            anchor: [
                c for p in pairs if (c := rubric_condition(first_table, p)) is not None
            ]
            for anchor, pairs in _rubrics_before(block, [(n,) for n in numbers]).items()
        }
        for _, printing in later:
            leaf_path = leaf_of.get(id(printing.block))
            pairing = pair_phrases(printing, block, numbers)
            if leaf_path is None or pairing is None:
                continue
            table = plan.conditions.in_leaf(leaf_path)
            opens_with = leading_condition(plan, printing.block)
            whole = (
                rubric_condition(table, opens_with) if opens_with is not None else None
            )
            if whole is None:
                # (or the condition rubric between texts just before it, which gates it the same way)
                items = plan.items[leaf_path]
                at = next(
                    (k for k, item in enumerate(items) if item is printing.block), 0
                )
                if at and isinstance(items[at - 1], Rubric):
                    whole = next(
                        (
                            c
                            for pair in reversed(items[at - 1].pairs)
                            if (c := rubric_condition(table, pair)) is not None
                        ),
                        None,
                    )
            for anchor, pairs in _rubrics_before(printing.block, pairing).items():
                for pair in pairs:
                    condition = rubric_condition(table, pair)
                    if (
                        pair is opens_with
                        or condition is None
                        or getattr(condition, "navigation", False)
                    ):
                        continue
                    if any(
                        _same_label(condition, c)
                        for c in [*gates.get(anchor, []), *([whole] if whole else [])]
                    ):
                        add(leaf_path, pair, "wording")
    return found


def _same_label(condition, other) -> bool:
    """Whether two condition rubrics are one label: for the same condition, and matched by one
    entry of the table (``RubricCondition.same_entry``); a Hebrew label (``LabelCondition``) by
    its condition alone."""
    if condition.when != other.when:
        return False
    if hasattr(condition, "same_entry"):
        return condition.same_entry(other)
    return True


def _within(run: tuple[str, ...], words_: tuple[str, ...]) -> bool:
    """Whether ``run`` stands in ``words_``, word for word."""
    return any(
        words_[k : k + len(run)] == run for k in range(len(words_) - len(run) + 1)
    )


def _split_run(
    run: tuple[str, ...],
    rubrics: Collection[tuple[tuple[str, ...], str]],
    segment_length: int,
) -> list[tuple[tuple[str, ...], str]]:
    """A missing run divided at the bounds of the transformed rubrics' words: each piece, and
    the reason it is transformed, or an empty string for a missing piece. The rubric's words are
    the longest stretches of the run that stand in a rubric word for word; what is left is
    reported by the rule for runs (``MIN_RUN`` words, or the whole segment)."""
    inside = [""] * len(run)
    for words_, reason in rubrics:
        for start in range(len(run)):
            end = start
            while end < len(run) and _within(run[start : end + 1], words_):
                end += 1
            if end > start:
                inside[start:end] = [reason] * (end - start)
    pieces: list[tuple[tuple[str, ...], str]] = []
    k = 0
    while k < len(run):
        end = k
        while end < len(run) and inside[end] == inside[k]:
            end += 1
        piece = run[k:end]
        if inside[k] or len(piece) >= MIN_RUN or len(piece) == segment_length:
            pieces.append((piece, inside[k]))
        k = end
    return pieces


def unmatch_navigation(
    segment: tuple[str, ...],
    matched: list[bool],
    rubrics: Collection[tuple[tuple[str, ...], str]],
) -> None:
    """A navigation rubric's words are never written (its conditional says where to continue),
    so where they seem to stand in the stream they are the next text's words that the rubric
    quotes ("Continue: 'The sprout of David'"): they are taken as not found, and so reported as
    transformed (``navigation``), never matched."""
    for words_, reason in rubrics:
        if reason != "navigation" or not words_:
            continue
        for start in range(len(segment) - len(words_) + 1):
            if segment[start : start + len(words_)] == words_:
                matched[start : start + len(words_)] = [False] * len(words_)


def check_plan(
    plan: WorkPlan,
    project_directory: Path = PROJECT_DIRECTORY,
    projects: Projects | None = None,
) -> Coverage:
    """:func:`check_work` for a work as planned: its leaves as placed, its borrowed leaves set
    aside, and the condition rubrics told apart (:func:`transformed_segments`)."""
    from opensiddur.importer.sefaria.convert import leaf_places

    return check_work(
        plan.work,
        plan.source.leaves,
        plan.structure,
        set(plan.borrowed),
        project_directory,
        projects,
        transformed=transformed_segments(plan),
        places=leaf_places(plan),
    )


def check_work(
    work: Work,
    leaves: Iterable[Leaf],
    structure: dict[str, str | None],
    skipped: Collection[str],
    project_directory: Path = PROJECT_DIRECTORY,
    projects: Projects | None = None,
    *,
    transformed: Transformed | None = None,
    places: dict[str, list[str]] | None = None,
) -> Coverage:
    """Look for every segment of every placed leaf (``structure``: leaf path -> ``siddur:`` path,
    None for an unplaced leaf) in the text reachable from the leaf's place file in each
    language's project -- or, for a leaf written in parts (``places``: leaf path -> the URNs of
    its parts' places, ``convert.leaf_places``), from those files in order. ``skipped`` names the
    leaves whose Sefaria text is set aside (borrowed); ``transformed``
    (:func:`transformed_segments`), by leaf and (language, index), the words of the rubrics in
    that segment the files transform, with the reason: an English run inside one of them is
    reported apart (``Coverage.transformed``), not as an error. Every other run, Hebrew or
    English -- the other words of such a segment too -- is an error."""
    projects = projects or Projects(project_directory)
    transformed = transformed or {}
    places = places or {}
    coverage = Coverage()
    own = {lang: project_directory / work.projects[lang] for lang in LANGUAGES}
    for leaf in leaves:
        place = structure.get(leaf.path)
        if not place or leaf.path in skipped:
            continue
        segments = leaf_segments(leaf)
        streams: dict[str, Stream] = {}
        for lang in LANGUAGES:
            if not any(s.lang == lang for s in segments):
                continue
            reader = Reader(
                projects, [own[lang], *(p for p in own.values() if p != own[lang])]
            )
            streams[lang] = Stream(
                [
                    w
                    for urn in places.get(leaf.path) or [siddur_urn(place)]
                    for w in reader.stream(urn)
                ]
            )
            if reader.unresolved:
                coverage.unresolved.setdefault(leaf.path, []).extend(reader.unresolved)
        in_transformed = transformed.get(leaf.path, {})
        for segment in segments:
            coverage.checked[segment.lang] += 1
            matched = streams[segment.lang].align(segment.words)
            rubrics = (
                in_transformed.get((segment.lang, segment.index), ())
                if segment.lang == "en"
                else ()
            )
            unmatch_navigation(segment.words, matched, rubrics)
            for run in missing_runs(segment, matched):
                for piece, reason in _split_run(run, rubrics, len(segment.words)):
                    found = Missing(
                        work.key,
                        leaf.path,
                        segment.lang,
                        segment.index,
                        segment.kind,
                        piece,
                        segment.words,
                        reason,
                    )
                    (coverage.transformed if reason else coverage.missing).append(found)
    return coverage


def main(argv: list[str] | None = None) -> int:
    from opensiddur.importer.sefaria.convert import plan_for
    from opensiddur.importer.sefaria.works import select_works

    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--work",
        action="append",
        help="a key from works.yaml; repeatable. Default: all",
    )
    parser.add_argument("--sourcetexts-root", type=Path, default=None)
    parser.add_argument("--project-directory", type=Path, default=PROJECT_DIRECTORY)
    parser.add_argument(
        "--transformed",
        action="store_true",
        help="also list the runs the files transform (condition rubrics), which are not errors",
    )
    args = parser.parse_args(argv)
    projects = Projects(args.project_directory)
    failed = False
    for work in select_works(args.work):
        plan = plan_for(
            work,
            sourcetexts_root=args.sourcetexts_root,
            project_directory=args.project_directory,
        )
        coverage = check_plan(plan, args.project_directory, projects)
        print(
            f"{work.key}: {coverage.checked['he']} Hebrew and {coverage.checked['en']} English segments checked; "
            f"{len(coverage.missing)} missing run(s); {len(coverage.transformed)} transformed"
        )
        if (
            coverage.missing
            or coverage.unresolved
            or (args.transformed and coverage.transformed)
        ):
            failed = failed or bool(coverage.missing or coverage.unresolved)
            print(coverage.report(transformed=args.transformed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
