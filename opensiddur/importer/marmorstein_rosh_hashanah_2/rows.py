"""Build the row-recipe modules of scans 313–356 (Minchah and Shabbat Shuvah).

These modules were first written by a staging script whose builder took, for
each module, a list of rows: each row lists, per language, the printed items it
holds, each with the scan it is printed on. A row whose items in both languages
include text is an alignment paragraph, a prayer part shared by the two
languages. This stage is that builder, reading the rows from the batch's
``production_recipe.json`` (``row_modules``).

An item is one of:

- ``{"scan", "text"}``: printed words, a ``seg`` in the row's paragraph;
- ``{"scan", "quote", "source"}``: a bounded biblical quotation, with its own
  chapter and verse milestones (``source`` is a ``bible:`` URN of one verse);
- ``{"scan", "stanza", "corresp"}``: a stanza of a poem;
- ``{"scan", "note", "type", "language"}``: a printed rubric (``type`` is
  ``instruction`` or ``description``), outside the paragraph;
- ``{"scan", "role"}``: a printed speaker label, as printed (``ח׳``, ``קו״ח``);
- ``{"scan", "cite", "source"}``: a printed citation, a standOff note on the
  verse milestone of the next quotation.

A row may give its paragraph a ``corresp`` per language.

``--check`` compares each built module with the committed file, as the
``modules`` stage does.
"""

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

from lxml import etree

from opensiddur.common.constants import PROJECT_DIRECTORY, SOURCETEXTS_ROOT
from opensiddur.importer.marmorstein_rosh_hashanah_1.build import feature_structures
from opensiddur.importer.scan.authoring import (
    TEI,
    XML,
    J,
    WouldChangeExisting,
    apply_corrections,
    element,
    normalized_xml,
    write_documents,
)
from opensiddur.importer.util.internet_archive import page_image_url
from opensiddur.importer.util.validation import validate

from . import BOOK, IDENTIFIER, PROJECTS
from .modules import compare, header_factory, pretty_lines

BIBLE = "urn:x-opensiddur:text:bible:"
ROLE = "urn:x-opensiddur:instruction:role/"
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


BATCH = "minchah_and_shabbat_teshuvah_s313_s356"
#: The batches this stage builds, each from its production_recipe.json.
BATCHES = (BATCH, "appendices_s357_s385")


class Builder:
    def __init__(self, folios):
        self.folios = folios

    def page(self, parent, scan, *, front=False):
        attributes = {
            "ed": "1965",
            "n": self.folios[scan],
            "facs": page_image_url(IDENTIFIER, scan - 1, size=""),
        }
        if front:
            pb = etree.Element(f"{{{TEI}}}pb", attributes)
            pb.tail, parent.text = parent.text, None
            parent.insert(0, pb)
            return pb
        return element(parent, "pb", **attributes)

    def note(self, parent, item):
        note = element(parent, "note", type=item["type"])
        note.set(XML + "lang", item["language"])
        if item["language"] == "en":
            mixed_english(note, item["note"])
        else:
            note.text = item["note"]
        self.page(note, item["scan"], front=True)

    def role(self, parent, item):
        form = item["role"]
        kind, expansion = ROLE_FORMS[form]
        note = element(parent, "note", type="description")
        note.set(XML + "lang", "he")
        self.page(note, item["scan"])
        if kind:
            note.set("corresp", ROLE + kind)
        if kind and expansion and expansion != form:
            choice = element(note, "choice")
            element(choice, "abbr", form)
            element(choice, "expan", expansion)
        else:
            note[-1].tail = form

    def quotation(self, paragraph, item, discriminator):
        book, chapter, verse = item["source"].removeprefix(BIBLE).split("/")
        urn = f"{discriminator}/quotation/{book}/{chapter}_v{verse}"
        scope = element(paragraph, "seg", type="quotation", source=item["source"])
        element(scope, "milestone", unit="chapter", corresp=urn, n=chapter)
        element(scope, "milestone", unit="verse", corresp=urn + "/" + verse, n=verse)
        _append(scope, item["quote"])
        element(scope, "milestone", unit="verse")
        element(scope, "milestone", unit="chapter")
        return urn + "/" + verse

    def row(self, parent, root, part, items, citations, corresp=None):
        paragraph = None
        last_scan = None
        for item in items:
            if "note" in item:
                self.note(parent, item)
                continue
            if "role" in item:
                self.role(parent, item)
                continue
            if "cite" in item:
                citations.append(item)
                continue
            if paragraph is None:
                paragraph = element(parent, "p")
                if corresp:
                    paragraph.set("corresp", corresp)
                if part:
                    element(paragraph, "milestone", unit="prayer-part", corresp=part)
            if last_scan != item["scan"]:
                self.page(paragraph, item["scan"])
            last_scan = item["scan"]
            if "quote" in item:
                verse = self.quotation(
                    paragraph, item, (part or root) + "/s" + str(item["scan"])
                )
                for citation in citations:
                    citation.setdefault("target", verse)
                words = item["quote"]
            elif "stanza" in item:
                element(paragraph, "milestone", unit="stanza", corresp=item["corresp"])
                element(paragraph, "seg", item["stanza"])
                words = item["stanza"]
            else:
                element(paragraph, "seg", item["text"])
                words = item["text"]
            paragraph[-1].tail = "" if words.endswith("־") else " "
        if (
            paragraph is not None
            and paragraph.find(f'{{{TEI}}}milestone[@unit="stanza"]') is not None
        ):
            element(paragraph, "milestone", unit="stanza")
        if paragraph is not None and part:
            element(paragraph, "milestone", unit="prayer-part")

    def module(self, module, lang):
        """One language of a row module, or None when it prints nothing there."""
        rows = module["rows"]
        scans = [item["scan"] for row in rows for item in row.get(lang, [])]
        if not scans:
            return None
        project = PROJECTS[lang]
        root, body = header_factory()(
            lang, project, module["title"][lang], module["urn"]
        )
        bibl = root.find(f".//{{{TEI}}}sourceDesc/{{{TEI}}}bibl")
        element(
            bibl,
            "biblScope",
            unit="pages",
            **{"from": self.folios[min(scans)], "to": self.folios[max(scans)]},
        )
        div = element(body, "div", corresp=module["urn"])
        div.set("facs", page_image_url(IDENTIFIER, min(scans) - 1, size=""))
        if module.get("source"):
            div.set("source", module["source"])
        citations = []
        for row in rows:
            part = module["urn"] + "/" + row["part"] if row.get("part") else None
            self.row(
                div,
                module["urn"],
                part,
                row.get(lang, []),
                citations,
                row.get("corresp", {}).get(lang),
            )
        if citations:
            standoff = etree.Element(f"{{{TEI}}}standOff", type="notes")
            root.insert(1, standoff)
            for citation in citations:
                if "target" not in citation:
                    raise ValueError(
                        f"{module['stem']}: citation {citation['cite']!r} has no "
                        "quotation after it"
                    )
                note = element(standoff, "note", type="citation")
                note.set("target", citation.pop("target"))
                paragraph = element(note, "p")
                element(paragraph, "ref", citation["cite"], target=citation["source"])
        return root

    def lesson(self, lesson):
        """A continuous reading of Scripture (Torah lesson or haftarah), Hebrew only.

        ``verses`` lists each verse as ``[chapter, verse, runs]``, a run being
        ``[scan, words]``; ``aliyot`` maps a verse to the rubric printed before
        it; ``textual_notes`` are ``[chapter, verse, text]``; an optional
        ``citation`` is printed for the whole reading.
        """
        urn, book = lesson["urn"], lesson["book"]
        scans = sorted({scan for _, _, runs in lesson["verses"] for scan, _ in runs})
        project = PROJECTS["he"]
        root, body = header_factory()("he", project, lesson["title"]["he"], urn)
        element(
            root.find(f".//{{{TEI}}}sourceDesc/{{{TEI}}}bibl"),
            "biblScope",
            unit="pages",
            **{"from": self.folios[scans[0]], "to": self.folios[scans[-1]]},
        )
        div = element(body, "div", corresp=urn)
        div.set("facs", page_image_url(IDENTIFIER, scans[0] - 1, size=""))
        aliyot = {int(verse): text for verse, text in lesson.get("aliyot", {}).items()}
        active = previous_page = paragraph = None
        for chapter, verse, runs in lesson["verses"]:
            chapter_urn = f"{urn}/quotation/{book}/{chapter}"
            if paragraph is not None and aliyot.get(verse):
                element(paragraph, "milestone", unit="verse")
                note = element(div, "note", aliyot[verse], type="instruction")
                note.set(XML + "lang", "he")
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
            seg = element(paragraph, "seg", source=f"{BIBLE}{book}/{chapter}/{verse}")
            for scan, words in runs:
                if scan != previous_page:
                    self.page(seg, scan)
                previous_page = scan
                _append(seg, words)
                if words and not words.endswith("־"):
                    _append(seg, " ")
            seg.tail = " "
        element(paragraph, "milestone", unit="verse")
        element(paragraph, "milestone", unit="chapter")
        standoff = None
        if lesson.get("citation") or lesson.get("textual_notes"):
            standoff = etree.Element(f"{{{TEI}}}standOff", type="notes")
            root.insert(1, standoff)
        for chapter, verse, text in lesson.get("textual_notes", []):
            note = element(
                standoff,
                "note",
                type="textual",
                target=f"{urn}/quotation/{book}/{chapter}/{verse}",
            )
            element(note, "p", text)
        if lesson.get("citation"):
            chapter, verse, _ = lesson["verses"][0]
            note = element(standoff, "note", type="citation", target=urn)
            element(
                element(note, "p"),
                "ref",
                lesson["citation"],
                target=f"{BIBLE}{book}/{chapter}/{verse}",
            )
        return root

    def blocks(self, module):
        """A Hebrew module built from a sequence of blocks (the Shema).

        A block is ``{"row": items}`` (a row, as in ``row_modules``, without an
        alignment part), ``{"condition": id, "conditions": [...], "negate": bool}``
        opening a condition scope, ``{"end_condition": id}`` closing it, or
        ``{"reading": ...}``: one paragraph of whole verses of a chapter, with
        ``book``, ``chapter``, the ``scan`` it begins on, the chapter milestone's
        ``chapter_corresp``, its ``verses`` as ``[verse, runs]`` (a run is
        ``[scan, words]``; runs are joined as printed, a page break between
        runs on different scans) and an optional printed ``citation``.
        """
        urn = module["urn"]
        scans = []
        for block in module["blocks"]:
            scans += [item["scan"] for item in block.get("row", [])]
            if "reading" in block:
                scans += [
                    scan for _, runs in block["reading"]["verses"] for scan, _ in runs
                ]
        project = PROJECTS["he"]
        root, body = header_factory()("he", project, module["title"]["he"], urn)
        element(
            root.find(f".//{{{TEI}}}sourceDesc/{{{TEI}}}bibl"),
            "biblScope",
            unit="pages",
            **{"from": self.folios[min(scans)], "to": self.folios[max(scans)]},
        )
        div = element(body, "div", corresp=urn)
        div.set("facs", page_image_url(IDENTIFIER, min(scans) - 1, size=""))
        citations = []
        for block in module["blocks"]:
            if "row" in block:
                if any("cite" in item for item in block["row"]):
                    raise ValueError(f"{module['stem']}: cite a reading, not a row")
                self.row(div, urn, None, block["row"], [])
            elif "condition" in block:
                conditional = element(div, "j:conditional")
                conditional.set(XML + "id", block["condition"])
                feature_structures(
                    element(conditional, "j:none" if block.get("negate") else "j:all"),
                    block["conditions"],
                )
            elif "end_condition" in block:
                element(div, "j:endConditional", target="#" + block["end_condition"])
            else:
                reading = block["reading"]
                book, chapter = reading["book"], reading["chapter"]
                paragraph = element(div, "p")
                self.page(paragraph, reading["scan"])
                element(
                    paragraph,
                    "milestone",
                    unit="chapter",
                    corresp=reading["chapter_corresp"],
                    n=str(chapter),
                )
                page = reading["scan"]
                for index, (verse, runs) in enumerate(reading["verses"]):
                    verse_urn = f"{urn}/reading/{book}/{chapter}/{verse}"
                    source = f"{BIBLE}{book}/{chapter}/{verse}"
                    if index == 0 and reading.get("citation"):
                        citations.append((reading["citation"], verse_urn, source))
                    element(
                        paragraph,
                        "milestone",
                        unit="verse",
                        corresp=verse_urn,
                        n=str(verse),
                    )
                    seg = element(paragraph, "seg", source=source)
                    for scan, words in runs:
                        if scan != page:
                            self.page(seg, scan)
                            page = scan
                        _append(seg, words)
                    seg.tail = " "
                element(paragraph, "milestone", unit="verse")
                element(paragraph, "milestone", unit="chapter")
        if citations:
            standoff = etree.Element(f"{{{TEI}}}standOff", type="notes")
            root.insert(1, standoff)
            for citation, verse_urn, source in citations:
                note = element(standoff, "note", type="citation", target=verse_urn)
                element(element(note, "p"), "ref", citation, target=source)
        return root


DAY_ONE_PROJECT = "prayerbook_for_the_new_year-heidenheim-1965-he"


def remapped(donor, spec, folios, reprinted=frozenset()):
    """A first-day module reprinted in this volume, on this volume's pages.

    ``donor`` is the first-day module as its importer writes it. ``scans`` maps
    each first-day scan to the scan of this volume that reprints it.
    Optionally the reprint gets its own ``urn`` (replacing the donor's
    throughout), one printed ``folio`` for every page break, a div ``source``,
    and ``pages_in_paragraph`` puts the div's page breaks at the start of its
    first paragraph. ``readings`` are where this printing differs from the
    first day's: each ``first_day`` text (NFKD) is replaced by the ``printed``
    one, and must occur once. A transclusion pinned to a URN that a module this
    volume also reprints defines (``reprinted``) points at the reprint.
    """
    root = etree.fromstring(normalized_xml(donor).encode("utf-8"))
    project = PROJECTS["he"]
    scans = {int(first): int(second) for first, second in spec["scans"].items()}
    header = root.find(f"{{{TEI}}}teiHeader")
    for edition in header.iter(f"{{{TEI}}}edition"):
        edition.text = edition.text.replace(
            "sources/marmorstein_rosh_hashanah_1/",
            "sources/marmorstein_rosh_hashanah_2/",
        )
    for pointer in header.iter(f"{{{TEI}}}ptr"):
        pointer.set(
            "target",
            pointer.get("target")
            .replace(f"/{DAY_ONE_PROJECT}/", f"/{project}/")
            .replace("#project_source_bibl", "#day_two_source_bibl"),
        )
    for idno in header.iter(f"{{{TEI}}}idno"):
        if idno.get("type") == "urn":
            idno.text = idno.text.replace("@" + DAY_ONE_PROJECT, "@" + project)
    for scope in header.iter(f"{{{TEI}}}biblScope"):
        if scope.get("unit") == "pages":
            scope.set("from", folios[min(scans.values())])
            scope.set("to", folios[max(scans.values())])
    for node in root.iter():
        facs = node.get("facs") or ""
        match = re.search(r"day-one.*/n(\d+)\.jpg", facs)
        if match:
            scan = scans[int(match[1]) + 1]
            node.set("facs", page_image_url(IDENTIFIER, scan - 1, size=""))
            if node.get("n") and folios.get(scan):
                node.set("n", folios[scan])
            elif node.get("n"):
                # An unnumbered page of this volume.
                del node.attrib["n"]
    div = root.find(f"{{{TEI}}}text/{{{TEI}}}body/{{{TEI}}}div")
    if spec.get("opening_page", True) and not any(
        child.tag == f"{{{TEI}}}pb" for child in div
    ):
        first = min(scans.values())
        pb = etree.Element(
            f"{{{TEI}}}pb",
            ed="1965",
            **({"n": folios[first]} if folios.get(first) else {}),
            facs=page_image_url(IDENTIFIER, first - 1, size=""),
        )
        div.insert(0, pb)
    if spec.get("folio"):
        for pb in root.iter(f"{{{TEI}}}pb"):
            if pb.get("n"):
                pb.set("n", spec["folio"])
        for scope in header.iter(f"{{{TEI}}}biblScope"):
            if scope.get("unit") == "pages":
                scope.set("from", spec["folio"])
                scope.set("to", spec["folio"])
    for node in root.iter(f"{{{J}}}transclude"):
        for key in ("target", "targetEnd"):
            urn, at, pinned = (node.get(key) or "").partition("@")
            # Exactly a URN a reprint defines: a chapter's URN does not stand
            # for its verses, whose homes may be modules this volume does not
            # reprint.
            if pinned == DAY_ONE_PROJECT and urn in reprinted:
                node.set(key, urn + at + project)
    if spec.get("urn"):
        old = div.get("corresp")

        def renamed(value):
            for prefix in ("", "#"):
                if value == prefix + old or value.startswith(prefix + old + "/"):
                    return prefix + spec["urn"] + value[len(prefix + old) :]
            return value

        for node in root.iter():
            for key, value in node.items():
                node.set(key, renamed(value))
        for idno in header.iter(f"{{{TEI}}}idno"):
            if idno.get("type") == "urn" and idno.text.startswith(old + "@"):
                idno.text = spec["urn"] + idno.text[len(old) :]
    if spec.get("source"):
        div.set("source", spec["source"])
    if spec.get("pages_in_paragraph"):
        paragraph = div.find(f".//{{{TEI}}}p")
        breaks = [child for child in div if child.tag == f"{{{TEI}}}pb"]
        for pb in breaks:
            if pb.tail and pb.tail.strip():
                raise ValueError(f"{spec['stem']}: text after a div page break")
            div.remove(pb)
            pb.tail = None
        if breaks:
            breaks[-1].tail, paragraph.text = paragraph.text, None
            for index, pb in enumerate(breaks):
                paragraph.insert(index, pb)
    for reading in spec.get("readings", []):
        before, after = (
            unicodedata.normalize("NFKD", reading[key])
            for key in ("first_day", "printed")
        )
        places = [
            (node, attribute)
            for node in root.find(f"{{{TEI}}}text").iter()
            for attribute in ("text", "tail")
            if before in (getattr(node, attribute) or "")
        ]
        if len(places) != 1 or getattr(*places[0]).count(before) != 1:
            raise ValueError(f"{spec['stem']}: reading {before!r} must occur once")
        node, attribute = places[0]
        setattr(node, attribute, getattr(node, attribute).replace(before, after))
    return root


#: The batch records that give printed pages pages.json leaves out.
PAGE_RECORDS = (
    f"batches/{BATCH}/inventory_candidate.json",
    "batches/appendices_s357_s385/scan_evidence.json",
)


def folios(book):
    """Printed page of each scan, from ``pages.json`` and the batch page records."""
    result = {}
    if (book / "pages.json").exists():
        pages = json.loads((book / "pages.json").read_text(encoding="utf-8"))["pages"]
        result = {
            page["scan_page"]: page["printed_page"]
            for page in pages
            if page["printed_page"] is not None
        }
    for name in PAGE_RECORDS:
        path = book / name
        if not path.exists():
            continue
        records = json.loads(path.read_text(encoding="utf-8"))
        for record in records.values() if isinstance(records, dict) else records:
            scan, page = record["scan_page"], record["printed_page"]
            if result.setdefault(scan, page) != page:
                raise ValueError(f"Scan {scan}: printed page {page} or {result[scan]}")
    return result


def documents(source, project_directory, batches=BATCHES):
    """(batch, path, root) for every module the recipes of ``batches`` describe."""
    builder = Builder(folios(source))
    recipes = {}
    for batch in batches:
        path = source / "batches" / batch / "production_recipe.json"
        if path.exists():
            recipes[batch] = json.loads(path.read_text(encoding="utf-8"))
    specs = [s for r in recipes.values() for s in r.get("remapped_modules", [])]
    donors = first_day_modules(source, project_directory) if specs else {}
    # Every URN a reprinted module defines, on its divs or its milestones.
    reprinted = frozenset(
        node.get("corresp")
        for spec in specs
        for node in donors[spec["donor"]].find(f"{{{TEI}}}text").iter()
        if isinstance(node.tag, str) and node.get("corresp", "").startswith("urn:")
    )
    result, seen = [], set()
    for batch, recipe in recipes.items():
        for key, (target, root) in batch_documents(
            recipe, builder, donors, project_directory, reprinted
        ).items():
            if key in seen:
                raise ValueError(f"Two modules write {key}")
            seen.add(key)
            result.append((batch, target, root))
    return result


def first_day_modules(source, project_directory):
    """The first-day Hebrew modules, as the first-day importer builds them."""
    from opensiddur.importer.marmorstein_rosh_hashanah_1 import BOOK as DAY_ONE
    from opensiddur.importer.marmorstein_rosh_hashanah_1.build import build_documents

    first_day, _, _ = build_documents(source.parent / DAY_ONE, project_directory)
    return {
        path.stem: root
        for path, root in first_day
        if path.parent.name == DAY_ONE_PROJECT
    }


def batch_documents(recipe, builder, donors, project_directory, reprinted=frozenset()):
    built = {}
    for module in recipe.get("row_modules", []):
        for lang, project in PROJECTS.items():
            root = builder.module(json.loads(json.dumps(module)), lang)
            if root is None:
                continue
            key = f"{project}/{module['stem']}.xml"
            if key in built:
                raise ValueError(f"Two row modules write {key}")
            built[key] = (project_directory / key, root)
    for spec in recipe.get("remapped_modules", []):
        key = f"{PROJECTS['he']}/{spec['stem']}.xml"
        if key in built:
            raise ValueError(f"Two modules write {key}")
        built[key] = (
            project_directory / key,
            remapped(donors[spec["donor"]], spec, builder.folios, reprinted),
        )
    for module in recipe.get("block_modules", []):
        key = f"{PROJECTS['he']}/{module['stem']}.xml"
        if key in built:
            raise ValueError(f"Two modules write {key}")
        built[key] = (project_directory / key, builder.blocks(module))
    for lesson in recipe.get("lessons", []):
        key = f"{PROJECTS['he']}/{lesson['stem']}.xml"
        if key in built:
            raise ValueError(f"Two modules write {key}")
        built[key] = (project_directory / key, builder.lesson(lesson))
    apply_corrections(
        {key: root for key, (_, root) in built.items()},
        recipe.get("corrections", []),
    )
    return built


def nfd(xml):
    return unicodedata.normalize("NFD", xml)


def nfkd(xml):
    return "\u00a0".join(
        unicodedata.normalize("NFKD", part) for part in xml.split("\u00a0")
    )


def _without_blank_text(xml):
    root = etree.fromstring(xml.encode("utf-8"))
    for node in root.iter():
        # Indentation only: whitespace with a line break. A single space between
        # words is text.
        if node.text and "\n" in node.text and not node.text.strip() and len(node):
            node.text = None
        if node.tail and "\n" in node.tail and not node.tail.strip():
            node.tail = None
    return etree.tostring(root, method="c14n2").decode("utf-8")


def serialization_only(built, committed):
    """How a committed file that differs from the build differs only in form.

    'unicode' when it keeps the code points it was first built from (every
    module is written NFKD-normalized), 'whitespace' when it also has
    indentation inside mixed content, else None.
    """
    # Canonical decomposition only: a compatibility character (a presentation
    # form, a thin space) in the committed file is a real difference.
    if compare(nfd(built), nfd(committed)) == "equal":
        return "unicode"
    if _without_blank_text(nfd(built)) == _without_blank_text(nfd(committed)):
        return "whitespace"
    return None


def check(source, project_directory, *, show_diff=False):
    import difflib

    counts = {}
    for batch, path, root in documents(source, project_directory):
        built = normalized_xml(root)
        if not path.exists():
            status = "missing"
        else:
            committed = path.read_text(encoding="utf-8")
            status = compare(built, committed)
            if status != "equal":
                status = serialization_only(built, committed) or status
        counts.setdefault(batch, {}).setdefault(status, 0)
        counts[batch][status] += 1
        if status != "equal":
            print(f"{status}\t{path.relative_to(project_directory)}")
            if show_diff and status != "missing":
                print(
                    "".join(
                        difflib.unified_diff(
                            pretty_lines(committed),
                            pretty_lines(built),
                            "committed",
                            "built",
                            n=1,
                        )
                    )
                )
    return counts


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, default=SOURCETEXTS_ROOT)
    parser.add_argument("--project-directory", type=Path, default=PROJECT_DIRECTORY)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--overwrite", action="store_true")
    parser.add_argument("--diff", action="store_true")
    args = parser.parse_args(argv)
    if args.diff and not args.check:
        parser.error("--diff needs --check")
    source = args.source_root / BOOK
    if args.check:
        counts = check(source, args.project_directory, show_diff=args.diff)
        for batch, statuses in counts.items():
            print(batch, statuses)
        return 0 if all(set(s) == {"equal"} for s in counts.values()) else 1
    try:
        written = write_documents(
            [
                (path, root)
                for _, path, root in documents(source, args.project_directory)
            ],
            validator=validate,
            overwrite=args.overwrite,
        )
    except WouldChangeExisting as refusal:
        print(f"Nothing written: {refusal}", file=sys.stderr)
        return 1
    for path in written:
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
