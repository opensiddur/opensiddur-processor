"""Build the documentary prayers between Ve-Atah Adonai and the confession."""

import json
from hashlib import sha256

from opensiddur.importer.scan.authoring import XML, append_words, element
from opensiddur.importer.scan.navigation import append_instruction

from . import PROJECTS
from .arvit_amidah import _end, _open
from .evening import MAARIV, _condition
from .minchah import PREFIX, T, _cross_reference, _module, _ScanStream
from .preparation import scope
from .selichot_poems import _flow, _footnote

BATCH_SELICHOT_FOLLOWING = "batches/zekhor_s106_s123"
STRUCTURE = MAARIV + "/selichot_following"


def accepted_data(source):
    file = source / BATCH_SELICHOT_FOLLOWING / "resolved.json"
    if not file.is_file():
        return None
    evidence = file.read_bytes()
    review = json.loads((file.parent / "checklist.json").read_bytes())
    if (
        sha256(evidence).hexdigest()
        != review["gates"]["adjudication"]["resolved_sha256"]
    ):
        raise ValueError("Stale Zekhor Raḥamekha adjudication")
    data = json.loads(evidence)
    if data.get("status") != "adjudicated" or data.get("pending"):
        raise ValueError("Zekhor Raḥamekha adjudication is incomplete")
    return data


def _validate(data):
    if set(map(int, data["printed_pages"])) != set(range(106, 124)):
        raise ValueError("Incomplete printed page labels")
    for lang, start in (("he", 106), ("en", 107)):
        scans = {
            piece["scan"]
            for mod in data["modules"]
            for group in mod["groups"]
            for row in group["rows"]
            for piece in row[lang]
        }
        if scans != set(range(start, 124, 2)):
            raise ValueError(f"Incomplete scan coverage for {lang}: {sorted(scans)}")


def _render_row(root, section, row, lang, context, stream):
    pieces = row[lang]
    if not pieces and not row.get("navigation", {}).get(lang):
        return
    paragraph = element(section, "p")
    context += "/" + row["key"]
    ident = "eve_" + context.split("/selichot_following/", 1)[1].replace("/", "_")
    paragraph.set(XML + "id", ident)
    scope(paragraph, "prayer-part", PREFIX + context)
    if stanza := row.get("stanza"):
        scope(paragraph, "stanza", PREFIX + stanza)
    if role := row.get("role"):
        if lang == "he":
            pieces = [
                dict(
                    pieces[0],
                    role=role,
                    role_kind="congregation",
                    role_gate=True,
                    expansion="קהל",
                ),
                *pieces[1:],
            ]
    flow = []
    for i, piece in enumerate(pieces):
        if feature := piece.get("feature"):
            if flow:
                _flow(
                    root, paragraph, flow, stream, context, lang, page_before_role=True
                )
                flow = []
            append_words(paragraph, " ")
            _open(paragraph, feature, ident + f"_optional_{i}", None, lang)
            paragraph[-1].set("type", "marked")
            _flow(root, paragraph, [piece], stream, context, lang)
            _end(paragraph, ident + f"_optional_{i}")
            append_words(paragraph, " ")
        else:
            flow.append(piece)
            if annotation := piece.get("annotation"):
                _flow(
                    root, paragraph, flow, stream, context, lang, page_before_role=True
                )
                flow = []
                _footnote(
                    root,
                    paragraph,
                    {"text": annotation, "lang": lang},
                    ident + f"_variant_{i}",
                )
                append_words(paragraph, " ")
    if flow:
        _flow(root, paragraph, flow, stream, context, lang, page_before_role=True)
    if annotation := row.get("annotation", {}).get(lang):
        _footnote(root, paragraph, annotation, ident + "_annotation")
    if navigation := row.get("navigation", {}).get(lang):
        append_instruction(
            paragraph,
            [
                dict(
                    before=navigation[0],
                    after=navigation[1],
                    target=PREFIX + row["target"] + "@" + PROJECTS[lang],
                )
            ],
        )
    if stanza:
        scope(paragraph, "stanza")
    scope(paragraph, "prayer-part")


def _section(index, module, lang, data, parent, stream):
    key = module["key"]
    context = STRUCTURE + "/" + key
    root, div = _module(
        index,
        lang,
        context,
        module["title"][lang],
        "Documentary readings through printed page 62.",
    )
    _cross_reference(parent, context, lang)
    stream.name = key
    if source := module.get("source"):
        div.set("source", PREFIX + source)
    if identity := module.get("identity"):
        unit = "poem" if identity.startswith("poem:") else "prayer"
        scope(div, unit, PREFIX + identity)
    for group in module["groups"]:
        section = div
        group_context = context
        gate = group.get("feature") or group.get("features")
        if group["key"]:
            group_context += "/" + group["key"]
            section = element(div, "div", corresp=PREFIX + group_context)
        if gate:
            marker = key + "_" + group["key"]
            stream.name = marker
            label = group.get("label", {}).get(lang)
            _open(
                section,
                gate[0] if isinstance(gate, list) else gate,
                marker,
                label["text"] if label else None,
                label["lang"] if label else lang,
            )
            if isinstance(gate, list):
                opener = section[-1]
                first = opener.find(T + "fs")
                combinator = element(
                    opener, "j:none" if group.get("negate") else "j:any"
                )
                combinator.append(first)
                for feature in gate[1:]:
                    temporary = element(section, "p")
                    extra = _condition(temporary, marker + "_temp", feature)
                    combinator.append(extra.find(T + "fs"))
                    section.remove(temporary)
        for row in group["rows"]:
            _render_row(root, section, row, lang, group_context, stream)
        if gate:
            _end(section, marker)
    if identity:
        scope(div, unit)
    return "evening_" + key + ".xml", root


def selichot_following_documents(index, lang, data, maariv):
    _validate(data)
    maariv.find(
        ".//" + T + "edition"
    ).text = "Eve of Atonement service through the Seliḥot on printed page 62."
    parent = maariv.find(T + "text/" + T + "body/" + T + "div")
    stream = _ScanStream(data["printed_pages"], "zekhor")
    return dict(
        _section(index, mod, lang, data, parent, stream) for mod in data["modules"]
    )
