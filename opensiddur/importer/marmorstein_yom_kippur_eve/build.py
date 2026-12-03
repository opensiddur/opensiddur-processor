"""Build the documentary witnesses from adjudicated image readings."""

import argparse
import hashlib
import json
from pathlib import Path

from lxml import etree

from opensiddur.common.constants import PROJECT_DIRECTORY, SOURCETEXTS_ROOT
from opensiddur.common.validate_names import load_spellings, respell, respell_urns
from opensiddur.importer.scan.authoring import (
    TEI,
    XML,
    J,
    append_words,
    conditional_scope,
    element,
    write_documents,
)
from opensiddur.importer.util.internet_archive import page_image_url
from opensiddur.importer.util.validation import validate

from . import BOOK, IDENTIFIER, PROJECTS, ROOT_URN, SOURCE_RECORD
from .arvit_amidah import accepted_data as amidah_data
from .arvit_amidah import amidah_documents
from .closing import accepted_data as closing_data
from .closing import closing_documents
from .confession import accepted_data as confession_data
from .confession import confession_documents
from .crown import accepted_data as crown_data
from .crown import crown_documents
from .evening import BATCH_EVENING, evening_documents
from .minchah import BATCH_MINCHAH, minchah_documents
from .preparation import BATCH, preparation_documents
from .selichot_following import accepted_data as following_data
from .selichot_following import selichot_following_documents
from .selichot_opening import accepted_data as selichot_data
from .selichot_opening import selichot_documents
from .selichot_poems import accepted_data as selichot_poems_data
from .selichot_poems import selichot_poem_documents
from .supplications import accepted_data as supplications_data
from .supplications import supplication_documents


def source_lines(parent, lines, indices):
    for number, index in enumerate(indices):
        if number:
            element(parent, "lb")
        line = lines[index]
        if line == "הוצאת פנחס נאלדשמידט":
            append_words(parent, "הוצאת פנחס ")
            choice = element(parent, "choice")
            element(choice, "sic", "נאלדשמידט")
            element(choice, "corr", "גאלדשמידט")
        else:
            append_words(parent, line)


def opening_document(lang, pages, layouts):
    project = PROJECTS[lang]
    root = etree.Element(
        f"{{{TEI}}}TEI", nsmap={"tei": TEI, "j": J}, attrib={XML + "lang": lang}
    )
    desc = element(element(root, "teiHeader"), "fileDesc")
    title = element(desc, "titleStmt")
    element(title, "title", "Prayerbook for the Eve of Atonement", type="main")
    for key, description in [
        ("trc", "AI-assisted image transcription"),
        ("mrk", "JLPTEI markup"),
    ]:
        resp = element(title, "respStmt")
        element(resp, "resp", description, key=key)
        element(
            resp,
            "name",
            "Codex",
            ref="urn:x-opensiddur:contributor:opensiddur.org/codex",
        )
    element(
        element(desc, "editionStmt"),
        "edition",
        "Opening front matter. Per-scan acceptance and review "
        "evidence are recorded in sources/marmorstein_yom_kippur_eve/batches/.",
    )
    pub = element(desc, "publicationStmt")
    element(
        element(pub, "distributor"),
        "ref",
        "Open Siddur Project",
        target="https://opensiddur.org",
    )
    element(pub, "idno", ROOT_URN + "@" + project, type="urn")
    element(
        element(pub, "availability", status="free"),
        "licence",
        "Creative Commons Zero (Public Domain Dedication)",
        target="http://www.creativecommons.org/publicdomain/zero/1.0",
    )
    source = element(desc, "sourceDesc")
    bibl = element(source, "bibl")
    bibl.set(XML + "id", "eve_source_bibl")
    element(bibl, "title", "Prayerbook for the Eve of Atonement")
    element(bibl, "editor", "Wolf Heidenheim", role="arranger")
    element(bibl, "editor", "Jenny Marmorstein", role="translator")
    element(bibl, "publisher", "Victor Goldschmidt Publishers")
    element(bibl, "pubPlace", "Basle")
    element(bibl, "date", "1965", when="1965")
    element(bibl, "idno", f"https://archive.org/details/{IDENTIFIER}", type="url")
    element(bibl, "idno", IDENTIFIER, type="internet_archive")
    element(bibl, "date", "2026-11-30", type="accessed", when="2026-11-30")
    element(bibl, "ref", "Open Siddur source record", target=SOURCE_RECORD)
    element(bibl, "note", "Digital imaging and document preparation: Aharon N. Varady.")
    element(
        bibl,
        "note",
        "WH transcribes the cover monogram; the adjacent Hebrew text is its legend. "
        "The website preface from volume one is not part of this source transcription.",
        type="encoding",
    )
    front = element(element(root, "text"), "front")
    for page in pages:
        # Paratext belongs to the physical volume, including its other-language
        # title pages. Parallel assembly does not supply a counterpart's front.
        element(front, "pb", facs=page_image_url(IDENTIFIER, page["scan_page"] - 1))
        gate = f"eve_front_s{page['scan_page']}"
        conditional_scope(
            front, gate, True, fs_type="opensiddur:paratext", feature="title-page"
        )
        if page["kind"] == "title":
            title_page = element(front, "titlePage")
            title_page.set(XML + "id", f"eve_s{page['scan_page']}")
            title_page.set(XML + "lang", page["language"])
            doc_title = element(title_page, "docTitle")
            layout = layouts[str(page["scan_page"])]
            groups = [
                layout["main"],
                layout.get("sub", []),
                *layout["bylines"],
                layout["imprint"],
            ]
            if [index for group in groups for index in group] != list(
                range(len(page["lines"]))
            ):
                raise ValueError(
                    "Title layout must cover each printed line once, in source order"
                )
            source_lines(
                element(doc_title, "titlePart", type="main"),
                page["lines"],
                layout["main"],
            )
            if layout.get("sub"):
                source_lines(
                    element(doc_title, "titlePart", type="sub"),
                    page["lines"],
                    layout["sub"],
                )
            for indices in layout["bylines"]:
                source_lines(element(title_page, "byline"), page["lines"], indices)
            source_lines(
                element(title_page, "docImprint"), page["lines"], layout["imprint"]
            )
        elif page["kind"] == "copyright":
            title_page = element(front, "titlePage")
            title_page.set(XML + "lang", page["language"])
            title_page.set(XML + "id", f"eve_s{page['scan_page']}")
            paragraph = element(title_page, "docImprint")
            for number, line in enumerate(page["lines"]):
                if number:
                    element(paragraph, "lb")
                append_words(paragraph, line)
        else:
            division = element(front, "div")
            division.set(XML + "id", f"eve_s{page['scan_page']}")
            division.set(XML + "lang", page["language"])
            for number, line in enumerate(page["lines"]):
                paragraph = element(division, "p")
                language = page.get("line_languages", {}).get(
                    str(number), page["language"]
                )
                if language != page["language"]:
                    paragraph = element(paragraph, "foreign")
                    paragraph.set(XML + "lang", language)
                paragraph.text = line
        element(front, "j:endConditional", target="#" + gate)
    element(element(front.getparent(), "body"), "div", corresp=ROOT_URN)
    return root


def normalize_document_names(targets):
    """Apply standard spellings to generated URNs and file references."""
    normalized = []
    spellings = load_spellings()
    for path, root in targets:
        path = path.with_name(respell(path.name, spellings))
        for node in root.iter():
            for key, value in node.attrib.items():
                if "urn:x-opensiddur:" in value:
                    value = respell_urns(value, spellings)
                if ".xml" in value:
                    value = respell(value, spellings)
                node.set(key, value)
        normalized.append((path, root))
    return normalized


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, default=SOURCETEXTS_ROOT)
    parser.add_argument("--project-directory", type=Path, default=PROJECT_DIRECTORY)
    args = parser.parse_args(argv)
    source = args.source_root / BOOK
    reading_path = source / "front_resolved.json"
    reading = json.loads(reading_path.read_text(encoding="utf-8"))
    checklist = json.loads(
        (source / "batches/front_matter_s1_s4/checklist.json").read_text(
            encoding="utf-8"
        )
    )
    if (
        hashlib.sha256(reading_path.read_bytes()).hexdigest()
        != checklist["gates"]["adjudication"]["resolved_sha256"]
    ):
        raise ValueError("Stale front-matter adjudication hash")
    layouts = json.loads((source / "front_layout.json").read_text(encoding="utf-8"))
    documents = {
        lang: opening_document(lang, reading["pages"], layouts) for lang in PROJECTS
    }
    targets = [
        (args.project_directory / PROJECTS[lang] / "index.xml", root)
        for lang, root in documents.items()
    ]
    preparation = source / BATCH / "resolved.json"
    if preparation.is_file():
        data = json.loads(preparation.read_text(encoding="utf-8"))
        documents["he"].find(f".//{{{TEI}}}edition").text = (
            "Documentary transcription. Per-scan acceptance and review evidence are recorded "
            "in sources/marmorstein_yom_kippur_eve/batches/."
        )
        gate = json.loads(
            (preparation.parent / "checklist.json").read_text(encoding="utf-8")
        )
        if (
            hashlib.sha256(preparation.read_bytes()).hexdigest()
            != gate["gates"]["adjudication"]["resolved_sha256"]
        ):
            raise ValueError("Stale preparation-rite adjudication hash")
        targets.extend(
            (args.project_directory / PROJECTS["he"] / name, root)
            for name, root in preparation_documents(documents["he"], data).items()
        )
    minchah = source / BATCH_MINCHAH / "resolved.json"
    if minchah.is_file():
        gate = json.loads(
            (minchah.parent / "checklist.json").read_text(encoding="utf-8")
        )
        if (
            hashlib.sha256(minchah.read_bytes()).hexdigest()
            != gate["gates"]["adjudication"]["resolved_sha256"]
        ):
            raise ValueError("Stale Minchah adjudication hash")
        data = json.loads(minchah.read_text(encoding="utf-8"))
        if data.get("status") != "adjudicated" or data.get("pending"):
            raise ValueError("Minchah source adjudication is incomplete")
        for lang, root in documents.items():
            root.find(f".//{{{TEI}}}edition").text = (
                "Documentary transcription. Per-scan review evidence is recorded in "
                "sources/marmorstein_yom_kippur_eve/batches/."
            )
            targets.extend(
                (args.project_directory / PROJECTS[lang] / name, doc)
                for name, doc in minchah_documents(root, lang, data).items()
            )
    evening = source / BATCH_EVENING / "resolved.json"
    if evening.is_file():
        gate = json.loads(
            (evening.parent / "checklist.json").read_text(encoding="utf-8")
        )
        if (
            hashlib.sha256(evening.read_bytes()).hexdigest()
            != gate["gates"]["adjudication"]["resolved_sha256"]
        ):
            raise ValueError("Stale Kol Nidrei adjudication hash")
        data = json.loads(evening.read_text(encoding="utf-8"))
        if data.get("status") != "adjudicated" or data.get("pending"):
            raise ValueError("Evening source adjudication is incomplete")
        amidah = amidah_data(source)
        supplications = supplications_data(source)
        selichot = selichot_data(source)
        poems = selichot_poems_data(source)
        following = following_data(source)
        confession = confession_data(source)
        closing = closing_data(source)
        crown = crown_data(source)
        for lang, root in documents.items():
            docs = evening_documents(root, lang, data)
            if amidah is not None:
                docs.update(amidah_documents(root, lang, amidah, docs["maariv.xml"]))
            if supplications is not None:
                docs.update(
                    supplication_documents(
                        root, lang, supplications, docs["maariv.xml"]
                    )
                )
            if selichot is not None:
                docs.update(
                    selichot_documents(root, lang, selichot, docs["maariv.xml"])
                )
            if poems is not None:
                docs.update(
                    selichot_poem_documents(root, lang, poems, docs["maariv.xml"])
                )
            if following is not None:
                docs.update(
                    selichot_following_documents(
                        root, lang, following, docs["maariv.xml"]
                    )
                )
            if confession is not None:
                docs.update(
                    confession_documents(root, lang, confession, docs["maariv.xml"])
                )
            if closing is not None:
                docs.update(closing_documents(root, lang, closing, docs["maariv.xml"]))
            if crown is not None:
                docs.update(crown_documents(root, lang, crown, docs["maariv.xml"]))
            targets.extend(
                (args.project_directory / PROJECTS[lang] / name, doc)
                for name, doc in docs.items()
            )
    for path in write_documents(normalize_document_names(targets), validator=validate):
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
