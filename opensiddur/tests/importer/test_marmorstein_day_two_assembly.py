"""The day-two assembly stage, on invented manifests and recipes."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from lxml import etree

from opensiddur.importer.heidenheim_1965 import assembly as shared_assembly
from opensiddur.importer.marmorstein_rosh_hashanah_2 import BOOK, PROJECTS, assembly
from opensiddur.importer.marmorstein_rosh_hashanah_2.assembly import Spine
from opensiddur.importer.scan.authoring import element

NS = {
    "t": "http://www.tei-c.org/ns/1.0",
    "j": "http://jewishliturgy.org/ns/jlptei/2",
    "xml": "http://www.w3.org/XML/1998/namespace",
}
URN = "urn:x-opensiddur:text:siddur:invented"
UNITS = {
    "alpha": {
        "stem": "alpha",
        "urn": URN + "/alpha",
        "languages": {"he": [{"fragments": []}], "en": [{"fragments": []}]},
    },
    "beta": {
        "stem": "beta",
        "urn": URN + "/beta",
        "languages": {"he": [{"fragments": []}]},
    },
}
FOLIOS = {10: "1", 11: "2"}
HEADINGS = {
    "invented_heading": {
        "file": "invented_heading",
        "urn": URN + "/heading",
        "head": {"he": "ראש", "en": "Head"},
    }
}


def local(node):
    return etree.QName(node).localname


def render(group, lang="he", notes=()):
    spine = Spine(lang, UNITS, FOLIOS, HEADINGS)
    for note in notes:
        spine.notes.setdefault(note["key"], []).append(note)
    parent = etree.Element("{%s}body" % NS["t"], nsmap={"tei": NS["t"], "j": NS["j"]})
    spine.group(parent, group)
    return parent[0] if len(parent) else None


def note(key, scan, witness="he", kind="instruction", text="הוראה"):
    return {
        "key": key,
        "kind": kind,
        "text": text,
        "scan": scan,
        "language": witness,
        "witness": witness,
    }


class ServiceTests(unittest.TestCase):
    def test_modules_ranges_and_languages(self):
        group = {
            "id": "g",
            "steps": [
                "alpha",
                "beta",
                {"module": "alpha", "part": "a", "targetEnd": "b"},
            ],
        }
        he = render(group).findall("j:transclude", NS)
        self.assertEqual(
            [t.get("target") for t in he],
            [
                f"{URN}/alpha@{PROJECTS['he']}",
                f"{URN}/beta@{PROJECTS['he']}",
                f"{URN}/alpha/a@{PROJECTS['he']}",
            ],
        )
        self.assertEqual(he[2].get("targetEnd"), URN + "/alpha/b")
        # beta has no English
        self.assertEqual(len(render(group, "en").findall("j:transclude", NS)), 2)

    def test_rubrics_of_this_language_with_page_breaks(self):
        notes = [
            note("a", 10),
            note("a", 10, witness="en"),
            note("b", 11, kind="editorial_note"),
            note("b", 11, kind="running_header"),
        ]
        div = render(
            {"id": "g", "steps": [{"notes": ["a"]}, {"notes": ["b"]}]}, notes=notes
        )
        self.assertEqual([local(k) for k in div], ["note", "pb", "note"])
        self.assertEqual(div[0].get("type"), "instruction")
        self.assertEqual(div[1].get("n"), "2")
        self.assertEqual(div[2].get("type"), "description")
        self.assertIn("/n10.jpg", div[2].get("facs"))

    def test_heading_title_declare_and_expanded_only(self):
        group = {
            "id": "g",
            "title": ["כותרת", None],
            "declare": ["recitation", {"silent": True, "repetition": False}],
            "steps": [
                {"id": "x", "expanded_only": True, "steps": ["alpha"]},
                {"id": "y", "heading": "invented_heading", "steps": []},
                {"notes": ["a"], "expanded_only": True},
                {"external": URN, "expanded_only": True},
            ],
        }
        div = render(group, notes=[note("a", 10)])
        self.assertEqual(
            [local(k) for k in div], ["head", "declare", "div", "endDeclare"]
        )
        self.assertEqual(div[1].get("{%s}id" % NS["xml"]), "g_settings")
        values = [b.get("value") for b in div[1].iter("{%s}binary" % NS["t"])]
        self.assertEqual(values, ["true", "false"])
        self.assertEqual(div[2][0].get("target"), f"{URN}/heading@{PROJECTS['he']}")
        self.assertIsNone(render(group, "en").find("t:head", NS))

    def test_explicit_items(self):
        group = {
            "id": "g",
            "head": '<tei:head xml:lang="he">ראש</tei:head>',
            "steps": [
                {"transclude": URN + "/x"},
                {"transclude": URN + "/y", "end": URN + "/z", "project": ""},
                {"transclude": URN + "/w", "project": "other"},
                {
                    "note": "א <tei:choice><tei:abbr>ח׳</tei:abbr><tei:expan>חזן</tei:expan></tei:choice>",
                    "type": "description",
                    "language": "he",
                    "facs_scan": 11,
                    "corresp": "urn:x-opensiddur:instruction:role/reader",
                },
                {"pb": 10},
                {"conditional": "c", "condition": "<j:all/>"},
                {"end_conditional": "c"},
                {"xml": '<tei:milestone unit="x"/>'},
            ],
        }
        div = render(group)
        kinds = [local(k) for k in div]
        self.assertEqual(
            kinds,
            [
                "head",
                "transclude",
                "transclude",
                "transclude",
                "note",
                "pb",
                "conditional",
                "endConditional",
                "milestone",
            ],
        )
        targets = [t.get("target") for t in div.findall("j:transclude", NS)]
        self.assertEqual(
            targets, [f"{URN}/x@{PROJECTS['he']}", URN + "/y", URN + "/w@other"]
        )
        self.assertEqual(div[4].find("t:choice/t:expan", NS).text, "חזן")
        self.assertEqual(
            div[4].get("corresp"), "urn:x-opensiddur:instruction:role/reader"
        )
        self.assertEqual(div[6].get("{%s}id" % NS["xml"]), "c")
        with self.assertRaisesRegex(ValueError, "Unknown service step"):
            render({"id": "g", "steps": [{"strange": 1}]})


class RemappedTests(unittest.TestCase):
    MODULE = (
        '<TEI xmlns="http://www.tei-c.org/ns/1.0" '
        'xmlns:j="http://jewishliturgy.org/ns/jlptei/2"><text><body>'
        '<div corresp="urn:x-opensiddur:text:siddur:invented/place">\n  '
        '<j:declare xml:id="w"><fs/></j:declare>\n  '
        '<div facs="f"><p><j:transclude target="urn:a"/> '
        '<j:transclude target="urn:b"/> </p></div>\n  '
        '<j:endDeclare target="#w"/>\n</div></body></text></TEI>'
    )

    def placed(self, lang="he"):
        root = etree.fromstring(self.MODULE)
        spine = Spine(lang, UNITS, FOLIOS, HEADINGS, placed=lambda: {"reprint": root})
        parent = etree.Element("{%s}body" % NS["t"], nsmap={"tei": NS["t"]})
        spine.group(parent, {"id": "g", "steps": [{"remapped": "reprint"}]})
        return parent[0]

    def test_a_reprint_in_place_is_its_module_content_with_ids_of_its_own(self):
        div = self.placed()
        self.assertEqual([local(k) for k in div], ["declare", "p", "endDeclare"])
        self.assertEqual(div[0].get("{%s}id" % NS["xml"]), "reprint_w")
        self.assertEqual(div[2].get("target"), "#reprint_w")
        # The file's layout goes; the words' spaces stay.
        self.assertIsNone(div[0].tail)
        self.assertEqual(div[1][0].tail, " ")
        self.assertIsNone(div.find("t:div", NS))

    def test_a_reprint_is_hebrew_only(self):
        self.assertEqual(len(self.placed("en")), 0)


class RepeatedPlacementTests(unittest.TestCase):
    def test_a_printing_placed_again_numbers_its_ids(self):
        X = "{%s}id" % NS["xml"]
        J = "{http://jewishliturgy.org/ns/jlptei/2}"
        root = etree.Element("{%s}body" % NS["t"])

        def occurrence():
            declare = etree.Element(J + "declare")
            declare.set(X, "w")
            end = etree.Element(J + "endDeclare", target="#w")
            return [declare, end]

        for _ in range(3):
            nodes = occurrence()
            assembly.repeated_ids(root, nodes)
            root.extend(nodes)
        self.assertEqual(
            [node.get(X) or node.get("target") for node in root],
            ["w", "#w", "w_2", "#w_2", "w_3", "#w_3"],
        )


class GuardTests(unittest.TestCase):
    def test_expanded_only_steps_unknown_kinds_and_steps(self):
        group = {
            "id": "g",
            "steps": [
                {"module": "alpha", "part": "a", "expanded_only": True},
                {"transclude": URN, "expanded_only": True},
            ],
        }
        self.assertEqual(len(render(group)), 0)
        with self.assertRaisesRegex(ValueError, "unknown kind rubric"):
            render(
                {"id": "g", "steps": [{"notes": ["a"]}]},
                notes=[note("a", 10, kind="rubric")],
            )
        for step in ({"external": URN}, {"editorial": ["א", "a"]}):
            with (
                self.subTest(step),
                self.assertRaisesRegex(ValueError, "Unknown service step"),
            ):
                render({"id": "g", "steps": [step]})

    def test_a_heading_without_this_language_is_left_out(self):
        spine = Spine(
            "en", UNITS, FOLIOS, {"h": {"urn": URN + "/heading", "head": {"he": "ראש"}}}
        )
        parent = etree.Element("{%s}body" % NS["t"])
        div = spine.group(parent, {"id": "g", "heading": "h", "steps": []})
        self.assertEqual(len(div), 0)


class ManifestTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.source = root / "sources" / BOOK
        self.projects = root / "projects" / "project"
        self.source.mkdir(parents=True)
        (self.source / "pages.json").write_text(
            json.dumps({"pages": [{"scan_page": 10, "printed_page": "1"}]}),
            encoding="utf-8",
        )
        readings = {
            "units": list(UNITS.values()),
            "service_rubrics": [note("a", 10)],
            "services": {
                "order": {"id": "order", "steps": [{"notes": ["a"]}, "alpha"]}
            },
        }
        (self.source / "readings.json").write_text(
            json.dumps(readings), encoding="utf-8"
        )
        (self.source / "assembly").mkdir()
        (self.source / "assembly" / "later.json").write_text(
            json.dumps(
                {
                    "he": [{"id": "later", "steps": [{"transclude": URN + "/he"}]}],
                    "en": [{"transclude": URN + "/en"}],
                }
            ),
            encoding="utf-8",
        )
        settings = self.source / "assembly" / "settings" / PROJECTS["he"]
        settings.mkdir(parents=True)
        (settings / "book.yaml").write_text("# kept\nbook: {}\n", encoding="utf-8")
        manifest = {
            "headings": [
                {
                    "file": "invented_heading",
                    "urn": URN + "/heading",
                    "head": {"he": "ראש", "en": "Head"},
                }
            ],
            "spines": [
                {
                    "file": "invented_spine",
                    "urn": URN,
                    "title": {"he": "שם", "en": "Name"},
                    "header": {
                        "edition": "Invented edition.",
                        "transcription": "Invented transcription",
                        "sources": ["/{lang}/index#a", "/{lang}/index#b"],
                        "pages": {"he": ["1", "2"]},
                    },
                    "sections": [
                        {"recipe": "readings/services/order"},
                        {"recipe": "assembly/later", "into": "order", "wrap": True},
                    ],
                },
                {
                    "file": "expanded",
                    "project": "expanded-project-he",
                    "urn": URN + "/expanded",
                    "title": {"he": "מורחב"},
                    "outer": False,
                    "header": {
                        "source_xml": "<tei:bibl><tei:note>n</tei:note></tei:bibl>"
                    },
                    "sections": [{"recipe": "assembly/later"}],
                },
            ],
            "settings": [{"project": PROJECTS["he"], "variant": "book"}],
        }
        (self.source / "assembly.json").write_text(
            json.dumps(manifest), encoding="utf-8"
        )

    def built(self):
        return {
            str(p.relative_to(self.projects)): r
            for p, r in assembly.documents(self.source, self.projects)
        }

    def test_canonical_printings_need_the_modules_stage_homes(self):
        from opensiddur.tests.importer.test_marmorstein_day_two_modules import (
            homed_readings,
        )

        path = self.source / "readings.json"
        readings = json.loads(path.read_text(encoding="utf-8"))
        homed = homed_readings()
        readings["units"] += homed["units"]
        for key in ("wording_variants", "canonical_printings"):
            readings[key] = homed[key]
        path.write_text(json.dumps(readings), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "run it first"):
            self.built()

    def test_a_transcluded_overlay_host_gets_its_printed_wording_declared(self):
        path = self.source / "readings.json"
        readings = json.loads(path.read_text(encoding="utf-8"))
        first = "urn:x-opensiddur:condition:siddur:invented/printing/first"
        second = "urn:x-opensiddur:condition:siddur:invented/printing/second"
        readings["wording_variants"] = [
            {
                "id": "alpha_printings",
                "host": "alpha",
                "lang": "he",
                "identity": URN + "/alpha/a",
                "readings": [{"corresp": first}, {"corresp": second}],
            }
        ]
        path.write_text(json.dumps(readings), encoding="utf-8")
        he = self.built()[f"{PROJECTS['he']}/invented_spine.xml"]
        [transclude] = [
            t
            for t in he.iter("{%s}transclude" % NS["j"])
            if t.get("target") == f"{URN}/alpha@{PROJECTS['he']}"
        ]
        declare = transclude.getprevious()
        self.assertEqual(local(declare), "declare")
        self.assertEqual(
            {f.get("name"): f[0].get("value") for f in declare.iter("{%s}f" % NS["t"])},
            {first: "true", second: "false"},
        )
        self.assertEqual(local(transclude.getnext()), "endDeclare")

    def test_sections_nest_and_headers_take_overrides(self):
        built = self.built()
        he = built[f"{PROJECTS['he']}/invented_spine.xml"]
        outer = he.find("t:text/t:body/t:div", NS)
        self.assertEqual(outer.get("{%s}id" % NS["xml"]), "invented_spine")
        order = outer[0]
        self.assertEqual([local(k) for k in order], ["note", "transclude", "div"])
        wrapper = order[2]
        self.assertIsNone(wrapper.get("{%s}id" % NS["xml"]))
        self.assertEqual(wrapper[0].get("{%s}id" % NS["xml"]), "later")
        self.assertEqual(
            he.findtext(".//t:edition", namespaces=NS), "Invented edition."
        )
        self.assertEqual(
            he.findtext(".//t:resp[@key='trc']", namespaces=NS),
            "Invented transcription",
        )
        self.assertEqual(
            [p.get("target") for p in he.iter("{%s}ptr" % NS["t"])],
            [f"/{PROJECTS['he']}/index#a", f"/{PROJECTS['he']}/index#b"],
        )
        self.assertEqual(he.find(".//t:biblScope", NS).get("to"), "2")
        en = built[f"{PROJECTS['en']}/invented_spine.xml"]
        self.assertEqual(en.find(".//t:biblScope", NS), None)
        self.assertEqual(
            en.xpath(
                ".//t:div[@xml:id='order']/t:div/j:transclude",
                namespaces={"t": NS["t"], "j": NS["j"]},
            )[0].get("target"),
            f"{URN}/en@{PROJECTS['en']}",
        )
        expanded = built["expanded-project-he/expanded.xml"]
        body = expanded.find("t:text/t:body", NS)
        self.assertEqual(body[0].get("{%s}id" % NS["xml"]), "later")
        self.assertEqual(
            expanded.findtext(".//t:sourceDesc/t:bibl/t:note", namespaces=NS), "n"
        )
        heading = built[f"{PROJECTS['en']}/invented_heading.xml"]
        self.assertEqual(heading.findtext(".//t:body//t:head", namespaces=NS), "Head")

    def test_a_spine_read_back_keeps_its_committed_markup(self):
        (self.source / "assembly" / "many.json").write_text(
            json.dumps(
                {
                    "first": {"he": [{"transclude": URN + "/first"}]},
                    "read_back": {
                        "he": [{"id": "kept", "steps": [{"transclude": URN + "/a"}]}]
                    },
                }
            ),
            encoding="utf-8",
        )
        manifest = {
            "spines": [
                {
                    "file": "read_back",
                    "urn": URN + "/read_back",
                    "title": {"he": "Name"},
                    "outer": False,
                    "header": {
                        "edition": {"he": "Its own edition."},
                        "title_attributes": {"he": {"xml:lang": "en", "resp": "r"}},
                    },
                    "front": {"he": "<tei:front><tei:p>front</tei:p></tei:front>"},
                    "standoff": {
                        "he": ['<tei:standOff type="notes"><tei:note/></tei:standOff>']
                    },
                    "standoff_before_text": {"he": ['<tei:standOff type="settings"/>']},
                    "sections": [{"recipe": "assembly/many/read_back"}],
                }
            ]
        }
        (self.source / "assembly.json").write_text(
            json.dumps(manifest), encoding="utf-8"
        )
        root = self.built()[f"{PROJECTS['he']}/read_back.xml"]
        self.assertEqual(
            [local(child) for child in root],
            ["teiHeader", "standOff", "text", "standOff"],
        )
        self.assertEqual(root[1].get("type"), "settings")
        self.assertEqual(root[3].get("type"), "notes")
        title = root.find(".//t:titleStmt/t:title", NS)
        self.assertEqual(
            (title.get("{%s}lang" % NS["xml"]), title.get("resp")), ("en", "r")
        )
        self.assertEqual(
            root.findtext(".//t:edition", namespaces=NS), "Its own edition."
        )
        text = root.find("t:text", NS)
        self.assertEqual([local(child) for child in text], ["front", "body"])
        kept = text.find("t:body/t:div", NS)
        self.assertEqual(kept.get("{%s}id" % NS["xml"]), "kept")
        self.assertEqual(kept[0].get("target"), f"{URN}/a@{PROJECTS['he']}")

    def test_two_entries_may_not_write_one_file(self):
        manifest = json.loads(
            (self.source / "assembly.json").read_text(encoding="utf-8")
        )
        manifest["spines"].append(dict(manifest["spines"][0]))
        (self.source / "assembly.json").write_text(
            json.dumps(manifest), encoding="utf-8"
        )
        with self.assertRaisesRegex(ValueError, "Two manifest entries write"):
            self.built()

    def test_a_section_needs_its_group(self):
        manifest = json.loads(
            (self.source / "assembly.json").read_text(encoding="utf-8")
        )
        manifest["spines"][0]["sections"][1]["into"] = "absent"
        (self.source / "assembly.json").write_text(
            json.dumps(manifest), encoding="utf-8"
        )
        with self.assertRaisesRegex(ValueError, "no group absent"):
            self.built()

    def test_index_starts_from_the_opening_document(self):
        def opening(lang, pages, layouts):
            root = etree.Element(
                "{%s}TEI" % NS["t"], nsmap={"tei": NS["t"], "j": NS["j"]}
            )
            desc = element(element(root, "teiHeader"), "fileDesc")
            element(element(desc, "editionStmt"), "edition", "Opening.")
            element(element(element(root, "text"), "body"), "div", corresp="urn:x-root")
            return root

        for name in ("front_resolved.json", "front_layout.json"):
            (self.source / name).write_text(json.dumps({"pages": []}), encoding="utf-8")
        spec = {
            "file": "index",
            "index": True,
            "edition": "Indexed.",
            "title": {"he": ""},
            "urn": "",
            "sections": [{"recipe": "assembly/later"}],
        }
        with patch(
            "opensiddur.importer.marmorstein_rosh_hashanah_2.build.opening_document",
            opening,
        ):
            _, recipes, units = assembly.load(self.source)
            root = assembly.spine_document(
                spec, "he", recipes, units, {}, {}, self.source
            )
        self.assertEqual(root.findtext(".//t:edition", namespaces=NS), "Indexed.")
        self.assertEqual(
            root.find("t:text/t:body/t:div/t:div", NS).get("{%s}id" % NS["xml"]),
            "later",
        )

    def test_settings_check_write_and_refusal(self):
        target = self.projects.parent / "settings" / PROJECTS["he"] / "book.yaml"
        with redirect_stdout(io.StringIO()):
            counts = assembly.check(self.source, self.projects)
        self.assertEqual(counts["missing"], 6)
        target.parent.mkdir(parents=True)
        target.write_text("book: {changed: true}\n", encoding="utf-8")
        arguments = [
            "--source-root",
            str(self.source.parent),
            "--project-directory",
            str(self.projects),
        ]
        with (
            patch.object(shared_assembly, "write_documents", return_value=[]),
            redirect_stderr(io.StringIO()) as error,
        ):
            self.assertEqual(assembly.main(arguments), 1)
        self.assertIn("refusing to change existing settings", error.getvalue())
        with (
            patch.object(shared_assembly, "write_documents", return_value=[]),
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(assembly.main(arguments + ["--overwrite"]), 0)
        self.assertEqual(target.read_text(encoding="utf-8"), "# kept\nbook: {}\n")

    def test_other_stages_leave_the_assembly_files_alone(self):
        owned = assembly.owned_paths(self.source, self.projects)
        self.assertIn(
            (self.projects / PROJECTS["en"] / "invented_heading.xml").resolve(), owned
        )
        self.assertIn(
            (self.projects / "expanded-project-he" / "expanded.xml").resolve(), owned
        )
        targets = [
            (self.projects / PROJECTS["he"] / "invented_spine.xml", None),
            (self.projects / PROJECTS["he"] / "module.xml", None),
            (self.projects.parent / "settings" / PROJECTS["he"] / "book.yaml", None),
        ]
        kept = assembly.without_owned(targets, self.source, self.projects)
        self.assertEqual([t[0].name for t in kept], ["module.xml"])
        self.assertEqual(
            assembly.owned_paths(self.source / "absent", self.projects), frozenset()
        )

    def test_an_extract_is_built_and_owned(self):
        path = self.source / "assembly.json"
        manifest = json.loads(path.read_text(encoding="utf-8"))
        urn = "urn:x-opensiddur:text:prayer:invented/part"
        manifest["extracts"] = [
            {
                "file": "extracted",
                "project": "expanded-project-he",
                "from": "first-day-he/whole",
                "urn": urn,
                "title": "חלק",
                "lang": "he",
                "note": "The part.",
            }
        ]
        path.write_text(json.dumps(manifest), encoding="utf-8")
        whole = self.projects / "first-day-he" / "whole.xml"
        whole.parent.mkdir(parents=True)
        whole.write_text(
            '<TEI xmlns="http://www.tei-c.org/ns/1.0" xml:lang="he"><teiHeader>'
            "<fileDesc><titleStmt><title>t</title></titleStmt><editionStmt>"
            "<edition>e</edition></editionStmt><publicationStmt><idno>i</idno>"
            "</publicationStmt><sourceDesc/></fileDesc></teiHeader><text><body><div>"
            '<pb facs="https://example.test/n1.jpg" n="1"/>'
            f'<p><seg source="{urn}">מלים</seg></p></div></body></text></TEI>',
            encoding="utf-8",
        )
        target = self.projects / "expanded-project-he" / "extracted.xml"
        self.assertIn(
            target.resolve(), assembly.owned_paths(self.source, self.projects)
        )
        built = self.built()["expanded-project-he/extracted.xml"]
        self.assertEqual(
            built.find(".//{http://www.tei-c.org/ns/1.0}div").get("corresp"), urn
        )


if __name__ == "__main__":
    unittest.main()
