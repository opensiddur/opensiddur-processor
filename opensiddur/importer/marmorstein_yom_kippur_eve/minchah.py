"""Documentary Minchah and the reader's preparatory prayers, independently aligned."""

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
from .preparation import PREFIX, scope

BATCH_MINCHAH = "batches/minchah_s10_s31"
MINCHAH = "siddur:yom_kippur/eve/minchah"
PRELUDE = "siddur:yom_kippur/eve/reader_prayers"
REFRAIN = "prayer:al_chet/refrain"
FRANKFURT = MINCHAH + "/frankfurt_penalties"
AL_CHET = "prayer:al_chet"
EDITOR = "urn:x-opensiddur:contributor:opensiddur.org/codex"
ROLE_NAMES = {
    "ח׳": ("חזן", "reader"),
    "קו״ח": ("קהל וחזן", "congregation_and_reader"),
}
CONDITIONS = {
    "silent": ("recitation", "repetition", False),
    "repetition": ("recitation", "repetition", True),
    "frankfurt": ("rite", "frankfurt_am_main", True),
    "non_frankfurt": ("rite", "frankfurt_am_main", False),
    "documentary": ("paratext", "performance-rubrics", True),
    "expanded": ("paratext", "performance-rubrics", False),
}
VERSE = re.compile(r"^bible:([^/]+)/(\d+)/(\d+)$")
NAME = re.compile(
    r"(?<![\u05b0-\u05bd\u05bf\u05c1-\u05c2\u05c7\u05d0-\u05ea])"
    r"((?:[בלכשמו][\u05b0-\u05bd\u05bf\u05bc]*)?)(יְיָ|ייָ|יְּיָ|אֲדֹנָי)"
    r"(?![\u05b0-\u05bd\u05bf\u05c1-\u05c2\u05c7\u05d0-\u05ea])"
)
J = "{http://jewishliturgy.org/ns/jlptei/2}"
T = f"{{{TEI}}}"
HINENI = "prayer:hineni_the_prayer_of_the_shaliach_tsibur"
ASHAMNU_EN_STARTS = (
    "we have been faithless",
    "we have robbed",
    "we have spoken evil",
    "we have perverted",
    "and offended",
    "we have been presumptuous",
    "we have done violence",
    "we have dealt falsely",
    "we have given evil advice",
    "we have lied",
    "we have mocked",
    "we have rebelled",
    "we have abhorred",
    "we have been stubborn",
    "we have been perverse",
    "we have transgressed",
    "we have been hostile",
    "we have been stiff-necked",
    "we have been evil",
    "we have been corrupt",
    "we have committed abominations",
    "we have both gone astray",
    "and led astray",
)
HINENI_STARTS = {
    "he": ("עַל כֵּן אֲבַקֶּשְׁךָ", "וְנָא אַל תַּפְשִׁיעֵם", "וִיהִי נָא דִגְלֵנוּ"),
    "en": (
        "Therefore I implore Thee",
        "Hold them not guilty",
        "Let our banner before Thee",
    ),
}
# Source phrases delimit the biblical quotation independently of the prose paragraph.
QUOTATIONS = {
    "sarnu": (
        ("nehemiah/9/33", ("וְאַתָּה צַדִּיק", None), ("But Thou art righteous", None)),
    ),
    "capital_penalties": (
        ("deuteronomy/29/28", ("הַנִּסְתָּרֹת", None), ("The secret things", None)),
    ),
    "capital_penalties_continued": (
        ("deuteronomy/29/28", (None, " כִּי אַתָּה"), (None, " For Thou")),
    ),
    "elohai_netzor": (
        (
            "psalms/60/7",
            ("לְמַֽעַן יֵחָלְצוּן", " יִהְיוּ לְרָצוֹן"),
            ("so that those who love", " May the words"),
        ),
        (
            "psalms/19/15",
            ("יִהְיוּ לְרָצוֹן", " עֹשֶׂה שָׁלוֹם"),
            ("May the words", " May He who makes"),
        ),
    ),
    "yehi_ratzon": (("malachi/3/4", ("וְעָרְבָה", None), ("And pleasant unto", None)),),
    "el_melekh_neeman_shaddai": (
        ("psalms/19/15", ("יִהְיוּ לְרָצוֹן", " אָמֵן"), ("May the words", ", Amen")),
        ("exodus/19/19", ("וַיְהִי קוֹל", " אָמֵן"), ("‘And the sound", " Amen")),
    ),
}


def _module(index, lang, structural_id, heading, label):
    root = deepcopy(index)
    header = root.find(T + "teiHeader")
    title = header.find(".//" + T + "titleStmt/" + T + "title")
    title.text = heading
    title.set(XML + "lang", lang)
    header.find(".//" + T + "edition").text = label
    publication = header.find(".//" + T + "publicationStmt/" + T + "idno")
    publication.text = PREFIX + structural_id + "@" + PROJECTS[lang]
    desc = header.find(".//" + T + "sourceDesc")
    desc.clear()
    bibl = element(desc, "bibl")
    element(bibl, "ptr", target=f"/{PROJECTS[lang]}/index#eve_source_bibl")
    root.remove(root.find(T + "text"))
    div = element(
        element(element(root, "text"), "body"), "div", corresp=PREFIX + structural_id
    )
    return root, div


def _quote(
    parent, ref, callback, *, chapter_corresp=None, verse_corresp=None, source_ref=None
):
    match = VERSE.fullmatch(ref)
    if not match:
        raise ValueError(f"Invalid verse {ref!r}")
    book, chapter, _ = match.groups()
    if chapter_corresp:
        scope(parent, "chapter", PREFIX + chapter_corresp)
    scope(parent, "verse", PREFIX + (verse_corresp or ref))
    q = element(parent, "seg", type="quotation", source=PREFIX + (source_ref or ref))
    callback(q)
    scope(parent, "verse")
    if chapter_corresp:
        scope(parent, "chapter")


def _hebrew(node, words):
    end = 0
    for m in NAME.finditer(words):
        append_words(node, words[end : m.start()] + m[1])
        element(node, "j:divineName", m[2])
        end = m.end()
    append_words(node, words[end:])


def _words(node, words, lang):
    if lang == "he":
        _write_hebrew_choices(node, words)
    elif lang == "en" and "Wis compassion" in words:
        before, after = words.split("Wis compassion", 1)
        mixed_words(node, before)
        ch = element(node, "choice")
        element(ch, "sic", "Wis")
        element(ch, "corr", "His")
        mixed_words(node, " compassion" + after)
    else:
        mixed_words(node, words) if lang == "en" else append_words(node, words)


def _write_hebrew_choices(node, words, *, variants=True):
    # Printed variants are documentary annotations, not recited words.
    if variants:
        m = re.search(r" \(נ״א (וַעֲרִירוּת|מְנַשֶּׁה)\)", words)
        if m:
            _write_hebrew_choices(node, words[: m.start()], variants=False)
            gate = "eve_reading_" + ("arirut" if m[1] == "וַעֲרִירוּת" else "menasseh")
            _open_condition(node, "documentary", gate)
            element(node, "seg", m[0], type="variant")
            element(node, "j:endConditional", target="#" + gate)
            _write_hebrew_choices(node, words[m.end() :], variants=False)
            return
    abbreviations = {
        "שֶׁ״חַ": "שֶׁאָֽנוּ חַיָּבִים",
        "שֶׁ״חַ": "שֶׁאָֽנוּ חַיָּבִים",
        "עַ׳חֵ": "עַל חֵטְא",
    }
    pattern = "(" + "|".join(map(re.escape, abbreviations)) + ")"
    for i, part in enumerate(re.split(pattern, words)):
        if i % 2:
            choice = element(node, "choice")
            element(choice, "abbr", part)
            element(choice, "expan", abbreviations[part])
        else:
            _hebrew(node, part)


class _ScanStream:
    def __init__(self, pages, name):
        self.pages = pages
        self.name = name
        self.last = None

    def mark(self, parent, n):
        if self.last == n:
            return
        label = self.pages[str(n)]
        marker = element(parent, "pb", n=label, facs=page_image_url(IDENTIFIER, n - 1))
        marker.set(XML + "id", f"eve_{self.name}_s{n}")
        self.last = n


def _print_instructions(dst, row, lang, stream):
    pieces = row[lang]
    if not pieces:
        return
    for piece in pieces:
        marklang = piece["lang"]
        subtype = "description" if row["kind"] == "description" else "instruction"
        note = element(dst, "note", type=subtype)
        note.set(XML + "lang", marklang)
        scope(note, "rubric", PREFIX + row["urn"])
        stream.mark(note, piece["scan"])
        _words(note, piece["text"], marklang)
        scope(note, "rubric")


def _mark_role(dst, row, lang):
    words = row.get("role_" + lang)
    if isinstance(words, list):
        raise ValueError("Role labels must be resolved source strings")
    if not words:
        return
    note = element(dst, "note", type="description")
    note.set(XML + "lang", lang)
    label, identity = ROLE_NAMES.get(
        words,
        (
            words,
            "congregation_and_reader" if words.startswith("Congregation") else "reader",
        ),
    )
    note.set("corresp", "urn:x-opensiddur:instruction:role/" + identity)
    if lang == "he":
        c = element(note, "choice")
        element(c, "abbr", words)
        element(c, "expan", label)
    else:
        note.text = words


def _open_condition(div, cond, ident):
    structure, key, value = CONDITIONS[cond]
    c = element(div, "j:conditional")
    c.set(XML + "id", ident)
    field = element(element(c, "fs", type="opensiddur:" + structure), "f")
    field.set("name", key)
    element(field, "binary", value="true" if value else "false")


def _cite(root, ref, anchor, label, lang):
    standoff = root.find(T + "standOff")
    if standoff is None:
        standoff = element(root, "standOff", type="notes")
        root.insert(1, standoff)
    note = element(standoff, "note", type="citation", target="#" + anchor)
    note.set(XML + "lang", lang)
    element(note, "ref", label, target=PREFIX + ref)


def _cross_reference(parent, urn, lang=None):
    target = PREFIX + urn + (("@" + PROJECTS[lang]) if lang else "")
    element(parent, "j:transclude", type="external", target=target)


def _render_row(section, root, row, lang, stream, ident):
    key = row["key"]
    if key == "ordinary_penalties_6":
        _cross_reference(section, REFRAIN, lang)
        return
    if key in (
        "frankfurt_reference",
        "frankfurt_penalties_title",
        "frankfurt_penalties_7",
    ):
        gate = "eve_diplomatic_" + key
        _open_condition(section, "documentary", gate)
        if row[lang]:
            # Keep each documentary direction as its own block, even
            # without the aligned English column.
            block = element(section, "p")
            block.set(XML + "id", row["key"])
            _print_instructions(block, row, lang, stream)
        element(section, "j:endConditional", target="#" + gate)
        if key == "frankfurt_penalties_7":
            gate = "eve_expanded_" + key
            _open_condition(section, "expanded", gate)
            _cross_reference(section, REFRAIN, lang)
            element(section, "j:endConditional", target="#" + gate)
        return
    if row["kind"] == "head":
        return
    if row["kind"] in ("instruction", "description", "cue_direction"):
        _print_instructions(section, row, lang, stream)
        return
    parts = row[lang]
    if not parts:
        return
    p = element(section, "p")
    p.set(XML + "id", row["key"])
    _mark_role(p, row, lang)

    def place_psalm_title_citation(node):
        anchor = "psalm_145_citation"
        element(node, "anchor").set(XML + "id", anchor)
        _cite(
            root,
            "bible:psalms/145",
            anchor,
            "קמה" if lang == "he" else "Psalm 145.",
            lang,
        )

    def insert(node):
        if key == "ashamnu":
            (frag,) = parts
            stream.mark(node, frag["scan"])
            words = frag["text"]
            if lang == "he":
                units = re.findall(r"[^.]+\.", words)
            else:
                offsets = [
                    0,
                    *[words.index(start) for start in ASHAMNU_EN_STARTS],
                    len(words),
                ]
                units = [words[a:b] for a, b in zip(offsets, offsets[1:])]
            assert len(units) == 24 and "".join(units) == words
            for n, unit in enumerate(units, 1):
                scope(node, "stanza", PREFIX + f"prayer:ashamnu/{n}")
                _words(node, unit, lang)
                scope(node, "stanza")
            return
        change_urn = {
            "gevurot": ("מְכַלְכֵּל", "Sustaining life", "gevurot/mekhalkel_chayyim"),
            "mi_khamokha": (
                "וְנֶאֱמָן",
                "And Thou art faithful",
                "gevurot/mechayyeh_hametim",
            ),
            "besefer": ("בָּרוּךְ אַתָּה", "Blessed art Thou", "oseh_hashalom"),
            "qedushah_ledor_vador": (
                "בָּרוּךְ אַתָּה",
                "Blessed art Thou",
                "qedushat_hashem/hamelekh_haqadosh",
            ),
        }.get(key)
        if change_urn:
            (frag,) = parts
            stream.mark(node, frag["scan"])
            words = frag["text"]
            a = words.index(change_urn[0 if lang == "he" else 1])
            _words(node, words[:a], lang)
            scope(node, "prayer-part")
            scope(node, "prayer-part", PREFIX + "prayer:amidah/" + change_urn[2])
            _words(node, words[a:], lang)
            return
        if key == "hineni":
            assert len(parts) == 1
            frag = parts[0]
            stream.mark(node, frag["scan"])
            words = frag["text"]
            bounds = [
                0,
                *[words.index(start) for start in HINENI_STARTS[lang]],
                len(words),
            ]
            for n, (a, b) in enumerate(zip(bounds, bounds[1:]), 1):
                scope(node, "prayer-part", PREFIX + HINENI + f"/{n}")
                _words(node, words[a:b], lang)
                scope(node, "prayer-part")
            return
        if key in QUOTATIONS:
            words = " ".join(part["text"] for part in parts)
            offsets = [0]
            for part in parts[:-1]:
                offsets.append(offsets[-1] + len(part["text"]) + 1)

            def fragment(dst, a, b):
                for i, offset in enumerate(offsets):
                    end = offsets[i + 1] if i + 1 < len(offsets) else len(words)
                    if max(a, offset) < min(b, end):
                        stream.mark(dst, parts[i]["scan"])
                        _words(dst, words[max(a, offset) : min(b, end)], lang)

            pos = 0
            for ref, he, en in QUOTATIONS[key]:
                start, stop = he if lang == "he" else en
                a = words.index(start, pos) if start else pos
                b = words.index(stop, a) if stop else len(words)
                fragment(node, pos, a)
                urn = row["urn"]
                chapter = urn + "/quotation/" + ref.rsplit("/", 1)[0]
                verse = (
                    urn + "/quotation/" + ref
                    if key.startswith("capital_penalties")
                    else None
                )
                source = None
                if key == "el_melekh_neeman_shaddai":
                    if ref == "psalms/19/15":
                        chapter = urn + "/quotations/yihyu"
                        verse = chapter + "/15"
                    elif ref == "exodus/19/19":
                        chapter = urn + "/quotations/vayehi_qol"
                        verse = chapter + "/19/vayehi_qol"
                        source = "bible:exodus/19/19/vayehi_qol"
                _quote(
                    node,
                    "bible:" + ref,
                    lambda q, a=a, b=b: fragment(q, a, b),
                    chapter_corresp=chapter,
                    verse_corresp=verse,
                    source_ref=source,
                )
                pos = b
            fragment(node, pos, len(words))
            return
        for i, frag in enumerate(parts):
            if i:
                append_words(node, " ")
            stream.mark(node, frag["scan"])
            if row.get("citation") and i == 0:
                if lang == "en":
                    element(node, "hi", frag["text"], rend="italic")
                    place_psalm_title_citation(node)
                else:
                    title, separator, remainder = frag["text"].partition(".")
                    assert separator
                    _words(node, title + separator, lang)
                    place_psalm_title_citation(node)
                    _words(node, remainder, lang)
            else:
                _words(node, frag["text"], lang)

    urn = row["urn"]
    if VERSE.fullmatch(urn):
        chapter = urn.rsplit("/", 1)[0]
        _quote(
            p,
            urn,
            insert,
            chapter_corresp=(
                ident + "/quotation/" + chapter.removeprefix("bible:")
                if not chapter.endswith("/145")
                else None
            ),
        )
    elif key == "hineni":
        insert(p)
    else:
        scope(p, "stanza" if row["kind"] == "line" else "prayer-part", PREFIX + urn)
        if row.get("source") and row["key"] not in (
            "qedushah_barukh_kevod",
            "adonai_sefatai",
        ):
            _quote(
                p,
                row["source"],
                insert,
                chapter_corresp=urn
                + "/quotation/"
                + row["source"].rsplit("/", 1)[0].removeprefix("bible:"),
            )
        elif row.get("source"):
            insert(element(p, "seg", source=PREFIX + row["source"], type="quotation"))
        elif row.get("refrain"):
            insert(element(p, "seg", source=PREFIX + REFRAIN, type="refrain"))
        else:
            insert(p)
        scope(p, "stanza" if row["kind"] == "line" else "prayer-part")


def _build_section(index, rows, lang, pages, ident, heading, *, source_heading):
    root, div = _module(
        index,
        lang,
        ident,
        heading,
        "Documentary transcription from adjudicated scan readings.",
    )
    head = element(div, "head", heading)
    if not source_heading:
        head.set("resp", EDITOR)
    stream = _ScanStream(pages, ident.rsplit("/", 1)[-1])
    if ident == MINCHAH:
        sections = {
            "ashrei": element(div, "div", corresp=PREFIX + "prayer:ashrei"),
        }
        # Keep the source direction adjacent to Ashrei but outside reusable psalm text.
        rows_by_kind = [
            (
                "ashrei",
                [
                    x
                    for x in rows
                    if x["group"] == "ashrei" and x["kind"] != "instruction"
                ],
            ),
            (
                "half_kaddish_direction",
                [x for x in rows if x["key"] == "half_kaddish_direction"],
            ),
            ("amidah", [x for x in rows if x["group"] == "amidah"]),
            (
                "viddui",
                [
                    x
                    for x in rows
                    if x["group"] in ("viddui", "al_chet")
                    and not x["key"].startswith("frankfurt_penalties_")
                ],
            ),
            (
                "closing",
                [
                    x
                    for x in rows
                    if x["group"] == "closing" and x["kind"] != "instruction"
                ],
            ),
            (
                "repetition_direction",
                [x for x in rows if x["key"] == "repetition_direction"],
            ),
        ]
    else:
        sections = {}
        rows_by_kind = [("reader_prelude", rows)]
    for group, entries in rows_by_kind:
        if not entries:
            continue
        section = sections.get(group)
        if section is None:
            if group in ("amidah", "viddui", "closing"):
                section = element(div, "div", corresp=PREFIX + MINCHAH + "/" + group)
            else:
                section = div
        # Record the operative facsimile when a reusable range starts on a
        # leaf that also contains preceding text. Full-book export deduplicates.
        if group in ("amidah", "viddui", "closing"):
            stream.last = None
            stream.name = ident.rsplit("/", 1)[-1] + "_" + group
        active, token = None, None
        hineni = None
        prelude_block = None
        al_chet_active = False
        for row in entries:
            if row["key"] == "frankfurt_reference":
                # Keep the folio before either recitation path, outside the
                # suppressed documentary navigation direction.
                for part in row[lang]:
                    stream.mark(section, part["scan"])
            if row["group"] == "al_chet" and not al_chet_active:
                scope(section, "prayer", PREFIX + AL_CHET)
                al_chet_active = True
            elif row["group"] != "al_chet" and al_chet_active:
                scope(section, "prayer")
                al_chet_active = False
            cond = row.get("condition")
            if cond != active:
                if active is not None:
                    element(section, "j:endConditional", target="#" + token)
                active = cond
                if cond is not None:
                    token = f"eve_gate_{row['key']}"
                    _open_condition(section, cond, token)
            if row["key"] == "capital_penalties":
                _place_frankfurt(section, lang, "expanded")
            if row["key"] == "psalm_145_1":
                scope(section, "chapter", PREFIX + "bible:psalms/145")
            if row["key"] == "hineni":
                hineni = element(section, "div", corresp=PREFIX + HINENI)
            if group == "reader_prelude" and row["key"] in (
                "reader_heading",
                "four_verses_direction",
            ):
                prelude_block = element(section, "div")
            target = (
                hineni
                if row["key"] in ("hineni", "hineni_continuation")
                else (prelude_block if prelude_block is not None else section)
            )
            _render_row(target, root, row, lang, stream, ident)
            if row["key"] == "capital_penalties":
                _place_frankfurt(section, lang, "documentary")
            if row["key"] == "psalm_145_21":
                scope(section, "chapter")
        if active is not None:
            element(section, "j:endConditional", target="#" + token)
    return root


def _place_frankfurt(section, lang, profile):
    # In the documentary witness the lower band is read after the upper
    # page block. The recitation path inserts it before the shared penalties.
    profile_id = "eve_frankfurt_" + profile
    rite_id = profile_id + "_rite"
    _open_condition(section, profile, profile_id)
    _open_condition(section, "frankfurt", rite_id)
    _cross_reference(section, FRANKFURT, lang)
    element(section, "j:endConditional", target="#" + rite_id)
    element(section, "j:endConditional", target="#" + profile_id)


def minchah_documents(index, lang, data):
    rows = data["rows"]
    pages = data["printed_pages"]
    headings = data["headings"][lang]
    services = [
        (
            MINCHAH,
            "minchah.xml",
            [x for x in rows if x["group"] != "reader_prelude"],
            headings[0],
            False,
        ),
        (
            PRELUDE,
            "reader_prayers.xml",
            [x for x in rows if x["group"] == "reader_prelude"],
            headings[1],
            True,
        ),
    ]
    body = index.find(T + "text/" + T + "body/" + T + "div")
    docs = {}
    for ident, filename, section, title, is_printed in services:
        docs[filename] = _build_section(
            index, section, lang, pages, ident, title, source_heading=is_printed
        )
        _cross_reference(body, ident, lang)
    (refrain,) = [r for r in rows if r["key"] == "ordinary_penalties_6"]
    refrain_doc, div = _module(
        index,
        lang,
        REFRAIN,
        "Refrain in the confession",
        "Complete printed refrain on physical scan 26 (Hebrew) or 27 (English).",
    )
    p = element(div, "p")
    stream = _ScanStream(pages, "penalty_refrain")
    for frag in refrain[lang]:
        stream.mark(p, frag["scan"])
        _words(p, frag["text"], lang)
    docs["penalty_refrain.xml"] = refrain_doc
    frankfurt, div = _module(
        index,
        lang,
        FRANKFURT,
        "Frankfurt confession order",
        "Lower alternative band of printed page 14.",
    )
    # This same-folio inset is entered after the parent has emitted its
    # physical page break, so a reusable section cannot invent a change.
    stream = _ScanStream(pages, "frankfurt_penalties")
    stream.last = 26 if lang == "he" else 27
    for row in rows:
        if row["key"].startswith("frankfurt_penalties_"):
            _render_row(div, frankfurt, row, lang, stream, FRANKFURT)
    docs["frankfurt_penalties.xml"] = frankfurt
    return docs
