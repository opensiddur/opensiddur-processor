"""Calendar (and other) conditions the book prints: its condition rubrics, labels and marked
alternatives, as ``j:conditional``.

``conditions.yaml`` holds the curated table:

- ``rubrics``: an English rubric that says *when* the passage after it is said ("During the Ten
  Days of Penitence add:", "From the Musaf of Shemini Atzeres until the Musaf of the first day of
  Pesach you should say:", "On Sunday:"), found by a regular expression. Such a rubric becomes the
  conditional's note (``descriptive-vs-conditional`` rubrics: a condition, dropped once true).
- ``labels``: a Hebrew label set before a phrase (``<small>לְר"ח:</small> רֹאשׁ הַחֹדֶשׁ הַזֶּה``):
  the phrase is conditional, the label its note. With ``ending: true``, the label's words are
  another ending of the blessing before it (``<small>בעשי"ת מסיים:</small> בָּרוּךְ אַתָּה יְהֹוָה
  הַמֶּֽלֶךְ הַקָּדוֹשׁ:``): the ending they replace is conditional on the opposite.
- ``inline``: an abbreviation that opens a parenthesized alternative inside a phrase
  (``(בעשי"ת הַשָּׁלוֹם)``): the alternative is a marked conditional, the abbreviation its note.
- ``replacements``: an inline alternative that replaces words beside it rather than adding to
  them (``(בעשי"ת הַשָּׁלוֹם) שָׁלוֹם``): those words are conditional on the condition being false.
  The words may open the next phrase (``(בעשי"ת וּלְעֵֽלָּא מִכָּל)`` | ``מִן כָּל``). With ``when``, an
  alternative the book prints in parentheses with no abbreviation (``הָאֵל הַקָּדוֹשׁ
  (הַמֶּלֶךְ הַקָּדוֹשׁ)``, in small type) is a marked conditional of that condition, with no note;
  ``replaces`` may then be left out, for an alternative that replaces nothing beside it.
- ``directives``: rubrics that read like conditions but are reviewed and are not -- a stage
  direction ("When the Holy Ark is opened"), or where to turn ("On regular weekdays continue,
  ...") -- so that the report does not list them again.
- ``leaves``: a work's leaf said only on some days, though the book prints no rubric before it
  (it says so at the end of the leaf before: "On days when the Torah is not read continue with
  Ashrei"): its transclusion is gated.
- ``texts``: a work's text said only on some days, where the book marks it only by type (אתה
  חוננתנו in small type in the weekday Maariv Amidah): each transclusion of it is gated.
  With ``places`` (``siddur:`` URNs), only its transclusions there (המברך after the Maariv
  Besefer Chayyim that prints the custom's other closing).
- ``translations``: the English of a phrase the English leaves empty (the Ten Days' ending of
  Ledor Vador), set in the English project after an editorial note (``note``) saying whose it is.
- ``paratext``: the book's essays printed as rubrics between texts (``rubrics``, patterns), set
  only under ``when`` (the reader asking for the book's paratext), as the introductions among the
  leaves are.
- ``inside``: a leaf the book prints as a section of its own that is said inside another leaf's
  order (the Kohanim's blessing, inside the festival Musaf repetition): its parent does not
  transclude it; each of its ``parts`` (from the rubric that ``opens`` it; the first from the
  leaf's start) is a place of its own (``place``, or the leaf's) transcluded from the other leaf
  (``into``) under ``when`` -- where the book's ``rubric`` stands, which becomes the conditional's
  note, or ``after`` a text, with an editorial ``note`` -- and what it stands in for
  (``instead_of``) is conditional on the opposite, with ``otherwise_note``.
- ``kept_asterisks``: the lines of the written files that may keep an asterisk (patterns). The
  book's asterisks mark where to continue and what a note refers to; the files' conditionals and
  anchored notes do that instead, and a conversion that writes any other asterisk fails.

A rubric entry with ``navigation: true`` says where to continue ("During the Ten Days of
Penitence, continue at the asterisk (*) below"): its conditional does that, and takes no note.

A rubric between texts may name texts the book prints elsewhere that are said where it stands
(``says``: "On Fast Days, the Chazzan says 'Answer us' and concludes, 'Blessed are . . . Who
responds at times of trouble.'", after Geulah): its conditional holds their transclusions -- those
the volume prints -- with its words as the note, and gates nothing else. Where the volume prints
only some of them (the Siddur Ashkenaz prints no seal of Aneinu), or at a place ``not_at`` names
(Maariv, which reprints the rubric but has no repetition, and does not say which service it is),
its words are an instruction inside the conditional instead, with the texts printed (none, at a
``not_at`` place): a condition note is dropped once true, and the instruction is then all that
says the rest. A rubric with ``moved:
true`` opens a text printed where the book's layout puts it but said where a ``says`` rubric
names it ("Continue: 'for You hear the prayers.' The Chazzan, however, concludes:", before the
Chazzan's seal inside Shema Koleinu): it is a navigation rubric, and neither it nor the text's
transclusion is written there.

A rubric entry may say how far it governs: by default the next text (between texts) or the
passage to the next rubric (inside one); with ``section: true``, everything to the next heading,
or, with ``until``, to the rubric that matches it. With ``instead_of_previous: true`` (between
texts), the text before the rubric is what is said otherwise, and is conditional on the opposite.
Inside a text, ``through`` (Hebrew words) ends the passage with the phrase that ends with them.
A rubric with ``leaves`` applies only in those leaves, where it is matched before the others.
A label standing between texts may say the same, but for ``through``.
A rubric's ``source`` is an editorial note, set inside its passage's conditional, of where the
passage comes from (Grace's מִגְדּוֹל, II Samuel 22:51); ``otherwise_source``, of the phrase said
instead of it. A replacement's ``source`` and ``replaces_source`` say the same of its alternative and
of the words it replaces. They are the editors' notes, not the book's.

A condition (``when``) is written in a small grammar: a mapping of feature structure type to
features (the types and features of ``opensiddur/exporter/features.yaml``, without the
``opensiddur:`` prefix), every one of which must hold; or ``any``/``all``/``none`` of a list of
conditions. A feature's value is ``true``/``false`` (binary), a number, ``[min, max]`` (a numeric
range), or a string (a symbol).
"""

from __future__ import annotations

import dataclasses
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from opensiddur.importer.util.incipit import words

CONDITIONS_FILE = Path(__file__).with_name("conditions.yaml")
FEATURE_PREFIX = "opensiddur:"


class ConditionsError(ValueError):
    pass


def _attr(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace('"', "&quot;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def _value_xml(value: Any, where: str) -> str:
    if isinstance(value, bool):
        return f'<tei:binary value="{"true" if value else "false"}"/>'
    if isinstance(value, int):
        return f'<tei:numeric value="{value}"/>'
    if (
        isinstance(value, list)
        and len(value) == 2
        and all(isinstance(v, int) for v in value)
    ):
        return f'<tei:numeric value="{value[0]}" max="{value[1]}"/>'
    if isinstance(value, str):
        return f'<tei:symbol value="{_attr(value)}"/>'
    raise ConditionsError(f"{where}: {value!r} is not a feature value")


def condition_xml(when: Any, where: str = "condition") -> str:
    """A condition in the grammar above, as the content of a ``j:conditional``."""
    if not isinstance(when, dict) or not when:
        raise ConditionsError(f"{where}: a condition is a non-empty mapping")
    parts: list[str] = []
    for key, value in when.items():
        if key in ("any", "all", "none"):
            if not isinstance(value, list) or not value:
                raise ConditionsError(f"{where}: {key} takes a list of conditions")
            inner = "".join(condition_xml(v, where) for v in value)
            parts.append(f"<j:{key}>{inner}</j:{key}>")
        else:
            if not isinstance(value, dict) or not value:
                raise ConditionsError(f"{where}: {key} takes a mapping of features")
            features = "".join(
                f'<tei:f name="{_attr(name)}">{_value_xml(v, where)}</tei:f>'
                for name, v in value.items()
            )
            parts.append(
                f'<tei:fs type="{FEATURE_PREFIX}{_attr(key)}">{features}</tei:fs>'
            )
    return parts[0] if len(parts) == 1 else f"<j:all>{''.join(parts)}</j:all>"


def negated_xml(when: Any, where: str = "condition") -> str:
    return f"<j:none>{condition_xml(when, where)}</j:none>"


@dataclass(frozen=True)
class RubricCondition:
    pattern: re.Pattern[str]
    when: Any
    #: the rubric governs the section after it, to the next heading, not only the next text
    section: bool = False
    #: a section ends before a rubric this matches
    until: re.Pattern[str] | None = None
    #: the text before the rubric is what is said otherwise ("A woman says:"): it is conditional
    #: on the opposite
    instead_of_previous: bool = False
    #: inside a text, the passage ends with the phrase whose words end so (``through``)
    through: tuple[str, ...] = ()
    #: the rubric ``until`` matches is the section's last, inside its gate (each day's psalm
    #: ends "(Deliver us...; Mourner's Kaddish.)"), not the first words after it
    until_included: bool = False
    #: an editorial note of the passage's source, set inside its conditional (``source``), and of
    #: the source of the phrase said instead of it (``otherwise_source``)
    source: str = ""
    otherwise_source: str = ""
    #: the leaves it applies in, if not every leaf (another meaning of the same words there): it
    #: is matched only in a table scoped to one of them (``Conditions.in_leaf``), before the rest
    leaves: tuple[str, ...] = ()
    #: between texts, how many texts it governs, when the book says so ("The following five
    #: prayers..."), with no rubric after them to end a section
    count: int = 0
    #: the rubric says where to continue, which the conditional does: it takes no note
    navigation: bool = False
    #: between texts, the texts (URNs) the rubric says are said here, though the book prints them
    #: elsewhere ("On Fast Days, the Chazzan says 'Answer us' and concludes ..."): its conditional
    #: holds their transclusions, its words the note, and the next text is not gated
    says: tuple[str, ...] = ()
    #: the text the rubric opens is said where a rubric that ``says`` it stands, not here: neither
    #: the rubric (a navigation rubric) nor the text's transclusion is written here
    moved: bool = False
    #: the places (structure URNs) where a ``says`` rubric is printed but its texts are not said
    #: there (the reprint at Maariv): its words are an instruction, under its condition
    not_at: tuple[str, ...] = ()

    def same_entry(self, other: Any) -> bool:
        """Whether ``other`` is this entry: two rubrics matched by one entry are wordings of one
        label; two entries for the same condition say different things."""
        return (
            isinstance(other, RubricCondition)
            and other.pattern.pattern == self.pattern.pattern
        )


@dataclass(frozen=True)
class LeafGate:
    work: str
    leaf: str
    when: Any
    #: the conditional's English note, if any
    note: str = ""


@dataclass(frozen=True)
class LabelCondition:
    label: tuple[str, ...]
    when: Any
    #: the label's words replace the ending of the blessing before them
    ending: bool = False
    #: between texts, how far the label governs, as a rubric does (``RubricCondition``)
    section: bool = False
    until: re.Pattern[str] | None = None
    instead_of_previous: bool = False
    until_included: bool = False
    #: between texts, the label stays an instruction before the conditional, which takes no note
    #: (the label says when the text is skipped, the condition when it is said)
    instruction: bool = False
    #: the label's letters, every one: a consonant skeleton drops the vav of כ"ו, which would
    #: make the 26th of the month the 20th
    letters: str = ""


@dataclass(frozen=True)
class TextGate:
    work: str
    urn: str
    when: Any
    #: the conditional's English note, if any
    note: str = ""
    #: the places (``siddur:`` URNs) it applies in, if not everywhere
    places: tuple[str, ...] = ()


@dataclass(frozen=True)
class Replacement:
    alternative: tuple[str, ...]
    replaces: tuple[str, ...]
    when: Any = None  # for an alternative printed without an abbreviation
    #: editorial notes of the sources of the alternative and of the words it replaces
    source: str = ""
    replaces_source: str = ""
    #: the English of an alternative the English leaves untranslated, ours, and our editorial note
    #: saying so: set in the English project after the phrase that has the alternative
    english: str = ""
    english_note: str = ""


@dataclass(frozen=True)
class Insertion:
    """Words the book does not print, which the editors add to a text in one leaf, after words it
    prints (``after``, as printed, in each language), under a condition, after an editorial note
    of where they come from (a combined form the book leaves to the reader: the Shabbat blessing
    for a forgotten Retzeh, on Shabbat Rosh Chodesh)."""

    leaf: str
    urn: str
    after: str
    after_en: str
    hebrew: str
    english: str
    when: Any
    note: str


@dataclass(frozen=True)
class InsidePart:
    """One part of a leaf said inside another leaf's order (``inside``)."""

    #: the ``siddur:`` path of the part's place; None: the leaf's own
    place: str | None
    #: the rubric that opens the part (None: the leaf's first)
    opens: re.Pattern[str] | None
    #: the other leaf's rubric at whose place the part is said, which becomes the note
    rubric: re.Pattern[str] | None
    #: or the text (URN) it is said after, with the editors' note
    after: str
    note: str
    #: the text (URN) said instead of it, conditional on the opposite, with its note
    instead_of: str
    otherwise_note: str


@dataclass(frozen=True)
class Inside:
    work: str
    leaf: str
    into: str
    when: Any
    parts: tuple[InsidePart, ...]


@dataclass(frozen=True)
class Translation:
    """The English of a phrase the English leaves untranslated (``translations``), and the
    editorial note saying where it comes from."""

    hebrew: tuple[str, ...]
    english: str
    note: str


@dataclass(frozen=True)
class Conditions:
    rubrics: tuple[RubricCondition, ...] = ()
    labels: tuple[LabelCondition, ...] = ()
    inline: tuple[LabelCondition, ...] = ()
    replacements: tuple[Replacement, ...] = ()
    directives: tuple[re.Pattern[str], ...] = ()
    leaves: tuple[LeafGate, ...] = ()
    texts: tuple[TextGate, ...] = ()
    translations: tuple[Translation, ...] = ()
    insertions: tuple[Insertion, ...] = ()
    #: the leaf the table is scoped to (``in_leaf``): its rubrics for that leaf apply
    leaf: str | None = None
    paratext: tuple[re.Pattern[str], ...] = ()
    paratext_when: Any = None
    inside: tuple[Inside, ...] = ()
    kept_asterisks: tuple[re.Pattern[str], ...] = ()

    def named_leaves(self) -> set[str]:
        """Every leaf an entry names: each must be a leaf of a work, matched whole."""
        return (
            {leaf for rubric in self.rubrics for leaf in rubric.leaves}
            | {gate.leaf for gate in self.leaves}
            | {insertion.leaf for insertion in self.insertions}
            | {name for entry in self.inside for name in (entry.leaf, entry.into)}
        )

    def said_texts(self) -> set[str]:
        """The texts a rubric says are said where it stands (``says``), though printed elsewhere."""
        return {urn for rubric in self.rubrics for urn in rubric.says}

    def is_paratext(self, english: str) -> bool:
        text = _rubric_text(english)
        return any(p.search(text) for p in self.paratext)

    def keeps_asterisk(self, line: str) -> bool:
        return any(p.search(line) for p in self.kept_asterisks)

    def inside_leaf(self, work: str, leaf: str) -> Inside | None:
        """The entry for a leaf said inside another leaf's order."""
        return next((i for i in self.inside if i.work == work and i.leaf == leaf), None)

    def inside_into(self, work: str, leaf: str) -> list[Inside]:
        """The entries for the leaves said inside ``leaf``."""
        return [i for i in self.inside if i.work == work and i.into == leaf]

    def in_leaf(self, leaf: str) -> Conditions:
        return dataclasses.replace(self, leaf=leaf)

    def insertions_for(self, urn: str) -> tuple[Insertion, ...]:
        """The editors' insertions into the text ``urn`` where it is printed in this table's leaf."""
        return tuple(i for i in self.insertions if i.leaf == self.leaf and i.urn == urn)

    def is_directive(self, english: str) -> bool:
        text = _rubric_text(english)
        return any(p.search(text) for p in self.directives) or self.is_paratext(english)

    def leaf_gate(self, work: str, leaf: str) -> LeafGate | None:
        return next((g for g in self.leaves if g.work == work and g.leaf == leaf), None)

    def text_gates(self, work: str, place: str | None = None) -> dict[str, TextGate]:
        """The work's texts gated wherever they are transcluded, or in ``place``, by URN (a gate
        for the place over one for everywhere)."""
        gates = {g.urn: g for g in self.texts if g.work == work and not g.places}
        gates.update(
            {g.urn: g for g in self.texts if g.work == work and place in g.places}
        )
        return gates

    def for_rubric(self, english: str) -> RubricCondition | None:
        """The rubric ``english`` is: one scoped to this table's leaf before any for every leaf."""
        text = _rubric_text(english)
        return next(
            (
                r
                for r in self.rubrics
                if self.leaf in r.leaves and r.pattern.search(text)
            ),
            next(
                (r for r in self.rubrics if not r.leaves and r.pattern.search(text)),
                None,
            ),
        )

    def translation(self, hebrew: str) -> Translation | None:
        found = tuple(words(hebrew))
        return next((t for t in self.translations if t.hebrew == found), None)

    def for_label(self, hebrew: str) -> LabelCondition | None:
        found = tuple(words(hebrew.rstrip(": ")))
        matched = [c for c in self.labels if c.label == found]
        # (labels that read alike but for a vav or yod -- כ"ו and כ -- are told apart by their
        # letters; one that is neither is no label of theirs, rather than the first)
        return next(
            (c for c in matched if c.letters == _letters(hebrew)),
            matched[0] if len(matched) == 1 else None,
        )

    def for_inline(self, hebrew: str) -> LabelCondition | None:
        found = tuple(words(hebrew))
        return next((c for c in self.inline if found[: len(c.label)] == c.label), None)

    def replaced(self, alternative: str) -> Replacement | None:
        found = tuple(words(alternative))
        return next((r for r in self.replacements if r.alternative == found), None)


def _rubric_text(english: str) -> str:
    """A rubric as the table's patterns read it: its spaces collapsed and its apostrophes straight
    (one volume prints "parents’ table", another "parents' table")."""
    return " ".join(english.replace("\u2019", "'").split())


def _letters(hebrew: str) -> str:
    """The Hebrew letters of ``hebrew``, words apart: no points, marks or punctuation."""
    return " ".join(
        "".join(ch for ch in w if "\u05d0" <= ch <= "\u05ea")
        for w in hebrew.split()
        if any("\u05d0" <= ch <= "\u05ea" for ch in w)
    )


def load_conditions(path: Path = CONDITIONS_FILE) -> Conditions:
    if not path.exists():
        return Conditions()
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    rubrics = []
    for n, entry in enumerate(data.get("rubrics") or (), start=1):
        where = f"{path.name} rubrics #{n}"
        try:
            pattern = re.compile(entry["match"])
        except (KeyError, re.error) as exc:
            raise ConditionsError(
                f"{where}: a regular expression is needed in match ({exc})"
            ) from exc
        condition_xml(entry.get("when"), where)
        until = _pattern(entry["until"], where) if entry.get("until") else None
        section = bool(entry.get("section")) or until is not None
        rubrics.append(
            RubricCondition(
                pattern,
                entry["when"],
                section,
                until,
                bool(entry.get("instead_of_previous")),
                tuple(words(str(entry.get("through") or ""))),
                bool(entry.get("until_included")),
                str(entry.get("source") or ""),
                str(entry.get("otherwise_source") or ""),
                tuple(str(leaf) for leaf in entry.get("leaves") or ()),
                int(entry.get("count") or 0),
                bool(entry.get("navigation")) or bool(entry.get("moved")),
                _urns(entry.get("says"), where),
                bool(entry.get("moved")),
                _urns(
                    entry.get("not_at"),
                    where,
                    "not_at",
                    "urn:x-opensiddur:text:siddur:",
                ),
            )
        )
        if rubrics[-1].not_at and not rubrics[-1].says:
            raise ConditionsError(f"{where}: not_at is for a rubric that says texts")
        if rubrics[-1].says and (
            section
            or rubrics[-1].instead_of_previous
            or rubrics[-1].count
            or rubrics[-1].through
            or rubrics[-1].navigation
        ):
            raise ConditionsError(
                f"{where}: a rubric that says texts governs only them"
            )
    labels, inline = [], []
    for kind, found in (("labels", labels), ("inline", inline)):
        for n, entry in enumerate(data.get(kind) or (), start=1):
            where = f"{path.name} {kind} #{n}"
            label = tuple(words(str(entry.get("label", "")).rstrip(": ")))
            if not label:
                raise ConditionsError(f"{where}: a label is needed")
            condition_xml(entry.get("when"), where)
            until = _pattern(entry["until"], where) if entry.get("until") else None
            found.append(
                LabelCondition(
                    label,
                    entry["when"],
                    bool(entry.get("ending")),
                    bool(entry.get("section")) or until is not None,
                    until,
                    bool(entry.get("instead_of_previous")),
                    bool(entry.get("until_included")),
                    bool(entry.get("instruction")),
                    _letters(str(entry.get("label", ""))),
                )
            )
    replacements = [
        Replacement(
            tuple(words(str(e["alternative"]))),
            tuple(words(str(e.get("replaces") or ""))),
            e.get("when"),
            str(e.get("source") or ""),
            str(e.get("replaces_source") or ""),
            str(e.get("english") or ""),
            str(e.get("english_note") or ""),
        )
        for e in data.get("replacements") or ()
    ]
    directives = tuple(
        _pattern(m, f"{path.name} directives #{n}")
        for n, m in enumerate(data.get("directives") or (), start=1)
    )
    leaves = []
    for n, entry in enumerate(data.get("leaves") or (), start=1):
        where = f"{path.name} leaves #{n}"
        if not entry.get("work") or not entry.get("leaf"):
            raise ConditionsError(f"{where}: a work and a leaf are needed")
        condition_xml(entry.get("when"), where)
        leaves.append(
            LeafGate(
                str(entry["work"]),
                str(entry["leaf"]),
                entry["when"],
                str(entry.get("note") or ""),
            )
        )
    texts = []
    for n, entry in enumerate(data.get("texts") or (), start=1):
        where = f"{path.name} texts #{n}"
        if not entry.get("work") or not entry.get("urn"):
            raise ConditionsError(f"{where}: a work and a urn are needed")
        condition_xml(entry.get("when"), where)
        texts.append(
            TextGate(
                str(entry["work"]),
                str(entry["urn"]),
                entry["when"],
                str(entry.get("note") or ""),
                tuple(str(p) for p in entry.get("places") or ()),
            )
        )
    translations = []
    for n, entry in enumerate(data.get("translations") or (), start=1):
        if not entry.get("hebrew") or not entry.get("english") or not entry.get("note"):
            raise ConditionsError(
                f"{path.name} translations #{n}: hebrew, english and a note are needed"
            )
        translations.append(
            Translation(
                tuple(words(str(entry["hebrew"]))),
                str(entry["english"]),
                str(entry["note"]),
            )
        )
    insertions = []
    for n, entry in enumerate(data.get("insertions") or (), start=1):
        where = f"{path.name} insertions #{n}"
        needed = ("leaf", "urn", "after", "after_en", "hebrew", "english", "note")
        if any(not entry.get(key) for key in needed):
            raise ConditionsError(
                f"{where}: {', '.join(needed)} and a condition are needed"
            )
        condition_xml(entry.get("when"), where)
        insertions.append(
            Insertion(
                *(str(entry[key]) for key in needed[:6]),
                entry["when"],
                str(entry["note"]),
            )
        )
    paratext = data.get("paratext") or {}
    paratext_when = paratext.get("when")
    if paratext_when is not None:
        condition_xml(paratext_when, f"{path.name} paratext")
    paratext_rubrics = tuple(
        _pattern(m, f"{path.name} paratext #{n}")
        for n, m in enumerate(paratext.get("rubrics") or (), start=1)
    )
    if paratext_rubrics and paratext_when is None:
        raise ConditionsError(f"{path.name} paratext: a condition (when) is needed")
    inside = []
    for n, entry in enumerate(data.get("inside") or (), start=1):
        where = f"{path.name} inside #{n}"
        if (
            not entry.get("work")
            or not entry.get("leaf")
            or not entry.get("into")
            or not entry.get("parts")
        ):
            raise ConditionsError(f"{where}: a work, a leaf, into and parts are needed")
        condition_xml(entry.get("when"), where)
        parts = []
        own = 0
        for k, part in enumerate(entry["parts"], start=1):
            if bool(part.get("rubric")) == bool(part.get("after")):
                raise ConditionsError(
                    f"{where} part {k}: either a rubric or a text (after) is needed"
                )
            if k > 1 and not part.get("opens"):
                raise ConditionsError(
                    f"{where} part {k}: the rubric that opens it is needed"
                )
            own += not part.get("place")
            parts.append(
                InsidePart(
                    str(part["place"]) if part.get("place") else None,
                    _pattern(part["opens"], where) if part.get("opens") else None,
                    _pattern(part["rubric"], where) if part.get("rubric") else None,
                    str(part.get("after") or ""),
                    str(part.get("note") or ""),
                    str(part.get("instead_of") or ""),
                    str(part.get("otherwise_note") or ""),
                )
            )
        if own != 1:
            raise ConditionsError(
                f"{where}: exactly one part takes the leaf's own place (no place)"
            )
        inside.append(
            Inside(
                str(entry["work"]),
                str(entry["leaf"]),
                str(entry["into"]),
                entry["when"],
                tuple(parts),
            )
        )
    kept = tuple(
        _pattern(m, f"{path.name} kept_asterisks #{n}")
        for n, m in enumerate(data.get("kept_asterisks") or (), start=1)
    )
    return Conditions(
        tuple(rubrics),
        tuple(labels),
        tuple(inline),
        tuple(replacements),
        directives,
        tuple(leaves),
        tuple(texts),
        translations=tuple(translations),
        insertions=tuple(insertions),
        paratext=paratext_rubrics,
        paratext_when=paratext_when,
        inside=tuple(inside),
        kept_asterisks=kept,
    )


def _urns(
    value: Any, where: str, key: str = "says", prefix: str = "urn:x-opensiddur:text:"
) -> tuple[str, ...]:
    if value is None:
        return ()
    if not isinstance(value, list) or not all(
        isinstance(v, str) and v.startswith(prefix) for v in value
    ):
        raise ConditionsError(f"{where}: {key} takes a list of URNs beginning {prefix}")
    return tuple(value)


def _pattern(text: Any, where: str) -> re.Pattern[str]:
    try:
        return re.compile(str(text))
    except re.error as exc:
        raise ConditionsError(
            f"{where}: {text!r} is not a regular expression ({exc})"
        ) from exc
