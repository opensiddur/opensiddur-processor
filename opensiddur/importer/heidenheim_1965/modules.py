"""The ``modules`` stage of a Heidenheim–Marmorstein volume: build the modules of
its readings.json.

readings.json uses the first-day readings schema (units → segments →
fragments). Each unit goes through the shared unit pipeline with its volume's
header, then is given the volume's page conventions and the module conventions
its stem is listed under. What a volume adds (its projects and header, the
files its other stages own, documents that are not units, further witness
renderers) is its :class:`Stage`. The stage writes modules only: never a spine,
an index, an expanded entry or a settings file.

``--check`` writes nothing. It compares each generated module with the
committed project file and reports the ones that differ. Every written module
goes through the shared divine-name marker (issue #391), so the comparison is
exact: a module that differs only in its ``j:divineName`` markup is reported
apart (``divine-names``), but it still differs. Such a difference means that the
committed file or the marker is wrong. Fix the marker's rules rather than
change the recipes.
"""

import argparse
import json
import re
import sys
from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from lxml import etree

from opensiddur.common.constants import PROJECT_DIRECTORY, SOURCETEXTS_ROOT
from opensiddur.importer.heidenheim_1965.canonical_corrections import (
    apply_bound_corrections,
)
from opensiddur.importer.heidenheim_1965.canonical_printings import (
    apply as apply_canonical_printings,
)
from opensiddur.importer.heidenheim_1965.canonical_printings import (
    guards as printing_guards,
)
from opensiddur.importer.heidenheim_1965.realizations import (
    caller_declarations,
    prepare_documents,
    validate_generated,
    validate_occurrences,
)
from opensiddur.importer.heidenheim_1965.text_urns import renamed
from opensiddur.importer.heidenheim_1965.units import (
    ROLE_LABELS,
    SPEAKER_ROLES,
    in_place_unit,
    note_parts,
    place_printing_breaks,
    placed_content,
    printed_wording,
    printing_pages,
    printing_turns,
    unit_document,
    words,
)
from opensiddur.importer.heidenheim_1965.volume import Volume
from opensiddur.importer.scan import roundtrip
from opensiddur.importer.scan.authoring import (
    ROLE,
    TEI,
    XML,
    WouldChangeExisting,
    apply_corrections,
    apply_editorial_notes,
    conditional,
    element,
    page_break,
    source_pointer,
    tei_document,
    write_documents,
)
from opensiddur.importer.util.internet_archive import page_image_url
from opensiddur.importer.util.validation import validate

#: The module conventions a unit can have, as lists of stems in readings.json's
#: ``module_conventions``:
#:
#: - ``notes_after_reference``: open a segment with its reference milestone, then
#:   its notes (day one puts the notes first);
#: - ``subverse_quotation_scope``: wrap each sub-verse quotation segment in
#:   seg[@type="quotation"];
#: - ``excerpt_witness``: present the module as the evening excerpts of scans 5–24 are
#:   presented (`excerpt_presentation`), without this volume's repeated page
#:   context or joined chapters;
#: - ``source_witness``: present the module as the morning witnesses of scans 25–45
#:   are presented (`witness_document`): an opening page, and the page a selectable
#:   range begins on after its milestone, without this volume's repeated page
#:   context or joined chapters.
#:
#: A volume's `Stage` may add witness conventions of its own.
#: Unit-level module features that find their places in a unit's words, so that a
#: unit with a canonical home (whose words are in the home) cannot use them.
HOMELESS_FEATURES = (
    "role_labels",
    "inline_anchors",
    "inline_speakers",
    "draft_embedded_day_labels",
    "apparatus_note",
    "instruction_only",
)

MODULE_CONVENTIONS = (
    "notes_after_reference",
    "subverse_quotation_scope",
    "excerpt_witness",
    "source_witness",
)

_PB = f"{{{TEI}}}pb"
_MILESTONE = f"{{{TEI}}}milestone"
_NOTE = f"{{{TEI}}}note"
_BLOCKS = {f"{{{TEI}}}p", f"{{{TEI}}}l"}


def folios(book, page_records=()):
    """Printed page of each scan, from ``pages.json`` and the batch page records
    (``page_records``: paths under ``book`` of records pages.json leaves out)."""
    result = {}
    if (book / "pages.json").exists():
        pages = json.loads((book / "pages.json").read_text(encoding="utf-8"))["pages"]
        result = {
            page["scan_page"]: page["printed_page"]
            for page in pages
            if page["printed_page"] is not None
        }
    for name in page_records:
        path = book / name
        if not path.exists():
            continue
        records = json.loads(path.read_text(encoding="utf-8"))
        for record in records.values() if isinstance(records, dict) else records:
            scan, page = record["scan_page"], record["printed_page"]
            if result.setdefault(scan, page) != page:
                raise ValueError(f"Scan {scan}: printed page {page} or {result[scan]}")
    return result


def header_factory(edition, source_bibl):
    """A first-day ``document_factory`` that writes a volume's module header: its
    ``edition`` statement and a pointer to the ``source_bibl`` of its index."""

    def document(lang, project, title, urn, *, index=False):
        if index:
            raise ValueError("Module headers do not describe an index")
        root, source = tei_document(lang, project, urn, title, edition)
        source_pointer(source, f"/{project}/index#{source_bibl}")
        return root, element(element(root, "text"), "body")

    return document


def _no_paths(source, project_directory):
    return set()


@dataclass(frozen=True)
class Stage:
    """What one volume's ``modules`` stage needs besides its readings.

    - ``book``: its directory in sourcetexts/sources;
    - ``volume``: its scan, projects and module header;
    - ``excerpt_edition``: the edition statement of an ``excerpt_witness`` module;
    - ``translation_settings``: settings files (under settings/) that must take
      their English only from the volume's English project when the readings guard
      or withhold translations;
    - ``owned_paths(source, project_directory)``: the files another stage of the
      volume writes, which no module may overwrite;
    - ``extra_documents(source, project_directory, readings)``: (path, root) the
      stage writes besides its units (day two's reprinted first-day modules);
    - ``witnesses``: further witness conventions, each a name and a renderer
      ``(context, lang) -> root`` that presents a unit by itself alone.

    The ``assembly`` stage (:mod:`.assembly`) also reads:

    - ``page_records``: batch records (paths under the book) giving the printed
      pages pages.json leaves out (`folios`);
    - ``index_document(lang, source)``: the root of the volume's index with its
      front matter, for a spine that is the index;
    - ``placed_documents(source, project_directory, readings, folios)``: (path,
      root) of the first-day texts the volume prints in place, without a module.

    Both stages apply ``rename(documents)``, when given, to what they write: the
    volume's own table of text URNs for the old addresses its readings keep (Yom
    Kippur eve's ``text_urns.tsv``).
    """

    book: str
    volume: Volume
    excerpt_edition: str = ""
    translation_settings: tuple = ()
    owned_paths: Callable = _no_paths
    extra_documents: Callable | None = None
    witnesses: tuple = field(default_factory=tuple)
    page_records: tuple = ()
    index_document: Callable | None = None
    placed_documents: Callable | None = None
    rename: Callable | None = None

    @property
    def identifier(self):
        return self.volume.identifier

    @property
    def projects(self):
        return self.volume.projects

    @property
    def expanded(self):
        return self.volume.expanded

    @property
    def conventions(self):
        return MODULE_CONVENTIONS + tuple(name for name, _ in self.witnesses)

    @property
    def witness_conventions(self):
        return ("source_witness", *(name for name, _ in self.witnesses))


def notes_after_reference(root, keep=frozenset()):
    """Move each reference milestone in front of the notes that open its segment.

    Milestones whose corresp is in ``keep`` stay after their notes.
    """
    for milestone in list(root.find(f"{{{TEI}}}text").iter(_MILESTONE)):
        if not milestone.get("corresp") or milestone.get("corresp") in keep:
            continue
        first = None
        previous = milestone.getprevious()
        while (
            previous is not None
            and previous.tag == _NOTE
            and not (previous.tail or "").strip()
        ):
            first, previous = previous, previous.getprevious()
        if first is None:
            continue
        # The milestone takes the (blank) tail of the last note; the last note
        # takes the milestone's, so the words after it stay where they were.
        last = milestone.getprevious()
        last.tail, milestone.tail = milestone.tail, last.tail
        first.addprevious(milestone)


def _is_whole_chapter(milestone):
    """A chapter milestone that names a whole Biblical chapter, not a quotation's context."""
    corresp = milestone.get("corresp", "")
    return (
        milestone.get("unit") == "chapter"
        and ":bible:" in corresp
        and corresp.rsplit(":", 1)[-1].count("/") == 1
    )


def page_context_breaks(root, inner_parts=frozenset()):
    """Repeat the current page after every reference milestone that starts a unit.

    A transclusion of a milestone range then opens with the page its words are
    on. A milestone already followed by a page break keeps that one, and a whole
    chapter gets none: its first verse carries it, as an inline quotation's verse
    leaves it to the named part (``inner_parts``) that follows it.
    """
    body = root.find(f"{{{TEI}}}text/{{{TEI}}}body")
    current = None
    for node in list(body.iter(_PB, _MILESTONE)):
        if node.tag == _PB:
            current = node
            continue
        if current is None or not node.get("corresp") or _is_whole_chapter(node):
            continue
        following = node.getnext()
        if following is not None and following.tag == _PB and not node.tail:
            continue
        if (
            following is not None
            and following.tag == _MILESTONE
            and following.get("corresp") in inner_parts
            and not node.tail
        ):
            continue
        repeated = deepcopy(current)
        # The repeated page starts the unit; only the original falls inside a word.
        repeated.attrib.pop("break", None)
        # It restates the current page: a page indicator, not a page start.
        repeated.set("type", "context")
        repeated.tail = node.tail
        node.tail = None
        node.addnext(repeated)


def _remove(node):
    """Remove ``node``, keeping its tail where it was."""
    parent, previous = node.getparent(), node.getprevious()
    if previous is not None:
        previous.tail = (previous.tail or "") + (node.tail or "")
    else:
        parent.text = (parent.text or "") + (node.tail or "")
    parent.remove(node)


def _next_milestone(milestone):
    """The milestone right after ``milestone`` with no words between them, if any.

    That is its next sibling, or, when it ends its block, the first child of the
    next block of the same kind.
    """
    if (milestone.tail or "").strip():
        return None
    following = milestone.getnext()
    if following is not None:
        return following if following.tag == _MILESTONE else None
    block = milestone.getparent()
    following = block.getnext()
    if (
        block.tag not in _BLOCKS
        or following is None
        or following.tag != block.tag
        or (following.text or "").strip()
        or not len(following)
    ):
        return None
    return following[0] if following[0].tag == _MILESTONE else None


def join_chapters(root):
    """Keep one chapter milestone open across consecutive quotations of the same chapter.

    Day one closes a quotation's chapter at its end and opens it again for the
    next; this volume keeps it open until the chapter changes. The page
    repeated after the removed opening stays.
    """
    body = root.find(f"{{{TEI}}}text/{{{TEI}}}body")
    open_chapter = None
    for milestone in list(body.iter(_MILESTONE)):
        if milestone.get("unit") != "chapter" or milestone.getparent() is None:
            continue
        if milestone.get("corresp"):
            open_chapter = milestone.get("corresp")
            continue
        start = _next_milestone(milestone)
        if (
            start is not None
            and start.get("unit") == "chapter"
            and start.get("corresp") == open_chapter
        ):
            _remove(milestone)
            _remove(start)


def instruction_paragraphs(root, lang):
    """Make each paragraph of an instruction-only unit one instruction note."""
    div = root.find(f"{{{TEI}}}text/{{{TEI}}}body/{{{TEI}}}div")
    for paragraph in div.iter(f"{{{TEI}}}p"):
        note = etree.Element(_NOTE, type="instruction")
        note.set(XML + "lang", lang)
        note.text, paragraph.text = paragraph.text, None
        for child in list(paragraph):
            note.append(child)
        paragraph.append(note)


def excerpt_presentation(root, stage):
    """Present a module as the evening excerpts of scans 5–24 are presented.

    The excerpt edition statement; medium-sized page images; no facsimile on the
    module's division; every source span carries the facsimile of the page it
    begins on; a milestone's attributes in the order unit, n, corresp.
    """
    root.find(
        f"{{{TEI}}}teiHeader/{{{TEI}}}fileDesc/{{{TEI}}}editionStmt/{{{TEI}}}edition"
    ).text = stage.excerpt_edition
    body = root.find(f"{{{TEI}}}text/{{{TEI}}}body")
    for div in body.iter(f"{{{TEI}}}div"):
        div.attrib.pop("facs", None)
    facs = None
    for node in body.iter(_PB, f"{{{TEI}}}seg", _MILESTONE):
        if node.tag == _PB:
            leaf = re.fullmatch(r".*/page/n(\d+)\.jpg", node.get("facs", ""))
            if not leaf:
                raise ValueError(f"Unexpected page image: {node.get('facs')}")
            facs = page_image_url(stage.identifier, int(leaf.group(1)), size="medium")
            node.set("facs", facs)
        elif node.tag == _MILESTONE:
            _reorder(node, ("unit", "n", "corresp"))
        elif node.get("source"):
            if facs is None:
                raise ValueError("A source span needs a page before it")
            node.set("facs", facs)
            _reorder(node, ("source", "facs"))


def _reorder(node, first):
    """Put ``node``'s attributes named in ``first`` first, in that order."""
    attributes = dict(node.attrib)
    node.attrib.clear()
    for name in [*(n for n in first if n in attributes), *attributes]:
        if name not in node.attrib:
            node.set(name, attributes[name])


def notes_standoff(root):
    """The document's standOff for notes, made before its text if it has none."""
    standoff = root.find(f'{{{TEI}}}standOff[@type="notes"]')
    if standoff is None:
        standoff = etree.Element(f"{{{TEI}}}standOff", type="notes")
        root.find(f"{{{TEI}}}text").addprevious(standoff)
    return standoff


def printed_variant_notes(root, unit, lang):
    """Anchor each printed variant ("(נ״א …)") and give it a commentary note.

    A fragment's ``variant_note`` names the siglum and the alternative wording
    of the alternatives it prints; the note is set at the anchor before them.
    """
    variants = [
        fragment
        for segment in unit["languages"][lang]
        for fragment in segment["fragments"]
        if fragment.get("variant_note")
    ]
    if not variants:
        return
    if len(variants) > 1:
        raise ValueError(f"{unit['stem']}: one printed variant per unit is supported")
    variant = variants[0]["variant_note"]
    readings = [
        reading if isinstance(reading, str) else reading["text"]
        for reading in variants[0]["alternatives"][0]["readings"]
    ]
    choices = [
        choice
        for choice in root.find(f"{{{TEI}}}text").iter(f"{{{TEI}}}choice")
        if ["".join(option.itertext()) for option in choice] == readings
    ]
    if len(choices) != 1:
        raise ValueError(f"{unit['stem']}: printed variant must match one choice")
    identifier = unit["stem"] + "_printed_variant"
    anchor = etree.Element(f"{{{TEI}}}anchor")
    anchor.set(XML + "id", identifier)
    choices[0].addprevious(anchor)
    note = element(
        notes_standoff(root), "note", type="commentary", target="#" + identifier
    )
    paragraph = element(note, "p")
    if variant["siglum"]:
        choice = element(paragraph, "choice")
        element(choice, "abbr", variant["siglum"])
        element(choice, "expan", "נוסח אחר")
        choice.tail = " " + variant["alternative"]
    else:
        paragraph.text = variant["alternative"]


SIGLA = {"נ״א": "נוסח אחר", "כ״א": "כתיב אחר"}


_WORD = re.compile(r"[\w\u0591-\u05c7]")


def _text_position(root, text, what):
    """The one (node, attribute, offset) in the body where ``text`` occurs.

    A match must not begin or end inside a word.
    """
    matches = []
    for node in root.find(f"{{{TEI}}}text").iter():
        if not isinstance(node.tag, str):
            continue
        for attribute in ("text", "tail"):
            value = getattr(node, attribute) or ""
            for found in re.finditer(re.escape(text), value):
                start, end = found.start(), found.end()
                inside = (
                    start > 0 and _WORD.match(text[0]) and _WORD.match(value[start - 1])
                ) or (
                    end < len(value)
                    and _WORD.match(text[-1])
                    and _WORD.match(value[end])
                )
                if not inside:
                    matches.append((node, attribute, start))
    if len(matches) != 1:
        raise ValueError(f"{what}: {len(matches)} places match {text!r}")
    return matches[0]


def _replace_text(node, attribute, start, end, new):
    value = getattr(node, attribute)
    new.tail = value[end:]
    setattr(node, attribute, value[:start])
    if attribute == "text":
        node.insert(0, new)
    else:
        node.addnext(new)


def _annotation(root, target, lang, scan, item, siglum=None, text=""):
    note = element(notes_standoff(root), "note", type="annotation", target="#" + target)
    note.set(XML + "lang", lang)
    note.set("facs", page_image_url(item, scan - 1, size=""))
    paragraph = element(note, "p")
    if siglum:
        choice = element(paragraph, "choice")
        element(choice, "abbr", siglum)
        element(choice, "expan", SIGLA[siglum])
        choice.tail = " " + text
    else:
        paragraph.text = text


def apparatus_notes(root, unit, lang, item, variant_annotations=()):
    """Annotate printed variants and glosses at their place in the text.

    A fragment's ``continuation_apparatus`` [printed, alternate, siglum] is
    replaced by an anchor; its ``post_render_variants`` [printed, reading,
    alternate, siglum] become a choice of the two; its ``glosses`` (word →
    gloss) anchor after the word. These are numbered in one sequence. The
    ``variant_annotations`` of readings.json annotate a choice the alternatives made.
    ``item`` is the volume's Internet Archive item, whose page images they cite.
    """
    stem, number = unit["stem"], 0
    for segment in unit["languages"][lang]:
        for fragment in segment["fragments"]:
            scan = int(fragment["scan"][1:])
            if fragment.get("continuation_apparatus"):
                printed, alternate, siglum = fragment["continuation_apparatus"]
                number += 1
                identifier = f"{stem}_variant_opening"
                if root.xpath("//*[@xml:id=$id]", id=identifier):
                    raise ValueError(f"{stem}: one continuation apparatus per unit")
                node, attribute, start = _text_position(root, printed + " ", stem)
                anchor = etree.Element(f"{{{TEI}}}anchor")
                anchor.set(XML + "id", identifier)
                _replace_text(node, attribute, start, start + len(printed) + 1, anchor)
                _annotation(root, identifier, lang, scan, item, siglum, alternate)
            for printed, reading, alternate, siglum in fragment.get(
                "post_render_variants", []
            ):
                number += 1
                identifier = f"{stem}_variant_extra_{number}"
                node, attribute, start = _text_position(root, printed, stem)
                choice = etree.Element(f"{{{TEI}}}choice")
                choice.set(XML + "id", identifier)
                element(choice, "j:option", reading)
                element(choice, "j:option", alternate)
                _replace_text(node, attribute, start, start + len(printed), choice)
                _annotation(root, identifier, lang, scan, item, siglum, alternate)
            for word, gloss in fragment.get("glosses", {}).items():
                number += 1
                identifier = f"{stem}_gloss_{number}"
                node, attribute, start = _text_position(root, word, stem)
                anchor = etree.Element(f"{{{TEI}}}anchor")
                anchor.set(XML + "id", identifier)
                end = start + len(word)
                _replace_text(node, attribute, end, end, anchor)
                _annotation(root, identifier, lang, scan, item, text=gloss)
    for annotation in variant_annotations:
        if annotation["stem"] != stem or annotation["language"] != lang:
            continue
        if not root.xpath("//*[@xml:id=$id]", id=annotation["variant_id"]):
            raise ValueError(f"{stem}: no variant {annotation['variant_id']}")
        _annotation(
            root,
            annotation["variant_id"],
            lang,
            annotation["scan"],
            item,
            annotation["siglum"],
            annotation["alternate"],
        )


def inline_anchors(root, unit, lang):
    """Anchor each ``inline_anchors`` entry right after its ``before`` text."""
    for spec in unit.get("inline_anchors", {}).get(lang, []):
        node, attribute, start = _text_position(root, spec["before"], unit["stem"])
        anchor = etree.Element(f"{{{TEI}}}anchor")
        anchor.set(XML + "id", spec["id"])
        end = start + len(spec["before"])
        _replace_text(node, attribute, end, end, anchor)


def speaker_role(speaker):
    """The role a printed speaker label names, as day one's segment ``speaker``."""
    if "label" in speaker or "role" in speaker:
        role = speaker["role"]
        if role not in SPEAKER_ROLES:
            raise ValueError(f"Unknown speaker role: {role}")
        return role
    roles = {label: role for role, label in ROLE_LABELS.items()}
    roles["חזן וקהל"] = "reader_and_congregation"
    if speaker["expan"] not in roles:
        raise ValueError(f"Unknown speaker expansion: {speaker['expan']}")
    return roles[speaker["expan"]]


def inline_speakers(root, unit, lang):
    """Set each speaker label printed inside a line, after its ``before`` text.

    An entry is a day-one segment ``speaker`` (``label``/``role``/``language``, or
    ``abbr``/``expan``) with the ``before`` text it follows, which must occur once.
    """
    for speaker in unit.get("inline_speakers", {}).get(lang, []):
        node, attribute, start = _text_position(root, speaker["before"], unit["stem"])
        container = node if attribute == "text" else node.getparent()
        end = start + len(speaker["before"])
        if container.tag not in _BLOCKS:
            raise ValueError(
                f"{unit['stem']}: inline speaker after {speaker['before']!r} must be "
                "in the text of a paragraph or line, not inside another element"
            )
        if not getattr(node, attribute)[end:].strip():
            raise ValueError(
                f"{unit['stem']}: inline speaker after {speaker['before']!r} must "
                "stand before more words in the same text"
            )
        note = etree.Element(
            _NOTE, type="description", corresp=ROLE + speaker_role(speaker)
        )
        if speaker.get("resp"):
            note.set("resp", speaker["resp"])
        note.set(XML + "lang", speaker.get("language", "he"))
        if "label" in speaker:
            note.text = speaker["label"]
        else:
            choice = element(note, "choice")
            element(choice, "abbr", speaker["abbr"])
            element(choice, "expan", speaker["expan"])
        _replace_text(node, attribute, end, end, note)
        # The label stands between words: one space on each side.
        setattr(node, attribute, getattr(node, attribute).rstrip(" ") + " ")
        note.tail = " " + note.tail.lstrip(" ")


def role_labels(root, unit, lang, item):
    """Set each printed speaker label right after its segment's reference milestone.

    A ``role_labels`` entry names the segment (``corresp``), the label's
    ``text`` and ``language``, its ``role`` and the ``scan`` it is printed on, a
    page of the Internet Archive ``item``.
    """
    for label in unit.get("role_labels", {}).get(lang, []):
        milestones = [
            milestone
            for milestone in root.find(f"{{{TEI}}}text").iter(_MILESTONE)
            if milestone.get("corresp") == label["corresp"]
        ]
        if len(milestones) != 1:
            raise ValueError(f"{unit['stem']}: role label needs one {label['corresp']}")
        note = etree.Element(_NOTE, type="description")
        note.set(XML + "lang", lang)
        note.set("facs", page_image_url(item, int(label["scan"][1:]) - 1, size=""))
        note.set("corresp", ROLE + label["role"])
        if label["language"] == lang:
            note.text = label["text"]
        else:
            foreign = element(note, "foreign", label["text"])
            foreign.set(XML + "lang", label["language"])
        milestone = milestones[0]
        note.tail, milestone.tail = " " + (milestone.tail or ""), None
        milestone.addnext(note)


def day_labels(root, unit, lang):
    """Set each embedded day label first in the paragraph of segment ``at``."""
    labels = unit.get("draft_embedded_day_labels", [])
    if not labels:
        return
    segments = unit["languages"][lang]
    numbers = sorted({segment["paragraph"] for segment in segments})
    paragraphs = root.findall(f"{{{TEI}}}text/{{{TEI}}}body/{{{TEI}}}div/{{{TEI}}}p")
    if len(paragraphs) != len(numbers):
        raise ValueError(f"{unit['stem']}: day labels need one paragraph per segment")
    for label in labels:
        paragraph = paragraphs[numbers.index(segments[label["at"]]["paragraph"])]
        note = etree.Element(_NOTE, type="description")
        note.text = label["text"]
        note.tail, paragraph.text = paragraph.text, None
        paragraph.insert(0, note)


def apparatus_note(root, unit, lang):
    """Annotate the unit's ``apparatus_note`` variant, in a standOff after the text.

    The note is on the Hebrew witness, the only one that prints the siglum.
    """
    note = unit.get("apparatus_note")
    if not note or lang != "he":
        return
    if not root.xpath("//*[@xml:id=$id]", id=note["id"]):
        raise ValueError(f"{unit['stem']}: no variant {note['id']}")
    standoff = etree.SubElement(root, f"{{{TEI}}}standOff", type="notes")
    annotation = element(standoff, "note", type="annotation", target="#" + note["id"])
    annotation.set(XML + "lang", lang)
    paragraph = element(annotation, "p")
    choice = element(paragraph, "choice")
    element(choice, "abbr", note["siglum"])
    element(choice, "expan", SIGLA[note["siglum"]])
    choice.tail = " " + note["text"]


def unit_points_at_a_home(unit):
    """Whether a unit's words are another unit's canonical home (a pointer)."""
    return bool(unit.get("canonical_whole")) or any(
        segment.get("canonical")
        for segments in unit.get("languages", {}).values()
        for segment in segments
    )


def source_corrections(built, units, corrections, projects):
    """``apply_corrections`` entries for corrections that name a scan, not a file.

    Each is found in the one unit and language whose fragments on that scan
    contain the misprint.
    """
    specs = []
    for number, correction in enumerate(corrections):
        scan = f"s{correction['scan']}"
        files = [
            f"{projects[lang]}/{unit['stem']}.xml"
            for unit in units
            for lang, segments in unit["languages"].items()
            if any(
                fragment["scan"] == scan and correction["sic"] in fragment["text"]
                for segment in segments
                for fragment in segment["fragments"]
            )
        ]
        homed = [
            unit["stem"]
            for unit in units
            if (unit.get("canonical_home") or unit_points_at_a_home(unit))
            and f"{unit['stem']}.xml" in {f.rsplit("/", 1)[-1] for f in files}
        ]
        if homed:
            raise ValueError(
                f"Correction on {scan}: {', '.join(homed)} keeps its words in a "
                "canonical home; correct them in canonical_corrections"
            )
        if len(files) != 1 or files[0] not in built:
            raise ValueError(f"Correction on {scan} must match one module: {files}")
        specs.append(
            {
                "id": f"{scan}_{number}",
                "file": files[0],
                "sic": correction["sic"],
                "corr": correction["corr"],
            }
        )
    return specs


def module_document(
    unit,
    lang,
    stage,
    *,
    reference_first=False,
    subverse_scope=False,
    excerpt=False,
    variant_annotations=(),
):
    """One language of one unit, in its volume's module conventions."""
    unit = dict(unit, opening_page={**unit.get("opening_page", {}), lang: True})
    if subverse_scope:
        unit["languages"] = {
            **unit["languages"],
            lang: [
                dict(segment, quotation_scope=True)
                if segment.get("source_reference_part")
                else segment
                for segment in unit["languages"][lang]
            ],
        }
    root = unit_document(unit, lang, stage.volume)
    if unit.get("instruction_only"):
        instruction_paragraphs(root, lang)
    printed_variant_notes(root, unit, lang)
    apparatus_notes(root, unit, lang, stage.identifier, variant_annotations)
    if reference_first:
        notes_after_reference(
            root,
            frozenset(
                segment["corresp"]
                for segment in unit["languages"][lang]
                if segment.get("notes_before_reference")
            ),
        )
    printings = any(
        fragment.get("printing_pages")
        for segment in unit["languages"][lang]
        for fragment in segment["fragments"]
    )
    if excerpt:
        excerpt_presentation(root, stage)
    elif not printings:
        # A text printed more than once carries its printings' own page breaks
        # (`printing_pages`), page indicators included: a repeated page would
        # name one printing's page for all of them.
        page_context_breaks(
            root,
            frozenset(
                quotation["exact_verse_part"]["corresp"]
                for segment in unit["languages"][lang]
                for fragment in segment["fragments"]
                for quotation in fragment.get("quotations", [])
                if quotation.get("exact_verse_part")
            ),
        )
        join_chapters(root)
    role_labels(root, unit, lang, stage.identifier)
    inline_anchors(root, unit, lang)
    inline_speakers(root, unit, lang)
    day_labels(root, unit, lang)
    apparatus_note(root, unit, lang)
    return root


def placed(unit, readings, lang, stage):
    """The content an in-place occurrence (``"in_place": true``) puts in a spine.

    It is rendered as its module would be, and placed without the module: its
    page break, the declarations of its wording, and the transclusions of the
    texts it prints, under their own URNs (`units.placed_content`).
    """
    return placed_printing(unit, readings, lang, stage)[1]


def placed_printing(unit, readings, lang, stage):
    """(its pages, the content it places) for an in-place occurrence.

    The pages of an occurrence that names its section (``"printing"``) are its home's
    (`units.printing_pages`, `units.place_printing_breaks`), not placed in the spine;
    another's are placed, and its pages are None.
    """
    context, _ = prepare_documents(unit, readings)
    nodes = placed_content(
        module_document(in_place_unit(context), lang, stage), unit["stem"]
    )
    if not unit.get("printing"):
        return None, nodes
    pages, rest = printing_pages(nodes, unit["stem"])
    return printing_turns(pages, context, lang, stage.identifier), rest


def printing_breaks(generated, readings, stage):
    """Put each in-place printing's opening page in its home (`place_printing_breaks`)."""
    # The homes of the texts they print, as day one's build finds them.
    files = {
        unit["canonical_home"]["file"]
        for unit in readings["units"]
        if unit.get("canonical_home")
    } | {
        unit["stem"]
        for unit in readings["units"]
        if not unit.get("canonical_home") and not unit.get("in_place")
    }
    for lang, project in stage.projects.items():
        homes = [
            root
            for path, root in generated
            if path.parent.name == project and path.stem in files
        ]
        printings = []
        for unit in readings["units"]:
            if not unit.get("in_place") or not unit["languages"].get(lang):
                continue
            pages, nodes = placed_printing(unit, readings, lang, stage)
            # A printing with no page of its own still sets its words: the others'
            # breaks are told apart from it.
            printings.append(
                (
                    unit["stem"],
                    pages or [],
                    unit.get("printing"),
                    printed_wording(nodes),
                )
            )
        place_printing_breaks(homes, printings)


def witness_header(volume):
    """A ``document_factory`` with the volume's own module header, never a donor's:
    a witness's project must be its language's project of the volume."""

    def document(lang, project, title, urn):
        if project != volume.projects[lang]:
            raise ValueError("Morning witness project disagrees with its language")
        return volume.document_factory(lang, project, title, urn)

    return document


def range_source_pages(unit, lang):
    """Bind each independently selectable identity to its first actual fragment."""
    pages = {}

    def bind(value, page, *, segment=False):
        for key in ("corresp", "chapter_corresp", "source_reference_corresp"):
            if value.get(key):
                pages.setdefault(value[key], page)
        # Top-level segment rendering emits this fallback. Nested quotation
        # rendering never does: a half-verse's parent verse is context only.
        if (
            segment
            and value.get("source_reference")
            and not value.get("source_reference_corresp")
        ):
            pages.setdefault(value["source_reference"], page)
        part = value.get("source_reference_part")
        if part:
            pages.setdefault(part["corresp"], page)

    def visit(value, page):
        if isinstance(value, dict):
            if value.get("scan"):
                page = value
            for key, child in value.items():
                if key == "quotations":
                    for quotation in child:
                        bind(quotation, page)
                visit(child, page)
        elif isinstance(value, list):
            for child in value:
                visit(child, page)

    for segment in unit["languages"][lang]:
        page = segment["fragments"][0]
        bind(segment, page, segment=True)
        visit(segment, page)
    for instruction in unit.get("instructions", []):
        if lang in instruction.get("witnesses", [lang]):
            visit(instruction, unit["languages"][lang][0]["fragments"][0])
    return pages


def retain_range_provenance(root, pages, item):
    """Keep provenance inside a selected milestone range, preserving text tails.

    ``item`` is the Internet Archive item of the pages' images.
    """
    for marker in list(root.iter(f"{{{TEI}}}milestone")):
        if marker.get("corresp") not in pages:
            continue
        source = pages[marker.get("corresp")]
        facs = page_image_url(item, int(source["scan"][1:]) - 1, size="")
        following = marker.getnext()
        if (
            following is not None
            and following.tag == f"{{{TEI}}}pb"
            and following.get("facs") == facs
            and not (marker.tail or "").strip()
        ):
            continue
        page = page_break(
            marker.getparent(),
            item,
            int(source["scan"][1:]),
            printed=source.get("printed_page"),
            ed="1965",
            size="",
        )
        # It restates the page the range begins on: a page begins here only by
        # coincidence, and then its own break stands before the milestone.
        page.set("type", "context")
        marker.addnext(page)
        page.tail, marker.tail = marker.tail, None
    return root


def witness_document(unit, lang, volume):
    """Render actual words; explicit recipes decide reuse, scopes and variants."""
    if unit.get("reuse", {}).get(lang) or any(
        segment.get(key)
        for segment in unit["languages"][lang]
        for key in ("canonical", "transclude", "repeat")
    ):
        raise ValueError("Literal morning witnesses must retain their own source words")
    unit = deepcopy(unit)
    unit.setdefault("opening_page", {})[lang] = True
    root = unit_document(
        unit,
        lang,
        Volume(volume.identifier, volume.projects, witness_header(volume)),
    )
    return retain_range_provenance(
        root, range_source_pages(unit, lang), volume.identifier
    )


def translation_feature(target):
    """The variant feature that guards the English of one repeated verse."""
    if not re.fullmatch(r"urn:x-opensiddur:text:bible:[a-z_]+/\d+/\d+", target):
        raise ValueError(f"Not a single canonical verse: {target}")
    return (
        target.replace(":text:", ":condition:", 1)
        + "/second_day_repetition_translation"
    )


def guard_translation(root, correspondence):
    """Guard one explicitly terminated verse, retaining its mapping and source.

    The book prints the verse a second time in Hebrew only; where the expanded
    entry repeats it, the guard keeps its English from being said again.
    """
    matches = root.xpath(
        ".//tei:milestone[@corresp=$urn]", namespaces={"tei": TEI}, urn=correspondence
    )
    if len(matches) != 1:
        raise ValueError("Translation guard needs one canonical verse boundary")
    marker = matches[0]
    if marker.get("unit") != "verse":
        raise ValueError("Translation availability must wrap a canonical verse")
    parent = marker.getparent()
    following = list(parent)[parent.index(marker) + 1 :]
    # The importer emits a same-unit terminator. Never mistake a bare chapter
    # terminator for a verse endpoint or silently span another parent element.
    boundary = None
    for node in following:
        if node.tag != _MILESTONE:
            continue
        if node.get("unit") in ("chapter", "book") and node.get("corresp"):
            raise ValueError("Containing reference opens before the same-unit endpoint")
        if node.get("unit") == marker.get("unit"):
            boundary = node
            break
    if boundary is None:
        raise ValueError("Translation guard needs an explicit same-unit endpoint")
    identifier = (
        "second_day_"
        + correspondence.rsplit(":", 1)[-1].replace("/", "_")
        + "_translation"
    )
    variant = {
        "type": "opensiddur:variant",
        "features": {translation_feature(correspondence): True},
    }
    scope = conditional(
        parent, identifier, [{"operator": "all", "conditions": [variant]}]
    )
    scope.tail, marker.tail = marker.tail, None
    marker.addnext(scope)
    boundary.addprevious(element(parent, "j:endConditional", target="#" + identifier))
    return root


def translation_scopes(built, readings, project_directory, stage):
    """Guard the English of each verse in ``translation_guards``, and keep the
    verses in ``untranslated_targets`` without English.

    A guarded verse has exactly one English provider, among the modules built
    here; an untranslated one has none. No other committed English file of the
    volume may provide either, or it would bypass the guard or fill the gap; nor
    may the stage's ``translation_settings`` take English from elsewhere.
    """
    guards = readings.get("translation_guards", [])
    untranslated = readings.get("untranslated_targets", [])
    if not guards and not untranslated:
        return
    for target in guards + untranslated:
        translation_feature(target)
    # A parallel profile that may take English from another edition would fill
    # the gaps these lists keep.
    english_project = stage.projects["en"]
    for relative in stage.translation_settings:
        path = project_directory.parent / "settings" / relative
        values = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        if values.get("parallel", {}).get("projects") != [english_project]:
            raise ValueError(
                f"settings/{relative} must take its English only from {english_project}"
            )
    english = [
        (key, root)
        for key, (_, root) in built.items()
        if key.startswith(english_project + "/")
    ]

    def providers(target):
        return [
            (key, root, node)
            for key, root in english
            for node in root.iter()
            if node.get("corresp") == target
        ]

    for target in untranslated:
        if providers(target):
            raise ValueError(f"An English module would translate {target}")
    for target in guards:
        found = providers(target)
        if len(found) != 1 or found[0][2].tag != _MILESTONE:
            raise ValueError(
                f"Repeated verse {target} needs exactly one guardable English provider"
            )
        guard_translation(found[0][1], target)
    paths = {path.resolve() for path, _ in built.values()}
    watched = set(guards) | set(untranslated)
    for path in sorted((project_directory / english_project).glob("*.xml")):
        if path.resolve() in paths:
            continue
        found = {n.get("corresp") for n in etree.parse(str(path)).iter()} & watched
        if found:
            raise ValueError(
                f"{path.name} provides English for {sorted(found)}, which "
                "translation_guards or untranslated_targets keep from it"
            )


def _text_identities(root):
    return {
        node.get("corresp")
        for node in root.iter()
        if (node.get("corresp") or "").startswith("urn:x-opensiddur:text:")
    }


def witness_providers(built, readings, project_directory, projects):
    """A source witness provides only identities no other file of its project does.

    In each project, two source witnesses may not provide one text identity, nor
    may a source witness provide one that another module or committed file
    provides; and an English source witness may not translate an identity the
    volume provides only in Hebrew. (A source witness of a text printed twice
    maps its second printing to its own quotation URN.)
    """
    witnesses = frozenset(
        readings.get("module_conventions", {}).get("source_witness", [])
    )
    if not witnesses:
        return
    paths = {path.resolve() for path, _ in built.values()}
    owners, others = {}, {}
    for lang, project in projects.items():
        owners[lang], others[lang] = {}, {}
        for key, (_, root) in sorted(built.items()):
            if not key.startswith(project + "/"):
                continue
            if key.split("/", 1)[1].removesuffix(".xml") not in witnesses:
                others[lang][key] = _text_identities(root)
                continue
            for urn in _text_identities(root):
                if urn in owners[lang]:
                    raise ValueError(
                        f"Two source witnesses provide {urn}: "
                        f"{owners[lang][urn]} and {key}"
                    )
                owners[lang][urn] = key
        directory = project_directory / project
        for path in sorted(directory.glob("*.xml")) if directory.is_dir() else []:
            if path.resolve() not in paths:
                others[lang][f"{project}/{path.name}"] = _text_identities(
                    etree.parse(str(path))
                )
    for lang in projects:
        for key, urns in others[lang].items():
            for urn in sorted(urns & owners[lang].keys()):
                raise ValueError(
                    f"{owners[lang][urn]} provides {urn}, which {key} provides"
                )
    hebrew_only = set().union(set(), *others["he"].values()) - set().union(
        set(), *others["en"].values()
    )
    for urn in sorted(hebrew_only & owners["en"].keys()):
        raise ValueError(
            f"{owners['en'][urn]} translates {urn}, which the volume prints only in Hebrew"
        )


def anchored_notes(documents, notes):
    """Notes (readings.json ``notes`` with ``existing_anchor``) called at an anchor
    the unit already places (a segment's ``anchor`` or ``end_anchor``), whose words
    are plain ``text`` or ``parts`` (`note_parts`)."""
    for note in notes:
        if not note.get("existing_anchor"):
            continue
        root = documents.get(note["file"])
        if root is None:
            raise ValueError(f"Note {note['id']}: no module {note['file']}")
        anchors = [
            a
            for a in root.iter(f"{{{TEI}}}anchor")
            if a.get(XML + "id") == note["anchor"]
        ]
        if len(anchors) != 1:
            raise ValueError(f"Note {note['id']}: no anchor {note['anchor']}")
        standoff = root.find(f'{{{TEI}}}standOff[@type="notes"]')
        if standoff is None:
            standoff = etree.Element(f"{{{TEI}}}standOff", type="notes")
            root.insert(list(root).index(root.find(f"{{{TEI}}}text")), standoff)
        language = note.get("language", "en")
        target = etree.SubElement(
            standoff,
            f"{{{TEI}}}note",
            type=note.get("type", "editorial"),
            target="#" + note["anchor"],
        )
        target.set(XML + "lang", language)
        if note.get("parts"):
            note_parts(target, note["parts"], language)
        else:
            words(target, note["text"], language)


def load_readings(source):
    """The volume's readings.json: its units, corrections and module conventions."""
    return json.loads((source / "readings.json").read_text(encoding="utf-8"))


def stage_renamed(documents, stage):
    """``documents`` with the stage's own renames applied (``Stage.rename``)."""
    return stage.rename(documents) if stage.rename else documents


def documents(source, project_directory, stage):
    """(path, root) for every module of a volume's readings.json, and the stage's
    ``extra_documents``.

    The shared unit pipeline (heidenheim_1965) checks the book's occurrences,
    prepares each unit against its readings and checks all its modules together.
    """
    readings = load_readings(source)
    homes = {}
    for unit in readings["units"]:
        if not unit.get("canonical_home"):
            continue
        homes[unit["canonical_home"]["file"]] = unit["stem"]
        # These post-processors find their places in the words, which are in the
        # home, not in the context module that renders this unit.
        features = [k for k in HOMELESS_FEATURES if unit.get(k)]
        if features:
            raise ValueError(
                f"{unit['stem']}: a unit with a canonical home cannot use "
                + ", ".join(features)
            )
    for correction in readings.get("corrections", []):
        stem = correction["file"].rsplit("/", 1)[-1].removesuffix(".xml")
        if stem in homes or stem in homes.values():
            # Canonical words are corrected only through bound corrections,
            # which check every printing (canonical_corrections, as on day one).
            raise ValueError(
                f"Correction {correction.get('id', stem)}: {stem} is a canonical "
                "home or its context; correct its words in canonical_corrections"
            )
    validate_occurrences(readings)
    conventions = {
        name: frozenset(readings.get("module_conventions", {}).get(name, []))
        for name in stage.conventions
    }
    stems = {unit["stem"] for unit in readings["units"]}
    for name in sorted(set(readings.get("module_conventions", {})) - set(conventions)):
        raise ValueError(f"Unknown module convention: {name}")
    for name, listed in conventions.items():
        if listed - stems:
            raise ValueError(f"{name} names no unit: {sorted(listed - stems)}")
    # A witness is presented by its own renderer alone, which applies none of the
    # other conventions.
    witnesses = stage.witness_conventions
    for witness in witnesses:
        for name, listed in conventions.items():
            both = listed & conventions[witness]
            if name != witness and both:
                raise ValueError(
                    f"{witness} and {name} cannot both name {sorted(both)}"
                )
    # ... nor any of module_document's post-processors, which would be ignored.
    annotated = {item["stem"] for item in readings.get("variant_annotations", [])}
    for unit in readings["units"]:
        kinds = [name for name in witnesses if unit["stem"] in conventions[name]]
        if not kinds:
            continue
        features = [k for k in HOMELESS_FEATURES if unit.get(k)]
        if unit["stem"] in annotated:
            features.append("variant_annotations")
        if features:
            kind = kinds[0].replace("_", " ")
            raise ValueError(
                f"{unit['stem']}: a {kind} cannot use " + ", ".join(features)
            )
    # A stem is a file name in this volume's projects: a safe one, and never a
    # file another stage owns (the index, the spines, the expanded entries).
    for stem in stems:
        if not re.fullmatch(r"[a-z]+(?:_[a-z0-9]+)*", stem) or stem == "index":
            raise ValueError(f"Unsafe module stem: {stem!r}")
    volume_ = stage.volume
    renderers = dict(stage.witnesses)
    built = {}
    for unit in readings["units"]:
        # A unit with a canonical home is a context module that transcludes its
        # words from a home file (canonical_home.file), as on day one. The home
        # holds the words and only the page breaks its canonical printings
        # declare, so it is rendered as day one renders it, without this
        # volume's module conventions.
        context, home = prepare_documents(unit, readings)
        if unit.get("in_place"):
            if any(unit["stem"] in listed for listed in conventions.values()):
                raise ValueError(
                    f"{unit['stem']}: an in-place occurrence has no module conventions"
                )
        for lang, project in stage.projects.items():
            if not unit.get("languages", {}).get(lang):
                continue
            if unit.get("in_place"):
                # Placed by the spines (assembly), not published: check it now.
                placed(unit, readings, lang, stage)
                document = None
            elif unit["stem"] in conventions["source_witness"]:
                document = witness_document(context, lang, volume_)
            elif kind := next(
                (name for name in renderers if unit["stem"] in conventions[name]),
                None,
            ):
                document = renderers[kind](context, lang)
            else:
                document = module_document(
                    context,
                    lang,
                    stage,
                    reference_first=unit["stem"]
                    in conventions["notes_after_reference"],
                    subverse_scope=unit["stem"]
                    in conventions["subverse_quotation_scope"],
                    excerpt=unit["stem"] in conventions["excerpt_witness"],
                    variant_annotations=readings.get("variant_annotations", []),
                )
            files = [(unit["stem"], document)] if document is not None else []
            if home is not None:
                files.append(
                    (
                        unit["canonical_home"]["file"],
                        unit_document(home, lang, volume_),
                    )
                )
            for stem, root in files:
                key = f"{project}/{stem}.xml"
                if key in built:
                    raise ValueError(f"Two units write {key}")
                built[key] = (project_directory / key, root)
    owned = stage.owned_paths(source, project_directory)
    clashes = sorted(k for k, (path, _) in built.items() if path.resolve() in owned)
    if clashes:
        raise ValueError(
            "These modules would overwrite files the assembly stage writes: "
            + ", ".join(clashes)
        )
    apply_corrections(
        {key: root for key, (_, root) in built.items()},
        readings.get("corrections", [])
        + source_corrections(
            built,
            readings["units"],
            readings.get("source_corrections", []),
            stage.projects,
        ),
    )
    # Notes on a printed place (a footnote at its callout): readings.json "notes",
    # each as `apply_editorial_notes` takes it.
    documents_ = {key: root for key, (_, root) in built.items()}
    apply_editorial_notes(
        documents_,
        [n for n in readings.get("notes", []) if not n.get("existing_anchor")],
    )
    anchored_notes(documents_, readings.get("notes", []))
    translation_scopes(built, readings, project_directory, stage)
    witness_providers(built, readings, project_directory, stage.projects)
    generated = list(built.values())
    # Canonical words are corrected as on day one: bound to a wording and its
    # attesting callers.
    apply_bound_corrections(
        generated, readings, readings.get("canonical_corrections", []), volume_
    )
    apply_canonical_printings(generated, readings, volume_)
    printing_breaks(generated, readings, stage)
    validate_generated(generated, readings, volume_)
    stray = unbuilt_callers(readings, source, project_directory, generated, stage)
    if stray:
        raise ValueError(
            "These committed files transclude a wording overlay's host without "
            "deciding its options, and no stage of the shared pipeline builds them "
            "to declare its printed wording: " + ", ".join(stray)
        )
    # Other documents of the stage (day two's reprints of first-day modules) are
    # not units: none of the checks above applies.
    if stage.extra_documents is None:
        return generated
    extra = stage.extra_documents(source, project_directory, readings)
    paths = {path for path, _ in generated}
    clashes = sorted(str(path) for path, _ in extra if path in paths)
    if clashes:
        raise ValueError("A reprint and a unit both write " + ", ".join(clashes))
    return generated + extra


def unbuilt_callers(readings, source, project_directory, generated, stage):
    """The committed callers of a wording overlay's host that do not decide its
    options, among the files neither this stage nor the assembly stage writes.

    The files built here are given their defaults by the shared pipeline; any
    other committed file of the volume's projects or the expanded mahzor (day
    one's, or one kept by hand) must already
    declare them. A transclusion pinned to another volume's project is not a
    caller of these hosts.
    """
    by_stem = {unit["stem"]: unit for unit in readings["units"]}
    targets = set()
    for item in readings.get("wording_variants", []):
        if item.get("kind") != "optional":
            host = by_stem[item["host"]]
            targets |= {item["identity"], host["urn"]}
    if not targets:
        return []
    projects = stage.projects
    built = stage.owned_paths(source, project_directory) | {
        path.resolve() for path, _ in generated
    }
    guarded = printing_guards(generated, readings, stage.volume)
    stray = []
    for project in (*projects.values(), *filter(None, [stage.expanded])):
        for path in sorted((project_directory / project).rglob("*.xml")):
            if path.resolve() in built:
                continue
            text = path.read_text(encoding="utf-8")
            # Only a file naming the work can call it; the check below decides.
            if not any(target.rsplit("/", 1)[0] in text for target in targets):
                continue
            root = etree.fromstring(text.encode("utf-8"))
            for _, target in caller_declarations(
                [(path, root)],
                readings,
                stage.volume,
                insert=False,
                projects=frozenset(projects.values()),
                guarded=guarded,
            ):
                if project == stage.expanded and resolves_elsewhere(
                    path, target, project_directory, stage
                ):
                    continue
                stray.append(f"{path.relative_to(project_directory)} ({target})")
    return stray


def resolves_elsewhere(path, target, project_directory, stage):
    """Whether every book that compiles the expanded file ``path`` resolves the
    unbound ``target`` to another volume.

    So it does when the book lists none of this volume's projects among its
    transclusion priorities and one it lists publishes ``target``. A file no
    book compiles is not known to resolve elsewhere.
    """
    expanded = stage.expanded
    settings = project_directory.parent / "settings" / expanded
    books = []
    for book in sorted(settings.glob("*.yaml")) if settings.is_dir() else []:
        values = yaml.safe_load(book.read_text(encoding="utf-8")) or {}
        about = values.get("book", {})
        if (
            about.get("project", expanded) == expanded
            and about.get("file_name", "index.xml") == path.name
        ):
            books.append(values.get("priority", {}).get("transclusion", []))
    if not books:
        return False

    def publishes(project):
        marks = (f'corresp="{target}"', f">{target}@{project}<")
        return any(
            any(mark in candidate.read_text(encoding="utf-8") for mark in marks)
            for candidate in (project_directory / project).glob("*.xml")
        )

    return all(
        not set(priorities) & set(stage.projects.values())
        and any(publishes(project) for project in priorities)
        for priorities in books
    )


def check(source, project_directory, stage, *, show_diff=False):
    """Compare every generated module with its committed file; return the counts."""
    obsolete = []
    return roundtrip.check(
        renamed(
            stage_renamed(documents(source, project_directory, stage), stage), obsolete
        ),
        base=project_directory.parent,
        obsolete=obsolete,
        show_diff=show_diff,
    )


def main(stage, argv=None, description=__doc__):
    """The ``modules`` stage of a volume: write its modules, or ``--check`` them."""
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--source-root", type=Path, default=SOURCETEXTS_ROOT)
    parser.add_argument("--project-directory", type=Path, default=PROJECT_DIRECTORY)
    roundtrip.add_check_arguments(parser)
    args = parser.parse_args(argv)
    checking = roundtrip.check_requested(parser, args)
    source = args.source_root / stage.book
    if checking:
        return roundtrip.exit_status(
            check(source, args.project_directory, stage, show_diff=args.diff),
            "modules",
        )
    obsolete = []
    try:
        written = write_documents(
            renamed(
                stage_renamed(documents(source, args.project_directory, stage), stage),
                obsolete,
            ),
            validator=validate,
            obsolete_paths=obsolete,
            overwrite=args.overwrite,
        )
    except WouldChangeExisting as refusal:
        print(f"Nothing written: {refusal}", file=sys.stderr)
        return 1
    for path in written:
        print(path)
    return 0
