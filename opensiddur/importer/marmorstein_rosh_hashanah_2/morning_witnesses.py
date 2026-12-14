"""The morning witnesses of scans 25–45, retired as a stage.

Their units are in readings.json, listed under ``module_conventions.source_witness``,
and the ``modules`` stage builds them with ``modules.witness_document``. These names
stay importable from here for code that still imports them: #366, and the QA
scripts committed in sourcetexts (``batches/yotzer_s82_s103/qa/draft_*.py``).
"""

from .modules import (  # noqa: F401
    range_source_pages,
    retain_range_provenance,
    witness_document,
    witness_header,
)
