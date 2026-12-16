"""Every printed Avot commentary paragraph and source citation, keyed by URN."""

import re

from .avot import CLOSING, OPENING, READINGS, ROOT, reference, text_xml


def notes():
    grouped = {}
    for pair in READINGS.values():
        for entry in re.split(r"\n(?=[\w.]+\|)", pair["notes"]):
            if not entry:
                continue
            key, lemma, text = entry.split("|", 2)
            if key == "intro":
                target = ROOT
            elif key in ("opening", "closing"):
                # Printed with every chapter; the notes belong to the one home.
                target = OPENING if key == "opening" else CLOSING
            else:
                target = reference(key)
            kind = "source" if lemma == "cite" else "commentary"
            group = grouped.setdefault(
                (target, kind), dict(target=target, kind=kind, lemma="", n="", paras=[])
            )
            prefix = (
                ""
                if kind == "source"
                else '<tei:label xml:lang="he">' + text_xml(lemma) + "</tei:label> "
            )
            for n, para in enumerate(text.split("\n\n")):
                para = dict(text=(prefix if n == 0 else "") + text_xml(para))
                if para not in group["paras"]:
                    group["paras"].append(para)
    return list(grouped.values())


NOTES = notes()
