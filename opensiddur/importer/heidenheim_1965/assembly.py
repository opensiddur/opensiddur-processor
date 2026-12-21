"""The ``assembly`` stage of a Heidenheim–Marmorstein volume: assemble its
service spines from its service recipes. What a volume adds is its `Stage`
(:mod:`.modules`): its projects and module header, the printed pages of its
scans, its index's front matter and the first-day texts it prints in place.

The book's ``assembly.json`` names each spine (one file per language), its URN,
title and *sections*. A section is a service recipe named by its path:
``readings/services/<name>`` in ``readings.json``, or ``assembly/<name>`` (a
section read back from a committed spine; ``assembly/<name>/<key>`` where one file
holds many spines' sections by key); it is either the spine's opening section, or is appended to the group (``into``,
an ``xml:id``) that an earlier section made, optionally inside an unnamed
``div`` (``wrap``). A spine read back may also keep, per language, its ``front``
matter and its ``standoff`` (after the text) or ``standoff_before_text`` elements
as committed markup.

A service recipe is a group: ``{"id", "steps": [...]}`` with optional ``corresp``,
``title`` (``[he, en]``, a printed heading set as ``head``), ``head`` (heading
markup, or a language's markup by language), ``heading`` (a
heading module, by stem, transcluded instead), ``declare`` (``[type, features]``,
a ``j:declare`` around the group's steps) and ``expanded_only`` (left out of the
documentary spine). A step is

- a module stem: a transclusion of the module, where it has that language;
- ``{"module", "part", "targetEnd"}``: a range of a module's parts;
- ``{"notes": [keys]}``: the rubrics with those keys, from readings.json's
  ``service_rubrics`` (with ``language_spans`` or ``abbreviations`` as a unit's
  rubric has them),
  printed on this language's pages (a page break precedes a rubric
  printed on a new scan);
- a group;
- an explicit item (sections read back from a spine): ``{"transclude": urn,
  "end"?, "project"?}``, ``{"note": xml, "type", "language", "scan"?, ...}``,
  ``{"pb": scan}``, ``{"conditional": id, "condition": xml}``,
  ``{"end_conditional": id}`` and ``{"xml": fragment}`` for anything else;
- ``{"remapped": stem}``: the content of a first-day text this volume reprints
  in place (its ``reprinted_modules`` entry in readings.json, with ``in_place``),
  set in the Hebrew spine with no file of its own (#451).
  Such a section is stored per language (``{"he": [groups], "en": [groups]}``).

Heading modules (``headings`` in the manifest) hold a printed heading per
language. ``extracts`` expose an exact text span of a first-day file as a
document of its own (``extract_document``): the expanded second night's Titqabbal,
from the first day's Kaddish. ``--check`` compares each built file with the committed one.
"""

import argparse
import functools
import json
import re
import sys
from copy import deepcopy
from pathlib import Path

from lxml import etree

from opensiddur.common.constants import PROJECT_DIRECTORY, SOURCETEXTS_ROOT
from opensiddur.importer.heidenheim_1965.canonical_printings import (
    bindings as printing_bindings,
)
from opensiddur.importer.heidenheim_1965.canonical_printings import (
    guards as printing_guards,
)
from opensiddur.importer.heidenheim_1965.realizations import caller_declarations
from opensiddur.importer.heidenheim_1965.text_urns import renamed
from opensiddur.importer.scan import roundtrip
from opensiddur.importer.scan.authoring import (
    TEI,
    XML,
    J,
    WouldChangeExisting,
    conditional,
    declaration,
    element,
    page_break,
    rubric_note,
    write_documents,
)
from opensiddur.importer.util.expanded_pages import drop_page_breaks
from opensiddur.importer.util.internet_archive import page_image_url
from opensiddur.importer.util.validation import validate

from .modules import folios, load_readings, placed_printing, stage_renamed
from .units import rubric_words

NOTE_TYPES = {"instruction": "instruction", "editorial_note": "description"}
#: Rubric kinds the documentary spine leaves out (headings are their own modules).
SKIPPED_KINDS = {"heading", "running_header"}
SIDDUR = "urn:x-opensiddur:text:siddur:"
#: Elements whose spaces are the text's.
MIXED = {f"{{{TEI}}}{name}" for name in ("p", "l", "head", "note", "seg", "ab")}
FRAGMENT = f'<f xmlns:tei="{TEI}" xmlns:j="{J}" xmlns="{TEI}">{{}}</f>'


def scan_page(page):
    """The scan a page break's image shows, whatever its size."""
    return re.sub(r"_[a-z]+(\.jpg)$", r"\1", page.get("facs", "")) or None


def place_nodes(parent, nodes):
    """Append an in-place occurrence's content to `parent`, in a spine.

    Its page break marks a new page: one on the page the spine is already on is
    left out. Returns the scan of the last page break placed, or None.
    """
    pages = list(parent.getroottree().getroot().iter(f"{{{TEI}}}pb"))
    current = scan_page(pages[-1]) if pages else None
    started = None
    for node in nodes:
        if node.tag == f"{{{TEI}}}pb":
            if scan_page(node) == current:
                continue
            current = scan_page(node)
            started = scan_number(node)
        parent.append(node)
    return started


def own_ids(root, stem):
    """Give the ids in a placed module's content its stem, so that they stay unique
    in the spine (a module numbers its own declarations from 0)."""
    renamed = {}
    for node in root.iter():
        identifier = node.get(XML + "id") if isinstance(node.tag, str) else None
        if identifier and not identifier.startswith(stem):
            renamed[identifier] = f"{stem}_{identifier}"
            node.set(XML + "id", renamed[identifier])
    for node in root.iter():
        target = node.get("target") if isinstance(node.tag, str) else None
        if target and target.startswith("#") and target[1:] in renamed:
            node.set("target", "#" + renamed[target[1:]])


def repeated_ids(root, nodes):
    """Number the ids of an in-place occurrence placed again in one document
    (the expanded mahzor says a printing in the silent prayer and in its
    repetition): the second gets ``_2``, and so on."""
    taken = {
        node.get(XML + "id")
        for node in root.iter()
        if isinstance(node.tag, str) and node.get(XML + "id")
    }
    renamed = {}
    for top in nodes:
        for node in top.iter():
            identifier = node.get(XML + "id") if isinstance(node.tag, str) else None
            if identifier in taken:
                number = 2
                while f"{identifier}_{number}" in taken:
                    number += 1
                renamed[identifier] = f"{identifier}_{number}"
                node.set(XML + "id", renamed[identifier])
                taken.add(renamed[identifier])
    for top in nodes:
        for node in top.iter():
            target = node.get("target") if isinstance(node.tag, str) else None
            if target and target.startswith("#") and target[1:] in renamed:
                node.set("target", "#" + renamed[target[1:]])


def scan_number(page):
    """The scan (1-based) of a page break's image: Archive leaf ``n`` is scan n+1."""
    match = re.search(r"/n(\d+)(?:_[a-z]+)?\.jpg$", page.get("facs", ""))
    if not match:
        raise ValueError(f"A placed page break needs a scan image: {page.get('facs')}")
    return int(match.group(1)) + 1


def fragment(parent, xml):
    """Append the TEI fragment ``xml`` (text and elements) to ``parent``."""
    holder = etree.fromstring(FRAGMENT.format(xml))
    if holder.text:
        if len(parent):
            parent[-1].tail = (parent[-1].tail or "") + holder.text
        else:
            parent.text = (parent.text or "") + holder.text
    for child in holder:
        parent.append(child)


class Spine:
    """One language of one documentary spine."""

    def __init__(
        self, lang, units, folios, headings, readings=None, placed=None, *, stage
    ):
        self.stage = stage
        self.lang = lang
        #: ``placed()``: stem -> root of each reprint printed in place.
        self.placed = placed
        self.readings = readings
        self.project = stage.projects[lang]
        self.units = units
        self.folios = folios
        self.headings = headings
        self.page = None
        self.notes = {}

    def transclude(self, parent, target, end=None, project=None):
        project = self.project if project is None else project
        attributes = {
            "type": "external",
            "target": target + ("@" + project if project else ""),
        }
        if end:
            attributes["targetEnd"] = end
        element(parent, "j:transclude", **attributes)

    def place(self, parent, nodes):
        """Append an in-place occurrence's content (`place_nodes`); a page it
        starts is the spine's current page."""
        repeated_ids(parent.getroottree().getroot(), nodes)
        scan = place_nodes(parent, nodes)
        if scan is not None:
            self.page = scan

    @staticmethod
    def printed_in(parent, unit):
        """Refuse a printing placed outside the section it names.

        A book whose sections are coarser (the expanded mahzor's service) may hold
        it in a section that contains the named one.
        """
        sections = [
            div.get("corresp")[len(SIDDUR) :]
            for div in (parent, *parent.iterancestors())
            if div.tag == f"{{{TEI}}}div"
            and (div.get("corresp") or "").startswith(SIDDUR)
        ]
        if not sections or not (
            unit["printing"] == sections[0]
            or unit["printing"].startswith(sections[0] + "/")
        ):
            raise ValueError(
                f"{unit['stem']}: printed in {sections[0] if sections else 'no section'}, "
                f"not {unit['printing']}"
            )

    def page_break(self, parent, scan):
        page_break(
            parent,
            self.stage.identifier,
            scan,
            printed=self.folios[scan],
            ed="1965",
            size="",
        )

    def rubric(self, parent, note):
        if self.page is not None and note["scan"] != self.page:
            self.page_break(parent, note["scan"])
        self.page = note["scan"]
        interpreted = any(note.get(key) for key in ("language_spans", "abbreviations"))
        written = rubric_note(
            parent,
            note["language"],
            None if interpreted else note["text"],
            kind=NOTE_TYPES[note["kind"]],
            facs=page_image_url(self.stage.identifier, note["scan"] - 1, size=""),
        )
        if interpreted:
            # Words in another language, or abbreviations, as a unit's rubric has them.
            rubric_words(written, note, note["language"])

    def explicit_note(self, parent, item):
        note = element(parent, "note")
        if item.get("type"):
            note.set("type", item["type"])
        if item.get("language"):
            note.set(XML + "lang", item["language"])
        for key in ("facs_scan", "corresp", "resp"):
            if key in item:
                value = item[key]
                if key == "facs_scan":
                    note.set(
                        "facs",
                        page_image_url(self.stage.identifier, value - 1, size=""),
                    )
                else:
                    note.set(key, value)
        fragment(note, item["note"])

    def steps(self, parent, steps):
        for step in steps:
            if isinstance(step, dict) and step.get("expanded_only"):
                continue
            if isinstance(step, str):
                unit = self.units[step]
                if not unit["languages"].get(self.lang):
                    continue
                if unit.get("in_place"):
                    # A printing of other texts: placed here, with no module.
                    pages, nodes = placed_printing(
                        unit, self.readings, self.lang, self.stage
                    )
                    self.place(parent, nodes)
                    if pages is not None:
                        # Its pages are its home's, named by the section printing it
                        # here; the spine goes on from the last of them.
                        self.printed_in(parent, unit)
                        self.page = scan_number(pages[-1][0])
                else:
                    self.transclude(parent, unit["urn"])
            elif "notes" in step:
                for key in step["notes"]:
                    for note in self.notes.get(key, []):
                        if (
                            note["witness"] != self.lang
                            or note["kind"] in SKIPPED_KINDS
                        ):
                            continue
                        if note["kind"] not in NOTE_TYPES:
                            raise ValueError(
                                f"Rubric {key}: unknown kind {note['kind']}"
                            )
                        self.rubric(parent, note)
            elif "module" in step:
                unit = self.units[step["module"]]
                if unit["languages"].get(self.lang):
                    end = step.get("targetEnd")
                    self.transclude(
                        parent,
                        unit["urn"] + "/" + step["part"],
                        unit["urn"] + "/" + end if end else None,
                    )
            elif "steps" in step:
                self.group(parent, step)
            elif "transclude" in step:
                self.transclude(
                    parent, step["transclude"], step.get("end"), step.get("project")
                )
            elif "note" in step:
                self.explicit_note(parent, step)
            elif "remapped" in step:
                if self.lang == "he":
                    # Its module's content, without the module: a place's
                    # declarations, rubrics and transclusions of its texts.
                    root = self.placed()[step["remapped"]]
                    div = deepcopy(
                        root.find(f"{{{TEI}}}text/{{{TEI}}}body/{{{TEI}}}div")
                    )
                    own_ids(div, step["remapped"])
                    # A subdivision of the module is not one of the spine's: in a
                    # spine's section, its text could not follow it (TEI div).
                    for inner in list(div.iterdescendants(f"{{{TEI}}}div")):
                        if inner.get("corresp"):
                            continue
                        position = inner.getparent().index(inner)
                        for offset, child in enumerate(list(inner)):
                            inner.getparent().insert(position + offset, child)
                        inner.getparent().remove(inner)
                    # Its file's layout is not the spine's: the spine is laid
                    # out anew, but for the words' own spaces.
                    for node in div.iter():
                        if not isinstance(node.tag, str) or any(
                            a.tag in MIXED for a in (node, *node.iterancestors())
                        ):
                            continue
                        if not (node.text or "").strip():
                            node.text = None
                        for child in node:
                            if not (child.tail or "").strip():
                                child.tail = None
                    self.place(parent, list(div))
            elif "pb" in step:
                self.page_break(parent, step["pb"])
                self.page = step["pb"]
            elif "conditional" in step:
                fragment(conditional(parent, step["conditional"]), step["condition"])
            elif "end_conditional" in step:
                element(
                    parent, "j:endConditional", target="#" + step["end_conditional"]
                )
            elif "xml" in step:
                fragment(parent, step["xml"])
            else:
                raise ValueError(f"Unknown service step: {step}")

    def group(self, parent, group):
        if group.get("expanded_only"):
            return None
        div = element(parent, "div")
        if group.get("id"):
            div.set(XML + "id", group["id"])
        if group.get("corresp"):
            div.set("corresp", group["corresp"])
        if group.get("heading"):
            heading = self.headings[group["heading"]]
            if self.lang in heading["head"]:
                self.transclude(div, heading["urn"])
        elif group.get("title") and group["title"][0 if self.lang == "he" else 1]:
            head = element(div, "head", group["title"][0 if self.lang == "he" else 1])
            head.set(XML + "lang", self.lang)
        elif group.get("head"):
            # Printed or editorial heading markup: one for every language, or
            # one per language.
            head = group["head"]
            if isinstance(head, dict):
                head = head.get(self.lang)
            if head:
                fragment(div, head)
        if group.get("declare"):
            kind, features = group["declare"]
            declaration(
                div,
                group["id"] + "_settings",
                [
                    {
                        "type": "opensiddur:" + kind,
                        "features": {name: bool(v) for name, v in features.items()},
                    }
                ],
            )
        self.steps(div, group["steps"])
        if group.get("declare"):
            element(div, "j:endDeclare", target="#" + group["id"] + "_settings")
        return div


def resolve(recipes, path, source=None):
    """The section at ``readings/key/key...`` of readings.json, or ``assembly/<name>``.

    ``assembly/<name>`` is a section read back from the committed spine, kept in
    ``assembly/<name>.json`` beside the manifest; ``assembly/<name>/<key>`` is the
    section at `key` of that file (a file holding many spines' sections).
    """
    batch, *keys = path.split("/")
    if batch == "readings":
        value = recipes["readings"]
        for key in keys:
            value = value[key]
        return batch, value
    if batch == "assembly":
        value = json.loads(
            (source / "assembly" / (keys[0] + ".json")).read_text(encoding="utf-8")
        )
        # ``assembly/<file>/<key>``: one of the sections a file holds by key.
        for key in keys[1:]:
            value = value[key]
        return batch, value
    raise ValueError(f"Unknown section recipe: {path}")


def load(source):
    manifest = json.loads((source / "assembly.json").read_text(encoding="utf-8"))
    recipes = {"readings": load_readings(source)}
    units = {unit["stem"]: unit for unit in recipes["readings"]["units"]}
    return manifest, recipes, units


def spine_header(spec, lang, stage):
    """The module header, with the spine's ``header`` overrides.

    ``edition`` replaces the edition statement, ``transcription`` the
    transcription credit, ``sources`` the source pointers (``{lang}`` is the
    language's project), ``source_xml`` the whole source description where its
    records hold more than a pointer, and ``pages`` (per language) adds the printed
    range; ``title_attributes`` are set on the main title. Any but ``pages`` may be
    given per language (``{lang: value}``).
    """
    project = spec.get("project", stage.projects[lang])
    root, body = stage.volume.document_factory(
        lang, project, spec["title"][lang], spec["urn"]
    )
    header = {
        # A value for every language, or one per language.
        key: value.get(lang) if isinstance(value, dict) and key != "pages" else value
        for key, value in spec.get("header", {}).items()
    }
    header = {key: value for key, value in header.items() if value is not None}
    desc = root.find(f"{{{TEI}}}teiHeader/{{{TEI}}}fileDesc")
    for name, value in header.get("title_attributes", {}).items():
        # Attributes of the main title, as committed (``xml:lang``, ``resp``).
        title = desc.find(f"{{{TEI}}}titleStmt/{{{TEI}}}title")
        title.set(XML + name[4:] if name.startswith("xml:") else name, value)
    if "edition" in header:
        desc.find(f".//{{{TEI}}}edition").text = header["edition"]
    if "transcription" in header:
        desc.find(f".//{{{TEI}}}resp[@key='trc']").text = header["transcription"]
    source = desc.find(f"{{{TEI}}}sourceDesc")
    if "sources" in header:
        source.clear()
        for target in header["sources"]:
            element(element(source, "bibl"), "ptr", target=target.format(lang=project))
    if "source_xml" in header:
        # Source records with more than a pointer, as committed.
        source.clear()
        fragment(source, header["source_xml"])
    if header.get("pages", {}).get(lang):
        first, last = header["pages"][lang]
        bibl = source.find(f"{{{TEI}}}bibl")
        element(
            bibl if bibl is not None else element(source, "bibl"),
            "biblScope",
            unit="pages",
            **{"from": first, "to": last},
        )
    return root, body


def index_root(spec, lang, source, stage):
    """The volume's index: the opening front matter (the stage's
    ``index_document``), then the sections' services."""
    root = stage.index_document(lang, source)
    root.find(f".//{{{TEI}}}editionStmt/{{{TEI}}}edition").text = spec["edition"]
    return root, root.find(f"{{{TEI}}}text/{{{TEI}}}body/{{{TEI}}}div")


def spine_document(
    spec, lang, recipes, units, pages, headings, source=None, placed=None, *, stage
):
    spine = Spine(
        lang, units, pages, headings, recipes["readings"], placed, stage=stage
    )
    if spec.get("index"):
        root, body = index_root(spec, lang, source, stage)
    else:
        root, body = spine_header(spec, lang, stage)
    if spec.get("front", {}).get(lang):
        # Front matter before the body (an index's title pages), as committed.
        holder = etree.fromstring(FRAGMENT.format(spec["front"][lang]))
        for child in holder:
            body.addprevious(child)
    if spec.get("outer", True) and not spec.get("index"):
        outer = element(body, "div", corresp=spec["urn"])
        outer.set(XML + "id", spec.get("id", spec["file"]))
    else:
        # The sections hold the whole body.
        outer = body
    for section in spec["sections"]:
        batch, recipe = resolve(recipes, section["recipe"], source)
        spine.notes = {}
        table = (
            recipes["readings"].get("service_rubrics", [])
            if batch == "readings"
            else []
        )
        for note in table:
            spine.notes.setdefault(note["key"], []).append(note)
        parent = outer
        if section.get("into"):
            parent = root.find(f".//{{{TEI}}}div[@{XML}id='{section['into']}']")
            if parent is None:
                raise ValueError(f"{spec['file']}: no group {section['into']}")
        if section.get("wrap"):
            parent = element(parent, "div")
        if isinstance(recipe, dict) and "steps" not in recipe:
            recipe = recipe.get(lang, [])
        for step in recipe if isinstance(recipe, list) else [recipe]:
            if "steps" in step:
                spine.group(parent, step)
            else:
                spine.steps(parent, [step])
    for standoff in spec.get("standoff", {}).get(lang, []):
        # The spine's standoff notes and settings, after its text, as committed.
        fragment(root, standoff)
    text = root.find(f"{{{TEI}}}text")
    for standoff in spec.get("standoff_before_text", {}).get(lang, []):
        # ... or before it.
        holder = etree.fromstring(FRAGMENT.format(standoff))
        for child in holder:
            text.addprevious(child)
    if stage.expanded and spec.get("project") == stage.expanded:
        # Its pages come from the texts it transcludes (util.expanded_pages).
        drop_page_breaks(root)
    return root


def heading_document(heading, lang, stage):
    root, body = stage.volume.document_factory(
        lang, stage.projects[lang], heading["head"][lang], heading["urn"]
    )
    div = element(body, "div", corresp=heading["urn"])
    div.set(XML + "id", heading["file"])
    element(div, "head", heading["head"][lang]).set(XML + "lang", lang)
    return root


def documents(source, project_directory, stage):
    """(path, root) for every file the manifest describes."""
    manifest, recipes, units = load(source)
    pages = folios(source, stage.page_records)
    headings = {heading["file"]: heading for heading in manifest.get("headings", [])}
    projects = stage.projects

    @functools.cache
    def placed():
        if stage.placed_documents is None:
            return {}
        return {
            path.stem: root
            for path, root in stage.placed_documents(
                source, project_directory, recipes["readings"], pages
            )
        }

    built = []
    for heading in headings.values():
        for lang in heading["head"]:
            built.append(
                (
                    project_directory / projects[lang] / (heading["file"] + ".xml"),
                    heading_document(heading, lang, stage),
                )
            )
    for spec in manifest.get("spines", []):
        for lang in spec["title"]:
            path = (
                project_directory
                / spec.get("project", projects[lang])
                / (spec["file"] + ".xml")
            )
            if any(path == other for other, _ in built):
                raise ValueError(f"Two manifest entries write {path}")
            built.append(
                (
                    path,
                    spine_document(
                        spec,
                        lang,
                        recipes,
                        units,
                        pages,
                        headings,
                        source,
                        placed,
                        stage=stage,
                    ),
                )
            )
    # The spines are the callers of the modules: as day one's build does for its
    # own, the shared pipeline declares the printed wording of every overlay host
    # they transclude and checks that each caller decides every option. The
    # canonical printings' guards come from the modules stage's committed homes.
    readings = recipes["readings"]
    home_paths = sorted(
        {
            project_directory / projects[item["lang"]] / (item["file"] + ".xml")
            for item in printing_bindings(readings)
        }
    )
    missing = [str(path) for path in home_paths if not path.exists()]
    if missing:
        raise ValueError(
            "The canonical homes of the canonical printings are written by the "
            "modules stage; run it first: " + ", ".join(missing)
        )
    homes = [(path, etree.parse(str(path)).getroot()) for path in home_paths]
    caller_declarations(
        built,
        readings,
        stage.volume,
        # A transclusion pinned to another edition (Shabbat Shuvah's Birnbaum
        # Barukh Shem) does not call this volume's homes.
        projects=frozenset(projects.values()),
        guarded=printing_guards(homes, readings, stage.volume) if homes else [],
    )
    for spec in manifest.get("extracts", []):
        built.append(
            (
                project_directory / spec["project"] / (spec["file"] + ".xml"),
                extract_document(spec, project_directory),
            )
        )
    return built


def extract_document(spec, project_directory):
    """One of the manifest's ``extracts``: an exact text span of a first-day file
    (``from``, ``project/stem``), exposed as its own document in ``project`` without
    editing that file.

    The span is the first-day file's one ``tei:seg`` whose ``source`` is the
    extract's ``urn``; the copy keeps the page of the text's own printing as its
    facsimile.
    """
    root = etree.parse(str(project_directory / (spec["from"] + ".xml"))).getroot()
    urn = spec["urn"]
    spans = root.xpath("//tei:seg[@source=$urn]", namespaces={"tei": TEI}, urn=urn)
    if len(spans) != 1:
        raise ValueError(f"{spec['file']}: {spec['from']} needs one exact {urn} span")
    span = spans[0]
    # The text's own printing's page: a folded reprint's breaks stand in its
    # wording's option, after the home's own (the first; see rosh_hashanah_reprints)
    pages = span.xpath(
        "preceding::tei:pb[not(ancestor::j:option[preceding-sibling::j:option])][1]",
        namespaces={"tei": TEI, "j": J},
    )
    if not pages:
        raise ValueError(f"{spec['file']}: {urn} needs its own scan provenance")
    first_day = spec["from"].split("/")[0]
    desc = root.find(f"{{{TEI}}}teiHeader/{{{TEI}}}fileDesc")
    desc.find(f"{{{TEI}}}titleStmt/{{{TEI}}}title").text = spec["title"]
    desc.find(f"{{{TEI}}}publicationStmt/{{{TEI}}}idno").text = (
        urn + "@" + spec["project"]
    )
    desc.find(f"{{{TEI}}}editionStmt/{{{TEI}}}edition").text = (
        "Compatible first-day Hebrew dependency, not printed in the second-night batch. "
        "An exact existing text boundary is exposed without changing the accepted source witness."
    )
    source = desc.find(f"{{{TEI}}}sourceDesc")
    source.clear()
    bibl = element(source, "bibl")
    element(bibl, "ptr", target=f"/{first_day}/index#project_source_bibl")
    element(bibl, "note", spec["note"])
    body = root.find(f"{{{TEI}}}text")
    body.clear()
    div = element(element(body, "body"), "div", corresp=urn)
    # No page break: an expanded book's pages come from the texts it transcludes
    # (util.expanded_pages), and this copy is its own.
    paragraph = element(div, "p")
    paragraph.set(XML + "lang", spec["lang"])
    copied = deepcopy(span)
    copied.tail = None
    # The extracted provider owns this identity; its bibliography/facs cite
    # the edition. Retain the original selector only in the source witness.
    del copied.attrib["source"]
    copied.set("facs", pages[0].get("facs"))
    paragraph.append(copied)
    return root


def settings_files(source, project_directory):
    """(destination, text) for each settings file the manifest names.

    Settings are kept verbatim (comments included) in ``assembly/settings``.
    """
    manifest = json.loads((source / "assembly.json").read_text(encoding="utf-8"))
    result = []
    for entry in manifest.get("settings", []):
        relative = Path(entry["project"]) / (entry["variant"] + ".yaml")
        text = (source / "assembly" / "settings" / relative).read_text(encoding="utf-8")
        result.append((project_directory.parent / "settings" / relative, text))
    return result


def owned_paths(source, project_directory, stage):
    """Every file the assembly stage writes: other stages leave these alone."""
    if not (source / "assembly.json").exists():
        return frozenset()
    manifest = json.loads((source / "assembly.json").read_text(encoding="utf-8"))
    paths = set()
    for heading in manifest.get("headings", []):
        for lang in heading["head"]:
            paths.add(
                project_directory / stage.projects[lang] / (heading["file"] + ".xml")
            )
    for spec in manifest.get("spines", []):
        for lang in spec["title"]:
            project = spec.get("project", stage.projects[lang])
            paths.add(project_directory / project / (spec["file"] + ".xml"))
    for spec in manifest.get("extracts", []):
        paths.add(project_directory / spec["project"] / (spec["file"] + ".xml"))
    for entry in manifest.get("settings", []):
        paths.add(
            project_directory.parent
            / "settings"
            / entry["project"]
            / (entry["variant"] + ".yaml")
        )
    return frozenset(path.resolve() for path in paths)


def without_owned(targets, source, project_directory, stage):
    """``targets`` ((path, ...) pairs) less the files the assembly stage writes."""
    owned = owned_paths(source, project_directory, stage)
    return [target for target in targets if Path(target[0]).resolve() not in owned]


def check(source, project_directory, stage, *, show_diff=False):
    """Compare the settings files and spines with the committed ones; the counts."""
    return roundtrip.check(
        renamed(stage_renamed(documents(source, project_directory, stage), stage)),
        base=project_directory.parent,
        files=settings_files(source, project_directory),
        show_diff=show_diff,
    )


def main(stage, argv=None, description=__doc__):
    """The ``assembly`` stage of a volume: write its spines, or ``--check`` them."""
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
            "assembly",
        )
    settings = settings_files(source, args.project_directory)
    changed = [
        path
        for path, text in settings
        if path.exists() and path.read_text(encoding="utf-8") != text
    ]
    if changed and not args.overwrite:
        print(
            "Nothing written: refusing to change existing settings (pass --overwrite):\n"
            + "\n".join(map(str, changed)),
            file=sys.stderr,
        )
        return 1
    try:
        written = write_documents(
            renamed(
                stage_renamed(documents(source, args.project_directory, stage), stage)
            ),
            validator=validate,
            overwrite=args.overwrite,
        )
    except WouldChangeExisting as refusal:
        print(f"Nothing written: {refusal}", file=sys.stderr)
        return 1
    for path, text in settings:
        if not path.exists() or path.read_text(encoding="utf-8") != text:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
            written.append(path)
    for path in written:
        print(path)
    return 0
