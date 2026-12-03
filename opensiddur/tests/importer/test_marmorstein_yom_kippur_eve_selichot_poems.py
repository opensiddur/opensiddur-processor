import json
from hashlib import sha256

import pytest

from opensiddur.importer.marmorstein_yom_kippur_eve.selichot_poems import (
    BATCH_SELICHOT_POEMS,
    _validate,
    accepted_data,
)


def test_pending_source_decision_cannot_open_import_gate(tmp_path):
    batch = tmp_path / BATCH_SELICHOT_POEMS
    batch.mkdir(parents=True)
    raw = '{"status":"adjudicated","pending":[{"scan":102}]}'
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
        for n in range(88, 106, 2)
    ]
    data = {
        "printed_pages": {str(n): n for n in range(88, 106)},
        "modules": [{"key": "prayers", "rows": rows}],
    }
    rows.insert(
        4, {"key": "different_section", "he": [{"scan": 90}], "en": [{"scan": 91}]}
    )
    _validate(data)
    rows.pop()
    with pytest.raises(ValueError, match="scan coverage"):
        _validate(data)
