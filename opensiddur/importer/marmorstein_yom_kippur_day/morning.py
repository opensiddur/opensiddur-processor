"""Render daytime opening prayers from the target's reviewed literal witnesses."""

import argparse
import hashlib
import json
import re
from copy import deepcopy
from pathlib import Path

import yaml
from lxml import etree

from opensiddur.common.constants import PROJECT_DIRECTORY, SOURCETEXTS_ROOT
from opensiddur.common.validate_names import load_spellings, respell
from opensiddur.importer.marmorstein_rosh_hashanah_1.build import (
    rubric_words,
    unit_document,
    unit_urn,
    words,
)
from opensiddur.importer.marmorstein_rosh_hashanah_2.morning import conditional
from opensiddur.importer.marmorstein_rosh_hashanah_2.morning_witnesses import (
    range_source_pages,
)
from opensiddur.importer.marmorstein_yom_kippur_eve.build import (
    normalize_document_names,
)
from opensiddur.importer.scan.authoring import (
    TEI,
    XML,
    apply_corrections,
    element,
    write_documents,
)
from opensiddur.importer.util.internet_archive import page_image_url
from opensiddur.importer.util.validation import validate

from . import BOOK, IDENTIFIER, PROJECTS, ROOT_URN
from .build import opening_document

T = "{" + TEI + "}"
MORNING = ROOT_URN + "/shacharit"
BATCH = "batches/morning_s5_s25"


def witness_header(lang, project, title, urn, *, draft=False):
    if project != PROJECTS[lang]:
        raise ValueError("Witness project does not match its language")
    root = opening_document(lang, [], {})
    desc = root.find(T + "teiHeader/" + T + "fileDesc")
    desc.find(T + "titleStmt/" + T + "title").text = title
    desc.find(T + "publicationStmt/" + T + "idno").text = urn + "@" + project
    desc.find(T + "editionStmt/" + T + "edition").text = (
        "Daytime source witness. Exact acceptance scope is recorded in "
        "sources/marmorstein_yom_kippur_day/progress.json."
    )
    source = desc.find(T + "sourceDesc")
    source.clear()
    element(
        element(source, "bibl"), "ptr", target=f"/{project}/index#daytime_source_bibl"
    )
    text = root.find(T + "text")
    text.clear()
    return root, element(text, "body")


def literal_witness(unit, lang):
    unit = deepcopy(unit)
    unit.pop("reuse", None)
    unit.setdefault("opening_page", {})[lang] = True
    # Preserve repeated quotation occurrences without making an adapted anthology
    # another provider for the same canonical verse already printed at entry.
    if unit["stem"] == "morning_mah_tovu":
        context = unit["publication_context"]
        for part in unit["languages"][lang]:
            canonical = part.get("source", "")
            if canonical.startswith("urn:x-opensiddur:text:bible:"):
                book, chapter, verse = canonical.rsplit(":", 1)[-1].split("/")
                part["source_reference"] = canonical
                part["chapter_corresp"] = context + "/quote/" + book + "/" + chapter
                part["source_reference_corresp"] = part["chapter_corresp"] + "/" + verse
    for part in unit["languages"][lang]:
        if part.get("reference_unit") == "occurrence" and part.get(
            "source", ""
        ).startswith("urn:x-opensiddur:text:bible:"):
            part["source_reference"] = part["source"]
            part["chapter_corresp"] = unit_urn(unit) + "/repeat/quote/psalms/17"
            part["source_reference_corresp"] = part["chapter_corresp"] + "/6"
    root = unit_document(
        unit,
        lang,
        False,
        projects=PROJECTS,
        identifier=IDENTIFIER,
        document_factory=witness_header,
    )
    sources = range_source_pages(unit, lang)
    for marker in list(root.iter(T + "milestone")):
        source = sources.get(marker.get("corresp"))
        if source is None:
            continue
        attrs = {
            "ed": "1965",
            "facs": page_image_url(IDENTIFIER, int(source["scan"][1:]) - 1, size=""),
        }
        if source.get("printed_page") is not None:
            attrs["n"] = source["printed_page"]
        following = marker.getnext()
        if (
            following is not None
            and following.tag == T + "pb"
            and following.get("facs") == attrs["facs"]
            and not (marker.tail or "").strip()
        ):
            continue
        pb = element(marker.getparent(), "pb", **attrs)
        marker.addnext(pb)
        pb.tail, marker.tail = marker.tail, None
    # The source has citation labels, but no printed Bible verse/chapter numerals.
    # Bind partial chapter context without advertising a complete chapter witness.
    markers = list(root.iter(T + "milestone"))
    for index, marker in enumerate(markers):
        if (
            marker.get("unit") == "chapter"
            and marker.get("n")
            and not marker.get("corresp")
        ):
            verse = next(
                (n.get("corresp") for n in markers[index + 1 :] if n.get("corresp")), ""
            )
            if ":bible:" in verse:
                book, chapter = verse.split(":bible:", 1)[1].split("/")[:2]
                marker.set(
                    "corresp",
                    ROOT_URN
                    + "/morning_occurrences/"
                    + unit["stem"]
                    + "/quotation_"
                    + str(index + 1)
                    + "/"
                    + book
                    + "/"
                    + chapter,
                )
                marker.set(
                    "source", "urn:x-opensiddur:text:bible:" + book + "/" + chapter
                )
        if marker.get("unit") in ("chapter", "verse"):
            marker.attrib.pop("n", None)
    return root


def source_instruction(parent, item, lang):
    source = item["source"]
    if lang not in source["witnesses"]:
        return
    note = element(parent, "note", type=source.get("type", "instruction"))
    note.set(XML + "lang", source["language"])
    note.set("facs", page_image_url(IDENTIFIER, int(source["scan"][1:]) - 1, size=""))
    text = source["text"]
    if item.get("documentary_navigation"):
        match = re.search(r"\((?:P\. |page )\d+\.?\)", text)
        if match is None:
            raise ValueError("Printed navigation clause not found")
        words(note, text[: match.start()], source["language"])
        optional = element(note, "seg", type="optional-page-reference")
        optional.text = "(P. " if "P." in match[0] else "(page "
        ref = element(
            optional,
            "ref",
            type="page",
            target=item["documentary_navigation"]["target_by_language"][lang],
        )
        ref.tail = ".)" if "P." in match[0] else ")"
        optional.tail = text[match.end() :]
    else:
        rubric_words(note, source, source["language"])


def service_document(plan, units, lang, spellings):
    root, body = witness_header(
        lang,
        PROJECTS[lang],
        "תפלת שחרית" if lang == "he" else "Morning Prayer",
        MORNING,
    )
    div = element(body, "div", corresp=MORNING)
    notes = plan["local_instructions"]
    groups = {}
    current = div
    conditions = {
        "qorbanot_musaf_shabbat": "shabbat",
        "birkhot_hashachar_shelo_asani_ishah": "male",
        "birkhot_hashachar_sheasani_kirtzono": "female",
    }
    for occurrence in plan["documentary_order"]:
        key = respell(occurrence["key"], spellings)
        unit = units[key]
        if lang not in unit["languages"]:
            continue
        group = (
            "tallit"
            if key.startswith("tallith_")
            else "preliminaries"
            if key
            in (
                "morning_entrance_verses",
                "morning_mah_tovu",
                "shachar_avaqeshkha_gabirol",
                "morning_before_prayer",
                "yigdal",
            )
            else "blessings"
        )
        if group not in groups:
            section = element(div, "div")
            section.set(XML + "id", "morning_" + group)
            groups[group] = section
            headings = {
                "tallit": ["morning_tallit_heading"],
                "preliminaries": [
                    "morning_prayers_heading_he",
                    "morning_prayers_heading_en",
                ],
                "blessings": ["blessings_heading_he", "blessings_heading_en"],
            }[group]
            for item in notes:
                source = item["source"]
                if item["key"] in headings and lang in source["witnesses"]:
                    element(
                        section,
                        "pb",
                        n=source["printed_page"],
                        facs=page_image_url(
                            IDENTIFIER, int(source["scan"][1:]) - 1, size=""
                        ),
                    )
                    element(section, "head", source["text"]).set(
                        XML + "lang", source["language"]
                    )
        current = groups[group]
        condition = conditions.get(key)
        if condition:
            identifier = "morning_" + key + "_condition"
            control = conditional(current, identifier, condition)
            for item in notes:
                if (
                    item["placement"]["relation"] == "conditional_note"
                    and respell(str(item["placement"]["unit_or_group"]), spellings)
                    == key
                ):
                    source_instruction(control, item, lang)
            for note in list(control.findall(T + "note")):
                control.remove(note)
                control.insert(0, note)
        for relation in ("before", "call", "after"):
            if relation == "call":
                # A milestone range extracts words inside its source paragraph.
                # Give a complete documentary paragraph its own caller boundary.
                caller = (
                    element(current, "p")
                    if key in ("eizehu_meqoman", "middot")
                    else current
                )
                element(
                    caller,
                    "j:transclude",
                    type="external",
                    target=unit_urn(unit) + "@" + PROJECTS[lang],
                )
            else:
                for item in notes:
                    if (
                        item["placement"]["relation"] == relation
                        and respell(str(item["placement"]["unit_or_group"]), spellings)
                        == key
                    ):
                        source_instruction(current, item, lang)
        if condition:
            element(current, "j:endConditional", target="#" + identifier)
    # The unpaired tallit ending must close before the paired Prayers preface.
    preface_urn = MORNING + "/prayers"
    preface, content = witness_header(
        lang, PROJECTS[lang], "תפלות" if lang == "he" else "Prayers", preface_urn
    )
    container = element(content, "div", corresp=preface_urn)
    position = list(div).index(groups["preliminaries"])
    for group in ("preliminaries", "blessings"):
        container.append(groups[group])
    call = element(
        div, "j:transclude", type="external", target=preface_urn + "@" + PROJECTS[lang]
    )
    div.remove(call)
    div.insert(position, call)
    return root, preface


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, default=SOURCETEXTS_ROOT)
    parser.add_argument("--project-directory", type=Path, default=PROJECT_DIRECTORY)
    args = parser.parse_args(argv)
    batch = args.source_root / BOOK / BATCH
    recipe = json.loads((batch / "encoding_recipe.json").read_text(encoding="utf-8"))
    if (
        hashlib.sha256((batch / "resolved.json").read_bytes()).hexdigest()
        != recipe["resolved_sha256"]
    ):
        raise ValueError("Stale daytime morning resolved-source binding")
    approval = json.loads((batch / "source_approval.json").read_text(encoding="utf-8"))
    if (
        approval.get("status") != "approved_source_only"
        or approval.get("working_readings_sha256") != recipe["resolved_sha256"]
    ):
        raise ValueError("Daytime morning source approval is missing or stale")
    plan = json.loads((batch / "morning_order.json").read_text(encoding="utf-8"))
    spellings = load_spellings()
    units = {respell(u["stem"], spellings): u for u in recipe["units"]}
    documents = []
    for unit in units.values():
        for lang in unit["languages"]:
            documents.append(
                (
                    args.project_directory / PROJECTS[lang] / (unit["stem"] + ".xml"),
                    literal_witness(unit, lang),
                )
            )
    apply_corrections(
        {str(p.relative_to(args.project_directory)): root for p, root in documents},
        recipe["corrections"],
    )
    for lang in PROJECTS:
        service, preface = service_document(plan, units, lang, spellings)
        documents.extend(
            [
                (args.project_directory / PROJECTS[lang] / "morning.xml", service),
                (
                    args.project_directory
                    / PROJECTS[lang]
                    / "morning_prayers_service.xml",
                    preface,
                ),
            ]
        )
        path = args.project_directory / PROJECTS[lang] / "index.xml"
        root = etree.parse(str(path)).getroot()
        root.find(".//" + T + "editionStmt/" + T + "edition").text = (
            "Daytime documentary volume in progress. Current accepted scope is recorded "
            "in sources/marmorstein_yom_kippur_day/progress.json."
        )
        div = root.find(".//" + T + "body/" + T + "div")
        target = MORNING + "@" + PROJECTS[lang]
        if not any(n.get("target") == target for n in div):
            element(div, "j:transclude", type="external", target=target)
        documents.append((path, root))
    for path in write_documents(
        normalize_document_names(documents), validator=validate
    ):
        print(path)
    settings = args.project_directory.parent / "settings" / PROJECTS["he"]
    for variant in ("documentary_hebrew", "documentary_parallel"):
        path = settings / (variant + ".yaml")
        if path.exists():
            profile = yaml.safe_load(path.read_text(encoding="utf-8"))
            profile["annotations"] = [PROJECTS["he"]]
            if variant == "documentary_parallel":
                profile["annotations"].append(PROJECTS["en"])
            path.write_text(
                yaml.safe_dump(profile, allow_unicode=True, sort_keys=False),
                encoding="utf-8",
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
