"""Credits: who made each imported text, and under which contributor URN.

opensiddur.org gives one person a WordPress user per role: "Isaac Gantwerk Mayer",
"Isaac Gantwerk Mayer (translation)", "Isaac Gantwerk Mayer (transcription & naqdanut)".
The export's ``contributors_by_id.json`` ties them together with ``sibling_ids`` and names
each user's role in ``role_label``. A person gets one URN, from the slug of their user with
no role: ``urn:x-opensiddur:contributor:opensiddur.org/isaac-gantwerk-mayer``. The URN
claims only that the person has a profile on opensiddur.org, so every coauthor the site
credits gets it, wherever they are credited.

Where a credit goes depends on the work it credits, not on the person:

- Work that **made a new document** is credited in the source ``tei:bibl``: the original's
  authors (a coauthor without a role) and its translators. A
  translation is a new document whether it was printed or made for the Open Siddur.
- Work that **digitised a document from another source** is credited in a ``tei:respStmt``
  in the header: transcription and naqdanut, imaging. A transcriber always transcribed
  from something else, whoever they are and whenever they did it.
- **Editing and emendation** can be either: an emended text can be a new version (Alex and
  Peri Sinclair's Eshet Ḥayil, with verses replaced). Each is decided per post in
  ``post_decisions.yaml`` (``credit_kinds``); :func:`undecided_credits` names those with no
  decision, which are credited as digitising until decided.

``schema/JLPTEI-3.md`` ("Contributors and contributor URNs") draws the same line.

Every ``opensiddur.org`` contributor URN must be registered in
``specs/urn_registry/contributor.jsonl``. ``convert --register`` adds the missing lines
from the export (:func:`candidate_line`).
"""

from __future__ import annotations

import html
import json
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from opensiddur.common.bidi import strip_bidi_formatting
from opensiddur.common.urn_registry import REGISTRY_DIRECTORY
from opensiddur.importer.opensiddur_org.parse_post import Coauthor, Column, Post

CONTRIBUTOR_PREFIX = "urn:x-opensiddur:contributor:opensiddur.org/"

#: Words in a role qualifier -> the JLPTEI ``resp/@key`` and its display text. Checked in
#: order; the first match wins.
ROLE_KEYS: tuple[tuple[str, str, str], ...] = (
    ("translat", "trl", "Translated by"),
    ("transcri", "trc", "Transcribed by"),
    ("naqdan", "trc", "Transcribed by"),
    ("emend", "edt", "Edited by"),
    ("amend", "edt", "Edited by"),
    ("imaging", "fac", "Facsimile by"),
)

#: Which kinds of column each responsibility is credited on. A transcriber made the source
#: text; a translator made the translation. Anything else is credited everywhere.
RESP_COLUMN_ROLES: dict[str, frozenset[str]] = {
    "trl": frozenset({"translation", "adaptation"}),
    "trc": frozenset(
        {"source", "transliteration", "hebraization", "reconstruction", ""}
    ),
}


@dataclass(frozen=True)
class Credit:
    key: str
    resp: str
    name: str
    slug: str

    @property
    def urn(self) -> str:
        return CONTRIBUTOR_PREFIX + self.slug


#: Names the site gives to a coauthor it cannot name. They are credited with nothing.
PLACEHOLDER_SLUGS = frozenset({"unknown", "anonymous"})


#: The kinds of work a credit can be decided to be (``credit_kinds`` in
#: ``post_decisions.yaml``): a new document (``source``) or the digitising of one
#: (``digitization``).
SOURCE, DIGITIZATION = "source", "digitization"

#: Responsibilities that make a new document, and that digitise one, whatever the post. Any
#: other (editing) is decided per post.
NEW_DOCUMENT_KEYS = frozenset({"trl"})
#: The responsibility a translation column credits, each to the columns they translated.
TRANSLATOR_KEYS = frozenset({"trl"})
#: The kinds of column a translator made.
TRANSLATION_ROLES = frozenset(RESP_COLUMN_ROLES["trl"])
DIGITIZATION_KEYS = frozenset({"trc", "fac"})


@dataclass(frozen=True)
class Credits:
    """A post's credits: who digitised the text (``responsibilities``, header
    ``respStmt``), the original's authors and the people whose work made the document it is
    (``authors`` and ``source_responsibilities``, both in the source bibl)."""

    responsibilities: tuple[Credit, ...]
    authors: tuple[Credit, ...]
    source_responsibilities: tuple[Credit, ...] = ()
    #: Each coauthor's profile slug -> the slug of the person behind it.
    people: dict[str, str] = field(default_factory=dict, compare=False)
    #: The person slugs of those credited who have died: a translation one of them made was
    #: printed before the site, not made for it.
    deceased: frozenset[str] = frozenset()

    def for_column_role(self, role: str) -> tuple[Credit, ...]:
        """The header credits of a column of this kind."""
        return _for_role(self.responsibilities, role)

    def source_for_column_role(self, role: str) -> Credits:
        """The credits a column of this kind cites its source with: a translation's bibl
        names its translator, the original's does not."""
        return Credits(
            (),
            self.authors,
            _for_role(self.source_responsibilities, role),
            self.people,
            self.deceased,
        )

    def source_for_column(self, post: Post, column: Column) -> Credits:
        """As :meth:`source_for_column_role`, naming only the translators of this column when
        the post says who translated which (:func:`column_translators`). A decision can also
        credit a translator on a source column: a printed translation the post digitises."""
        authors = self.authors
        if column.key in post.column_authors:
            decided = {
                self.people.get(slug, slug) for slug in post.column_authors[column.key]
            }
            authors = tuple(credit for credit in self.authors if credit.slug in decided)
        chosen = column_translators(post, column)
        if chosen is None:
            role = self.source_for_column_role(column.role)
            return Credits(
                (), authors, role.source_responsibilities, self.people, self.deceased
            )
        slugs = {self.people.get(c.profile_slug, c.profile_slug) for c in chosen}
        return Credits(
            (),
            authors,
            tuple(
                credit
                for credit in self.source_responsibilities
                if (
                    credit.slug in slugs
                    if credit.key in TRANSLATOR_KEYS
                    else bool(_for_role((credit,), column.role))
                )
            ),
            self.people,
            self.deceased,
        )

    def everyone(self) -> tuple[Credit, ...]:
        return self.responsibilities + self.authors + self.source_responsibilities


def _for_role(credits: tuple[Credit, ...], role: str) -> tuple[Credit, ...]:
    return tuple(
        credit
        for credit in credits
        if credit.key not in RESP_COLUMN_ROLES or role in RESP_COLUMN_ROLES[credit.key]
    )


#: Decisions about profiles: ``not_credited`` lists those that are not agents of any kind.
CONTRIBUTOR_DECISIONS_PATH = Path(__file__).parent / "contributor_decisions.yaml"


def load_not_credited(path: Path = CONTRIBUTOR_DECISIONS_PATH) -> frozenset[str]:
    """The profiles credited with nothing although they are not placeholders: a text
    tradition such as the Mesorah. A collective or a corporation is credited."""
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return frozenset(str(slug) for slug in (data.get("not_credited") or {}))


class Contributors:
    """The export's ``contributors_by_id.json``, indexed by slug."""

    def __init__(
        self,
        by_id: dict[str, dict[str, Any]],
        not_credited: frozenset[str] = frozenset(),
    ):
        self.by_id = by_id
        self.by_slug = {entry.get("author_slug", ""): entry for entry in by_id.values()}
        self.not_credited = not_credited

    @classmethod
    def load(
        cls, path: Path, not_credited: frozenset[str] = frozenset()
    ) -> Contributors:
        return cls(json.loads(path.read_text(encoding="utf-8")), not_credited)

    def is_credited(self, profile_slug: str) -> bool:
        """Whether a coauthor is credited at all: not a placeholder ("Unknown") and not a
        profile that is no agent (``not_credited``)."""
        slug = self.person_slug(profile_slug)
        return not (
            slug in PLACEHOLDER_SLUGS
            or slug in self.not_credited
            or profile_slug in self.not_credited
        )

    def person_slug(self, profile_slug: str) -> str:
        """The slug of the person behind a role-specific user: their user with no role."""
        entry = self.by_slug.get(profile_slug)
        if entry is None:
            return profile_slug
        if not entry.get("role_label"):
            return entry.get("author_slug") or profile_slug
        for sibling_id in _sibling_ids(entry):
            sibling = self.by_id.get(str(sibling_id))
            if sibling and not sibling.get("role_label"):
                return sibling.get("author_slug") or profile_slug
        return entry.get("author_slug") or profile_slug

    def display_name(self, profile_slug: str, fallback: str) -> str:
        entry = self.by_slug.get(self.person_slug(profile_slug))
        # The site keeps some names entity-encoded ("&#x250;&#x324;matai").
        name = html.unescape((entry or {}).get("display_name") or fallback)
        return re.sub(r"\s*\([^()]*\)\s*$", "", name).strip()

    def death_date(self, profile_slug: str) -> str:
        return str((self.by_slug.get(profile_slug) or {}).get("death_date") or "")

    def is_deceased(self, profile_slug: str) -> bool:
        """Whether the site lists the person among the deceased: a death date, or the
        account's ``status`` ``inactive`` (the WordPress role the site groups as
        "Deceased"; living contributors are ``active``)."""
        entry = self.by_slug.get(profile_slug) or {}
        return bool(entry.get("death_date")) or entry.get("status") == "inactive"


def _sibling_ids(entry: dict[str, Any]) -> list[int]:
    value = entry.get("sibling_ids") or []
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            return []
    return [int(v) for v in value if str(v).isdigit()]


#: A column header that names who translated it: "Translation of Yosef Goldman (English)",
#: "Tanslation by Rabbi David Nelson (English)", "1902 Translation, Berthold Feiwel (German)".
_HEADER_CREDIT = re.compile(
    r"\b(?:t\w*nslat\w*|adapt\w*)\s*(?:\b(?:of|by|from)\b|,)\s*(?P<who>[^()]+)",
    re.IGNORECASE,
)
_NAME_SEPARATORS = re.compile(r"\s*(?:&|\band\b|,|\+)\s*", re.IGNORECASE)
#: Words a header may put before a name that are not part of it.
_HONORIFICS = frozenset(
    {
        "rabbi",
        "rav",
        "rebbe",
        "dr",
        "prof",
        "professor",
        "hakham",
        "haham",
        "mr",
        "mrs",
        "ms",
    }
)


def _name_words(name: str) -> set[str]:
    """A name's words, folded to lowercase ASCII, without initials or honorifics."""
    folded = unicodedata.normalize("NFKD", html.unescape(name))
    folded = "".join(ch for ch in folded if not unicodedata.combining(ch)).lower()
    return {
        word
        for word in re.findall(r"[a-z]+", folded)
        if len(word) > 1 and word not in _HONORIFICS
    }


def translation_columns(post: Post) -> list[Column]:
    """The post's translation columns, each column key once."""
    columns: dict[str, Column] = {}
    for table in post.tables or []:
        for column in table.columns:
            if column.role in TRANSLATION_ROLES:
                columns.setdefault(column.key, column)
    for column in post.columns:
        if column.role in TRANSLATION_ROLES:
            columns.setdefault(column.key, column)
    return list(columns.values())


def _placeholder(coauthor: Coauthor) -> bool:
    return (
        coauthor.profile_slug in PLACEHOLDER_SLUGS
        or coauthor.name.lower() in PLACEHOLDER_SLUGS
    )


def _role_translators(post: Post) -> list[Coauthor]:
    """The coauthors the post credits with a translator's role."""
    return [
        coauthor
        for coauthor in post.coauthors
        if (role := role_key(coauthor.qualifier)) is not None
        and role[0] in TRANSLATOR_KEYS
        and not _placeholder(coauthor)
    ]


#: In a title's clause, words before "by" that make it credit a translation ("Romanian
#: translation by Moses Gaster"); not "transliterated", and not an adaptation, whose maker
#: made a new work of their own.
_TITLE_TRANSLATED = re.compile(r"\btrans(?!lit)", re.IGNORECASE)
_TITLE_TRANS_NAMED = re.compile(
    r"\btrans(?:lated|lation)?\.?\s+(?!by\b)(?P<who>.+)", re.IGNORECASE
)
_TITLE_CLAUSE = re.compile(r"[,()\[\];|–—]")
_TITLE_BY = re.compile(r"\bby\s+(?P<who>.+)", re.IGNORECASE)


def _title_names(post: Post) -> tuple[list[set[str]], list[set[str]]]:
    """The words of each name the post's title credits: (as translator, as author)."""
    titles = [t for t in post.titles if re.search(r"[A-Za-z]", t)]
    translated: list[set[str]] = []
    authored: list[set[str]] = []
    for clause in _TITLE_CLAUSE.split(titles[-1] if titles else ""):
        if match := _TITLE_BY.search(clause):
            target = (
                translated
                if _TITLE_TRANSLATED.search(clause[: match.start()])
                else authored
            )
            target.append(_name_words(match.group("who")))
        elif match := _TITLE_TRANS_NAMED.search(clause):
            translated.append(_name_words(match.group("who")))
    return translated, authored


def _named_in(coauthor: Coauthor, names: list[set[str]]) -> bool:
    own = _name_words(coauthor.name)
    return bool(own) and any(own <= words for words in names if words)


def promoted_translators(post: Post) -> list[Coauthor]:
    """Coauthors the site credits with no role who translated the text: the title credits
    their translation ("Adōn Olam (Romanian translation by Moses Gaster, 1883)"), a column's
    header names them ("Translation by A.I. Cohon"), or a decision does (``column_credits``).
    The site lists a translator who has died as an author; they are credited as translators,
    on their columns."""
    role_less = [
        coauthor
        for coauthor in post.coauthors
        if role_key(coauthor.qualifier) is None and not _placeholder(coauthor)
    ]
    translated, authored = _title_names(post)
    decided = tuple(
        slug for slugs in post.column_translators.values() for slug in slugs
    )
    promoted = []
    for coauthor in role_less:
        if (
            (_named_in(coauthor, translated) and not _named_in(coauthor, authored))
            or any(
                header_translators(column, [coauthor])
                for column in translation_columns(post)
            )
            or _decided(coauthor, decided)
        ):
            promoted.append(coauthor)
    return promoted


def translators(post: Post) -> list[Coauthor]:
    """The coauthors who translated the text, placeholders aside: those the site credits as
    translators, and those it credits with no role who did (:func:`promoted_translators`)."""
    found = _role_translators(post)
    return found + [c for c in promoted_translators(post) if c not in found]


def _decided(coauthor: Coauthor, slugs: tuple[str, ...]) -> bool:
    """Whether a decision names this coauthor, by the profile slug the post credits them
    under (``aharon-varady-translation``). Only the whole slug counts: a prefix of it can be
    someone else's."""
    return coauthor.profile_slug in slugs


def header_translators(column: Column, candidates: list[Coauthor]) -> list[Coauthor]:
    """The people a column's header names as its translators, of ``candidates``."""
    match = _HEADER_CREDIT.search(column.header or "")
    if not match:
        return []
    named = [
        words
        for part in _NAME_SEPARATORS.split(match.group("who"))
        if (words := _name_words(part))
    ]
    return [
        coauthor
        for coauthor in candidates
        if (own := _name_words(coauthor.name)) and any(words <= own for words in named)
    ]


def column_authors(post: Post, column: Column) -> list[Coauthor] | None:
    """The authors of the work a column is, if decided (``column_authors``): a column that
    is another author's work than the rest of the post."""
    if column.key not in post.column_authors:
        return None
    return [c for c in post.coauthors if _decided(c, post.column_authors[column.key])]


def column_translators(post: Post, column: Column) -> list[Coauthor] | None:
    """Who translated a column, or None when every translator the post credits is credited on
    it (or, on a column that is not a translation, none is).

    A decision (``column_credits`` in ``post_decisions.yaml``) wins, on a column of any kind:
    a source column can be a printed translation the post digitises. Then, on a translation
    column, the translators its header names; else all of them. A post with several
    translation columns that says neither is undecided (:func:`undecided_column_credits`)
    until it is decided."""
    candidates = translators(post)
    if column.key in post.column_translators:
        return [
            c for c in candidates if _decided(c, post.column_translators[column.key])
        ]
    if column.role not in TRANSLATION_ROLES:
        return None
    if named := header_translators(column, candidates):
        return named
    return None


_YEAR = re.compile(r"\b\d{4}\b")


def undecided_column_credits(post: Post) -> list[str]:
    """The translation columns of a post for which nothing says who translated them, when
    crediting every translator on each would be wrong: their keys. That is a post with more
    than one translation column and more than one translator, or one translator whose columns
    the headers date apart ("Translation, 1852", "Translation, 2022")."""
    columns = translation_columns(post)
    people = translators(post)
    years = {tuple(_YEAR.findall(column.header or "")) for column in columns}
    if len(columns) < 2 or (
        len({c.profile_slug for c in people}) < 2 and len(years - {()}) < 2
    ):
        return []
    return [
        column.key
        for column in columns
        if column.key not in post.column_translators
        and not header_translators(column, people)
    ]


def role_key(qualifier: str) -> tuple[str, str] | None:
    """The responsibility a role qualifier names, or None when it names no role (some
    qualifiers only tell two people apart: "(Charleston, South Carolina)")."""
    lowered = qualifier.lower()
    for word, key, resp in ROLE_KEYS:
        if word in lowered:
            return key, resp
    return None


def post_credits(
    post: Post, contributors: Contributors, kinds: dict[str, str] | None = None
) -> Credits:
    """The post's credits. ``kinds`` gives, for a coauthor's profile or person slug, the kind
    of work decided for them (:data:`SOURCE` or :data:`DIGITIZATION`)."""
    kinds = kinds or {}
    responsibilities: list[Credit] = []
    source_responsibilities: list[Credit] = []
    authors: list[Credit] = []
    people: dict[str, str] = {}
    deceased: set[str] = set()
    promoted = promoted_translators(post)
    for coauthor in post.coauthors:
        role = role_key(coauthor.qualifier)
        name = contributors.display_name(coauthor.profile_slug, coauthor.name)
        slug = contributors.person_slug(coauthor.profile_slug)
        if not contributors.is_credited(coauthor.profile_slug):
            continue
        if post.source_book and coauthor.profile_slug == (
            post.source_book.publisher_profile
        ):
            # The press that printed the book: its publisher, in the work's bibl.
            continue
        people[coauthor.profile_slug] = slug
        if contributors.is_deceased(coauthor.profile_slug) or contributors.is_deceased(
            slug
        ):
            deceased.add(slug)
        # The role decides, not whether the person is alive: a translator who has died is
        # still the translation's translator, credited on translation columns only.
        if role is None and coauthor in promoted:
            role = role_key("translation")
        if role is None:
            author = Credit(key="", resp="", name=name, slug=slug)
            if author not in authors:
                authors.append(author)
            continue
        key, resp = role
        credit = Credit(key=key, resp=resp, name=name, slug=slug)
        if key in NEW_DOCUMENT_KEYS | DIGITIZATION_KEYS:
            new_document = key in NEW_DOCUMENT_KEYS
        else:
            decided = kinds.get(coauthor.profile_slug) or kinds.get(slug)
            new_document = decided == SOURCE
        target = source_responsibilities if new_document else responsibilities
        if credit not in target:
            target.append(credit)
    return Credits(
        tuple(responsibilities),
        tuple(authors),
        tuple(source_responsibilities),
        people,
        frozenset(deceased),
    )


def undecided_credits(
    post: Post, contributors: Contributors, kinds: dict[str, str] | None = None
) -> list[str]:
    """Coauthors whose work may have made a new document or digitised one, with no decision
    about it: editors. Their profile slugs."""
    kinds = kinds or {}
    undecided = []
    for coauthor in post.coauthors:
        role = role_key(coauthor.qualifier)
        slug = contributors.person_slug(coauthor.profile_slug)
        if (
            role is None
            or not contributors.is_credited(coauthor.profile_slug)
            or role[0] in NEW_DOCUMENT_KEYS | DIGITIZATION_KEYS
            or coauthor.profile_slug in kinds
            or slug in kinds
        ):
            continue
        if coauthor.profile_slug not in undecided:
            undecided.append(coauthor.profile_slug)
    return undecided


def registered_contributors(registry_directory: Path = REGISTRY_DIRECTORY) -> set[str]:
    path = registry_directory / "contributor.jsonl"
    urns: set[str] = set()
    if not path.exists():
        return urns
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            urns.add(json.loads(line)["urn"])
    return urns


def candidate_line(credit: Credit) -> str:
    """A ``contributor.jsonl`` line for a person not yet registered, for review. Directional
    marks the site leaves after a name in another script are dropped from the label."""
    label = strip_bidi_formatting(credit.name).strip()
    return json.dumps(
        {"urn": credit.urn, "status": "canonical", "label_en": label},
        ensure_ascii=False,
    )


def unregistered(credits: Credits, registered: set[str]) -> list[Credit]:
    """The people credited with a URN that is not registered, each once."""
    missing: dict[str, Credit] = {}
    for credit in credits.everyone():
        if credit.urn not in registered:
            missing.setdefault(credit.urn, credit)
    return list(missing.values())
