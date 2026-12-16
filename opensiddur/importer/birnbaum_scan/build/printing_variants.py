"""Printings of one text that differ in spelling, pointing or punctuation.

Birnbaum sometimes prints a text again with a word spelled plene where its home spells it
defectively, a meteg more or less, or a comma for a period. These are one text (Efraim,
2026-12-16): the reprinting is folded into its home like any other (:mod:`.second_printings`),
and each difference becomes a wording choice in the home, a `tei:choice` of `j:option`s
selected by `opensiddur:variant` conditions. The home's own reading is the first option and
the registry's default (`"default": true` in `specs/urn_registry/condition.jsonl`), so it
stands wherever nothing is declared; each place that printed the other reading declares it
before its transclusion, so the book reads as printed.

A difference in Unicode encoding only (a holam written U+05BA, marks in another order) or in
the kind of dash is not a reading, and the home's encoding stands.
"""

import re
from dataclasses import dataclass

from .common import PRAYER

CONDITION = "urn:x-opensiddur:condition:"

BIMEI = PRAYER + "al_hanissim/chanukah/bimei"
AL_HANISSIM = PRAYER + "al_hanissim/chanukah/al_hanissim"
MODIM_DERABBANAN = PRAYER + "amidah/hodaah/modim_derabbanan"
ELOHAI_NETZOR = PRAYER + "amidah/elohai_netzor/text"
MIMEQOMEKHA = PRAYER + "amidah/mimeqomekha_malkenu_tofia"
PSALM_67 = PRAYER + "sefirat_haomer/psalm_67"


@dataclass(frozen=True)
class Wording:
    """One place in a home where printings differ: the home's word and the other's."""

    lang: str
    home_text: str
    home_name: str
    other_text: str
    other_name: str
    count: int = 1


def _meteg(lang, pairs, with_first):
    """Words differing only by a meteg, all chosen by one pair of conditions."""
    names = ("with_meteg", "without_meteg")
    home, other = names if with_first else names[::-1]
    return [
        Wording(lang, a, home, b, other, count)
        for a, b, count in ((p + (1,)) if len(p) == 2 else p for p in pairs)
    ]


WORDINGS = {
    BIMEI: [
        Wording("he", "חַשְׁמוֹנַאי", "chashmonai", "חַשְׁמוֹנַי", "chashmonay"),
        Wording("he", "טְהוֹרִים.", "tehorim_period", "טְהוֹרִים,", "tehorim_comma"),
        Wording("en", "Temple", "temple_capital", "temple", "temple_lowercase"),
        Wording("en", "designated", "designated", "appointed", "appointed"),
        Wording("en", "Ḥanukkah", "hanukkah_dotted_h", "Hanukkah", "hanukkah_plain_h"),
    ],
    AL_HANISSIM: [
        Wording("he", "בַּזְּמַן", "bazzeman", "בִּזְמַן", "bizman"),
    ],
    MODIM_DERABBANAN: [
        Wording("he", "אֲבוֹתֵֽינוּ.", "avoteinu_period", "אֲבוֹתֵֽינוּ,", "avoteinu_comma"),
        Wording("he", "בְּרֵאשִׁית.", "bereshit_period", "בְּרֵאשִׁית,", "bereshit_comma"),
        Wording("he", "לִשְׁמֹר", "lishmor_defective", "לִשְׁמוֹר", "lishmor_plene"),
        Wording("he", "וּלְעָבְדְּךָ", "ulovdekha_dagesh", "וּלְעָבְדְךָ", "ulovdekha_no_dagesh"),
    ],
    ELOHAI_NETZOR: [
        Wording("he", "נְצֹר", "netzor_defective", "נְצוֹר", "netzor_plene"),
        Wording("he", "מִרְמָה,", "mirmah_comma", "מִרְמָה;", "mirmah_semicolon"),
        Wording("he", "וְכָל", "vekhol_qamatz", "וְכֹל", "vekhol_cholam"),
        Wording("he", "יִשְׂרָאֵל,", "yisrael_comma", "יִשְׂרָאֵל;", "yisrael_semicolon"),
        Wording("en", "me,", "me_comma", "me", "me_no_comma"),
        Wording("en", "Israel.", "israel_period", "Israel,", "israel_comma"),
    ],
    MIMEQOMEKHA: [
        *_meteg(
            "he",
            [
                ("מַלְכֵּנוּ", "מַלְכֵּֽנוּ"),
                ("תוֹפִיעַ", "תוֹפִֽיעַ"),
                ("עָלֵינוּ", "עָלֵֽינוּ"),
                ("אֲנַחְנוּ", "אֲנַֽחְנוּ"),
                ("בְּיָמֵינוּ", "בְּיָמֵֽינוּ"),
                ("יְרוּשָׁלַיִם", "יְרוּשָׁלַֽיִם"),
                ("וּלְנֵצַח", "וּלְנֵֽצַח"),
                ("וְעֵינֵינוּ", "וְעֵינֵֽינוּ"),
                ("תִרְאֶינָה", "תִרְאֶֽינָה"),
                ("מַלְכוּתֶךָ", "מַלְכוּתֶֽךָ"),
                ("עֻזֶּךָ", "עֻזֶּֽךָ"),
                ("מְשִׁיחַ", "מְשִֽׁיחַ"),
                ("צִדְקֶךָ", "צִדְקֶֽךָ"),
            ],
            with_first=False,
        ),
        Wording("he", "תִּשְׁכּוֹן", "tishkon_plene", "תִּשְׁכֹּן", "tishkon_defective"),
        Wording("he", "נְצָחִים,", "netzachim_comma", "נְצָחִים.", "netzachim_period"),
    ],
    PSALM_67: [
        *_meteg(
            "he",
            [
                ("לַמְנַצֵּֽחַ", "לַמְנַצֵּחַ"),
                ("יְחָנֵּֽנוּ", "יְחָנֵּנוּ"),
                ("וִיבָרְכֵֽנוּ", "וִיבָרְכֵנוּ"),
                ("אִתָּֽנוּ", "אִתָּנוּ"),
                ("סֶֽלָה", "סֶלָה", 2),
                ("לָדַֽעַת", "לָדַעַת"),
                ("בָּאָֽרֶץ", "בָּאָרֶץ", 2),
                ("דַּרְכֶּֽךָ", "דַּרְכֶּךָ"),
                ("יְשׁוּעָתֶֽךָ", "יְשׁוּעָתֶךָ"),
                ("אֶֽרֶץ", "אֶרֶץ"),
                ("יְבָרְכֵֽנוּ", "יְבָרְכֵנוּ", 2),
                ("אֱלֹהֵֽינוּ", "אֱלֹהֵינוּ"),
                ("אָֽרֶץ", "אָרֶץ"),
            ],
            with_first=True,
        ),
        Wording("he", "בִּנְגִינוֹת", "binginot_plene", "בִּנְגִינֹת,", "binginot_defective"),
        Wording("he", "תִשְׁפּוֹט", "tishpot_plene", "תִשְׁפֹּט", "tishpot_defective"),
        Wording("he", "מִישׁוֹר;", "mishor_plene", "מִישֹׁר", "mishor_defective"),
        Wording("en", "and thy saving", "and_thy_saving", "thy saving", "thy_saving"),
        Wording("en", "thee!", "thee_exclamation", "thee.", "thee_period", 2),
        Wording(
            "en", "peoples justly", "peoples_justly", "people justly", "people_justly"
        ),
        Wording("en", "far ends", "far_ends", "ends", "ends"),
    ],
}

#: The other readings each folded reprinting printed, by the reprinting's URN (before
#: :mod:`.text_urns` renames it) or, for a passage inside a larger text, by its key.
PRINTED = {
    "rosh_chodesh_musaf_bimei": {
        BIMEI: ("chashmonay", "tehorim_comma", "temple_lowercase", "appointed")
    },
    "grace_chanukah": {
        AL_HANISSIM: ("bizman",),
        BIMEI: ("chashmonay", "tehorim_comma", "hanukkah_plain_h"),
    },
    "modim_derabbanan": {
        MODIM_DERABBANAN: (
            "avoteinu_comma",
            "bereshit_comma",
            "lishmor_plene",
            "ulovdekha_no_dagesh",
        )
    },
    "festival_elohai_netzor": {
        ELOHAI_NETZOR: (
            "netzor_plene",
            "mirmah_semicolon",
            "vekhol_cholam",
            "yisrael_semicolon",
            "me_no_comma",
            "israel_comma",
        )
    },
    "festival_mimeqomekha": {
        MIMEQOMEKHA: ("with_meteg", "tishkon_defective", "netzachim_period")
    },
    "levanah_psalm_67": {
        PSALM_67: (
            "without_meteg",
            "binginot_defective",
            "tishpot_defective",
            "mishor_defective",
            "thy_saving",
            "thee_period",
            "people_justly",
            "ends",
        )
    },
}


def condition(home, name):
    """The condition URN of one reading of a text: the text's path, then the reading."""
    return CONDITION + home.split(":", 3)[3] + "/" + name


def _names(home):
    return {w.home_name: w.other_name for w in WORDINGS[home]} | {
        w.other_name: w.home_name for w in WORDINGS[home]
    }


def declaration(key, ident):
    """The `j:declare` a place sets before transcluding the homes of printing `key`."""
    features = ""
    for home, chosen in PRINTED[key].items():
        names = _names(home)
        for name in chosen:
            if name not in names:
                raise ValueError(f"{name} is not a reading of {home}")
            for value, reading in (("true", name), ("false", names[name])):
                features += (
                    f'<tei:f name="{condition(home, reading)}">'
                    f'<tei:binary value="{value}"/></tei:f>'
                )
    return (
        f'<j:declare xml:id="{ident}"><tei:fs type="opensiddur:variant">'
        + features
        + "</tei:fs></j:declare>"
    )


def declared(key, ident, transclusions):
    """`transclusions`, read as printing `key` printed them."""
    return (
        declaration(key, ident) + transclusions + f'<j:endDeclare target="#{ident}"/>'
    )


_LETTER = "֑-״A-Za-zḤḥ"


def _choice(home, wording, divine=False):
    def mark(text):
        return f"<j:divineName>{text}</j:divineName>" if divine else text

    return (
        "<tei:choice>"
        f'<j:option corresp="{condition(home, wording.home_name)}">'
        f"{mark(wording.home_text)}</j:option>"
        f'<j:option corresp="{condition(home, wording.other_name)}">'
        f"{mark(wording.other_text)}</j:option>"
        "</tei:choice>"
    )


def _scope(body, home):
    """The start and end of `home`'s division, or milestone scope, in `body`."""
    start = body.find(f'<tei:div corresp="{home}">')
    if start < 0:
        milestone = re.search(
            rf'<tei:milestone unit="([^"]+)" corresp="{re.escape(home)}"/>', body
        )
        if not milestone:
            raise ValueError(f"{home} is not a division or milestone here")
        following = body.find(f'<tei:milestone unit="{milestone[1]}"', milestone.end())
        return milestone.start(), len(body) if following < 0 else following
    depth = 0
    for match in re.finditer(r"<(/?)tei:div\b[^>]*?(/?)>", body[start:]):
        if match[2]:
            continue
        depth += -1 if match[1] else 1
        if not depth:
            return start, start + match.end()
    raise ValueError(f"{home}'s division does not close")


def apply(body, home, lang):
    """`body` with every reading of `home` in language `lang` written as a choice."""
    start, end = _scope(body, home)
    text = body[start:end]
    for wording in WORDINGS[home]:
        if wording.lang != lang:
            continue
        # A divine name keeps its mark inside each option.
        pattern = re.compile(
            r"(?P<name><j:divineName>)?"
            rf"(?<![{_LETTER}]){re.escape(wording.home_text)}(?![{_LETTER}])"
            r"(?(name)</j:divineName>)"
        )
        found = len(pattern.findall(text))
        if found != wording.count:
            raise ValueError(
                f"{home}: expected {wording.count} of {wording.home_text!r}, found {found}"
            )
        text = pattern.sub(lambda m, w=wording: _choice(home, w, bool(m["name"])), text)
    return body[:start] + text + body[end:]
