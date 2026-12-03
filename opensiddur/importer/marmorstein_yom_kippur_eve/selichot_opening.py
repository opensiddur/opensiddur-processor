"""Reconstruct the first Seliḥot and both printed alternatives on scans 80–87."""

import json
from hashlib import sha256

from opensiddur.importer.scan.authoring import XML, append_words, element

from .arvit_amidah import _end, _open
from .evening import MAARIV, _evening_words
from .minchah import PREFIX, T, _cross_reference, _module, _ScanStream
from .preparation import scope
from .supplications import _note, _role, _wording

BATCH_SELICHOT_OPENING = "batches/selichot_opening_s80_s87"
STRUCTURE = MAARIV + "/selichot_opening"


def accepted_data(source):
    path = source / BATCH_SELICHOT_OPENING / "resolved.json"
    if not path.is_file():
        return None
    evidence = path.read_bytes()
    gate = json.loads((path.parent / "checklist.json").read_bytes())
    if sha256(evidence).hexdigest() != gate["gates"]["adjudication"]["resolved_sha256"]:
        raise ValueError("Stale opening Seliḥot adjudication")
    data = json.loads(evidence)
    if data.get("status") != "adjudicated" or data.get("pending"):
        raise ValueError("Source adjudication incomplete")
    return data


def _validate(data):
    if set(map(int, data["printed_pages"])) != set(range(80, 88)):
        raise ValueError("Missing opening Seliḥot leaf")
    for language, st in (("he", 80), ("en", 81)):
        readings = []
        for row in data["rows"]:
            if row.get("alternate_restart"):
                assert readings and readings[-1] == st + 6
            readings.extend(p["scan"] for p in row[language])
        assert sorted(set(readings)) == list(range(st, 88, 2))
        assert [(a, b) for a, b in zip(readings, readings[1:]) if b < a] == [
            (st + 6, st + 4)
        ]
    assert len({row["key"] for row in data["rows"]}) == len(data["rows"])


def _words_and_quotes(
    parent, pieces, stream, context, lang, *, gate_roles=False, lead_note=None
):
    """Scope original quotation spans separately from speaker labels and ritual prose."""
    active_ref = active_chapter = None
    dest = None
    sequence = 0
    for i, piece in enumerate(pieces):
        ref = piece.get("ref")
        chapter = ref.rsplit("/", 1)[0] if ref else None
        if active_ref and ref != active_ref:
            scope(parent, "verse")
            active_ref = None
        if active_chapter and chapter != active_chapter:
            scope(parent, "chapter")
            active_chapter = None
        if i and not piece["text"].startswith((".", ":", ";", ",", "׃")):
            append_words(
                dest if ref and ref == active_ref and not piece.get("role") else parent,
                " ",
            )
        if chapter and chapter != active_chapter:
            sequence += 1
            scope(
                parent,
                "chapter",
                PREFIX + context + f"/quotation_{sequence:02}/" + chapter,
            )
            active_chapter = chapter
        begin = ref != active_ref or i == 0
        if ref and ref != active_ref:
            scope(
                parent, "verse", PREFIX + context + f"/quotation_{sequence:02}/" + ref
            )
            active_ref = ref
        if piece.get("role"):
            if gate_roles:
                guard = "eve_selichot_role_" + context.rsplit("/", 1)[1] + f"_{i}"
                _open(parent, "paratext/performance-rubrics", guard, None, lang)
            _role(parent, piece["role"], lang)
            if gate_roles:
                _end(parent, guard)
        if ref and (begin or piece.get("role")):
            dest = element(
                parent,
                "seg",
                type="paraphrase" if piece.get("adapted") else "quotation",
                source=PREFIX + "bible:" + ref,
            )
        if not ref:
            dest = parent
        stream.mark(dest, piece["scan"])
        _wording(dest, piece, lang)
        if i == 0 and lead_note:
            root, attribution = lead_note
            # Keep the editorial callout on its opening words across both columns.
            _wording(
                _note(root, parent, "eve_selichot_acrostic_attribution"),
                attribution,
                lang,
            )
    if active_ref:
        scope(parent, "verse")
    if active_chapter:
        scope(parent, "chapter")


def selichot_documents(index, lang, data, maariv):
    _validate(data)
    title = "סליחות – הנשמה לך" if lang == "he" else "Opening Seliḥot"
    root, div = _module(
        index, lang, STRUCTURE, title, "Adjudicated documentary Seliḥot readings."
    )
    edition = maariv.find(".//" + T + "edition")
    edition.text = "Eve of Atonement service through the first Seliḥot and the shared Daniel concluding verses."
    _cross_reference(
        maariv.find(T + "text/" + T + "body/" + T + "div"), STRUCTURE, lang
    )
    stream = _ScanStream(data["printed_pages"], "selichot_opening")
    active = None
    id_ = None
    attribution = None
    for row in data["rows"]:
        condition = row.get("condition")
        if row.get("alternate_restart"):
            stream.name = "selichot_opening_frankfurt"
        if condition != active:
            if active:
                _end(div, id_)
            active = condition
            if active:
                id_ = "eve_selichot_" + row["key"] + "_rite"
                _open(
                    div,
                    active,
                    id_,
                    row.get("label_" + lang),
                    row.get("label_lang_" + lang, lang),
                )
        if row.get("note_only"):
            attribution = row[lang][0] if row[lang] else None
            continue
        pieces = row[lang]
        if not pieces:
            continue
        p = element(div, "p")
        p.set(XML + "id", "eve_selichot_" + row["key"])
        identity = STRUCTURE + "/" + row["key"]
        scope(p, "prayer-part", PREFIX + identity)
        lead_note = None
        if row["key"] == "keruvim_acrostic" and attribution:
            lead_note = (root, attribution)
            attribution = None
        canon = row.get("canonical")
        unit = "poem" if canon and canon.startswith("poem:") else "prayer"
        if canon:
            scope(p, unit, PREFIX + canon)
        attribution_source = row.get("source")
        if attribution_source:
            assert not any(item.get("ref") for item in pieces)
        target = (
            element(p, "seg", type="prayer", source=PREFIX + attribution_source)
            if attribution_source
            else p
        )
        _words_and_quotes(
            target,
            pieces,
            stream,
            identity,
            lang,
            gate_roles=bool(canon),
            lead_note=lead_note,
        )
        if canon:
            scope(p, unit)
        scope(p, "prayer-part")
        if row.get("note") and lang == "he":
            annot = _note(root, p, "eve_selichot_isaiah_variant")
            siglum, _, remainder = row["note"]["text"].partition(" ")
            _evening_words(annot, siglum + " ", lang)
            quoted, closer = (
                (remainder[:-1], ")") if remainder.endswith(")") else (remainder, "")
            )
            ctx = STRUCTURE + "/keruvim_variant"
            scope(annot, "chapter", PREFIX + ctx + "/isaiah/37")
            scope(annot, "verse", PREFIX + ctx + "/isaiah/37/16")
            variant = element(
                annot, "seg", type="variant", source=PREFIX + "bible:isaiah/37/16"
            )
            _evening_words(variant, quoted, lang)
            scope(annot, "verse")
            scope(annot, "chapter")
            _evening_words(annot, closer, lang)
    if active:
        _end(div, id_)
    return {"evening_selichot_opening.xml": root}
