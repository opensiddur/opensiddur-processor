"""The conditionals over passages Birnbaum sets off himself are type="marked".

How an undecided passage looks follows the book: parentheses, or an asterisk keying a reading
to its substitute, are delimiters the edition must keep (schema/JLPTEI-3.md, *How an undecided
scope is set off*).
"""

import re
import unittest

from opensiddur.importer.birnbaum_scan.build import build_en, build_he
from opensiddur.importer.birnbaum_scan.build.common import mark_parenthesised


def _openers(build) -> dict[str, str]:
    bodies = "\n".join(unit["body"] for unit in build.PRAYERS)
    return {
        match.group(1): match.group(0)
        for match in re.finditer(r'<j:conditional xml:id="([^"]+)"[^>]*>', bodies)
    }


PARENTHESISED = (
    "cond_avot_aseret",
    "cond_gevurot_geshem",
    "cond_gevurot_aseret",
    "cond_qedushah_seal_aseret",
    "cond_qh_seal_aseret",
    "cond_geullah_aneinu",
    "cond_mishpat_seal_aseret",
    "cond_avodah_yaaleh",
    "cond_modim_derabbanan",
    "cond_hodaah_chanukah",
    "cond_hodaah_purim",
    "cond_hodaah_aseret",
    "cond_shalom_seal_aseret",
)


class TestMarkedScopes(unittest.TestCase):
    def test_the_starred_ordinary_seals_are_marked(self):
        for build in (build_he, build_en):
            openers = _openers(build)
            for cid in (
                "cond_qedushah_seal_ordinary",
                "cond_qh_seal_ordinary",
                "cond_mishpat_seal_ordinary",
                "cond_shalom_seal_ordinary",
            ):
                with self.subTest(build=build.__name__, cid=cid):
                    self.assertIn('type="marked"', openers[cid])

    def test_the_parenthesised_additions_are_marked_without_their_parentheses(self):
        """Birnbaum prints these weekday Amidah additions in parentheses; the marked
        conditional carries that, so the printed parentheses are not also text."""
        for build in (build_he, build_en):
            openers = _openers(build)
            bodies = "\n".join(unit["body"] for unit in build.PRAYERS)
            for cid in PARENTHESISED:
                with self.subTest(build=build.__name__, cid=cid):
                    self.assertIn('type="marked"', openers[cid])
                    scope = re.search(
                        rf'(?s)<j:conditional xml:id="{cid}".*?</j:conditional>(.*?)'
                        rf'<j:endConditional target="#{cid}"/>',
                        bodies,
                    )
                    self.assertNotRegex(scope.group(1), r"<tei:p>\s*\(|\)\s*</tei:p>")
            units = {unit["name"]: unit["body"] for unit in build.PRAYERS}
            for name in ("al_hanissim_chanukah", "al_hanissim_purim", "yaaleh_veyavo"):
                with self.subTest(build=build.__name__, name=name):
                    text = re.sub(r"<[^>]+>", "", units[name]).strip()
                    self.assertFalse(text.startswith("("), text[:40])
                    self.assertFalse(text.endswith(")"), text[-40:])

    def test_shabbat_minchahs_own_divisions_are_marked(self):
        """Shabbat Minḥah wraps two of the passages in divisions of its own, so its
        conditionals are marked where they are written, not by mark_parenthesised."""
        from opensiddur.importer.birnbaum_scan.build import shabbat_minchah

        for lang in ("he", "en"):
            body = shabbat_minchah.amidah(lang)
            for cid in ("shabbat_minchah_modim", "shabbat_minchah_chanukah"):
                with self.subTest(lang=lang, cid=cid):
                    self.assertIn(f'<j:conditional xml:id="{cid}" type="marked">', body)

    def test_the_bracketed_prefix_is_marked_and_joined_to_its_word(self):
        bodies = "\n".join(unit["body"] for unit in build_he.PRAYERS)
        self.assertRegex(
            bodies,
            r'(?s)<j:conditional xml:id="arvit_vechanenu" type="marked">.*?</j:conditional>'
            r'וְ<j:endConditional target="#arvit_vechanenu"/>(?!\s)',
        )


class TestMarkParenthesised(unittest.TestCase):
    P = "urn:x-opensiddur:text:prayer:"

    def scope(self, cid, content, attrs=""):
        return (
            f'<j:conditional xml:id="{cid}"{attrs}><tei:note type="instruction">'
            f"On Hanukkah add:</tei:note><tei:fs/></j:conditional>{content}"
            f'<j:endConditional target="#{cid}"/>'
        )

    def transclude(self, slug, project=""):
        return f'<j:transclude type="external" target="{self.P}{slug}{project}"/>'

    def test_a_reprinted_passage_is_marked(self):
        body = self.scope("a", self.transclude("al_hanissim/chanukah", "@x-he"))
        self.assertIn('xml:id="a" type="marked"', mark_parenthesised(body))

    def test_a_nested_reprint_is_marked_but_not_its_container(self):
        inner = self.scope("inner", self.transclude("amidah/hodaah/ukhetov"))
        body = self.scope("outer", self.transclude("amidah/hodaah/modim") + inner)
        result = mark_parenthesised(body)
        self.assertIn('xml:id="inner" type="marked"', result)
        self.assertIn('xml:id="outer">', result)

    def test_other_passages_and_typed_scopes_are_left_alone(self):
        for body in (
            self.scope("a", self.transclude("amidah/hodaah/modim")),
            self.scope(
                "a", self.transclude("al_hanissim/chanukah") + "<tei:p>x</tei:p>"
            ),
            self.scope("a", self.transclude("al_hanissim/chanukah"), ' type="other"'),
        ):
            with self.subTest(body=body):
                self.assertEqual(mark_parenthesised(body), body)


if __name__ == "__main__":
    unittest.main()
