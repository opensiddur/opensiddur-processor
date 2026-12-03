import json
from hashlib import sha256

import pytest

from opensiddur.importer.marmorstein_yom_kippur_eve.selichot_following import (
    BATCH_SELICHOT_FOLLOWING,
    _validate,
    accepted_data,
)


def test_pending_source_decision_cannot_open_import_gate(tmp_path):
    batch = tmp_path / BATCH_SELICHOT_FOLLOWING
    batch.mkdir(parents=True)
    raw = '{"status":"adjudicated","pending":[{"scan":120}]}'
    (batch / "resolved.json").write_text(raw)
    (batch / "checklist.json").write_text(
        json.dumps(
            {
                "gates": {
                    "adjudication": {
                        "resolved_sha256": sha256(raw.encode()).hexdigest()
                    }
                },
            }
        )
    )
    with pytest.raises(ValueError, match="incomplete"):
        accepted_data(tmp_path)


def test_validate_requires_all_physical_leafs_but_allows_a_revisit():
    rows = [
        {"key": str(n), "he": [{"scan": n}], "en": [{"scan": n + 1}]}
        for n in range(106, 124, 2)
    ]
    data = {
        "printed_pages": {str(n): n for n in range(106, 124)},
        "modules": [{"key": "prayers", "groups": [{"rows": rows}]}],
    }
    rows.insert(
        4, {"key": "different_section", "he": [{"scan": 108}], "en": [{"scan": 109}]}
    )
    _validate(data)
    rows.pop()
    with pytest.raises(ValueError, match="scan coverage"):
        _validate(data)


def test_adjudication_digest_rejects_modified_reading(tmp_path):
    batch = tmp_path / BATCH_SELICHOT_FOLLOWING
    batch.mkdir(parents=True)
    (batch / "resolved.json").write_text('{"status":"adjudicated","pending":[]}')
    (batch / "checklist.json").write_text(
        json.dumps(
            {
                "gates": {"adjudication": {"resolved_sha256": "stale"}},
            }
        )
    )
    with pytest.raises(ValueError, match="Stale"):
        accepted_data(tmp_path)
