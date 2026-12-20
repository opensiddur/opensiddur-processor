"""Check, before compiling, that a settings file's book can be compiled.

A compile resolves every transclusion it meets against the settings' transclusion priority, and
stops at the first one it cannot resolve with a traceback. This check walks the same
transclusions without compiling anything, and reports every one that would stop the compile,
with a readable remedy where one can be computed: chiefly, the project to add to
``priority.transclusion``.

It does what the compile does, by the compiler's own means: a `CompilerProcessor` for each file
walked evaluates the ``j:declare`` and ``j:conditional`` scopes and resolves each target. So a
transclusion inside a scope the settings make false is not reported, as the compile never
resolves it, and one inside an undecided scope is, as the compile does. A book is checked for
each destination it is compiled for, because an electronic book leaves the settings its reader
supplies undecided: a transclusion the print compile skips may still be resolved by the
electronic one.

It walks only the readings the settings select (an abbreviation's expansion, an error's
correction, the alternate wordings declared), and an instruction that another project in
``priority.instructions`` replaces is walked as the replacement. It does not walk parallel
columns, as a column that does not resolve is dropped, nor the commentary and editorial notes
``annotations`` inserts. A transclusion whose target does not resolve is not walked into, so
fixing one problem may bring to light others inside the text it names.

By default a book is checked for the destinations its ``formats`` are built for: print for
``pdf``, electronic for ``html``.

    uv run python -m opensiddur.exporter.check_book SETTINGS.yaml [--json OUT]
        [--destination print|electronic ...] [--reference-db PATH]

The report goes to standard output. The exit status is 2 if there is an error, otherwise 0.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Literal

import yaml
from lxml import etree
from lxml.etree import ElementBase
from pydantic import ValidationError

from opensiddur.exporter import flow
from opensiddur.exporter.compiler import (
    CompilerProcessor,
    UnresolvedTarget,
    _ProcessingCommand,
    _ProcessingContext,
    rubric_versions,
)
from opensiddur.exporter.condition_eval import (
    TriState,
    condition_features,
    evaluate_condition,
    parse_condition_element,
)
from opensiddur.exporter.conditional_settings import (
    CONDITIONAL_CONTROL_TAGS,
    J_CONDITIONAL,
)
from opensiddur.exporter.constants import RUBRIC_NOTE_TYPES
from opensiddur.exporter.derived_settings import FS_PARATEXT, get_active_setting_entry
from opensiddur.exporter.linear import LinearData
from opensiddur.exporter.refdb import ReferenceDatabase
from opensiddur.exporter.settings import (
    PROJECT_DIRECTORY,
    SettingsYaml,
    load_settings,
    validate_settings,
)
from opensiddur.exporter.urn import UrnResolver, split_project

TEI_NS = "http://www.tei-c.org/ns/1.0"
JLPTEI_NS = "http://jewishliturgy.org/ns/jlptei/2"
J_TRANSCLUDE = f"{{{JLPTEI_NS}}}transclude"
#: What a walk can fail on that the compile fails on too: a bad range or control, a file
#: missing or malformed. Reported, never raised.
_WALK_ERRORS = (ValueError, OSError, etree.XMLSyntaxError)

Destination = Literal["print", "electronic"]
DESTINATIONS: tuple[Destination, ...] = ("print", "electronic")

#: How many places a problem lists in the report; the count gives the rest.
_PLACES_SHOWN = 10


@dataclass
class Place:
    """Where a transclusion stands, and the chain of transclusions that reached it."""

    project: str
    file_name: str
    element_path: str
    via: list[str] = field(default_factory=list)

    def describe(self) -> str:
        return f"{self.project}/{self.file_name} {self.element_path}"


@dataclass
class BookProblem:
    """One reason the book would not compile, or a warning about how it would."""

    severity: Literal["error", "warning"]
    #: settings-invalid | unresolved-transclusion | target-not-found | transclusion-error
    #: | transclusion-cycle | coarsened
    code: str
    message: str
    fix: str | None = None
    urn: str | None = None
    #: Projects that carry the URN, any of which would resolve it.
    suggested_projects: list[str] = field(default_factory=list)
    #: The last project of the transclusion priority, after which to add one of them.
    add_after: str | None = None
    #: Features ("fs/feature") that, declared false, leave the transclusion out of every
    #: place and destination it was met in.
    leave_out: list[str] = field(default_factory=list)
    #: The destinations whose compile would meet it.
    destinations: list[str] = field(default_factory=list)
    places: list[Place] = field(default_factory=list)

    def to_json(self) -> dict:
        return asdict(self)


class _Declared:
    """The active settings, with one feature declared otherwise: what declaring it would do."""

    def __init__(self, settings, fs_type: str, feature_name: str, value):
        self._settings, self._feature, self._value = (
            settings,
            (fs_type, feature_name),
            value,
        )

    def get_active_setting(self, fs_type: str, feature_name: str):
        if (fs_type, feature_name) == self._feature:
            return self._value
        return self._settings.get_active_setting(fs_type, feature_name)


class _Walk:
    """The transclusions one destination's compile would resolve, and those that fail."""

    def __init__(
        self,
        settings_file: Path,
        settings: SettingsYaml,
        destination: Destination,
        project_directory: Path,
        reference_db: ReferenceDatabase,
    ):
        self.destination = destination
        self.reference_db = reference_db
        self.resolver = UrnResolver(reference_db)
        self.linear_data = LinearData(defer_reader_settings=destination == "electronic")
        load_settings(
            settings_file,
            linear_data=self.linear_data,
            project_directory=project_directory,
            project=settings.book.project,
        )
        if not self.linear_data.project_priority:
            # As the compiler does: with no priority, the book's own project.
            self.linear_data.project_priority = [settings.book.project]
        self.problems: dict[tuple[str, str], BookProblem] = {}
        self._has_transclusions: dict[tuple[str, str], bool] = {}
        self._conditionals: dict[str, ElementBase] = {}

    @property
    def priority(self) -> list[str]:
        return self.linear_data.project_priority

    def run(self, project: str, file_name: str) -> None:
        try:
            self._walk_range(project, file_name, None, None, None, [])
        except _WALK_ERRORS as exc:
            self._record(
                BookProblem(
                    severity="error",
                    code="transclusion-error",
                    message=f"{project}/{file_name} cannot be compiled: {exc}",
                ),
                lambda: Place(project=project, file_name=file_name, element_path="/"),
            )

    def _file_has_transclusions(self, processor: CompilerProcessor) -> bool:
        key = (processor.project, processor.file_name)
        if key not in self._has_transclusions:
            self._has_transclusions[key] = (
                next(processor.root_tree.iter(J_TRANSCLUDE), None) is not None
            )
        return self._has_transclusions[key]

    def _walk_range(
        self,
        project: str,
        file_name: str,
        from_start: str | None,
        to_end: str | None,
        include_tail: bool | None,
        via: list[str],
    ) -> None:
        processor = CompilerProcessor(
            project,
            file_name,
            linear_data=self.linear_data,
            reference_database=self.reference_db,
        )
        # Settled before anything is skipped: a stale path fails the compile whatever the
        # range holds.
        start, end = processor._get_start_and_end_elements_from_ranges(
            from_start, to_end
        )
        if not self._file_has_transclusions(processor):
            return
        # What _wording_options reads to tell which alternate wordings the range holds.
        processor.start_element, processor.end_element = start, end
        context = _ProcessingContext(
            project=project,
            file_name=file_name,
            element_path=None,
            from_start=from_start,
            to_end=to_end,
            before_start=start is not None,
            after_end=False,
            include_tail_after_end=bool(include_tail),
            inside_deepest_common_ancestor=False,
            command=_ProcessingCommand.COPY_AND_RECURSE,
        )
        state = {"done": False}

        def visit(element: ElementBase) -> None:
            if state["done"] or not isinstance(element.tag, str):
                return
            if element is start:
                context["before_start"] = False
            # The compiler's order: a false scope omits all but the controls, which keep the
            # scope stack; then declarations; then conditionals; then the element itself.
            if (
                processor._should_skip_conditional_content()
                and element.tag not in CONDITIONAL_CONTROL_TAGS
            ):
                pass
            elif processor._handle_settings_element(element):
                pass
            elif processor._handle_conditional_element(element)[0]:
                if element.tag == J_CONDITIONAL:
                    # Which element opened the scope, for the remedy (_paratext_gates).
                    scope = self.linear_data.conditional_scope_stack[-1]
                    self._conditionals[scope.scoped_id] = element
            elif element.tag == J_TRANSCLUDE:
                if not context["before_start"]:
                    self._check_transclusion(processor, element, via)
            elif not context["before_start"] and self._replaced_instruction(
                processor, element, via
            ):
                pass
            else:
                # Only the reading the settings select: an abbreviation's expansion or
                # not, an error's correction or not, the alternate wordings declared.
                for child in processor._reading_children(element):
                    visit(child)
            if element is end:
                state["done"] = True

        with (
            processor._conditional_settings_checkpoint(),
            processor._processing_frame(context),
        ):
            visit(processor.root_tree)

    def _replaced_instruction(
        self, processor: CompilerProcessor, element: ElementBase, via: list[str]
    ) -> bool:
        """Walk the instruction the compile puts in place of ``element``, if it replaces it.

        A rubric whose URN a project ranked above its own in ``priority.instructions``
        also carries is replaced by that project's version (CompilerProcessor._annotate):
        its own content is never compiled, and the replacement's is. A rubric from a
        project the list leaves out, with no listed version, is left out, and nothing in
        it is walked.
        """
        if (
            element.tag != f"{{{TEI_NS}}}note"
            or element.get("type") not in RUBRIC_NOTE_TYPES
        ):
            return False
        priority = self.linear_data.instruction_priority
        if priority is None:
            return False
        corresp = element.get("corresp")
        chosen = (
            UrnResolver.prioritize_range(
                rubric_versions(self.resolver.resolve(corresp)), priority
            )
            if corresp
            else None
        )
        if processor.project in priority and (
            chosen is None
            or priority.index(processor.project) <= priority.index(chosen.project)
        ):
            return False
        if not chosen:
            return True
        self._walk_range(
            chosen.project,
            chosen.file_name,
            chosen.element_path,
            chosen.element_path,
            False,
            via + [corresp],
        )
        return True

    def _place(self, processor: CompilerProcessor, element, via) -> Place:
        return Place(
            project=processor.project,
            file_name=processor.file_name,
            element_path=element.getroottree().getpath(element),
            via=list(via),
        )

    def _paratext_gates(self) -> list[tuple[str, str]]:
        """Paratext features which, declared false, leave out the element being visited.

        Front matter is gated on opensiddur:paratext, and a book whose front matter only
        another project carries can leave it out instead of adding that project. A feature
        is offered only if declaring it false makes one of the scopes around the element
        false, and only if the document does not declare it itself: then the settings
        cannot change it.
        """
        features: set[tuple[str, str]] = set()
        for scope in self.linear_data.conditional_scope_stack:
            conditional = self._conditionals.get(scope.scoped_id)
            if conditional is None:
                continue
            node = parse_condition_element(conditional)
            for fs_type, feature in condition_features(node):
                if fs_type != FS_PARATEXT:
                    continue
                entry = get_active_setting_entry(self.linear_data, fs_type, feature)
                if entry is not None and entry.source == "declared":
                    continue
                if (
                    evaluate_condition(node, _Declared(self, fs_type, feature, False))
                    == TriState.FALSE
                ):
                    features.add((fs_type, feature))
        return sorted(features)

    def get_active_setting(self, fs_type: str, feature_name: str):
        entry = get_active_setting_entry(self.linear_data, fs_type, feature_name)
        return entry.value if entry is not None else None

    def _record(self, problem: BookProblem, place) -> None:
        # Errors in the text are told apart by what they say; the rest by their URN.
        key = (
            problem.code,
            problem.message
            if problem.code == "transclusion-error"
            else problem.urn or problem.message,
        )
        existing = self.problems.setdefault(key, problem)
        if existing is not problem:
            # A remedy has to leave out the transclusion everywhere it stands.
            existing.leave_out = [
                f for f in existing.leave_out if f in problem.leave_out
            ]
        existing.places.append(place())

    def _check_transclusion(
        self, processor: CompilerProcessor, element: ElementBase, via: list[str]
    ) -> None:
        target = element.get("target") or ""
        target_end = element.get("targetEnd")

        def place() -> Place:
            # Only for a problem: a path for every transclusion walked is most of the time.
            return self._place(processor, element, via)

        try:
            flow.validate_call(element)
            resolved = processor._get_start_and_end_from_ranges(
                target,
                target_end,
                allow_coarsening=not flow.requested(element),
            )
        except UnresolvedTarget as error:
            # As the compile does: in an electronic book, a target missing from a scope print
            # would leave out leaves out the rest of that scope, and is no failure.
            if processor._settle_unavailable_scope(error):
                return
            self._record(self._unresolved(processor, target, target_end), place)
            return
        except ValueError as exc:
            self._record(
                BookProblem(
                    severity="error",
                    code="transclusion-error",
                    message=f"The transclusion of {target} cannot be compiled: {exc}",
                    urn=target,
                ),
                place,
            )
            return
        named_project = split_project(target)[1]
        priority = [named_project] if named_project else self.priority
        if not flow.exact_block_pointer(target) and not UrnResolver.prioritize_range(
            self.resolver.resolve_range(target), priority
        ):
            self._record(
                BookProblem(
                    severity="warning",
                    code="coarsened",
                    message=(
                        f"No transclusion source carries {target}, so the whole verse that "
                        "contains it is used, which is more text than it asks for."
                    ),
                    urn=target,
                ),
                place,
            )
        start, end = resolved.start, resolved.end
        end_path = end.end_element_path or end.element_path
        key = (start.project, start.file_name, start.element_path, end_path)
        chain = self.linear_data.transclusion_chain
        if key in chain:
            self._record(
                BookProblem(
                    severity="error",
                    code="transclusion-cycle",
                    message=(
                        f"The transclusion of {target} includes itself, through "
                        + " → ".join(via + [target])
                    ),
                    urn=target,
                ),
                place,
            )
            return
        chain.append(key)
        try:
            self._walk_range(
                start.project,
                start.file_name,
                start.element_path,
                end_path,
                end.end_includes_tail,
                via + [target],
            )
        except _WALK_ERRORS as exc:
            self._record(
                BookProblem(
                    severity="error",
                    code="transclusion-error",
                    message=f"The transclusion of {target} cannot be compiled: {exc}",
                    urn=target,
                ),
                place,
            )
        finally:
            chain.pop()

    def _unresolved(
        self, processor: CompilerProcessor, target: str, target_end: str | None
    ) -> BookProblem:
        bare, named_project = split_project(target)
        try:
            carriers = sorted({r.project for r in self.resolver.resolve_range(bare)})
        except ValueError:
            carriers = []
        if target_end and carriers:
            # The end is resolved in the start's project, in the same file.
            ends = {(r.project, r.file_name) for r in self.resolver.resolve(target_end)}
            carriers = [
                p
                for p in carriers
                if any(
                    (r.project, r.file_name) in ends
                    for r in self.resolver.resolve(bare)
                    if r.project == p
                )
            ]
        if named_project:
            return BookProblem(
                severity="error",
                code="target-not-found",
                message=(
                    f"{target} names the project {named_project}, which does not carry "
                    f"{bare}. This is a mistake in the text, not in the settings."
                ),
                urn=target,
                suggested_projects=carriers,
            )
        priority = self.priority
        if carriers and any(p in priority for p in carriers) and target_end:
            # The start resolved; it is the end that its project lacks.
            return BookProblem(
                severity="error",
                code="target-not-found",
                message=(
                    f"The transclusion of {target} ends at {target_end}, which the project "
                    "carrying its start does not have. This is a mistake in the text, not "
                    "in the settings."
                ),
                urn=target,
            )
        if not carriers:
            return BookProblem(
                severity="error",
                code="target-not-found",
                message=(
                    f"No project carries {target}. This is a mistake in the text, not in "
                    "the settings."
                ),
                urn=target,
            )
        listed = ", ".join(priority)
        gates = self._paratext_gates()
        return BookProblem(
            severity="error",
            code="unresolved-transclusion",
            message=(
                f"The book includes {target}, which none of its transclusion sources "
                f"({listed}) carries. It is in {', '.join(carriers)}."
            ),
            urn=target,
            suggested_projects=carriers,
            add_after=priority[-1],
            leave_out=[f"{fs}/{feature}" for fs, feature in gates],
        )


def _fix_text(problem: BookProblem) -> str | None:
    """The readable remedy for an unresolved transclusion, from its structured parts."""
    if problem.code != "unresolved-transclusion" or not problem.suggested_projects:
        return problem.fix
    carriers = problem.suggested_projects
    fix = (
        f"Add {carriers[0]}"
        if len(carriers) == 1
        else f"Add one of {', '.join(carriers)}"
    ) + f" to priority.transclusion, after {problem.add_after}."
    if problem.leave_out:
        fix += (
            " Or leave it out by declaring "
            + " or ".join(f"{feature}: false" for feature in problem.leave_out)
            + "."
        )
    return fix


def _settings_problems(error: ValidationError) -> list[BookProblem]:
    problems = []
    for item in error.errors():
        location = ".".join(str(part) for part in item["loc"]) or "settings"
        problems.append(
            BookProblem(
                severity="error",
                code="settings-invalid",
                message=f"{location}: {item['msg']}",
            )
        )
    return problems


def destinations_for(formats) -> tuple[Destination, ...]:
    """The compiles a book's formats need: print for pdf, electronic for html."""
    return tuple(
        destination
        for destination, output in (("print", "pdf"), ("electronic", "html"))
        if output in formats
    )


def check_book(
    settings_file: Path,
    *,
    project_directory: Path | None = None,
    reference_db: ReferenceDatabase | None = None,
    destinations: tuple[Destination, ...] | None = None,
) -> list[BookProblem]:
    """Every problem that would stop ``settings_file``'s book compiling, and warnings.

    ``destinations`` defaults to those the settings' ``formats`` are built for. Errors come
    first, then warnings; within each, in the order the walk met them.
    """
    project_directory = Path(project_directory or PROJECT_DIRECTORY).resolve()
    try:
        data = yaml.safe_load(Path(settings_file).read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        return [
            BookProblem(
                severity="error",
                code="settings-invalid",
                message=f"The settings file cannot be read: {exc}",
            )
        ]
    try:
        settings = validate_settings(
            data, project_directory=project_directory, resolve_fonts=False
        )
    except ValidationError as exc:
        return _settings_problems(exc)
    if settings.book is None:
        return [
            BookProblem(
                severity="error",
                code="settings-invalid",
                message="book: the settings name no book to compile",
            )
        ]
    if destinations is None:
        destinations = destinations_for(settings.formats)
    reference_db = reference_db or ReferenceDatabase()
    merged: dict[tuple[str, str], BookProblem] = {}
    for destination in destinations:
        walk = _Walk(
            Path(settings_file), settings, destination, project_directory, reference_db
        )
        walk.run(settings.book.project, settings.book.file_name)
        for key, problem in walk.problems.items():
            if key in merged:
                existing = merged[key]
                existing.destinations.append(destination)
                # A remedy that only one destination accepts is not a remedy for both.
                existing.leave_out = [
                    f for f in existing.leave_out if f in problem.leave_out
                ]
                continue
            problem.destinations = [destination]
            merged[key] = problem
    problems = list(merged.values())
    for problem in problems:
        problem.fix = _fix_text(problem)
    return [p for p in problems if p.severity == "error"] + [
        p for p in problems if p.severity == "warning"
    ]


def format_report(
    problems: list[BookProblem],
    settings_file: Path,
    destinations: tuple[Destination, ...] = DESTINATIONS,
) -> str:
    """The readable report: one numbered block per problem, then a summary line."""
    errors = sum(p.severity == "error" for p in problems)
    warnings = len(problems) - errors
    lines = [f"Settings check of {settings_file}"]
    if not problems:
        lines.append("No problems found.")
    for number, problem in enumerate(problems, start=1):
        lines.append("")
        lines.append(f"{number}. [{problem.severity}] {problem.message}")
        if problem.fix:
            lines.append(f"   Fix: {problem.fix}")
        if problem.destinations and set(problem.destinations) != set(destinations):
            lines.append(f"   Only in the {', '.join(problem.destinations)} compile.")
        for place in problem.places[:_PLACES_SHOWN]:
            lines.append(f"   At {place.describe()}")
            if place.via:
                lines.append(f"      via {' → '.join(place.via)}")
        if len(problem.places) > _PLACES_SHOWN:
            lines.append(f"   …and {len(problem.places) - _PLACES_SHOWN} more places.")
    lines.append("")
    lines.append(
        f"{errors} error{'s' if errors != 1 else ''}, "
        f"{warnings} warning{'s' if warnings != 1 else ''}."
    )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("settings", type=Path, help="The settings file to check.")
    parser.add_argument(
        "--json", type=Path, help="Also write the problems to this file, as JSON."
    )
    parser.add_argument(
        "--destination",
        action="append",
        choices=DESTINATIONS,
        help="A destination the book is compiled for (repeatable; default: those its "
        "formats need).",
    )
    parser.add_argument("--reference-db", type=Path, help="The reference database.")
    parser.add_argument(
        "--project-directory",
        type=Path,
        help="Base directory containing project subdirectories.",
    )
    args = parser.parse_args(argv)
    destinations = tuple(dict.fromkeys(args.destination)) if args.destination else None
    reference_db = ReferenceDatabase(args.reference_db) if args.reference_db else None
    problems = check_book(
        args.settings,
        project_directory=args.project_directory,
        reference_db=reference_db,
        destinations=destinations,
    )
    if destinations is None:
        try:
            data = yaml.safe_load(args.settings.read_text(encoding="utf-8")) or {}
            destinations = destinations_for(data.get("formats") or ("pdf", "html"))
        except (OSError, yaml.YAMLError, AttributeError):
            destinations = DESTINATIONS
    sys.stdout.write(format_report(problems, args.settings, destinations))
    if args.json:
        args.json.write_text(
            json.dumps(
                {"problems": [p.to_json() for p in problems]},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
    return 2 if any(p.severity == "error" for p in problems) else 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
