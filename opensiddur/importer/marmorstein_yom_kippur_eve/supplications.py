"""Generate the paired Yaaleh and main verses, plus the older Hebrew verse order."""

import json
from hashlib import sha256

from opensiddur.importer.scan.authoring import XML, append_words, element

from .evening import MAARIV, _evening_words
from .minchah import PREFIX, T, _cross_reference, _module, _ScanStream
from .preparation import scope

BATCH_SUPPLICATIONS = "batches/arvit_supplications_s66_s79"
YAAL = MAARIV + "/yaaleh_tachanunenu"
VERSES = MAARIV + "/shomea_tefillah"
ALT = VERSES + "/early_print_order"
NOTE = VERSES + "/lower_band"
CANON = "prayer:shomea_tefillah"
POEM = "poem:yaaleh_tachanunenu"


def accepted_data(source):
    f = source / BATCH_SUPPLICATIONS / "resolved.json"
    if not f.is_file():
        return None
    payload = f.read_bytes()
    g = json.loads((f.parent / "checklist.json").read_bytes())
    if sha256(payload).hexdigest() != g["gates"]["adjudication"]["resolved_sha256"]:
        raise ValueError("Stale supplications adjudication")
    d = json.loads(payload)
    if d.get("status") != "adjudicated" or d.get("pending"):
        raise ValueError("Supplications adjudication incomplete")
    return d


def _role(parent, text, lang):
    if not text:
        return
    known = {
        "ח": ("reader", "חזן"),
        "ק": ("congregation", "קהל"),
        "חזן": ("reader", None),
        "ח׳": ("reader", "חזן"),
        "קהל": ("congregation", None),
        "ק׳": ("congregation", "קהל"),
        "(Reader)": ("reader", None),
        "Reader:": ("reader", None),
        "Congregation:": ("congregation", None),
    }
    role, expansion = known[text.removesuffix(".") if lang == "he" else text]
    note = element(
        parent,
        "note",
        type="description",
        ana="urn:x-opensiddur:instruction:role/" + role,
    )
    note.set(XML + "lang", lang)
    if expansion:
        choice = element(note, "choice")
        element(choice, "abbr", text)
        element(choice, "expan", expansion)
    else:
        append_words(note, text)
    append_words(parent, " ")


def _wording(parent, piece, lang):
    if piece.get("sic"):
        before, found, after = piece["text"].partition(piece["sic"])
        if not found:
            raise ValueError("Recorded printed typo missing")
        _evening_words(parent, before, lang)
        ch = element(parent, "choice")
        element(ch, "sic", found)
        element(ch, "corr", piece["corr"])
        _evening_words(parent, after, lang)
    else:
        _evening_words(parent, piece["text"], lang)


def _note(root, anchor, id_, lang="he", marker=None):
    anchor_node = element(anchor, "anchor")
    anchor_node.set(XML + "id", id_)
    standoff = root.find(T + "standOff")
    if standoff is None:
        standoff = element(root, "standOff", type="notes")
        root.insert(1, standoff)
    note = element(standoff, "note", type="commentary", target="#" + id_)
    note.set(XML + "lang", lang)
    if marker:
        # Keep the source siglum at its call point, while letting both final
        # formats number their consolidated commentary series in order.
        anchor_node.set("n", marker)
    return note


def _verses(dst, pieces, ref, context, lang, mark=None, *, adapted=False):
    """The verse bounds encompass all printed turns and physical page breaks."""
    destination = dst
    if ref:
        base = ref.rsplit("/", 1)[0]
        scope(dst, "chapter", PREFIX + context + "/" + base)
        scope(dst, "verse", PREFIX + context + "/" + ref)
    # Book/verse milestones are occurrence-level alignment; keep role notes
    # there, outside the biblical wording segment. Otherwise a Hebrew-only
    # role before the paired bound becomes a separate one-column fragment.
    if pieces[0].get("role"):
        _role(dst, pieces[0]["role"], lang)

    def words_segment():
        return (
            element(
                dst,
                "seg",
                type="paraphrase" if adapted else "quotation",
                source=PREFIX + "bible:" + ref,
            )
            if ref
            else dst
        )

    for i, piece in enumerate(pieces):
        if i == 0 or piece.get("role"):
            if i:
                element(dst, "lb")
                _role(dst, piece["role"], lang)
            destination = words_segment()
        else:
            append_words(destination, " ")
        if mark:
            mark(destination, piece["scan"])
        _wording(destination, piece, lang)
    if ref:
        scope(dst, "verse")
        scope(dst, "chapter")


def _verify(data):
    scans = set(range(66, 80))
    if set(map(int, data["printed_pages"])) != scans:
        raise ValueError("Incomplete scan range")
    if set(map(int, data["alternate"])) != set(range(66, 80, 2)):
        raise ValueError("Incomplete alternate print sequence")
    matches = set()
    for row in [*data["poem"], data["intro"], *data["main"]]:
        for lang in ("he", "en"):
            for item in row[lang]:
                scan = item["scan"]
                if scan % 2 != (lang == "en") or not item["text"]:
                    raise ValueError(f"Invalid source passage in {lang}: {row['key']}")
                matches.add(scan)
    if matches != scans:
        raise ValueError("Main witness is missing a physical scan")


def _poem(root, div, stream, data, lang):
    for row in data["poem"]:
        if row["kind"] == "commentary":
            continue
        pieces = row[lang]
        if not pieces:
            continue
        if row["key"] == "stanza_1":
            scope(div, "poem", PREFIX + POEM)
        if row["key"] == "ark_closed":
            scope(div, "poem")
        p = element(div, "p")
        scope(
            p,
            "rubric" if row["kind"] == "instruction" else "poem-part",
            PREFIX + YAAL + "/" + row["key"],
        )
        for piece in pieces:
            stream.mark(p, piece["scan"])
            if row["kind"] == "instruction":
                dest = element(p, "note", type="instruction")
                dest.set(XML + "lang", lang)
                _wording(dest, piece, lang)
                continue
            _role(p, piece.get("role"), lang)
            if lang == "he" and row["key"] == "stanza_1":
                annot = _note(root, p, "eve_yaaleh_source_note")
                for item in data["poem"][1]["he"]:
                    _wording(annot, item, lang)
            if lang == "he" and piece.get("text_lines"):
                for i, line in enumerate(piece["text_lines"]):
                    if i:
                        element(p, "lb")
                    _evening_words(p, line, lang)
            else:
                _wording(p, piece, lang)
        scope(p, "rubric" if row["kind"] == "instruction" else "poem-part")


def _alt_note(root, paragraph, scan, pieces):
    note = _note(
        root, paragraph, f"eve_shomea_lower_s{scan}", marker="*" if scan == 66 else None
    )
    for i, piece in enumerate(pieces):
        if i:
            append_words(note, " ")
        _verses(
            note,
            [piece],
            piece["ref"],
            f"{NOTE}/scan_{scan}/part_{i + 1:02d}",
            "he",
            adapted=piece["ref"] in {"isaiah/66/23", "psalms/5/8", "psalms/138/2"},
        )


def _principal(root, div, stream, data, lang):
    intro = data["intro"][lang][0]
    intro_p = element(div, "p")
    stream.mark(intro_p, intro["scan"])
    q = element(intro_p, "note", type="instruction")
    q.set(XML + "lang", lang)
    narration = intro["text"]
    if lang == "he" and "*)" in narration:
        before, after = narration.split("*)", 1)
        _evening_words(q, before, lang)
        # A paragraph-level call stays in the shared commentary counter.
        # Adjacent description fragments retain its exact reading position.
        _alt_note(root, intro_p, 66, data["alternate"]["66"])
        continuation = element(intro_p, "note", type="instruction")
        continuation.set(XML + "lang", lang)
        _evening_words(continuation, after, lang)
    else:
        _wording(q, intro, lang)
        if lang == "he":
            _alt_note(root, intro_p, 66, data["alternate"]["66"])
    scope(div, "prayer", PREFIX + CANON)
    for i, row in enumerate(data["main"]):
        items = row[lang]
        if not items:
            continue
        p = element(div, "p")
        scope(p, "prayer-part", PREFIX + VERSES + "/" + row["key"])
        ref = row["ref"]
        _verses(
            p,
            items,
            ref,
            f"{VERSES}/{row['key']}",
            "he" if lang == "he" else "en",
            stream.mark,
            adapted=row.get("adapted", False),
        )
        scope(p, "prayer-part")
        if lang != "he":
            continue
        scan = items[-1]["scan"]
        same_page_next = (
            i + 1 < len(data["main"]) and data["main"][i + 1]["he"][0]["scan"] == scan
        )
        if scan != 66 and not same_page_next:
            _alt_note(root, p, scan, data["alternate"][str(scan)])
    scope(div, "prayer")


def _alternative(root, div, data):
    stream = _ScanStream(data["printed_pages"], "shomea_alt")
    groups = []
    for s in sorted(data["alternate"], key=int):
        for piece in data["alternate"][s]:
            ref = piece["ref"]
            if ref and groups and ref == groups[-1][0]:
                groups[-1][1].append(piece)
            else:
                groups.append((ref, [piece]))
    for i, (ref, pieces) in enumerate(groups, 1):
        p = element(div, "p")
        _verses(
            p,
            pieces,
            ref,
            f"{ALT}/verse_{i:02d}",
            "he",
            stream.mark,
            adapted=ref in {"isaiah/66/23", "psalms/5/8", "psalms/138/2"},
        )


def supplication_documents(index, lang, data, maariv):
    _verify(data)
    titles = {
        "he": ("יַעֲלֶה תַּחֲנוּנֵינוּ", "שְׁמַע תְּפִלָּה"),
        "en": ("May our supplications ascend", "O Hearer of prayer"),
    }
    edition = maariv.find(".//" + T + "edition")
    edition.text = (
        "Eve of Atonement service through the opening supplications and "
        "responsive Scripture after the silent Amidah."
    )
    spine = maariv.find(T + "text/" + T + "body/" + T + "div")
    docs = {}
    stream = _ScanStream(data["printed_pages"], "supplications")
    for i, (urn, filename, renderer) in enumerate(
        (
            (YAAL, "evening_yaaleh_tachanunenu", _poem),
            (VERSES, "evening_shomea_tefillah", _principal),
        )
    ):
        root, div = _module(
            index, lang, urn, titles[lang][i], "Adjudicated documentary readings."
        )
        div.set("source", PREFIX + (CANON if urn == VERSES else POEM))
        renderer(root, div, stream, data, lang)
        docs[filename + ".xml"] = root
        _cross_reference(spine, urn, lang)
    if lang == "he":
        root, div = _module(
            index,
            lang,
            ALT,
            "שמע תפלה – סדר הדפוס הישן",
            "Continuous reading of the old printed Hebrew order, preserved in the original lower bands.",
        )
        div.set("source", PREFIX + CANON)
        _alternative(root, div, data)
        docs["evening_shomea_tefillah_early_print.xml"] = root
    return docs
