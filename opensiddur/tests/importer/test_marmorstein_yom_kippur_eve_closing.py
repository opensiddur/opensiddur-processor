import json
from hashlib import sha256

import pytest

from opensiddur.importer.marmorstein_yom_kippur_eve.closing import (
    APPENDIX_ORDER,
    BATCH,
    _validate,
    accepted_data,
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


def test_do_not_accept_unadjudicated_or_changed_batch(tmp_path):
    path = tmp_path / BATCH
    path.mkdir(parents=True)
    data = {"status": "adjudicated", "pending": [{"scan": 160}]}
    evidence = json.dumps(data).encode()
    (path / "resolved.json").write_bytes(evidence)
    (path / "checklist.json").write_text(
        json.dumps(
            {
                "gates": {
                    "adjudication": {"resolved_sha256": sha256(evidence).hexdigest()}
                },
            }
        )
    )
    with pytest.raises(ValueError, match="incomplete"):
        accepted_data(tmp_path)
    (path / "resolved.json").write_text('{"status":"adjudicated","pending":[]}')
    with pytest.raises(ValueError, match="Stale"):
        accepted_data(tmp_path)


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
        "siddur:yom_kippur/eve/maariv/ending/kaddish_titkabbal/row07",
        "he",
        "p",
    )
    p = parent.find(T + "p")
    quote = p.find(T + "seg")
    assert p.find(T + "note") is None
    assert quote.get("source") == "urn:x-opensiddur:text:bible:psalms/113/2"
    assert quote[0].tag == T + "note"
    assert quote[0].get("ana") == "urn:x-opensiddur:instruction:role/congregation"
    assert quote[0].findtext(T + "choice/" + T + "expan") == "קהל"
    assert quote[0].tail.lstrip().startswith("יְהִי שֵׁם")
