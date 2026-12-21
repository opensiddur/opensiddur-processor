"""Render one unit of a Heidenheim–Marmorstein recipe as a JLPTEI document.

The unit recipe format is the one day one's ``readings.json`` uses; a volume supplies
its projects, scan identifier and header (`heidenheim_1965.volume.Volume`).
"""

import re
import unicodedata
from copy import deepcopy

from lxml import etree

from opensiddur.importer.scan.authoring import (
    ROLE,
    TEI,
    XML,
    append_words,
    conditional,
    declaration,
    element,
    feature_structures,
    mixed_words,
    numbered_words,
    page_break,
    rubric_note,
)
from opensiddur.importer.scan.navigation import page_reference
from opensiddur.importer.util.internet_archive import page_image_url

from .realizations import selection

ROLE_LABELS = {
    "reader": "חזן",
    "congregation": "קהל",
    "reader_and_congregation": "קהל וחזן",
    "oleh": "העולה לתורה",
    "blower": "תוקע",
}
# Roles a speaker can name besides those above. The Yom Kippur eve volume prints
# "קהל וחזן" / "Congregation and Reader" (congregation first) as a role of its own.
SPEAKER_ROLES = {*ROLE_LABELS, "congregation_and_reader"}


def words(parent, text, lang):
    if lang == "en":
        mixed_words(parent, text)
    else:
        # Names are marked when the document is written, by the shared marker (#391).
        append_words(parent, text)


def enlarged_words(parent, text, letters, lang):
    """`text`, with each of `letters` (one source character each) printed large."""
    if any(len(letter) != 1 or text.count(letter) != 1 for letter in letters):
        raise ValueError("Each enlarged letter must identify one source character")
    for part in re.split("([" + re.escape("".join(letters)) + "])", text):
        if part in letters:
            element(parent, "c", part, rend="large")
        else:
            words(parent, part, lang)


def optional_words(parent, text, spans, lang, identifier, *, strict=False):
    """Keep intrinsic optional words inside their selected source printing."""
    for number, span in enumerate(spans):
        if strict and (
            span.get("printed") != "(" + span.get("text", "") + ")"
            or not span.get("text")
            or text.count(span["printed"]) != 1
        ):
            raise ValueError(
                "Optional words require one exact parenthesized source span"
            )
        before, found, text = text.partition(span["printed"])
        if not found:
            raise ValueError("Optional word not found in its source fragment")
        words(parent, before, lang)
        if span.get("marked_variant_id"):
            # Opt-in: a marked variant with its own identity, scoped by its one
            # feature structure.
            scope = element(parent, "j:conditional")
            scope.set(XML + "id", span["marked_variant_id"])
            scope.set("type", "marked")
            feature_structures(
                scope,
                [{"type": "opensiddur:variant", "features": {span["condition"]: True}}],
            )
            words(parent, span["text"], lang)
            element(parent, "j:endConditional", target="#" + span["marked_variant_id"])
            continue
        key = identifier + "_" + str(number)
        conditional(
            parent,
            key,
            [
                {
                    "operator": "all",
                    "conditions": [
                        {
                            "type": "opensiddur:variant",
                            "features": {span["condition"]: True},
                        }
                    ],
                }
            ],
            type="marked",
        )
        words(parent, span["text"], lang)
        element(parent, "j:endConditional", target="#" + key)
    words(parent, text, lang)


def quotation_words(parent, text, quotations, lang):
    """Bound excerpts inside a fragment without splitting its source condition."""
    # Exact-unit quotations leave no empty text before or after them.
    exact = any(quotation.get("exact_unit") for quotation in quotations)
    for quotation in quotations:
        quoted = quotation["text"]
        if not quoted or text.count(quoted) != 1:
            raise ValueError("Quotation must identify one remaining source span")
        before, _, text = text.partition(quoted)
        if before or not exact:
            words(parent, before, lang)
        source = quotation["source_reference"]
        if quotation.get("exact_unit"):
            exact_unit_words(parent, quotation, lang)
            continue
        book, chapter, verse = source.rsplit(":", 1)[-1].split("/")
        part = quotation.get("source_reference_part")
        inline_scope = quotation.get("inline_scope", False)
        if type(inline_scope) is not bool:
            raise ValueError("Inline quotation scope must be explicitly boolean")
        if part and inline_scope:
            raise ValueError("Inline quotation scope does not support a subverse part")
        if part:
            if (
                part.get("unit") != "half-verse"
                or part.get("n") not in ("a", "b")
                or part.get("corresp") != source + "/" + part["n"]
            ):
                raise ValueError(
                    "Quotation half-verse must identify its canonical verse part"
                )
            if quotation.get("chapter_corresp") or quotation.get(
                "source_reference_corresp"
            ):
                raise ValueError(
                    "A partial quotation must not map the whole chapter or verse"
                )
        elif not quotation.get("chapter_corresp") or not quotation.get(
            "source_reference_corresp"
        ):
            raise ValueError(
                "Quotation requires chapter and verse correspondences or a canonical half-verse"
            )
        exact = quotation.get("exact_verse_part")
        if exact:
            # The quoted words are the named part, not the whole verse.
            source = source + "/" + exact["n"]
        scope = (
            element(parent, "seg", source=source, type="quotation")
            if inline_scope
            else parent
        )
        element(
            scope,
            "milestone",
            unit="chapter",
            n=chapter,
            **(
                {"corresp": quotation["chapter_corresp"]}
                if quotation.get("chapter_corresp")
                else {}
            ),
        )
        element(
            scope,
            "milestone",
            unit="verse",
            n=verse,
            **(
                {"corresp": quotation["source_reference_corresp"]}
                if quotation.get("source_reference_corresp")
                else {}
            ),
        )
        if part:
            element(scope, "milestone", **part)
        # Opt-in: a named verse-part inside a whole-verse quotation.
        if exact and (part or exact.get("unit") != "verse-part"):
            raise ValueError(
                "An exact verse part must be a verse-part of a whole verse"
            )
        if exact:
            element(scope, "milestone", **exact)
        words(
            scope if inline_scope else element(parent, "seg", source=source),
            quoted,
            lang,
        )
        if exact:
            element(scope, "milestone", unit=exact["unit"])
        if part:
            element(scope, "milestone", unit=part["unit"])
        element(scope, "milestone", unit="verse")
        element(scope, "milestone", unit="chapter")
    if text or not exact:
        words(parent, text, lang)


EXACT_UNIT_KEYS = {"text", "source_reference", "exact_unit"}


def exact_unit_words(parent, quotation, lang):
    """Opt-in (``exact_unit``): words that are exactly one Biblical unit.

    ``source_reference`` names a verse, half-verse (``/a``, ``/b``) or named verse
    part. The chapter milestone gives context only; the unit's own milestone carries
    the correspondence and the words' source is the unit.
    """
    if quotation["exact_unit"] is not True or set(quotation) - EXACT_UNIT_KEYS:
        raise ValueError("An exact-unit quotation takes only its text and source")
    source = quotation["source_reference"]
    path = source.rsplit(":", 1)[-1].split("/")
    if ":bible:" not in source or len(path) not in (3, 4):
        raise ValueError("An exact-unit quotation needs a verse or verse-part source")
    unit = (
        "verse"
        if len(path) == 3
        else "half-verse"
        if path[3] in ("a", "b")
        else "verse-part"
    )
    element(parent, "milestone", unit="chapter", n=path[1])
    element(parent, "milestone", unit=unit, n=path[-1], corresp=source)
    words(element(parent, "seg", source=source), quotation["text"], lang)
    element(parent, "milestone", unit=unit)
    element(parent, "milestone", unit="chapter")


def speaker_note(parent, speaker):
    """A speaker's role label (``{"abbr", "expan", "role"}`` or ``{"label", "role",
    "language"}``) as a description note naming the role."""
    role = speaker["role"]
    if role not in SPEAKER_ROLES:
        raise ValueError(f"Unknown speaker role: {role}")
    description = element(parent, "note", type="description", corresp=ROLE + role)
    description.set(XML + "lang", speaker.get("language", "he"))
    if "label" in speaker:
        words(description, speaker["label"], speaker.get("language", "he"))
    else:
        choice = element(description, "choice")
        element(choice, "abbr", speaker["abbr"])
        element(choice, "expan", speaker["expan"])
    return description


def note_parts(parent, parts, lang):
    """A note's words in parts (readings.json ``notes`` with ``parts``): plain words
    (``{"text"}``, after an optional ``speaker``), or a verse (``{"verse": ...}``) with its own chapter and verse
    milestones (``chapter_corresp``, ``source_reference_corresp``), an optional
    ``speaker`` and its words in a source span (``source``, ``source_type``).
    """
    for part in parts:
        if "ref" in part:
            element(parent, "ref", part["ref"]["text"], target=part["ref"]["target"])
            continue
        if "verse" not in part:
            if part.get("speaker"):
                speaker_note(parent, part["speaker"])
                append_words(parent, " ")
            words(parent, part["text"], lang)
            continue
        verse = part["verse"]
        book, chapter, number = verse["source_reference"].rsplit(":", 1)[-1].split("/")
        element(
            parent,
            "milestone",
            unit="chapter",
            n=chapter,
            corresp=verse["chapter_corresp"],
        )
        element(
            parent,
            "milestone",
            unit="verse",
            n=number,
            corresp=verse["source_reference_corresp"],
        )
        if verse.get("speaker"):
            speaker_note(parent, verse["speaker"])
            append_words(parent, " ")
        words(
            element(
                parent,
                "seg",
                type=verse.get("source_type", "quotation"),
                source=verse["source_reference"],
            ),
            verse["text"],
            lang,
        )
        element(parent, "milestone", unit="verse")
        element(parent, "milestone", unit="chapter")


def rubric_source_pages(rubric):
    """Validate the exact, consecutive source spans of one documentary instruction."""
    if "source_pages" not in rubric:
        return []
    pages = rubric["source_pages"]
    if (
        not isinstance(pages, list)
        or len(pages) < 2
        or any(
            rubric.get(key)
            for key in (
                "language_spans",
                "abbreviations",
                "uncertain_characters",
                "numbers",
            )
        )
    ):
        raise ValueError(
            "Paginated rubric requires at least two literal pages without overlapping interpretations"
        )
    for page in pages:
        if (
            not isinstance(page, dict)
            or set(page) - {"scan", "printed_page", "text"}
            or not {"scan", "text"} <= set(page)
            or not isinstance(page["scan"], str)
            or not re.fullmatch(r"s[1-9][0-9]*", page["scan"])
            or not isinstance(page["text"], str)
            or not page["text"]
            or (
                page.get("printed_page") is not None
                and not isinstance(page["printed_page"], str)
            )
        ):
            raise ValueError("Invalid paginated rubric source fragment")
    if (
        " ".join(page["text"] for page in pages) != rubric["text"]
        or rubric.get("scan") != pages[0]["scan"]
        or rubric.get("printed_page") != pages[0].get("printed_page")
    ):
        raise ValueError(
            "Paginated rubric must exactly preserve its text and opening scan/page label"
        )
    if any(
        int(right["scan"][1:]) != int(left["scan"][1:]) + 1
        for left, right in zip(pages, pages[1:])
    ):
        raise ValueError("Paginated rubric source scans must be consecutive")
    return pages


def rubric_words(parent, rubric, lang, *, page_identifier=None):
    """Keep source abbreviations selectable without losing their printed form.

    A rubric that runs over source pages (documentary-order instructions only) needs
    `page_identifier`, the Internet Archive item its page breaks link to.
    """
    if isinstance(rubric, str):
        words(parent, rubric, lang)
        return
    if rubric.get("resp"):
        parent.set("resp", rubric["resp"])
    if rubric.get("corresp"):
        parent.set("corresp", rubric["corresp"])
    text = rubric["text"]
    if "source_pages" in rubric:
        if not page_identifier:
            raise ValueError(
                "Source-page pagination is supported only for documentary-order instructions"
            )
        for index, page in enumerate(rubric_source_pages(rubric)):
            if index:
                source_page_break(parent, page, page_identifier)
                append_words(parent, " ")
            words(parent, page["text"], lang)
        return
    if rubric.get("numbers"):
        if any(
            rubric.get(k)
            for k in ("language_spans", "abbreviations", "uncertain_characters")
        ):
            raise ValueError(
                "Source numbers cannot overlap other rubric interpretations"
            )
        numbered_words(
            parent,
            text,
            rubric["numbers"],
            word_writer=lambda node, chunk: words(node, chunk, lang),
        )
        return
    if rubric.get("language_spans") and rubric.get("abbreviations"):
        raise ValueError(
            "Overlapping abbreviation and language-span interpretation is not supported"
        )
    for span in rubric.get("language_spans", []):
        before, found, text = text.partition(span["text"])
        if not found:
            raise ValueError("Language span missing from its source text")
        words(parent, before, lang)
        foreign = element(parent, "foreign")
        foreign.set(XML + "lang", span["language"])
        words(foreign, span["text"], span["language"])
    for abbreviation in rubric.get("abbreviations", []):
        before, found, text = text.partition(abbreviation["abbr"])
        if not found:
            raise ValueError("Rubric abbreviation missing from its source text")
        words(parent, before, lang)
        choice = element(parent, "choice")
        element(choice, "abbr", abbreviation["abbr"])
        element(choice, "expan", abbreviation["expan"])
    words(parent, text, lang)
    for uncertain in rubric.get("uncertain_characters", []):
        word, character = uncertain["word"], uncertain["character"]
        if len(character) != 1 or word.count(character) != 1:
            raise ValueError(
                "An uncertain character must occur once in its source word"
            )
        matches = [
            (node, field, value)
            for node in parent.iter()
            for field in ("text", "tail")
            if (node is not parent or field == "text")
            and (value := getattr(node, field))
            and word in value
        ]
        if len(matches) != 1 or matches[0][2].count(word) != 1:
            raise ValueError("Uncertain source word is missing or ambiguous")
        node, field, value = matches[0]
        offset = value.index(word) + word.index(character)
        glyph = etree.Element("{" + TEI + "}c", cert="low")
        glyph.text, glyph.tail = character, value[offset + 1 :]
        setattr(node, field, value[:offset])
        if field == "text":
            node.insert(0, glyph)
        else:
            container = node.getparent()
            container.insert(container.index(node) + 1, glyph)


def unit_urn(unit):
    """Name the actual excerpt rather than its containing chapter."""
    if unit.get("publication_context"):
        return unit["publication_context"]
    target = unit.get("start", unit["urn"])
    if unit.get("end"):
        if target.partition("/")[0] != unit["end"].partition("/")[0]:
            raise ValueError("A documentary unit cannot span different works")
        target += "-/" + unit["end"].partition("/")[2]
    return target


def source_page_break(parent, page, identifier, *, context=False):
    """A 1965 page break at a recipe page (``{"scan": "s<n>", "printed_page"?}``).

    A `context` break restates the page the text is on, where the page does not
    begin (``tei:pb[@type="context"]``): at a module or part that starts in the middle
    of a page, so that a text transcluding it alone carries its page.
    """
    mark = page_break(
        parent,
        identifier,
        int(page["scan"][1:]),
        printed=page.get("printed_page"),
        ed="1965",
        size="",
    )
    if context:
        mark.set("type", "context")
    return mark


def opening_page_context(div, page, identifier):
    """Restate `page` at the start of `div` when no page break comes before its
    first words and the page does not begin inside it (the module opens in the
    middle of the page)."""
    facs = page_image_url(identifier, int(page["scan"][1:]) - 1, size="")
    if any(pb.get("facs") == facs for pb in div.iter(f"{{{TEI}}}pb")):
        # Words before the page begins are on an earlier page, not this one.
        return
    for node in div.iter():
        if not isinstance(node.tag, str):
            continue
        if node.tag == f"{{{TEI}}}pb":
            return
        if node is not div and (node.text or "").strip():
            break
        if (
            node is not div
            and node.getparent() is not None
            and (node.tail or "").strip()
        ):
            break
    mark = source_page_break(div, page, identifier, context=True)
    div.remove(mark)
    div.insert(0, mark)
    mark.tail = div.text
    div.text = None


def unit_instructions(unit, lang):
    return [
        note
        for note in unit.get("instructions", [])
        if lang in note.get("witnesses", [lang])
    ]


def unit_document(unit, lang, volume):
    """Render a unit's `lang` witness in `volume`'s project, scan and header."""
    identifier = volume.identifier
    project = volume.projects[lang]
    root, body = volume.document_factory(
        lang, project, unit["title"][lang], unit_urn(unit)
    )
    if unit.get("authors", {}).get(lang):
        # Opt-in: the work's author, as the source prints the name.
        title_stmt = root.find(f".//{{{TEI}}}titleStmt")
        title_stmt.insert(1, etree.Element(f"{{{TEI}}}author"))
        title_stmt[1].text = unit["authors"][lang]
    if unit.get("omit_publication_urn"):
        idno = root.find(f".//{{{TEI}}}publicationStmt/{{{TEI}}}idno")
        idno.getparent().remove(idno)
    title_language = unit.get("title_languages", {}).get(lang)
    if title_language:
        root.find(f".//{{{TEI}}}titleStmt/{{{TEI}}}title").set(
            XML + "lang", title_language
        )
    if unit.get("publication_context"):
        body = element(body, "div", corresp=unit["publication_context"])
    elif unit.get("bare_wrapper", {}).get(lang):
        # Opt-in: the text's division inside a division of no identity of its own.
        body = element(body, "div")
    biblical_root = ":bible:" in unit["urn"]
    reuse = unit.get("reuse", {}).get(lang)
    map_root = unit.get("map_root", not biblical_root)
    if isinstance(map_root, dict):
        # Opt-in: a language whose text names itself elsewhere (its line group).
        map_root = map_root.get(lang, not biblical_root)
    div = element(
        body,
        "div",
        **({"corresp": unit["urn"]} if not reuse and map_root else {}),
    )
    if unit.get("source"):
        # Opt-in: the text the module is a version of.
        div.set("source", unit["source"])
    opening = unit["languages"][lang][0]["fragments"][0]
    last = unit["languages"][lang][-1]["fragments"][-1]
    page_range = (opening.get("printed_page"), last.get("printed_page"))
    if unit.get("page_range", {}).get(lang):
        # Opt-in: the pages of the text's own printing, where its words are set
        # with other printings' (a choice of their wordings).
        page_range = tuple(unit["page_range"][lang])
    if page_range[0] is not None and page_range[1] is not None:
        element(
            root.find(f".//{{{TEI}}}sourceDesc/{{{TEI}}}bibl"),
            "biblScope",
            unit="pages",
            **{"from": page_range[0], "to": page_range[1]},
        )
    pages = {page_range}
    for printing in unit.get("source_printings", {}).get(lang, []):
        pair = (printing["printed_page"], printing["printed_page"])
        if pair not in pages:
            element(
                root.find(f".//{{{TEI}}}sourceDesc/{{{TEI}}}bibl"),
                "biblScope",
                unit="pages",
                **{"from": pair[0], "to": pair[1]},
            )
            pages.add(pair)
    for note in unit.get("source_notes", {}).get(lang, []):
        description = element(
            root.find(f".//{{{TEI}}}sourceDesc/{{{TEI}}}bibl"),
            "note",
            note["text"],
            type="encoding",
        )
        description.set(XML + "lang", note.get("language", lang))
    if reuse:
        # A documentary occurrence can reuse an identical earlier witness
        # without registering the canonical prayer a second time.
        element(
            element(div, "p"),
            "j:transclude",
            type="inline",
            target=reuse + "@" + project,
        )
        return root
    wording = unit.get("wording_selection", [])
    if wording:
        declaration(div, unit["stem"] + "_wording", wording)
    # A canonical home may guard one language's words (language_conditions):
    # a translation that not every printing of the home carries.
    conditions = unit.get("conditions", []) + unit.get("language_conditions", {}).get(
        lang, []
    )
    marked = unit.get("marked")
    if isinstance(marked, dict):
        # Opt-in: marked in some languages only.
        marked = marked.get(lang, False)
    if marked and not conditions:
        raise ValueError("Marked source unit requires a condition")
    if conditions:
        scope = conditional(
            div,
            unit["stem"] + "_condition",
            [{"operator": "all", "conditions": conditions}],
            **({"type": "marked"} if marked else {}),
        )
    current_page = None
    if unit.get("opening_page", {}).get(lang):
        source_page_break(
            div, opening, identifier, context=not opening.get("page_start", True)
        )
        current_page = opening["scan"]
    if unit.get("head", {}).get(lang):
        if current_page != opening["scan"] and opening.get("page_start", True):
            source_page_break(div, opening, identifier)
        current_page = opening["scan"]
        head = element(div, "head", unit["head"][lang])
        head.set(XML + "lang", lang)
        if unit.get("head_resp"):
            # Opt-in: a heading the encoder supplied, not the source's.
            head.set("resp", unit["head_resp"])
    for instruction in unit_instructions(unit, lang):
        if instruction.get("placement") == "condition" and not conditions:
            raise ValueError("A condition rubric requires a condition")
        parent = scope if instruction.get("placement") == "condition" else div
        note = rubric_note(
            parent, instruction["language"], kind=instruction.get("type", "instruction")
        )
        if parent is not div:
            parent.remove(note)
            parent.insert(len(parent) - 1, note)
        rubric_words(note, instruction, instruction["language"])
    citations = unit.get("citations", {}).get(lang, [])
    if citations:
        notes = element(root, "standOff", type="notes")
        root.remove(notes)
        root.insert(list(root).index(root.find(f"{{{TEI}}}text")), notes)
        passage_scans = {
            fragment["scan"]
            for segment in unit["languages"][lang]
            for fragment in segment["fragments"]
        }
        for citation in citations:
            # A citation set only with another printing's wording is printed on
            # that printing's page.
            if citation["scan"] not in passage_scans and not citation.get("conditions"):
                raise ValueError("Citation scan is outside the passage")
            note = element(
                notes,
                "note",
                type=citation.get("note_type", "citation"),
                target=citation.get("target", unit.get("start", unit["urn"])),
            )
            if citation.get("language"):
                note.set(XML + "lang", citation["language"])
            if citation.get("resp"):
                note.set("resp", citation["resp"])
            if citation.get("n"):
                # Opt-in: the note's printed call sign.
                note.set("n", citation["n"])
            if citation.get("facs"):
                # Opt-in: the scan the citation is printed on.
                note.set(
                    "facs",
                    page_image_url(identifier, int(citation["scan"][1:]) - 1, size=""),
                )
            if citation.get("label"):
                # Opt-in: a heading printed before the citation (``אופן.``).
                note.text = citation["label"] + " "
            if citation.get("conditions"):
                condition = element(note, "j:condition")
                feature_structures(element(condition, "j:all"), citation["conditions"])
            citation_text = citation["text"].strip()
            if citation_text.startswith("(") and citation_text.endswith(")"):
                citation_text = citation_text[1:-1].strip()
            # Opt-in (without_paragraph): the note's words directly in the note.
            paragraph = (
                note if citation.get("without_paragraph") else element(note, "p")
            )
            if citation.get("references"):
                # Opt-in: several references, with the words printed between them.
                for piece in citation["references"]:
                    if piece.get("target"):
                        element(paragraph, "ref", piece["text"], target=piece["target"])
                    else:
                        append_words(paragraph, piece["text"])
            elif citation.get("reference"):
                element(paragraph, "ref", citation_text, target=citation["reference"])
            elif citation.get("text_type"):
                element(paragraph, "seg", citation_text, type=citation["text_type"])
            elif (
                citation.get("uncertain_characters")
                or citation.get("abbreviations")
                or citation.get("language_spans")
            ):
                rubric_words(paragraph, dict(citation, text=citation_text), lang)
            else:
                paragraph.text = citation_text
    paragraph = None
    # The paragraph or line itself, where ``paragraph`` is a source span in it.
    block = None
    current_paragraph = None
    # Opt-in (chapter_division): the module's division is the chapter its verses
    # are in, so they open no chapter milestone of their own.
    current_chapter = unit["urn"] if unit.get("chapter_division") else None
    seen_chapters = set()
    active_reference = None
    active_reference_urn = None
    # Opt-in (segment ``row``): a documentary row around its prayer parts.
    active_row = False
    fresh_block = None
    # Opt-in (segment ``verse_context``): a verse milestone around a verse's part.
    verse_context_open = False
    # A part divided into parts of its own (``container``) is a "prayer" milestone
    # around its parts' "prayer-part" milestones (#451); ``container_unit`` names
    # another unit for it (a "prayer-part" around a series of verses).
    active_container = None
    active_container_unit = None
    line_group = None
    default_poetry = unit.get("poetry", {}).get(lang, False)
    bare_lines = unit.get("lines_in_division", {}).get(lang, False)
    poetry = default_poetry

    def close_references():
        nonlocal active_reference, active_reference_urn, current_chapter
        nonlocal verse_context_open
        if active_reference:
            element(paragraph, "milestone", unit=active_reference)
            active_reference = None
            active_reference_urn = None
        if verse_context_open:
            element(paragraph, "milestone", unit="verse")
            verse_context_open = False
        if current_chapter and not (
            unit.get("chapter_division") and current_chapter == unit["urn"]
        ):
            element(paragraph, "milestone", unit="chapter")
            current_chapter = None

    segment_condition_scopes = []
    # The module's own division. A segment can open a subdivision of it, for a
    # part that another text transcludes by its own identity.
    module_div = div
    for segment_index, segment in enumerate(unit["languages"][lang]):
        if "division" in segment:
            if segment_condition_scopes:
                raise ValueError("A subdivision cannot begin inside a condition scope")
            if paragraph is not None:
                close_references()
            if active_container and paragraph is not None:
                # A container ends with its division.
                element(paragraph, "milestone", unit=active_container_unit)
                active_container = None
            # Its identity, and (optionally) the text it is a version of.
            parent = div if segment["division"].get("within") else module_div
            if segment["division"].get("depth"):
                # Opt-in: a subdivision at this depth below the module (2 is inside
                # a subdivision), inside the open subdivision one level up.
                depth = segment["division"]["depth"]
                ancestors = []
                node = div
                while node is not module_div:
                    if node.tag == f"{{{TEI}}}div":
                        ancestors.append(node)
                    node = node.getparent()
                if depth < 2 or depth - 1 > len(ancestors):
                    raise ValueError("A subdivision's depth must be inside an open one")
                parent = ancestors[-(depth - 1)]
            if "outer" in segment["division"]:
                # Opt-in: the first subdivision of a division with no words of its
                # own before it (later subdivisions name its depth).
                outer = segment["division"]["outer"]
                parent = element(
                    parent,
                    "div",
                    **({"corresp": outer["corresp"]} if outer.get("corresp") else {}),
                )
            div = element(
                # Opt-in (``within``): inside the subdivision before it.
                parent,
                "div",
                **{
                    key: segment["division"][key]
                    for key in ("corresp", "source")
                    if segment["division"].get(key)
                },
            )
            if "inner" in segment["division"]:
                # Opt-in: a division with no words of its own around a text's.
                inner = segment["division"]["inner"]
                div = element(
                    div,
                    "div",
                    **({"corresp": inner["corresp"]} if inner.get("corresp") else {}),
                )
            paragraph = current_paragraph = None
            line_group = None
            if segment["division"].get("head"):
                # Opt-in: the subdivision's printed heading.
                element(div, "head", segment["division"]["head"])
            if segment["division"].get("opening_page"):
                # Its page, for a text that transcludes the subdivision alone.
                first = segment["fragments"][0]
                source_page_break(
                    div,
                    first,
                    identifier,
                    context=first["scan"] == current_page
                    or not first.get("page_start", True),
                )
                current_page = first["scan"]
        if segment.get("canonical") and len(segment["fragments"]) > 1:
            # A checked paginated occurrence keeps its page events through
            # external compilation; inline compilation intentionally extracts words.
            if len(unit["languages"][lang]) != 1:
                raise ValueError(
                    "Paginated canonical transclusion must occupy its own caller"
                )
            close_references()
            first = segment["fragments"][0]
            if first.get("page_start", True):
                source_page_break(div, first, identifier)
            element(
                div,
                "j:transclude",
                type="external",
                target=segment["canonical"] + "@" + project,
            )
            current_page = segment["fragments"][-1]["scan"]
            continue
        if segment.get("transclude"):
            if paragraph is not None:
                close_references()
            # A transclusion's own conditions (all of them) scope it alone.
            gate = None
            if segment.get("conditions"):
                if segment_condition_scopes:
                    raise ValueError(
                        "A conditional transclusion cannot begin inside a condition scope"
                    )
                gate = unit["stem"] + "_segment_" + str(segment_index)
                feature_structures(
                    element(conditional(div, gate), "j:all"), segment["conditions"]
                )
            element(
                div,
                "j:transclude",
                type="external",
                target=segment["transclude"] + "@" + project,
            )
            if gate:
                element(div, "j:endConditional", target="#" + gate)
            paragraph = current_paragraph = None
            line_group = None
            continue
        identity = segment["fragments"][0].get("line", segment.get("paragraph", 1))
        text_language = segment.get("language", lang)
        container = segment.get("source_container", "l" if default_poetry else "p")
        if container not in {"p", "l"}:
            raise ValueError(
                "Source container must be a prose paragraph or poetry line"
            )
        segment_poetry = container == "l"
        if (
            paragraph is not None
            and identity == current_paragraph
            and segment_poetry != poetry
        ):
            raise ValueError("A source paragraph cannot change its container")
        paragraph_type = segment.get("source_paragraph_type")
        if "source_paragraph_type" in segment and (
            container != "p"
            or not isinstance(paragraph_type, str)
            or not re.fullmatch(r"(?:open|closed)-[123]", paragraph_type)
        ):
            raise ValueError("Source paragraph type requires open/closed-1..3 on prose")
        if (
            paragraph is not None
            and identity == current_paragraph
            and paragraph_type
            and paragraph.get("type") != paragraph_type
        ):
            raise ValueError("A source paragraph cannot change its section type")
        if segment_poetry != poetry:
            line_group = None
        poetry = segment_poetry
        if paragraph is None or identity != current_paragraph:
            if poetry and line_group is None:
                # Opt-in (lines_in_division): lines set in the division itself.
                line_group = div if bare_lines else element(div, "lg")
                if segment.get("line_group_corresp"):
                    # Opt-in: the line group is a text of its own (the poem).
                    line_group.set("corresp", segment["line_group_corresp"])
            elif segment.get("line_group_corresp"):
                raise ValueError("A line group's text must open the line group")
            if poetry and segment.get("after_inner_line_group"):
                # Opt-in: the line group's lines after the text of its own in it.
                if line_group is None or line_group.getparent().tag != f"{{{TEI}}}lg":
                    raise ValueError("No inner line group to leave")
                line_group = line_group.getparent()
            if poetry and segment.get("inner_line_group"):
                # Opt-in: the rest of the line group is a text of its own (a poem
                # inside a documentary witness's line group).
                line_group = element(
                    line_group, "lg", corresp=segment["inner_line_group"]
                )
            paragraph = element(line_group if poetry else div, "l" if poetry else "p")
            fresh_block = paragraph
            block = paragraph
            if segment.get("paragraph_source"):
                # Opt-in: the text the paragraph is a version of.
                paragraph.set("source", segment["paragraph_source"])
            if text_language != lang:
                paragraph.set(XML + "lang", text_language)
            if segment.get("block_id"):
                # Opt-in: the block's id, which a flow transclusion names.
                paragraph.set(XML + "id", segment["block_id"])
            if paragraph_type:
                paragraph.set("type", paragraph_type)
            current_paragraph = identity
        if segment.get("canonical"):
            # Its own speaker/condition cannot remain in the preceding literal part.
            close_references()
        segment_conditions = segment.get("conditions", [])
        opening_fragment = segment["fragments"][0]
        if "deferred_page_boundary" in segment:
            # A printed page can begin inside an optional clause. Keep the
            # exact scan on its literal fragments, but anchor its page marker
            # after that clause, where omitting the words cannot omit the page.
            if (
                segment_conditions
                or segment_condition_scopes
                or segment.get("deferred_page_boundary") is not True
                or opening_fragment["scan"] != current_page
                or opening_fragment.get("page_start", True)
            ):
                raise ValueError(
                    "Deferred page boundary requires an unconditional continuation on the current unmarked page"
                )
            previous_fragments = [
                f
                for s in unit["languages"][lang][:segment_index]
                for f in s["fragments"]
            ]
            on_page = [f for f in previous_fragments if f["scan"] == current_page]
            preceding = (
                unit["languages"][lang][segment_index - 1] if segment_index else {}
            )
            preceding_fragments = preceding.get("fragments", [])
            # This deliberately supports only a transition inside the immediately
            # preceding optional segment, never an arbitrary mid-page occurrence.
            transition = next(
                (
                    i
                    for i, f in enumerate(preceding_fragments)
                    if f["scan"] == current_page
                ),
                None,
            )
            valid_transition = (
                preceding.get("conditions")
                and preceding.get("marked")
                and not preceding.get("condition_end_corresp")
                and transition is not None
                and transition > 0
                and preceding_fragments[transition - 1]["scan"] != current_page
                and on_page == preceding_fragments[transition:]
                and all(
                    f["scan"] == current_page for f in preceding_fragments[transition:]
                )
                and preceding_fragments[transition].get("printed_page")
                == opening_fragment.get("printed_page")
            )
            already_deferred = any(
                s.get("deferred_page_boundary")
                and s["fragments"][0]["scan"] == current_page
                for s in unit["languages"][lang][:segment_index]
            )
            if (
                not on_page
                or already_deferred
                or any(f.get("page_start", True) for f in on_page)
            ):
                raise ValueError(
                    "Deferred page boundary cannot duplicate an existing page marker"
                )
            if not valid_transition:
                raise ValueError(
                    "Deferred page boundary requires the first continuation after a marked clause containing the matching page transition"
                )
            page_break(
                paragraph,
                identifier,
                int(current_page[1:]),
                printed=opening_fragment.get("printed_page"),
                ed="1965",
                size="",
            )
        if (
            segment_conditions
            and opening_fragment["scan"] != current_page
            and opening_fragment.get("page_start", True)
        ):
            # A continuation rubric belongs to the new source page too.
            # Emit its boundary before the conditional's own note.
            source_page_break(paragraph, opening_fragment, identifier)
            current_page = opening_fragment["scan"]
        scope_end = segment.get("condition_end_corresp")
        # Or: the scope covers this many following segments of its paragraph (where
        # the last has no correspondence of its own to name).
        following = segment.get("condition_following_segments")
        if (scope_end or following) and not segment_conditions:
            raise ValueError("A condition endpoint requires a condition")
        if scope_end and following:
            raise ValueError("A condition scope has one endpoint")
        if segment_conditions:
            # A repeated source rubric can govern the remaining stanzas, across
            # their independent correspondence boundaries and page breaks.
            scope_end_index = segment_index
            if scope_end:
                matches = [
                    i
                    for i, candidate in enumerate(unit["languages"][lang])
                    if candidate.get("corresp") == scope_end
                    and not candidate.get("transclude")
                ]
                if len(matches) != 1 or matches[0] < segment_index:
                    raise ValueError(
                        "Condition endpoint must identify one current or later segment"
                    )
                scope_end_index = matches[0]
            if following:
                covered = unit["languages"][lang][
                    segment_index + 1 : segment_index + following + 1
                ]
                if len(covered) != following or any(
                    "division" in s
                    or s.get("transclude")
                    or s.get("paragraph", 1) != segment.get("paragraph", 1)
                    for s in covered
                ):
                    raise ValueError(
                        "A condition's following segments must continue its paragraph"
                    )
                scope_end_index = segment_index + following
            if scope_end or following:
                if segment.get("marked") and scope_end_index != segment_index:
                    raise ValueError(
                        "Marked source condition must end in its own segment"
                    )
            if (
                segment_condition_scopes
                and scope_end_index > segment_condition_scopes[-1][0]
            ):
                raise ValueError("Condition scopes cannot cross")
            if paragraph is not block:
                raise ValueError(
                    "A condition cannot begin inside a wrapped source span"
                )
            segment_condition_id = unit["stem"] + "_segment_" + str(segment_index)
            segment_condition_scopes.append((scope_end_index, segment_condition_id))
            condition = conditional(
                paragraph,
                segment_condition_id,
                # Opt-in (marked_words): words the source marks as optional by
                # their own form, not by parentheses.
                **(
                    {"type": "marked"}
                    if segment.get("marked") or segment.get("marked_words")
                    else {}
                ),
            )
            if segment.get("condition_instruction"):
                rubric_language = segment.get("condition_instruction_language", lang)
                note = rubric_note(condition, rubric_language)
                words(note, segment["condition_instruction"], rubric_language)
            # Opt-in: any (or none) of the conditions, rather than all of them.
            operator = segment.get("condition_operator", "all")
            if operator not in ("all", "any", "none"):
                raise ValueError(f"Unknown condition operator: {operator}")
            feature_structures(element(condition, "j:" + operator), segment_conditions)
        fragments = segment["fragments"]
        deferred_pages = []
        if segment.get("marked"):
            if (
                not segment_conditions
                or not fragments[0]["text"].startswith("(")
                or not fragments[-1]["text"].endswith(")")
            ):
                raise ValueError(
                    "Marked source condition requires paired source parentheses"
                )
            fragments = deepcopy(fragments)
            fragments[0]["text"] = fragments[0]["text"][1:]
            fragments[-1]["text"] = fragments[-1]["text"][:-1]
        # A page boundary does not divide a biblical quotation's semantic span.
        # Keep plain prose quotations together; verse/chapter markers remain
        # outside the span and continue to delimit the complete reference.
        continuous_source = (
            segment.get("source_reference")
            and segment.get("source")
            and not poetry
            and len(fragments) > 1
            and not any(f.get("line") or f.get("instructions") for f in fragments)
        )
        if segment.get("continuous_source"):
            # Opt-in: one source span across the segment's fragments (and the page
            # breaks between them), whether or not it is a quotation, also in a
            # poem's line.
            if (
                not segment.get("source")
                or len(fragments) < 2
                or any(f.get("line") or f.get("instructions") for f in fragments)
            ):
                raise ValueError(
                    "A continuous source needs a source and several prose fragments"
                )
            continuous_source = True
        source_span = None
        # Opt-in: a quotation segment's milestones and words inside one
        # seg[@type="quotation"] (the second-day volume's convention).
        quotation_scope = None
        if segment.get("quotation_scope") and (
            not segment.get("source_reference") or not segment.get("source")
        ):
            raise ValueError("A quotation scope needs a source reference and source")
        if segment.get("quotation_scope") and (
            any("line" in fragment for fragment in fragments)
            or (len(fragments) > 1 and not continuous_source)
        ):
            # Page breaks and lines of later fragments would fall outside the scope.
            raise ValueError(
                "A quotation scope supports one fragment or one continuous source"
            )
        for index, fragment in enumerate(fragments):
            if "line" in fragment:
                if not poetry or segment_conditions:
                    raise ValueError("Fragment lines require unconditional poetry")
                if fragment["line"] != current_paragraph:
                    paragraph = element(line_group, "l")
                    if text_language != lang:
                        paragraph.set(XML + "lang", text_language)
                    current_paragraph = fragment["line"]
            # A page marker repeats the current page at a part that another text
            # transcludes alone, so that the part carries its page. It is written
            # after the part's reference milestone, inside the range a transclusion
            # of the part takes.
            if index == 0 and segment.get("end_identity_before"):
                # A whole text (begin_identity) that ends before this segment.
                element(paragraph, "milestone", unit=segment["end_identity_before"])
            marker = index == 0 and segment.get("page_marker", False)
            pending_marker = None
            if fragment.get("printing_pages"):
                # Opt-in: a text printed more than once carries every printing's
                # page breaks before the same words, each naming its printing (the
                # edition, then the place that prints it), in place of its own.
                if marker:
                    raise ValueError("A page marker cannot restate printing pages")
                for page in fragment["printing_pages"]:
                    mark = source_page_break(
                        source_span if source_span is not None else paragraph,
                        page,
                        identifier,
                        context=page.get("context", False),
                    )
                    mark.set("ed", "1965 " + page["printing"])
                    if index == 0 and page.get("after_reference"):
                        # Opt-in: printed after the segment's row and reference
                        # milestones (moved there below).
                        deferred_pages.append(mark)
                current_page = fragment["scan"]
            elif (
                marker
                or fragment["scan"] != current_page
                or fragment.get("repeat_page")
            ):
                # Opt-in (repeat_page): a page break that restates the current
                # page (a song's line, its verse milestone before the break).
                if marker:
                    # Whether or not its page begins here (a context break if not).
                    pending_marker = fragment
                    pending_context = fragment["scan"] == current_page or not (
                        fragment.get("page_start", True)
                    )
                elif fragment.get("page_start", True):
                    mark = source_page_break(
                        source_span if source_span is not None else paragraph,
                        fragment,
                        identifier,
                    )
                    if index and fragments[index - 1].get("join_next"):
                        mark.set("break", "no")
                    if index == 0 and fragment.get("repeat_page"):
                        # After the segment's reference milestones.
                        deferred_pages.append(mark)
                current_page = fragment["scan"]
            if index == 0 and segment.get("edition_label"):
                close_references()
                if not segment.get("edition_label_in_reference"):
                    element(paragraph, "label", segment["edition_label"])
                    append_words(paragraph, " ")
            if index == 0:
                if segment.get("end_reference_before_instructions"):
                    if not segment.get("instructions"):
                        raise ValueError("A rubric boundary requires an instruction")
                    if not re.fullmatch(
                        r"urn:x-opensiddur:text:bible:[^/]+/\d+/\d+",
                        segment.get("corresp", ""),
                    ):
                        raise ValueError(
                            "A rubric boundary requires a verse correspondence"
                        )
                    if active_reference:
                        element(paragraph, "milestone", unit=active_reference)
                        active_reference = active_reference_urn = None
                segment_rubrics = []
                for instruction in segment.get("instructions", []):
                    note = element(
                        paragraph, "note", type=instruction.get("type", "instruction")
                    )
                    note.set(XML + "lang", instruction.get("language", lang))
                    if instruction.get("reference"):
                        # Opt-in: the whole rubric is a reference to the text it
                        # cues ("ועל כלם וכו׳").
                        cue = element(note, "ref", target=instruction["reference"])
                        rubric_words(
                            cue, instruction, instruction.get("language", lang)
                        )
                    else:
                        rubric_words(
                            note, instruction, instruction.get("language", lang)
                        )
                    segment_rubrics.append(note)
                if navigation := segment.get("navigation"):
                    # Opt-in: a printed reference to another place's page ("page
                    # 51"), filled in by the output.
                    note = element(paragraph, "note", type="instruction")
                    language = navigation.get("language", "en")
                    note.set(XML + "lang", language)
                    if navigation.get("text"):
                        words(note, navigation["text"], language)
                    if navigation.get("target"):
                        page_reference(
                            note,
                            navigation["before"],
                            navigation["target"] + "@" + project,
                            navigation.get("after", ""),
                            lambda node, text, language=language: words(
                                node, text, language
                            ),
                        )
                    if navigation.get("end"):
                        words(note, navigation["end"], language)
            for instruction in fragment.get("instructions", []):
                note = element(
                    paragraph, "note", type=instruction.get("type", "description")
                )
                note.set(XML + "lang", instruction.get("language", lang))
                rubric_words(note, instruction, instruction.get("language", lang))
            if segment_index == 0 and index == 0 and unit.get("text_corresp"):
                element(
                    paragraph,
                    "milestone",
                    unit="prayer-part",
                    corresp=unit["text_corresp"],
                )
            if index == 0 and segment.get("begin_identity"):
                # Opt-in: a whole text (a poem, a litany) that begins here, around
                # its rows' own milestones; ``end_identity`` ends it.
                element(
                    paragraph,
                    "milestone",
                    unit=segment["begin_identity"]["unit"],
                    corresp=segment["begin_identity"]["corresp"],
                )
            if index == 0 and segment.get("container") != active_container:
                if active_container:
                    element(paragraph, "milestone", unit=active_container_unit)
                if segment.get("container"):
                    active_container_unit = segment.get("container_unit", "prayer")
                    element(
                        paragraph,
                        "milestone",
                        unit=active_container_unit,
                        corresp=segment["container"],
                    )
                active_container = segment.get("container")
            if index == 0 and segment.get("row"):
                # Opt-in: a printed row of a documentary witness, a level of its
                # own around its prayer parts; the next row ends it.
                if active_row:
                    element(paragraph, "milestone", unit="row")
                element(paragraph, "milestone", unit="row", corresp=segment["row"])
                active_row = True
            reference_marker = None
            if (
                index == 0
                and segment.get("speaker_before_reference")
                and segment.get("speaker")
                and active_reference
            ):
                element(paragraph, "milestone", unit=active_reference)
                active_reference = None
                active_reference_urn = None
            if index == 0 and segment.get("corresp"):
                urn = segment["corresp"]
                biblical = ":bible:" in urn
                if biblical:
                    parts = urn.split(":")[-1].split("/")
                    chapter = urn.rsplit("/", len(parts) - 2)[0]
                    if chapter != current_chapter:
                        close_references()
                        attributes = {"unit": "chapter", "n": parts[1]}
                        # Excerpted chapters supply context, not a substitute
                        # witness for the whole chapter.
                        if chapter not in seen_chapters and (
                            (chapter == unit["urn"] and not unit.get("start"))
                            or chapter in unit.get("complete_chapters", [])
                        ):
                            attributes["corresp"] = chapter
                            seen_chapters.add(chapter)
                        elif segment.get("chapter_context"):
                            # Opt-in: the excerpt's own context (a run of verses
                            # quoted in a prayer).
                            attributes["corresp"] = segment["chapter_context"]
                            if segment.get("chapter_context_source"):
                                # Opt-in: the quoted chapter, on the context chapter.
                                attributes["source"] = segment["chapter_context_source"]
                        element(paragraph, "milestone", **attributes)
                        current_chapter = chapter
                    if segment.get("verse_context") and len(parts) == 4:
                        # Opt-in: the verse's identity in this book, around the
                        # part of it the segment is.
                        element(
                            paragraph,
                            "milestone",
                            unit="verse",
                            n=parts[2],
                            corresp=segment["verse_context"],
                        )
                        verse_context_open = True
                    reference_unit = (
                        "verse"
                        if len(parts) == 3
                        else "half-verse"
                        if parts[-1] in ("a", "b")
                        else "verse-part"
                    )
                    attributes = {"n": parts[-1]}
                else:
                    reference_unit, attributes = (
                        segment.get("reference_unit", "prayer-part"),
                        {},
                    )
                    quoted_source = segment.get("source", "")
                    if reference_unit == "verse" and ":bible:" in quoted_source:
                        parts = quoted_source.rsplit(":", 1)[-1].split("/")
                        chapter = quoted_source.rsplit("/", len(parts) - 2)[0]
                        if chapter != current_chapter:
                            close_references()
                            chapter_attributes = {"unit": "chapter", "n": parts[1]}
                            if segment.get("chapter_corresp"):
                                chapter_attributes["corresp"] = segment[
                                    "chapter_corresp"
                                ]
                            element(paragraph, "milestone", **chapter_attributes)
                            current_chapter = chapter
                        # The occurrence marker is a verse even when its bounded
                        # source names a half-verse or named verse-part.
                        attributes = {"n": parts[2]}
                    elif current_chapter and not segment.get("within_chapter"):
                        # Opt-in (within_chapter): a verse with an identity of its
                        # own (a prayer's quotation) that stays in the open chapter.
                        close_references()
                if active_reference and active_reference != reference_unit:
                    element(paragraph, "milestone", unit=active_reference)
                reference_marker = element(
                    paragraph,
                    "milestone",
                    unit=reference_unit,
                    corresp=urn,
                    **attributes,
                )
                active_reference = reference_unit
                active_reference_urn = urn
                if segment.get("instructions_in_reference"):
                    # Opt-in: the segment's rubrics inside its reference (a
                    # navigation cue that is all the reference holds).
                    for note in segment_rubrics:
                        reference_marker.addnext(note)
                        reference_marker = note
            if index == 0 and deferred_pages:
                # The printings' pages inside the row and part they print, so that
                # a transclusion of either has them.
                for mark in deferred_pages:
                    paragraph.append(mark)
                deferred_pages = []
            if (
                index == 0
                and segment.get("row_outside_block")
                and paragraph is fresh_block
                and not (paragraph.text or "").strip()
            ):
                # Opt-in: the row's milestones (and its part's) before its line,
                # so that the row's range is the whole line.
                for child in list(paragraph):
                    if (child.tail or "").strip():
                        break
                    if etree.QName(child).localname == "milestone" and child.get(
                        "unit"
                    ) in (
                        "row",
                        "prayer-part",
                    ):
                        paragraph.remove(child)
                        child.tail = None
                        paragraph.addprevious(child)
                    elif etree.QName(child).localname != "pb":
                        break
            if index == 0 and segment.get("wrap_source"):
                # Opt-in: the rest of the paragraph's words (this segment's and the
                # ones after it) are a version of one text, inside one source span.
                wrap = segment["wrap_source"]
                block = paragraph
                paragraph = element(
                    paragraph, "seg", type=wrap["type"], source=wrap["source"]
                )
            if pending_marker:
                source_page_break(
                    paragraph, pending_marker, identifier, context=pending_context
                )
            if index == 0 and segment.get("edition_label_in_reference"):
                if not segment.get("edition_label") or not segment.get("corresp"):
                    raise ValueError(
                        "A referenced edition label needs its text and correspondence"
                    )
                element(paragraph, "label", segment["edition_label"])
                append_words(paragraph, " ")
            if index == 0 and segment.get("speaker"):
                speaker = segment["speaker"]
                if "label" in speaker or "role" in speaker:
                    role = speaker["role"]
                    if role.split("/")[0] not in SPEAKER_ROLES:
                        raise ValueError(f"Unknown speaker role: {role}")
                else:
                    expansion = speaker["expan"]
                    try:
                        roles = {label: role for role, label in ROLE_LABELS.items()}
                        roles["חזן וקהל"] = "reader_and_congregation"
                        role = roles[expansion]
                    except KeyError:
                        raise ValueError(
                            f"Unknown speaker expansion: {expansion}"
                        ) from None
                identity = ROLE + role
                description = element(
                    paragraph, "note", type="description", corresp=identity
                )
                if speaker.get("resp"):
                    description.set("resp", speaker["resp"])
                description.set(XML + "lang", speaker.get("language", "he"))
                if "label" in speaker:
                    words(description, speaker["label"], speaker.get("language", "he"))
                else:
                    choice = element(description, "choice")
                    element(choice, "abbr", speaker["abbr"])
                    element(choice, "expan", speaker["expan"])
                append_words(paragraph, " ")
                if (
                    segment.get("speaker_before_reference")
                    and reference_marker is not None
                ):
                    paragraph.remove(description)
                    paragraph.insert(paragraph.index(reference_marker), description)
            if segment.get("canonical"):
                close_references()
                attributes = {"target": segment["canonical"] + "@" + project}
                if segment.get("canonical_end"):
                    attributes["targetEnd"] = segment["canonical_end"]
                element(paragraph, "j:transclude", type="inline", **attributes)
                if not fragment.get("join_next"):
                    append_words(paragraph, " ")
                continue
            if segment.get("repeat"):
                # Repeated recitation reuses the witness; it does not define a
                # second element with the same canonical identity in one file.
                close_references()
                element(
                    paragraph,
                    "j:transclude",
                    type="inline",
                    target=segment["repeat"] + "@" + project,
                )
                append_words(paragraph, " ")
                continue
            source_reference = segment.get("source_reference")
            if source_reference and index == 0:
                if (
                    active_reference == "prayer-part"
                    and active_reference_urn
                    # Opt-in: quotation contexts named before this rule (Yom
                    # Kippur day), kept as they were reviewed.
                    and not unit.get("shallow_quote_contexts")
                ):
                    enclosing_depth = active_reference_urn.rsplit(":", 1)[-1].count("/")
                    for key in ("chapter_corresp", "source_reference_corresp"):
                        context = segment.get(key)
                        if (
                            context
                            and context.rsplit(":", 1)[-1].count("/") <= enclosing_depth
                        ):
                            raise ValueError(
                                "Quote context must be deeper than its enclosing prayer-part: "
                                + context
                            )
                book, chapter, verse = source_reference.rsplit(":", 1)[-1].split("/")
                if segment.get("quotation_scope"):
                    quotation_scope = element(
                        paragraph, "seg", type="quotation", source=segment["source"]
                    )
                quoted_parent = (
                    paragraph if quotation_scope is None else quotation_scope
                )
                chapter_attributes = {"unit": "chapter", "n": chapter}
                if segment.get("chapter_corresp"):
                    chapter_attributes["corresp"] = segment["chapter_corresp"]
                if segment.get("chapter_source"):
                    # Opt-in: the quoted chapter, on a context chapter of its own.
                    chapter_attributes["source"] = segment["chapter_source"]
                element(quoted_parent, "milestone", **chapter_attributes)
                verse_attributes = {"unit": "verse", "n": verse}
                if not segment.get("anonymous_reference"):
                    # Opt-in (anonymous_reference): a quotation whose verse has no
                    # identity of its own in this edition.
                    verse_attributes["corresp"] = segment.get(
                        "source_reference_corresp", source_reference
                    )
                if segment.get("verse_source"):
                    # Opt-in: the quoted verse, on an occurrence verse of its own.
                    verse_attributes["source"] = source_reference
                if not segment.get("part_without_verse"):
                    # Opt-out (part_without_verse): a quoted part of a verse whose
                    # chapter has no verse milestone around it.
                    element(quoted_parent, "milestone", **verse_attributes)
                if part := segment.get("source_reference_part"):
                    if part["unit"] not in ("half-verse", "verse-part") or (
                        part["unit"] == "half-verse" and part["n"] not in ("a", "b")
                    ):
                        raise ValueError("Invalid quotation subverse boundary")
                    parent_verse = segment.get(
                        "source_reference_corresp", source_reference
                    )
                    if part["corresp"] not in (
                        parent_verse + "/" + part["n"],
                        source_reference + "/" + part["n"],
                    ):
                        raise ValueError(
                            "Quotation subverse must belong to its verse context"
                        )
                    element(quoted_parent, "milestone", **part)
            if index == 0 and segment.get("anchor"):
                # Before the words, inside their quotation scope if they have one;
                # opt-in: several anchors (a list), in order.
                called = segment["anchor"]
                for identity in called if isinstance(called, list) else [called]:
                    anchor = element(
                        paragraph if quotation_scope is None else quotation_scope,
                        "anchor",
                    )
                    anchor.set(XML + "id", identity)
                if segment.get("anchor_n"):
                    # Opt-in: the printed call sign of the note on the anchor.
                    anchor.set("n", segment["anchor_n"])
            content = paragraph if quotation_scope is None else quotation_scope
            if segment.get("source") and continuous_source and source_span is not None:
                side_parent = source_span
            else:
                side_parent = content
            if fragment.get("anchor"):
                # Opt-in: a note called inside the segment's words (inside a verse,
                # which a new segment would end), with its printed call sign.
                anchor = element(side_parent, "anchor")
                anchor.set(XML + "id", fragment["anchor"]["id"])
                if fragment["anchor"].get("n"):
                    anchor.set("n", fragment["anchor"]["n"])
            if fragment.get("condition"):
                # Opt-in: words said only under a condition, inside the segment's
                # source span (a quotation a condition cannot begin before).
                gate = fragment["condition"]
                operator = gate.get("operator", "all")
                if operator not in ("all", "any", "none"):
                    raise ValueError(f"Unknown condition operator: {operator}")
                fragment_condition_id = (
                    f"{unit['stem']}_{lang}_fragment_{segment_index}_{index}"
                )
                feature_structures(
                    element(
                        conditional(
                            side_parent,
                            fragment_condition_id,
                            **({"type": "marked"} if gate.get("marked") else {}),
                        ),
                        "j:" + operator,
                    ),
                    gate["conditions"],
                )
            for side in fragment.get("milestones", []):
                # Opt-in: a part of another unit begins here: one that overlaps the
                # segment's reference (a verse part across a half-verse boundary),
                # or a part of the quoted verse.
                element(side_parent, "milestone", **side)
            if segment.get("source"):
                attributes = {"source": segment["source"]}
                if segment.get("source_type"):
                    attributes["type"] = segment["source_type"]
                if continuous_source:
                    if source_span is None:
                        source_span = element(content, "seg", **attributes)
                    content = source_span
                else:
                    content = element(content, "seg", **attributes)
            if fragment.get("quotations") and any(
                fragment.get(key)
                for key in (
                    "alternatives",
                    "qere_ketiv",
                    "expansion",
                    "abbreviations",
                    "uncertain_characters",
                    "enlarged_letters",
                )
            ):
                raise ValueError(
                    "Quotation spans cannot overlap other fragment interpretations"
                )
            if fragment.get("text_type"):
                content = element(content, "seg", type=fragment["text_type"])
                if fragment.get("text_subtype"):
                    content.set("subtype", fragment["text_subtype"])
            if fragment.get("phrase_corresp"):
                # Opt-in: words aligned with another edition's phrase (a metsudah:
                # phrase identity), one span.
                content = element(content, "seg", corresp=fragment["phrase_corresp"])
            if fragment.get("rend"):
                # Opt-in: the words' printed face (italic).
                content = element(content, "hi", rend=fragment["rend"])
            if fragment.get("divine_name"):
                # Opt-in: the words are a Name, as reviewed (where the printings'
                # wordings beside them keep the marker from reading the words).
                content = element(content, "j:divineName")
            if fragment.get("corr") is not None:
                # Opt-in: a misprint and its correction (the printed text is the sic);
                # an empty correction deletes the printed words.
                choice = element(content, "choice")
                words(element(choice, "sic"), fragment["text"], text_language)
                words(element(choice, "corr"), fragment["corr"], text_language)
            elif fragment.get("optional_spans"):
                optional_words(
                    content,
                    fragment["text"],
                    fragment["optional_spans"],
                    text_language,
                    unit["stem"] + "_optional_" + str(segment_index) + "_" + str(index),
                )
            elif fragment.get("alternatives"):
                if any(
                    fragment.get(key)
                    for key in (
                        "qere_ketiv",
                        "expansion",
                        "abbreviations",
                        "uncertain_characters",
                        "enlarged_letters",
                    )
                ):
                    raise ValueError(
                        "Alternatives cannot be combined with other fragment readings"
                    )
                text = fragment["text"]
                for alternative in fragment["alternatives"]:
                    printed, readings = alternative["printed"], alternative["readings"]
                    if not printed or text.count(printed) != 1 or len(readings) < 2:
                        raise ValueError(
                            "Alternatives require one printed span and at least two readings"
                        )
                    before, text = text.split(printed, 1)
                    words(content, before, text_language)
                    choice = element(content, "choice")
                    if alternative.get("xml_id"):
                        choice.set(XML + "id", alternative["xml_id"])
                    for reading_index, reading in enumerate(readings):
                        option = element(choice, "j:option")
                        if isinstance(reading, dict) and reading.get("parts"):
                            # Opt-in: a printing's wording on its own pages (each
                            # part after its page break), perhaps in a span (seg).
                            option.set("corresp", reading["corresp"])
                            target = option
                            for part_index, part in enumerate(reading["parts"]):
                                if reading.get("seg") and part_index == reading.get(
                                    "seg_after"
                                ):
                                    target = element(option, "seg")
                                if part.get("page"):
                                    mark = source_page_break(
                                        target, part["page"], identifier
                                    )
                                    if part["page"].get("printing"):
                                        mark.set(
                                            "ed", "1965 " + part["page"]["printing"]
                                        )
                                if part.get("quotation"):
                                    # Opt-in: a quotation in the printing's
                                    # wording, its chapter and verse inside it.
                                    quoted = part["quotation"]
                                    span = element(
                                        target,
                                        "seg",
                                        source=quoted["source"],
                                        **(
                                            {"type": quoted["type"]}
                                            if quoted.get("type")
                                            else {}
                                        ),
                                    )
                                    element(
                                        span,
                                        "milestone",
                                        unit="chapter",
                                        corresp=quoted["chapter_corresp"],
                                    )
                                    element(
                                        span,
                                        "milestone",
                                        unit="verse",
                                        corresp=quoted["verse_corresp"],
                                    )
                                    for quoted_part in part["parts"]:
                                        if quoted_part.get("divine_name"):
                                            words(
                                                element(span, "j:divineName"),
                                                quoted_part["text"],
                                                text_language,
                                            )
                                        else:
                                            words(
                                                span, quoted_part["text"], text_language
                                            )
                                    element(span, "milestone", unit="verse")
                                    element(span, "milestone", unit="chapter")
                                    continue
                                if part.get("divine_name"):
                                    # Opt-in: a Name in the printing's wording.
                                    words(
                                        element(target, "j:divineName"),
                                        part["text"],
                                        text_language,
                                    )
                                    continue
                                words(target, part["text"], text_language)
                            continue
                        if isinstance(reading, dict):
                            for attribute in ("corresp", "facs"):
                                if reading.get(attribute):
                                    option.set(attribute, reading[attribute])
                            if reading.get("enlarged_letters") and any(
                                reading.get(key)
                                for key in (
                                    "optional_spans",
                                    "quotations",
                                    "abbreviations",
                                    "uncertain_characters",
                                    "language_spans",
                                )
                            ):
                                raise ValueError(
                                    "An option's large letters cannot be combined "
                                    "with other readings of its words"
                                )
                            if reading.get("optional_spans"):
                                if any(
                                    reading.get(key)
                                    for key in (
                                        "quotations",
                                        "language_spans",
                                        "abbreviations",
                                        "uncertain_characters",
                                    )
                                ):
                                    raise ValueError(
                                        "Optional printing words cannot overlap other interpretations"
                                    )
                                optional_words(
                                    option,
                                    reading["text"],
                                    reading["optional_spans"],
                                    text_language,
                                    unit["stem"]
                                    + "_optional_option_"
                                    + str(segment_index)
                                    + "_"
                                    + str(index)
                                    + "_"
                                    + str(reading_index),
                                    strict=True,
                                )
                            elif reading.get("quotations"):
                                if any(
                                    reading.get(key)
                                    for key in (
                                        "abbreviations",
                                        "language_spans",
                                        "uncertain_characters",
                                    )
                                ):
                                    raise ValueError(
                                        "Quotation option cannot overlap other interpretations"
                                    )
                                quotation_words(
                                    option,
                                    reading["text"],
                                    reading["quotations"],
                                    text_language,
                                )
                            elif reading.get("enlarged_letters"):
                                # A printing's own large letters (Deuteronomy 6:4's
                                # ע and ד, printed large in one printing only).
                                enlarged_words(
                                    option,
                                    reading["text"],
                                    reading["enlarged_letters"],
                                    text_language,
                                )
                            else:
                                rubric_words(option, reading, text_language)
                        else:
                            words(option, reading, text_language)
                words(content, text, text_language)
            elif fragment.get("qere_ketiv"):
                if any(
                    fragment.get(key)
                    for key in (
                        "expansion",
                        "abbreviations",
                        "uncertain_characters",
                        "enlarged_letters",
                    )
                ):
                    raise ValueError(
                        "Qere/ketiv cannot be combined with other fragment readings"
                    )
                text = fragment["text"]
                for reading in fragment["qere_ketiv"]:
                    written = reading["written"]
                    word_character = r"[א-ת\u0591-\u05bd\u05bf\u05c1\u05c2\u05c4\u05c5\u05c7\u034f\u200c\u200d]"
                    matches = (
                        list(
                            re.finditer(
                                r"(?<!"
                                + word_character
                                + ")"
                                + re.escape(written)
                                + r"(?!"
                                + word_character
                                + ")",
                                text,
                            )
                        )
                        if written
                        else []
                    )
                    if len(matches) != 1:
                        raise ValueError("Qere/ketiv must identify one printed span")
                    match = matches[0]
                    before, text = text[: match.start()], text[match.end() :]
                    words(content, before, text_language)
                    choice = element(content, "choice")
                    words(element(choice, "j:read"), reading["read"], text_language)
                    words(element(choice, "j:written"), written, text_language)
                words(content, text, text_language)
            elif fragment.get("expansion"):
                choice = element(content, "choice")
                # A letter of an acronym is never marked, even where the source
                # readings flag one as the Name (``divine_name_tail``): the expansion
                # beside it carries the mark (#391).
                words(element(choice, "abbr"), fragment["text"], lang)
                words(element(choice, "expan"), fragment["expansion"], lang)
            elif (
                fragment.get("abbreviations")
                or fragment.get("uncertain_characters")
                or fragment.get("language_spans")
            ):
                # language_spans: words in another language (an Aramaic phrase in a
                # Hebrew text), each a tei:foreign.
                rubric_words(content, fragment, text_language)
            elif fragment.get("enlarged_letters"):
                enlarged_words(
                    content,
                    fragment["text"],
                    fragment["enlarged_letters"],
                    text_language,
                )
            elif fragment.get("quotations"):
                quotation_words(
                    content, fragment["text"], fragment["quotations"], text_language
                )
            else:
                words(content, fragment["text"], text_language)
            if fragment.get("condition"):
                if not fragment.get("end_condition"):
                    raise ValueError("A fragment's condition ends with its words")
                element(
                    side_parent, "j:endConditional", target="#" + fragment_condition_id
                )
            if source_reference and index == len(segment["fragments"]) - 1:
                closing = paragraph if quotation_scope is None else quotation_scope
                for side in segment.get("end_milestones", []):
                    element(closing, "milestone", unit=side)
                if part := segment.get("source_reference_part"):
                    element(closing, "milestone", unit=part["unit"])
                if not segment.get("part_without_verse"):
                    element(closing, "milestone", unit="verse")
                element(closing, "milestone", unit="chapter")
            next_fragment = None
            if unit.get("join_source_fragments"):
                if index + 1 < len(fragments):
                    next_fragment = fragments[index + 1]
                elif segment_index + 1 < len(unit["languages"][lang]):
                    next_fragment = unit["languages"][lang][segment_index + 1][
                        "fragments"
                    ][0]
            owns_separator = (
                next_fragment
                and next_fragment["text"]
                and (
                    next_fragment["text"][0].isspace()
                    or next_fragment["text"][0] in ",.;:!?)]"
                )
            )
            if (
                not owns_separator
                and not fragment.get("join_next")
                and not fragment["text"].rstrip().endswith("־")
            ):
                separator_parent = (
                    source_span
                    if continuous_source and index + 1 < len(fragments)
                    else paragraph
                    if quotation_scope is None
                    else quotation_scope
                )
                append_words(separator_parent, " ")
        anchors = segment.get("end_anchor") or []
        for called in anchors if isinstance(anchors, list) else []:
            if called.get("inside_reference"):
                # Opt-in: called before the segment's reference closes.
                anchor = element(paragraph, "anchor")
                anchor.set(XML + "id", called["id"])
                if called.get("n"):
                    anchor.set("n", called["n"])
        for side in (
            [] if segment.get("source_reference") else segment.get("end_milestones", [])
        ):
            # Opt-in: the end of a part that overlaps the reference (a fragment's
            # "milestones"), before the reference's own end.
            element(paragraph, "milestone", unit=side)
        if segment.get("end_reference"):
            close_references()
        if segment.get("close_reference") and active_reference:
            # Opt-in: end the segment's reference (a row's prayer part, a verse
            # before an aliyah's rubric) and keep its chapter open.
            element(paragraph, "milestone", unit=active_reference)
            active_reference = active_reference_urn = None
        if segment.get("end_identity"):
            close_references()
            element(paragraph, "milestone", unit=segment["end_identity"])
        if segment.get("end_anchor"):
            # Opt-in: an anchor after the segment's words (a note called at the end
            # of a printed passage), with the note's printed call sign if it has one.
            # One, or a list (notes called at the same point).
            anchors = segment["end_anchor"]
            for called in anchors if isinstance(anchors, list) else [anchors]:
                if called.get("inside_reference"):
                    continue
                anchor = element(paragraph, "anchor")
                anchor.set(XML + "id", called["id"])
                if called.get("n"):
                    anchor.set("n", called["n"])
        if segment.get("end_row") and active_row:
            closing = element(paragraph, "milestone", unit="row")
            if segment.get("end_row_outside_block"):
                # Opt-in: after its line, so that the row's range is whole lines.
                paragraph.remove(closing)
                block.addnext(closing)
            active_row = False
        while (
            segment_condition_scopes
            and segment_condition_scopes[-1][0] == segment_index
        ):
            _, condition_id = segment_condition_scopes.pop()
            # A sibling of its j:conditional, outside a source span (wrap_source).
            element(block, "j:endConditional", target="#" + condition_id)
        if segment.get("repeat_cue"):
            close_references()
            cue = segment["repeat_cue"]
            if cue.get("corresp"):
                element(
                    paragraph, "milestone", unit="navigation", corresp=cue["corresp"]
                )
            note = rubric_note(paragraph, lang)
            element(note, "ref", cue["text"], target=cue["target"] + "@" + project)
            if cue.get("corresp"):
                element(paragraph, "milestone", unit="navigation")
    if segment_condition_scopes:
        raise ValueError("Unclosed condition scope")
    if paragraph is not None:
        close_references()
    if unit.get("text_corresp"):
        element(paragraph, "milestone", unit="prayer-part")

    div = module_div
    # A module that opens in the middle of a page restates that page first; a
    # canonical text (a home, pure parts) has no pages of its own.
    if not unit.get("canonical_parts") and not unit.get("canonical_text"):
        opening_page_context(div, opening, identifier)
    if conditions:
        element(div, "j:endConditional", target="#" + unit["stem"] + "_condition")
    if wording:
        element(div, "j:endDeclare", target="#" + unit["stem"] + "_wording")
    if not unit.get("in_place") and (
        unit.get("page_context")
        or unit.get("canonical_whole")
        or any(s.get("canonical") for s in unit["languages"][lang])
    ):
        context = unit.get("page_context") or unit_urn(unit).partition(":siddur:")[2]
        if not context:
            raise ValueError("A repeated printing needs its siddur context")
        for page in div.iter("{" + TEI + "}pb"):
            page.set("ed", "1965 " + context)
    if unit.get("source_encoding", {}).get(lang):
        from .source_encoding import apply_source_encoding

        root = apply_source_encoding(root, unit, lang, identifier=identifier)
    return root


#: What an in-place occurrence may hold: its pages, its declarations and conditions,
#: its rubrics (notes, which belong to the place) and the transclusions of the texts
#: it prints. Words of its own would be unique to the place, and keep a module.
PLACED_TAGS = frozenset(
    f"{{{ns}}}{name}"
    for ns, names in (
        (TEI, ("p", "pb", "fs", "f", "binary", "symbol", "string", "note")),
        (
            "http://jewishliturgy.org/ns/jlptei/2",
            (
                "transclude",
                "declare",
                "endDeclare",
                "conditional",
                "endConditional",
                "all",
                "any",
                "none",
                "one",
            ),
        ),
    )
    for name in names
)

#: A rubric may name the role that says what follows (``instruction:role/...``).
ROLE_PREFIX = "urn:x-opensiddur:instruction:"


def prints_whole_home(unit):
    """Whether an in-place host transcludes its whole home once (`in_place_unit`).

    A host that names its printing does, unless its place's instructions stand
    between its texts (``instructions_in_context``): then it prints each part.
    """
    if not (unit.get("canonical_home") and unit.get("printing")):
        return False
    return not (
        unit["canonical_home"].get("instructions_in_context")
        and any(
            segment.get("instructions")
            for segments in unit["languages"].values()
            for segment in segments
        )
    )


def in_place_unit(unit):
    """A copy of an in-place occurrence to render: a printing of other texts.

    An in-place occurrence (``"in_place": true``) is not published as a module
    and has no URN of its own: a ``siddur:`` URN names only what is unique to
    its place, and a printing of a text is that text. The spine that prints it
    places its content (see `placed_content`). A caller has no ``urn``; a host
    keeps its text's own URN, and its home is published as usual.
    """
    targets = [
        segment["canonical"]
        for segments in unit["languages"].values()
        for segment in segments
        if segment.get("canonical")
    ]
    if not targets:
        raise ValueError(f"{unit['stem']}: an in-place occurrence prints other texts")
    if not unit.get("canonical_home") and "urn" in unit:
        raise ValueError(f"{unit['stem']}: an in-place occurrence has no URN")
    if not unit.get("canonical_home") and unit.get("citations"):
        # It has no file to hold them: a text's citation is its home's.
        raise ValueError(f"{unit['stem']}: an in-place caller cannot cite")
    copy = deepcopy(unit)
    if unit.get("canonical_home") and unit.get("printing"):
        # A host that names its printing prints its home there: the spine
        # transcludes the home once, or each of its parts when the place's
        # instructions stand between them (`prints_whole_home`), and the pages
        # it turns are breaks inside it (`printing_turns`).
        home = unit["canonical_home"]["urn"]
        copy["languages"] = {
            lang: [
                {
                    "canonical": home,
                    "paragraph": segments[0]["paragraph"],
                    "fragments": segments[0]["fragments"][:1],
                }
            ]
            if prints_whole_home(unit)
            else [
                dict(
                    segment, canonical=segment.get("canonical", segment.get("corresp"))
                )
                for segment in segments
            ]
            for lang, segments in copy["languages"].items()
            if segments
        }
    # A text it prints across a page turn is transcluded once: the turn is its
    # printing's break in the text's home (`in_place_breaks`).
    for segments in copy["languages"].values():
        for segment in segments:
            if segment.get("canonical"):
                segment["fragments"] = segment["fragments"][:1]
        # A printing opens with its page, even one already open in the spine: the
        # break goes to the home, named by the printing.
        if copy.get("printing") and segments:
            segments[0]["fragments"][0]["page_start"] = True
    copy.setdefault("urn", targets[0])
    copy["map_root"] = False
    copy.pop("publication_context", None)
    return copy


def placed_content(root, stem):
    """The content of an in-place occurrence's rendered `root`, to place in a spine.

    The occurrence's division (and a lone division inside it) is dropped; what is
    left must be only page breaks, declarations and transclusions, naming no
    structure (``corresp``). Its page breaks become the spine's own: they are not
    a printing inside a shared text.
    """
    body = root.find(f"{{{TEI}}}text/{{{TEI}}}body")
    divisions = body.findall(f"{{{TEI}}}div")
    if len(body) != 1 or len(divisions) != 1:
        raise ValueError(f"{stem}: an in-place occurrence is one division")
    content = divisions[0]
    while len(content) == 1 and content[0].tag == f"{{{TEI}}}div":
        content = content[0]
    note = f"{{{TEI}}}note"
    for node in content.iter():
        if node is content:
            continue
        if any(a.tag == note for a in node.iterancestors()):
            # A rubric's own words and markup.
            continue
        names_structure = "corresp" in node.attrib and not (
            node.tag == note and node.get("corresp").startswith(ROLE_PREFIX)
        )
        if (
            node.tag not in PLACED_TAGS
            or names_structure
            or (node.text or "").strip()
            and node.tag != note
            or (node.tail or "").strip()
        ):
            raise ValueError(
                f"{stem}: an in-place occurrence holds only page breaks, "
                "declarations and transclusions, not "
                + (
                    etree.QName(node).localname
                    if isinstance(node.tag, str)
                    else "a comment"
                )
                + (" naming a structure" if names_structure else "")
            )
    for page in content.iter(f"{{{TEI}}}pb"):
        page.set("ed", "1965")
    # A paragraph holding only the text it prints is that text's own: transclude
    # it whole (external), keeping its structure, large letters and notes. The
    # rubrics beside it (a speaker's role) are the place's, and stand before it.
    transclude = "{http://jewishliturgy.org/ns/jlptei/2}transclude"
    for paragraph in list(content.findall(f"{{{TEI}}}p")):
        children = list(paragraph)
        texts = [c for c in children if c.tag == transclude]
        if (
            len(texts) == 1
            and all(c.tag in (transclude, note, f"{{{TEI}}}pb") for c in children)
            and not (paragraph.text or "").strip()
            and not any((c.tail or "").strip() for c in children)
        ):
            texts[0].set("type", "external")
            index = content.index(paragraph)
            content.remove(paragraph)
            for offset, child in enumerate(children):
                content.insert(index + offset, child)
            children[-1].tail = paragraph.tail
    placed = list(content)
    for node in placed:
        content.remove(node)
    return placed


J_NS = "http://jewishliturgy.org/ns/jlptei/2"


def printing_pages(nodes, stem):
    """Split an in-place printing's placed content into (its pages, the rest).

    A printing that names its section (``"printing"``) keeps its pages in its home, as
    breaks of that printing (`place_printing_breaks`), not in the spine. Its pages are
    ``(break, target)``: the page it opens on, then each page it turns to, with the text
    whose transclusion follows that break. Placed content holds no words, so a page turns
    only between the texts it transcludes, and the break is set where that text begins.
    """
    order = [n for node in nodes for n in node.iter()]
    pages, pending = [], []
    for node in order:
        if node.tag == f"{{{TEI}}}pb":
            pending.append(node)
        elif node.tag == f"{{{J_NS}}}transclude":
            target = node.get("target").split("@")[0]
            pages.extend((page, target) for page in pending)
            pending = []
            if not pages:
                raise ValueError(f"{stem}: a printing's page break opens its content")
    if pending or not pages:
        raise ValueError(
            f"{stem}: every page of a printing opens a text it transcludes"
        )
    for page, _ in pages:
        parent = page.getparent()
        if parent is not None:
            if page.tail and page.tail.strip():
                raise ValueError(f"{stem}: a printing's page break carries words")
            parent.remove(page)
    breaks = {page for page, _ in pages}
    rest = [node for node in nodes if node not in breaks]
    return pages, rest


def printing_turns(pages, context, lang, identifier):
    """A printing's `pages` (`printing_pages`), with the pages it turns inside the texts
    it prints, in book order.

    `context` is the in-place occurrence before `in_place_unit` keeps only the opening
    of each text it transcludes. A page turned inside a text is
    ``(break, the text's identity, the text printed before it on the previous page, the
    words it opens with)``: `place_printing_breaks` sets it at that word in the home. A
    host that names its printing transcludes its whole home, so every page it turns
    after its opening one is inside it.
    """
    from .realizations import join_source_fragments

    whole = prints_whole_home(context)
    queue, result, previous = list(pages), [], None
    if whole:
        # Its opening page is set where its first text begins, as another printing's
        # of that text is, so that printings of different wording share one choice.
        home = context["canonical_home"]["urn"]
        first = context["languages"][lang][0]["canonical"]
        while queue and queue[0][1] == home:
            result.append((queue.pop(0)[0], first))
    holder = etree.Element("holder")
    for segment in context["languages"].get(lang, []):
        target = segment.get("canonical")
        placed = not whole and target is not None
        if placed:
            while queue and queue[0][1] == target:
                result.append(queue.pop(0))
        fragments = segment["fragments"]
        for index, fragment in enumerate(fragments):
            turn = previous is not None and previous["scan"] != fragment["scan"]
            previous = fragment
            if not turn or placed and index == 0:
                continue
            if target is None:
                raise ValueError(
                    f"{context['stem']}: a printing turns a page in words it does not transclude"
                )
            page = page_break(
                holder,
                identifier,
                int(fragment["scan"][1:]),
                printed=fragment.get("printed_page"),
                ed="1965",
                size="",
            )
            holder.remove(page)
            result.append(
                (
                    page,
                    target,
                    join_source_fragments(fragments[:index]),
                    fragment["text"],
                )
            )
    if queue:
        raise ValueError(f"{context['stem']}: a printing's pages are out of book order")
    return result


def _find_normalized(value, needle, start=0):
    """Where `needle` (NFC) begins in `value`, whose marks may be in another order."""
    for position in range(start, len(value)):
        if value[position] == needle[0] and unicodedata.normalize(
            "NFC", value[position : position + 2 * len(needle)]
        ).startswith(needle):
            return position
    return -1


def _place_inside(
    root, anchor, prefix, words, marker, stem, wording=frozenset(), shared=frozenset()
):
    """Set `marker` in `root` where `words` begin, after `prefix` from `anchor` on.

    Of a choice in which the printing declares one option (`wording`), only that
    option's words are its own; a page it turns there is a bare break in that option,
    unless another printing sets those words too (`shared`).
    """
    squeeze = lambda text: "".join(unicodedata.normalize("NFC", text).split())
    needle = unicodedata.normalize("NFC", words.split()[0])
    want = squeeze(prefix)
    option = f"{{{J_NS}}}option"
    note = f"{{{TEI}}}note"
    started, seen, skipping = False, "", None
    for event, node in etree.iterwalk(root, events=("start", "end")):
        if not isinstance(node.tag, str):
            continue
        if node is anchor and event == "start":
            started = True
            slot = "text" if anchor.tag == f"{{{TEI}}}div" else None
            if slot is None:
                continue
        elif not started:
            continue
        elif skipping is not None:
            if node is skipping and event == "end":
                skipping, slot = None, "tail"
            else:
                continue
        elif node.tag == note and event == "start":
            skipping = node
            continue
        elif (
            node.tag == option
            and event == "start"
            and node.get("corresp") not in wording
            and any(o.get("corresp") in wording for o in node.getparent())
        ):
            # Another printing's words.
            skipping = node
            continue
        else:
            slot = "text" if event == "start" else "tail"
        value = getattr(node, slot) or ""
        inside = node if slot == "text" else node.getparent()
        position = _find_normalized(value, needle)
        while position >= 0:
            if squeeze(seen + value[:position]) == want:
                chosen = [inside, *inside.iterancestors()] if inside is not None else []
                if any(
                    a.tag == option and a.get("corresp") not in wording for a in chosen
                ):
                    raise ValueError(
                        f"{stem}: a printing turns its page inside optional words"
                    )
                if (
                    any(
                        a.tag == option and a.get("corresp") not in shared
                        for a in chosen
                    )
                    and marker.tag != f"{{{TEI}}}pb"
                ):
                    # Inside its own words: the option already says whose page it is.
                    marker = marker.find(f".//{{{TEI}}}pb")
                if (
                    slot == "text"
                    and not position
                    and node is not anchor
                    and node.tag != option
                ):
                    # The word opens an element (a divine name): the page turns
                    # before it. One opening its own option turns inside it.
                    node.addprevious(marker)
                    return
                setattr(node, slot, value[:position])
                marker.tail = value[position:]
                if slot == "text":
                    node.insert(0, marker)
                else:
                    node.addnext(marker)
                return
            position = _find_normalized(value, needle, position + 1)
        seen += value
        if len(squeeze(seen)) > len(want):
            raise ValueError(f"{stem}: a printing's page turn is not at its word")
    raise ValueError(f"{stem}: a printing's page turn is not in its home")


def printed_wording(nodes):
    """The wording features a printing's placed content declares true."""
    return {
        f.get("name")
        for declare in (n for node in nodes for n in node.iter(f"{{{J_NS}}}declare"))
        for f in declare.iter(f"{{{TEI}}}f")
        if f.find(f"{{{TEI}}}binary") is not None
        and f.find(f"{{{TEI}}}binary").get("value") == "true"
    }


def printing_id(stem, index):
    """The `xml:id` of a printing's break: its opening page, then each page it turns to."""
    return "printing_" + stem + (f"_{index + 1}" if index else "")


def _related(path, other):
    """Whether one `/`-separated path is the other or inside it."""
    return path == other or path.startswith(other + "/") or other.startswith(path + "/")


def _complete_choice(choice, root, chosen=(), declared=()):
    """Give a choice of printing breaks an empty option for each wording it has no break in.

    A choice needs at least two options. The other wordings are those of the home's choices
    that hold one of its options; a book setting one of them links none of these pages.
    Whether the choice has two: with no other wording to choose, its breaks are plain.
    """
    option_tag = f"{{{J_NS}}}option"
    present = [o.get("corresp") for o in choice if o.tag == option_tag]
    others = []
    for home_choice in root.iter(f"{{{TEI}}}choice"):
        names = [o.get("corresp") for o in home_choice if o.tag == option_tag]
        if set(present) & set(names):
            others.extend(n for n in names if n not in present and n not in others)
    # A wording no option of the home names (a translation's printings, told apart by
    # the text they translate): the other printings' wordings of the same text.
    parents = {name.rpartition("/")[0] for name in present}
    others.extend(
        name
        for name in sorted(chosen)
        if name.rpartition("/")[0] in parents
        and name not in present
        and name not in others
    )
    # And, for those of a text the home only translates, every other printing's.
    named = {o.get("corresp") for o in root.iter(option_tag)}
    foreign = {name.rpartition("/")[0] for name in present if name not in named}
    others.extend(
        name
        for name in sorted(declared)
        if name.rpartition("/")[0] in foreign
        and name not in present
        and name not in others
    )
    for name in others:
        etree.SubElement(choice, option_tag, corresp=name)
    return len(choice) > 1


class _Conjunction(tuple):
    """Wordings that together name one printing: its break is in an option of each."""


def _distinguishing(stem, keys, printings):
    """The fewest of a printing's wordings that no other printing declares all of.

    Printings that share each of their wordings with another (the Shacharit repetition's
    Modim opens as Musaf's and goes on as the Musaf repetition's) are told apart by
    two or more together. None when one or all of them cannot.
    """
    others = [set(w) for st, _, _, w in printings if st != stem and w is not None]

    def sharing(chosen):
        return [w for w in others if set(chosen) <= w]

    ranked = sorted(keys, key=lambda k: (len(sharing([k])), keys.index(k)))
    chosen = []
    for key in ranked:
        chosen.append(key)
        if not sharing(chosen):
            return _Conjunction(chosen) if len(chosen) > 1 else None
    return None


def _nested(page, key):
    """A break in an option of each wording of a conjunction, innermost last."""
    marker = page
    for name in reversed(key[1:]):
        choice = etree.Element(f"{{{TEI}}}choice", nsmap={"j": J_NS})
        etree.SubElement(choice, f"{{{J_NS}}}option", corresp=name).append(marker)
        marker = choice
    return marker


def _complete_nested(choice, root, chosen, declared):
    """Complete the choices nested in `choice` (`_nested`); one with no other wording to
    choose leaves its break plain."""
    for inner in [c for c in choice.iter(f"{{{TEI}}}choice") if c is not choice]:
        if not _complete_choice(inner, root, chosen, declared):
            inner.addprevious(inner[0][0])
            inner.getparent().remove(inner)


def place_printing_breaks(homes, printings):
    """Put each printing's opening page in the home of the text it prints.

    `homes` are the generated homes of one language; `printings` are, in book order,
    ``(stem, pages, section, wording)``: a printing's pages (`printing_pages`), the
    ``siddur:`` path of the section that prints it, and the wording it declares. Each
    break is named by its printing (``ed="<edition> <section>"``), so that a book links
    the page of the printing where it uses the text (see
    ``opensiddur/exporter/scan_links.py``), and set just inside the text that begins on
    it, so that a transclusion of that text or of its first part includes it.

    Where the home's printings differ in wording (``j:option``), the breaks are a
    ``tei:choice`` with each printing's break in an option of its own wording: a book keeps
    only the breaks of the words it sets.
    """
    anchors = {}
    chosen = set()
    # Every wording a printing declares: a choice of breaks named by wordings no
    # option of the home names has an empty option for each of the others.
    declared = set().union(*(w for _, _, _, w in printings if w is not None))
    turns = [
        (stem, entry[0], section, entry[1], wording, index, entry[2:])
        for stem, pages, section, wording in printings
        for index, entry in enumerate(pages)
    ]
    # The printings of each home, by the home its opening page is set in.
    printed_in = {}
    for stem, _, _, target, _, index, _ in turns:
        for root in homes:
            if index == 0 and any(
                node.get("corresp") == target
                for node in root.iter(f"{{{TEI}}}milestone", f"{{{TEI}}}div")
            ):
                printed_in.setdefault(id(root), set()).add(stem)
    for stem, page, section, target, wording, index, inside in turns:
        hosts = [
            (root, node)
            for root in homes
            for node in root.iter(f"{{{TEI}}}milestone", f"{{{TEI}}}div")
            if node.get("corresp") == target
        ]
        if len(hosts) != 1:
            raise ValueError(
                f"{stem}: its printing's text {target} is in {len(hosts)} homes, not 1"
            )
        root, anchor = hosts[0]
        options = {o.get("corresp") for o in root.iter(f"{{{J_NS}}}option")}
        keys = sorted(wording & options)
        text = target.partition(":text:")[2]

        def own_text(key, text=text):
            return _related(key.partition(":condition:")[2].rpartition("/")[0], text)

        if not any(own_text(key) for key in keys) and len(printed_in[id(root)]) > 1:
            # A translation printed more than once in the same words: its printings
            # are told apart by the wording of the text they translate, which each
            # place that sets the translation declares (#451).
            keys = sorted(k for k in wording or () if own_text(k)) or keys
        all_keys = keys
        if len(keys) > 1:
            # A home may hold the readings of several texts (Attah gibbor's and
            # Mekhalkel's): the printing's wording is that of the text it opens.
            keys = [key for key in keys if own_text(key)] or keys
        others = set().union(
            *(w for st, _, _, w in printings if st != stem and w is not None)
        )
        # The wordings the printing declares of the texts in this home.
        texts = {
            node.get("corresp").partition(":text:")[2]
            for node in root.iter(f"{{{TEI}}}milestone", f"{{{TEI}}}div")
            if node.get("corresp")
        }
        homely = sorted(
            k
            for k in wording or ()
            if any(
                _related(k.partition(":condition:")[2].rpartition("/")[0], t)
                for t in texts
            )
        )
        if keys and all(k in others for k in keys):
            # Another printing opens in the same words: the printing's wording of a
            # later text in the home that no other printing declares names it, or
            # (a translation in the same words) of a text the home translates; else
            # several of its wordings together (`_distinguishing`).
            keys = (
                [k for k in all_keys if k not in others]
                or [k for k in homely if k not in others]
                or _distinguishing(
                    stem, keys + [k for k in homely if k not in keys], printings
                )
                or keys
            )
        # A printing of several texts' wordings is named by all of them; that is an
        # error only where printings opening at one place must be told apart.
        if len(keys) > 1 and not isinstance(keys, _Conjunction):
            # Several of its words' options: the one no other printing declares
            # names it.
            keys = [k for k in keys if k not in others] or keys
        if len(keys) > 1 and not isinstance(keys, _Conjunction):
            # Else the fewest of them that together no other printing declares: its
            # break is set only where all of them are (nested options).
            keys = _distinguishing(stem, keys, printings) or keys
        conjunction = isinstance(keys, _Conjunction)
        if not conjunction and len(keys) > 1 and set(keys) <= options:
            # Else the option of the choice telling most printings apart.
            width = {
                k: max(
                    len(o.getparent())
                    for o in root.iter(f"{{{J_NS}}}option")
                    if o.get("corresp") == k
                )
                for k in keys
            }
            widest = max(width.values())
            keys = [k for k in keys if width[k] == widest]
        if not conjunction and len(keys) > 1:
            # Else the first of them in the home: the choice nearest its opening, or
            # for wordings no option names, the first text they are of.
            order = [o.get("corresp") for o in root.iter(f"{{{J_NS}}}option")]
            order += [
                node.get("corresp")
                for node in root.iter(f"{{{TEI}}}milestone", f"{{{TEI}}}div")
                if node.get("corresp")
            ]

            def place(key, order=order):
                name = key.partition(":condition:")[2].rpartition("/")[0]
                for candidate in (key, name, name.rpartition("/")[0]):
                    for urn in (candidate, "urn:x-opensiddur:text:" + candidate):
                        if urn in order:
                            return order.index(urn)
                return len(order)

            keys = [min(keys, key=lambda k: (place(k), k))]
        if isinstance(keys, _Conjunction):
            key = keys
        else:
            key = keys[0] if len(keys) == 1 else tuple(keys) if keys else None
        if isinstance(key, str):
            chosen.add(key)
        elif isinstance(key, _Conjunction):
            chosen.update(key)
        page = deepcopy(page)
        page.tail = None
        edition = (page.get("ed") or "").split()[0]
        if not edition or not re.fullmatch(r"[a-z0-9_]+(?:/[a-z0-9_]+)+", section):
            raise ValueError(f"{stem}: a printing is named by its siddur: section")
        page.set("ed", f"{edition} {section}")
        page.set(f"{XML}id", printing_id(stem, index))
        if inside and inside[0].strip():
            # A page it turns inside the text, at the word that opens it; in the
            # option of its wording, so that a book setting other words links none.
            marker = page
            if isinstance(key, str | _Conjunction):
                first = key if isinstance(key, str) else key[0]
                marker = etree.Element(f"{{{TEI}}}choice", nsmap={"j": J_NS})
                etree.SubElement(marker, f"{{{J_NS}}}option", corresp=first).append(
                    page if isinstance(key, str) else _nested(page, key)
                )
                _complete_nested(marker, root, chosen, declared)
                if not _complete_choice(marker, root, chosen, declared):
                    marker = marker[0][0]
            _place_inside(
                root, anchor, *inside, marker, stem, wording or frozenset(), others
            )
            continue
        # Holding the anchor keeps its proxy, and so its id, alive.
        anchors.setdefault(id(anchor), (anchor, []))[1].append((page, key, stem))
    for anchor, pages in anchors.values():
        root = anchor.getroottree().getroot()
        pages = [
            (_nested(page, key), key[0], stem)
            if isinstance(key, _Conjunction)
            else (page, key, stem)
            for page, key, stem in pages
        ]
        keys = list(dict.fromkeys(key for _, key, _ in pages))
        # Each printing's page in an option of its own words: a book that sets other
        # words (another printing's, or the home's own) links none of its pages (#451).
        if None not in keys:
            for _, key, stem in pages:
                if isinstance(key, tuple):
                    raise ValueError(
                        f"{stem}: its printing is more than one wording: {list(key)}"
                    )
            # The printings differ in wording: each page in an option of its own words,
            # one choice for each text's wordings, so that a book sets at most one
            # option of each.
            markers = []
            families = {}
            for key in keys:
                families.setdefault(key.rpartition("/")[0], []).append(key)
            for family in families.values():
                choice = etree.Element(f"{{{TEI}}}choice", nsmap={"j": J_NS})
                for key in family:
                    option = etree.SubElement(choice, f"{{{J_NS}}}option", corresp=key)
                    option.extend(page for page, k, _ in pages if k == key)
                _complete_nested(choice, root, chosen, declared)
                if _complete_choice(choice, root, chosen, declared):
                    markers.append(choice)
                else:
                    markers.extend(page for page, k, _ in pages if k in family)
        else:
            markers = [page for page, _, _ in pages]
        # After the text's opening, before its words.
        if anchor.tag == f"{{{TEI}}}div":
            markers[-1].tail, anchor.text = anchor.text, None
            for marker in reversed(markers):
                anchor.insert(0, marker)
        else:
            markers[-1].tail, anchor.tail = anchor.tail, None
            for marker in reversed(markers):
                anchor.addnext(marker)


def unit_text(unit, lang):
    return " ".join(
        fragment["text"]
        for segment in unit["languages"][lang]
        for fragment in segment["fragments"]
    )


def reference(unit):
    return {
        "target": unit.get("start", unit["urn"]),
        **({"targetEnd": unit["end"]} if unit.get("end") else {}),
    }


def transclude_unit(parent, unit, readings, *, project=None, documentary=False):
    settings = [] if unit.get("canonical_home") else selection(readings, unit["stem"])
    if settings:
        index = len(parent.getroottree().xpath('//*[local-name()="declare"]'))
        identifier = unit["stem"] + "_printed_wording_" + str(index)
        declaration(parent, identifier, settings)
    context_urn = unit.get("canonical_home", {}).get("context_urn", unit_urn(unit))
    attributes = {"target": context_urn} if documentary else reference(unit)
    if project:
        attributes["target"] += "@" + project
    element(parent, "j:transclude", type="external", **attributes)
    if settings:
        element(parent, "j:endDeclare", target="#" + identifier)
