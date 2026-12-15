"""Text the book prints a second time has one home; the other printings transclude it.

A `siddur:` URN names a place in the book's order and holds no words of its own
(`specs/SIDDUR_URN_SCHEME.md`). Birnbaum often prints a passage again where a service
needs it, word for word, and the importer used to give each reprinting a `siddur:` address
of its own. Those reprintings are folded here into the passage's home: the reprinting's file
is not written, every caller transcludes the home instead, the reprinting's page break stays
in the caller (it records where the place starts on the page), and the home lists the
reprinting's pages among its printings, so its scan links cover them.

:data:`FOLD` maps each reprinting's URN to its home's. Only reprintings whose words are the
home's words exactly (letters, ignoring vowels, cantillation and punctuation) are listed;
one that differs keeps its own text until it is decided as a variant.
"""

import re

from .shared_passages import detach_division

SIDDUR = "urn:x-opensiddur:text:siddur:"
PRAYER = "urn:x-opensiddur:text:prayer:"
BIBLE = "urn:x-opensiddur:text:bible:"

FOLD = {
    SIDDUR + "shalosh_regalim/text/az": PRAYER + "amidah/az_beqol_raash",
    SIDDUR + "shalosh_regalim/text/ki_shem": BIBLE + "deuteronomy/32/3",
    SIDDUR + "shalosh_regalim/text/modim_derabbanan": PRAYER
    + "amidah/hodaah/modim_derabbanan",
    SIDDUR + "shalosh_regalim/text/modim": PRAYER + "amidah/hodaah/modim",
    SIDDUR + "shalosh_regalim/text/rain": PRAYER + "amidah/gevurot/mashiv_haruach",
    SIDDUR + "shalosh_regalim/text/retzeh": PRAYER + "amidah/avodah/retzeh",
    SIDDUR + "shalosh_regalim/text/yehi": PRAYER + "amidah/yehi_ratzon",
    SIDDUR + "shalosh_regalim/musaf/text/attah_vechartanu": PRAYER
    + "amidah/attah_vechartanu_mikol",
    SIDDUR + "shalosh_regalim/musaf/text/gevurot": PRAYER
    + "amidah/gevurot/attah_gibbor",
    SIDDUR + "shalosh_regalim/musaf/text/ki_shem": BIBLE + "deuteronomy/32/3",
    SIDDUR + "rosh_hashanah/text/attah_vechartanu": PRAYER
    + "amidah/attah_vechartanu_mikol",
    SIDDUR + "rosh_hashanah/text/avot": PRAYER + "amidah/avot/barukh_attah",
    SIDDUR + "rosh_hashanah/text/gevurot_start": PRAYER + "amidah/gevurot/attah_gibbor",
    SIDDUR + "rosh_hashanah/text/havdalah": PRAYER + "hamavdil_bein_qodesh_leqodesh",
    SIDDUR + "rosh_hashanah/text/ki_shem": BIBLE + "deuteronomy/32/3",
    SIDDUR + "rosh_hashanah/text/mekhalkel": PRAYER
    + "amidah/gevurot/mekhalkel_chayyim",
    SIDDUR + "rosh_hashanah/text/melekh_ozer": PRAYER + "amidah/avot/magen_avraham",
    SIDDUR + "rosh_hashanah/text/mi_khamokha": PRAYER + "amidah/gevurot/mi_khamokha",
    SIDDUR + "rosh_hashanah/text/modim": PRAYER + "amidah/hodaah/modim",
    SIDDUR + "rosh_hashanah/text/neeman": PRAYER + "amidah/gevurot/mechayyeh_hametim",
    SIDDUR + "rosh_hashanah/text/neqaddesh": PRAYER + "amidah/qedushah/neqaddesh",
    SIDDUR + "rosh_hashanah/text/retzeh": PRAYER + "amidah/avodah/retzeh",
    SIDDUR + "rosh_hashanah/text/shalom_rav": PRAYER + "amidah/shalom_rav_al",
    SIDDUR + "rosh_hashanah/text/shehecheyanu": PRAYER + "shehecheyanu",
    SIDDUR + "rosh_hashanah/text/vattodienu": PRAYER + "amidah/vattodienu",
    SIDDUR + "rosh_hashanah/text/veal_kullam": PRAYER + "amidah/hodaah/veal_kullam",
    SIDDUR + "rosh_hashanah/text/vekhol_hachayyim": PRAYER
    + "amidah/hodaah/hatov_shimkha",
    SIDDUR + "rosh_hashanah/text/vetechezeinah": PRAYER + "amidah/avodah/vetechezeinah",
    SIDDUR + "rosh_hashanah/text/wine": PRAYER + "borei_peri_hagafen",
    SIDDUR + "rosh_hashanah/text/yehi_ratzon_temple": PRAYER + "amidah/yehi_ratzon",
    SIDDUR + "rosh_hashanah/text/yk_shehecheyanu": PRAYER + "shehecheyanu",
    SIDDUR + "rosh_hashanah/text/zokhrenu": PRAYER + "amidah/avot/zokhrenu",
    SIDDUR + "rosh_chodesh/musaf/amidah/al_hanissim": PRAYER
    + "al_hanissim/chanukah/al_hanissim",
    SIDDUR + "rosh_chodesh/musaf/amidah/melekh": PRAYER + "amidah/avot/magen_avraham",
    SIDDUR + "rosh_chodesh/musaf/amidah/rain": PRAYER + "amidah/gevurot/mashiv_haruach",
    SIDDUR + "rosh_chodesh/musaf/amidah/uminchatam": PRAYER
    + "amidah/uminchatam_veniskeihem",
    SIDDUR + "rosh_chodesh/musaf/amidah/veal_kullam": PRAYER
    + "amidah/hodaah/veal_kullam",
    SIDDUR + "shabbat/shacharit/shema/yotzer_or/festival/hameir": PRAYER
    + "yotzer_or/hameir",
    SIDDUR + "sukkot/text/geshem_gevurot": PRAYER + "amidah/gevurot/attah_gibbor",
    SIDDUR + "sukkot/text/lulav_shehecheyanu": PRAYER + "shehecheyanu",
}

PB_RE = re.compile(r"<tei:pb\b[^>]*/>")

#: The page break each folded reprinting began with, by its URN, for its callers.
_PAGE_BREAKS: dict[str, str] = {}


def _home(prayers, urn):
    for p in prayers:
        if f'corresp="{urn}"' in p["body"]:
            return p
    raise ValueError(f"No home for {urn} among this project's files")


def fold(prayers):
    """The prayer files to write once every reprinting in FOLD is folded into its home."""
    result = [p for p in prayers if p["urn"] not in FOLD]
    detached = {}
    for p in prayers:
        old = p["urn"]
        if old not in FOLD:
            continue
        breaks = PB_RE.findall(p["body"])
        if len(breaks) > 1:
            raise ValueError(f"{old} turns a page; its home cannot stand for it")
        _PAGE_BREAKS[old] = breaks[0] if breaks else ""
        new = FOLD[old]
        home = detached.get(new) or _home(result, new)
        if home["urn"] != new and f'<tei:div corresp="{new}">' in home["body"]:
            # A division inside a larger file inherits that file's conditions where
            # it is transcluded; give it a file of its own, as shared() does.
            home = detach_division(
                home, new, "shared_" + new.rsplit(":", 1)[1].replace("/", "_")
            )
            result.append(home)
            detached[new] = home
        home["printings"] = (*home.get("printings", ()), (p["first"], p["last"]))
    return result


_TRANSCLUDE_RE = re.compile(r'<j:transclude\b([^>]*?)target="([^"]+)"([^>]*)/>')


def rewrite(text):
    """Point every transclusion of a folded reprinting at its home."""

    def replace(match):
        old = match[2]
        if old not in FOLD:
            return match[0]
        return (
            _PAGE_BREAKS.get(old, "")
            + f'<j:transclude{match[1]}target="{FOLD[old]}"{match[3]}/>'
        )

    return _TRANSCLUDE_RE.sub(replace, text)


def _words(xml):
    return " ".join(re.sub(r"<[^>]+>", " ", xml).split())


def move_notes(apparatuses):
    """Each apparatus's notes, with a reprinting's notes moved to its home.

    A note's place is its target, so two notes on one target saying the same thing would
    both be set: a moved note the home already carries is dropped, keeping the home's
    own, else the first moved one.
    """

    def key(entry):
        return (entry["target"], tuple(_words(p["text"]) for p in entry["paras"]))

    kept = {
        key(e) for entries in apparatuses for e in entries if e["target"] not in FOLD
    }
    result = []
    for entries in apparatuses:
        moved = []
        for entry in entries:
            if entry["target"] in FOLD:
                entry = dict(entry, target=FOLD[entry["target"]])
                if key(entry) in kept:
                    continue
                kept.add(key(entry))
            moved.append(entry)
        result.append(moved)
    return result
