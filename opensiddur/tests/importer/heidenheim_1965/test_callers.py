"""Every caller decides a wording overlay's options; invented units and documents."""

import unittest
from pathlib import Path

from lxml import etree

from opensiddur.importer.heidenheim_1965.realizations import caller_declarations
from opensiddur.importer.heidenheim_1965.volume import Volume

J = "{http://jewishliturgy.org/ns/jlptei/2}"
X = "{http://www.w3.org/XML/1998/namespace}"
URN = "urn:x-opensiddur:text:prayer:invented"
FIRST = "urn:x-opensiddur:condition:prayer:invented/printing/first"
SECOND = "urn:x-opensiddur:condition:prayer:invented/printing/second"
PROJECT = "invented-project-he"
VOLUME = Volume("invented_item", {"he": PROJECT}, None)


def readings():
    segments = [
        {"corresp": URN + "/a", "fragments": [{"scan": "s1", "text": "אב"}]},
        {"corresp": URN + "/b", "fragments": [{"scan": "s1", "text": "גד"}]},
    ]
    return {
        "units": [{"stem": "invented", "urn": URN, "languages": {"he": segments}}],
        "wording_variants": [
            {
                "id": "invented_printings",
                "host": "invented",
                "lang": "he",
                "identity": URN + "/b",
                "readings": [{"corresp": FIRST}, {"corresp": SECOND}],
            }
        ],
    }


def caller(*targets, extra=""):
    transcludes = "".join(f'<j:transclude target="{t}"/>' for t in targets)
    return etree.fromstring(
        f'<TEI xmlns:j="http://jewishliturgy.org/ns/jlptei/2" xml:lang="he">'
        f"<div>{extra}{transcludes}</div></TEI>"
    )


def declared(root):
    return [
        {f.get("name"): f[0].get("value") for f in d.iter() if f.tag.endswith("}f")}
        for d in root.iter(J + "declare")
    ]


class CallerDeclarationTests(unittest.TestCase):
    path = Path("invented-project-he/caller.xml")

    def test_a_range_written_in_the_target_is_a_caller(self):
        root = caller(f"{URN}/a-b@{PROJECT}")
        caller_declarations([(self.path, root)], readings(), VOLUME)
        self.assertEqual(declared(root), [{FIRST: "true", SECOND: "false"}])

    def test_a_target_end_range_is_a_caller_too(self):
        root = etree.fromstring(
            '<TEI xmlns:j="http://jewishliturgy.org/ns/jlptei/2" xml:lang="he"><div>'
            f'<j:transclude target="{URN}/a" targetEnd="{URN}/b"/></div></TEI>'
        )
        caller_declarations([(self.path, root)], readings(), VOLUME)
        self.assertEqual(declared(root), [{FIRST: "true", SECOND: "false"}])

    def test_a_pointer_into_a_file_names_no_host(self):
        # A flow of a file's blocks: its hyphenated path is not a range.
        root = caller(f"/{PROJECT}/invented#printed_block_1")
        caller_declarations([(self.path, root)], readings(), VOLUME)
        self.assertEqual(declared(root), [])

    def test_report_only_leaves_the_document_and_names_the_caller(self):
        root = caller(f"{URN}/b@{PROJECT}")
        before = etree.tostring(root)
        undecided = caller_declarations(
            [(self.path, root)], readings(), VOLUME, insert=False
        )
        self.assertEqual(undecided, [(self.path, f"{URN}/b@{PROJECT}")])
        self.assertEqual(etree.tostring(root), before)

    def test_a_caller_that_already_decides_is_left_alone(self):
        decided = (
            '<j:declare xml:id="d"><fs xmlns="http://www.tei-c.org/ns/1.0" '
            'type="opensiddur:variant">'
            f'<f name="{FIRST}"><binary value="false"/></f>'
            f'<f name="{SECOND}"><binary value="true"/></f></fs></j:declare>'
        )
        root = caller(URN + "/b", extra=decided)
        self.assertEqual(
            caller_declarations([(self.path, root)], readings(), VOLUME, insert=False),
            [],
        )

    def test_a_pin_to_another_project_is_not_a_caller(self):
        root = caller(f"{URN}/b@another-volume-he")
        self.assertEqual(
            caller_declarations(
                [(self.path, root)],
                readings(),
                VOLUME,
                insert=False,
                projects=frozenset({PROJECT}),
            ),
            [],
        )
        # Without a project filter, the build declares it like any caller.
        caller_declarations([(self.path, root)], readings(), VOLUME)
        self.assertEqual(len(declared(root)), 1)

    def test_a_new_declaration_never_reuses_an_identifier(self):
        existing = (
            '<j:declare xml:id="canonical_caller_wording_0"/>'
            '<j:endDeclare target="#canonical_caller_wording_0"/>'
        )
        root = caller(URN + "/b", extra=existing)
        caller_declarations([(self.path, root)], readings(), VOLUME)
        identifiers = [d.get(X + "id") for d in root.iter(J + "declare")]
        self.assertEqual(len(identifiers), len(set(identifiers)))


if __name__ == "__main__":
    unittest.main()
