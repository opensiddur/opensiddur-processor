"""Build the confession and closing supplications of the documentary Ma’ariv."""

import json
from hashlib import sha256

from opensiddur.importer.scan.authoring import XML, append_words, element
from opensiddur.importer.scan.navigation import append_instruction

from . import PROJECTS
from .arvit_amidah import SHABBAT, _end, _open
from .evening import MAARIV, _condition, _evening_words
from .minchah import PREFIX, T, _cross_reference, _module, _ScanStream
from .preparation import scope
from .selichot_poems import _flow, _footnote
from .supplications import _note

BATCH_CONFESSION = "batches/confession_s124_s151"
STRUCTURE = MAARIV + "/confession"
KADDISH = MAARIV + "/ending/kaddish_titkabbal"
NOT_SHABBAT = SHABBAT.replace("/shabbat", "/!shabbat")


def accepted_data(source):
    path = source / BATCH_CONFESSION / "resolved.json"
    if not path.is_file():
        return None
    evidence = path.read_bytes()
    check = json.loads((path.parent / "checklist.json").read_bytes())
    if (
        sha256(evidence).hexdigest()
        != check["gates"]["adjudication"]["resolved_sha256"]
    ):
        raise ValueError("Stale confession adjudication")
    data = json.loads(evidence)
    if data.get("status") != "adjudicated" or data.get("pending"):
        raise ValueError("Confession source adjudication incomplete")
    return data


def _validate(data):
    if set(map(int, data["printed_pages"])) != set(range(124, 152)):
        raise ValueError("Incomplete confession page labels")
    mods = data["modules"]
    if not mods or mods[0]["key"] != "ana_tavo":
        raise ValueError("The previous page direction must land at Ana Tavo")
    for lang, start in [("he", 124), ("en", 125)]:
        scans = {
            p["scan"]
            for m in mods
            for g in m["groups"]
            for r in g["rows"]
            for p in r[lang]
        }
        if scans != set(range(start, 152, 2)):
            raise ValueError(f"Incomplete confession scan coverage for {lang}: {scans}")


def _commentary(root, p, data, ident):
    if citation := data.get("citation"):
        note = _note(root, p, ident, data["lang"], marker=data.get("marker"))
        before, _, after = data["text"].partition(citation["printed"])
        _evening_words(note, before, data["lang"])
        element(note, "ref", citation["label"], target=PREFIX + citation["target"])
        _evening_words(note, after, data["lang"])
    else:
        _footnote(root, p, data, ident)


def _optional_flow(root, p, pieces, stream, context, ident, lang):
    """Place only the printed addition inside each marked source condition."""
    run = []
    for i, piece in enumerate(pieces):
        if feature := piece.get("feature"):
            if run:
                _flow(root, p, run, stream, context, lang, page_before_role=True)
                run = []
            append_words(p, " ")
            gate = f"{ident}_addition_{i}"
            _open(p, feature, gate, None, lang)
            p[-1].set("type", "marked")
            _flow(root, p, [piece], stream, context, lang, page_before_role=True)
            _end(p, gate)
            append_words(p, " ")
        else:
            run.append(piece)
            if note := piece.get("annotation"):
                _flow(root, p, run, stream, context, lang, page_before_role=True)
                run = []
                _commentary(root, p, note, f"{ident}_annotation_{i}")
                append_words(p, " ")
    if run:
        _flow(root, p, run, stream, context, lang, page_before_role=True)


def _render_row(root, div, row, stream, context, lang):
    pieces = row[lang]
    nav = row.get("navigation", {}).get(lang)
    if not pieces and not nav:
        return
    context += "/" + row["key"]
    ident = "eve_confession_" + context.split("/confession/", 1)[1].replace("/", "_")
    p = element(div, "p")
    p.set(XML + "id", ident)
    scope(p, "prayer-part", PREFIX + context)
    if role := row.get("identity_source"):
        p.set("source", PREFIX + role)
    if stanza := row.get("stanza"):
        scope(p, "stanza", PREFIX + stanza)
    text = p
    if language := row.get("language", {}).get(lang):
        text = element(p, "seg")
        text.set(XML + "lang", language)
    _optional_flow(root, text, pieces, stream, context, ident, lang)
    if annotation := row.get("annotation", {}).get(lang):
        _footnote(root, p, annotation, ident + "_annotation")
    if nav:
        clauses = [{"text": nav["text"]}]
        if "before" in nav:
            clauses.append(
                {
                    "before": nav["before"],
                    "after": nav["after"],
                    "target": PREFIX + nav["target"] + "@" + PROJECTS[lang],
                }
            )
        if nav.get("end"):
            clauses.append({"text": nav["end"]})
        append_instruction(p, clauses)
    if stanza:
        scope(p, "stanza")
    scope(p, "prayer-part")


def _group(root, parent, group, stream, module_path, lang, owns):
    div = parent
    context = module_path
    key = group["key"]
    if key:
        context += "/" + key
        div = element(parent, "div", corresp=PREFIX + context)
    gate = group.get("feature")
    features = group.get("features")
    ident = "eve_confession_" + module_path.rsplit("/", 1)[-1] + "_" + key
    if gate or features:
        stream.name = ident
        label = group.get("label", {}).get(lang)
        _open(
            div,
            gate or features[0],
            ident,
            label["text"] if label else None,
            label["lang"] if label else lang,
        )
        if features:
            condition = div[-1]
            first = condition.find(T + "fs")
            logic = element(condition, "j:none" if group.get("negate") else "j:any")
            logic.append(first)
            for feature in features[1:]:
                temporary = element(div, "p")
                extra = _condition(temporary, ident + "_temp", feature)
                logic.append(extra.find(T + "fs"))
                div.remove(temporary)
    unit = "poem" if owns and owns.startswith("poem:") else "prayer"
    for row in group["rows"]:
        if row.get("begins_canonical"):
            scope(div, unit, PREFIX + owns)
        if row.get("ends_canonical"):
            scope(div, unit)
        _render_row(root, div, row, stream, context, lang)
        if row.get("ends_canonical_after"):
            scope(div, unit)
    if gate or features:
        _end(div, ident)


def confession_documents(index, lang, data, maariv):
    _validate(data)
    maariv.find(
        ".//" + T + "edition"
    ).text = (
        "Eve of Atonement service through the closing of the ark on printed page 76."
    )
    spine = maariv.find(T + "text/" + T + "body/" + T + "div")
    stream = _ScanStream(data["printed_pages"], "confession")
    stream.last = 122 if lang == "he" else 123
    docs = {}
    weekday = False
    gate = "eve_confession_weekday_supplications"
    for module in data["modules"]:
        key = module["key"]
        path = STRUCTURE + "/" + key
        if module.get("weekday") and not weekday:
            _open(spine, NOT_SHABBAT, gate, None, lang)
            weekday = True
        if weekday and not module.get("weekday"):
            raise ValueError(
                "Ungated material follows the weekday-only closing sequence"
            )
        root, div = _module(
            index,
            lang,
            path,
            module["title"][lang],
            "Adjudicated documentary readings of printed pages 63–76.",
        )
        _cross_reference(spine, path, lang)
        stream.name = "confession_" + key
        if module.get("restart_scan"):
            stream.last = None
        if identity := module.get("identity_source"):
            div.set("source", PREFIX + identity)
        for group in module["groups"]:
            _group(root, div, group, stream, path, lang, module.get("canonical"))
        docs["evening_confession_" + key + ".xml"] = root
    if weekday:
        _end(spine, gate)
    return docs
