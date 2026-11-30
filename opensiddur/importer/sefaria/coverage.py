"""Check that every word of a work's source is in the projects written from it.

A Sefaria leaf is converted into a place file (``siddur:``) that transcludes the file of each
text the leaf prints, and a text printed again is transcluded from its first printing. A
decision that gets a block's extent wrong -- a stale ``repeat`` record over a block that holds
more than its first printing -- would leave the rest of the block in no file at all, and nothing
downstream would notice: the place file is well formed and every transclusion resolves.

So, after a work is written, every Hebrew and English segment of each placed leaf is looked for
in the text reachable from that leaf's place file: the file's own words, and those of every file
it transcludes, followed through any project (Birnbaum's Mishnah chapter in a borrowed leaf),
with every branch of every conditional and every ``tei:sic`` and ``tei:corr``, and the files'
standoff notes (the footnotes). Words are compared as the matcher compares them (consonant
skeletons for Hebrew, lower-case letters for English), each segment aligned to the place in the
stream where most of its words stand in order; the words that are not there are reported as
runs. A run is reported when it is two words or longer, or the whole segment: a word the
encoding spells otherwise (a divine name, a word divided by a maqaf) is noise, two words in a
row are text.

Leaves the structure table does not place, and leaves given from another project's texts
(``equivalents.yaml`` borrowed, whose Sefaria text is set aside) are not checked. An English run
the files transform is reported apart and is not an error: inside a later printing of a text --
a repeat or variant, whose file is the first printing's -- the book's English may be worded
otherwise, and a footnote or rubric printed only there is not written; a condition rubric becomes
its conditional's note in the table's words. A Hebrew run is always an error: a later printing's
Hebrew is its first printing's, or its own words are written as a variant's.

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
    HebrewKind,
    parse_segment,
    plain_text,
    walk,
)
from opensiddur.importer.sefaria.source import Leaf
from opensiddur.importer.sefaria.tei_builder import siddur_urn
from opensiddur.importer.sefaria.works import LANGUAGES, Work
from opensiddur.importer.util.incipit import words

if TYPE_CHECKING:  # pragma: no cover - convert imports this module
    from opensiddur.importer.sefaria.convert import WorkPlan

TEI = "http://www.tei-c.org/ns/1.0"
J = "http://jewishliturgy.org/ns/jlptei/2"
NS = {"tei": TEI, "j": J}

#: Elements whose text runs on with the text around them: a word may be split across them
#: (``לַ<j:divineName>יהוה</j:divineName>``). Every other element bounds a word.
INLINE = frozenset({
    f"{{{TEI}}}hi", f"{{{J}}}divineName", f"{{{TEI}}}foreign", f"{{{TEI}}}seg", f"{{{TEI}}}ref",
    f"{{{TEI}}}anchor", f"{{{TEI}}}milestone", f"{{{TEI}}}w", f"{{{TEI}}}title", f"{{{TEI}}}name",
    f"{{{TEI}}}date", f"{{{TEI}}}abbr", f"{{{TEI}}}expan", f"{{{TEI}}}emph", f"{{{TEI}}}pc",
})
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
_RUN = re.compile("[\u0590-\u05ff\ufb1d-\ufb4f][\u0590-\u05ff\ufb1d-\ufb4f\u200c\u200d\"']*|[a-z0-9]+")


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
                if isinstance(node, Footnote) and (found := tokens(plain_text(node.children))):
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

    def describe(self) -> str:
        where = f"{self.lang} {self.index}" + (f" ({self.kind})" if self.kind != "text" else "")
        return f"{self.work} / {self.leaf} / {where}: missing {' '.join(self.words)!r}"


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
            for element in tree.getroot().iter(f"{{{TEI}}}div", f"{{{TEI}}}milestone", f"{{{TEI}}}ab", f"{{{TEI}}}seg"):
                urn = element.get("corresp")
                # A division named by the URN is the text; a milestone with it marks the text
                # inside another's words (a variant's own passage), and is taken only failing one.
                if urn and (urn not in where or (where[urn][1].tag == f"{{{TEI}}}milestone"
                                                 and element.tag != f"{{{TEI}}}milestone")):
                    where[urn] = (path, element)

    def find(self, urn: str, preferred: Iterable[Path] = ()) -> tuple[Path, etree._Element] | None:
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


class Reader:
    """The words reachable from a place, in order, transclusions followed."""

    def __init__(self, projects: Projects, preferred: Collection[Path]):
        self.projects = projects
        self.preferred = list(preferred)
        self.unresolved: list[str] = []

    def stream(self, urn: str) -> list[str]:
        pieces: list[str] = []
        self._element(urn, pieces, ())
        return tokens("".join(pieces))  # (a word split across inline elements is one word)

    def _element(self, urn: str, pieces: list[str], stack: tuple[str, ...]) -> None:
        if urn in stack:
            return  # a cycle
        found = self.projects.find(urn, self.preferred)
        if found is None:
            self.unresolved.append(urn)
            return
        path, element = found
        for item in _scope(element):
            if isinstance(item, str):
                pieces.append(item)
            else:
                self._walk(item, pieces, stack + (urn,))
        # The file's standoff notes (footnotes, commentary) belong to its text.
        if element.tag != f"{{{TEI}}}milestone":
            tree = self.projects.tree(path)
            assert tree is not None
            for standoff in tree.getroot().iter(f"{{{TEI}}}standOff"):
                if standoff not in element.iterancestors() and element not in standoff.iterancestors():
                    self._walk(standoff, pieces, stack + (urn,))

    def _walk(self, element: etree._Element, pieces: list[str], stack: tuple[str, ...]) -> None:
        if element.tag in SKIPPED or isinstance(element, etree._Comment):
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
            if child.tail:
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

    def _align_runs(self, segment: tuple[str, ...], matched: list[bool], span: tuple[int, int]) -> None:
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
                    run, (span[0] - RESCUE_WINDOW, span[1] + RESCUE_WINDOW)):
                for j in range(k, end):
                    matched[j] = True
            k = end

    def contains(self, run: tuple[str, ...], within: tuple[int, int] | None = None) -> bool:
        """Whether ``run`` stands in the stream word for word, starting inside ``within``
        (anywhere, if None)."""
        counts = [(len(self.positions.get(w, ())), k) for k, w in enumerate(run)]
        n, a = min(counts)
        if n == 0:
            return False
        low, high = within or (0, len(self.words))
        return any(self.words[p - a:p - a + len(run)] == list(run) for p in self.positions[run[a]]
                   if p >= a and low <= p - a <= high)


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
    #: runs the files transform rather than keep: the English and footnotes of a later printing
    #: of a text, which its first printing's file stands for, and a condition rubric the table
    #: rewrites as its conditional's note. Reported, not errors
    transformed: list[Missing] = field(default_factory=list)
    #: transclusion targets no project file sets, by leaf
    unresolved: dict[str, list[str]] = field(default_factory=dict)
    #: segments checked, by language
    checked: Counter = field(default_factory=Counter)

    def report(self, *, transformed: bool = True) -> str:
        lines = [m.describe() for m in self.missing]
        for leaf, urns in sorted(self.unresolved.items()):
            lines.append(f"{leaf}: transclusion target(s) found in no project: " + ", ".join(sorted(set(urns))))
        if transformed and self.transformed:
            lines.append(f"transformed, not kept: in later printings, or condition rubrics ({len(self.transformed)}):")
            lines += [m.describe() for m in self.transformed]
        return "\n".join(lines)


def transformed_segments(plan: WorkPlan, transcluded: dict[str, tuple[str, int]] | None = None
                         ) -> dict[str, set[tuple[str, int]]]:
    """The segments of each leaf whose words the files transform rather than keep, as (language,
    1-based index): a block decided a later printing of a text (a repeat or a variant) -- its
    heading, phrases and the rubrics among them -- whose file is its first printing's; the
    phrases a text's file transcludes the text it opens with in place of (``transcluded``: text
    URN -> that text and how many phrases, ``convert.opening_transclusions``), with the rubrics
    among them; and a condition rubric (``conditions.yaml``), which becomes its conditional's
    note in the table's words."""
    transcluded = transcluded or {}
    found: dict[str, set[tuple[str, int]]] = {}

    def add(leaf_path: str, pairs: Iterable) -> None:
        where = found.setdefault(leaf_path, set())
        for pair in pairs:
            if pair.he_index is not None:
                where.add(("he", pair.he_index))
            if pair.en_index is not None:
                where.add(("en", pair.en_index))

    opened: set[str] = set()
    for leaf_path, items in plan.items.items():
        for item in items:
            pairs = item.pairs if isinstance(item, (TextBlock, Rubric)) else [item.pair]
            add(leaf_path, [pair for pair in pairs if pair.he_kind is HebrewKind.EMPTY
                            and plan.conditions.for_rubric(plain_text(pair.en)) is not None])
            if not isinstance(item, TextBlock):
                continue
            record = plan.record(leaf_path, item)
            if record.kind in ("repeat", "variant"):
                add(leaf_path, ([item.head] if item.head is not None else []) + list(item.pairs))
            elif record.urn in transcluded and record.urn not in opened:
                opened.add(record.urn)  # (the first printing: the one whose file transcludes)
                count = transcluded[record.urn][1]
                seen = 0
                for pair in item.pairs:
                    if seen >= count:
                        break
                    add(leaf_path, [pair])
                    seen += is_phrase(pair)
    return found


def check_plan(plan: WorkPlan, project_directory: Path = PROJECT_DIRECTORY,
               projects: Projects | None = None, *,
               transcluded: dict[str, tuple[str, int]] | None = None) -> Coverage:
    """:func:`check_work` for a work as planned: its leaves as placed, its borrowed leaves set
    aside, and the segments the files transform told apart (:func:`transformed_segments`, with
    ``transcluded`` from ``convert.opening_transclusions``)."""
    return check_work(plan.work, plan.source.leaves, plan.structure, set(plan.borrowed), project_directory,
                      projects, transformed=transformed_segments(plan, transcluded))


def check_work(work: Work, leaves: Iterable[Leaf], structure: dict[str, str | None],
               skipped: Collection[str], project_directory: Path = PROJECT_DIRECTORY,
               projects: Projects | None = None, *,
               transformed: dict[str, set[tuple[str, int]]] | None = None) -> Coverage:
    """Look for every segment of every placed leaf (``structure``: leaf path -> ``siddur:`` path,
    None for an unplaced leaf) in the text reachable from the leaf's place file in each
    language's project. ``skipped`` names the leaves whose Sefaria text is set aside (borrowed);
    ``transformed``, by leaf, the (language, index) of the segments the files transform (the
    English of a later printing, a condition rubric), whose English runs are reported apart
    (``Coverage.transformed``), not as errors. A Hebrew run is always an error."""
    projects = projects or Projects(project_directory)
    transformed = transformed or {}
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
            reader = Reader(projects, [own[lang], *(p for p in own.values() if p != own[lang])])
            streams[lang] = Stream(reader.stream(siddur_urn(place)))
            if reader.unresolved:
                coverage.unresolved.setdefault(leaf.path, []).extend(reader.unresolved)
        in_transformed = transformed.get(leaf.path, set())
        for segment in segments:
            coverage.checked[segment.lang] += 1
            matched = streams[segment.lang].align(segment.words)
            for run in missing_runs(segment, matched):
                found = Missing(work.key, leaf.path, segment.lang, segment.index, segment.kind, run, segment.words)
                if segment.lang == "en" and (segment.lang, segment.index) in in_transformed:
                    coverage.transformed.append(found)
                else:
                    coverage.missing.append(found)
    return coverage


def main(argv: list[str] | None = None) -> int:
    from opensiddur.importer.sefaria.convert import (
        first_printings,
        opening_transclusions,
        plan_for,
        text_printings,
    )
    from opensiddur.importer.sefaria.works import select_works

    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--work", action="append", help="a key from works.yaml; repeatable. Default: all")
    parser.add_argument("--sourcetexts-root", type=Path, default=None)
    parser.add_argument("--project-directory", type=Path, default=PROJECT_DIRECTORY)
    parser.add_argument("--transformed", action="store_true",
                        help="also list the runs the files transform (a later printing's English and footnotes, "
                             "condition rubrics), which are not errors")
    args = parser.parse_args(argv)
    projects = Projects(args.project_directory)
    failed = False
    for work in select_works(args.work):
        plan = plan_for(work, sourcetexts_root=args.sourcetexts_root, project_directory=args.project_directory)
        coverage = check_plan(plan, args.project_directory, projects, transcluded=opening_transclusions(
            plan, text_printings(plan), first_printings(plan)))
        print(f"{work.key}: {coverage.checked['he']} Hebrew and {coverage.checked['en']} English segments checked; "
              f"{len(coverage.missing)} missing run(s); {len(coverage.transformed)} transformed")
        if coverage.missing or coverage.unresolved or (args.transformed and coverage.transformed):
            failed = failed or bool(coverage.missing or coverage.unresolved)
            print(coverage.report(transformed=args.transformed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
