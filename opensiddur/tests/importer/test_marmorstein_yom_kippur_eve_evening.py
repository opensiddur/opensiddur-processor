from lxml import etree

from opensiddur.importer.marmorstein_yom_kippur_eve.evening import (
    T,
    _condition,
    _evening_words,
    _render_row,
)
from opensiddur.importer.marmorstein_yom_kippur_eve.minchah import _ScanStream
from opensiddur.importer.util.divine_names import mark_divine_names


def test_printed_cantillation_is_preserved_in_the_shema():
    p = etree.Element(T + "p")
    jewish = "שְׁמַ֖ע יִשְׂרָאֵ֑ל יְהֹוָ֥ה אֱלֹהֵ֖ינוּ יְהֹוָ֥ה ׀ אֶחָֽד׃"
    _evening_words(p, jewish, "he", large_letters=True)
    mark_divine_names(p)  # as the documents are written
    assert "".join(p.itertext()) == jewish
    assert [x.text for x in p if x.tag.endswith("divineName")] == [
        "יְהֹוָ֥ה",
        "אֱלֹהֵ֖ינוּ",
        "יְהֹוָ֥ה",
    ]
    assert [x.text for x in p.findall(T + "hi")] == ["ע", "ד"]


def test_individual_preface_reuses_the_existing_negative_minyan_condition():
    p = etree.Element(T + "p")
    c = _condition(p, "preface", "quorum/!minyan")
    fs = c.find(T + "fs")
    assert fs.get("type") == "opensiddur:quorum"
    assert fs.find(T + "f").get("name") == "minyan"
    assert fs.find(".//" + T + "binary").get("value") == "false"


def test_evening_physical_scan_numbers_are_not_printed_folio_numbers():
    p = etree.Element(T + "p")
    scan = _ScanStream({"36": "19", "38": "20"}, "before_amidah")
    for n in (36, 36, 38):
        scan.mark(p, n)
    assert [x.get("n") for x in p] == ["19", "20"]
    assert [x.get("facs").rsplit("/", 1)[-1] for x in p] == [
        "n35_medium.jpg",
        "n37_medium.jpg",
    ]


def test_role_label_precedes_the_canonical_verse_scope():
    div = etree.Element(T + "div")
    scan = _ScanStream({"32": "17"}, "test")
    _render_row(
        div,
        div,
        scan,
        "he",
        {
            "key": "venislach",
            "kind": "body",
            "scripture": "bible:numbers/15/26",
            "he": [
                {
                    "scan": 32,
                    "text": "וְנִסְלַח",
                    "role": {"identity": "reader_and_congregation", "label": "חו״ק"},
                }
            ],
        },
    )
    paragraph = div.find(T + "p")
    assert paragraph[0].tag == T + "note"
    verse = paragraph.find(T + "seg")
    assert verse.get("source").endswith("numbers/15/26")
    assert "".join(verse.itertext()) == "וְנִסְלַח"
    assert verse.find(T + "note") is None
