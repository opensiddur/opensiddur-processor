"""Convert a downloaded Sefaria work into its Hebrew and English JLPTEI projects.

The stages, for each work in ``works.yaml``:

1. Read the download (``source.py``) and the work's structure table
   (``structure/<work>.yaml``): every node of Sefaria's schema must be placed.
2. Align each leaf's Hebrew and English segments (``align.py``).
3. Divide each leaf into its texts and the rubrics between them (``blocks.py``).
4. Decide each text's URN, reusing the collection's (``match.py``), recorded at once in
   ``specs/sefaria/metsudah_urns.jsonl``.
5. Write both projects (``tei_builder.py``), validating every file before it is written, and
   remove files an earlier run wrote that this one did not.
6. With ``--register``, add the new URNs (texts, and ``siddur:`` places) to
   ``specs/urn_registry/``.

``output/sefaria_<work>_report.md`` lists what needs a person's eye: leaves aligned by the
trailing rule, URNs decided this run, and decisions that lapsed. See ``specs/SEFARIA_IMPORT.md``.

Run::

    uv run python -m opensiddur.importer.sefaria.convert [--work KEY ...] [--register]
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import logging
import re
import sys
from collections.abc import Collection, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from lxml import etree

from opensiddur.common.constants import OUTPUT_DIRECTORY, PROJECT_DIRECTORY
from opensiddur.common.urn_registry import REGISTRY_DIRECTORY
from opensiddur.common.validate_names import Spellings
from opensiddur.exporter.urn import split_range
from opensiddur.importer.sefaria.align import (
    Alignment,
    Pair,
    align_work,
    join_chapters,
    load_decisions,
    split_leading_labels,
)
from opensiddur.importer.sefaria.blocks import (
    Item,
    Rubric,
    TextBlock,
    divide,
    is_phrase,
)
from opensiddur.importer.sefaria.conditions import (
    Conditions,
    ConditionsError,
    Inside,
    load_conditions,
)
from opensiddur.importer.sefaria.corrections import apply_corrections, load_corrections
from opensiddur.importer.sefaria.coverage import Coverage, CoverageError, check_plan
from opensiddur.importer.sefaria.download import load_manifest
from opensiddur.importer.sefaria.equivalents import (
    Borrowed,
    Equivalents,
    apply_joins,
    load_equivalents,
)
from opensiddur.importer.sefaria.later import LaterEnglish, Printing, later_english
from opensiddur.importer.sefaria.markup import HebrewKind, plain_text
from opensiddur.importer.sefaria.match import (
    URNS_PATH,
    Decisions,
    TextRecord,
    decide_work,
    excluded_projects,
    following_verse,
    in_verse_range,
    load_records,
    preceding_verse,
    registry_urns,
    repeat_covers,
    save_records,
    scripture_verses,
    verse_length,
    word_places,
    words_of_places,
)
from opensiddur.importer.sefaria.phrases import (
    clashing_paths,
    recorded_phrases,
    skeleton,
    text_path,
)
from opensiddur.importer.sefaria.source import (
    PATH_SEPARATOR,
    Leaf,
    WorkSource,
    load_work_source,
)
from opensiddur.importer.sefaria.tei_builder import (
    Inserted,
    Notes,
    SourceInfo,
    VariantPrinting,
    borrowed_body,
    document,
    document_header,
    file_stem,
    index_body,
    index_header,
    leaf_body,
    node_body,
    siddur_urn,
    text_body,
    variant_passages,
    variant_urn,
)
from opensiddur.importer.sefaria.works import LANGUAGES, Work, load_works, select_works
from opensiddur.importer.util.divine_names import mark_divine_names_in_text
from opensiddur.importer.util.incipit import (
    TEXT_PREFIX,
    IncipitIndex,
    load_incipit_index,
    words,
)
from opensiddur.importer.util.tei_project import prune_stale_files, validate_and_write

logger = logging.getLogger(__name__)

INCIPIT_CACHE = OUTPUT_DIRECTORY / "sefaria_incipits.json"


class ConvertError(RuntimeError):
    pass


def load_structure(
    work: Work, source: WorkSource, path: Path | None = None
) -> dict[str, str | None]:
    """The work's structure table, checked against its schema: every node and leaf placed,
    nothing placed that the schema lacks, a leaf with text never left unplaced."""
    path = path or work.structure_file()
    table = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    paths = [node.path for node in source.nodes] + [leaf.path for leaf in source.leaves]
    problems = [f"{p}: not placed in {path.name}" for p in paths if p not in table]
    problems += [
        f"{p}: placed in {path.name} but not in the schema"
        for p in table
        if p not in paths
    ]
    for leaf in source.leaves:
        if (
            leaf.path in table
            and table[leaf.path] is None
            and any(s.strip() for s in leaf.he + leaf.en)
        ):
            problems.append(f"{leaf.path}: has text but no place in {path.name}")
    places = [v for v in table.values() if v]
    problems += [
        f"{p}: placed twice" for p in sorted({p for p in places if places.count(p) > 1})
    ]
    if problems:
        raise ConvertError("\n".join(problems))
    return {k: (str(v) if v else None) for k, v in table.items()}


@dataclass
class WorkPlan:
    """Everything decided about a work, before any file is written."""

    work: Work
    source: WorkSource
    structure: dict[str, str | None]
    alignments: list[Alignment]
    items: dict[str, list[Item]]
    decisions: Decisions
    #: the verses of scripture each text quotes: (leaf, block) -> (phrase position, segment) -> verse URN
    verses: dict[tuple[str, int], dict[tuple[int, int], str]] = field(
        default_factory=dict
    )
    #: the length in words of each verse whose length the index knows
    verse_lengths: dict[str, int] = field(default_factory=dict)
    #: the conditions the book prints (conditions.yaml)
    conditions: Conditions = field(default_factory=Conditions)
    #: the paths more than one text namespace uses, whose phrases are named apart
    #: (``phrases.clashing_paths``)
    clashes: frozenset[str] = frozenset()
    #: each text that opens with another, transcluded (``equivalents.yaml``): URN -> that URN
    openings: dict[str, str] = field(default_factory=dict)
    #: leaves given from another project's texts (``equivalents.yaml`` borrowed), by leaf
    borrowed: dict[str, Borrowed] = field(default_factory=dict)
    #: the words of each marked verse, as the index holds them (a Bible's where one holds it)
    verse_texts: dict[str, tuple[str, ...]] = field(default_factory=dict)
    #: the English titles the choices give their texts (``equivalents.yaml`` title), by URN
    titles: dict[str, str] = field(default_factory=dict)
    #: for a text named by its run of verses, the verse ending the run where no place a verse
    #: opens holds it (inside a phrase, with no sof pasuq before it): (leaf, block) -> verse URNs,
    #: marked where the verse before ends and its words open (``tei_builder.text_body``)
    pending_verses: dict[tuple[str, int], tuple[str, ...]] = field(default_factory=dict)

    def record(self, leaf_path: str, block: TextBlock) -> TextRecord:
        return self.decisions.records[(self.work.key, leaf_path, block.first_index)]


def plan_work(
    work: Work,
    source: WorkSource,
    *,
    index: IncipitIndex,
    records: dict[tuple[str, str, int], TextRecord],
    taken: set[str],
    phrases: dict[str, dict[int, str]] | None = None,
    structure_path: Path | None = None,
    decisions_path: Path | None = None,
    spellings: Spellings | None = None,
    own_phrases: dict[str, dict[int, str]] | None = None,
    equivalents_path: Path | None = None,
    registered: set[str] | None = None,
    conditions_path: Path | None = None,
    corrections_path: Path | None = None,
) -> WorkPlan:
    conditions = (
        load_conditions(conditions_path) if conditions_path else load_conditions()
    )
    alignments = align_work(
        work.key,
        source.leaves,
        load_decisions(decisions_path) if decisions_path else load_decisions(),
        lambda text: conditions.for_rubric(text) is not None,
    )
    corrections = (
        load_corrections(corrections_path) if corrections_path else load_corrections()
    )
    alignments = apply_corrections(alignments, corrections.get(work.key, []))
    if work.layout == "paragraph":
        labels = conditions

        def ending(text: str):
            found = labels.for_label(text)
            return found.when if found is not None and found.ending else None

        alignments = [
            split_leading_labels(
                a, lambda text: labels.for_label(text) is not None, ending
            )
            for a in alignments
        ]
    # A leaf of depth 2 is aligned chapter by chapter, and placed and divided whole.
    table = (
        yaml.safe_load(
            (structure_path or work.structure_file()).read_text(encoding="utf-8")
        )
        or {}
    )
    # (A placed inner node of the same name -- the Song of Songs, which holds its preface -- is
    # a division whose chapters are placed one by one.)
    leaves, alignments = join_chapters(
        source.leaves, alignments, set(table) - {node.path for node in source.nodes}
    )
    source = dataclasses.replace(source, leaves=leaves)
    structure = load_structure(work, source, structure_path)
    clashes = clashing_paths(taken if registered is None else registered)
    equivalents = (
        load_equivalents(equivalents_path) if equivalents_path else load_equivalents()
    )

    def is_condition_label(pair: Pair) -> bool:
        return conditions.for_label(plain_text(pair.he)) is not None

    items = {
        a.leaf.path: apply_joins(
            a.leaf.path,
            divide(
                a.pairs,
                is_condition_label,
                a.opens,
                small_instructions=work.layout == "paragraph",
            ),
            equivalents,
        )
        for a in alignments
        if structure.get(a.leaf.path)
    }
    decisions = decide_work(
        work.key,
        list(items.items()),
        index,
        records,
        taken,
        recorded_phrases=phrases,
        spellings=spellings,
        places={path: place for path, place in structure.items() if place},
        own_phrases=own_phrases,
        equivalents=equivalents,
        registered=registered,
        clashes=clashes,
        numbered_namespace=work.numbered_texts,
    )
    items = {
        leaf: placed_rubrics(leaf_items, conditions)
        for leaf, leaf_items in items.items()
    }
    # The verses each text the project writes quotes. A project carries a URN once, so a verse
    # quoted by two texts is marked in the first -- the first with English there, if any has, so
    # that the English project does not mark it in a phrase the source leaves untranslated. A
    # verse milestone marks a whole verse: a quotation that leaves the verse for words of its own
    # (a selichah's line ending with a verse's first half), or misquotes it (``misquoted``), gets none.
    quoted: dict[str, list[tuple[bool, str, int, tuple[int, ...]]]] = {}
    # (the verses that begin and end a text named by its run of verses, there)
    ends: set[tuple[str, str, int]] = set()
    # (the texts named by a run of verses: (leaf, block) -> URN)
    runs: dict[tuple[str, int], str] = {}
    # (the verses quoted in their own chapter or run of verses, or among the verses beside them)
    homes: set[tuple[str, str, int]] = set()
    for leaf, leaf_items in items.items():
        for block in leaf_items:
            if not isinstance(block, TextBlock):
                continue
            record = decisions.records[(work.key, leaf, block.first_index)]
            if record.kind not in ("existing", "new"):
                continue
            phrases = block.phrases
            if range_ends(record.urn):
                runs[(leaf, block.first_index)] = record.urn
            found_here = text_verses(block, record.urn, index, equivalents, leaf)
            in_text = {urn for _, urn in found_here}
            for place, urn in found_here:
                english = bool(plain_text(phrases[place[0]].en).strip())
                quoted.setdefault(urn, []).append(
                    (english, leaf, block.first_index, place)
                )
                if urn in range_ends(record.urn):
                    ends.add((urn, leaf, block.first_index))
                if verse_home(urn, record.urn, in_text):
                    homes.add((urn, leaf, block.first_index))
    texts = {
        r.urn
        for r in decisions.records.values()
        if r.work == work.key and r.kind in ("existing", "new")
    }
    verses = marked_verses(quoted, ends, homes, texts)
    # A run's end verse no place holds (Song of Songs 3:8, opening inside the Siddur Ashkenaz's
    # paragraph with no sof pasuq before it) and no other text marks: marked where it opens.
    marked = {urn for found in verses.values() for urn in found.values()}
    pending = {
        key: tuple(u for u in range_ends(urn) if u not in marked)
        for key, urn in runs.items()
    }  # (start first)
    pending = {key: found for key, found in pending.items() if found}
    wanted = marked | {u for found in pending.values() for u in found}
    lengths = {urn: n for urn in wanted if (n := verse_length(urn, index)) is not None}
    texts = {urn: index.own_opening(urn) for urn in wanted if urn in index.incipit_of}
    return WorkPlan(
        work,
        source,
        structure,
        alignments,
        items,
        decisions,
        verses,
        lengths,
        conditions,
        clashes,
        equivalents.openings(),
        equivalents.borrowed_for(work.key),
        texts,
        equivalents.titles(),
        pending,
    )


def text_verses(
    block: TextBlock,
    text_urn: str,
    index: IncipitIndex,
    equivalents: Equivalents,
    leaf: str = "",
) -> list[tuple[tuple[int, ...], str]]:
    """The verses the text ``block``, named ``text_urn``, quotes whole, by the place each opens
    (:func:`match.word_places`), in order: each a verse milestone, unless the project marks the
    verse elsewhere first (:func:`marked_verses`). A text that is the verse, or half of it, has its
    URN on the division and marks none; a text that is a chapter (``bible:psalms/29``) or a run of
    verses marks each verse in it."""
    places = word_places(block)
    order = {place: i for i, (place, _) in enumerate(places)}
    place_words = words_of_places(places)
    found_verses = scripture_verses(block, index, text_urn)
    run = split_range(text_urn) if range_ends(text_urn) else None
    if run is not None and places and run[0] not in found_verses.values():
        # A text named by its run of verses opens with the run's first verse, as the
        # matcher found it (a verse worded like others, Numbers 6:22's וַיְדַבֵּר יְהוָה אֶל
        # מֹשֶׁה לֵּאמֹר, or shorter than an incipit, Exodus 20:8): it is marked there.
        found_verses[places[0][0]] = run[0]
    return [
        (place, urn)
        for place, urn in sorted(found_verses.items())
        # (the text is that verse, or half of it: its URN is already on the division)
        if urn != text_urn
        and not text_urn.startswith(urn + "/")
        and whole_quotation(urn, place_words[order[place] :], index, equivalents, leaf)
    ]


def verse_home(verse: str, text_urn: str, in_text: Collection[str]) -> bool:
    """Whether the text ``text_urn``, which quotes the verses ``in_text``, is the verse's home,
    where the project marks it before a text that quotes it alone: its chapter
    (``bible:psalms/136``), a run of verses holding it, or a text that quotes it among the verses
    beside it (Hallel haGadol, Psalm 136 under a name of its own)."""
    return (
        verse.rsplit("/", 1)[0] == text_urn
        or in_verse_range(verse, text_urn)
        or following_verse(verse) in in_text
        or preceding_verse(verse) in in_text
    )


def whole_quotation(
    urn: str,
    place_words: list[list[str]],
    index: IncipitIndex,
    equivalents: Equivalents,
    leaf: str = "",
) -> bool:
    """Whether the words from a place (in ``leaf``) that opens like the verse ``urn`` quote it
    whole: every word the index holds of the verse, in its order, with no word of their own among
    them or in place of one (a selichah's line that stops before Proverbs 6:23's תּוֹכְחוֹת מוּסָר, or
    ends Psalm 119:165 with מַדְוֶה for מִכְשׁוֹל, is not whole, though the book's own words follow
    in the same place), and at least as many words as the verse has where it is longer than the
    index holds (:func:`verse_length`). The words are compared as skeletons, so a siddur's spelling
    (Psalm 119:151's מצוותיך) is the verse's; letters divided otherwise are too (the WLC's יָאֵ־ר in
    Psalm 67:2, a maqaf inside the word). The table must not call them a misquotation of it."""
    quoted = [w for place in place_words for w in place]
    own = index.own_opening(urn)
    if not own or not _quotes_every_word(quoted, own):
        return False
    length = verse_length(urn, index)
    if length is not None and len(quoted) < length:
        return False  # (the text ends inside a verse longer than the index holds)
    return not equivalents.is_misquoted(urn, quoted, leaf)


def _quotes_every_word(quoted: list[str], own: tuple[str, ...]) -> bool:
    """Whether ``quoted`` opens with every word of ``own``, or with the same letters divided into
    words otherwise; not with a word short, or one in place of another."""
    if tuple(quoted[: len(own)]) == own:
        return True
    letters = "".join(own)
    joined = ""
    for word in quoted:
        joined += word
        if len(joined) >= len(letters):
            return joined == letters
    return False


def marked_verses(
    quoted: dict[str, list[tuple[bool, str, int, tuple[int, ...]]]],
    ends: Collection[tuple[str, str, int]] = (),
    homes: Collection[tuple[str, str, int]] = (),
    texts: Collection[str] = (),
) -> dict[tuple[str, int], dict[tuple[int, ...], str]]:
    """Where each verse is marked, by text (its leaf and first segment), then its place in it:
    ``quoted`` gives, for each verse in the project's order, where it is quoted -- with English
    there or not, the leaf, the text's first segment, the place. A verse, repeated even within one
    text, is marked once: at its first place with English, or else its first -- unless it begins
    or ends a text named by its run of verses (``ends``: the verse, the text's leaf and first
    segment), which marks it first: a transclusion of the run (``bible:numbers/6/22-27``) is
    resolved by the milestones of its two end verses in one file. Else a verse is marked in its
    own chapter or run of verses (``homes``: the verse, and the leaf and first segment of the text
    that is its chapter, ``bible:psalms/136``, a run holding it, or a text that quotes it among the
    verses beside it, Hallel haGadol), where the project has one, before a text that quotes it
    alone (Birkat haMazon's Psalm 136:25). A verse that is a text of the
    project (``texts``, the URNs of its texts: ``bible:psalms/121/4``) is marked nowhere else,
    unless it ends a run."""
    verses: dict[tuple[str, int], dict[tuple[int, ...], str]] = {}
    for urn, places in quoted.items():
        if urn in texts and not any((urn, p[1], p[2]) in ends for p in places):
            continue  # (a text of the project is the verse: its URN is on that division)
        _, leaf, first, place = next(
            (p for p in places if (urn, p[1], p[2]) in ends),
            next(
                (p for p in places if (urn, p[1], p[2]) in homes),
                next((p for p in places if p[0]), places[0]),
            ),
        )
        verses.setdefault((leaf, first), {})[place] = urn
    return verses


def range_ends(urn: str) -> tuple[str, ...]:
    """The verses that begin and end the run of verses ``urn`` names (``bible:numbers/6/22-27``:
    6:22 and 6:27), in the text's order, as the resolver splits a range (``urn.split_range``);
    empty for any other URN."""
    if not urn.startswith(TEXT_PREFIX + "bible:"):
        return ()
    try:
        found = split_range(urn)
    except ValueError:
        return ()
    return tuple(dict.fromkeys(found)) if found else ()


TEI_NS = "http://www.tei-c.org/ns/1.0"


def check_scripture_ranges(files: ProjectFiles, project: str) -> None:
    """Raise :class:`ConvertError` for a text named by a run of verses (its division's
    ``corresp``, ``bible:numbers/6/22-27``) whose file does not hold verse milestones for both
    ends of the run, the first before the last. A transclusion of the run is resolved as a range
    (``urn.UrnResolver.resolve_range``): by the two end verses, in one file; without them the
    compiler fails with an unresolved target."""
    bad: list[str] = []
    for stem, xml in files.files.items():
        if "bible:" not in xml:
            continue
        root = etree.fromstring(xml.encode("utf-8"))
        for div in root.iter(f"{{{TEI_NS}}}div"):
            urn = div.get("corresp") or ""
            if not urn.startswith(TEXT_PREFIX + "bible:"):
                continue
            try:
                found = split_range(urn)
            except ValueError as exc:
                bad.append(f"{project}/{stem}.xml: {urn}: {exc}")
                continue
            if found is None:
                continue
            start, end = found
            marks = [
                m.get("corresp")
                for m in div.iter(f"{{{TEI_NS}}}milestone")
                if m.get("unit") == "verse"
            ]
            if (
                start not in marks
                or end not in marks
                or marks.index(start) > marks.index(end)
            ):
                missing = [u.rsplit(":", 1)[-1] for u in (start, end) if u not in marks]
                bad.append(
                    f"{project}/{stem}.xml: {urn}: "
                    + (
                        f"no verse milestone for {', '.join(missing)}"
                        if missing
                        else "its last verse is marked before its first"
                    )
                )
    if bad:
        raise ConvertError(
            "a text named by a run of verses does not mark both of its end verses, so a "
            "transclusion of the run cannot be resolved:\n" + "\n".join(bad)
        )


def placed_rubrics(items: list[Item], conditions: Conditions) -> list[Item]:
    """``items`` with the instructions a text opens with, before its first words, the place's:
    a rubric before its transclusion, not words of its file. They say what is done here ("The
    Chazzan recites the following half-Kaddish"), and the text printed elsewhere does without
    them. A condition the text opens with, and what follows it, stay with the text (its file
    may open with it: ``first_printing_rubrics``); so does a rubric after a heading of the
    text's own, which is part of how the text is set out."""
    out: list[Item] = []
    for item in items:
        if isinstance(item, TextBlock) and item.head is None:
            k = 0
            while (
                k < len(item.pairs)
                and not is_phrase(item.pairs[k])
                and not _is_condition(item.pairs[k], conditions)
            ):
                k += 1
            if k:
                out.append(Rubric(item.pairs[:k]))
                item = TextBlock(None, item.pairs[k:])
        out.append(item)
    return out


def _is_condition(pair: Pair, conditions: Conditions) -> bool:
    return (
        pair.he_kind is HebrewKind.EMPTY
        and conditions.for_rubric(plain_text(pair.en)) is not None
    ) or conditions.for_label(plain_text(pair.he)) is not None


@dataclass
class ProjectFiles:
    files: dict[str, str] = field(default_factory=dict)

    def add(self, stem: str, xml: str) -> None:
        if stem in self.files:
            raise ConvertError(f"two files would be named {stem}.xml")
        self.files[stem] = xml


def _preorder(source: WorkSource) -> list[tuple[str, ...]]:
    """Every node and leaf's keys, in the order the schema lists them."""
    order: list[tuple[str, ...]] = []
    seen: set[tuple[str, ...]] = set()
    for leaf in source.leaves:
        for depth in range(1, len(leaf.keys) + 1):
            prefix = leaf.keys[:depth]
            if prefix not in seen:
                seen.add(prefix)
                order.append(prefix)
    return order


def children_by_parent(plan: WorkPlan) -> dict[tuple[str, ...], list[str]]:
    """Each node's placed children, as ``siddur:`` URNs in schema order; the root's under ().

    A grouping node with no place of its own (Sefaria's "Festivals", whose only filled child is
    Rosh Chodesh) is transparent: its placed children belong to its nearest placed ancestor."""
    children: dict[tuple[str, ...], list[str]] = {}
    for keys in _preorder(plan.source):
        place = plan.structure.get(PATH_SEPARATOR.join(keys))
        if place:
            parent = keys[:-1]
            while parent and not plan.structure.get(PATH_SEPARATOR.join(parent)):
                parent = parent[:-1]
            children.setdefault(parent, []).append(siddur_urn(place))
    return children


def _norm(text: str) -> str:
    return " ".join(text.split())


def leading_condition(plan: WorkPlan, item: TextBlock) -> Pair | None:
    """The last condition rubric a text block opens with, before its first phrase."""
    found = None
    for pair in item.pairs:
        if is_phrase(pair):
            break
        if pair.he_kind is HebrewKind.EMPTY and (
            rubric := plan.conditions.for_rubric(plain_text(pair.en))
        ):
            if rubric.says:
                raise ConditionsError(
                    f"the rubric {plain_text(pair.en)!r}, which says texts are said where it "
                    "stands, opens a text: it must stand between texts"
                )
            found = pair
    return found


def first_printing_rubrics(plan: WorkPlan) -> dict[str, str]:
    """For each text whose file may open with its condition rubric, that rubric: every printing
    of the text opens with it. A text printed elsewhere without it (Psalm 130, said in the Ten
    Days after Yishtabach and among the winter psalms on any Shabbat) is gated where it is
    printed instead, its own file unconditional -- and so is a text a rubric says is said where
    it stands (``conditions.yaml`` says: the Chazzan's Aneinu after Geulah), which is transcluded
    there without the rubric it opens with where it is printed."""
    rubrics: dict[str, set[str | None]] = {
        urn: {None} for urn in plan.conditions.said_texts()
    }
    for leaf_path, items in plan.items.items():
        for item in items:
            if isinstance(item, TextBlock):
                record = plan.record(leaf_path, item)
                pair = leading_condition(plan, item)
                if (
                    pair is not None
                    and plan.conditions.for_rubric(plain_text(pair.en)).section
                ):
                    # A condition over a section gates more than this text: it is the place's.
                    rubrics.setdefault(record.urn, set()).add(None)
                    continue
                rubrics.setdefault(record.urn, set()).add(
                    _norm(plain_text(pair.en)) if pair else None
                )
    return {
        urn: next(iter(found))
        for urn, found in rubrics.items()
        if len(found) == 1 and None not in found
    }


def without_leading_condition(plan: WorkPlan, item: TextBlock) -> TextBlock:
    """``item`` without its condition rubric and what comes before it, for a text gated where it
    is printed: the place gives them (a rubric before the condition belongs to the text before,
    "(Deliver us...; Mourner's Kaddish.)" after one day's psalm, before the next day's)."""
    lead = leading_condition(plan, item)
    pairs = list(item.pairs)
    at = next(k for k, pair in enumerate(pairs) if pair is lead)
    return TextBlock(item.head, pairs[at + 1 :])


def text_printings(plan: WorkPlan) -> dict[str, list[VariantPrinting]]:
    """Each text's variants -- its later printings with words of their own -- in book order."""
    found: dict[str, list[VariantPrinting]] = {}
    for leaf_path, items in plan.items.items():
        for item in items:
            if isinstance(item, TextBlock):
                record = plan.record(leaf_path, item)
                if record.kind == "variant" and record.variant:
                    found.setdefault(record.urn, []).append(
                        VariantPrinting(
                            record.variant,
                            item,
                            record.phrases or [],
                            {int(n): u for n, u in (record.parts or {}).items()},
                        )
                    )
    return found


def first_printings(plan: WorkPlan) -> dict[str, TextBlock]:
    """Each text this volume writes a file for: its URN -> the block of its first printing."""
    found: dict[str, TextBlock] = {}
    for leaf_path, items in plan.items.items():
        for item in items:
            if isinstance(item, TextBlock):
                record = plan.record(leaf_path, item)
                if record.kind in ("existing", "new"):
                    found.setdefault(record.urn, item)
    return found


def opening_name(urn: str) -> str:
    """The name of the printing of a text inside the text that opens with it, transcluding it
    (``opening_transclusions``): the larger text's path (``kaddish_derabbanan``)."""
    return file_stem(urn).replace("-", "_")


def later_printings(
    plan: WorkPlan,
    transcluded: dict[str, tuple[str, int]] | None = None,
    first: dict[str, TextBlock] | None = None,
) -> dict[str, list[tuple[int, Printing]]]:
    """Each text's later printings -- its repeats and variants, in book order -- as
    :class:`later.Printing`, by the block's ``id``. A variant is named as its record names it; a
    repeat as a variant would be (``match.variant_name``: its ``siddur:`` place), made unique
    among the text's printings by the block's first index.

    With ``transcluded`` (``opening_transclusions``) and ``first`` (``first_printings``), the
    opening of a text that transcludes the text it opens with is a printing of that text too
    (the half Kaddish inside Kaddish d'Rabbanan, whose footnotes are its own), named
    :func:`opening_name`, keyed by the larger text's first printing -- and each later printing
    of the larger text is a printing of the smaller one as well, named as it is named for the
    larger text (the Musaf's Kaddish d'Rabbanan, a variant, words the half Kaddish's Ten Days
    of Penitence as Shabbos Shuva), keyed by its block."""
    found: dict[str, list[tuple[int, Printing]]] = {}
    names: dict[str, set[str]] = {}
    for urn, (opening, count) in (transcluded or {}).items():
        block = (first or {}).get(urn)
        if block is None:
            continue
        seen = 0
        pairs = []
        for pair in block.pairs:
            if seen == count:
                break
            pairs.append(pair)
            seen += is_phrase(pair)
        name = opening_name(urn)
        names.setdefault(opening, set()).add(name)
        found.setdefault(opening, []).append(
            (id(block), Printing(name, TextBlock(None, pairs)))
        )
    for leaf_path, items in plan.items.items():
        for item in items:
            if not isinstance(item, TextBlock):
                continue
            record = plan.record(leaf_path, item)
            if record.kind == "variant" and record.variant:
                names.setdefault(record.urn, set()).add(record.variant)
    for leaf_path, items in plan.items.items():
        for item in items:
            if not isinstance(item, TextBlock):
                continue
            record = plan.record(leaf_path, item)
            table = plan.conditions.in_leaf(leaf_path)
            if record.kind == "variant" and record.variant:
                found.setdefault(record.urn, []).append(
                    (
                        id(item),
                        Printing(record.variant, item, record.phrases or [], table),
                    )
                )
            elif record.kind == "repeat":
                place = plan.structure.get(leaf_path) or re.sub(
                    r"[^a-z0-9]+", "_", leaf_path.lower()
                ).strip("_")
                name = place.replace("/", "_")
                taken = names.setdefault(record.urn, set())
                if name in taken:
                    name = f"{name}_{item.first_index}"
                taken.add(name)
                found.setdefault(record.urn, []).append(
                    (id(item), Printing(name, item, conditions=table))
                )
    # The later printings of a larger text print its opening -- the smaller text -- again, each
    # with English of its own there, possibly.
    for urn, (opening, count) in (transcluded or {}).items():
        for block_id, printing in list(found.get(urn, [])):
            pairs = []
            seen = 0
            numbers = iter(printing.numbers or [])
            for pair in printing.block.pairs:
                if is_phrase(pair):
                    number = (
                        next(numbers, None)
                        if printing.numbers is not None
                        else seen + 1
                    )
                    if number is None or number > count:
                        break
                    seen += 1
                pairs.append(pair)
            while pairs and not is_phrase(pairs[-1]):
                pairs.pop()  # (a rubric after the opening leads into the larger text's own words)
            if not pairs:
                continue
            name = printing.name
            taken = names.setdefault(opening, set())
            if name in taken:
                name = f"{name}_{printing.block.first_index}"
            taken.add(name)
            found.setdefault(opening, []).append(
                (
                    block_id,
                    Printing(
                        name, TextBlock(None, pairs), conditions=printing.conditions
                    ),
                )
            )
    # (the opening of a larger text comes before the places that print the smaller one again;
    # the order is book order for the declarations' sake only)
    return found


def later_english_by_text(
    plan: WorkPlan,
    first: dict[str, TextBlock],
    printings: dict[str, list[tuple[int, Printing]]],
) -> dict[str, LaterEnglish]:
    """What each text's later printings print in English that its first printing does not
    (``later.later_english``), by URN -- only the texts with any."""
    found: dict[str, LaterEnglish] = {}
    numbers: dict[str, list[int]] = {}
    tables: dict[str, Conditions] = {}
    for leaf_path, items in plan.items.items():
        for item in items:
            if isinstance(item, TextBlock):
                record = plan.record(leaf_path, item)
                if record.kind in ("existing", "new") and record.urn not in numbers:
                    numbers[record.urn] = record.phrases or list(
                        range(1, len(item.phrases) + 1)
                    )
                    tables[record.urn] = plan.conditions.in_leaf(leaf_path)
    for urn, later in printings.items():
        if urn not in first:
            continue
        english = later_english(
            first[urn], numbers[urn], [p for _, p in later], tables[urn]
        )
        if english:
            found[urn] = english
    return found


def _opening_words(block: TextBlock, count: int) -> list[tuple[str, tuple[str, ...]]]:
    """The words of ``block`` up to the end of its ``count``th phrase, rubrics and all: each
    pair's Hebrew skeleton and English words."""
    out: list[tuple[str, tuple[str, ...]]] = []
    seen = 0
    for pair in block.pairs:
        if seen == count:
            break
        out.append(
            (
                skeleton(plain_text(pair.he)),
                tuple(re.findall(r"\w+", plain_text(pair.en).lower())),
            )
        )
        seen += is_phrase(pair)
    return out


def opening_transclusion(
    plan: WorkPlan,
    urn: str,
    item: TextBlock,
    numbers: list[int],
    variants: Collection[VariantPrinting],
    first: dict[str, TextBlock],
) -> tuple[str, int] | None:
    """The text ``urn`` opens with, and how many of its phrases that text is, where it is
    transcluded (``equivalents.yaml``'s ``transcludes``): the volume prints that text, and the
    block opens with its words, phrase for phrase, words no variant of ``urn`` changes.

    The transcluded text stands for everything in the place it takes: its first printing must
    have the same rubrics there and the same English. Its words are that printing's, so a place
    transcluding ``urn`` declares each of its variants not printed (:func:`opening_transclusions`)."""
    opening = plan.openings.get(urn)
    if opening is None or opening not in first:
        return None
    count = len(first[opening].phrases)
    if count >= len(item.phrases) or _opening_words(item, count) != _opening_words(
        first[opening], count
    ):
        return None
    covered = numbers[:count]
    base = set(numbers)
    for variant in variants:
        anchors = variant_passages(variant, base)
        if not set(covered) <= set(variant.numbers) or any(
            a is None or a in covered[:-1] for a in anchors
        ):
            return None
    return opening, count


def opening_transclusions(
    plan: WorkPlan,
    printings: dict[str, list[VariantPrinting]],
    first: dict[str, TextBlock],
) -> dict[str, tuple[str, int]]:
    """Each text whose file transcludes the text it opens with (:func:`opening_transclusion`):
    its URN -> that text's URN and how many phrases it is."""
    found: dict[str, tuple[str, int]] = {}
    for leaf_path, items in plan.items.items():
        for item in items:
            if isinstance(item, TextBlock):
                record = plan.record(leaf_path, item)
                if (
                    record.kind in ("existing", "new")
                    and record.urn in plan.openings
                    and record.urn not in found
                ):
                    numbers = record.phrases or list(range(1, len(item.phrases) + 1))
                    opening = opening_transclusion(
                        plan,
                        record.urn,
                        item,
                        numbers,
                        printings.get(record.urn, ()),
                        first,
                    )
                    if opening is not None:
                        found[record.urn] = opening
    return found


#: How much of a text's first English the title holds, after the leaf's title.
TITLE_CHARACTERS = 60


def english_title(leaf: Leaf, item: TextBlock, curated: str | None = None) -> str:
    """A text's English title: the leaf's title, then the text's first English words -- or the
    title the choice that names the text gives it (``equivalents.yaml`` ``title``), where the
    leaf's would mislead (Berakhot 64a's אמר רבי אלעזר is printed after Pitum HaKetoret, and is
    not it)."""
    if curated:
        return curated
    english = next((plain_text(p.en) for p in item.phrases if plain_text(p.en)), "")
    return f"{leaf.title_en}: {english[:TITLE_CHARACTERS]}".rstrip(": ")


def check_insertions(
    conditions: Conditions, leaf: str, written: Collection[str]
) -> None:
    """Raise :class:`ConditionsError` for an insertion (``conditions.yaml``) into a text in
    ``leaf`` whose file is not written from this leaf's printing of it: the text is first printed
    elsewhere, so the insertion would be set nowhere."""
    missed = [
        i for i in conditions.insertions if i.leaf == leaf and i.urn not in written
    ]
    if missed:
        raise ConditionsError(
            f"leaf {leaf!r} does not print the first printing of "
            + ", ".join(sorted({i.urn for i in missed}))
            + ": its insertions would be set nowhere"
        )


def check_repeats(plan: WorkPlan) -> None:
    """Raise :class:`ConvertError` for a block decided a repeat whose first printing does not
    begin with its words (:func:`match.repeat_covers`): its transclusion would stand for words
    it does not hold, and the rest of the block would be written nowhere. The decisions
    (``match.decide_work``) keep no such record and decide such a block again; this is the
    check before anything is written."""
    first = first_printings(plan)
    bad: list[str] = []
    for leaf_path, items in plan.items.items():
        for item in items:
            if isinstance(item, TextBlock):
                record = plan.record(leaf_path, item)
                if record.kind == "repeat" and (
                    record.urn not in first
                    or not repeat_covers(item, first[record.urn])
                ):
                    bad.append(
                        f"{leaf_path} @{item.first_index}: {record.urn} ({len(item.phrases)} phrases)"
                    )
    if bad:
        raise ConvertError(
            "a repeat does not cover its block; its words after the first printing's "
            "would be in no file:\n" + "\n".join(bad)
        )


def later_headings(plan: WorkPlan, first: dict[str, TextBlock]) -> dict[int, Pair]:
    """The heading a later printing of a text (a repeat or variant, whose file is the first
    printing's) is printed under, where the first printing has no heading or another one: the
    place's label before its transclusion (Psalm 67 headed תהלים סז before the counting of the
    Omer, where its first printing, in Kiddush Levanah, ran on from the text before), by block
    ``id``. A heading the first printing shares is the text's own, in its file."""
    found: dict[int, Pair] = {}
    for leaf_path, items in plan.items.items():
        for item in items:
            if isinstance(item, TextBlock) and item.head is not None:
                record = plan.record(leaf_path, item)
                if record.kind not in ("repeat", "variant"):
                    continue
                printing = first.get(record.urn)
                if (
                    printing is None
                    or printing.head is None
                    or (
                        skeleton(plain_text(printing.head.he))
                        != skeleton(plain_text(item.head.he))
                    )
                ):
                    found[id(item)] = item.head
    return found


def build_project(plan: WorkPlan, lang: str, info: SourceInfo) -> ProjectFiles:
    work = plan.work
    out = ProjectFiles()
    children = children_by_parent(plan)
    titles = {n.path: n.titles[-1] for n in plan.source.nodes}
    titles.update({leaf.path: leaf.titles[-1] for leaf in plan.source.leaves})
    gates = {
        siddur_urn(plan.structure[leaf.path]): gate
        for leaf in plan.source.leaves
        if plan.structure.get(leaf.path)
        and (gate := plan.conditions.leaf_gate(work.key, leaf.path))
    }
    # (a leaf said inside another leaf's order is transcluded from there, not from its parent)
    places = leaf_places(plan)
    inside = {
        siddur_urn(plan.structure[entry.leaf])
        for entry in plan.conditions.inside
        if entry.work == work.key and plan.structure.get(entry.leaf)
    }
    for node in plan.source.nodes:
        place = plan.structure.get(node.path)
        if not place:
            continue
        urn = siddur_urn(place)
        body = node_body(
            urn,
            titles[node.path],
            [c for c in children.get(node.keys, []) if c not in inside],
            lang,
            gates,
        )
        title = titles[node.path][1 if lang == "he" else 0]
        out.add(
            file_stem(urn), document(document_header(work, lang, title), body, lang)
        )
    printings = text_printings(plan)
    opened = first_printing_rubrics(plan)
    first = first_printings(plan)
    transcluded = opening_transclusions(plan, printings, first)
    labels = later_headings(plan, first)
    later_by_text = later_printings(plan, transcluded, first)
    later = later_english_by_text(plan, first, later_by_text)
    # (a repeat's or variant's own name, by block; the opening of a larger text is not a block)
    later_blocks = {
        id(item)
        for leaf_path, leaf_items in plan.items.items()
        for item in leaf_items
        if isinstance(item, TextBlock)
        and plan.record(leaf_path, item).kind in ("repeat", "variant")
    }
    text_of_block = {
        id(item): plan.record(leaf_path, item).urn
        for leaf_path, leaf_items in plan.items.items()
        for item in leaf_items
        if isinstance(item, TextBlock)
    }
    # (a block's name as a printing of each text it prints: its own text's, and, for a later
    # printing of a text that opens with another, that other's)
    printing_names = {
        (urn, block_id): printing.name
        for urn, found in later_by_text.items()
        for block_id, printing in found
        if block_id in later_blocks or urn != text_of_block.get(block_id)
    }

    def printed_names(urn: str) -> list[str]:
        """The names of the text's printings a place declares: its variants, and the later
        printings with English of their own."""
        names = [v.name for v in printings.get(urn, ())]
        return names + [
            n for n in (later[urn].printings if urn in later else []) if n not in names
        ]

    for leaf in plan.source.leaves:
        place = plan.structure.get(leaf.path)
        if not place:
            continue
        items = plan.items[leaf.path]
        text_urns: dict[int, str] = {}
        declarations: dict[int, list[tuple[str, bool]]] = {}
        leading: dict[int, Pair] = {}
        written_here: set[str] = (
            set()
        )  # the texts whose files this leaf's printing writes
        for item in items:
            if not isinstance(item, TextBlock):
                continue
            record = plan.record(leaf.path, item)
            text_urns[id(item)] = record.urn
            variants = printings.get(record.urn, ())
            if names := printed_names(record.urn):
                # Which of the text's printings this place prints, and which it does not: its
                # variants, and the later printings whose English the file keeps.
                own = printing_names.get((record.urn, id(item)))
                declarations[id(item)] = [
                    (variant_urn(record.urn, name), name == own) for name in names
                ]
            opening = transcluded.get(record.urn)
            if opening is not None and (names := printed_names(opening[0])):
                # The text it opens with, transcluded in its file, is that text's first printing
                # -- or the printing inside this text, where the file keeps English of its own:
                # this block's, for a later printing of this text; the opening's, for its first.
                mine = printing_names.get(
                    (opening[0], id(item)), opening_name(record.urn)
                )
                declarations.setdefault(id(item), []).extend(
                    (variant_urn(opening[0], name), name == mine) for name in names
                )
            # Its condition rubric gates it here, unless the text's own file opens with it.
            pair = leading_condition(plan, item)
            if pair is not None and _norm(plain_text(pair.en)) != opened.get(
                record.urn
            ):
                leading[id(item)] = pair
            if record.kind in ("repeat", "variant"):
                continue
            if id(item) in leading:
                item = without_leading_condition(plan, item)
            numbers = record.phrases or list(range(1, len(item.phrases) + 1))
            notes = Notes(prefix="note")
            body = text_body(
                record.urn,
                item,
                numbers,
                lang,
                notes,
                tuple(variants),
                plan.verses.get((leaf.path, item.first_index)),
                plan.verse_lengths,
                plan.conditions.in_leaf(leaf.path),
                plan.clashes,
                transcluded.get(record.urn),
                plan.verse_texts,
                later.get(record.urn),
                pending_verses=plan.pending_verses.get(
                    (leaf.path, item.first_index), ()
                ),
            )
            written_here.add(record.urn)
            title = (
                record.incipit
                if lang == "he"
                else english_title(leaf, item, plan.titles.get(record.urn))
            )
            out.add(
                file_stem(record.urn, plan.clashes),
                document(document_header(work, lang, title), body, lang, notes),
            )
        check_insertions(plan.conditions, leaf.path, written_here)
        urn = siddur_urn(place)
        title = titles[leaf.path][1 if lang == "he" else 0]
        if leaf.path in plan.borrowed:
            # (what Sefaria gives of it is set aside: the leaf is the other project's texts)
            notes = Notes(prefix="note")
            body = borrowed_body(
                urn,
                titles[leaf.path],
                plan.borrowed[leaf.path],
                lang,
                plan.conditions.text_gates(work.key, urn),
            )
            out.add(
                file_stem(urn),
                document(document_header(work, lang, title), body, lang, notes),
            )
            continue
        inserted = [
            Inserted(places[entry.leaf][k], entry.when, part)
            for entry in plan.conditions.inside_into(work.key, leaf.path)
            for k, part in enumerate(entry.parts)
        ]
        # (a leaf said inside another leaf's order is written in parts, each a place of its own)
        entry = plan.conditions.inside_leaf(work.key, leaf.path)
        parts = (
            split_items(items, entry, plan.conditions) if entry is not None else [items]
        )
        for part_urn, part_items in zip(places[leaf.path], parts):
            notes = Notes(prefix="note")
            body = leaf_body(
                part_urn,
                titles[leaf.path],
                part_items,
                text_urns,
                lang,
                notes,
                declarations,
                plan.conditions.in_leaf(leaf.path),
                leading,
                plan.conditions.text_gates(work.key, urn),
                labels,
                inserted,
                heading=part_urn == urn,
                printed=set(first),
            )
            out.add(
                file_stem(part_urn),
                document(document_header(work, lang, title), body, lang, notes),
            )
    out.add(
        "index",
        document(
            index_header(work, lang, info),
            index_body(work, children.get((), []), lang, gates),
            lang,
        ),
    )
    return out


def leaf_places(plan: WorkPlan) -> dict[str, list[str]]:
    """The ``siddur:`` URN of each placed leaf's place file -- or, for a leaf said inside another
    leaf's order (``conditions.yaml`` inside), of each of its parts' places, in order."""
    found: dict[str, list[str]] = {}
    for leaf in plan.source.leaves:
        place = plan.structure.get(leaf.path)
        if not place:
            continue
        entry = plan.conditions.inside_leaf(plan.work.key, leaf.path)
        if entry is None:
            found[leaf.path] = [siddur_urn(place)]
        else:
            found[leaf.path] = [siddur_urn(part.place or place) for part in entry.parts]
    return found


def split_items(
    items: list[Item], entry: Inside, conditions: Conditions | None = None
) -> list[list[Item]]:
    """A leaf's items divided into the parts said inside another leaf's order: each part from
    the rubric that opens it (``InsidePart.opens``), the first from the leaf's start. The rubric
    that opens a part must stand among the leaf's rubrics between texts. The leaf's paratext
    (``conditions`` paratext: the essay opening the Birkas Kohanim section) goes with the part at
    the leaf's own place, under the leaf's heading, wherever the leaf prints it -- not inside the
    repetition where the first part is said."""
    parts = _split_items(items, entry)
    own = next((k for k, part in enumerate(entry.parts) if part.place is None), None)
    if conditions is None or own is None:
        return parts
    paratext: list[Pair] = []
    for k, part in enumerate(parts):
        if k == own:
            continue
        kept: list[Item] = []
        for item in part:
            if isinstance(item, Rubric):
                essays = [
                    pair
                    for pair in item.pairs
                    if conditions.is_paratext(plain_text(pair.en))
                ]
                paratext.extend(essays)
                rest = [pair for pair in item.pairs if pair not in essays]
                if rest:
                    kept.append(Rubric(rest))
            else:
                kept.append(item)
        parts[k] = kept
    if paratext:
        parts[own] = [Rubric(paratext), *parts[own]]
    return parts


def _split_items(items: list[Item], entry: Inside) -> list[list[Item]]:
    parts: list[list[Item]] = [[]]
    for item in items:
        if isinstance(item, Rubric):
            pairs = list(item.pairs)
            while pairs:
                k = len(parts)
                if k < len(entry.parts):
                    pattern = entry.parts[k].opens
                    at = next(
                        (
                            j
                            for j, pair in enumerate(pairs)
                            if pattern.search(" ".join(plain_text(pair.en).split()))
                        ),
                        None,
                    )
                    if at is not None:
                        if at:
                            parts[-1].append(Rubric(pairs[:at]))
                        parts.append([])
                        pairs = pairs[at:]
                        # (the opening rubric itself begins the new part)
                        parts[-1].append(Rubric([pairs[0]]))
                        pairs = pairs[1:]
                        continue
                parts[-1].append(Rubric(pairs))
                pairs = []
        else:
            parts[-1].append(item)
    if len(parts) != len(entry.parts):
        raise ConditionsError(
            f"{entry.leaf}: {len(parts)} part(s) found where inside names {len(entry.parts)}: "
            "a rubric that opens a part is not among the leaf's rubrics"
        )
    return parts


def check_asterisks(files: ProjectFiles, conditions: Conditions, project: str) -> None:
    """Raise :class:`ConvertError` for an asterisk in a file about to be written, unless the
    table keeps it (``kept_asterisks``): the book's asterisks mark where to continue and what a
    note refers to, which the files' conditionals and anchored notes do instead."""
    found = [
        f"{project}/{stem}.xml: {line.strip()[:100]}"
        for stem, xml in files.files.items()
        for line in xml.splitlines()
        if "*" in line and not conditions.keeps_asterisk(line)
    ]
    if found:
        raise ConvertError(
            "an asterisk survives in a file (strip it in the conversion, or list the line in "
            "conditions.yaml kept_asterisks):\n" + "\n".join(found)
        )


def source_info(work: Work, directory: Path) -> SourceInfo:
    manifest = load_manifest(directory)
    if not manifest:
        raise ConvertError(f"{directory}: no manifest; run the download first")
    files = manifest["files"]
    for name in [f"{lang}.json" for lang in LANGUAGES] + [
        f"{lang}_supplement.json" for lang in work.supplements
    ]:
        licence = files[name].get("license")
        lang = name.removesuffix(".json")
        if licence != "CC-BY":
            # works.yaml records CC BY 3.0 for Sefaria's "CC-BY"; anything else needs a decision.
            raise ConvertError(
                f"{work.key}: the {lang} version is licensed {licence!r}, not CC-BY; decide whether it "
                "can still be imported, and record the licence in works.yaml, before converting"
            )
    return SourceInfo(
        last_export=manifest["last_export"],
        version_url={
            lang: f"https://www.sefaria.org/{work.schema_file_title}"
            for lang in LANGUAGES
        },
        md5={lang: files[f"{lang}.json"]["md5Hash"] for lang in LANGUAGES},
        supplement_md5={
            lang: files[f"{lang}_supplement.json"]["md5Hash"]
            for lang in work.supplements
        },
    )


#: The elements whose whitespace the written files keep however they are filled: a paragraph
#: of phrases every one of which is in small type (``<tei:hi rend="small">``) has no text of its
#: own, and the pretty-printer would otherwise drop the newline between them and run the words
#: of two phrases together.
MIXED_CONTENT = ("p", "head", "note", "label")


def write_project(files: ProjectFiles, project_dir: Path) -> list[Path]:
    """Write a project's files, with every name of God marked by the shared marker."""
    project_dir.mkdir(parents=True, exist_ok=True)
    for stem, xml in files.files.items():
        validate_and_write(
            mark_divine_names_in_text(xml, project=project_dir.name),
            stem,
            project_dir,
            keep_blank_text_in=MIXED_CONTENT,
        )
    return prune_stale_files(project_dir, set(files.files))


def check_phrase_paths(
    records: dict[tuple[str, str, int], TextRecord],
    clashes: Collection[str] = frozenset(),
) -> None:
    """A ``metsudah:`` path names one text. A path the registry has in two namespaces is named
    apart (``phrases.text_path``); one that is not -- a text minted this run beside another
    namespace's -- would share its phrases' URNs."""
    by_path: dict[str, set[str]] = {}
    for record in records.values():
        by_path.setdefault(text_path(record.urn, clashes), set()).add(record.urn)
    clashes = {p: sorted(u) for p, u in by_path.items() if len(u) > 1}
    if clashes:
        raise ConvertError(
            "texts that would share metsudah: phrase URNs: "
            + "; ".join(f"{p}: {', '.join(u)}" for p, u in sorted(clashes.items()))
        )


def registry_lines(plan: WorkPlan, existing: set[str]) -> list[dict[str, object]]:
    """Registry records for the new URNs a plan uses: minted texts and ``siddur:`` places
    (with any parent place not yet registered)."""
    lines: list[dict[str, object]] = []
    seen = set(existing)
    titles = {n.path: n.titles[-1] for n in plan.source.nodes}
    titles.update({leaf.path: leaf.titles[-1] for leaf in plan.source.leaves})

    def add(line: dict[str, object]) -> None:
        if line["urn"] not in seen:
            seen.add(str(line["urn"]))
            lines.append(line)

    inside = [
        part.place
        for entry in plan.conditions.inside
        if entry.work == plan.work.key
        for part in entry.parts
        if part.place
    ]
    for path, place in [*plan.structure.items(), *((None, place) for place in inside)]:
        if not place:
            continue
        parts = place.split("/")
        for depth in range(1, len(parts)):
            add(
                {
                    "urn": siddur_urn("/".join(parts[:depth])),
                    "status": "canonical",
                    **(
                        {"parent": siddur_urn("/".join(parts[: depth - 1]))}
                        if depth > 1
                        else {}
                    ),
                    "label_en": " / ".join(parts[:depth]).replace("_", " "),
                }
            )
        en, he = titles.get(path, (" / ".join(parts).replace("_", " "), ""))
        line: dict[str, object] = {"urn": siddur_urn(place), "status": "canonical"}
        if len(parts) > 1:
            line["parent"] = siddur_urn("/".join(parts[:-1]))
        line["label_en"] = en
        if he:
            line["label_he"] = he
        add(line)
    for record in plan.decisions.records.values():
        if record.work != plan.work.key or record.kind != "new":
            continue
        add(
            {
                "urn": record.urn,
                "status": "canonical",
                "label_he": record.incipit,
                "label_en": record.urn.rsplit(":", 1)[-1].replace("_", " "),
            }
        )
    return lines


def register(lines: list[dict[str, object]], registry_directory: Path) -> int:
    for line in lines:
        namespace = str(line["urn"])[len(TEXT_PREFIX) :].split(":", 1)[0]
        with (registry_directory / f"{namespace}.jsonl").open(
            "a", encoding="utf-8"
        ) as handle:
            handle.write(json.dumps(line, ensure_ascii=False) + "\n")
    return len(lines)


def report(
    plan: WorkPlan,
    written: dict[str, int],
    pruned: dict[str, list[Path]],
    coverage: Coverage | None = None,
) -> str:
    lines = [f"# Sefaria import: {plan.work.key}", ""]
    for lang, count in written.items():
        lines.append(
            f"- {plan.work.projects[lang]}: {count} files written, "
            f"{len(pruned[lang])} stale removed"
        )
    if coverage is not None:
        lines += [
            "",
            f"## Words of the source in no file ({len(coverage.missing)} runs)",
            "",
            f"Every Hebrew and English segment of each placed leaf ({coverage.checked['he']} Hebrew, "
            f"{coverage.checked['en']} English) was looked for in the text reachable from the leaf's "
            "place file. A run listed here is an error.",
            "",
        ]
        lines += [f"- {m.describe()}" for m in coverage.missing]
        lines += [
            f"- {leaf}: transclusion target(s) found in no project: {', '.join(sorted(set(urns)))}"
            for leaf, urns in sorted(coverage.unresolved.items())
        ]
        lines += [
            "",
            f"## Words the files transform rather than keep ({len(coverage.transformed)} runs)",
            "",
            "[wording] A condition rubric a later printing prints before a shared phrase, saying what the "
            "first printing's says there (the same entry of conditions.yaml), is not written: the first "
            "printing's gates that phrase in the shared file, in its own words. [navigation] A rubric that "
            'says where to continue ("continue at the asterisk") is not written: its conditional does that. '
            "Not errors. A later printing's other English is kept, conditional on the printing; a later "
            "printing's condition rubric that says something else is its label inside the conditional's note.",
            "",
        ]
        lines += [f"- {m.describe()}" for m in coverage.transformed]
    trailing = [a for a in plan.alignments if a.policy == "trailing"]
    lines += ["", f"## Leaves aligned by the trailing rule ({len(trailing)})", ""]
    for a in trailing:
        lines.append(
            f"- {a.leaf.path}: {len(a.leaf.he)} Hebrew, {len(a.leaf.en)} English"
        )
    lines += ["", f"## URNs decided this run ({len(plan.decisions.decided)})", ""]
    for r in plan.decisions.decided:
        lines.append(
            f"- `{r.kind}` {r.leaf} @{r.block}: `{r.urn}` — {r.incipit} — {'; '.join(r.evidence)}"
        )
    lines += ["", f"## Decisions that lapsed ({len(plan.decisions.lapsed)})", ""]
    for r in plan.decisions.lapsed:
        lines.append(f"- {r.leaf} @{r.block}: was `{r.urn}`")
    matched, unmatched = condition_rubrics(plan)
    lines += [
        "",
        f"## Condition rubrics ({sum(matched.values())} printed, {len(matched)} kinds)",
        "",
    ]
    lines += [f"- {n}× {text}" for text, n in sorted(matched.items())]
    lines += [
        "",
        f"## Rubrics that read like conditions, not in conditions.yaml ({len(unmatched)})",
        "",
        "Each stays an instruction. Add the ones that say when a passage is said to conditions.yaml.",
        "",
    ]
    lines += [f"- {n}× {text}" for text, n in sorted(unmatched.items())]
    return "\n".join(lines) + "\n"


#: How a rubric that says when the passage after it is said begins.
CONDITION_LIKE = re.compile(
    r"^\(?\*?(On |During |From |When |If there |Between |In a leap |After |A woman |"
    r"A man |Tachanun is |The following (\w+ )*(is|are) (said|recited|added|omitted) "
    r"(on|during|only|in|when))"
)


def condition_rubrics(plan: WorkPlan) -> tuple[dict[str, int], dict[str, int]]:
    """The book's English rubrics the conditions table matches, and those that read like a
    condition but it does not: text -> how often printed."""
    matched: dict[str, int] = {}
    unmatched: dict[str, int] = {}
    for alignment in plan.alignments:
        for pair in alignment.pairs:
            if pair.he_kind is not HebrewKind.EMPTY:
                continue
            text = " ".join(plain_text(pair.en).split())
            if not text:
                continue
            if plan.conditions.for_rubric(text) is not None:
                matched[text[:120]] = matched.get(text[:120], 0) + 1
            elif CONDITION_LIKE.match(text) and not plan.conditions.is_directive(text):
                unmatched[text[:120]] = unmatched.get(text[:120], 0) + 1
    for leaf, items in plan.items.items():
        for text in passage_ending_rubrics(items, plan.conditions.in_leaf(leaf)):
            unmatched[text[:120]] = unmatched.get(text[:120], 0) + 1
    return matched, unmatched


def passage_ending_rubrics(items: Sequence[Item], conditions: Conditions) -> list[str]:
    """The English rubrics inside a leaf's texts that end a condition rubric's passage early --
    a rubric the table holds as neither a condition nor a directive, after a condition rubric (or
    a paragraph's label) and the phrases it governs, with more of the text's phrases after it.
    The label's conditional closes at such a rubric, so what follows is said unconditionally;
    where the book means it otherwise (the Chazzan's fast-day seal of Aneinu, "The Chazzan,
    however, concludes:"), the rubric is a condition rubric the table wants. Each is reviewed:
    into ``rubrics`` when it says when the words after it are said, into ``directives`` when it
    does not."""
    from opensiddur.importer.sefaria.tei_builder import rubric_condition

    found: list[str] = []
    for item in items:
        if not isinstance(item, TextBlock):
            continue
        governed = 0  # phrases since a condition opened a passage
        open_passage = False
        through: tuple[
            str, ...
        ] = ()  # the words the passage runs through (``through``), if any
        seen: list[str] = []
        for k, pair in enumerate(item.pairs):
            if is_phrase(pair):
                governed += open_passage
                seen.extend(words(plain_text(pair.he)))
                if through and tuple(seen[-len(through) :]) == through:
                    open_passage, through = False, ()
                continue
            if pair.he_kind is not HebrewKind.EMPTY and not pair.paragraph_label:
                continue
            text = " ".join(plain_text(pair.en).split())
            condition = rubric_condition(conditions, pair)
            if condition is not None or pair.paragraph_label:
                open_passage, governed, seen = True, 0, []
                through = tuple(getattr(condition, "through", ()) or ())
                continue
            if through:
                continue  # (inside a passage that runs through its last words: not ended here)
            if (
                open_passage
                and governed
                and text
                and not conditions.is_directive(text)
                and any(is_phrase(p) for p in item.pairs[k + 1 :])
            ):
                found.append(text)
            open_passage, governed = False, 0
    return found


def plan_for(
    work: Work,
    *,
    sourcetexts_root: Path | None = None,
    project_directory: Path = PROJECT_DIRECTORY,
    registry_directory: Path = REGISTRY_DIRECTORY,
    urns_path: Path = URNS_PATH,
    index: IncipitIndex | None = None,
    structure_path: Path | None = None,
    decisions_path: Path | None = None,
    spellings: Spellings | None = None,
    works: dict[str, Work] | None = None,
    equivalents_path: Path | None = None,
    conditions_path: Path | None = None,
    corrections_path: Path | None = None,
) -> WorkPlan:
    """Everything decided about a work, as :func:`convert_work` decides it, writing nothing: the
    records as decided are in the plan, not in ``urns_path``."""
    directory = work.data_directory(sourcetexts_root)
    source = load_work_source(directory)
    records = load_records(urns_path)
    taken = registry_urns(registry_directory) | {r.urn for r in records.values()}
    own = {project_directory / work.projects[lang] for lang in LANGUAGES}
    excluded = excluded_projects(project_directory)
    # The Hebrew projects of the other Sefaria works, whose texts and phrases this one shares:
    # unlike the importer's other output, they are matched against, so that a text another
    # volume minted is found again rather than minted twice.
    hebrew_projects = {
        w.projects["he"]
        for w in (load_works() if works is None else works).values()
        if w.key != work.key
    }
    other_volumes = sorted(d for d in excluded if d.name in hebrew_projects)
    if index is None:
        index = load_incipit_index(
            INCIPIT_CACHE, project_directory, (excluded - set(other_volumes)) | own
        )
    plan = plan_work(
        work,
        source,
        index=index,
        records=records,
        taken=taken,
        phrases=recorded_phrases(other_volumes),
        structure_path=structure_path,
        decisions_path=decisions_path,
        spellings=spellings,
        equivalents_path=equivalents_path,
        registered=registry_urns(registry_directory),
        conditions_path=conditions_path,
        corrections_path=corrections_path,
        own_phrases=recorded_phrases(
            [project_directory / work.projects["he"]]
            if (project_directory / work.projects["he"]).exists()
            else []
        ),
    )
    check_phrase_paths(
        {
            k: r
            for k, r in plan.decisions.records.items()
            if r.kind in ("existing", "new") and r.work == work.key
        },
        plan.clashes,
    )
    return plan


def convert_work(
    work: Work,
    *,
    sourcetexts_root: Path | None = None,
    project_directory: Path = PROJECT_DIRECTORY,
    registry_directory: Path = REGISTRY_DIRECTORY,
    urns_path: Path = URNS_PATH,
    do_register: bool = False,
    index: IncipitIndex | None = None,
    output_directory: Path = OUTPUT_DIRECTORY,
    structure_path: Path | None = None,
    decisions_path: Path | None = None,
    spellings: Spellings | None = None,
    works: dict[str, Work] | None = None,
    equivalents_path: Path | None = None,
    conditions_path: Path | None = None,
    corrections_path: Path | None = None,
) -> WorkPlan:
    """Decide and write a work's two projects, record the decisions, and check that every word
    of the source is in a file reachable from its leaf's place (``coverage.check_plan``): words
    in no file are a :class:`CoverageError`, after the files, the records and the report (which
    lists them) are written, so that the run fails rather than the loss going unnoticed."""
    directory = work.data_directory(sourcetexts_root)
    info = source_info(work, directory)
    plan = plan_for(
        work,
        sourcetexts_root=sourcetexts_root,
        project_directory=project_directory,
        registry_directory=registry_directory,
        urns_path=urns_path,
        index=index,
        structure_path=structure_path,
        decisions_path=decisions_path,
        spellings=spellings,
        works=works,
        equivalents_path=equivalents_path,
        conditions_path=conditions_path,
        corrections_path=corrections_path,
    )
    check_repeats(plan)
    written: dict[str, int] = {}
    pruned: dict[str, list[Path]] = {}
    for lang in LANGUAGES:
        files = build_project(plan, lang, info)
        check_asterisks(files, plan.conditions, work.projects[lang])
        check_scripture_ranges(files, work.projects[lang])
        pruned[lang] = write_project(files, project_directory / work.projects[lang])
        written[lang] = len(files.files)
    save_records(plan.decisions.records, urns_path)
    lines = registry_lines(plan, registry_urns(registry_directory))
    if do_register:
        register(lines, registry_directory)
    elif lines:
        logger.warning(
            "%d URN(s) are not registered; rerun with --register", len(lines)
        )
    coverage = check_plan(plan, project_directory)
    output_directory.mkdir(parents=True, exist_ok=True)
    (output_directory / f"sefaria_{work.key}_report.md").write_text(
        report(plan, written, pruned, coverage), encoding="utf-8"
    )
    if coverage.missing or coverage.unresolved:
        raise CoverageError(
            f"{work.key}: words of the source are in no file reachable from their leaf's place "
            f"({len(coverage.missing)} run(s)):\n" + coverage.report(transformed=False)
        )
    return plan


class LeafNameError(ValueError):
    """An entry in the curated tables names a leaf that no work has."""


def unknown_leaves(
    equivalents: Equivalents, conditions: Conditions, leaves: Collection[str]
) -> list[str]:
    """The leaf names in the curated tables that are no work's leaf: a choice or join may name a
    section (the leaves under it), anything else a leaf. An entry naming a leaf the importer does
    not call so (Sefaria's key ``Korbanot (Israel)`` is the leaf ``(Israel:) Korbanot``) would
    otherwise never apply, and say nothing."""
    known = set(leaves)
    sections = {
        path.rsplit(PATH_SEPARATOR, k)[0]
        for path in known
        for k in range(1, path.count(PATH_SEPARATOR) + 1)
    }
    exact = {b.leaf for b in equivalents.borrowed} | conditions.named_leaves()
    return sorted(
        {
            name
            for name in equivalents.scopes()
            if name not in known and name not in sections
        }
        | {name for name in exact if name not in known}
    )


def check_leaf_names(
    works: Collection[Work],
    sourcetexts_root: Path | None = None,
    equivalents_path: Path | None = None,
    conditions_path: Path | None = None,
) -> None:
    """Raise :class:`LeafNameError` for a leaf name in the curated tables that no work has. Not
    checked unless every work's source is downloaded: a missing one's leaves would all be unknown."""
    leaves: set[str] = set()
    for work in works:
        directory = work.data_directory(sourcetexts_root)
        if not directory.is_dir():
            logger.warning(
                "%s is not downloaded; the curated tables' leaf names are not checked",
                work.key,
            )
            return
        leaves |= {leaf.path for leaf in load_work_source(directory).leaves}
    unknown = unknown_leaves(
        load_equivalents(equivalents_path) if equivalents_path else load_equivalents(),
        load_conditions(conditions_path) if conditions_path else load_conditions(),
        leaves,
    )
    if unknown:
        raise LeafNameError(
            "leaf names in the curated tables that no work has:\n" + "\n".join(unknown)
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--work",
        action="append",
        help="a key from works.yaml; repeatable. Default: all",
    )
    parser.add_argument("--sourcetexts-root", type=Path, default=None)
    parser.add_argument("--project-directory", type=Path, default=PROJECT_DIRECTORY)
    parser.add_argument(
        "--register", action="store_true", help="add new URNs to specs/urn_registry/"
    )
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    check_leaf_names(load_works().values(), args.sourcetexts_root)
    for work in select_works(args.work):
        plan = convert_work(
            work,
            sourcetexts_root=args.sourcetexts_root,
            project_directory=args.project_directory,
            do_register=args.register,
        )
        kinds = {
            k: sum(1 for r in plan.decisions.decided if r.kind == k)
            for k in ("existing", "new", "repeat", "variant")
        }
        print(
            f"{work.key}: {len(plan.decisions.decided)} text(s) decided this run {kinds}; "
            f"{len(plan.decisions.lapsed)} lapsed; report in "
            f"{OUTPUT_DIRECTORY / f'sefaria_{work.key}_report.md'}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
