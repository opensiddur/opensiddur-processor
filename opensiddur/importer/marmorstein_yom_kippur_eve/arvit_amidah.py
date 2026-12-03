"""Render the silent evening Amidah, confession, and concluding Shabbat prayers."""

import hashlib
import json
import re

from opensiddur.importer.scan.authoring import XML, append_words, element

from .evening import MAARIV, _condition, _evening_words
from .minchah import PREFIX, _cite, _cross_reference, _module, _ScanStream
from .preparation import scope

BATCH_AMIDAH = "batches/arvit_amidah_s44_s65"
EVENING_AMIDAH = MAARIV + "/amidah"
VIDDUI = MAARIV + "/viddui"
AMIDAH_END = MAARIV + "/amidah_conclusion"
SHABBAT_CONCLUSION = MAARIV + "/shabbat_conclusion"
SECTIONS = (
    (EVENING_AMIDAH, "evening_amidah", "תפילת העמידה", "Evening Amidah"),
    (VIDDUI, "evening_viddui", "וידוי", "Confession"),
    (
        AMIDAH_END,
        "evening_amidah_conclusion",
        "סיום העמידה",
        "Conclusion of the Amidah",
    ),
    (
        SHABBAT_CONCLUSION,
        "evening_shabbat_conclusion",
        "ויכלו ומעין שבע",
        "Vayekhulu and Me’ein Sheva",
    ),
)
SHABBAT = "holiday-aggregate/shabbat"
FRANKFURT = "rite/frankfurt_am_main"


def accepted_data(source):
    """Return only complete reviewed assembly pinned to its exact evidence digest."""
    path = source / BATCH_AMIDAH / "resolved.json"
    if not path.is_file():
        return None
    content = path.read_bytes()
    checklist = json.loads((path.parent / "checklist.json").read_bytes())
    if (
        hashlib.sha256(content).hexdigest()
        != checklist["gates"]["adjudication"]["resolved_sha256"]
    ):
        raise ValueError("Stale evening Amidah adjudication hash")
    data = json.loads(content)
    if data.get("status") != "adjudicated" or data.get("pending"):
        raise ValueError("Evening Amidah source adjudication is incomplete")
    return data


def _open(parent, feature, ident, source_label, lang):
    marker = _condition(parent, ident, feature)
    if source_label:
        note = element(marker, "note", type="instruction")
        note.set(XML + "lang", lang)
        _evening_words(note, source_label, lang)
        marker.insert(0, note)


def _end(parent, ident):
    element(parent, "j:endConditional", target="#" + ident)


def _write_piece(root, parent, piece, stream, ident, lang):
    lang = piece.get("lang", lang)
    stream.mark(parent, piece["scan"])
    if feature := piece.get("condition"):
        _open(parent, feature, ident + "_condition", piece.get("label"), lang)
    target = parent
    subtype = piece.get("type")
    if subtype in ("instruction", "role"):
        target = element(
            target, "note", type="description" if subtype == "role" else "instruction"
        )
        target.set(XML + "lang", lang)
        if subtype == "role":
            target.set("ana", "urn:x-opensiddur:instruction:role/" + piece["role"])
    elif subtype == "variant":
        target = element(target, "seg", type="variant")
    if piece.get("expansion"):
        choice = element(target, "choice")
        element(choice, "abbr", piece["text"])
        element(choice, "expan", piece["expansion"])
    elif piece.get("sic") is not None:
        choice = element(target, "choice")
        element(choice, "sic", piece["sic"])
        element(choice, "corr", piece["corr"])
    else:
        _evening_words(target, piece["text"], lang)
    if citation := piece.get("citation"):
        element(target, "anchor").set(XML + "id", ident + "_citation")
        _cite(root, citation["urn"], ident + "_citation", citation["label"], lang)
    if feature:
        _end(parent, ident + "_condition")


def _verify_coverage(data):
    expected = {str(n) for n in range(44, 66)}
    if set(data["printed_pages"]) != expected:
        raise ValueError("Require the complete physical scan interval 44–65")
    all_sections = [section[0] for section in SECTIONS]
    keys = set()
    seen = {"he": set(), "en": set()}
    for row in data["rows"]:
        if row["section"] not in all_sections:
            raise ValueError(f"Unknown evening Amidah section {row['section']}")
        if not re.fullmatch(r"[a-z][a-z_0-9]+", row["key"]) or row["key"] in keys:
            raise ValueError(f"Invalid or duplicate row key {row['key']}")
        keys.add(row["key"])
        for lang in seen:
            for piece in row[lang]:
                scan = piece["scan"]
                if scan % 2 != (lang == "en") or str(scan) not in expected:
                    raise ValueError(f"{lang} piece on wrong scan {scan}")
                seen[lang].add(str(scan))
    if seen["he"] | seen["en"] != expected:
        raise ValueError("Every source page must have encoded content")


def amidah_documents(index, lang, data, maariv_root):
    _verify_coverage(data)
    docs = {}
    spine = maariv_root.find(
        ".//{http://www.tei-c.org/ns/1.0}body/{http://www.tei-c.org/ns/1.0}div"
    )
    edition = maariv_root.find(".//{http://www.tei-c.org/ns/1.0}edition")
    edition.text = (
        "Eve of Atonement service, from Kol Nidrei through the silent Amidah and "
        "the Shabbat concluding blessing."
    )
    for urn, filename, title_he, title_en in SECTIONS:
        title = title_he if lang == "he" else title_en
        root, div = _module(
            index, lang, urn, title, "Adjudicated documentary evening source readings."
        )
        stream = _ScanStream(data["printed_pages"], filename)
        stream.last = data.get("inherited_last_scan", {}).get(filename, {}).get(lang)
        active = None
        active_id = None
        for row in data["rows"]:
            if row["section"] != urn:
                continue
            fragments = row[lang]
            feature = row.get("condition")
            if feature != active:
                if active is not None:
                    _end(div, active_id)
                active = feature
                if active is not None:
                    active_id = "eve_arvit_" + row["key"] + "_choice"
                    if fragments and not row.get("conditional_scan"):
                        stream.mark(div, fragments[0]["scan"])
                    _open(
                        div,
                        active,
                        active_id,
                        row.get("label_" + lang),
                        row.get("label_lang_" + lang, lang),
                    )
            if row["key"] == "frankfurt_refrain_cue":
                # Preserve the untranslated cue in a distinct paired structural
                # slot so mobile stacks the preceding translation before it.
                cue_urn = urn + "/frankfurt_refrain_cue"
                cue_title = "ועל כלם וכו׳" if lang == "he" else "Frankfurt refrain cue"
                cue, cue_div = _module(
                    index,
                    lang,
                    cue_urn,
                    cue_title,
                    "Printed Hebrew-only cue. The facing English has no translated text.",
                )
                if fragments:
                    paragraph = element(cue_div, "p")
                    for i, piece in enumerate(fragments):
                        _write_piece(
                            cue, paragraph, piece, stream, f"eve_arvit_ff_cue_{i}", lang
                        )
                docs["evening_frankfurt_refrain_cue.xml"] = cue
                _cross_reference(div, cue_urn, lang)
                continue
            if not fragments:
                continue
            if row.get("kind") == "head":
                if len(fragments) != 1 or stream.last != fragments[0]["scan"]:
                    raise ValueError(
                        f"Heading must follow its existing source-page marker: {row['key']}"
                    )
                head = element(div, "head")
                _evening_words(head, fragments[0]["text"], lang)
                continue
            dst = element(div, "p")
            dst.set(XML + "id", "eve_arvit_" + row["key"])
            identity = urn + "/" + row["key"]
            unit = "rubric" if row.get("kind") == "instruction" else "prayer-part"
            scope(dst, unit, PREFIX + identity)
            leading_role = fragments[0] if fragments[0].get("type") == "role" else None
            if leading_role:
                _write_piece(
                    root,
                    dst,
                    leading_role,
                    stream,
                    "eve_arvit_" + row["key"] + "_role",
                    lang,
                )
                append_words(dst, " ")
                fragments = fragments[1:]
            if canonical := row.get("canonical"):
                dst = element(dst, "seg", type="prayer", source=PREFIX + canonical)
            current_chapter = None
            current_verse = None
            quotation = None
            for i, piece in enumerate(fragments):
                verse = piece.get("verse_context")
                chapter = verse.rsplit("/", 1)[0] if verse else None
                if current_verse and current_verse != verse:
                    scope(dst, "verse")
                    current_verse = None
                if current_chapter and current_chapter != chapter:
                    scope(dst, "chapter")
                    current_chapter = None
                if i and (space := piece.get("prefix", " ")):
                    append_words(
                        quotation if verse and verse == current_verse else dst, space
                    )
                if chapter and not current_chapter:
                    scope(dst, "chapter", PREFIX + chapter)
                    current_chapter = chapter
                if verse and not current_verse:
                    scope(dst, "verse", PREFIX + verse)
                    quotation = element(
                        dst, "seg", type="quotation", source=PREFIX + piece["verse"]
                    )
                    current_verse = verse
                _write_piece(
                    root,
                    quotation if verse else dst,
                    piece,
                    stream,
                    f"eve_arvit_{row['key']}_{i}",
                    lang,
                )
            if current_verse:
                scope(dst, "verse")
            if current_chapter:
                scope(dst, "chapter")
            owner = dst.getparent() if canonical else dst
            scope(owner, unit)
        if active is not None:
            _end(div, active_id)
        _cross_reference(spine, urn, lang)
        docs[filename + ".xml"] = root
    return docs
