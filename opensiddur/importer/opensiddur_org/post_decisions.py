"""Decisions about single posts, from ``post_decisions.yaml``.

The rules in ``specs/OPENSIDDUR_ORG_IMPORT.md`` settle most posts. A post they read wrongly, or
leave open, is decided once by a person and recorded here, so the question is not asked again.
"""

from __future__ import annotations

import functools
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from opensiddur.importer.opensiddur_org.divine_names import MarkFix
from opensiddur.importer.opensiddur_org.ligatures import LigatureDecision

DECISIONS_PATH = Path(__file__).parent / "post_decisions.yaml"


@dataclass(frozen=True)
class Layout:
    """Where a post that does not use the site's toggleable tables keeps its text. Each is an
    XPath over the post's content."""

    #: The elements holding the text, in order: a ``table`` (its columns are the text's
    #: languages) or a ``div[@lang]`` (a text in one language). Each is a table of the post.
    text: tuple[str, ...] = ()
    #: A table whose columns are the post's introduction, one language each. Each language's
    #: goes in the project of that language.
    introduction: str | None = None
    #: Column (from 1) of the text tables -> a header for each of its cell's parts in turn: the
    #: text before its first paragraph, then each ``p``. ``None`` drops a part.
    split: dict[int, tuple[str | None, ...]] = field(default_factory=dict)
    #: What follows the text credits where it was first published: a source, not notes.
    credit_after: bool = False
    #: An element of the post's own words quoting a text already in the collection -> that
    #: text's URN. It is transcluded where it stands rather than copied, so a book sets the
    #: edition it prefers.
    transclusions: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class SourceBook:
    """The printed book a post's text was digitised from, where the export gives it only as a
    link or in prose: the work its projects cite."""

    title: str
    url: str = ""
    publisher: str = ""
    pub_place: str = ""
    #: ISO, or ``start/end``.
    date: str = ""
    #: The profile the site credits the publisher under, as if an author.
    publisher_profile: str = ""


@dataclass(frozen=True)
class PostDecisions:
    #: Post ID -> why it is out of scope.
    out_of_scope: dict[int, str] = field(default_factory=dict)
    #: Post ID -> column header -> the column's language (BCP 47).
    column_languages: dict[int, dict[str, str]] = field(default_factory=dict)
    #: Post ID -> colour (as its style writes it, lowercased) -> what it means.
    colours: dict[int, dict[str, str]] = field(default_factory=dict)
    #: Post ID -> what it is: an essay about the passages it quotes.
    essays: dict[int, str] = field(default_factory=dict)
    #: Post ID -> where its text is, for a post whose layout the rules cannot read.
    layouts: dict[int, Layout] = field(default_factory=dict)
    #: Post ID -> an editor's profile slug -> the kind of work it credits: ``source`` (it made
    #: a new document, credited in the source bibl) or ``digitization`` (part of digitising
    #: one, credited in a respStmt). Translators and transcribers are never decided: see
    #: ``contributors.py``.
    credit_kinds: dict[int, dict[str, str]] = field(default_factory=dict)
    #: Post ID -> column key (``en``, ``en/rhyming``) -> the profile slugs, as the post
    #: credits them, of the people who translated it; empty when the post names no one. For a post with more than
    #: one translation column whose headers do not name their translators (see
    #: ``contributors.column_translators``).
    column_credits: dict[int, dict[str, tuple[str, ...]]] = field(default_factory=dict)
    #: Post ID -> column key -> the date of the document that column is (ISO, or
    #: ``start/end``): a printed translation's, which the export does not give.
    column_dates: dict[int, dict[str, str]] = field(default_factory=dict)
    #: Post ID -> the title field of its projects' names, where the rules would give two
    #: posts of one work different titles.
    project_titles: dict[int, str] = field(default_factory=dict)
    #: Post ID -> column key -> the profile slugs of the authors of the work that column is,
    #: where they are not every author the post credits (a column that is another author's
    #: work, such as Saadiah's Arabic beside the Psalm).
    column_authors: dict[int, dict[str, tuple[str, ...]]] = field(default_factory=dict)
    #: Post ID -> the language of each part of its title, in order, where the script does
    #: not tell (a German title beside an English one).
    title_languages: dict[int, tuple[str, ...]] = field(default_factory=dict)
    #: Post ID -> the book its text was digitised from (:class:`SourceBook`).
    source_books: dict[int, SourceBook] = field(default_factory=dict)
    #: Post ID -> marks of a name of God that run past the name into the words around it, and
    #: the names in each that are marked instead (none: the mark holds no name).
    divine_name_marks: dict[int, tuple[MarkFix, ...]] = field(default_factory=dict)
    #: Post ID -> text with a Yiddish ligature where the post's language does not spell with
    #: them, and what it is: in another language, or Hebrew spelled the Yiddish way.
    ligatures: dict[int, tuple[LigatureDecision, ...]] = field(default_factory=dict)


NO_DECISIONS = PostDecisions()


def load_post_decisions(path: Path = DECISIONS_PATH) -> PostDecisions:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return PostDecisions(
        out_of_scope={
            int(k): str(v) for k, v in (data.get("out_of_scope") or {}).items()
        },
        column_languages={
            int(post_id): {str(header): str(lang) for header, lang in headers.items()}
            for post_id, headers in (data.get("column_languages") or {}).items()
        },
        colours={
            int(post_id): {
                str(colour).lower(): str(meaning) for colour, meaning in colours.items()
            }
            for post_id, colours in (data.get("colours") or {}).items()
        },
        essays={int(k): str(v) for k, v in (data.get("essays") or {}).items()},
        layouts={int(k): _layout(v) for k, v in (data.get("layouts") or {}).items()},
        credit_kinds={
            int(post_id): {
                str(slug): _credit_kind(kind) for slug, kind in kinds.items()
            }
            for post_id, kinds in (data.get("credit_kinds") or {}).items()
        },
        column_credits={
            int(post_id): {
                str(key): _slugs(slugs) for key, slugs in (columns or {}).items()
            }
            for post_id, columns in (data.get("column_credits") or {}).items()
        },
        column_dates={
            int(post_id): {
                str(key): _date(date) for key, date in (columns or {}).items()
            }
            for post_id, columns in (data.get("column_dates") or {}).items()
        },
        project_titles={
            int(k): _title(v) for k, v in (data.get("project_titles") or {}).items()
        },
        column_authors={
            int(post_id): {
                str(key): _slugs(slugs) for key, slugs in (columns or {}).items()
            }
            for post_id, columns in (data.get("column_authors") or {}).items()
        },
        title_languages={
            int(k): tuple(str(lang) for lang in (v or ()))
            for k, v in (data.get("title_languages") or {}).items()
        },
        source_books={
            int(k): _source_book(v) for k, v in (data.get("source_books") or {}).items()
        },
        divine_name_marks={
            int(post_id): tuple(
                MarkFix(
                    marked=" ".join(str(fix["marked"]).split()),
                    names=tuple(str(n) for n in fix.get("names") or ()),
                    before=str(fix.get("before") or ""),
                    after=str(fix.get("after") or ""),
                )
                for fix in fixes
            )
            for post_id, fixes in (data.get("divine_name_marks") or {}).items()
        },
        ligatures={
            int(post_id): tuple(_ligature_decision(entry) for entry in entries)
            for post_id, entries in (data.get("ligatures") or {}).items()
        },
    )


def _ligature_decision(entry: dict[str, Any]) -> LigatureDecision:
    decision = LigatureDecision(
        text=str(entry["text"]),
        lang=str(entry.get("lang") or ""),
        scope=str(entry.get("scope") or ""),
        spell=bool(entry.get("spell")),
    )
    if not decision.lang and not decision.spell:
        raise ValueError(f"ligatures: {entry!r} needs lang or spell")
    return decision


CREDIT_KINDS = ("source", "digitization")

_ISO = r"-?\d{4}(?:-\d{2}(?:-\d{2})?)?"
_DATE = re.compile(rf"^{_ISO}(?:/{_ISO})?$")
_TITLE = re.compile(r"^[a-z0-9]+(?:_[a-z0-9]+)*$")


def _slugs(value: object) -> tuple[str, ...]:
    """A ``column_credits`` entry: a list of profile slugs; one slug alone, or none, is read
    as such rather than as the letters of a string."""
    if value is None:
        return ()
    if isinstance(value, str):
        return (value,)
    return tuple(str(slug) for slug in value)


def _date(value: object) -> str:
    date = str(value)
    if not _DATE.match(date):
        raise ValueError(f"column_dates: {date!r} is not an ISO date or start/end")
    return date


def _source_book(data: dict) -> SourceBook:
    if not data or not data.get("title"):
        raise ValueError(f"source_books: {data!r} has no title")
    return SourceBook(
        title=str(data["title"]),
        url=str(data.get("url") or ""),
        publisher=str(data.get("publisher") or ""),
        pub_place=str(data.get("pub_place") or ""),
        date=_date(data["date"]) if data.get("date") else "",
        publisher_profile=str(data.get("publisher_profile") or ""),
    )


def _title(value: object) -> str:
    title = str(value)
    if not _TITLE.match(title):
        raise ValueError(
            f"project_titles: {title!r} is not lowercase ASCII words joined by _"
        )
    return title


def _credit_kind(value: object) -> str:
    kind = str(value)
    if kind not in CREDIT_KINDS:
        raise ValueError(
            f"credit_kinds: {kind!r} is not one of {', '.join(CREDIT_KINDS)}"
        )
    return kind


def _layout(data: dict) -> Layout:
    return Layout(
        text=tuple(str(x) for x in data.get("text") or ()),
        introduction=data.get("introduction"),
        split={
            int(column): tuple(None if h is None else str(h) for h in headers)
            for column, headers in (data.get("split") or {}).items()
        },
        credit_after=bool(data.get("credit_after")),
        transclusions={
            str(path): str(urn)
            for path, urn in (data.get("transclusions") or {}).items()
        },
    )


@functools.cache
def default_post_decisions() -> PostDecisions:
    return load_post_decisions()
