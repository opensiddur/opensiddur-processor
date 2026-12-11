"""Assemble the day-two service spines from the batches' service recipes.

The book's ``assembly.json`` names each spine (one file per language), its URN,
title and *sections*. A section is a service recipe in a batch's
``production_recipe.json``, named by its path there (``service/shofar_order``);
it is either the spine's opening section, or is appended to the group (``into``,
an ``xml:id``) that an earlier section made, optionally inside an unnamed
``div`` (``wrap``).

A service recipe is a group: ``{"id", "steps": [...]}`` with optional ``corresp``,
``title`` (``[he, en]``, a printed heading set as ``head``), ``heading`` (a
heading module, by stem, transcluded instead), ``declare`` (``[type, features]``,
a ``j:declare`` around the group's steps) and ``expanded_only`` (left out of the
documentary spine). A step is

- a module stem: a transclusion of the module, where it has that language;
- ``{"module", "part", "targetEnd"}``: a range of a module's parts;
- ``{"notes": [keys]}``: the rubrics of the batch's ``unassigned`` table with
  those keys printed on this language's pages (a page break precedes a rubric
  printed on a new scan);
- a group;
- an explicit item (sections read back from a spine): ``{"transclude": urn,
  "end"?, "project"?}``, ``{"note": xml, "type", "language", "scan"?, ...}``,
  ``{"pb": scan}``, ``{"conditional": id, "condition": xml}``,
  ``{"end_conditional": id}`` and ``{"xml": fragment}`` for anything else.
  Such a section is stored per language (``{"he": [groups], "en": [groups]}``).

Heading modules (``headings`` in the manifest) hold a printed heading per
language. ``--check`` compares each built file with the committed one.
"""

import argparse
import difflib
import json
import sys
from pathlib import Path

from lxml import etree

from opensiddur.common.constants import PROJECT_DIRECTORY, SOURCETEXTS_ROOT
from opensiddur.importer.scan.authoring import (
    TEI,
    XML,
    J,
    WouldChangeExisting,
    element,
    normalized_xml,
    write_documents,
)
from opensiddur.importer.util.internet_archive import page_image_url
from opensiddur.importer.util.validation import validate

from . import BOOK, IDENTIFIER, PROJECTS
from .modules import compare, header_factory, pretty_lines, recipe_units
from .rows import folios, serialization_only

NOTE_TYPES = {"instruction": "instruction", "editorial_note": "description"}
#: Rubric kinds the documentary spine leaves out (headings are their own modules).
SKIPPED_KINDS = {"heading", "running_header"}
FRAGMENT = f'<f xmlns:tei="{TEI}" xmlns:j="{J}" xmlns="{TEI}">{{}}</f>'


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

    def __init__(self, lang, units, folios, headings):
        self.lang = lang
        self.project = PROJECTS[lang]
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

    def page_break(self, parent, scan):
        element(
            parent,
            "pb",
            ed="1965",
            n=self.folios[scan],
            facs=page_image_url(IDENTIFIER, scan - 1, size=""),
        )

    def rubric(self, parent, note):
        if self.page is not None and note["scan"] != self.page:
            self.page_break(parent, note["scan"])
        self.page = note["scan"]
        element(
            parent, "note", note["text"], type=NOTE_TYPES[note["kind"]]
        ).attrib.update(
            {
                XML + "lang": note["language"],
                "facs": page_image_url(IDENTIFIER, note["scan"] - 1, size=""),
            }
        )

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
                    note.set("facs", page_image_url(IDENTIFIER, value - 1, size=""))
                else:
                    note.set(key, value)
        fragment(note, item["note"])

    def steps(self, parent, steps):
        for step in steps:
            if isinstance(step, dict) and step.get("expanded_only"):
                continue
            if isinstance(step, str):
                unit = self.units[step]
                if unit["languages"].get(self.lang):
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
            elif "pb" in step:
                self.page_break(parent, step["pb"])
                self.page = step["pb"]
            elif "conditional" in step:
                conditional = element(parent, "j:conditional")
                conditional.set(XML + "id", step["conditional"])
                fragment(conditional, step["condition"])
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
            fragment(div, group["head"])
        if group.get("declare"):
            kind, features = group["declare"]
            declare = element(div, "j:declare")
            declare.set(XML + "id", group["id"] + "_settings")
            structure = element(declare, "fs", type="opensiddur:" + kind)
            for name, value in features.items():
                feature = element(structure, "f")
                feature.set("name", name)
                element(feature, "binary", value="true" if value else "false")
        self.steps(div, group["steps"])
        if group.get("declare"):
            element(div, "j:endDeclare", target="#" + group["id"] + "_settings")
        return div


def resolve(recipes, path, source=None):
    """The section at ``batch/key/key...`` of a batch recipe, or ``assembly/<name>``.

    ``assembly/<name>`` is a section read back from the committed spine, kept in
    ``assembly/<name>.json`` beside the manifest.
    """
    batch, *keys = path.split("/")
    if batch == "assembly":
        return batch, json.loads(
            (source / "assembly" / (keys[0] + ".json")).read_text(encoding="utf-8")
        )
    value = recipes[batch]
    for key in keys:
        value = value[key]
    return batch, value


def load(source):
    manifest = json.loads((source / "assembly.json").read_text(encoding="utf-8"))
    recipes = {}
    for path in sorted((source / "batches").glob("*/production_recipe.json")):
        recipes[path.parent.name] = json.loads(path.read_text(encoding="utf-8"))
    units = {}
    for recipe in recipes.values():
        for unit in (
            recipe_units(recipe) if "units" in recipe or "assembly" in recipe else []
        ):
            units.setdefault(unit["stem"], unit)
    return manifest, recipes, units


def spine_header(spec, lang):
    """The module header, with the spine's ``header`` overrides.

    ``edition`` replaces the edition statement, ``transcription`` the
    transcription credit, ``sources`` the source pointers (``{lang}`` is the
    language's project), ``source_xml`` the whole source description where its
    records hold more than a pointer, and ``pages`` (per language) adds the printed
    range.
    """
    project = spec.get("project", PROJECTS[lang])
    root, body = header_factory()(lang, project, spec["title"][lang], spec["urn"])
    header = spec.get("header", {})
    desc = root.find(f"{{{TEI}}}teiHeader/{{{TEI}}}fileDesc")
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


def index_root(spec, lang, source):
    """The volume's index: the opening front matter, then the sections' services."""
    from .build import opening_document

    front = json.loads((source / "front_resolved.json").read_text(encoding="utf-8"))
    layouts = json.loads((source / "front_layout.json").read_text(encoding="utf-8"))
    root = opening_document(lang, front["pages"], layouts)
    root.find(f".//{{{TEI}}}editionStmt/{{{TEI}}}edition").text = spec["edition"]
    return root, root.find(f"{{{TEI}}}text/{{{TEI}}}body/{{{TEI}}}div")


def spine_document(spec, lang, recipes, units, pages, headings, source=None):
    spine = Spine(lang, units, pages, headings)
    if spec.get("index"):
        root, body = index_root(spec, lang, source)
    else:
        root, body = spine_header(spec, lang)
    if spec.get("outer", True) and not spec.get("index"):
        outer = element(body, "div", corresp=spec["urn"])
        outer.set(XML + "id", spec.get("id", spec["file"]))
    else:
        # The sections hold the whole body.
        outer = body
    for section in spec["sections"]:
        batch, recipe = resolve(recipes, section["recipe"], source)
        spine.notes = {}
        for note in recipes.get(batch, {}).get("unassigned", []):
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
    return root


def heading_document(heading, lang):
    root, body = header_factory()(
        lang, PROJECTS[lang], heading["head"][lang], heading["urn"]
    )
    div = element(body, "div", corresp=heading["urn"])
    div.set(XML + "id", heading["file"])
    element(div, "head", heading["head"][lang]).set(XML + "lang", lang)
    return root


def documents(source, project_directory):
    """(path, root) for every file the manifest describes."""
    manifest, recipes, units = load(source)
    pages = folios(source)
    headings = {heading["file"]: heading for heading in manifest.get("headings", [])}
    built = []
    for heading in headings.values():
        for lang in heading["head"]:
            built.append(
                (
                    project_directory / PROJECTS[lang] / (heading["file"] + ".xml"),
                    heading_document(heading, lang),
                )
            )
    for spec in manifest.get("spines", []):
        for lang in spec["title"]:
            path = (
                project_directory
                / spec.get("project", PROJECTS[lang])
                / (spec["file"] + ".xml")
            )
            if any(path == other for other, _ in built):
                raise ValueError(f"Two manifest entries write {path}")
            built.append(
                (
                    path,
                    spine_document(spec, lang, recipes, units, pages, headings, source),
                )
            )
    return built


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


def owned_paths(source, project_directory):
    """Every file the assembly stage writes: other stages leave these alone."""
    if not (source / "assembly.json").exists():
        return frozenset()
    manifest = json.loads((source / "assembly.json").read_text(encoding="utf-8"))
    paths = set()
    for heading in manifest.get("headings", []):
        for lang in heading["head"]:
            paths.add(project_directory / PROJECTS[lang] / (heading["file"] + ".xml"))
    for spec in manifest.get("spines", []):
        for lang in spec["title"]:
            project = spec.get("project", PROJECTS[lang])
            paths.add(project_directory / project / (spec["file"] + ".xml"))
    for entry in manifest.get("settings", []):
        paths.add(
            project_directory.parent
            / "settings"
            / entry["project"]
            / (entry["variant"] + ".yaml")
        )
    return frozenset(path.resolve() for path in paths)


def without_owned(targets, source, project_directory):
    """``targets`` ((path, ...) pairs) less the files the assembly stage writes."""
    owned = owned_paths(source, project_directory)
    return [target for target in targets if Path(target[0]).resolve() not in owned]


def check(source, project_directory, *, show_diff=False):
    counts = {}
    for path, text in settings_files(source, project_directory):
        status = (
            "missing"
            if not path.exists()
            else "equal"
            if path.read_text(encoding="utf-8") == text
            else "differs"
        )
        counts[status] = counts.get(status, 0) + 1
        if status != "equal":
            print(f"{status}\t{path.relative_to(project_directory.parent)}")
    for path, root in documents(source, project_directory):
        built = normalized_xml(root)
        if not path.exists():
            status = "missing"
        else:
            committed = path.read_text(encoding="utf-8")
            status = compare(built, committed)
            if status != "equal":
                status = serialization_only(built, committed) or status
        counts[status] = counts.get(status, 0) + 1
        if status != "equal":
            print(f"{status}\t{path.relative_to(project_directory)}")
            if show_diff and status != "missing":
                print(
                    "".join(
                        difflib.unified_diff(
                            pretty_lines(committed), pretty_lines(built), n=1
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
        print("assembly", counts)
        return 0 if set(counts) == {"equal"} else 1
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
            documents(source, args.project_directory),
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


if __name__ == "__main__":
    raise SystemExit(main())
