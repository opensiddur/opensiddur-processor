"""Build the documentary Kol Nidrei and the blessings through evening Half Kaddish."""

import re

from opensiddur.importer.scan.authoring import XML, append_words, element, mixed_words

from .minchah import (
    EDITOR,
    PREFIX,
    T,
    _cite,
    _cross_reference,
    _module,
    _ScanStream,
    _words,
)
from .preparation import scope

BATCH_EVENING = "batches/kol_nidrei_s32_s43"
MAARIV = "siddur:yom_kippur/eve/maariv"
KOL_NIDREI = MAARIV + "/kol_nidrei"
BEFORE_AMIDAH = MAARIV + "/before_amidah"
SECTION_LABELS = {
    "he": {
        "maariv": "מַעֲרִיב לְיוֹם כִּפּוּר.",
        "kol_nidrei": "כָּל נִדְרֵי",
        "before_amidah": "בִּרְכוֹ וּבִרְכוֹת קְרִיאַת שְׁמַע",
    },
    "en": {
        "maariv": "Service for the Eve of Atonement",
        "kol_nidrei": "Kol Nidrei",
        "before_amidah": "Barekhu and the Blessings of the Shema",
    },
}


def _condition(node, identifier, feature):
    parent, name = feature.split("/", 1)
    negate = name.startswith("!")
    name = name.removeprefix("!")
    opener = element(node, "j:conditional")
    opener.set(XML + "id", identifier)
    feature_field = element(element(opener, "fs", type="opensiddur:" + parent), "f")
    feature_field.set("name", name)
    element(feature_field, "binary", value="false" if negate else "true")
    return opener


# Preserve the full Divine Name and its printed points and biblical accents.
# The shared Minchah writer already handles abbreviated names.
NAME_POINTS = "[\u0591-\u05bd\u05bf\u05c1-\u05c7]*"
TETRAGRAM = re.compile(
    "י" + NAME_POINTS + "ה" + NAME_POINTS + "ו" + NAME_POINTS + "ה" + NAME_POINTS
)


def _evening_words(dst, words, lang, *, large_letters=False):
    if lang != "he":
        _words(dst, words, lang)
        return

    def plain(text):
        if not large_letters:
            _words(dst, text, lang)
            return
        pattern = "([עד]" + NAME_POINTS + r")(?=\s|׃|:)"
        parts = re.split(pattern, text)
        for i, item in enumerate(parts):
            if i % 2:
                element(dst, "hi", item, rend="large")
            else:
                _words(dst, item, lang)

    end = 0
    for match in TETRAGRAM.finditer(words):
        plain(words[end : match.start()])
        element(dst, "j:divineName", match[0])
        end = match.end()
    plain(words[end:])


def _render_row(root, div, stream, lang, row, paragraph=None):
    fragments = row[lang]
    if not fragments:
        return
    if row["kind"] == "external":
        _cross_reference(div, row["target"], lang)
        return
    if row["kind"] == "head":
        head = element(div, "head", fragments[0]["text"])
        if row.get("supplied"):
            head.set("resp", EDITOR)
        return
    if paragraph is None:
        paragraph = element(div, "p")
        paragraph.set(XML + "id", row["key"])
    else:
        append_words(paragraph, " ")
    if row.get("placement") == "inset":
        paragraph.set("ana", PREFIX + MAARIV + "/barekhu_inset")
    urn = row.get("urn")
    rubric = row["kind"] == "instruction" and bool(row["he"]) and bool(row["en"])
    if rubric:
        urn = MAARIV + "/" + row["section"] + "/rubric/" + row["key"]
    unit = "rubric" if rubric else "prayer-part"
    scripture = row.get("scripture")
    start_role = fragments[0].get("role")
    if start_role:
        label = element(
            paragraph,
            "note",
            type="description",
            ana="urn:x-opensiddur:instruction:role/" + start_role["identity"],
        )
        label.set(XML + "lang", start_role.get("lang", lang))
        mixed_words(label, start_role["label"]) if lang == "en" else append_words(
            label, start_role["label"]
        )
        append_words(paragraph, " ")
    if urn and urn != scripture:
        scope(paragraph, unit, PREFIX + urn)
    if scripture:
        if row.get("chapter_scope"):
            scope(paragraph, "chapter", PREFIX + row["chapter_scope"])
        scope(paragraph, "verse", PREFIX + row.get("verse_scope", scripture))
        dest = element(paragraph, "seg", type="quotation", source=PREFIX + scripture)
    else:
        dest = (
            paragraph
            if not row.get("source_identity")
            else element(
                paragraph, "seg", type="prayer", source=PREFIX + row["source_identity"]
            )
        )
    for i, frag in enumerate(fragments):
        if i:
            append_words(dest, " ")
        stream.mark(dest, frag["scan"])
        reading = frag.get("lang", lang)
        subtree = dest
        role = frag.get("role") if i else None
        if row["kind"] in ("instruction", "description"):
            subtree = element(dest, "note", type=row["kind"])
        elif reading != lang:
            subtree = element(dest, "foreign")
        if subtree is not dest:
            subtree.set(XML + "lang", reading)
        if role:
            label = element(
                subtree,
                "note",
                type="description",
                ana="urn:x-opensiddur:instruction:role/" + role["identity"],
            )
            label.set(XML + "lang", role.get("lang", lang))
            mixed_words(label, role["label"]) if lang == "en" else append_words(
                label, role["label"]
            )
            append_words(subtree, " ")
        if citation := frag.get("citation"):
            anchor = f"{row['key']}_{i}_citation"
            element(subtree, "anchor").set(XML + "id", anchor)
            _cite(root, citation["urn"], anchor, citation["label"], reading)
        footnote = frag.get("footnote")
        if footnote:
            pre, mark, following = frag["text"].partition(footnote["after"])
            if not mark:
                raise ValueError(f"Footnote target text absent in {row['key']}")
            _words(subtree, pre + mark, reading)
            anchor = f"{row['key']}_{i}_commentary"
            element(subtree, "anchor").set(XML + "id", anchor)
            standoff = root.find(T + "standOff")
            if standoff is None:
                standoff = element(root, "standOff", type="notes")
                root.insert(1, standoff)
            note = element(
                standoff, "note", type="commentary", target="#" + anchor, n="*"
            )
            note.set(XML + "lang", reading)
            _words(note, footnote["text"], reading)
            _words(subtree, following, reading)
        elif targets := frag.get("inline_sources"):
            suffix = frag["text"]
            for excerpt in targets:
                before, found, after = suffix.partition(excerpt["text"])
                if not found:
                    raise ValueError(f"Quotation absent in {row['key']}")
                _evening_words(subtree, before, reading)
                scope(subtree, "chapter", PREFIX + excerpt["context"].rsplit("/", 1)[0])
                scope(subtree, "verse", PREFIX + excerpt["context"])
                quotation = element(
                    subtree,
                    "seg",
                    type="quotation",
                    source=PREFIX + excerpt["scripture"],
                )
                _evening_words(quotation, found, reading)
                scope(subtree, "verse")
                scope(subtree, "chapter")
                suffix = after
            _evening_words(subtree, suffix, reading)
        else:
            words = (
                element(subtree, "hi", rend="italic") if frag.get("italic") else subtree
            )
            _evening_words(
                words, frag["text"], reading, large_letters=row["key"] == "shema"
            )
    if scripture:
        scope(paragraph, "verse")
        if row.get("chapter_scope"):
            scope(paragraph, "chapter")
    if urn and urn != scripture:
        scope(paragraph, unit)
    return paragraph


def _module_rows(index, lang, data, section, urn):
    label = SECTION_LABELS[lang][section]
    root, body = _module(
        index,
        lang,
        urn,
        label,
        "Documentary transcription from adjudicated evening source readings.",
    )
    stream = _ScanStream(data["printed_pages"], section)
    parent = body
    current_group = None
    current_condition = None
    condition_id = None
    chapter_span = None
    prayer_span = None
    running_flow = None
    flow_parent = None
    divided = any(
        row["section"] == section and row.get("group") for row in data["rows"]
    )
    for row in data["rows"]:
        if row["section"] != section:
            continue
        group = row.get("group")
        condition = row.get("condition")
        chapter = row.get("chapter_span")
        prayer = row.get("prayer_span")
        if prayer_span and (prayer != prayer_span or group != current_group):
            scope(parent, "prayer")
            prayer_span = None
        if chapter_span and (chapter != chapter_span or group != current_group):
            scope(parent, "chapter")
            chapter_span = None
        if current_condition and (
            group != current_group or condition != current_condition
        ):
            element(parent, "j:endConditional", target="#" + condition_id)
            current_condition = None
        if group != current_group or (divided and parent is body and not group):
            current_group = group
            if group:
                parent = element(body, "div", corresp=PREFIX + group)
                if row.get("group_type"):
                    parent.set("type", row["group_type"])
                if row.get("group_source"):
                    parent.set("source", PREFIX + row["group_source"])
            else:
                # The Relax NG model keeps prose paragraphs within a child
                # when the section also has named subdivisions.
                parent = element(body, "div") if divided else body
        if prayer and prayer != prayer_span:
            prayer_span = prayer
            scope(parent, "prayer", PREFIX + prayer)
        if chapter and chapter != chapter_span:
            chapter_span = chapter
            scope(parent, "chapter", PREFIX + chapter)
        if condition != current_condition:
            current_condition = condition
            if condition:
                condition_id = f"eve_{row['key']}_condition"
                if row[lang]:
                    # The physical leaf can contain subsequent unconditional
                    # text and must remain linked when this path isn't chosen.
                    stream.mark(parent, row[lang][0]["scan"])
                marker = _condition(parent, condition_id, condition)
                if row.get("condition_label") and row[lang]:
                    fragment = row[lang][0]
                    note = element(marker, "note", type="instruction")
                    note.set(XML + "lang", fragment.get("lang", lang))
                    _words(note, fragment["text"], fragment.get("lang", lang))
                    marker.insert(0, note)
        if not row.get("condition_label"):
            flow = row.get("flow")
            if not flow or flow != running_flow:
                flow_parent = None
            running_flow = flow
            flow_parent = _render_row(
                root, parent, stream, lang, row, paragraph=flow_parent
            )
    if chapter_span:
        scope(parent, "chapter")
    if prayer_span:
        scope(parent, "prayer")
    if current_condition:
        element(parent, "j:endConditional", target="#" + condition_id)
    return root


def evening_documents(index, lang, data):
    module, body = _module(
        index,
        lang,
        MAARIV,
        SECTION_LABELS[lang]["maariv"],
        "Opening of the Eve of Atonement service, through Half Kaddish before the Amidah.",
    )
    element(body, "head", data["headings"][lang])
    docs = {"maariv.xml": module}
    for name, title in [
        ("barekhu_inset_yehi_shem", "יְהִי שֵׁם"),
        ("elohaykhem_emet_rubric", "יש לצרף אלהיכם לאמת"),
    ]:
        selected = next(row for row in data["rows"] if row["section"] == name)
        boundary = MAARIV + "/" + name
        doc, private = _module(
            index,
            lang,
            boundary,
            title,
            "Untranslated Hebrew aside; no English words or notes are supplied.",
        )
        if selected[lang]:
            stream = _ScanStream(data["printed_pages"], name)
            stream.last = selected[lang][0][
                "scan"
            ]  # Parent already marks this same physical leaf.
            _render_row(doc, private, stream, lang, selected)
        docs[name + ".xml"] = doc
    for section, urn in (("kol_nidrei", KOL_NIDREI), ("before_amidah", BEFORE_AMIDAH)):
        path = section if section == "kol_nidrei" else "maariv_before_amidah"
        docs[path + ".xml"] = _module_rows(index, lang, data, section, urn)
        _cross_reference(body, urn, lang)
    document_body = index.find(T + "text/" + T + "body/" + T + "div")
    _cross_reference(document_body, MAARIV, lang)
    return docs
