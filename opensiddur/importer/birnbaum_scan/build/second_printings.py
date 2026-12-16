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

from . import printing_variants as variants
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
    PRAYER + "tefillat_geshem/gevurot": PRAYER + "amidah/gevurot/attah_gibbor",
    PRAYER + "netilat_lulav/shehecheyanu": PRAYER + "shehecheyanu",
    SIDDUR + "shalosh_regalim/text/fire": PRAYER + "borei_meorei_haesh",
    SIDDUR + "shalosh_regalim/text/kohanim": PRAYER + "amidah/birkat_kohanim",
    SIDDUR + "shalosh_regalim/musaf/text/ani": PRAYER + "amidah/qedushah/ani",
    SIDDUR + "shalosh_regalim/musaf/text/avot": PRAYER + "amidah/avot/barukh_attah",
    SIDDUR + "shalosh_regalim/musaf/text/barukh_chol": PRAYER
    + "amidah/qedushah/barukh_kevod",
    SIDDUR + "shalosh_regalim/musaf/text/barukh_major": PRAYER
    + "amidah/qedushah/barukh_kevod",
    SIDDUR + "shalosh_regalim/musaf/text/hu_eloheinu": PRAYER + "amidah/qedushah/hu",
    SIDDUR + "shalosh_regalim/musaf/text/kevodo": PRAYER + "amidah/qedushah/kevodo",
    SIDDUR + "shalosh_regalim/musaf/text/kohanim_reader": PRAYER
    + "amidah/birkat_kohanim",
    SIDDUR + "shalosh_regalim/musaf/text/leummatam": PRAYER
    + "amidah/qedushah/leummatam",
    SIDDUR + "shalosh_regalim/musaf/text/mekhalkel": PRAYER
    + "amidah/gevurot/mekhalkel_chayyim",
    SIDDUR + "shalosh_regalim/musaf/text/melekh": PRAYER + "amidah/avot/magen_avraham",
    SIDDUR + "shalosh_regalim/musaf/text/mimeqomo": PRAYER + "amidah/qedushah/mimeqomo",
    SIDDUR + "shalosh_regalim/musaf/text/modim": PRAYER + "amidah/hodaah/modim",
    SIDDUR + "shalosh_regalim/musaf/text/naaritzekha": PRAYER
    + "amidah/qedushah/naaritz",
    SIDDUR + "shalosh_regalim/musaf/text/qadosh_chol": PRAYER
    + "amidah/qedushah/qadosh",
    SIDDUR + "shalosh_regalim/musaf/text/qadosh_major": PRAYER
    + "amidah/qedushah/qadosh",
    SIDDUR + "shalosh_regalim/musaf/text/rain": PRAYER
    + "amidah/gevurot/mashiv_haruach",
    SIDDUR + "shalosh_regalim/musaf/text/retzeh": PRAYER + "amidah/avodah/retzeh",
    SIDDUR + "shalosh_regalim/musaf/text/sefatai": PRAYER + "amidah/adonai_sefatai",
    SIDDUR + "shalosh_regalim/musaf/text/shema": PRAYER + "shema/shema_yisrael",
    SIDDUR + "shalosh_regalim/musaf/text/sukkah": PRAYER + "leshev_basukkah",
    SIDDUR + "shalosh_regalim/musaf/text/tal_avot_end": PRAYER
    + "tefillat_geshem/avot_close",
    SIDDUR + "shalosh_regalim/musaf/text/tal_avot": PRAYER + "tefillat_geshem/avot",
    SIDDUR + "shalosh_regalim/musaf/text/tal_intro": PRAYER + "tefillat_geshem/our_god",
    SIDDUR + "shalosh_regalim/musaf/text/tal_response_1": PRAYER
    + "tefillat_geshem/blessing",
    SIDDUR + "shalosh_regalim/musaf/text/tal_response_2": PRAYER
    + "tefillat_geshem/life",
    SIDDUR + "shalosh_regalim/musaf/text/tal_response_3": PRAYER
    + "tefillat_geshem/plenty",
    SIDDUR + "shalosh_regalim/musaf/text/uminchatam": PRAYER
    + "amidah/uminchatam_veniskeihem",
    SIDDUR + "shalosh_regalim/musaf/text/uvedivrei_chol": PRAYER
    + "amidah/qedushah/uvedivrei",
    SIDDUR + "shalosh_regalim/musaf/text/uvedivrei": PRAYER
    + "amidah/qedushah/uvedivrei",
    SIDDUR + "shalosh_regalim/musaf/text/vehasi": PRAYER
    + "amidah/vehassienu_hashem_eloheinu",
    SIDDUR + "shalosh_regalim/musaf/text/yehi_ratzon": PRAYER + "amidah/yehi_ratzon",
    SIDDUR + "shalosh_regalim/musaf/text/yimlokh_chol": PRAYER
    + "amidah/qedushah/yimlokh",
    SIDDUR + "shalosh_regalim/musaf/text/yimlokh_major": PRAYER
    + "amidah/qedushah/yimlokh",
    SIDDUR + "shalosh_regalim/musaf/text/yismechu": PRAYER
    + "amidah/yismechu_vemalkhutekha",
    SIDDUR + "shalosh_regalim/text/yaaleh": PRAYER + "yaaleh_veyavo/eloheinu_velohei",
    SIDDUR + "shalosh_regalim/text/yimlokh_minchah": PRAYER + "amidah/qedushah/yimlokh",
    # Whole-file reprintings outside the festival services (rosh hashanah, rosh chodesh,
    # sabbath, the house and lifecycle sections).
    SIDDUR + "bayit/text/grace_oseh": PRAYER + "kaddish/yatom/oseh_shalom",
    SIDDUR + "lifecycle/text/burial_kaddish_oseh": PRAYER + "kaddish/yatom/oseh_shalom",
    SIDDUR + "lifecycle/text/burial_kaddish_peace": PRAYER
    + "kaddish/yatom/yehe_shelama",
    SIDDUR + "lifecycle/text/burial_kaddish_response": PRAYER + "kaddish/yehe_shemeh",
    SIDDUR + "rosh_chodesh/musaf/amidah/elohai": PRAYER + "amidah/elohai_netzor/text",
    SIDDUR + "rosh_chodesh/musaf/amidah/kohanim": PRAYER + "amidah/birkat_kohanim",
    SIDDUR + "rosh_chodesh/musaf/amidah/yimlokh": PRAYER + "amidah/qedushah/yimlokh",
    SIDDUR + "rosh_hashanah/text/adonai_sefatai": PRAYER + "amidah/adonai_sefatai",
    SIDDUR + "rosh_hashanah/text/attah_qadosh": PRAYER
    + "amidah/qedushat_hashem/attah_qadosh",
    SIDDUR + "rosh_hashanah/text/barukh": PRAYER + "amidah/qedushah/barukh_kevod",
    SIDDUR + "rosh_hashanah/text/besefer": PRAYER + "amidah/shalom/besefer_chayyim",
    SIDDUR + "rosh_hashanah/text/elohai_netzor": PRAYER + "amidah/elohai_netzor/text",
    SIDDUR + "rosh_hashanah/text/ledor_vador": PRAYER + "amidah/qedushah/ledor_vador",
    SIDDUR + "rosh_hashanah/text/leummatam": PRAYER + "amidah/qedushah/leummatam",
    SIDDUR + "rosh_hashanah/text/qadosh": PRAYER + "amidah/qedushah/qadosh",
    SIDDUR + "rosh_hashanah/text/ukhetov": PRAYER + "amidah/hodaah/ukhetov",
    SIDDUR + "rosh_hashanah/text/uvedivrei": PRAYER + "amidah/qedushah/uvedivrei",
    SIDDUR + "rosh_hashanah/text/yimlokh": PRAYER + "amidah/qedushah/yimlokh",
    SIDDUR + "shabbat/musaf/amidah/qedushah/shema": PRAYER + "shema/shema_yisrael",
    # Reprintings of a passage this book names by its own place (text_urns.RENAME).
    SIDDUR + "rosh_chodesh/musaf/amidah/attah_qadosh": SIDDUR
    + "shalosh_regalim/text/attah_qadosh",
    SIDDUR + "rosh_chodesh/musaf/amidah/ledor": SIDDUR + "shalosh_regalim/text/ledor",
    SIDDUR + "rosh_chodesh/musaf/amidah/sim_shalom": SIDDUR
    + "shalosh_regalim/text/sim_shalom",
    SIDDUR + "shalosh_regalim/musaf/text/sim_shalom": SIDDUR
    + "shalosh_regalim/text/sim_shalom",
    SIDDUR + "shalosh_regalim/musaf/text/miqra": SIDDUR + "shalosh_regalim/text/miqra",
    SIDDUR + "shalosh_regalim/musaf/text/sukkot_day3_repeat": SIDDUR
    + "shalosh_regalim/musaf/text/sukkot_day3",
    SIDDUR + "shalosh_regalim/musaf/text/sukkot_day4_repeat": SIDDUR
    + "shalosh_regalim/musaf/text/sukkot_day4",
    SIDDUR + "shalosh_regalim/musaf/text/sukkot_day5_repeat": SIDDUR
    + "shalosh_regalim/musaf/text/sukkot_day5",
    SIDDUR + "shalosh_regalim/musaf/text/sukkot_day6_repeat": SIDDUR
    + "shalosh_regalim/musaf/text/sukkot_day6",
    SIDDUR + "shalosh_regalim/musaf/text/vattitten": SIDDUR
    + "shalosh_regalim/text/vattitten",
    SIDDUR + "shalosh_regalim/text/kiddush_pesach": SIDDUR
    + "shalosh_regalim/text/amidah_pesach",
    SIDDUR + "shalosh_regalim/text/kiddush_shavuot": SIDDUR
    + "shalosh_regalim/text/amidah_shavuot",
    SIDDUR + "shalosh_regalim/text/kiddush_shemini": SIDDUR
    + "shalosh_regalim/text/amidah_shemini",
    SIDDUR + "shalosh_regalim/text/kiddush_sukkot": SIDDUR
    + "shalosh_regalim/text/amidah_sukkot",
    SIDDUR + "shalosh_regalim/musaf/text/savri": SIDDUR + "shalosh_regalim/text/savri",
    SIDDUR + "rosh_hashanah/text/savri": SIDDUR + "shalosh_regalim/text/savri",
    SIDDUR + "shabbat/arvit/kiddush/savri": SIDDUR + "shalosh_regalim/text/savri",
}

# Reprintings that differ from their home in spelling, pointing or punctuation: their
# readings are choices in the home (:mod:`.printing_variants`), declared where they print.
VARIANT_FOLD = {
    SIDDUR + "rosh_chodesh/musaf/amidah/bimei": (
        variants.BIMEI,
        "rosh_chodesh_musaf_bimei",
    ),
    SIDDUR + "bayit/text/grace_chanukah": (
        (variants.AL_HANISSIM, variants.BIMEI),
        "grace_chanukah",
    ),
    SIDDUR + "rosh_hashanah/text/modim_derabbanan": (
        variants.MODIM_DERABBANAN,
        "modim_derabbanan",
    ),
    SIDDUR + "shalosh_regalim/musaf/text/modim_derabbanan": (
        variants.MODIM_DERABBANAN,
        "modim_derabbanan",
    ),
    SIDDUR + "shalosh_regalim/musaf/text/elohai_netzor": (
        variants.ELOHAI_NETZOR,
        "festival_elohai_netzor",
    ),
    SIDDUR + "shalosh_regalim/text/mimeqomekha": (
        variants.MIMEQOMEKHA,
        "festival_mimeqomekha",
    ),
}
FOLD.update({old: homes for old, (homes, _key) in VARIANT_FOLD.items()})

#: Printings of a home inside a larger text, which the home lists among its own: Birkat
#: halevanah prints Psalm 67 on page 565 (:mod:`.motzaei_shabbat`).
INNER_PRINTINGS = {variants.PSALM_67: (565,)}


def _homes(old):
    homes = FOLD[old]
    return homes if isinstance(homes, tuple) else (homes,)


PB_RE = re.compile(r"<tei:pb\b[^>]*/>")

#: The page break each folded reprinting began with, by its URN, for its callers.
_PAGE_BREAKS: dict[str, str] = {}


def _home(prayers, urn):
    for p in prayers:
        if f'corresp="{urn}"' in p["body"]:
            return p
    raise ValueError(f"No home for {urn} among this project's files")


def fold(prayers, lang):
    """The prayer files to write once every reprinting in FOLD is folded into its home.

    `lang` is the project's language, whose readings (:mod:`.printing_variants`) are
    written into their homes as choices.
    """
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
        for new in _homes(old):
            home = _detached_home(result, detached, new)
            home["printings"] = (*home.get("printings", ()), (p["first"], p["last"]))
    side = int(lang == "en")
    for urn in variants.WORDINGS:
        home = _detached_home(result, detached, urn)
        home["body"] = variants.apply(home["body"], urn, lang)
        home["printings"] = (
            *home.get("printings", ()),
            *((n + side, n + side) for n in INNER_PRINTINGS.get(urn, ())),
        )
    return result


def _detached_home(result, detached, new):
    home = detached.get(new) or _home(result, new)
    if home["urn"] != new and f'<tei:div corresp="{new}">' in home["body"]:
        # A division inside a larger file inherits that file's conditions where
        # it is transcluded; give it a file of its own, as shared() does.
        home = detach_division(
            home, new, "shared_" + new.rsplit(":", 1)[1].replace("/", "_")
        )
        result.append(home)
        detached[new] = home
    return home


_TRANSCLUDE_RE = re.compile(r'<j:transclude\b([^>]*?)target="([^"]+)"([^>]*)/>')


def rewrite(text):
    """Point every transclusion of a folded reprinting at its home."""

    places = iter(range(1, 1000))

    def replace(match):
        old = match[2]
        if old not in FOLD:
            return match[0]
        homes = "".join(
            f'<j:transclude{match[1]}target="{home}"{match[3]}/>'
            for home in _homes(old)
        )
        if old in VARIANT_FOLD:
            key = VARIANT_FOLD[old][1]
            homes = variants.declared(key, f"printing_{key}_{next(places)}", homes)
        return _PAGE_BREAKS.get(old, "") + homes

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
                entry = dict(entry, target=_homes(entry["target"])[0])
                if key(entry) in kept:
                    continue
                kept.add(key(entry))
            moved.append(entry)
        result.append(moved)
    return result
