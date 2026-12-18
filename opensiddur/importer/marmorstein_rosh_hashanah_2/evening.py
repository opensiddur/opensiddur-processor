"""Assemble the second-night documentary and expanded sequences.

The sequence recipe holds order and contextual rubrics; the words are the
``excerpt_witness`` units of readings.json, which the ``modules`` stage builds.
"""

import argparse
import copy
import json
from pathlib import Path

from lxml import etree

from opensiddur.common.constants import PROJECT_DIRECTORY, SOURCETEXTS_ROOT
from opensiddur.importer.heidenheim_1965.text_urns import renamed
from opensiddur.importer.scan import roundtrip
from opensiddur.importer.scan.authoring import (
    ROLE,
    TEI,
    XML,
    J,
    conditional,
    declaration,
    element,
    page_break,
    rubric_note,
    source_pointer,
    tei_document,
    write_documents,
)
from opensiddur.importer.util.internet_archive import page_image_url
from opensiddur.importer.util.validation import validate

from . import BOOK, IDENTIFIER, PROJECTS, ROOT_URN
from .assembly import place_nodes, without_owned
from .build import opening_document
from .modules import EXCERPT_EDITION, load_readings, placed

EXPANDED = "machzor_expanded-opensiddur-he"
EXPANDED_URN = (
    "urn:x-opensiddur:text:siddur:machzor_expanded/rosh_hashanah/day_two/arvit"
)
EVENING_URN = ROOT_URN + "/maariv"
FIRST_DAY = "prayerbook_for_the_new_year-heidenheim-1965-he"


def excerpt_header(unit, lang, witness):
    """A header with this volume's source credits and the printed pages it covers.

    The document's ``tei:text`` is empty.
    """
    root, source = tei_document(
        lang, PROJECTS[lang], unit["urn"], unit["titles"][lang], EXCERPT_EDITION
    )
    source_pointer(
        source,
        f"/{PROJECTS[lang]}/index#day_two_source_bibl",
        scope=(
            "pages",
            witness["printed_page"],
            witness.get("printed_page_end", witness["printed_page"]),
        ),
    )
    element(root, "text")
    return root


def is_verse_range(unit):
    """Whether a unit is a range of whole verses (``book/c/v-/c/v``)."""
    return (
        unit["urn"].startswith("urn:x-opensiddur:text:bible:") and "-/" in unit["urn"]
    )


def sequence_units(source):
    """The units the sequence transcludes, by stem: readings.json's excerpt
    witnesses, and its in-place occurrences, each with the content it places in
    each language (``placed``)."""
    readings = load_readings(source)
    excerpts = set(readings.get("module_conventions", {}).get("excerpt_witness", []))
    units = {}
    for unit in readings["units"]:
        if unit.get("in_place"):
            units[unit["stem"]] = dict(
                unit,
                placed={
                    lang: placed(unit, readings, lang) for lang in unit["languages"]
                },
            )
        elif unit["stem"] in excerpts:
            units[unit["stem"]] = unit
    return units


def settings(parent, expressions):
    """Use registered feature structures, with values retaining their actual kind."""
    for expression in expressions:
        fs = element(parent, "fs", type=expression["type"])
        field = element(fs, "f")
        field.set("name", expression["feature"])
        value = expression["value"]
        if isinstance(value, bool):
            element(field, "binary", value="true" if value else "false")
        elif isinstance(value, int):
            element(field, "numeric", value=str(value))
        else:
            raise ValueError("Sequence setting must be boolean or numeric")


def source_note(parent, reading, *, description=False):
    note = rubric_note(
        parent,
        reading["language"],
        reading["text"],
        kind="description" if description or reading.get("role") else "instruction",
    )
    if reading.get("role"):
        note.set("corresp", ROLE + reading["role"])
    if reading.get("expansion"):
        note.text = None
        choice = element(note, "choice")
        element(choice, "abbr", reading["text"])
        element(choice, "expan", reading["expansion"])
    if "scan_page" in reading:
        note.set("facs", page_image_url(IDENTIFIER, reading["scan_page"] - 1))
    return note


def readings_for(item, lang, expanded):
    """Facing-page copies of one English rubric are one expanded instruction."""
    readings = item["readings"].values() if expanded else [item["readings"].get(lang)]
    seen = set()
    for reading in readings:
        if not reading:
            continue
        key = (reading["language"], reading["text"])
        if key not in seen:
            seen.add(key)
            yield reading


def source_notes(parent, readings, *, description=False):
    """Keep a shared bilingual rubric together without swapping its columns."""
    readings = list(readings)
    if len(readings) == 2 and len({r["language"] for r in readings}) == 2:
        note = element(
            parent,
            "note",
            type="description"
            if description or any(r.get("role") for r in readings)
            else "instruction",
        )
        roles = {r.get("role") for r in readings}
        if len(roles) == 1 and None not in roles:
            note.set("corresp", ROLE + roles.pop())
        for reading in readings:
            temporary = etree.Element(f"{{{TEI}}}div")
            source = source_note(temporary, reading, description=description)
            phrase = element(note, "foreign", source.text)
            phrase.attrib.update(source.attrib)
            phrase.attrib.pop("type", None)
            phrase.extend(source)
        return
    for reading in readings:
        source_note(parent, reading, description=description)


def printed_home(caller, units):
    """The URN of the canonical home whose words an in-place caller prints."""
    from opensiddur.importer.heidenheim_1965.realizations import segment_identity

    pointer = next(
        segment["canonical"]
        for segments in caller["languages"].values()
        for segment in segments
        if segment.get("canonical")
    )
    homes = {
        host["canonical_home"]["urn"]
        for host in units.values()
        if host.get("canonical_home")
        and any(
            segment_identity(segment) == pointer
            for segments in host["languages"].values()
            for segment in segments
        )
    }
    if len(homes) != 1:
        raise ValueError(f"{caller['stem']}: no single home prints {pointer}")
    return homes.pop()


def render_sequence(parent, sequence, lang, *, expanded, units):
    for item in sequence:
        kind = item["kind"]
        if kind == "module":
            unit = units[item["file"]]
            if not expanded and lang not in unit["languages"]:
                continue
            if expanded and "urn" not in unit:
                # An in-place caller prints a home's text: the home, by its URN.
                attributes = {"target": printed_home(unit, units)}
            elif expanded:
                attributes = {"target": unit["urn"]}
                if is_verse_range(unit):
                    verses = unit["languages"]["he"]
                    attributes = {
                        "target": verses[0]["corresp"],
                        "targetEnd": verses[-1]["corresp"],
                    }
            elif unit.get("in_place"):
                # A printing of other texts, with no module of its own.
                place_nodes(parent, [copy.deepcopy(n) for n in unit["placed"][lang]])
                continue
            else:
                suffix = "@" + PROJECTS[lang]
                attributes = {"target": unit["urn"] + suffix}
            element(parent, "j:transclude", type="external", **attributes)
        elif kind == "note":
            source_notes(
                parent,
                readings_for(item, lang, expanded),
                description=item.get("rubric_kind") == "description",
            )
        elif kind == "direction":
            target_parent = parent
            if expanded and item.get("separate_heading"):
                container = element(parent, "div")
                target_parent = container
                for reading in readings_for(item, lang, expanded):
                    heading = element(container, "head", reading["text"])
                    heading.set(XML + "lang", reading["language"])
                    if "scan_page" in reading:
                        heading.set(
                            "facs", page_image_url(IDENTIFIER, reading["scan_page"] - 1)
                        )
            else:
                source_notes(
                    parent, readings_for(item, lang, expanded), description=expanded
                )
            if expanded:
                for target in item["targets"]:
                    element(
                        target_parent, "j:transclude", type="external", target=target
                    )
        elif kind == "condition":
            temporary = etree.Element(f"{{{TEI}}}div")
            render_sequence(
                temporary, item["items"], lang, expanded=expanded, units=units
            )
            if not len(temporary):
                continue
            scope = conditional(parent, item["id"])
            rubrics = list(
                readings_for({"readings": item.get("rubrics", {})}, lang, expanded)
            )
            if len(rubrics) == 1:
                source_note(scope, rubrics[0])
            elif rubrics:
                note = element(scope, "note", type="instruction")
                for reading in rubrics:
                    phrase = element(note, "foreign", reading["text"])
                    phrase.set(XML + "lang", reading["language"])
                    if "scan_page" in reading:
                        phrase.set(
                            "facs", page_image_url(IDENTIFIER, reading["scan_page"] - 1)
                        )
            settings(element(scope, "j:all"), item["expressions"])
            parent.extend(temporary)
            element(parent, "j:endConditional", target="#" + item["id"])
        elif kind == "declare":
            temporary = etree.Element(f"{{{TEI}}}div")
            render_sequence(
                temporary, item["items"], lang, expanded=expanded, units=units
            )
            if not len(temporary):
                continue
            settings(declaration(parent, item["id"], []), item["expressions"])
            parent.extend(temporary)
            element(parent, "j:endDeclare", target="#" + item["id"])
        elif kind == "section":
            # No empty documentary counterpart is made for Hebrew-only entrance.
            if not expanded and lang not in item["headings"]:
                continue
            div = element(parent, "div")
            div.set(XML + "id", item["id"])
            page = item.get("source_pages", {}).get(lang) if not expanded else None
            if page:
                page_break(
                    div,
                    IDENTIFIER,
                    page["scan_page"],
                    printed=page["printed_page"],
                    ed="1965",
                )
            headings = (
                item.get("expanded_headings", item["headings"]).items()
                if expanded
                else [(lang, item["headings"][lang])]
            )
            for language, heading in headings:
                node = element(div, "head", heading)
                node.set(XML + "lang", language)
            render_sequence(div, item["items"], lang, expanded=expanded, units=units)
        else:
            raise ValueError("Unsupported sequence item: " + kind)


def sequence_document(
    recipe,
    units,
    lang,
    *,
    expanded=False,
    expanded_index=None,
    documentary_urn=EVENING_URN,
):
    if expanded:
        root = etree.Element(
            f"{{{TEI}}}TEI", nsmap={"tei": TEI, "j": J}, attrib={XML + "lang": "he"}
        )
        root.append(copy.deepcopy(expanded_index.find(f"{{{TEI}}}teiHeader")))
        desc = root.find(f"{{{TEI}}}teiHeader/{{{TEI}}}fileDesc")
        desc.find(
            f"{{{TEI}}}titleStmt/{{{TEI}}}title"
        ).text = "Second-night Rosh ha-Shanah Maariv"
        desc.find(f"{{{TEI}}}publicationStmt/{{{TEI}}}idno").text = (
            EXPANDED_URN + "@" + EXPANDED
        )
        desc.find(f"{{{TEI}}}editionStmt/{{{TEI}}}edition").text = (
            "Expanded second-night sequence. Per-batch source, encoding and presentation "
            "acceptance is recorded in sources/marmorstein_rosh_hashanah_2/batches/."
        )
        source = desc.find(f"{{{TEI}}}sourceDesc")
        source.clear()
        for language, project in PROJECTS.items():
            bibl = element(source, "bibl")
            element(bibl, "ptr", target=f"/{project}/index#day_two_source_bibl")
            element(
                bibl,
                "note",
                "Second-day printed witness: "
                + language
                + ". Missing translations remain absent.",
            )
        for dependency in recipe["dependencies"]:
            bibl = element(source, "bibl")
            element(
                bibl,
                "ptr",
                target="/" + dependency["project"] + "/index#project_source_bibl",
            )
            element(
                bibl,
                "note",
                dependency["reason"]
                + " Borrowed units: "
                + ", ".join(dependency["targets"]),
            )
        text = element(root, "text")
    else:
        unit = {"urn": documentary_urn, "titles": recipe["titles"]}
        start = "1" if lang == "he" and documentary_urn == EVENING_URN else "2"
        root = excerpt_header(
            unit,
            lang,
            {"printed_page": start, "printed_page_end": "11" if lang == "he" else "10"},
        )
        text = root.find(f"{{{TEI}}}text")
        text.clear()
    div = element(
        element(text, "body"),
        "div",
        corresp=EXPANDED_URN if expanded else documentary_urn,
    )
    if expanded:
        gate = conditional(div, "second_night_selection")
        settings(element(gate, "j:all"), recipe["selection"])
        settings(declaration(div, "second_night_settings", []), recipe["context"])
    render_sequence(div, recipe["sequence"], lang, expanded=expanded, units=units)
    if expanded:
        element(div, "j:endDeclare", target="#second_night_settings")
        element(div, "j:endConditional", target="#second_night_selection")
    return root


def titqabbal_document(project_directory):
    """Expose an existing first-day text boundary without editing its file."""
    path = project_directory / FIRST_DAY / "morning_full_kaddish.xml"
    root = etree.parse(str(path)).getroot()
    urn = "urn:x-opensiddur:text:prayer:kaddish/titqabbal/text"
    spans = root.xpath("//tei:seg[@source=$urn]", namespaces={"tei": TEI}, urn=urn)
    if len(spans) != 1:
        raise ValueError("Titqabbal dependency must have one exact source span")
    span = spans[0]
    # The Kaddish's own printing's page: a folded reprint's breaks stand in its
    # wording's option, after the home's own (the first; see rosh_hashanah_reprints)
    pages = span.xpath(
        "preceding::tei:pb[not(ancestor::j:option[preceding-sibling::j:option])][1]",
        namespaces={"tei": TEI, "j": J},
    )
    if not pages:
        raise ValueError("Titqabbal dependency needs its own scan provenance")
    desc = root.find(f"{{{TEI}}}teiHeader/{{{TEI}}}fileDesc")
    desc.find(f"{{{TEI}}}titleStmt/{{{TEI}}}title").text = "תתקבל"
    desc.find(f"{{{TEI}}}publicationStmt/{{{TEI}}}idno").text = urn + "@" + EXPANDED
    desc.find(f"{{{TEI}}}editionStmt/{{{TEI}}}edition").text = (
        "Compatible first-day Hebrew dependency, not printed in the second-night batch. "
        "An exact existing text boundary is exposed without changing the accepted source witness."
    )
    source = desc.find(f"{{{TEI}}}sourceDesc")
    source.clear()
    bibl = element(source, "bibl")
    element(bibl, "ptr", target=f"/{FIRST_DAY}/index#project_source_bibl")
    element(
        bibl,
        "note",
        "Exact Titqabbal petition from morning_full_kaddish.xml; "
        "cantor/congregation directions and supplementary responses are not part of this unit.",
    )
    body = root.find(f"{{{TEI}}}text")
    body.clear()
    div = element(element(body, "body"), "div", corresp=urn)
    page = copy.deepcopy(pages[0])
    page.tail = None
    # one printing here: the edition alone names its page
    if page.get("ed"):
        page.set("ed", page.get("ed").split()[0])
    div.append(page)
    paragraph = element(div, "p")
    paragraph.set(XML + "lang", "arc")
    copied = copy.deepcopy(span)
    copied.tail = None
    # The extracted provider owns this identity; its bibliography/facs cite
    # the edition. Retain the original selector only in the source witness.
    del copied.attrib["source"]
    copied.set("facs", page.get("facs"))
    paragraph.append(copied)
    return root


def documentary_documents(recipe, units, lang):
    """Keep the shared evening preamble out of the untranslated entrance."""
    if len(recipe["sequence"]) != 2:
        raise ValueError("Evening recipe needs entrance and service sections")
    service = sequence_document(
        dict(recipe, sequence=recipe["sequence"][1:]),
        units,
        lang,
        documentary_urn=EVENING_URN + "/service",
    )
    root = sequence_document(dict(recipe, sequence=recipe["sequence"][:1]), units, lang)
    entry = root.find(f"{{{TEI}}}text/{{{TEI}}}body/{{{TEI}}}div")
    element(
        entry,
        "j:transclude",
        type="external",
        target=EVENING_URN + "/service@" + PROJECTS[lang],
    )
    return root, service


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, default=SOURCETEXTS_ROOT)
    parser.add_argument("--project-directory", type=Path, default=PROJECT_DIRECTORY)
    roundtrip.add_check_arguments(parser)
    args = parser.parse_args(argv)
    checking = roundtrip.check_requested(parser, args)
    source = args.source_root / BOOK
    path = source / "batches/maariv_s5_s24/evening_sequence.json"
    recipe = json.loads(path.read_text(encoding="utf-8"))
    # The recipe's ``prayer_recipes`` names readings.json, whose excerpt units
    # ``sequence_units`` reads.
    units = sequence_units(source)
    front = json.loads((source / "front_resolved.json").read_text(encoding="utf-8"))
    layouts = json.loads((source / "front_layout.json").read_text(encoding="utf-8"))
    targets = []
    for lang in PROJECTS:
        # Pair the evening heading only after the Hebrew-only entrance. A shared
        # transcluded service boundary prevents its English preamble drifting
        # onto the entrance when the two documentary roots are compiled together.
        root, service = documentary_documents(recipe, units, lang)
        targets.append(
            (args.project_directory / PROJECTS[lang] / "maariv_service.xml", service)
        )
        targets.append(
            (args.project_directory / PROJECTS[lang] / "second_night.xml", root)
        )
        index = opening_document(lang, front["pages"], layouts)
        index.find(
            f"{{{TEI}}}teiHeader/{{{TEI}}}fileDesc/{{{TEI}}}editionStmt/{{{TEI}}}edition"
        ).text = (
            "JLPTEI digitization. Independent image readings and adjudications are "
            "recorded in sources/marmorstein_rosh_hashanah_2/."
        )
        div = index.find(f"{{{TEI}}}text/{{{TEI}}}body/{{{TEI}}}div")
        element(
            div,
            "j:transclude",
            type="external",
            target=EVENING_URN + "@" + PROJECTS[lang],
        )
        targets.append((args.project_directory / PROJECTS[lang] / "index.xml", index))
    expanded_path = args.project_directory / EXPANDED / "index.xml"
    expanded_index = etree.parse(str(expanded_path)).getroot()
    root = sequence_document(
        recipe, units, "he", expanded=True, expanded_index=expanded_index
    )
    targets.append((expanded_path.parent / "second_night.xml", root))
    targets.append(
        (
            expanded_path.parent / "kaddish_titqabbal.xml",
            titqabbal_document(args.project_directory),
        )
    )
    # The first-day texts the night uses without printing them (Yigdal, the
    # Kaddish) carry their own page markers; the first-day importer writes them
    # (recipe keys `opening_page`, `division.opening_page`, `page_marker`).
    targets = without_owned(targets, args.source_root / BOOK, args.project_directory)
    if checking:
        return roundtrip.exit_status(
            roundtrip.check(
                renamed(targets),
                base=args.project_directory.parent,
                show_diff=args.diff,
            )
        )
    for target in write_documents(
        renamed(targets), validator=validate, overwrite=args.overwrite
    ):
        print(target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
