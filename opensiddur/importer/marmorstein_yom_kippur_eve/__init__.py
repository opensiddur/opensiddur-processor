"""Scan digitization of Heidenheim–Marmorstein's Yom Kippur eve maḥzor (1965)."""

from pathlib import Path

from opensiddur.common.constants import OUTPUT_DIRECTORY, SOURCETEXTS_ROOT
from opensiddur.importer.scan.pages import BookProfile

BOOK = "marmorstein_yom_kippur_eve"
IDENTIFIER = "mahzor-larvit-yom-kipur-jenny-marmorstein-1965"
SOURCE_RECORD = "https://opensiddur.org/?p=68916"
TITLE = "prayerbook_for_the_eve_of_atonement"
# Physical volumes have separate witnesses and scan provenance. Canonical prayer
# identities remain shared, while publication URNs select this volume's projects.
PROJECTS = {"he": f"{TITLE}-heidenheim-1965-he", "en": f"{TITLE}-marmorstein-1965-en"}
ROOT_URN = "urn:x-opensiddur:text:siddur:yom_kippur/eve"
EXPANDED = "machzor_expanded-opensiddur-he"


def profile(source_root=SOURCETEXTS_ROOT, output_root=OUTPUT_DIRECTORY):
    source = Path(source_root) / BOOK
    return BookProfile(
        BOOK, IDENTIFIER, source, Path(output_root) / BOOK, source / "pages.json"
    )
