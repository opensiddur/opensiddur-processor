"""Build the documentary witnesses from the resolved image readings.

The modules of readings.json (the preparation rites of scans 5–9) are the
``modules`` stage's; this stage writes the index, the services and the modules
of the other batches.
"""

import argparse
import json
from pathlib import Path

from opensiddur.common.constants import PROJECT_DIRECTORY, SOURCETEXTS_ROOT
from opensiddur.common.validate_names import load_spellings, respell, respell_urns
from opensiddur.importer.heidenheim_1965.header import source_bibl
from opensiddur.importer.heidenheim_1965.text_urns import load_names, rename, renamer
from opensiddur.importer.scan import roundtrip
from opensiddur.importer.scan.authoring import (
    TEI,
    XML,
    append_words,
    conditional_scope,
    element,
    page_break,
    tei_document,
    write_documents,
)
from opensiddur.importer.util.validation import validate

from . import BOOK, IDENTIFIER, PROJECTS, ROOT_URN, SOURCE_RECORD
from .arvit_amidah import amidah_documents
from .arvit_amidah import resolved_data as amidah_data
from .closing import closing_documents
from .closing import resolved_data as closing_data
from .confession import confession_documents
from .confession import resolved_data as confession_data
from .crown import crown_documents
from .crown import resolved_data as crown_data
from .evening import BATCH_EVENING, evening_documents
from .minchah import BATCH_MINCHAH, minchah_documents
from .preparation import BATCH, preparation_transclusions
from .selichot_following import resolved_data as following_data
from .selichot_following import selichot_following_documents
from .selichot_opening import resolved_data as selichot_data
from .selichot_opening import selichot_documents
from .selichot_poems import resolved_data as selichot_poems_data
from .selichot_poems import selichot_poem_documents
from .supplications import resolved_data as supplications_data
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
    root, source = tei_document(
        lang,
        project,
        ROOT_URN,
        "Prayerbook for the Eve of Atonement",
        "Opening front matter. Per-scan acceptance and review "
        "evidence are recorded in sources/marmorstein_yom_kippur_eve/batches/.",
    )
    source_bibl(
        source,
        xml_id="eve_source_bibl",
        title="Prayerbook for the Eve of Atonement",
        identifier=IDENTIFIER,
        accessed="2026-11-30",
        record=SOURCE_RECORD,
        notes=[
            ("Digital imaging and document preparation: Aharon N. Varady.", None),
            (
                "WH transcribes the cover monogram; the adjacent Hebrew text is its "
                "legend. The website preface from volume one is not part of this "
                "source transcription.",
                "encoding",
            ),
        ],
    )
    front = element(element(root, "text"), "front")
    for page in pages:
        # Paratext belongs to the physical volume, including its other-language
        # title pages. Parallel assembly does not supply a counterpart's front.
        page_break(front, IDENTIFIER, page["scan_page"])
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


#: Each passage the readings address by its place, by that old address, and its text URN
#: (the rules of :mod:`opensiddur.importer.heidenheim_1965.text_urns`).
NAMES_FILE = Path(__file__).with_name("text_urns.tsv")


def text_names(targets, names_file=NAMES_FILE):
    """``targets`` with every passage's old `siddur:` address renamed to its text URN.

    A `siddur:` URN names a place and holds no words (`specs/SIDDUR_URN_SCHEME.md`); the
    readings keep the addresses they were reviewed under.
    """
    rewrite = renamer(load_names(names_file))
    projects = frozenset(PROJECTS.values())
    for _, root in targets:
        rename(root, rewrite, projects)
    return targets


def normalize_document_names(targets):
    """Apply standard spellings to generated URNs and file references."""
    normalized = []
    spellings = load_spellings()
    for path, root in targets:
        path = path.with_name(respell(path.name, spellings))
        for node in root.iter():
            # Text that is a URN (a header's idno), not words that happen to match.
            if node.text and node.text.strip().startswith("urn:x-opensiddur:"):
                node.text = respell_urns(node.text, spellings)
            for key, value in node.attrib.items():
                if "urn:x-opensiddur:" in value:
                    value = respell_urns(value, spellings)
                if ".xml" in value:
                    value = respell(value, spellings)
                node.set(key, value)
        normalized.append((path, root))
    return normalized


def documents(source, project_directory):
    """(path, root) for every file this stage writes."""
    reading_path = source / "front_resolved.json"
    reading = json.loads(reading_path.read_text(encoding="utf-8"))
    layouts = json.loads((source / "front_layout.json").read_text(encoding="utf-8"))
    indexes = {
        lang: opening_document(lang, reading["pages"], layouts) for lang in PROJECTS
    }
    targets = [
        (project_directory / PROJECTS[lang] / "index.xml", root)
        for lang, root in indexes.items()
    ]
    preparation = source / BATCH / "resolved.json"
    if preparation.is_file():
        data = json.loads(preparation.read_text(encoding="utf-8"))
        indexes["he"].find(f".//{{{TEI}}}edition").text = (
            "Documentary transcription. Per-scan acceptance and review evidence are recorded "
            "in sources/marmorstein_yom_kippur_eve/batches/."
        )
        preparation_transclusions(indexes["he"], data)
    minchah = source / BATCH_MINCHAH / "resolved.json"
    if minchah.is_file():
        data = json.loads(minchah.read_text(encoding="utf-8"))
        for lang, root in indexes.items():
            root.find(f".//{{{TEI}}}edition").text = (
                "Documentary transcription. Per-scan review evidence is recorded in "
                "sources/marmorstein_yom_kippur_eve/batches/."
            )
            targets.extend(
                (project_directory / PROJECTS[lang] / name, doc)
                for name, doc in minchah_documents(root, lang, data).items()
            )
    evening = source / BATCH_EVENING / "resolved.json"
    if evening.is_file():
        data = json.loads(evening.read_text(encoding="utf-8"))
        amidah = amidah_data(source)
        supplications = supplications_data(source)
        selichot = selichot_data(source)
        poems = selichot_poems_data(source)
        following = following_data(source)
        confession = confession_data(source)
        closing = closing_data(source)
        crown = crown_data(source)
        for lang, root in indexes.items():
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
                (project_directory / PROJECTS[lang] / name, doc)
                for name, doc in docs.items()
            )
    return text_names(normalize_document_names(targets))


def owned_paths(source, project_directory):
    """The resolved paths this stage writes, which no module may overwrite."""
    return {path.resolve() for path, _ in documents(source, project_directory)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, default=SOURCETEXTS_ROOT)
    parser.add_argument("--project-directory", type=Path, default=PROJECT_DIRECTORY)
    roundtrip.add_check_arguments(parser, overwrite=False)
    args = parser.parse_args(argv)
    checking = roundtrip.check_requested(parser, args)
    targets = documents(args.source_root / BOOK, args.project_directory)
    if checking:
        return roundtrip.exit_status(
            roundtrip.check(
                targets, base=args.project_directory.parent, show_diff=args.diff
            )
        )
    for path in write_documents(targets, validator=validate):
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
