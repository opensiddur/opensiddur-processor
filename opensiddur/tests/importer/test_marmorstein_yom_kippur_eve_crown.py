import pytest
from lxml import etree

from opensiddur.importer.marmorstein_yom_kippur_eve.crown import (
    _CrownStream,
    _validate,
)
from opensiddur.importer.marmorstein_yom_kippur_eve.minchah import T


def data():
    return {
        "rows": [
            {"he": [{"scan": n}], "en": [{"scan": n + 1}]} for n in range(176, 216, 2)
        ],
        "kaddish": [{"he": [{"scan": 216}]}],
    }


def test_final_leaf_does_not_take_part_in_facing_alignment():
    d = data()
    _validate(d)
    d["rows"][-1]["en"].append({"scan": 216})
    with pytest.raises(ValueError, match="in en"):
        _validate(d)


def test_actual_physical_scan_order_does_not_allow_revisits():
    d = data()
    d["rows"][1]["he"].append({"scan": 176})
    with pytest.raises(ValueError, match="in he"):
        _validate(d)


def test_final_unnumbered_leaf_retains_unique_backlink():
    p = etree.Element(T + "p")
    s = _CrownStream({}, "crown")
    s.mark(p, 216)
    s.mark(p, 216)
    assert len(p) == 1
    assert p[0].get("n") is None
    assert p[0].get("facs").endswith("/page/n215_medium.jpg")


def test_rabbinic_kaddish_wraps_the_insertion_and_not_the_common_ending():
    from opensiddur.importer.marmorstein_yom_kippur_eve.crown import _rabbinic_insertion

    parent = etree.Element(T + "div")
    _rabbinic_insertion(parent, {"he": [{"text": "עַל יִשְׂרָאֵל (ולכון) שְׁלָמָא (וְאַרְעָא)"}]})
    ending = etree.SubElement(parent, T + "p")
    ending.text = "יְהֵא שְׁלָמָא רַבָּא"
    gate, paragraph, end, common = list(parent)
    assert gate.find(T + "fs/" + T + "f").get("name").endswith("/include_al_yisrael")
    assert paragraph.get("source").endswith("/derabbanan/al_yisrael")
    assert [n.get("name").rsplit("/", 1)[-1] for n in paragraph.iter(T + "f")] == [
        "optional_congregation",
        "optional_earth",
    ]
    assert end.get("target") == "#eve_final_rabbinic_kaddish"
    assert common is ending
    assert "*" not in "".join(parent.itertext())
