"""Build the volume's opening documentary witnesses: its front matter.

This builder writes a volume-specific index.xml. It never writes day-one
projects. The ``assembly`` stage owns both index files, so this stage writes
nothing while ``assembly.json`` names them.
"""

import argparse
import json
from pathlib import Path

from opensiddur.common.constants import PROJECT_DIRECTORY, SOURCETEXTS_ROOT
from opensiddur.importer.heidenheim_1965.header import source_bibl
from opensiddur.importer.heidenheim_1965.text_urns import renamed
from opensiddur.importer.scan import roundtrip
from opensiddur.importer.scan.authoring import (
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
from .assembly import without_owned


def source_lines(parent, lines, indices):
    for number, index in enumerate(indices):
        if number:
            element(parent, "lb")
        append_words(parent, lines[index])


def opening_document(lang, pages, layouts):
    project = PROJECTS[lang]
    root, source = tei_document(
        lang,
        project,
        ROOT_URN,
        "Prayerbook for the New Year — second day",
        "Opening front matter. Later stages replace this statement when they add "
        "the services to the index.",
    )
    source_bibl(
        source,
        xml_id="day_two_source_bibl",
        title="Prayerbook for the New Year [Second Day]",
        identifier=IDENTIFIER,
        accessed="2026-11-25",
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
        gate = f"day_two_front_s{page['scan_page']}"
        conditional_scope(
            front, gate, True, fs_type="opensiddur:paratext", feature="title-page"
        )
        if page["kind"] == "title":
            title_page = element(front, "titlePage")
            title_page.set(XML + "id", f"day_two_s{page['scan_page']}")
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
            title_page.set(XML + "id", f"day_two_s{page['scan_page']}")
            paragraph = element(title_page, "docImprint")
            for number, line in enumerate(page["lines"]):
                if number:
                    element(paragraph, "lb")
                append_words(paragraph, line)
        else:
            division = element(front, "div")
            division.set(XML + "id", f"day_two_s{page['scan_page']}")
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


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, default=SOURCETEXTS_ROOT)
    parser.add_argument("--project-directory", type=Path, default=PROJECT_DIRECTORY)
    roundtrip.add_check_arguments(parser)
    args = parser.parse_args(argv)
    checking = roundtrip.check_requested(parser, args)
    source = args.source_root / BOOK
    reading = json.loads((source / "front_resolved.json").read_text(encoding="utf-8"))
    layouts = json.loads((source / "front_layout.json").read_text(encoding="utf-8"))
    documents = {
        lang: opening_document(lang, reading["pages"], layouts) for lang in PROJECTS
    }
    targets = [
        (args.project_directory / PROJECTS[lang] / "index.xml", root)
        for lang, root in documents.items()
    ]
    # The index is the assembly stage's once its manifest names it.
    targets = without_owned(targets, source, args.project_directory)
    if checking:
        return roundtrip.exit_status(
            roundtrip.check(
                renamed(targets),
                base=args.project_directory.parent,
                show_diff=args.diff,
            )
        )
    for path in write_documents(
        renamed(targets), validator=validate, overwrite=args.overwrite
    ):
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
