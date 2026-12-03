"""Generate the documentary Royal Crown and the separate final Kaddish leaf."""

import json
import re
from hashlib import sha256

from opensiddur.importer.scan.authoring import XML, append_words, element

from .arvit_amidah import _end, _open
from .closing import ENDING, _row
from .evening import _evening_words
from .minchah import PREFIX, T, _cross_reference, _module, _ScanStream
from .preparation import scope
from .selichot_poems import _flow, _footnote

BATCH = "batches/crown_s176_s216"
CROWN = ENDING + "/keter_malkhut"
POEM = "poem:keter_malkhut_gabirol"
KADDISH = ENDING + "/appendix_kaddish"


def accepted_data(source):
    path = source / BATCH / "resolved.json"
    if not path.is_file():
        return None
    raw = path.read_bytes()
    gates = json.loads(path.with_name("checklist.json").read_bytes())["gates"]
    if sha256(raw).hexdigest() != gates["adjudication"]["resolved_sha256"]:
        raise ValueError("Stale Royal Crown adjudication")
    data = json.loads(raw)
    if data.get("status") != "adjudicated" or data.get("pending"):
        raise ValueError("Royal Crown source adjudication incomplete")
    return data


def _validate(data):
    for lang, start in (("he", 176), ("en", 177)):
        scans = [z["scan"] for row in data["rows"] for z in row[lang]]
        if list(dict.fromkeys(scans)) != list(range(start, 216, 2)) or scans != sorted(
            scans
        ):
            raise ValueError(f"Missing or disordered Royal Crown leaves in {lang}")
    if not data["kaddish"] or any(
        p["scan"] != 216 for row in data["kaddish"] for p in row["he"]
    ):
        raise ValueError("The final Kaddish must be its own unnumbered Hebrew leaf")


class _CrownStream(_ScanStream):
    def mark(self, parent, n):
        if n != 216:
            return super().mark(parent, n)
        if self.last != n:
            # This leaf has no printed folio. Do not substitute a scan number.
            from opensiddur.importer.marmorstein_yom_kippur_eve import IDENTIFIER
            from opensiddur.importer.scan.pages import page_image_url

            element(parent, "pb", facs=page_image_url(IDENTIFIER, n - 1)).set(
                XML + "id", "eve_crown_s216"
            )
            self.last = n


def _attach_text(root, parent, pieces, stream, path, lang):
    """Keep the printed note at its word without inventing words in the other edition."""
    chunk = []
    for i, original in enumerate(pieces):
        piece = dict(original)
        notes = piece.pop("notes", [])
        variant = piece.pop("variant", None)
        if variant:
            if chunk:
                _flow(
                    root, parent, chunk, stream, path + f"/before_variant{i:02}", lang
                )
                chunk = []
            ident = path.replace(":", "_").replace("/", "_") + f"_variant_{i}"
            _open(
                parent,
                "variant/urn:x-opensiddur:condition:" + variant,
                ident,
                None,
                lang,
            )
            parent[-1].set("type", "marked")
            _attach_text(
                root,
                parent,
                [dict(piece, notes=notes)],
                stream,
                path + f"/variant{i:02}",
                lang,
            )
            _end(parent, ident)
            continue
        if piece.pop("join_before", False):
            if chunk:
                _flow(root, parent, chunk, stream, path + f"/run{i:02}", lang)
                chunk = []
            stream.mark(parent, piece["scan"])
            if not notes:
                _evening_words(parent, piece["text"], lang)
                if i + 1 < len(pieces):
                    append_words(parent, " ")
                continue
            match = re.match(r"\S+", piece["text"])
            if not match:
                raise ValueError("The continued English word is missing")
            boundary = match.end()
            _evening_words(parent, piece["text"][:boundary], lang)
            piece["text"] = piece["text"][boundary:]
            for note in notes:
                if "anchor_end" in note:
                    note["anchor_end"] -= boundary
        if not notes:
            chunk.append(piece)
            continue
        if chunk:
            _flow(root, parent, chunk, stream, path + f"/run{i:02}", lang)
            append_words(parent, " ")
            chunk = []
        text = piece["text"]
        at = 0
        for j, note in enumerate(notes):
            end = note.get("anchor_end", len(text))
            if not at <= end <= len(text):
                raise ValueError(
                    "A Crown annotation is detached from its printed marker"
                )
            if end != at:
                _flow(
                    root,
                    parent,
                    [dict(piece, text=text[at:end])],
                    stream,
                    path + f"/run{i:02}_{j:02}",
                    lang,
                )
            else:
                stream.mark(parent, piece["scan"])
            _footnote(
                root,
                parent,
                note,
                path.replace(":", "_").replace("/", "_") + f"_note_{i}_{j}",
            )
            at = end
        if at < len(text):
            chunk.append(dict(piece, text=text[at:]))
        if i + 1 < len(pieces) and not chunk:
            append_words(parent, " ")
    if chunk:
        _flow(root, parent, chunk, stream, path + "/end", lang)


def _rabbinic_insertion(parent, row):
    gate = "eve_final_rabbinic_kaddish"
    feature = "variant/urn:x-opensiddur:condition:prayer:kaddish/derabbanan/include_al_yisrael"
    _open(parent, feature, gate, "After Torah study (Kaddish de-Rabbanan):", "en")
    p = element(
        parent,
        "p",
        corresp=PREFIX + KADDISH + "/rabbinic_insertion",
        source=PREFIX + "prayer:kaddish/derabbanan/al_yisrael",
    )
    p.set(XML + "lang", "arc")
    options = ("optional_congregation", "optional_earth")
    parts = re.split(r"(\([^()]+\))", row["he"][0]["text"])
    if len(parts) != 5:
        raise ValueError("Unexpected parentheticals in the final rabbinic Kaddish")
    for i, part in enumerate(parts):
        if i % 2:
            option = options[i // 2]
            condition = (
                "variant/urn:x-opensiddur:condition:prayer:kaddish/derabbanan/al_yisrael/"
                + option
            )
            ident = "eve_kaddish_" + option
            _open(p, condition, ident, None, "arc")
            p[-1].set("type", "marked")
            _evening_words(p, part[1:-1], "he")
            _end(p, ident)
        else:
            _evening_words(p, part, "he")
    _end(parent, gate)


def crown_documents(index, lang, data, maariv):
    _validate(data)
    spine = maariv.find(T + "text/" + T + "body/" + T + "div")
    maariv.find(
        ".//" + T + "edition"
    ).text = "Documentary Eve of Atonement service and appendices."
    stream = _CrownStream(data["printed_pages"], "crown")
    root, div = _module(
        index,
        lang,
        CROWN,
        data["title"][lang],
        "Documentary Keter Malkhut, printed pages 98–117.",
    )
    _cross_reference(spine, CROWN, lang)
    head = element(div, "head")
    stream.mark(head, 176 if lang == "he" else 177)
    _evening_words(head, data["title"][lang], lang)
    byline = element(div, "p")
    _evening_words(byline, data["byline"][lang], lang)
    title_stmt = root.find(".//" + T + "titleStmt")
    author = element(
        title_stmt,
        "author",
        "שלמה בן יהודה אבן גבירול" if lang == "he" else "Solomon Ibn Gabirol",
    )
    title_stmt.remove(author)
    title_stmt.insert(1, author)
    scope(div, "poem", PREFIX + POEM)
    lg = None
    p = None
    excerpt = False
    for i, row in enumerate(data["rows"], 1):
        pieces = row[lang]
        if not pieces:
            continue
        path = CROWN + f"/stanza_{i:02}"
        verse = row.get("verse")
        change_excerpt = row.get("excerpt_open") or row.get("excerpt_close")
        if change_excerpt:
            if row.get("excerpt_open"):
                scope(div, "excerpt", PREFIX + "prayer:the_confession_gabirol")
                excerpt = True
            elif excerpt:
                scope(div, "excerpt")
                excerpt = False
            p = None
        if verse:
            if lg is None:
                lg = element(div, "lg")
            p = element(lg, "l")
        elif p is None or lg is not None or pieces[0].get("paragraph_start", True):
            p = element(div, "p")
            lg = None
        else:
            append_words(p, " ")
        scope(p, "stanza", PREFIX + path)
        start = 0
        for j, piece in enumerate(pieces[1:], 1):
            if not verse and piece.get("paragraph_start"):
                _attach_text(root, p, pieces[start:j], stream, path + f"/p{j:02}", lang)
                p = element(div, "p")
                start = j
        _attach_text(root, p, pieces[start:], stream, path, lang)
        scope(p, "stanza")
    if excerpt:
        scope(div, "excerpt")
    scope(div, "poem")
    docs = {"evening_appendix_keter_malkhut.xml": root}
    if lang == "he":
        root, div = _module(
            index,
            lang,
            KADDISH,
            data["kaddish_title"],
            "The final unnumbered Kaddish leaf.",
        )
        _cross_reference(spine, KADDISH, lang)
        head = element(div, "head")
        stream.mark(head, 216)
        _evening_words(head, data["kaddish_title"], lang)
        rows = data["kaddish"]
        (insertion,) = (row for row in rows if row.get("rabbinic_insertion"))
        for j, row in enumerate(rows, 1):
            if j == 3:
                scope(div, "prayer", PREFIX + "prayer:kaddish/yatom")
            if j == 8:
                # The last three source rows record the detached directions and text.
                # They remain in the source evidence, not in the recitation sequence.
                scope(div, "prayer")
                break
            if row.get("insertion_mark"):
                _rabbinic_insertion(div, insertion)
            _row(root, div, row, stream, KADDISH + f"/row{j:02}", lang, "p", align=True)
        docs["evening_appendix_kaddish.xml"] = root
    return docs
