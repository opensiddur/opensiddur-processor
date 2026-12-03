"""Build the documentary preparation rites from verified scan readings."""

import re
from copy import deepcopy

from opensiddur.importer.scan.authoring import (
    TEI,
    XML,
    append_words,
    element,
    mixed_words,
)
from opensiddur.importer.util.internet_archive import page_image_url

from . import IDENTIFIER, PROJECTS

BATCH = "batches/preparation_s5_s9"
PREFIX = "urn:x-opensiddur:text:"
KAPPAROT = PREFIX + "siddur:yom_kippur/kapparot"
RITE = PREFIX + "prayer:kapparot"
VERSE_SERIES = RITE + "/verses"
FOWL = PREFIX + "prayer:kapparot/fowl"
VOWS = PREFIX + "prayer:hattarat_nedarim"
SOURCE_BIBL = "/" + PROJECTS["he"] + "/index#eve_source_bibl"
HEAD = XML + "lang"
ID = XML + "id"
MARKER = ",*)"


def edition(urn):
    return urn + "@" + PROJECTS["he"]


def flatten(block):
    """Reflow a printed line only after safeguarding a source maqaf."""
    result = ""
    for line in block["lines"]:
        if result and not result.endswith("־"):
            result += " "
        result += line
    return result


def source_page(parent, page):
    attrs = {"facs": page_image_url(IDENTIFIER, page["scan_page"] - 1)}
    if page["printed_page"] is not None:
        attrs["n"] = page["printed_page"]
    mark = element(parent, "pb", **attrs)
    mark.set(ID, f"eve_s{page['scan_page']}")


def rubric(parent, words, correction=None, *, note_type="instruction"):
    note = element(parent, "note", type=note_type)
    note.set(HEAD, "en")
    if correction is None:
        mixed_words(note, words)
    else:
        printed, corrected = correction
        before, after = words.split(printed, maxsplit=1)
        mixed_words(note, before)
        choice = element(note, "choice")
        element(choice, "sic", printed)
        element(choice, "corr", corrected)
        mixed_words(note, after)
    return note


def scope(parent, unit, urn=None):
    attributes = {} if urn is None else {"corresp": urn}
    element(parent, "milestone", unit=unit, **attributes)


def text_with_divine_names(parent, words):
    # Matches only complete printed Divine Name forms, with the attached
    # vocalized preposition left outside the semantic Divine Name element.
    pattern = r"(?<![\u05b0-\u05bd\u05bf\u05c1-\u05c2\u05c7\u05d0-\u05ea])(?:(לַ)?(יְיָ|ייָ)(?![\u05b0-\u05bd\u05bf\u05c1-\u05c2\u05c7\u05d0-\u05ea]))"
    start = 0
    for match in re.finditer(pattern, words):
        append_words(parent, words[start : match.start()] + (match[1] or ""))
        element(parent, "j:divineName", match[2])
        start = match.end()
    append_words(parent, words[start:])


def verses(parent, words, composite):
    intro = composite["intro"]
    if not words.startswith(intro + " "):
        raise ValueError("Kapparot introduction no longer matches its source boundary")
    numbered = re.findall(r"[^:]+:", words[len(intro) :])
    if (
        len(numbered) != len(composite["verse_ids"])
        or "".join(numbered).strip() != words[len(intro) :].strip()
    ):
        raise ValueError("Unmatched Kapparot verse boundaries")
    paragraph = element(parent, "p")
    paragraph.set(ID, "kapparot_verses")
    scope(paragraph, "prayer-part", VERSE_SERIES)
    scope(paragraph, "verse", VERSE_SERIES + "/intro")
    append_words(paragraph, intro)
    scope(paragraph, "verse")
    previous_chapter = None
    for ref, quote in zip(composite["verse_ids"], numbered, strict=True):
        chapter = ref.rpartition("/")[0]
        if chapter != previous_chapter:
            if previous_chapter:
                scope(paragraph, "chapter")
            scope(paragraph, "chapter", VERSE_SERIES + "/" + chapter)
            previous_chapter = chapter
        append_words(paragraph, " ")
        scope(paragraph, "verse", VERSE_SERIES + "/" + ref)
        seg = element(paragraph, "seg", source=PREFIX + "bible:" + ref)
        text_with_divine_names(seg, quote.strip())
        scope(paragraph, "verse")
    scope(paragraph, "chapter")
    scope(paragraph, "prayer-part")


def module_header(root, urn, title, first_page, last_page):
    module = deepcopy(root)
    ns = {"t": TEI}
    title_node = module.find("t:teiHeader//t:titleStmt/t:title", ns)
    title_node.text = title
    title_node.set(HEAD, "he")
    module.find("t:teiHeader//t:editionStmt/t:edition", ns).text = (
        f"Documentary transcription from scans {first_page}–{last_page}. "
        "Acceptance and review evidence are recorded in sources/marmorstein_yom_kippur_eve/batches/."
    )
    module.find("t:teiHeader//t:publicationStmt/t:idno", ns).text = edition(urn)
    description = module.find("t:teiHeader//t:sourceDesc", ns)
    description.clear()
    bibliography = element(description, "bibl")
    element(bibliography, "ptr", target=SOURCE_BIBL)
    element(
        bibliography,
        "biblScope",
        unit="scan",
        **{"from": str(first_page), "to": str(last_page)},
    )
    module.remove(module.find("t:text", ns))
    division = element(element(element(module, "text"), "body"), "div", corresp=urn)
    return module, division


def formula_condition(parent, identity):
    gate = element(parent, "j:conditional")
    gate.set(ID, identity)
    return gate


def set_formula_condition(gate, role, *, exclude=False):
    fs = element(gate, "fs", type="opensiddur:practice")
    field = element(fs, "f")
    field.set("name", "kapparot-formula")
    element(element(field, "vNot") if exclude else field, "symbol", value=role)


def kapparot(root, pages, data):
    first, second = pages
    title, intro, scriptural, self_rubric, self_formula, footnote = first["blocks"]
    document, service = module_header(root, KAPPAROT, flatten(title), 5, 6)
    source_page(service, first)
    element(service, "head", flatten(title))
    rite = element(service, "div", corresp=RITE)
    rubric(rite, flatten(intro))
    verses(rite, flatten(scriptural), data["composite"])

    fowl = element(rite, "div", corresp=FOWL)
    note = element(
        element(document, "standOff", type="notes"),
        "note",
        type="commentary",
        target="#kapparot_self_note",
    )
    note.set(HEAD, "en")
    text = flatten(footnote)
    if not text.startswith("* "):
        raise ValueError("Kapparot footnote callout absent")
    mixed_words(note, text.removeprefix("* "))
    entries = [(self_rubric, self_formula)]
    remaining = second["blocks"][1:]
    entries.extend(zip(remaining[::2], remaining[1::2], strict=True))
    for i, (role, (instruction, formula)) in enumerate(
        zip(data["formulas"], entries, strict=True)
    ):
        if i == 1:
            page_gate = formula_condition(fowl, "kapparot_second_leaf")
            set_formula_condition(page_gate, "self", exclude=True)
            source_page(fowl, second)
        identity = "kapparot_" + role
        gate = formula_condition(fowl, identity + "_gate")
        rubric(gate, flatten(instruction), ("ones", "one's") if i == 0 else None)
        set_formula_condition(gate, role)
        p = element(fowl, "p")
        p.set(ID, identity)
        words = flatten(formula)
        if i == 0:
            before, after = words.split(MARKER, maxsplit=1)
            p.text = before + ","
            element(p, "anchor").set(ID, "kapparot_self_note")
            append_words(p, after)
        else:
            p.text = words
        element(fowl, "j:endConditional", target="#" + identity + "_gate")
    element(fowl, "j:endConditional", target="#kapparot_second_leaf")
    return document


def mark_aramaic(parent, words, phrases):
    pattern = "|".join(
        re.escape(phrase) for phrase in sorted(phrases, key=len, reverse=True)
    )
    if any(phrase not in words for phrase in phrases):
        raise ValueError("Expected Aramaic span missing from verified reading")
    start = 0
    for match in re.finditer(pattern, words):
        append_words(parent, words[start : match.start()])
        element(parent, "foreign", match[0]).set(HEAD, "arc-Hebr")
        start = match.end()
    append_words(parent, words[start:])


def vows(root, pages):
    first, second, third = pages
    title, opening_rubric, request_text = first["blocks"]
    _, request_continued = second["blocks"]
    _, request_end, hearers, answer, petitioner, notice = third["blocks"]
    document, rite = module_header(root, VOWS, flatten(title), 7, 9)
    source_page(rite, first)
    element(rite, "head", flatten(title))
    rubric(rite, flatten(opening_rubric), ("annual", "annul"))
    p = element(rite, "p")
    p.set(ID, "hattarat_nedarim_request")
    # הוי״ה is the printed metalinguistic abbreviation, not the name יהוה.
    p.text = flatten(request_text) + " "
    source_page(p, second)
    mark_aramaic(
        p,
        flatten(request_continued) + " ",
        [
            "בְּכֻלְּהוֹן מִתְחָרַטְנָא בְהוֹן מֵעִקָּרָא",
            "בְּכֻלְּהוֹן",
        ],
    )
    source_page(p, third)
    append_words(p, flatten(request_end))
    rubric(rite, flatten(hearers))
    element(rite, "p", flatten(answer)).set(ID, "hattarat_nedarim_hearers")
    rubric(rite, flatten(petitioner), note_type="description")
    declaration = element(rite, "p")
    declaration.set(ID, "hattarat_nedarim_notice")
    mark_aramaic(
        declaration,
        flatten(notice),
        [
            "לָא שְׁרִירִין וְלָא קַיָּמִין וְלָא יְהוֹן חָלִין",
            "מִתְחָרַטְנָא בְהוֹן",
        ],
    )
    return document


def preparation_documents(root, data):
    pages = data["pages"]
    if [page["scan_page"] for page in pages] != list(range(5, 10)):
        raise ValueError("Preparation rites require the complete five-scan batch")
    modules = {
        "kapparot.xml": kapparot(root, pages[:2], data),
        "hattarat_nedarim.xml": vows(root, pages[2:]),
    }
    division = root.find(f"{{{TEI}}}text/{{{TEI}}}body/{{{TEI}}}div")
    for urn in (KAPPAROT, VOWS):
        element(division, "j:transclude", type="external", target=edition(urn))
    return modules
