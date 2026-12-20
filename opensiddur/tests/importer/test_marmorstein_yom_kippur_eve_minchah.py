from lxml import etree

from opensiddur.importer.marmorstein_yom_kippur_eve.minchah import (
    FRANKFURT,
    PREFIX,
    J,
    T,
    _place_frankfurt,
    _ScanStream,
    _words,
)


def test_confirmed_variant_stays_a_documentary_reading():
    words = "וַעֲרִירִי (נ״א וַעֲרִירוּת):"
    node = etree.Element(T + "p")
    _words(node, words, "he")
    assert node.text == "וַעֲרִירִי"
    variant = node.find(T + "seg")
    assert variant.text == " (נ״א וַעֲרִירוּת)"
    assert variant.get("type") == "variant"
    assert node[0].tag == J + "conditional"
    feature = node[0].find(".//" + T + "f")
    assert node[0].find(T + "fs").get("type") == "opensiddur:variant"
    assert feature.get("name") == (
        "urn:x-opensiddur:condition:siddur:yom_kippur/eve/minchah/as_printed"
    )
    assert node[-1].tag == J + "endConditional"
    assert node[-1].tail == ":"


def test_abbreviation_expands_regardless_of_combining_mark_order():
    for printed in ("שֶׁ״חַ", "שֶׁ״חַ"):
        node = etree.Element(T + "p")
        _words(node, printed, "he")
        choice = node.find(T + "choice")
        assert choice.findtext(T + "abbr") == printed
        assert choice.findtext(T + "expan") == "שֶׁאָֽנוּ חַיָּבִים"


def test_frankfurt_inset_reuses_one_authoritative_module():
    node = etree.Element(T + "div")
    _place_frankfurt(node, "he", "expanded")
    etree.SubElement(node, T + "p").text = "Shared upper band"
    _place_frankfurt(node, "he", "documentary")
    first, second = node.findall(J + "transclude")
    assert (
        first.get("target").split("@")[0]
        == second.get("target").split("@")[0]
        == PREFIX + FRANKFURT
    )
    assert node.index(first) < node.index(node.find(T + "p")) < node.index(second)
    assert [
        c.find(".//" + T + "binary").get("value")
        for c in node.findall(J + "conditional")
    ] == [
        "false",
        "true",
        "true",
        "true",
    ]


def test_single_stream_mark_for_a_physical_scan():
    node = etree.Element(T + "div")
    stream = _ScanStream({"26": "14", "28": "15"}, "test")
    stream.mark(node, 26)
    stream.mark(node, 26)
    stream.mark(node, 28)
    assert [
        (pb.get("n"), pb.get("facs").split("/")[-1]) for pb in node.findall(T + "pb")
    ] == [
        ("14", "n25_medium.jpg"),
        ("15", "n27_medium.jpg"),
    ]
