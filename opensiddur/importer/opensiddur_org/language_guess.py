"""Which of a post's languages a string in Latin letters is written in, by its function words.

The site labels a post's languages three ways, and the labels disagree: ``languages_meta``
lists them, each cell's ``div@lang`` names one, and a title part says nothing at all. Words
like "der", "und", "pour", "le" are what tell German and French apart from English, so a string
is scored by how many of each candidate language's commonest function words it uses. Only the
post's own languages (and English, the site's default) are candidates: a Ladino title is never
taken for Portuguese because the post is not in Portuguese.

A guess is made only when one language has at least ``minimum`` such words and more than
``ratio`` times the runner-up's; otherwise the caller keeps the label it had. Callers set
the bar: a title is short, a column or an introduction is not.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable

from opensiddur.importer.opensiddur_org.languages import ISO639_1, bcp47

#: The commonest function words of each language, lowercased and in NFC. A word that is
#: common in two of these languages ("in", "an", "en", "to") is in neither list, since it would
#: count for both; one that is common in only one of them may stay ("am" is rare in English).
FUNCTION_WORDS: dict[str, frozenset[str]] = {
    lang: frozenset(unicodedata.normalize("NFC", words).split())
    for lang, words in {
        "en": "the and of is that for with be his this are you not as on our we by from"
        " who all your their us shall which upon at",
        "de": "der die das und ist nicht ein eine einen einem einer eines zu den dem mit"
        " sich auf für von im des ich du er wir uns auch wie dass daß am an zum zur bei nach"
        " vor über unser unsere dein deine sein seine wenn man ihr beim vom",
        "fr": "le la les et est des une du que qui dans pour pas sur au aux ce cette nous"
        " vous notre nos son sa ses leur ne",
        "es": "el los las y es que del al por con se su sus para una nuestro nuestra",
        "lad": "el los las i ke del al por kon se su sus para una mos muestro",
        "it": "il gli lo della dello che è per non con del nel una uno sono nostro",
        "nl": "het een van is dat niet te zijn op met voor ons wij onze",
        "pt": "os as não com do da dos das para uma um em é nosso nossa",
        "ro": "și pe în este care cu din pentru nu să la",
        "hu": "az és hogy nem van egy meg",
        "la": "et est non cum ad qui quae quod sed tu nos tuus",
        "pl": "w na z nie się że jest",
        "sv": "och att det ett är som på för med inte vi",
    }.items()
}

_LETTERS = "A-Za-zÀ-ɏḀ-ỿ"
_LATIN_WORD = re.compile(rf"[{_LETTERS}]+(?:['’][{_LETTERS}]+)?")


def latin_words(text: str) -> list[str]:
    """The words of ``text`` in Latin letters, lowercased. The text is composed first: the
    importer stores it decomposed (NFKD), and ``für`` would otherwise be two words."""
    return [w.lower() for w in _LATIN_WORD.findall(unicodedata.normalize("NFC", text))]


def _base(lang: str) -> str:
    return lang.split("-")[0].lower()


_ISO639_3 = {two: three for three, two in ISO639_1.items()}


def candidates(languages: Iterable[str]) -> dict[str, str]:
    """The languages a post's Latin-letter text may be in, as {base: tag}: its languages
    (ISO 639-3 codes from ``languages_meta``, or BCP 47 tags of its columns) that have a list
    of function words, and English. The tag is the language in Latin letters: German ``de``
    (from ``deu``, ``de`` or ``de-Hebr``), Ladino ``lad-Latn``."""
    found: dict[str, str] = {"en": "en"}
    for lang in languages:
        if not lang:
            continue
        base = _base(lang)
        three = base if len(base) == 3 else _ISO639_3.get(base, base)
        tag = bcp47(three, "Latn")
        base = _base(tag)
        if base in FUNCTION_WORDS:
            found.setdefault(base, tag)
    return found


def scores(text: str, languages: dict[str, str]) -> dict[str, int]:
    words = latin_words(text)
    return {
        tag: sum(w in FUNCTION_WORDS.get(base, ()) for w in words)
        for base, tag in languages.items()
    }


def guess_latin(
    text: str, languages: dict[str, str], *, minimum: int = 1, ratio: float = 1.0
) -> str | None:
    """The language (one of ``languages``, from :func:`candidates`) whose function words
    ``text`` uses most: at least ``minimum`` of them, and more than ``ratio`` times the
    runner-up's. None when no language wins so."""
    ranked = sorted(scores(text, languages).items(), key=lambda kv: -kv[1])
    if not ranked:
        return None
    best, best_score = ranked[0]
    second = ranked[1][1] if len(ranked) > 1 else 0
    if best_score >= minimum and best_score > ratio * second:
        return best
    return None
