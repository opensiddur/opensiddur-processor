"""Build source witnesses and the expanded mahzor from image readings.

Missing English witnesses produce no English file and never acquire substitute
words.
"""

import argparse
import json
import re
from copy import deepcopy
from pathlib import Path

import yaml
from lxml import etree

from opensiddur.common.constants import PROJECT_DIRECTORY, SOURCETEXTS_ROOT
from opensiddur.common.urn_registry import load_registry, parse_urn
from opensiddur.importer.heidenheim_1965.canonical_corrections import (
    apply_bound_corrections,
)
from opensiddur.importer.heidenheim_1965.canonical_printings import (
    apply as apply_canonical_printings,
)
from opensiddur.importer.heidenheim_1965.header import source_bibl
from opensiddur.importer.heidenheim_1965.realizations import (
    overlays,
    prepare_documents,
    same_words,
    validate_generated,
    validate_occurrences,
)
from opensiddur.importer.heidenheim_1965.rosh_hashanah_reprints import home_urn
from opensiddur.importer.heidenheim_1965.text_urns import renamed, text_urn
from opensiddur.importer.heidenheim_1965.units import (
    ROLE_LABELS,
    ROLE_PREFIX,
    in_place_unit,
    place_printing_breaks,
    placed_content,
    printed_wording,
    printing_pages,
    printing_turns,
    rubric_source_pages,
    rubric_words,
    source_page_break,
    transclude_unit,
    unit_document,
    unit_text,
    words,
)
from opensiddur.importer.heidenheim_1965.volume import Volume
from opensiddur.importer.scan import roundtrip
from opensiddur.importer.scan.authoring import (
    TEI,
    XML,
    J,
    append_words,
    conditional,
    declaration,
    element,
    feature_structures,  # also imported from here by other importers
    page_break,
    role_note,
    rubric_note,
    source_pointer,
    tei_document,
    write_documents,
)
from opensiddur.importer.scan.navigation import append_instruction
from opensiddur.importer.util.internet_archive import page_image_url, write_if_changed
from opensiddur.importer.util.validation import validate

from . import BOOK, EXPANDED, EXPANDED_URN, IDENTIFIER, PROJECTS, ROOT_URN

FRONT_KINDS = ("cover", "title", "copyright", "preface")


def document(lang, project, title, urn, *, index=False):
    root, source = tei_document(
        lang,
        project,
        urn,
        title,
        "JLPTEI digitization. Independent image readings and "
        "adjudications are recorded in sources/marmorstein_rosh_hashanah_1/.",
        transcription="AI-assisted scan transcription",
    )
    if index:
        source_bibl(
            source,
            xml_id="project_source_bibl",
            title="Prayerbook for the New Year [First Day]",
            identifier=IDENTIFIER,
            accessed="2026-11-08",
            record="https://opensiddur.org/?p=69112",
            notes=[
                (
                    "Digital imaging and document preparation: Aharon N. Varady; "
                    "copy held by the HUC-JIR Klau Library, Cincinnati. The scan is the "
                    "source. Independent reader: Claude Opus 5.5; CLI configured for "
                    "medium reasoning. No translations have been supplied for passages "
                    "absent from the English edition.",
                    None,
                )
            ],
        )
    else:
        source_pointer(source, f"/{project}/index#project_source_bibl")
    return root, element(element(root, "text"), "body")


# The expanded mahzor leaves the edition of each prayer to the volume's transclusion priorities.
# These two are the exceptions: both are said outside the Ten Days of Repentance (the weekday
# Minchah before the festival, and Kabbalat Shabbat's Mourner's Kaddish outside the Ten Days),
# and the edition the volume prefers, Heidenheim, prints only the Ten Days Kaddish: its Half
# Kaddish is gated to the Ten Days and its Mourner's Kaddish has their wording. Pinned, they take
# Birnbaum's calendar-responsive wording. (A pin decides only the Hebrew: the parallel English is
# looked up by the URN alone.)
EXPANDED_EDITION_PINS = frozenset(
    {
        "urn:x-opensiddur:text:prayer:kaddish/chatzi@hasiddur_hashalem-birnbaum-1949-he",
        "urn:x-opensiddur:text:prayer:kaddish/yatom@hasiddur_hashalem-birnbaum-1949-he",
    }
)


#: Day one as a Heidenheim–Marmorstein volume (`heidenheim_1965.volume.Volume`).
VOLUME = Volume(IDENTIFIER, PROJECTS, document, EXPANDED)

SIDDUR = "urn:x-opensiddur:text:siddur:"


def placed_printing(unit, readings, lang):
    """(its pages, the content it places) for an in-place occurrence (#451).

    An in-place occurrence (``"in_place": true``) prints other texts and has no module or
    URN of its own: the spine that prints it places its rubrics, conditions, declarations
    and the transclusions of those texts (`units.placed_content`). One that names the
    section printing it (``"printing"``) keeps the pages it opens in the homes of the
    texts it prints (`units.place_printing_breaks`); a page it begins on, already open in
    the spine, puts no break there. Another's pages are placed with it, and its pages are
    None.
    """
    context, _ = prepare_documents(unit, readings)
    nodes = placed_content(
        unit_document(in_place_unit(context), lang, VOLUME), unit["stem"]
    )
    if not unit.get("printing") or not any(
        n.tag == f"{{{TEI}}}pb" for node in nodes for n in node.iter()
    ):
        return None, nodes
    pages, rest = printing_pages(nodes, unit["stem"])
    return printing_turns(pages, context, lang, IDENTIFIER), rest


def placed_reuse(unit, lang):
    """The text a reprint's `lang` prints, when the spine places it (#451), else None.

    A reprint (``"reuse"``) of a text printed earlier in the book has no module in that
    language: the spine transcludes the earlier printing, its home, declaring the
    home's wording this printing shows. One with a ``publication_context`` keeps its
    module.
    """
    if unit.get("publication_context"):
        return None
    return unit.get("reuse", {}).get(lang)


def reuse_selection(unit, readings, lang):
    """The home's wording a reprint shows: the reading of each home option it prints.

    The reprint's words must be the home's, with those readings.
    """
    target = placed_reuse(unit, lang)
    # The home is the printing with a module of its own under that URN: not a
    # reprint, and not a printing published under a context of its own.
    homes = [
        u
        for u in readings["units"]
        if u.get("urn") == target
        and u is not unit
        and not u.get("reuse")
        and not u.get("publication_context")
    ]
    if len(homes) != 1:
        raise ValueError(f"{unit['stem']}: a reprint needs one home for {target}")
    home = homes[0]
    printed = same_words(
        " ".join(f["text"] for s in unit["languages"][lang] for f in s["fragments"])
    )
    expected = same_words(
        " ".join(f["text"] for s in home["languages"][lang] for f in s["fragments"])
    )
    features = {}
    for item in overlays(readings, home["stem"], lang):
        if item.get("kind") == "optional":
            raise ValueError(f"{unit['stem']}: a reprint of optional words")
        shown = [r for r in item["readings"] if same_words(r["text"]) in printed]
        if len(shown) != 1:
            raise ValueError(f"{unit['stem']}: no one reading of {item['id']} printed")
        for reading in item["readings"]:
            features[reading["corresp"]] = reading is shown[0]
        expected = expected.replace(
            same_words(item["printed"]), same_words(shown[0]["text"])
        )
    if expected != printed:
        raise ValueError(f"{unit['stem']}: a reprint must print its home's words")
    return [{"type": "opensiddur:variant", "features": features}] if features else []


def place_reuse(parent, unit, readings, lang, project=None):
    """Place a reprint in a spine: its page, its wording and a transclusion of its home."""
    opening = unit["languages"][lang][0]["fragments"][0]
    if project and opening.get("page_start", True):
        source_page_break(parent, opening, IDENTIFIER)
    settings = reuse_selection(unit, readings, lang)
    identifier = unit["stem"] + "_wording"
    if settings:
        declaration(parent, identifier, settings)
    target = placed_reuse(unit, lang) + (f"@{project}" if project else "")
    element(parent, "j:transclude", type="external", target=target)
    if settings:
        element(parent, "j:endDeclare", target="#" + identifier)


def place_nodes(parent, nodes):
    """Append an in-place occurrence's content to `parent`, in a spine.

    A paragraph of the texts it prints, after a division, goes in a division of its own:
    a division's paragraphs come before its divisions.
    """
    for node in nodes:
        if node.tag == f"{{{TEI}}}p" and parent.find(f"{{{TEI}}}div") is not None:
            element(parent, "div").append(node)
        else:
            parent.append(node)


def printed_in(parent, unit):
    """Refuse a printing placed outside the section it names."""
    sections = [
        div.get("corresp")[len(SIDDUR) :]
        for div in (parent, *parent.iterancestors())
        if div.tag == f"{{{TEI}}}div" and (div.get("corresp") or "").startswith(SIDDUR)
    ]
    if not sections or sections[0] != unit["printing"]:
        raise ValueError(
            f"{unit['stem']}: printed in {unit['printing']}, placed in "
            f"{sections[0] if sections else 'no section'}"
        )


def expanded_reference(reference):
    """The attributes of a transclusion in the expanded order, naming no edition.

    A reference in readings.json that names one (`urn@project`) loses it, unless it is one of
    EXPANDED_EDITION_PINS. The pin is dropped here; readings.json keeps the order as it was
    transcribed.
    """
    return {
        attribute: value.partition("@")[0]
        if attribute in ("target", "targetEnd") and value not in EXPANDED_EDITION_PINS
        else value
        for attribute, value in reference.items()
    }


def expanded_order(parent, order, readings, by_stem):
    """Keep service choices local while sharing one sequence across languages."""
    for occurrence in order:
        if "section" in occurrence:
            outer = element(parent, "div")
            identifier = "section_" + occurrence["section"]
            outer.set(XML + "id", identifier)
            conditions = occurrence.get("conditions", [])
            if conditions:
                condition = conditional(outer, identifier + "_condition")
                if occurrence.get("condition_rubrics"):
                    rubric = element(condition, "note", type="instruction")
                    for language, text in occurrence["condition_rubrics"].items():
                        part = element(rubric, "foreign")
                        part.set(XML + "lang", language)
                        rubric_words(part, text, language)
                        append_words(rubric, " ")
                feature_structures(
                    condition, [{"operator": "all", "conditions": conditions}]
                )
            content = element(outer, "div")
            for language, heading in occurrence.get("heads", {}).items():
                element(content, "head", heading).set(XML + "lang", language)
            if occurrence.get("role"):
                role = occurrence["role"]
                try:
                    label = ROLE_LABELS[role]
                except KeyError:
                    raise ValueError(f"Unknown speaker role: {role}") from None
                role_note(content, role, "he", label)
                expanded_role_labels([content])
            for language, rubric in occurrence.get("rubrics", {}).items():
                for text in rubric if isinstance(rubric, list) else [rubric]:
                    kind = (
                        text.get("type", "description")
                        if isinstance(text, dict)
                        else "description"
                    )
                    note = rubric_note(content, language, kind=kind)
                    rubric_words(note, text, language)
            if occurrence.get("declarations"):
                declaration(
                    content, identifier + "_settings", occurrence["declarations"]
                )
            expanded_order(content, occurrence["order"], readings, by_stem)
            if occurrence.get("declarations"):
                element(content, "j:endDeclare", target="#" + identifier + "_settings")
            if conditions:
                element(
                    outer, "j:endConditional", target="#" + identifier + "_condition"
                )
        elif "instruction" in occurrence:
            keys = occurrence["instruction"]
            keys = keys if isinstance(keys, list) else [keys]
            instructions = [readings["documentary_instructions"][key] for key in keys]
            kinds = {
                instruction.get("type", "instruction") for instruction in instructions
            }
            if len(kinds) != 1:
                raise ValueError(
                    "A shared bilingual rubric must have one semantic kind"
                )
            note = element(parent, "note", type=kinds.pop())
            for instruction in instructions:
                content = element(note, "foreign") if len(instructions) > 1 else note
                content.set(XML + "lang", instruction["language"])
                rubric_source_pages(instruction)
                expanded_instruction = {
                    key: value
                    for key, value in instruction.items()
                    if key != "source_pages"
                }
                rubric_words(content, expanded_instruction, instruction["language"])
                if content is not note:
                    append_words(note, " ")
        elif "navigation" in occurrence:
            navigation = readings["navigation"][occurrence["navigation"]]
            clauses = deepcopy(navigation["clauses"])
            for clause in clauses:
                if "target" in clause:
                    clause["target"] = clause["target"].format(project=PROJECTS["he"])
            append_instruction(parent, clauses, expanded=True)
        elif "reference" in occurrence:
            element(
                parent,
                "j:transclude",
                type="external",
                **expanded_reference(occurrence["reference"]),
            )
        elif placed_reuse(by_stem[occurrence["unit"]], "he"):
            place_reuse(parent, by_stem[occurrence["unit"]], readings, "he")
        elif by_stem[occurrence["unit"]].get("in_place"):
            place_expanded(parent, by_stem[occurrence["unit"]], readings)
        else:
            transclude_unit(parent, by_stem[occurrence["unit"]], readings)


def place_expanded(parent, unit, readings):
    """Place an in-place occurrence in the expanded order, as its Hebrew prints it.

    The expanded book names no edition and links its pages through the homes, so the
    placed content loses its page breaks and the project of each target; the English
    printing's declarations are added to the Hebrew's, as the translation's choices.
    """
    _, nodes = placed_printing(unit, readings, "he")
    english = {}
    if unit["languages"].get("en"):
        _, translated = placed_printing(unit, readings, "en")
        english = {
            d.get(XML + "id"): d
            for node in translated
            for d in node.iter(f"{{{J}}}declare")
        }
        nodes = bilingual_rubrics(nodes, translated)
    nodes = expanded_role_labels(nodes)
    # Each text it prints is set whole (external), beside its translation: a paragraph
    # of the documentary print joining several texts is not kept.
    unwrapped = []
    for node in nodes:
        if node.tag == f"{{{TEI}}}pb":
            continue
        if node.tag != f"{{{TEI}}}p":
            unwrapped.append(node)
            continue
        unwrapped.extend(node)
    nodes = unwrapped
    for node in nodes:
        for e in node.iter(f"{{{J}}}transclude"):
            e.set("type", "external")
    # The translation's choices join the Hebrew's declarations, before a repeated
    # placement renames them.
    for node in nodes:
        for declare in node.iter(f"{{{J}}}declare"):
            other = english.pop(declare.get(XML + "id"), None)
            if other is None:
                continue
            fs = declare.find(f"{{{TEI}}}fs")
            names = {f.get("name") for f in fs}
            for f in other.iter(f"{{{TEI}}}f"):
                if f.get("name") not in names:
                    fs.append(deepcopy(f))
    if english:
        raise ValueError(f"{unit['stem']}: English declarations with no Hebrew place")
    # A text the book places more than once (the closing Kaddish's preface): each
    # placement's scopes get identifiers of their own.
    used = {
        e.get(XML + "id")
        for e in parent.getroottree().getroot().iter()
        if e.get(XML + "id")
    }
    renamed = {}
    for node in nodes:
        for e in node.iter():
            identifier = e.get(XML + "id")
            if identifier and identifier in used:
                count = 2
                while f"{identifier}_{count}" in used:
                    count += 1
                renamed[identifier] = f"{identifier}_{count}"
                e.set(XML + "id", renamed[identifier])
            used.add(e.get(XML + "id"))
    for node in nodes:
        for e in node.iter():
            if e.get("target", "").startswith("#") and e.get("target")[1:] in renamed:
                e.set("target", "#" + renamed[e.get("target")[1:]])
    for node in nodes:
        for e in node.iter(f"{{{J}}}transclude"):
            e.attrib.update(expanded_reference(dict(e.attrib)))
    place_nodes(parent, nodes)


# The expanded book's speaker labels, in both languages, as its second day prints them
# (and as the compiled book showed them while these occurrences had modules of their own).
EXPANDED_ROLE_LABELS = {
    "reader": ("חזן:", "Cantor:"),
    "congregation": ("קהל:", "Congregation:"),
    "reader_and_congregation": ("קהל וחזן:", "Congregation and cantor:"),
}
CODEX = "urn:x-opensiddur:contributor:opensiddur.org/codex"


def expanded_role_labels(nodes):
    """Give each speaker's role the expanded book places its label in both languages.

    The English printing names no speakers, so a role note of the Hebrew would stand
    alone; the expanded book labels the roles it knows as its second day does.
    """
    note = f"{{{TEI}}}note"
    nodes = list(nodes)
    for node in list(nodes):
        for h in [n for n in node.iter(note)]:
            role = (h.get("corresp") or "").removeprefix(ROLE_PREFIX)
            if not role.startswith("role/") or role[5:] not in EXPANDED_ROLE_LABELS:
                continue
            labels = EXPANDED_ROLE_LABELS[role[5:]]
            both = etree.Element(
                note,
                {"type": h.get("type"), "corresp": h.get("corresp"), "resp": CODEX},
            )
            both.tail = h.tail
            for lang, label in zip(("he", "en"), labels):
                part = etree.SubElement(both, f"{{{TEI}}}foreign")
                part.set(XML + "lang", lang)
                part.text = label
                part.tail = " / " if lang == "he" else None
            if h.getparent() is None:
                nodes[nodes.index(h)] = both
            else:
                h.getparent().replace(h, both)
    return nodes


def bilingual_rubrics(nodes, translated):
    """Give each Hebrew rubric of a placement its English, as the expanded book shows both.

    The two printings place the same rubrics in the same order (a speaker's role, when to
    say it); each Hebrew one becomes a note of both languages (``tei:foreign``). Where the
    printings' rubrics do not pair, the Hebrew stands alone.
    """
    note = f"{{{TEI}}}note"

    def rubric(n):
        return not (n.get("corresp") or "").startswith(ROLE_PREFIX)

    hebrew = [n for node in nodes for n in node.iter(note) if rubric(n)]
    english = [n for node in translated for n in node.iter(note) if rubric(n)]
    if len(hebrew) != len(english) or any(
        (h.get("type"), h.get("corresp")) != (e.get("type"), e.get("corresp"))
        for h, e in zip(hebrew, english)
    ):
        return nodes
    nodes = list(nodes)
    for h, e in zip(hebrew, english):
        both = etree.Element(
            note, {k: v for k, v in h.attrib.items() if k != XML + "lang"}
        )
        both.tail = h.tail
        for source in (h, e):
            part = etree.SubElement(both, f"{{{TEI}}}foreign")
            part.set(XML + "lang", source.get(XML + "lang"))
            part.text = source.text
            part.extend(deepcopy(c) for c in source)
            part.tail = " "
        if h.getparent() is None:
            nodes[nodes.index(h)] = both
        else:
            h.getparent().replace(h, both)
    return nodes


def paratext_gate(parent, identifier, feature):
    conditional(
        parent,
        identifier,
        [{"type": "opensiddur:paratext", "features": {feature: True}}],
    )


def add_front(root, pages, *, expanded=False):
    text = root.find(f"{{{TEI}}}text")
    front = etree.Element(f"{{{TEI}}}front")
    text.insert(0, front)
    if expanded:
        paratext_gate(front, "expanded_editorial_front", "include")
        title = element(front, "div")
        title.set(XML + "lang", "en")
        element(title, "head", "Expanded Ashkenazi Mahzor")
        element(title, "p", "First day of Rosh ha-Shanah")
        element(
            title,
            "note",
            "An editorial arrangement of the reviewed Heidenheim–Marmorstein passages.",
            type="description",
        )
        element(front, "j:endConditional", target="#expanded_editorial_front")
        return
    for page in pages:
        if page["kind"] not in FRONT_KINDS:
            continue
        page_break(front, IDENTIFIER, int(page["scan"][1:]), ed="1965", size="")
        identifier = "front_" + page["scan"]
        paratext_gate(
            front,
            identifier,
            "title-page" if page["kind"] in ("title", "copyright") else "include",
        )
        if page["kind"] == "copyright":
            title = element(front, "titlePage")
            title.set(XML + "lang", page["language"])
            imprint = element(title, "docImprint")
            for index, paragraph in enumerate(page["paragraphs"]):
                if index:
                    element(imprint, "lb")
                words(imprint, paragraph, page["language"])
        elif page["kind"] == "title":
            title = element(front, "titlePage")
            title.set(XML + "lang", page["language"])
            titles = element(title, "docTitle")
            layout = page.get(
                "title_layout",
                {"main": 0, "bylines": [1, 2], "publisher": 3, "place": 4},
            )
            element(
                titles, "titlePart", page["paragraphs"][layout["main"]], type="main"
            )
            if "sub" in layout:
                element(
                    titles, "titlePart", page["paragraphs"][layout["sub"]], type="sub"
                )
            for index in layout["bylines"]:
                byline = element(title, "byline")
                language = page.get("paragraph_languages", {}).get(
                    str(index), page["language"]
                )
                if language != page["language"]:
                    byline.set(XML + "lang", language)
                    byline = element(byline, "foreign")
                    byline.set(XML + "lang", language)
                words(byline, page["paragraphs"][index], language)
            if any(key in layout for key in ("publisher", "place", "date")):
                imprint = element(title, "docImprint")
                for key, tag in [
                    ("publisher", "publisher"),
                    ("place", "pubPlace"),
                    ("date", "docDate"),
                ]:
                    if key in layout:
                        element(imprint, tag, page["paragraphs"][layout[key]])
        else:
            div = element(front, "div")
            div.set(XML + "lang", page["language"])
            if page.get("head"):
                element(div, "head", page["head"])
            for index, paragraph in enumerate(page["paragraphs"]):
                language = page.get("paragraph_languages", {}).get(
                    str(index), page["language"]
                )
                node = element(div, "p")
                if language != page["language"]:
                    node.set(XML + "lang", language)
                    # Keep the whole foreign-language line, including abbreviation
                    # punctuation, in one directional span in the print stream.
                    node = element(node, "foreign")
                    node.set(XML + "lang", language)
                words(node, paragraph, language)
        element(front, "j:endConditional", target="#" + identifier)


def validate_documentary_transclusions(readings):
    """A documentary transclusion must repeat its witness's words exactly."""
    by_identity = {
        unit["urn"]: unit
        for unit in readings["units"]
        if unit.get("map_root", True)
        and not unit.get("canonical_parts")
        and "urn" in unit
    }
    for unit in readings["units"]:
        for lang, segments in unit["languages"].items():
            for segment in segments:
                if segment.get("transclude"):
                    witness = by_identity.get(segment["transclude"])
                    text = " ".join(
                        fragment["text"] for fragment in segment["fragments"]
                    )
                    if (
                        not witness
                        or lang not in witness["languages"]
                        or text.split() != unit_text(witness, lang).split()
                    ):
                        raise ValueError(
                            "Documentary transclusion differs from its witness: "
                            + segment["transclude"]
                        )


def documentary_order(div, order, readings, by_stem, lang, project, printings=None):
    """Preserve source sections without attaching service headings to reusable prayers.

    The pages of the in-place printings placed here are appended to `printings`, in
    book order, as (stem, pages, section, wording) (`units.place_printing_breaks`).
    """
    for occurrence in order:
        if "section" in occurrence:
            if lang not in occurrence.get("witnesses", PROJECTS):
                continue
            if occurrence.get("file"):
                element(
                    div,
                    "j:transclude",
                    type="external",
                    target=occurrence["corresp"] + "@" + project,
                )
                continue
            section = element(div, "div")
            if occurrence.get("corresp"):
                section.set("corresp", occurrence["corresp"])
            conditions = occurrence.get("conditions", [])
            if conditions:
                identifier = "documentary_" + occurrence["section"] + "_" + lang
                rubric_key = occurrence.get("condition_instruction", {}).get(lang)
                rubric = readings["documentary_instructions"].get(rubric_key, {})
                page_start = rubric.get("page_start", False)
                if (
                    page_start.get(lang, False)
                    if isinstance(page_start, dict)
                    else page_start
                ):
                    source_page_break(section, rubric, IDENTIFIER)
                condition = conditional(section, identifier)
                if rubric_key:
                    note = rubric_note(condition, rubric["language"])
                    rubric_words(note, rubric, rubric["language"])
                feature_structures(element(condition, "j:all"), conditions)
            key = occurrence["heading"]
            if isinstance(key, dict):
                key = key.get(lang)
            heading = readings["documentary_instructions"].get(key)
            if heading and lang in heading["witnesses"]:
                if heading.get("page_start", True):
                    source_page_break(section, heading, IDENTIFIER)
                element(section, "head", heading["text"]).set(
                    XML + "lang", heading["language"]
                )
            editorial_heading = occurrence.get("editorial_heads", {}).get(lang)
            if editorial_heading:
                element(
                    section,
                    "head",
                    editorial_heading,
                    resp="urn:x-opensiddur:contributor:opensiddur.org/codex",
                ).set(XML + "lang", lang)
            if occurrence.get("declarations"):
                declaration(
                    section,
                    "documentary_" + occurrence["section"] + "_" + lang + "_settings",
                    occurrence["declarations"],
                )
            documentary_order(
                section,
                occurrence["order"],
                readings,
                by_stem,
                lang,
                project,
                printings,
            )
            if occurrence.get("declarations"):
                element(
                    section,
                    "j:endDeclare",
                    target="#documentary_"
                    + occurrence["section"]
                    + "_"
                    + lang
                    + "_settings",
                )
            if conditions:
                element(section, "j:endConditional", target="#" + identifier)
            if not len(section) or all(
                child.tag
                in (
                    f"{{{J}}}conditional",
                    f"{{{J}}}endConditional",
                    f"{{{J}}}declare",
                    f"{{{J}}}endDeclare",
                )
                for child in section
            ):
                div.remove(section)
            for editorial in readings.get("documentary_notes", []):
                if (
                    editorial["after_section"] == occurrence["section"]
                    and editorial["language"] == lang
                ):
                    anchor = element(div, "anchor")
                    anchor.set(XML + "id", editorial["anchor"])
                    notes = element(
                        div.getroottree().getroot(), "standOff", type="notes"
                    )
                    kind = editorial.get("type", "commentary")
                    note = element(
                        notes,
                        "note",
                        type=kind,
                        target="#" + editorial["anchor"],
                        resp=editorial["resp"],
                    )
                    note.set(XML + "lang", lang)
                    content = (
                        note
                        if kind in ("instruction", "description")
                        else element(note, "p")
                    )
                    words(content, editorial["text"], lang)
        elif "page_break" in occurrence:
            page = occurrence["page_break"].get(lang)
            if page:
                page_break(
                    div,
                    IDENTIFIER,
                    int(page["scan"][1:]),
                    printed=page["printed_page"],
                    ed="1965",
                    size="",
                )
        elif "instruction" in occurrence:
            instruction = readings["documentary_instructions"][
                occurrence["instruction"]
            ]
            if lang in instruction["witnesses"]:
                facs = page_image_url(
                    IDENTIFIER, int(instruction["scan"][1:]) - 1, size=""
                )
                page_start = instruction.get("page_start", True)
                if (
                    page_start.get(lang, False)
                    if isinstance(page_start, dict)
                    else page_start
                ):
                    source_page_break(div, instruction, IDENTIFIER)
                note = element(
                    div, "note", type=instruction.get("type", "instruction"), facs=facs
                )
                note.set(XML + "lang", instruction["language"])
                rubric_words(
                    note,
                    instruction,
                    instruction["language"],
                    page_identifier=IDENTIFIER,
                )
        elif "navigation" in occurrence:
            navigation = readings["navigation"][occurrence["navigation"]]
            scan = navigation["scan"][lang]
            if navigation.get("page_start", True):
                page_break(
                    div,
                    IDENTIFIER,
                    int(scan[1:]),
                    printed=navigation["printed_page"],
                    ed="1965",
                    size="",
                )
            clauses = deepcopy(navigation["clauses"])
            for clause in clauses:
                if "target" in clause:
                    clause["target"] = clause["target"].format(project=project)
            first_new_child = len(div)
            append_instruction(div, clauses)
            for child in list(div)[first_new_child:]:
                if child.tag == f"{{{TEI}}}note":
                    child.set(
                        "facs", page_image_url(IDENTIFIER, int(scan[1:]) - 1, size="")
                    )
        elif "reference" in occurrence:
            # A partial translation may need separate ranges around an absent
            # verse while its source file retains the printed chapter structure.
            if lang not in occurrence.get("witnesses", PROJECTS):
                continue
            attributes = dict(occurrence["reference"])
            # The end point inherits the start point's project.
            if "@" not in attributes["target"]:
                attributes["target"] += "@" + project
            element(div, "j:transclude", type="external", **attributes)
        else:
            unit = by_stem[occurrence["unit"]]
            if lang not in unit["languages"]:
                continue
            if placed_reuse(unit, lang):
                place_reuse(div, unit, readings, lang, project)
            elif unit.get("in_place"):
                pages, nodes = placed_printing(unit, readings, lang)
                place_nodes(div, nodes)
                if pages is not None:
                    printed_in(div, unit)
                    if printings is None:
                        raise ValueError(f"{unit['stem']}: a printing outside the book")
                    printings.append(
                        (unit["stem"], pages, unit["printing"], printed_wording(nodes))
                    )
                elif printings is not None:
                    # A printing with no page of its own still sets its words: the
                    # others' breaks are told apart from it (`place_printing_breaks`).
                    printings.append((unit["stem"], [], None, printed_wording(nodes)))
            else:
                transclude_unit(div, unit, readings, project=project, documentary=True)


def built_standalone(readings, standalone):
    """Give each in-place unit ``standalone`` names (stem -> URN) its own module again.

    The unit keeps its URN as a module's (a host's, as its home's context) and
    stops being a printing in the spine.
    """
    for unit in readings["units"]:
        if unit["stem"] in standalone and unit.pop("in_place", False):
            unit.pop("printing", None)
            if "canonical_home" in unit:
                unit["canonical_home"]["context_urn"] = standalone[unit["stem"]]
            else:
                unit["urn"] = standalone[unit["stem"]]
            whole = unit.pop("standalone_transclude", None)
            if whole:
                # A printing of a range of a text's parts transcludes the text
                # whole in a module of its own, keeping its paragraphs; the
                # transclusion declares the printing's wording itself.
                unit.pop("wording_selection", None)
                for segment in (s for ss in unit["languages"].values() for s in ss):
                    segment.pop("canonical_end", None)
                    segment.pop("canonical")
                    segment["transclude"] = whole


def build_documents(source, project_directory, standalone=None):
    """Every generated (path, root), the readings and the files to remove; writes nothing.

    ``standalone`` maps the stem of an in-place unit to the URN of a module built
    for it anyway, as another volume that reprints the unit asks (the second
    day's appendices): the unit is built as it was before it was placed.
    """
    readings = json.loads((source / "readings.json").read_text(encoding="utf-8"))
    built_standalone(readings, standalone or {})
    validate_occurrences(readings)
    corrections_path = source / "corrections.json"
    correction_items = (
        json.loads(corrections_path.read_text(encoding="utf-8"))["corrections"]
        if corrections_path.exists()
        else []
    )
    front_path = source / "front.json"
    front_pages = (
        json.loads(front_path.read_text(encoding="utf-8"))["pages"]
        if front_path.exists()
        else []
    )
    validate_documentary_transclusions(readings)
    registry, problems = load_registry()
    if problems:
        raise ValueError("URN registry cannot be loaded cleanly")
    for unit in readings["units"]:
        identities = (
            ([unit["urn"]] if "urn" in unit else [])
            + [
                s[key]
                for segments in unit["languages"].values()
                for s in segments
                for key in (
                    "corresp",
                    "source",
                    "source_reference",
                    "source_reference_corresp",
                    "chapter_corresp",
                    "transclude",
                    "repeat",
                )
                if s.get(key)
            ]
            + [
                s["division"]["corresp"]
                for segments in unit["languages"].values()
                for s in segments
                if s.get("division", {}).get("corresp")
            ]
        )
        for segments in unit["languages"].values():
            for segment in segments:
                identities.extend(
                    segment[key]
                    for key in ("canonical", "canonical_end")
                    if segment.get(key)
                )
        identities.extend(
            unit[key] for key in ("canonical_whole", "text_corresp") if unit.get(key)
        )
        identities.extend(
            unit.get("canonical_home", {})[key]
            for key in ("urn", "text_corresp", "context_urn")
            if unit.get("canonical_home", {}).get(key)
        )
        if unit.get("publication_context"):
            identities.append(unit["publication_context"])
        identities.extend(unit.get("reuse", {}).values())
        identities += [
            citation["target"]
            for citations in unit.get("citations", {}).values()
            for citation in citations
            if citation.get("target", "").startswith("urn:x-opensiddur:")
        ]
        identities += [
            segment["repeat_cue"]["corresp"]
            for segments in unit["languages"].values()
            for segment in segments
            if segment.get("repeat_cue", {}).get("corresp")
        ]
        identities += [
            segment["source_reference_part"]["corresp"]
            for segments in unit["languages"].values()
            for segment in segments
            if segment.get("source_reference_part")
        ]
        quotations = [
            quotation
            for segments in unit["languages"].values()
            for segment in segments
            for fragment in segment["fragments"]
            for owner in [fragment]
            + [
                reading
                for alternative in fragment.get("alternatives", [])
                for reading in alternative["readings"]
                if isinstance(reading, dict)
            ]
            for quotation in owner.get("quotations", [])
        ]
        identities += [
            quotation[key]
            for quotation in quotations
            for key in (
                "source_reference",
                "chapter_corresp",
                "source_reference_corresp",
            )
            if quotation.get(key)
        ]
        identities += [
            quotation["source_reference_part"]["corresp"]
            for quotation in quotations
            if quotation.get("source_reference_part")
        ]
        for urn in identities:
            # The registry knows a renamed address by its text URN, and a folded
            # reprint by its home's.
            urn = home_urn(text_urn(urn))
            # Numeric scripture descendants can be implicit in the registered book.
            if registry.resolve(urn) != urn:
                raise ValueError(
                    f"Use the existing canonical URN, not its alias: {urn}"
                )
            parsed = parse_urn(urn)
            if (
                parsed.governed
                and urn not in registry.records
                and str(parsed.without_numeric_tail()) not in registry.records
            ):
                raise ValueError(f"Unregistered identity: {urn}")

    def urn_strings(value):
        if isinstance(value, dict):
            for key, child in value.items():
                if key.startswith("urn:x-opensiddur:"):
                    yield key
                yield from urn_strings(child)
        elif isinstance(value, list):
            for child in value:
                yield from urn_strings(child)
        elif isinstance(value, str) and value.startswith("urn:x-opensiddur:"):
            from opensiddur.exporter.urn import split_range

            start, end = split_range(value.partition("@")[0]) or (
                value.partition("@")[0],
                None,
            )
            yield start
            if end:
                yield end

    language_urns = {
        urn for unit in readings["units"] for urn in urn_strings(unit["languages"])
    }
    for urn in (
        language_urns
        | set(urn_strings(readings.get("wording_variants", [])))
        | set(urn_strings(readings.get("source_order", [])))
        | set(urn_strings(readings.get("expanded_order", [])))
        | {
            urn
            for unit in readings["units"]
            for key in (
                "wording_selection",
                "conditions",
                "citations",
                "source_encoding",
            )
            for urn in urn_strings(unit.get(key, []))
        }
    ):
        urn = home_urn(text_urn(urn))
        parsed = parse_urn(urn)
        if registry.resolve(urn) != urn:
            raise ValueError("Use canonical identity: " + urn)
        if (
            parsed.governed
            and urn not in registry.records
            and str(parsed.without_numeric_tail()) not in registry.records
        ):
            raise ValueError("Unregistered realization identity: " + urn)
    documents = []

    def service_sections(order):
        for occurrence in order:
            if "section" in occurrence:
                if occurrence.get("file"):
                    yield occurrence
                yield from service_sections(occurrence["order"])

    printings = {}
    for lang, project in PROJECTS.items():
        printings[lang] = []
        root, body = document(
            lang,
            project,
            "Prayerbook for the New Year — first day",
            ROOT_URN,
            index=True,
        )
        if front_pages:
            add_front(root, front_pages)
        div = element(body, "div", corresp=ROOT_URN)
        by_stem = {unit["stem"]: unit for unit in readings["units"]}
        for section in service_sections(readings.get("source_order", [])):
            if lang not in section.get("witnesses", PROJECTS):
                continue
            heading_key = section.get("heading")
            if isinstance(heading_key, dict):
                heading_key = heading_key.get(lang)
            title = (
                section["titles"][lang]
                if section.get("titles")
                else readings["documentary_instructions"][heading_key]["text"]
            )
            service_root, service_body = document(
                lang, project, title, section["corresp"]
            )
            inline_section = deepcopy(section)
            inline_section.pop("file")
            documentary_order(
                service_body,
                [inline_section],
                readings,
                by_stem,
                lang,
                project,
                printings[lang],
            )
            documents.append(
                (project_directory / project / (section["file"] + ".xml"), service_root)
            )
        documentary_order(
            div,
            readings.get(
                "source_order",
                [
                    {"unit": unit["stem"]}
                    for unit in readings["units"]
                    if not unit.get("canonical_parts")
                ],
            ),
            readings,
            by_stem,
            lang,
            project,
            printings[lang],
        )
        for unit in readings["units"]:
            if lang in unit["languages"]:
                context_unit, home_unit = prepare_documents(unit, readings)
                if not unit.get("in_place") and not placed_reuse(unit, lang):
                    documents.append(
                        (
                            project_directory / project / (unit["stem"] + ".xml"),
                            unit_document(context_unit, lang, VOLUME),
                        )
                    )
                if home_unit is not None:
                    documents.append(
                        (
                            project_directory
                            / project
                            / (unit["canonical_home"]["file"] + ".xml"),
                            unit_document(home_unit, lang, VOLUME),
                        )
                    )
        documents.append((project_directory / project / "index.xml", root))
    root, body = document(
        "he",
        EXPANDED,
        "Expanded Ashkenazi Mahzor",
        EXPANDED_URN,
        index=True,
    )
    for dependency in readings.get("dependencies", []):
        source_description = root.find(f".//{{{TEI}}}sourceDesc")
        bibliography = element(source_description, "bibl")
        element(
            bibliography,
            "ptr",
            target="/" + dependency["project"] + "/index#project_source_bibl",
        )
        element(bibliography, "note", dependency["reason"])
    if readings.get("expanded_coverage_note"):
        bibliography = root.find(f".//{{{TEI}}}sourceDesc/{{{TEI}}}bibl")
        element(
            bibliography, "note", readings["expanded_coverage_note"], type="encoding"
        ).set(XML + "lang", "en")
    add_front(root, [], expanded=True)
    div = element(body, "div", corresp=EXPANDED_URN)
    element(div, "head", "מחזור אשכנז מורחב").set(XML + "lang", "he")
    element(div, "head", "Expanded Ashkenazi Mahzor").set(XML + "lang", "en")
    # The same structural sequence drives Hebrew and any English counterparts.
    order = readings.get(
        "expanded_order",
        [
            {"unit": unit["stem"]}
            for unit in readings["units"]
            if not unit.get("canonical_parts")
        ],
    )
    by_stem = {unit["stem"]: unit for unit in readings["units"]}
    expanded_order(div, order, readings, by_stem)
    documents.append((project_directory / EXPANDED / "index.xml", root))
    apply_bound_corrections(documents, readings, correction_items, VOLUME)
    # A language witness removed from the readings must not remain discoverable
    # through refdb merely because an earlier build wrote its file.
    obsolete = [
        project_directory / project / (unit["stem"] + ".xml")
        for lang, project in PROJECTS.items()
        for unit in readings["units"]
        if lang not in unit["languages"]
        # A reprint the spine places has no module in that language (#451).
        or placed_reuse(unit, lang)
        # An in-place occurrence has no module (#451); a host's home keeps its own file.
        or unit.get("in_place")
        and unit.get("canonical_home", {}).get("file") != unit["stem"]
    ]
    obsolete += [
        project_directory / project / (section["file"] + ".xml")
        for lang, project in PROJECTS.items()
        for section in service_sections(readings.get("source_order", []))
        if lang not in section.get("witnesses", PROJECTS)
    ]
    # Each in-place printing's pages, in the homes of the texts it prints.
    homes = {
        unit["canonical_home"]["file"]
        for unit in readings["units"]
        if unit.get("canonical_home")
    } | {
        unit["stem"]
        for unit in readings["units"]
        if not unit.get("canonical_home") and not unit.get("in_place")
    }
    for lang, project in PROJECTS.items():
        place_printing_breaks(
            [
                root
                for path, root in documents
                if path.parent.name == project and path.stem in homes
            ],
            printings[lang],
        )
    apply_canonical_printings(documents, readings, VOLUME)
    validate_generated(documents, readings, VOLUME)
    paths_to_write = [path for path, _ in documents]
    if len(paths_to_write) != len(set(paths_to_write)):
        raise ValueError("Generated canonical home collides with another project file")
    # A home in one language may share its file name with another unit that lacks
    # that language (Aleinu's English home, #451): the file written is not obsolete.
    obsolete = [path for path in obsolete if path not in paths_to_write]
    return documents, readings, obsolete


def plan(source, project_directory):
    """What the build writes, without writing it: the generated (path, root)
    documents, the files it removes, and the other (path, text) files."""
    documents, readings, obsolete = build_documents(source, project_directory)
    paths_to_write = [path for path, _ in documents]
    home_manifest = source / "canonical_homes_manifest.json"
    current_homes = sorted(
        str(
            (
                project_directory / project / (unit["canonical_home"]["file"] + ".xml")
            ).relative_to(project_directory)
        )
        for project in PROJECTS.values()
        for unit in readings["units"]
        if unit.get("canonical_home")
        and project.rsplit("-", 1)[-1] in unit["languages"]
    )
    previous_homes = (
        json.loads(home_manifest.read_text(encoding="utf-8"))
        if home_manifest.exists()
        else []
    )
    for relative in previous_homes:
        path = Path(relative)
        if (
            len(path.parts) != 2
            or path.parts[0] not in PROJECTS.values()
            or not re.fullmatch(r"[a-z0-9_]+\.xml", path.name)
            or path.name == "index.xml"
        ):
            raise ValueError("Invalid prior canonical home path")
        candidate = project_directory / path
        if candidate not in paths_to_write:
            obsolete.append(candidate)
    files = [(home_manifest, json.dumps(current_homes, indent=2) + "\n")]
    settings_directory = project_directory.parent / "settings"
    for project, variant, parallel in [
        (PROJECTS["he"], "documentary", False),
        (PROJECTS["he"], "with_translation", True),
        (EXPANDED, "undated", True),
    ]:
        settings = {
            "description": "First-day Rosh ha-Shanah mahzor.",
            "requires_processor": ">=0.8.0.dev0",
            "book": {
                "project": project,
                "file_name": "index.xml",
                "title": "Prayerbook for the New Year — first day",
            },
            "annotations": list(PROJECTS.values()) if parallel else [PROJECTS["he"]],
            "priority": {
                "transclusion": [project]
                + [p for p in PROJECTS.values() if p != project],
                "instructions": [project]
                + [p for p in PROJECTS.values() if p != project],
            },
            "typography": {
                "instructions": {"from": "both"},
                "line_numbers": {"enabled": False},
                "paragraphs": {"line_spacing": 1.15},
                "markers": {"scan_links": {"placement": "margin"}},
            },
        }
        if parallel:
            settings["parallel"] = {"projects": [PROJECTS["en"]]}
        if project != EXPANDED:
            settings["electronic"] = {"day": "none"}
        if project == EXPANDED:
            settings["readings"] = {"abbreviations": "expanded"}
            for dependency in readings.get("dependencies", []):
                for kind in ("transclusion", "instructions"):
                    # Hebrew dependencies precede translations even when a
                    # future English witness acquires the same prayer URN.
                    settings["priority"][kind].insert(-1, dependency["project"])
        files.append(
            (
                settings_directory / project / (variant + ".yaml"),
                yaml.safe_dump(settings, allow_unicode=True, sort_keys=False),
            )
        )
    return documents, obsolete, files


def build(source, project_directory):
    documents, obsolete, files = plan(source, project_directory)
    paths = write_documents(
        renamed(documents, obsolete), validator=validate, obsolete_paths=obsolete
    )
    for path, text in files:
        path.parent.mkdir(parents=True, exist_ok=True)
        write_if_changed(path, text)
    print(f"{len(paths)} validated JLPTEI files")
    return paths


def check(source, project_directory, *, show_diff=False):
    """Compare what the build would write with the committed files; write nothing.

    Every committed file must be exactly what the recipe makes, so that a
    correction made only in the projects shows up here instead of being lost at
    the next build. Returns the count of each status (see `scan.roundtrip`).
    """
    documents, obsolete, files = plan(source, project_directory)
    return roundtrip.check(
        renamed(documents, obsolete),
        base=project_directory.parent,
        files=files,
        obsolete=obsolete,
        show_diff=show_diff,
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, default=SOURCETEXTS_ROOT)
    parser.add_argument("--project-directory", type=Path, default=PROJECT_DIRECTORY)
    roundtrip.add_check_arguments(parser, overwrite=False)
    args = parser.parse_args(argv)
    if roundtrip.check_requested(parser, args):
        return roundtrip.exit_status(
            check(args.source_root / BOOK, args.project_directory, show_diff=args.diff)
        )
    build(args.source_root / BOOK, args.project_directory)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
