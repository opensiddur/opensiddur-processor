"""Assemble the documentary end of Ma'ariv and the Hebrew-only hymns."""

import json

from opensiddur.importer.scan.authoring import XML, element

from .arvit_amidah import _end, _open
from .evening import MAARIV
from .minchah import PREFIX, T, _cross_reference, _module, _ScanStream
from .preparation import scope
from .selichot_poems import _description, _flow, _footnote

BATCH = "batches/closing_s152_s175"
ENDING = MAARIV + "/ending"
APPENDIX_ORDER = (158, 159, 162, 161, 160, *range(163, 176))

#: The text of the lines a daily hymn's printing adds after the hymn itself (the first
#: day's closing blessing, the Sabbath's verses), by the hymn's day.
CONCLUSION = "prayer:shir_hayyichud_conclusion/day_{}"


def resolved_data(source):
    """The batch's resolved readings, or None if this source has none."""
    path = source / BATCH / "resolved.json"
    return json.loads(path.read_bytes()) if path.is_file() else None


def _validate(data):
    if set(map(int, data["printed_pages"])) != set(range(152, 176)):
        raise ValueError("Incomplete closing page labels")
    if data["service"][0]["key"] != "kaddish_titkabbal":
        raise ValueError("The Sabbath direction must lead to Kaddish Titkabbal")
    for lang, start in [("he", 152), ("en", 153)]:
        seen = {
            p["scan"] for m in data["service"] for row in m["rows"] for p in row[lang]
        }
        if seen != set(range(start, 158, 2)):
            raise ValueError(f"Invalid closing scan coverage for {lang}: {seen}")
    trace = [
        p["scan"] for m in data["appendix"] for row in m["rows"] for p in row["he"]
    ]
    if tuple(dict.fromkeys(trace)) != APPENDIX_ORDER or len(data["appendix"]) != 8:
        raise ValueError("Invalid documentary order of the Hebrew appendix")


def _row(
    root, parent, row, stream, context, lang, tag, *, align=False, end_stanza=None
):
    if not row[lang]:
        return
    p = element(parent, tag)
    if align:
        # A row that is a named part of its text carries that part's URN.
        scope(p, "prayer-part", PREFIX + row.get("part", context))
    if stanza := row.get("stanza"):
        scope(p, "stanza", PREFIX + stanza)
    if ref := row.get("source"):
        p.set("source", PREFIX + ref)
    feature = row.get("feature")
    if feature:
        stream.mark(p, row[lang][0]["scan"])
        ident = "eve_optional_" + context.replace(":", "_").replace("/", "_")
        _open(p, "variant/urn:x-opensiddur:condition:" + feature, ident, None, lang)
        p[-1].set("type", "marked")
    pieces = [dict(piece) for piece in row[lang]]
    token = context.replace(":", "_").replace("/", "_")
    first = pieces[0]
    if first.get("role") == "חזן":
        first["role_kind"] = "reader"
    if first.get("role") == "ק׳":
        first["expansion"] = "קהל"
    quoted_role = None
    if first.get("role") and first.get("ref"):
        quoted_role = dict(first)
        first.pop("role")
    if first.get("role") and first.get("lang") == "arc":
        stream.mark(p, first["scan"])
        _description(p, first, lang, token + "_role")
        first.pop("role")
    content = p
    if all(v.get("lang") == "arc" and not v.get("ref") for v in pieces):
        content = element(p, "seg")
        content.set(XML + "lang", "arc")
    notes = row.get("notes", [])
    inline = [note for note in notes if "anchor_end" in note]
    if inline:
        if len(inline) != 1 or len(row[lang]) != 1 or row[lang][0].get("ref"):
            raise ValueError("Inline variant must target one unbroken source verse")
        note = inline[0]
        piece = pieces[0]
        point = note["anchor_end"]
        _flow(root, p, [dict(piece, text=piece["text"][:point])], stream, context, lang)
        _footnote(root, p, note, token + "_variant")
        _flow(root, p, [dict(piece, text=piece["text"][point:])], stream, context, lang)
    elif lang in row.get("separate_lines", []):
        for i, piece in enumerate(pieces):
            if i:
                element(content, "lb")
            _flow(root, content, [piece], stream, context, lang, page_before_role=True)
    else:
        _flow(root, content, pieces, stream, context, lang, page_before_role=True)
    if quoted_role:
        citation = PREFIX + "bible:" + quoted_role["ref"]
        quote = next(
            node for node in p.findall(T + "seg") if node.get("source") == citation
        )
        # A label ahead of the chapter start is compiled as a separate block.
        # Keep the inline paratext in the quote's column, ahead of its wording.
        original = quote.text or ""
        quote.text = None
        _description(quote, quoted_role, lang, token + "_quoted_role")
        role = quote[-1]
        quote.remove(role)
        quote.insert(0, role)
        role.tail = (role.tail or "") + original
    for v in pieces:
        if v.get("lang") == "arc" and v.get("ref"):
            for quote in p.findall(T + "seg"):
                if quote.get("source") == PREFIX + "bible:" + v["ref"]:
                    quote.set(XML + "lang", "arc")
    if feature:
        _end(p, ident)
    for i, note in enumerate(notes):
        if "anchor_end" not in note:
            _footnote(root, p, note, token + f"_note_{i}")
    if end_stanza or (end_stanza is None and stanza):
        scope(p, "stanza")
    if align:
        scope(p, "prayer-part")


def _service(root, div, module, path, stream, lang):
    identity = module.get("canonical")
    unit = "poem" if module.get("poetry") else "prayer"
    start, end = module.get("canonical_rows", (1, len(module["rows"])))
    parent = None
    for i, row in enumerate(module["rows"], 1):
        poetry = (
            module.get("poetry")
            and not row.get("prose")
            and all(
                not p.get("cue") for pieces in (row["he"], row["en"]) for p in pieces
            )
        )
        if identity and i == start:
            parent = None
            scope(div, unit, PREFIX + identity)
        if poetry and parent is None:
            parent = element(div, "lg")
        if not poetry:
            parent = None
        _row(
            root,
            parent if poetry else div,
            row,
            stream,
            path + f"/row{i:02}",
            lang,
            "l" if poetry else "p",
            align=True,
        )
        if identity and i == end:
            scope(div, unit)
            parent = None


def _appendix(index, data, spine, stream):
    title = "שִׁיר הַיִּחוּד"
    home = ENDING + "/shir_hayyichud"
    root, div = _module(
        index, "he", home, title, "The seven daily hymns as printed on pages 80–96."
    )
    _cross_reference(spine, home, "he")
    element(
        div, "head", title, resp="urn:x-opensiddur:contributor:opensiddur.org/codex"
    )
    docs = {"evening_closing_shir_hayyichud.xml": root}
    for i, module in enumerate(data["appendix"]):
        context = home + f"/day{i + 1}"
        identity = module["canonical"]
        if i == 7:
            context = ENDING + "/shir_hakavod"
            root, group = _module(
                index,
                "he",
                context,
                module["title"],
                "The Hymn of Glory as printed on pages 96–97.",
            )
            docs["evening_closing_shir_hakavod.xml"] = root
            _cross_reference(spine, context, "he")
        else:
            group = element(div, "div", corresp=PREFIX + context)
        stream.name = "hymns"
        element(group, "head", module["title"])
        lg = None
        poem_open = stanza_open = False
        rows = module["rows"]
        conclusion = i < 7 and any(row.get("outside_poem") for row in rows)
        for j, row in enumerate(rows, 1):
            inside_poem = not row.get("outside_poem")
            if inside_poem != poem_open:
                if conclusion and inside_poem and j > 1:
                    scope(group, "prayer")
                scope(group, "poem", PREFIX + identity if inside_poem else None)
                if conclusion and not inside_poem:
                    scope(group, "prayer", PREFIX + CONCLUSION.format(i + 1))
                poem_open = inside_poem
                lg = None
            prose = row.get("prose")
            if not prose and lg is None:
                lg = element(group, "lg")
            if prose:
                lg = None
            stanza_open |= bool(row.get("stanza"))
            next_row = rows[j] if j < len(rows) else None
            end_stanza = stanza_open and (
                next_row is None
                or bool(next_row.get("stanza"))
                or bool(next_row.get("outside_poem"))
            )
            _row(
                root,
                group if prose else lg,
                row,
                stream,
                context + f"/row{j:02}",
                "he",
                "p" if prose else "l",
                end_stanza=end_stanza,
            )
            stanza_open &= not end_stanza
        if poem_open:
            scope(group, "poem")
        elif conclusion:
            scope(group, "prayer")
    return docs


def closing_documents(index, lang, data, maariv):
    _validate(data)
    maariv.find(
        ".//" + T + "edition"
    ).text = "Eve of Atonement evening service and closing hymns."
    spine = maariv.find(T + "text/" + T + "body/" + T + "div")
    stream = _ScanStream(data["printed_pages"], "closing")
    stream.last = 150 if lang == "he" else 151
    docs = {}
    for module in data["service"]:
        key = module["key"]
        path = ENDING + "/" + key
        root, div = _module(
            index,
            lang,
            path,
            module["title"][lang],
            "Documentary readings of printed pages 77–79.",
        )
        _cross_reference(spine, path, lang)
        _service(root, div, module, path, stream, lang)
        docs["evening_closing_" + key + ".xml"] = root
    if lang == "he":
        docs.update(_appendix(index, data, spine, stream))
    return docs
