import pytest

from opensiddur.importer.marmorstein_yom_kippur_eve.selichot_poems import (
    _validate,
)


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
