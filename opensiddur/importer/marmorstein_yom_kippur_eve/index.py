"""The volume's index: its title pages and front matter, from the resolved image
readings (``front_resolved.json``, laid out by ``front_layout.json``). The
``assembly`` stage writes both index files and fills their bodies with the
services (``index_document``).
"""

import json

from opensiddur.importer.heidenheim_1965.header import source_bibl
from opensiddur.importer.scan.authoring import (
    XML,
    append_words,
    conditional_scope,
    element,
    page_break,
    tei_document,
)

from . import IDENTIFIER, PROJECTS, ROOT_URN, SOURCE_RECORD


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


def index_document(lang, source):
    """The index of `lang` with its front matter and an empty body division."""
    front = json.loads((source / "front_resolved.json").read_text(encoding="utf-8"))
    layouts = json.loads((source / "front_layout.json").read_text(encoding="utf-8"))
    return opening_document(lang, front["pages"], layouts)
