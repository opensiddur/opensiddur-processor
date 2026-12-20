"""Present a ``row_witness`` unit as the retired ``rows`` stage presented it.

The modules of scans 313–356 (Minchah and Shabbat Shuvah) were first written by
staging scripts with builders of their own: each module a list of rows, each
row listing per language the printed items it holds. They are units of
``readings.json`` now, listed under the ``row_witness`` module convention, and
this module renders them as those builders did, so the committed files keep
their shape. A unit is one of three kinds.

**Rows.** Each segment is one printed item; segments with the same
``paragraph`` are one row. An item is

- words: one fragment, a ``seg`` in the row's paragraph;
- a biblical quotation: ``quotation`` (the ``bible:`` URN of the verse), a
  ``seg[@type="quotation"]`` with its own chapter and verse milestones, and the
  printed ``citations`` that precede it (a standOff note on its verse);
- a stanza: ``stanza_corresp``, the stanza's URN;
- a rubric: ``instructions`` (one, with its ``type``, ``language`` and ``scan``)
  and no fragments, a note outside the paragraph;
- a speaker label: ``speaker`` (its printed ``label`` and ``scan``) and no
  fragments, a description note naming the role (:data:`ROLE_FORMS`).

A segment's ``prayer_part`` makes its row an alignment paragraph, a prayer part
(``<unit urn>/<part>``) shared by the two languages. A unit's ``source`` is its
division's.

**A lesson** (``lesson``: a Torah reading or haftarah, Hebrew only): each segment
is a verse (``source``), its fragments the runs of words printed on each scan; a
verse with ``instructions`` opens a new paragraph after that rubric (an aliyah).
``lesson`` holds the reading's ``textual_notes`` (``[chapter, verse, text]``) and
the ``citation`` printed for the whole reading.

**Blocks** (``blocks``: the Shema): rows as above, a segment with ``condition``
(``id``, ``negate``, ``conditions``) opening a condition scope and one with
``end_condition`` closing it, and readings of whole verses: the segments of one
``paragraph`` with a ``source``, the first of which carries the chapter
milestone's ``chapter_corresp``, the ``page`` the paragraph begins on and an
optional printed citation.
"""

import re

from lxml import etree

from opensiddur.importer.heidenheim_1965.units import opening_page_context
from opensiddur.importer.scan.authoring import (
    ROLE,
    TEI,
    XML,
    conditional,
    element,
    page_break,
    rubric_note,
)

from . import IDENTIFIER, PROJECTS

BIBLE = "urn:x-opensiddur:text:bible:"
#: Printed speaker labels: the role and the expansion of an abbreviation.
ROLE_FORMS = {
    "קו״ח": ("reader_and_congregation", "קהל וחזן"),
    "ח׳": ("reader", "חזן"),
    "ש״ץ": ("reader", "שליח ציבור"),
    "לחזן": ("reader", None),
    "ק׳": ("congregation", "קהל"),
    "חזן": ("reader", "חזן"),
}
_HEBREW_RUN = re.compile(r"[א-תװ-ײ][֑-ׇא-תװ-״]*(?: [א-תװ-ײ][֑-ׇא-תװ-״]*)*")


def _append(parent, text):
    """Append ``text`` after the last child of ``parent`` (or as its text)."""
    if len(parent):
        parent[-1].tail = (parent[-1].tail or "") + text
    else:
        parent.text = (parent.text or "") + text


def mixed_english(parent, text):
    """English words, with each run of Hebrew in a ``foreign`` of its own."""
    index = 0
    for run in _HEBREW_RUN.finditer(text):
        _append(parent, text[index : run.start()])
        element(parent, "foreign", run.group()).set(XML + "lang", "he")
        index = run.end()
    _append(parent, text[index:])


def scan_number(scan):
    return int(scan.removeprefix("s"))


def page(parent, place, *, front=False):
    """A page break for ``place`` (a fragment or an item with its ``scan``)."""
    pb = page_break(
        parent,
        IDENTIFIER,
        scan_number(place["scan"]),
        printed=place["printed_page"],
        ed="1965",
        size="",
    )
    if front:
        parent.remove(pb)
        pb.tail, parent.text = parent.text, None
        parent.insert(0, pb)
    return pb


def _places(segment):
    """Every printed item of ``segment`` that has a scan, in order (a reading's
    opening ``page`` is where its paragraph begins, not an item)."""
    yield from (i for i in segment.get("instructions", []) if "scan" in i)
    if "speaker" in segment:
        yield segment["speaker"]
    yield from (c for c in segment.get("citations", []) if "scan" in c)
    yield from segment["fragments"]


def _document(unit, lang, segments):
    """The header and the unit's division, with the pages it is printed on."""
    from .modules import header_factory

    places = [place for segment in segments for place in _places(segment)]
    first = min(places, key=lambda p: scan_number(p["scan"]))
    last = max(places, key=lambda p: scan_number(p["scan"]))
    root, body = header_factory()(
        lang, PROJECTS[lang], unit["title"][lang], unit["urn"]
    )
    element(
        root.find(f".//{{{TEI}}}sourceDesc/{{{TEI}}}bibl"),
        "biblScope",
        unit="pages",
        **{"from": first["printed_page"], "to": last["printed_page"]},
    )
    div = element(body, "div", corresp=unit["urn"])
    if unit.get("source"):
        div.set("source", unit["source"])
    return root, div


def _standoff(root):
    standoff = etree.Element(f"{{{TEI}}}standOff", type="notes")
    root.insert(1, standoff)
    return standoff


def _rows(segments):
    """The segments grouped into rows: runs with the same ``paragraph``."""
    rows = []
    for segment in segments:
        if rows and rows[-1][0]["paragraph"] == segment["paragraph"]:
            rows[-1].append(segment)
        else:
            rows.append([segment])
    return rows


def _note(parent, instruction):
    note = rubric_note(parent, instruction["language"], kind=instruction["type"])
    if instruction["language"] == "en":
        mixed_english(note, instruction["text"])
    else:
        note.text = instruction["text"]
    page(note, instruction, front=True)


def _speaker(parent, speaker):
    form = speaker["label"]
    kind, expansion = ROLE_FORMS[form]
    note = rubric_note(parent, "he", kind="description")
    page(note, speaker)
    if kind:
        note.set("corresp", ROLE + kind)
    if kind and expansion and expansion != form:
        choice = element(note, "choice")
        element(choice, "abbr", form)
        element(choice, "expan", expansion)
    else:
        note[-1].tail = form


def _quotation(paragraph, source, words, discriminator):
    book, chapter, verse = source.removeprefix(BIBLE).split("/")
    urn = f"{discriminator}/quotation/{book}/{chapter}_v{verse}"
    scope = element(paragraph, "seg", type="quotation", source=source)
    element(scope, "milestone", unit="chapter", corresp=urn, n=chapter)
    element(scope, "milestone", unit="verse", corresp=urn + "/" + verse, n=verse)
    _append(scope, words)
    element(scope, "milestone", unit="verse")
    element(scope, "milestone", unit="chapter")
    return urn + "/" + verse


def _row(parent, root_urn, segments, citations):
    """One row: its rubrics and speaker labels, and its paragraph of words."""
    part = segments[0].get("prayer_part")
    part = root_urn + "/" + part if part else None
    paragraph = None
    last_scan = None
    for segment in segments:
        if segment.get("instructions"):
            for instruction in segment["instructions"]:
                _note(parent, instruction)
            continue
        if "speaker" in segment:
            _speaker(parent, segment["speaker"])
            continue
        [fragment] = segment["fragments"]
        words = fragment["text"]
        if paragraph is None:
            paragraph = element(parent, "p")
            if part:
                element(paragraph, "milestone", unit="prayer-part", corresp=part)
        if last_scan != fragment["scan"]:
            page(paragraph, fragment)
        last_scan = fragment["scan"]
        if segment.get("quotation"):
            verse = _quotation(
                paragraph,
                segment["quotation"],
                words,
                (part or root_urn) + "/" + fragment["scan"],
            )
            citations += [
                (citation, verse) for citation in segment.get("citations", [])
            ]
        elif segment.get("stanza_corresp"):
            element(
                paragraph, "milestone", unit="stanza", corresp=segment["stanza_corresp"]
            )
            element(paragraph, "seg", words)
        else:
            element(paragraph, "seg", words)
        paragraph[-1].tail = "" if words.endswith("־") else " "
    if (
        paragraph is not None
        and paragraph.find(f'{{{TEI}}}milestone[@unit="stanza"]') is not None
    ):
        element(paragraph, "milestone", unit="stanza")
    if paragraph is not None and part:
        element(paragraph, "milestone", unit="prayer-part")


def row_module(unit, lang):
    """A unit of rows, in ``lang``."""
    segments = unit["languages"][lang]
    root, div = _document(unit, lang, segments)
    citations = []
    for row in _rows(segments):
        _row(div, unit["urn"], row, citations)
    if citations:
        standoff = _standoff(root)
        for citation, verse in citations:
            note = element(standoff, "note", type="citation")
            note.set("target", verse)
            element(
                element(note, "p"),
                "ref",
                citation["text"],
                target=citation["reference"],
            )
    return root


def _verse(source):
    book, chapter, verse = source.removeprefix(BIBLE).split("/")
    return book, int(chapter), int(verse)


def lesson(unit):
    """A continuous reading of Scripture (Torah lesson or haftarah), Hebrew only."""
    urn = unit["urn"]
    segments = unit["languages"]["he"]
    root, div = _document(unit, "he", segments)
    active = previous_page = paragraph = None
    for segment in segments:
        book, chapter, verse = _verse(segment["source"])
        chapter_urn = f"{urn}/quotation/{book}/{chapter}"
        if segment.get("instructions"):
            if paragraph is None:
                raise ValueError(f"{unit['stem']}: an aliyah rubric opens no reading")
            element(paragraph, "milestone", unit="verse")
            for instruction in segment["instructions"]:
                rubric_note(div, instruction["language"], instruction["text"])
            paragraph = None
        if paragraph is None:
            paragraph = element(div, "p")
        if active != chapter:
            if active is not None:
                element(paragraph, "milestone", unit="verse")
                element(paragraph, "milestone", unit="chapter")
            element(
                paragraph,
                "milestone",
                unit="chapter",
                corresp=chapter_urn,
                n=str(chapter),
            )
            active = chapter
        element(
            paragraph,
            "milestone",
            unit="verse",
            corresp=f"{chapter_urn}/{verse}",
            n=str(verse),
        )
        seg = element(paragraph, "seg", source=segment["source"])
        for fragment in segment["fragments"]:
            if fragment["scan"] != previous_page:
                page(seg, fragment)
            previous_page = fragment["scan"]
            _append(seg, fragment["text"])
            if fragment["text"] and not fragment["text"].endswith("־"):
                _append(seg, " ")
        seg.tail = " "
    element(paragraph, "milestone", unit="verse")
    element(paragraph, "milestone", unit="chapter")
    notes = unit.get("lesson", {})
    standoff = None
    if notes.get("citation") or notes.get("textual_notes"):
        standoff = _standoff(root)
    book = _verse(segments[0]["source"])[0]
    for chapter, verse, text in notes.get("textual_notes", []):
        note = element(
            standoff,
            "note",
            type="textual",
            target=f"{urn}/quotation/{book}/{chapter}/{verse}",
        )
        element(note, "p", text)
    if notes.get("citation"):
        note = element(standoff, "note", type="citation", target=urn)
        element(
            element(note, "p"), "ref", notes["citation"], target=segments[0]["source"]
        )
    return root


def blocks(unit):
    """A Hebrew unit of rows, condition scopes and readings of whole verses."""
    urn = unit["urn"]
    segments = unit["languages"]["he"]
    root, div = _document(unit, "he", segments)
    citations = []
    for row in _rows(segments):
        first = row[0]
        if "condition" in first:
            condition = first["condition"]
            operator = "none" if condition.get("negate") else "all"
            conditional(
                div,
                condition["id"],
                [{"operator": operator, "conditions": condition["conditions"]}],
            )
        elif "end_condition" in first:
            element(div, "j:endConditional", target="#" + first["end_condition"])
        elif "chapter_corresp" in first:
            book, chapter, _ = _verse(first["source"])
            paragraph = element(div, "p")
            page(paragraph, first["page"])
            element(
                paragraph,
                "milestone",
                unit="chapter",
                corresp=first["chapter_corresp"],
                n=str(chapter),
            )
            current = first["page"]["scan"]
            for segment in row:
                _, chapter, verse = _verse(segment["source"])
                verse_urn = f"{urn}/reading/{book}/{chapter}/{verse}"
                for citation in segment.get("citations", []):
                    citations.append((citation["text"], verse_urn, segment["source"]))
                element(
                    paragraph,
                    "milestone",
                    unit="verse",
                    corresp=verse_urn,
                    n=str(verse),
                )
                seg = element(paragraph, "seg", source=segment["source"])
                for fragment in segment["fragments"]:
                    if fragment["scan"] != current:
                        page(seg, fragment)
                        current = fragment["scan"]
                    _append(seg, fragment["text"])
                seg.tail = " "
            element(paragraph, "milestone", unit="verse")
            element(paragraph, "milestone", unit="chapter")
        else:
            if any(segment.get("citations") for segment in row):
                raise ValueError(f"{unit['stem']}: cite a reading, not a row")
            _row(div, urn, row, [])
    if citations:
        standoff = _standoff(root)
        for citation, verse_urn, source in citations:
            note = element(standoff, "note", type="citation", target=verse_urn)
            element(element(note, "p"), "ref", citation, target=source)
    return root


def row_document(unit, lang):
    """The module of a ``row_witness`` unit in ``lang``."""
    if unit.get("lesson") is not None:
        root = lesson(unit)
    elif unit.get("blocks"):
        root = blocks(unit)
    else:
        root = row_module(unit, lang)
    # A module that opens in the middle of a page restates that page first.
    div = root.find(f"{{{TEI}}}text/{{{TEI}}}body/{{{TEI}}}div")
    places = [
        place
        for segment in unit["languages"][
            "he" if unit.get("lesson") is not None or unit.get("blocks") else lang
        ]
        for place in _places(segment)
    ]
    if places:
        first = min(places, key=lambda p: scan_number(p["scan"]))
        opening_page_context(div, first, IDENTIFIER)
    return root
