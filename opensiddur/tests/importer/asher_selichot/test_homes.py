import unittest
import unittest.mock
from pathlib import Path

from lxml import etree

from opensiddur.importer.asher_selichot import homes

TEI = "http://www.tei-c.org/ns/1.0"
J = "http://jewishliturgy.org/ns/jlptei/2"
T = "urn:x-opensiddur:text:"
S = T + "siddur:"
C = "urn:x-opensiddur:condition:"
NS = {"tei": TEI, "j": J}
PROJECT = Path("selichoth-asher-1912-he")


def document(body):
    return etree.fromstring(
        f'<tei:TEI xmlns:tei="{TEI}" xmlns:j="{J}"><tei:text><tei:body>{body}'
        f"</tei:body></tei:text></tei:TEI>"
    )


def home_file():
    return document(
        f'<tei:div corresp="{T}prayer:selach_na"><tei:pb n="1" ed="1912"/>'
        "<tei:p>forgive now the sin of this people</tei:p></tei:div>"
    )


def service(name, page, section_body):
    return document(
        f'<tei:div corresp="{S}selichot/{name}"><tei:pb n="{page}" ed="1912"/>'
        f'<tei:div corresp="{S}selichot/{name}/selach_na">{section_body}</tei:div>'
        "</tei:div>"
    )


def documents(reprint_body):
    return [
        (PROJECT / "selach_na.xml", home_file()),
        (
            PROJECT / "first_day.xml",
            service("first_day", 1, f'<j:transclude target="{T}prayer:selach_na"/>'),
        ),
        (PROJECT / "second_day.xml", service("second_day", 5, reprint_body)),
    ]


def words(root):
    return " ".join("".join(root.itertext()).split())


REPRINTS = {"selichot/second_day/selach_na": T + "prayer:selach_na"}


@unittest.mock.patch.object(homes, "DUPLICATES", {})
@unittest.mock.patch.object(homes, "homes", return_value=({}, REPRINTS))
class TestPlace(unittest.TestCase):
    """A reprint's section transcludes the text's one home, with its wording and pages."""

    def place(self, reprint_body):
        docs, conditions = homes.place(documents(reprint_body))
        return {path.stem: root for path, root in docs}, conditions

    def test_an_identical_reprint_transcludes_the_home(self, _):
        by_name, conditions = self.place(
            "<tei:p>forgive now the sin of this people</tei:p>"
        )
        section = by_name["second_day"].find(
            f".//tei:div[@corresp='{S}selichot/second_day/selach_na']", NS
        )
        self.assertEqual(words(section), "")
        transclusions = section.findall("j:transclude", NS)
        self.assertEqual(
            [t.get("target") for t in transclusions], [T + "prayer:selach_na"]
        )
        self.assertIsNone(section.find("j:declare", NS))
        self.assertEqual(conditions, {})

    def test_a_reprint_differing_in_a_word_becomes_a_reading(self, _):
        by_name, conditions = self.place(
            "<tei:p>forgive now the sins of this people</tei:p>"
        )
        home = by_name["selach_na"]
        options = home.findall(".//tei:choice/j:option", NS)
        path = C + "prayer:selach_na/"
        self.assertEqual(
            [(o.get("corresp"), o.text) for o in options],
            [(path + "first_day", "sin"), (path + "second_day", "sins")],
        )
        self.assertEqual(
            conditions, {path + "first_day": True, path + "second_day": False}
        )
        section = by_name["second_day"].find(
            f".//tei:div[@corresp='{S}selichot/second_day/selach_na']", NS
        )
        declared = section.find("j:declare/tei:fs/tei:f", NS)
        self.assertEqual(declared.get("name"), path + "second_day")
        self.assertEqual(
            [etree.QName(c).localname for c in section],
            ["declare", "transclude", "endDeclare"],
        )

    def test_page_breaks_name_their_printing(self, _):
        by_name, _ = self.place(
            '<tei:p>forgive now the sin <tei:pb n="6" ed="1912"/>of this people</tei:p>'
        )
        breaks = by_name["selach_na"].findall(".//tei:pb", NS)
        self.assertEqual(
            [(b.get("n"), b.get("ed")) for b in breaks],
            [
                ("1", "1912 selichot/first_day/selach_na"),
                ("6", "1912 selichot/second_day/selach_na"),
            ],
        )
        # The reprint's break stands before the same word in the home.
        self.assertEqual(breaks[1].tail, "of this people")

    def test_a_reprint_that_is_another_text_is_refused(self, _):
        with self.assertRaises(ValueError):
            self.place("<tei:p>remember us for life king who desires life</tei:p>")


@unittest.mock.patch.object(homes, "DUPLICATES", {})
@unittest.mock.patch.object(
    homes,
    "homes",
    return_value=(
        {"selichot/second_day/selach_na": T + "prayer:selichot/second_day/x"},
        {},
    ),
)
class TestTexts(unittest.TestCase):
    def test_a_section_printing_its_own_text_takes_the_text_urn(self, _):
        docs, _ = homes.place(documents("<tei:p>words of its own</tei:p>"))
        by_name = {path.stem: root for path, root in docs}
        div = by_name["second_day"].find(
            f".//tei:div[@corresp='{T}prayer:selichot/second_day/x']", NS
        )
        self.assertEqual(words(div), "words of its own")


TEXT_IN_SERVICE = T + "prayer:selichot/second_day/rachamekha"


@unittest.mock.patch.object(homes, "DUPLICATES", {})
@unittest.mock.patch.object(
    homes,
    "homes",
    return_value=(
        {"selichot/second_day/rachamekha": TEXT_IN_SERVICE},
        {"selichot/second_day/rachamekha_again": TEXT_IN_SERVICE},
    ),
)
class TestHomeInService(unittest.TestCase):
    def test_its_breaks_name_its_own_section_not_the_service(self, _):
        # A home standing directly in its service is printed in the section it was, so a
        # whole-service printing does not make every unit of the service printed.
        day = document(
            f'<tei:div corresp="{S}selichot/second_day">'
            f'<tei:div corresp="{S}selichot/second_day/rachamekha">'
            '<tei:pb n="5" ed="1912"/><tei:p>great is thy mercy</tei:p></tei:div>'
            f'<tei:div corresp="{S}selichot/second_day/rachamekha_again">'
            '<tei:pb n="7" ed="1912"/><tei:p>great is thy mercy</tei:p></tei:div>'
            "</tei:div>"
        )
        docs, _ = homes.place([(PROJECT / "second_day.xml", day)])
        home = docs[0][1].find(f".//tei:div[@corresp='{TEXT_IN_SERVICE}']", NS)
        self.assertEqual(
            [(b.get("n"), b.get("ed")) for b in home.iter(f"{{{TEI}}}pb")],
            [
                ("5", "1912 selichot/second_day/rachamekha"),
                ("7", "1912 selichot/second_day/rachamekha_again"),
            ],
        )


class TestLetters(unittest.TestCase):
    def test_points_and_punctuation_do_not_count(self):
        self.assertEqual(homes.letters("סְלַח־נָא, Pardon!"), "סלח נא pardon")


if __name__ == "__main__":
    unittest.main()
