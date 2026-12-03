import hashlib
import json

import pytest

from opensiddur.importer.marmorstein_yom_kippur_eve.selichot_opening import (
    BATCH_SELICHOT_OPENING,
    _validate,
    accepted_data,
)


def test_adjudication_gate_rejects_changed_evidence(tmp_path):
    batch = tmp_path / BATCH_SELICHOT_OPENING
    batch.mkdir(parents=True)
    evidence = batch / "resolved.json"
    evidence.write_text('{"status":"adjudicated","pending":[]}')
    (batch / "checklist.json").write_text(
        json.dumps(
            {
                "gates": {
                    "adjudication": {
                        "resolved_sha256": hashlib.sha256(
                            evidence.read_bytes()
                        ).hexdigest(),
                    }
                }
            }
        )
    )
    assert accepted_data(tmp_path)["pending"] == []
    evidence.write_text('{"status":"draft","pending":[80]}')
    with pytest.raises(ValueError, match="Stale"):
        accepted_data(tmp_path)


def test_a_regional_alternative_can_return_to_the_start_of_its_printed_band():
    def pair(scan, key, restart=False):
        return {
            "key": key,
            "he": [{"scan": scan}],
            "en": [{"scan": scan + 1}],
            "alternate_restart": restart,
        }

    payload = {
        "printed_pages": {str(n): n for n in range(80, 88)},
        "rows": [
            pair(80, "a"),
            pair(82, "b"),
            pair(84, "ordinary_start"),
            pair(86, "ordinary_finish"),
            pair(84, "alternate_start", True),
            pair(86, "alternate_finish"),
            pair(86, "common_close"),
        ],
    }
    _validate(payload)
    with pytest.raises(AssertionError):
        _validate({**payload, "rows": payload["rows"][:3] + payload["rows"][4:]})
