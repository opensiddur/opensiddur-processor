"""Build the documentary Selaḥ Na through Ve-Atah Adonai from scans 88–105."""

import json
from hashlib import sha256

from opensiddur.importer.scan.authoring import XML, append_words, element
from opensiddur.importer.scan.navigation import append_instruction

from . import PROJECTS
from .arvit_amidah import _end, _open
from .evening import MAARIV, _evening_words
from .minchah import PREFIX, T, _cross_reference, _module, _ScanStream
from .preparation import scope
from .supplications import _note, _wording

BATCH_SELICHOT_POEMS = "batches/selichot_poems_s88_s105"
STRUCTURE = MAARIV + "/selichot_poems"
FRANKFURT = "rite/frankfurt_am_main"
OPTIONAL_AMNAM = "variant/urn:x-opensiddur:condition:yom_kippur_eve/amnam_ashmeinu"
OPTIONAL_EXTENSION = (
    "variant/urn:x-opensiddur:condition:yom_kippur_eve/amnam_ashmeinu_through_yod"
)


def accepted_data(source):
    file = source / BATCH_SELICHOT_POEMS / "resolved.json"
    if not file.is_file():
        return None
    digest = json.loads((file.parent / "checklist.json").read_bytes())["gates"][
        "adjudication"
    ]["resolved_sha256"]
    evidence = file.read_bytes()
    if sha256(evidence).hexdigest() != digest:
        raise ValueError("Stale Seliḥot poems adjudication")
    data = json.loads(evidence)
    if data.get("status") != "adjudicated" or data.get("pending"):
        raise ValueError("Seliḥot poems adjudication incomplete")
    return data


def _validate(data):
    if set(map(int, data["printed_pages"])) != set(range(88, 106)):
        raise ValueError("Incomplete scan labels")
    names = set()
    for mod in data["modules"]:
        if mod["key"] in names:
            raise ValueError("Duplicate Seliḥot module key")
        names.add(mod["key"])
        rows = [row["key"] for row in mod["rows"]]
        if len(set(rows)) != len(rows):
            raise ValueError("Duplicate Seliḥot paragraph key within module")
    for lang, start in (("he", 88), ("en", 89)):
        scans = [
            piece["scan"]
            for mod in data["modules"]
            for row in mod["rows"]
            for piece in row[lang]
        ]
        if sorted(set(scans)) != list(range(start, 106, 2)):
            raise ValueError(f"Incomplete Seliḥot scan coverage for {lang}: {scans}")


def _description(parent, piece, lang, key):
    role = piece.get("role_kind") or {"ח׳": "reader", "ק׳": "congregation"}.get(
        piece["role"], "reader_and_congregation"
    )
    label = piece["role"]
    if piece.get("role_gate"):
        _open(parent, "paratext/performance-rubrics", key, None, lang)
    node = element(
        parent,
        "note",
        type="description",
        ana="urn:x-opensiddur:instruction:role/" + role,
    )
    node.set(XML + "lang", lang)
    if "expansion" in piece:
        choice = element(node, "choice")
        element(choice, "abbr", label)
        element(choice, "expan", piece["expansion"])
    else:
        append_words(node, label)
    append_words(parent, " ")
    if piece.get("role_gate"):
        _end(parent, key)


def _footnote(root, paragraph, note, ident):
    standoff = _note(
        root, paragraph, ident, note.get("lang", "he"), marker=note.get("marker")
    )
    _evening_words(standoff, note["text"], note.get("lang", "he"))


def _flow(
    root,
    parent,
    pieces,
    stream,
    context,
    lang,
    *,
    first_note=None,
    page_before_role=False,
):
    """Keep paragraph, biblical correspondence and source page boundaries independent."""
    chapter = verse = None
    span = parent
    run = 0
    for i, piece in enumerate(pieces):
        ref = piece.get("ref")
        chapter_ref = ref.rsplit("/", 1)[0] if ref else None
        if i and not piece["text"].startswith((" ", ".", ":", ";", ",", "׃")):
            append_words(
                span if ref and ref == verse and not piece.get("role") else parent, " "
            )
        if verse and ref != verse:
            scope(parent, "verse")
            verse = None
        if chapter and chapter_ref != chapter:
            scope(parent, "chapter")
            chapter = None
        if chapter_ref and chapter_ref != chapter:
            chapter = chapter_ref
            run += 1
            scope(parent, "chapter", PREFIX + context + f"/q{run:02}/" + chapter)
        if ref and ref != verse:
            verse = ref
            scope(parent, "verse", PREFIX + context + f"/q{run:02}/" + ref)
            span = element(
                parent,
                "seg",
                type="paraphrase" if piece.get("adapted") else "quotation",
                source=PREFIX + "bible:" + ref,
            )
        elif not ref:
            span = parent
        if piece.get("role"):
            if page_before_role:
                stream.mark(parent, piece["scan"])
            _description(
                parent,
                piece,
                lang,
                "role_" + context.replace("/", "_").replace(":", "_") + f"_{i}",
            )
        stream.mark(span, piece["scan"])
        if piece.get("cue"):
            note = element(span, "note", type="instruction")
            note.set(XML + "lang", piece.get("lang", lang))
            _evening_words(note, piece["text"], lang)
        else:
            _wording(span, piece, lang)
        if i == 0 and first_note:
            _footnote(root, span, first_note, "note_" + context.rsplit("/", 1)[-1])
    if verse:
        scope(parent, "verse")
    if chapter:
        scope(parent, "chapter")


def _section(index, module, lang, data, maariv):
    key = module["key"]
    structure = f"{STRUCTURE}/{key}"
    root, div = _module(
        index,
        lang,
        structure,
        module["title"][lang],
        "Adjudicated documentary Seliḥot readings.",
    )
    _cross_reference(
        maariv.find(T + "text/" + T + "body/" + T + "div"), structure, lang
    )
    stream = _ScanStream(data["printed_pages"], key)
    stream.last = module.get("inherited_scan", {}).get(lang)
    alternate = 0
    open_gates = []
    spine = div
    segment = None
    whole = module.get("whole_poem")
    for row in module["rows"]:
        if row.get("starts_poem") and whole:
            scope(div, "poem", PREFIX + whole)
        pieces = row[lang]
        names = row.get("conditions", [])
        match = 0
        for (previous, _), current in zip(open_gates, names, strict=False):
            if previous != current:
                break
            match += 1
        for _, identifier in reversed(open_gates[match:]):
            _end(div, identifier)
        del open_gates[match:]
        if module.get("regional"):
            if FRANKFURT in names:
                current = "frankfurt"
            elif "rite/!frankfurt_am_main" in names:
                current = "customary"
            elif segment in ("customary", "frankfurt", "common_close"):
                current = "common_close"
            else:
                current = "common_open"
            if current != segment:
                # Keep each option's own opening rubric in its parallel row.
                # A marker at the previous paragraph's tail splits its two
                # witness readings on the narrow stacked display.
                assert not open_gates
                div = element(spine, "div", corresp=PREFIX + structure + "/" + current)
                segment = current
        if row.get("restart"):
            alternate += 1
            stream.name = f"{key}_return{alternate}"
        for condition in names[match:]:
            identifier = f"{key}_{row['key']}_gate{len(open_gates)}"
            label = row.get("label", {}).get(lang)
            _open(
                div,
                condition,
                identifier,
                label["text"] if label else None,
                label["lang"] if label else lang,
            )
            open_gates.append((condition, identifier))
        if row.get("page_boundary"):
            stream.mark(div, pieces[0]["scan"])
            continue
        if not pieces and not row.get("align_empty", {}).get(lang):
            continue
        paragraph = element(div, "p")
        paragraph.set(XML + "id", f"eve_{key}_{row['key']}")
        context = structure + "/" + row["key"]
        scope(paragraph, "prayer-part", PREFIX + context)
        _flow(root, paragraph, row.get("lead", {}).get(lang, []), stream, context, lang)
        if row.get("lead", {}).get(lang):
            append_words(paragraph, " ")
        navigation = row.get("navigation")
        if navigation:
            target = navigation["target"]
            append_instruction(
                paragraph,
                [
                    dict(
                        before=navigation["before"],
                        after=navigation["after"],
                        target=PREFIX + target + "@" + PROJECTS[lang],
                    )
                ],
            )
        else:
            identity = row.get("canonical")
            unit = "poem" if identity and identity.startswith("poem:") else "prayer"
            if identity:
                scope(paragraph, unit, PREFIX + identity)
            source = row.get("source")
            span = (
                element(
                    paragraph,
                    "seg",
                    type="poem" if source.startswith("poem:") else "prayer",
                    source=PREFIX + source,
                )
                if source
                else paragraph
            )
            _flow(
                root,
                span,
                pieces,
                stream,
                context,
                lang,
                first_note=row.get("notes", {}).get(lang),
            )
            if identity:
                scope(paragraph, unit)
        scope(paragraph, "prayer-part")
    for _, identifier in reversed(open_gates):
        _end(div, identifier)
    if whole:
        scope(div, "poem")
    return f"evening_{key}.xml", root


def selichot_poem_documents(index, lang, data, maariv):
    _validate(data)
    maariv.find(
        ".//" + T + "edition"
    ).text = "Eve of Atonement service through the Seliḥot on printed page 53."
    return dict(_section(index, mod, lang, data, maariv) for mod in data["modules"])
