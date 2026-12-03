"""Small importer invariants for the accepted evening Amidah assembly."""

import hashlib
import json
from pathlib import Path

import pytest

from opensiddur.importer.marmorstein_yom_kippur_eve.arvit_amidah import (
    BATCH_AMIDAH,
    EVENING_AMIDAH,
    _verify_coverage,
    accepted_data,
)


def test_adjudication_gate_hashes_the_exact_source(tmp_path: Path):
    batch = tmp_path / BATCH_AMIDAH
    batch.mkdir(parents=True)
    resolved = batch / "resolved.json"
    resolved.write_text('{"status":"adjudicated","pending":[]}', encoding="utf-8")
    checklist = batch / "checklist.json"
    checklist.write_text(
        json.dumps(
            {
                "gates": {
                    "adjudication": {
                        "resolved_sha256": hashlib.sha256(
                            resolved.read_bytes()
                        ).hexdigest(),
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    assert accepted_data(tmp_path) == {"status": "adjudicated", "pending": []}
    resolved.write_text('{"status":"adjudicated","pending":[44]}', encoding="utf-8")
    with pytest.raises(ValueError, match="Stale"):
        accepted_data(tmp_path)
    checklist.write_text(
        json.dumps(
            {
                "gates": {
                    "adjudication": {
                        "resolved_sha256": hashlib.sha256(
                            resolved.read_bytes()
                        ).hexdigest(),
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="incomplete"):
        accepted_data(tmp_path)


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
