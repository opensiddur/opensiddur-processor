import pytest

from opensiddur.importer.marmorstein_yom_kippur_eve.supplications import (
    _verify,
)


def test_every_physical_leaf_must_be_present_in_its_language():
    pages = list(range(66, 80, 2))
    draft = {
        "printed_pages": {str(n): n for n in range(66, 80)},
        "alternate": {str(n): [{"scan": n, "text": "words"}] for n in pages},
        "poem": [],
        "intro": {"he": [], "en": []},
        "main": [
            {
                "key": str(n),
                "he": [{"scan": n, "text": "words"}],
                "en": [{"scan": n + 1, "text": "words"}],
            }
            for n in pages
        ],
    }
    _verify(draft)
    draft["main"][-1]["en"][0]["scan"] = 78
    with pytest.raises(ValueError, match="Invalid source passage"):
        _verify(draft)
