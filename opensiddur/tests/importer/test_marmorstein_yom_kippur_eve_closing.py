import pytest

from opensiddur.importer.marmorstein_yom_kippur_eve.closing import (
    APPENDIX_ORDER,
    _validate,
)


def valid():
    service = [
        {
            "key": "kaddish_titkabbal",
            "rows": [
                {"he": [{"scan": n}], "en": [{"scan": n + 1}]}
                for n in range(152, 158, 2)
            ],
        }
    ]
    appendix = [{"rows": [{"he": [{"scan": s}]} for s in APPENDIX_ORDER[:11]]}]
    appendix += [{"rows": [{"he": [{"scan": s}]}]} for s in APPENDIX_ORDER[11:]]
    return {
        "printed_pages": {str(n): n for n in range(152, 176)},
        "service": service,
        "appendix": appendix,
    }


def test_allow_printed_order_not_archive_order():
    data = valid()
    _validate(data)
    data["appendix"][0]["rows"].sort(key=lambda row: row["he"][0]["scan"])
    with pytest.raises(ValueError, match="documentary order"):
        _validate(data)


def test_do_not_accept_unpaired_service_scan():
    data = valid()
    data["service"][0]["rows"][-1]["en"].clear()
    with pytest.raises(ValueError, match="scan coverage for en"):
        _validate(data)


def test_quoted_response_keeps_role_inside_hebrew_column():
    from lxml import etree

    from opensiddur.importer.marmorstein_yom_kippur_eve.closing import _row
    from opensiddur.importer.marmorstein_yom_kippur_eve.minchah import T, _ScanStream

    parent = etree.Element(T + "div")
    row = {
        "he": [
            {
                "scan": 152,
                "text": "יְהִי שֵׁם יְיָ מְבֹרָךְ",
                "lang": "he",
                "ref": "psalms/113/2",
                "role": "ק׳",
            }
        ]
    }
    stream = _ScanStream({"152": "77"}, "test")
    stream.last = 152
    _row(
        parent,
        parent,
        row,
        stream,
        "siddur:yom_kippur/eve/arvit/ending/kaddish_titkabbal/row07",
        "he",
        "p",
    )
    p = parent.find(T + "p")
    quote = p.find(T + "seg")
    assert p.find(T + "note") is None
    assert quote.get("source") == "urn:x-opensiddur:text:bible:psalms/113/2"
    assert quote[0].tag == T + "note"
    assert quote[0].get("corresp") == "urn:x-opensiddur:instruction:role/congregation"
    assert quote[0].findtext(T + "choice/" + T + "expan") == "קהל"
    assert quote[0].tail.lstrip().startswith("יְהִי שֵׁם")


def test_a_row_naming_its_part_carries_that_part_s_urn():
    from lxml import etree

    from opensiddur.importer.marmorstein_yom_kippur_eve.closing import _row
    from opensiddur.importer.marmorstein_yom_kippur_eve.minchah import T, _ScanStream

    parent = etree.Element(T + "div")
    row = {
        "part": "prayer:aleinu/al_ken",
        "he": [{"scan": 152, "text": "עַל כֵּן נְקַוֶּה", "lang": "he"}],
    }
    stream = _ScanStream({"152": "77"}, "test")
    stream.last = 152
    _row(
        parent,
        parent,
        row,
        stream,
        "siddur:yom_kippur/eve/arvit/ending/aleinu/row04",
        "he",
        "p",
        align=True,
    )
    corresps = [m.get("corresp") for m in parent.iter(T + "milestone")]
    assert "urn:x-opensiddur:text:prayer:aleinu/al_ken" in corresps
    assert not any("row04" in (c or "") for c in corresps)


def test_a_line_printed_after_a_daily_hymn_is_named_as_its_conclusion():
    from lxml import etree

    from opensiddur.importer.marmorstein_yom_kippur_eve.closing import (
        CONCLUSION,
        _appendix,
    )
    from opensiddur.importer.marmorstein_yom_kippur_eve.minchah import (
        XML,
        T,
        _ScanStream,
    )

    def hymn(day, rows):
        return {
            "canonical": f"poem:hymn_{day}",
            "title": f"day {day}",
            "rows": rows,
        }

    line = {"he": [{"scan": 160, "text": "שִׁיר", "lang": "he"}]}
    after = {
        "he": [{"scan": 160, "text": "בָּרוּךְ אַתָּה", "lang": "he"}],
        "outside_poem": True,
        "prose": True,
    }
    data = {"appendix": [hymn(1, [line, after])]}
    data["appendix"] += [hymn(day, [line]) for day in range(2, 9)]
    index = etree.Element(T + "TEI", {XML + "lang": "he"})
    spine = etree.Element(T + "div")
    stream = _ScanStream({"160": "82"}, "test")
    stream.last = 160
    docs = _appendix(index, data, spine, stream)
    day_one = docs["evening_closing_shir_hayyichud.xml"].find(
        ".//" + T + "body/" + T + "div/" + T + "div"
    )
    units = [
        (m.get("unit"), m.get("corresp")) for m in day_one if m.tag == T + "milestone"
    ]
    prefix = "urn:x-opensiddur:text:"
    assert units == [
        ("poem", prefix + "poem:hymn_1"),
        ("poem", None),
        ("prayer", prefix + CONCLUSION.format(1)),
        ("prayer", None),
    ]
    second_day = day_one.getnext()
    assert not any(m.get("unit") == "prayer" for m in second_day.iter(T + "milestone"))
