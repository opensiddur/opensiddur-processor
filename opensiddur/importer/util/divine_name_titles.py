"""Whether a title of God stands as a name, or only describes one (schema/JLPTEI-3.md).

"Creator", "Rock", "Maker", "Holy One" and "Master of ..." are marked where they stand as a name
or a form of address: "O my Creator", "endowed by their Creator", "I bless You, Holy One". They
are not marked where they describe a name that is already there:

* in apposition to it, alone or in a run of titles: "Adonai, my Rock and my Redeemer", "Lord our
  God, King of the universe, Creator of all";
* as a predicate: "You are the Creator of all", "acknowledge Him as our Creator".

Hebrew titles are not decided here: the marker lists each with the words it stands in.

"The Cause" is not one of these titles: it is a translation of the Name itself. "The Holy One,
blessed be He" is a name wherever it stands, and so is "the Holy One of Israel" (or of Jacob), as
``קְדוֹשׁ יִשְׂרָאֵל`` is, unless an edition's reviewed contexts say otherwise.
"""

import re

#: Put around the names already marked in the text before a title.
MARK_START, MARK_END = "\x01", "\x02"

_TITLE = re.compile(
    r"(?:Creator|Rock|Maker|Holy One|Master of (?:the )?(?:[Uu]niverse|[Ww]orlds?)"
    r"|Master of (?:all souls|might|wonders))"
)

_DETERMINER = (
    r"(?:the|The|a|my|My|our|Our|his|His|their|Their|thy|Thy|your|Your|its|Its)"
)
_ADJECTIVES = r"(?:(?:only|true|one|sole|universal|eternal|mighty|great|gracious) )*"
_BEFORE_TITLE = re.compile(rf"(?:^|(?<=\W))(?:{_DETERMINER} )?{_ADJECTIVES}$")

#: A name of God, which a title can describe: one that is marked, or that will be.
_MARKED = rf"{MARK_START}[^{MARK_START}{MARK_END}]*{MARK_END}"
_NAME = (
    rf"(?:{_MARKED}"
    r"|\b(?:God|GOD|Lord|LORD|Almighty|Eternal|Adonai|Adonoy|Elohim|Hashem|HaShem"
    r"|G[-~'\u2019\u2011]d|L[-~'\u2019\u2011]rd|YH[VW]H|Yah|Shadd?ai|CAUSE|[Tt]he Cause"
    r"|[Ee]lo['\u2019]ah|El)\b)"
)
_HEBREW_NAME = re.compile(rf"[\u05d0-\u05ea][^{MARK_END}a-zA-Z]*{MARK_END}$")
_ENDS_WITH_NAME = re.compile(
    rf"{_NAME}(?: of (?:(?:my|our|all|the) [\w-]+(?: [\w-]+)?|[\w-]+)| is \w+)?$"
)
_TITLE_LIKE = re.compile(
    rf"(?:{_DETERMINER} )?"
    r"(?:(?:only|true|[Mm]ost|[Ee]ternal|[Mm]ighty|[Gg]reat|[Hh]oly) )*"
    r"[A-Z][\w\u2019'-]*(?: [A-Z][\w\u2019'-]*)*"
    r"(?: (?:of|in|over)(?: [\w\u2019'-]+){1,5})?"
)

#: Who is said to be the title. "Blessed is the Creator" has no subject before the verb: the
#: Creator is the subject, a name. A verb after a comma or alone has its subject further back
#: ("the Creator, blessed be his name, is the Creator and Ruler").
_COPULA = r"(?:is|are|art|am|was|were|be|will be)(?: (?:once|always|also|still))?"
_PREDICATE = re.compile(
    r"(?:(?:\b(?:[Yy]ou|[Tt]hou|[Hh]e|[Ss]he|[Tt]hey|[Ww]ho|[Tt]his|alone|also|indeed)"
    rf"|{_NAME}),? {_COPULA}|(?:^|, ){_COPULA}|, he|\b[Hh]e['\u2019]s)$"
)
_FIRST_OF_PREDICATE = re.compile(rf"\b{_COPULA} (?={_DETERMINER} [A-Z])")

#: "as the Creator, blessed be he, has commanded": a clause, not "Him as our Creator".
_CLAUSE_AFTER = re.compile(r"(?:,[^,]{1,40},)? (?:has |had |hath )?\w+(?:ed|eth)\b")

#: Between the titles of a run.
_SEPARATOR = re.compile(r"\s*(?:,\s*and\b|,|\band\b|&|[\u2014\u2013]|\s-\s)\s*")
#: What a run of titles does not go on past.
_STOP = re.compile(r"[.;:!?()\[\]\u201c\u201d\"]")

#: "Rock of Ages", the hymn, cited by its name: “Rock of Ages”, (Rock of Ages), or "Rock of
#: Ages, a Ḥanukkah hymn".
_HYMN_AFTER = re.compile(r" of Ages(?:[,.]?[\u201d\")]|, an? )")
_EPITHET_AFTER = re.compile(r" of (?:Israel|Jacob|Ya'?a[kq]ov)\b")


def _spaced(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def is_title(text: str) -> bool:
    """Whether a name that the marker found is a title that may only describe a name."""
    return bool(_TITLE.fullmatch(_spaced(text)))


def describes(before: str, title: str, after: str = "") -> bool:
    """Whether ``title``, between the words ``before`` and ``after``, is no name of God there:
    it only describes a name, or it is the name of a hymn."""
    if not is_title(title):
        return False
    before, after = _spaced(before), _spaced(after)
    if _spaced(title) == "Holy One" and _EPITHET_AFTER.match(after):
        return False
    if title == "Rock" and _HYMN_AFTER.match(after):
        return True
    clause = _STOP.split(before)[-1]
    determiner = _BEFORE_TITLE.search(clause)
    head = clause[: determiner.start()]
    head = head.strip()
    if _PREDICATE.search(head):
        return True
    if re.search(r"(?<!\bnot )(?<!\bto )\bas$", head, re.IGNORECASE):
        return not _CLAUSE_AFTER.match(after)
    # "our Rock and my Maker": two names side by side, neither describing the other.
    pair = re.search(rf"{MARK_START}([^{MARK_END}]*){MARK_END} and$", head)
    if pair and is_title(pair.group(1)) and "," not in clause:
        return False
    # Back over a run of titles, to the name they describe.
    parts = _SEPARATOR.split(head)
    if len(parts) > 1 and not parts[-1]:
        parts.pop()
        # A name in Hebrew and its translation: "רבונו של עולם, Master of the Universe".
        if not determiner.group().strip() and _HEBREW_NAME.search(parts[-1]):
            return False
    elif not determiner.group().strip():
        return False
    else:
        parts = parts[-1:]
        if not _ENDS_WITH_NAME.search(parts[0]):
            return False
    for part in reversed(parts):
        if _ENDS_WITH_NAME.search(part):
            return True
        verb = _FIRST_OF_PREDICATE.search(part)
        if verb and _PREDICATE.search(part[: verb.end()].strip()):
            return True
        if not _TITLE_LIKE.fullmatch(re.sub(f"[{MARK_START}{MARK_END}]", "", part)):
            return False
    return False
