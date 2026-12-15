"""Each printing of a shared text names its page breaks by its section, in the text's home."""

import re
import unittest

from opensiddur.importer.birnbaum_scan.build.printing_breaks import follow, place

S = "urn:x-opensiddur:text:siddur:"
HOME = "urn:x-opensiddur:text:prayer:synthetic"


def document(body: str, pages=None) -> str:
    scope = (
        f'<tei:biblScope unit="pages" from="{pages[0]}" to="{pages[1]}"/>'
        if pages
        else ""
    )
    return (
        '<tei:TEI xmlns:tei="http://www.tei-c.org/ns/1.0" '
        'xmlns:j="http://jewishliturgy.org/ns/jlptei/2">'
        f"<tei:teiHeader><tei:bibl>{scope}</tei:bibl></tei:teiHeader>"
        f"<tei:text><tei:body>{body}</tei:body></tei:text></tei:TEI>"
    )


def pb(n: int, printing: str) -> str:
    return f'<tei:pb n="{n}" ed="1949 {printing}"/>'


def include(urn: str) -> str:
    return f'<j:transclude type="external" target="{urn}"/>'


def breaks(text: str) -> list[tuple[str, str]]:
    return re.findall(r'<tei:pb n="(\d+)" ed="1949 ([^"]*)"/>', text)


class TestPlace(unittest.TestCase):
    def test_a_break_named_in_words_takes_the_section_its_page_is_printed_in(self):
        texts = {
            "weekday": document(
                f'<tei:div corresp="{S}chol/arvit">{pb(10, "chol/arvit")}<tei:p>x</tei:p>'
                f"{include(HOME)}</tei:div>",
                pages=(10, 12),
            ),
            "festival": document(
                f'<tei:div corresp="{S}regalim/arvit">{pb(50, "regalim/arvit")}'
                f"<tei:p>y</tei:p>{include(HOME)}</tei:div>",
                pages=(50, 52),
            ),
            "home": document(
                f'<tei:div corresp="{HOME}"><tei:p>a</tei:p>{pb(11, "festival prayers")}'
                f"<tei:p>b</tei:p>{pb(51, 'festival prayers')}<tei:p>c</tei:p></tei:div>"
            ),
        }
        out = place(texts)
        self.assertEqual(
            breaks(out["home"]), [("11", "chol/arvit"), ("51", "regalim/arvit")]
        )

    def test_a_path_naming_a_section_that_prints_the_text_is_kept(self):
        texts = {
            "spine": document(
                f'<tei:div corresp="{S}chol/arvit">{pb(10, "chol/arvit")}<tei:p>x</tei:p>{include(HOME)}</tei:div>'
            ),
            "home": document(
                f'<tei:div corresp="{HOME}"><tei:p>a</tei:p>{pb(11, "chol/arvit/amidah")}'
                "<tei:p>b</tei:p></tei:div>"
            ),
        }
        out = place(texts)
        self.assertEqual(out, texts)

    def test_an_opening_break_moves_from_the_spine_into_the_home(self):
        texts = {
            "weekday": document(
                f'<tei:div corresp="{S}chol/arvit"><tei:p>x</tei:p>'
                f"{pb(10, 'chol/arvit')}{include(HOME)}</tei:div>"
            ),
            "sabbath": document(
                f'<tei:div corresp="{S}shabbat/arvit"><tei:p>y</tei:p>'
                f"{pb(40, 'shabbat/arvit')}{include(HOME)}</tei:div>"
            ),
            "home": document(f'<tei:div corresp="{HOME}"><tei:p>a</tei:p></tei:div>'),
        }
        out = place(texts)
        self.assertEqual(breaks(out["weekday"]), [])
        self.assertEqual(breaks(out["sabbath"]), [])
        self.assertEqual(
            breaks(out["home"]), [("10", "chol/arvit"), ("40", "shabbat/arvit")]
        )
        self.assertIn(f'<tei:div corresp="{HOME}">{pb(10, "chol/arvit")}', out["home"])

    def test_two_printings_in_one_named_section_are_told_apart(self):
        texts = {
            "musaf": document(
                f'<tei:div corresp="{S}shabbat/musaf">'
                f'<tei:div corresp="{S}shabbat/musaf/amidah"><tei:p>x</tei:p>'
                f"{pb(20, 'shabbat/musaf')}{include(HOME)}<tei:p>y</tei:p></tei:div>"
                f'<tei:div corresp="{S}shabbat/musaf/repetition"><tei:p>z</tei:p>'
                f"{pb(30, 'shabbat/musaf')}{include(HOME)}</tei:div></tei:div>"
            ),
            "home": document(
                f'<tei:div corresp="{HOME}"><tei:p>a</tei:p>{pb(21, "shabbat/musaf")}'
                f"<tei:p>b</tei:p>{pb(31, 'shabbat/musaf')}<tei:p>c</tei:p></tei:div>"
            ),
        }
        out = place(texts)
        self.assertEqual(
            sorted(breaks(out["home"])),
            [
                ("20", "shabbat/musaf/amidah"),
                ("21", "shabbat/musaf/amidah"),
                ("30", "shabbat/musaf/repetition"),
                ("31", "shabbat/musaf/repetition"),
            ],
        )
        self.assertEqual(breaks(out["musaf"]), [])

    def test_a_break_before_the_milestone_opening_a_home_moves_inside_it(self):
        texts = {
            "spine": document(
                f'<tei:div corresp="{S}chol/arvit">{include(HOME + "/first")}</tei:div>'
            ),
            "home": document(
                f"<tei:div><tei:p>{pb(5, 'chol/arvit')}"
                f'<tei:milestone unit="part" corresp="{HOME}/first"/>a'
                '<tei:milestone unit="part"/></tei:p></tei:div>'
            ),
        }
        out = place(texts)
        self.assertIn(
            f'<tei:milestone unit="part" corresp="{HOME}/first"/>{pb(5, "chol/arvit")}a',
            out["home"],
        )


class TestFollow(unittest.TestCase):
    def test_a_translation_page_takes_the_name_of_the_facing_page(self):
        leading = {
            "home": document(
                f"<tei:p>{pb(10, 'chol/arvit')}{pb(40, 'shabbat/arvit')}</tei:p>"
            )
        }
        texts = {
            "home": document(f"<tei:p>{pb(11, 'festival')}{pb(41, 'festival')}</tei:p>")
        }
        out = follow(texts, leading, offset=1)
        self.assertEqual(
            breaks(out["home"]), [("11", "chol/arvit"), ("41", "shabbat/arvit")]
        )

    def test_a_page_with_no_facing_break_keeps_its_name(self):
        leading = {"home": document(f"<tei:p>{pb(10, 'chol/arvit')}</tei:p>")}
        texts = {"home": document(f"<tei:p>{pb(13, 'festival')}</tei:p>")}
        self.assertEqual(follow(texts, leading, offset=1), texts)


if __name__ == "__main__":
    unittest.main()
