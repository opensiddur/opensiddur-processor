"""What distinguishes one Heidenheim–Marmorstein volume from another."""

from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class Volume:
    """One volume's scan, projects and module header.

    `identifier` is its Internet Archive item; `projects` maps a language to the
    project its witnesses are written to; `document_factory(lang, project, title,
    urn, *, index=False)` returns ``(root, body)`` for a new module; `expanded` is
    the expanded mahzor project the volume's canonical homes may be written to, if
    any.
    """

    identifier: str
    projects: dict
    document_factory: Callable
    expanded: str | None = None
