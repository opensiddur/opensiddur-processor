"""Small importer invariants for the evening Amidah assembly."""

import json

import pytest

from opensiddur.importer.marmorstein_yom_kippur_eve.arvit_amidah import (
    BATCH_AMIDAH,
    EVENING_AMIDAH,
    _verify_coverage,
    resolved_data,
)


def test_resolved_readings_are_read_without_review_records(tmp_path):
    assert resolved_data(tmp_path) is None
    batch = tmp_path / BATCH_AMIDAH
    batch.mkdir(parents=True)
    (batch / "resolved.json").write_text(json.dumps({"rows": []}), encoding="utf-8")
    assert resolved_data(tmp_path) == {"rows": []}


def test_require_each_page_in_its_printed_witness():
    data = {
        "printed_pages": {str(n): "printed " + str(n // 2) for n in range(44, 66)},
        "rows": [
            dict(
                section=EVENING_AMIDAH,
                key=f"witness_{i}",
                he=[{"scan": i}],
                en=[{"scan": i + 1}],
            )
            for i in range(44, 66, 2)
        ],
    }
    _verify_coverage(data)
    data["rows"][-1]["en"] = []
    with pytest.raises(ValueError, match="Every source page"):
        _verify_coverage(data)
    data["rows"][-1]["en"] = [{"scan": 64}]
    with pytest.raises(ValueError, match="wrong scan"):
        _verify_coverage(data)
