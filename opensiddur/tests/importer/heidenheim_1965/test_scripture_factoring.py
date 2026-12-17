"""Complete Scripture ownership, independent of source paragraph/page layout."""

import unittest
from copy import deepcopy
from pathlib import Path

from lxml import etree

from opensiddur.importer.heidenheim_1965.scripture_factoring import (
    BIBLE,
    NS,
    SID,
    T,
    _continuous_printing_separator,
    _excerpt_extent,
    _release_embedded_verse,
    _scripture_printing_choice,
    _verses,
    add_aligned_verse_parts,
    factor_scripture_half_row,
    factor_scripture_printings,
    factor_scripture_range_row,
    factor_scripture_work,
)
from opensiddur.importer.scan.selectors import SourceSelectors


class ScriptureFactoringTests(unittest.TestCase):
    def test_bounded_existing_range_keeps_the_authored_row_and_rejects_changed_words(
        self,
    ):
        chapter = BIBLE + "psalms/8"
        row = SID + "test/documentary_row"
        first, last = f"{chapter}/4", f"{chapter}/5"

        def document(content):
            return etree.fromstring(
                f'<TEI xmlns="{T[1:-1]}" xml:lang="he"><text><body>'
                f"{content}</body></text></TEI>"
            )

        original = document(
            f'<p><seg><milestone unit="verse" corresp="{first}"/>First'
            f'<milestone unit="verse"/></seg> <seg><milestone unit="verse" corresp="{last}"/>'
            'Second<milestone unit="verse"/></seg></p>'
        )
        printed = " ".join(
            f'<seg type="quotation" source="{verse}"><milestone unit="chapter"'
            f' corresp="{row}/chapter_{i}" source="{chapter}"/>'
            f'<milestone unit="verse" corresp="{row}/verse_{i}"/>{words}'
            '<milestone unit="verse"/><milestone unit="chapter"/></seg>'
            for i, (verse, words) in enumerate(((first, "First"), (last, "Second")), 1)
        )
        duplicate = document(
            f'<div corresp="{row}"><p><seg type="prayer">{printed}</seg></p></div>'
        )
        docs = {"example-he/source.xml": original, "example-he/rows.xml": duplicate}
        spec = {
            "work": first,
            "target_end": last,
            "provider": {"path": "example-he/source.xml"},
            "row": {
                "path": "example-he/rows.xml",
                "root": row,
                "whole_chapter": "/tei:TEI/tei:text/tei:body/tei:div/tei:p",
                "prayer_envelope": True,
            },
        }
        outputs, _ = factor_scripture_range_row(docs.items(), spec)
        [(path, result)] = outputs
        self.assertEqual(str(path), "example-he/rows.xml")
        self.assertEqual(result.xpath("//tei:div/@corresp", namespaces=NS), [row])
        call = result.xpath("//tei:p/j:transclude", namespaces=NS)[0]
        self.assertEqual(
            (call.get("target"), call.get("targetEnd")),
            (first + "@example-he", last + "@example-he"),
        )
        duplicate.xpath(".//tei:milestone[@unit='verse'][@corresp]", namespaces=NS)[
            -1
        ].tail = "Changed"
        with self.assertRaisesRegex(ValueError, "differs in words"):
            factor_scripture_range_row(docs.items(), spec)

    def test_a_continuous_chapter_ends_each_verse_at_the_next_named_start(self):
        chapter = BIBLE + "psalms/148"
        root = etree.fromstring(
            f'<tei:TEI xmlns:tei="{T[1:-1]}"><tei:text><tei:body><tei:p>'
            f'<tei:milestone unit="verse" corresp="{chapter}/1"/>First '
            f'<tei:milestone unit="verse" corresp="{chapter}/2"/>Second '
            '<tei:milestone unit="verse"/>Unrelated.</tei:p></tei:body></tei:text></tei:TEI>'
        )
        expected = [chapter + "/1", chapter + "/2"]
        with self.assertRaisesRegex(ValueError, "explicit same-block closer"):
            _verses(root, expected)
        ranges = _verses(root, expected, adjacent=True)
        self.assertEqual([start.tail for start, _, _ in ranges], ["First ", "Second "])
        self.assertIs(ranges[0][1], ranges[1][0])
        self.assertEqual(ranges[1][1].tail, "Unrelated.")

    def test_continuous_alternate_carries_its_own_interverse_space(self):
        def source(content):
            return etree.fromstring(
                f'<TEI xmlns="{T[1:-1]}"><text><body><p>{content}</p>'
                "</body></text></TEI>"
            )

        one = '<milestone unit="verse" corresp="one"/>'
        two = '<milestone unit="verse" corresp="two"/>'
        end = '<milestone unit="verse"/>'
        first = _verses(
            source(one + "First " + two + "Second" + end), ["one", "two"], adjacent=True
        )
        other = _verses(
            source(
                f"<seg>{one}Other<hi>:</hi>{end}"
                f'<milestone unit="chapter"/></seg>\n'
                f"<seg>{two}Next{end}</seg>"
            ),
            ["one", "two"],
            inline=True,
        )
        seam = _continuous_printing_separator(*other)
        flags = {"primary": "first", "alternate": "other"}
        _scripture_printing_choice(first[0], other[0], flags, separator=seam)
        _scripture_printing_choice(first[1], other[1], flags)
        parent = first[0][0].getparent()
        for flag, expected in (("first", "First Second"), ("other", "Other:\nNext")):
            readings = parent.xpath(".//*[@corresp=$flag]", flag=flag)
            self.assertEqual("".join("".join(n.itertext()) for n in readings), expected)

    def test_excerpt_must_be_a_proper_consecutive_canonical_run(self):
        book = BIBLE + "psalms"
        chapter = book + "/24"
        verses = [chapter + f"/{i}" for i in range(1, 6)]
        marks = "".join(f'<milestone unit="verse" corresp="{urn}"/>' for urn in verses)
        reference = etree.fromstring(
            f'<TEI xmlns="{T[1:-1]}"><div corresp="{book}">{marks}</div></TEI>'
        )
        path = Path("example-he/psalms.xml")
        spec = {
            "work": chapter,
            "extent": {
                "kind": "excerpt",
                "reference_path": str(path),
                "chapters": [{"target": chapter, "verses": verses}],
                "excerpt": verses[2:],
            },
        }
        self.assertEqual(_excerpt_extent({path: reference}, spec), verses[2:])
        for ordered in (verses, verses[2::2], verses[2:][::-1], verses[2:3]):
            with self.subTest(ordered=ordered):
                rejected = deepcopy(spec)
                rejected["extent"]["excerpt"] = ordered
                with self.assertRaisesRegex(ValueError, "proper consecutive"):
                    _excerpt_extent({path: reference}, rejected)

    def test_paired_excerpt_does_not_promote_reprise_or_unbound_layout(self):
        chapter = BIBLE + "psalms/24"
        verses = [chapter + f"/{i}" for i in range(1, 5)]
        exact = verses[:3]
        old = SID + "test/song"
        names = [old + "/opening", exact[1], exact[2], old + "/reprise"]
        words = ["First verse.", "Second verse.", "Third verse.", "Third verse."]
        refs = "".join(f'<milestone unit="verse" corresp="{urn}"/>' for urn in verses)
        documents = {
            "canonical-he/psalms.xml": etree.fromstring(
                f'<TEI xmlns="{T[1:-1]}"><div corresp="{BIBLE}psalms">{refs}</div></TEI>'
            )
        }
        spec = {
            "contract": "scripture-printings",
            "shape": "paired_groups",
            "work": chapter,
            "extent": {
                "kind": "excerpt",
                "reference_path": "canonical-he/psalms.xml",
                "chapters": [{"target": chapter, "verses": verses}],
                "excerpt": exact,
            },
            "printing_flags": {
                "primary": chapter.replace(":text:", ":condition:") + "/primary",
                "alternate": chapter.replace(":text:", ":condition:") + "/alternate",
            },
            "default_printing": "primary",
            "conditional_verse": exact[2],
            "groups": [
                {"first": exact[0], "last": exact[0]},
                {"first": exact[1], "last": exact[2]},
            ],
            "witnesses": {},
        }
        for language in ("he", "en"):
            owner = f"edition-{language}"
            stanza = "".join(
                f'<tei:milestone unit="verse" corresp="{name}"/>{text} '
                for name, text in zip(names, words, strict=True)
            )
            root = etree.fromstring(
                f'<tei:TEI xmlns:tei="{T[1:-1]}" xml:lang="{language}">'
                f'<tei:teiHeader><tei:fileDesc><tei:publicationStmt><tei:idno type="urn">{old}@{owner}</tei:idno>'
                f'</tei:publicationStmt></tei:fileDesc></tei:teiHeader><tei:text><tei:body><tei:div corresp="{old}"><tei:p>'
                f'<tei:milestone unit="chapter" corresp="{old}/chapter" source="{chapter}"/>'
                f'{stanza}<tei:milestone unit="verse"/><tei:milestone unit="chapter"/>'
                "</tei:p></tei:div></tei:body></tei:text></tei:TEI>"
            )
            source = f"{owner}/song.xml"
            documents[source] = root
            si = SourceSelectors(root)

            def binding(node, si=si):
                return {
                    "xpath": si.path_for(node),
                    "tag": etree.QName(node).localname,
                    **dict(node.attrib),
                }

            paragraph = root.find(".//" + T + "p")
            ranges = [
                {
                    "start": binding(paragraph[i + 1]),
                    "terminator": binding(paragraph[i + 2]),
                    "include_final_tail": True,
                    "text": word,
                    "pages": [],
                    "attributions": [],
                    "target": target,
                }
                for i, (word, target) in enumerate(
                    zip(words, [*exact, exact[-1]], strict=True)
                )
            ]
            spec["witnesses"][language] = {
                "source": source,
                "provider": f"{owner}/excerpt.xml",
                "root": binding(paragraph.getparent()),
                "publication": binding(root.find(".//" + T + "idno")),
                "printed_container": binding(paragraph),
                "local_chapter": binding(paragraph[0]),
                "structural_markers": [binding(paragraph[-1])],
                "format": {"provider": "single_p", "caller": "single_p"},
                "source_verses": ranges[:3],
                "closing_repeat": ranges[-1],
                "preserved_notes": [],
                "caller_retained_aliases": [names[0], names[-1]],
            }
        outputs, _ = factor_scripture_printings(documents.items(), spec)
        result = {str(path): value for path, value in outputs}
        for lang in ("he", "en"):
            provider = result[f"edition-{lang}/excerpt.xml"]
            self.assertEqual(
                provider.xpath("//tei:milestone/@corresp", namespaces=NS), exact
            )
            caller = result[f"edition-{lang}/song.xml"]
            calls = caller.xpath("//j:transclude", namespaces=NS)
            self.assertEqual(
                [n.get("target") for n in calls],
                [v + f"@edition-{lang}" for v in exact[:2]],
            )
            self.assertEqual(calls[-1].get("targetEnd"), exact[-1] + f"@edition-{lang}")
            self.assertIsNotNone(
                caller.find(f".//{T}milestone[@corresp='{names[-1]}']")
            )
        english = documents["edition-en/song.xml"].find(".//" + T + "p")
        blank = etree.Element(T + "lb")
        english.insert(0, blank)
        with self.assertRaisesRegex(ValueError, "unbound body markup"):
            factor_scripture_printings(documents.items(), spec)
        english.remove(blank)
        bad = deepcopy(spec)
        reprise = bad["witnesses"]["en"]["closing_repeat"]["start"]
        node = SourceSelectors(documents["edition-en/song.xml"]).select(reprise)
        node.set("corresp", verses[-1])
        reprise["corresp"] = verses[-1]
        bad["witnesses"]["en"]["caller_retained_aliases"][-1] = verses[-1]
        bad["witnesses"]["en"]["source_verses"][-1]["terminator"]["corresp"] = verses[
            -1
        ]
        with self.assertRaisesRegex(ValueError, "legacy occurrence identity"):
            factor_scripture_printings(documents.items(), bad)

    def test_half_verse_row_reuses_exact_extent_and_refuses_word_drift(self):
        work = BIBLE + "song_of_songs/8/5/a"
        context = SID + "test/song_row"
        row_path = "edition-he/song_row.xml"
        provider_path = "edition-he/song.xml"

        def doc(body):
            return etree.fromstring(
                f'<tei:TEI xmlns:tei="{T[1:-1]}" xml:lang="he">'
                f"<tei:text><tei:body>{body}</tei:body></tei:text></tei:TEI>"
            )

        provider = doc(
            f'<tei:div><tei:p><tei:milestone unit="half-verse" corresp="{work}"/>'
            '<tei:pb facs="source.jpg"/>Exact half.'
            '<tei:milestone unit="half-verse"/></tei:p></tei:div>'
        )
        chapter, verse = work.rsplit("/", 2)[0], work.rsplit("/", 1)[0]
        aliases = [context + f"/text_{n}" for n in range(3)]
        row = doc(
            f'<tei:div corresp="{context}"><tei:p>'
            f'<tei:seg type="quotation" source="{work}">'
            f'<tei:milestone unit="chapter" source="{chapter}" corresp="{aliases[0]}"/>'
            f'<tei:milestone unit="verse" source="{verse}" corresp="{aliases[1]}"/>'
            f'<tei:milestone unit="half-verse" n="a" corresp="{aliases[2]}"/>'
            '<tei:pb facs="source.jpg"/>Exact half.'
            '<tei:milestone unit="half-verse"/><tei:milestone unit="verse"/>'
            '<tei:milestone unit="chapter"/></tei:seg>'
            '<tei:milestone unit="prayer-part"/></tei:p></tei:div>'
        )
        docs = [(provider_path, provider), (row_path, row)]
        spec = {
            "work": work,
            "provider": {"path": provider_path},
            "row": {
                "path": row_path,
                "root": context,
                "retired": aliases,
                "block": {"xpath": "/tei:TEI/tei:text/tei:body/tei:div/tei:p"},
            },
        }
        [(_, after)], _ = factor_scripture_half_row(docs, spec)
        self.assertEqual(
            after.xpath(".//j:transclude/@target", namespaces=NS),
            [work + "@edition-he"],
        )
        self.assertTrue(
            after.xpath(".//tei:milestone[@unit='prayer-part']", namespaces=NS)
        )
        row.find(".//" + T + "pb").tail = "Different words."
        with self.assertRaisesRegex(ValueError, "differs in wording"):
            factor_scripture_half_row(docs, spec)

    def test_chapter_printings_keep_distinct_source_pages_and_call_local_citations(
        self,
    ):
        documents, base = self.fixture()
        first = documents["edition-he/reading.xml"]
        row = documents["edition-he/rows.xml"]
        other = deepcopy(first)
        documents["edition-he/alternate.xml"] = other
        chapter = base["extent"]["chapters"][0]["target"]
        verses = base["extent"]["chapters"][0]["verses"]
        primary_root = first.find(".//" + T + "body")[0]
        alternate_root = other.find(".//" + T + "body")[0]
        alt_urn = SID + "test/other_printing"
        alternate_root.set("corresp", alt_urn)
        other.find(".//" + T + "idno").text = alt_urn + "@edition-he"
        aliases = []
        for n, verse in enumerate(verses, 1):
            marker = alternate_root.xpath("//*[@corresp=$verse]", verse=verse)[0]
            alias = alt_urn + f"/verse_{n}"
            marker.set("corresp", alias)
            aliases.append({"alias": alias, "verse": verse})
            marker.getnext().set("facs", "alternate_scan")
            span = marker.getnext().getnext()
            span.attrib.update({"type": "quotation", "source": verse})
            span.text = f"Alternate{n} "
            row_spans = row.xpath(
                "//tei:seg[@source=$verse]", namespaces=NS, verse=verse
            )
            row_spans[0][0].set("facs", "alternate_scan")
            row_spans[0][1].text = span.text
        for node in alternate_root.iter(T + "milestone"):
            if node.get("corresp", "").startswith(primary_root.get("corresp") + "/"):
                node.set(
                    "corresp",
                    node.get("corresp").replace(primary_root.get("corresp"), alt_urn),
                )
        chapter_div = etree.SubElement(
            primary_root, T + "div", corresp=chapter, facs="primary_scan"
        )
        duplicate = etree.SubElement(chapter_div, T + "pb", facs="primary_scan")
        p = None
        for child in list(primary_root[0]):
            if child.get("unit") == "prayer-part":
                p = etree.SubElement(chapter_div, T + "p")
            if child.tag == T + "pb":
                child.set("facs", "primary_scan")
            p.append(child)
        primary_root.remove(primary_root[0])
        anchor = etree.Element(
            T + "anchor",
            {"{http://www.w3.org/XML/1998/namespace}id": "alternate_title"},
        )
        alternate_root[0].insert(0, anchor)
        notes = {}
        for key, edition, target in (
            ("primary", first, verses[0] + "@edition-he"),
            ("alternate", other, "#alternate_title"),
        ):
            note = etree.SubElement(
                etree.SubElement(edition, T + "standOff", type="notes"),
                T + "note",
                type="citation",
                target=target,
            )
            note.text = key
            notes[key] = {
                "xpath": note.getroottree().getpath(note),
                "target": target,
                "owner": "caller",
            }
        flags = {
            name: chapter.replace(":text:", ":condition:") + "/" + name
            for name in ("primary", "alternate")
        }
        spec = {
            "work": chapter,
            "extent": dict(base["extent"], kind="chapter"),
            "printing_flags": flags,
            "witnesses": {
                "he": {
                    "provider": "edition-he/jonah.xml",
                    "primary": dict(base["callers"]["he"], citation=notes["primary"]),
                    "alternate": {
                        "path": "edition-he/alternate.xml",
                        "root": alt_urn,
                        "notes": [notes["alternate"]],
                        "verses": aliases,
                    },
                    "rows": base["documentary_callers"]["he"],
                }
            },
        }
        changed, _ = factor_scripture_printings(documents.items(), spec)
        result = {str(path): root for path, root in changed}
        provider = result["edition-he/jonah.xml"]
        self.assertFalse(
            provider.xpath(
                "//tei:standOff|//tei:pb[not(ancestor::j:option)]", namespaces=NS
            )
        )
        for label in flags:
            self.assertEqual(
                provider.xpath(
                    "//j:option[@corresp=$flag]//tei:pb/@facs",
                    namespaces=NS,
                    flag=flags[label],
                ),
                [label + "_scan"] * 2,
            )
        self.assertEqual(
            result["edition-he/alternate.xml"].xpath(
                "//j:transclude/@target", namespaces=NS
            ),
            [chapter + "@edition-he"],
        )
        self.assertEqual(
            result["edition-he/reading.xml"].xpath("//tei:note/@target", namespaces=NS),
            ["#primary_printing_opening"],
        )
        duplicate.set("facs", "unowned_page")
        with self.assertRaisesRegex(ValueError, "not a redundant primary scan marker"):
            factor_scripture_printings(documents.items(), spec)

    def test_aligned_clauses_cover_one_complete_verse_in_order(self):
        reference = BIBLE + "isaiah/6/2"
        names = [
            "serafim",
            "shesh_kenafayim",
            "bishtayim",
            "uvishtayim_yekhasseh",
            "uvishtayim_yeofef",
        ]
        verse = etree.fromstring(
            f'<tei:TEI xmlns:tei="{T[1:-1]}"><tei:text><tei:body><tei:div>'
            f'<tei:p><tei:milestone unit="verse" corresp="{reference}"/><tei:pb facs="scan_one"/><tei:seg>Clause one</tei:seg> </tei:p>'
            + "".join(
                f"<tei:p><tei:seg>Clause {word}</tei:seg> </tei:p>"
                for word in ("two", "three", "four")
            )
            + '<tei:p><tei:seg>Clause five</tei:seg><tei:milestone unit="verse"/><tei:pb facs="later_scan"/></tei:p></tei:div></tei:body></tei:text></tei:TEI>'
        )
        parts = [
            {
                "name": name,
                "xpath": f"/tei:TEI/tei:text/tei:body/tei:div/tei:p[{i}]/tei:seg",
                "incipit": "Clause",
            }
            for i, name in enumerate(names, 1)
        ]
        record = {"path": "edition-en/isaiah.xml", "verse": reference, "parts": parts}
        for part in parts[1:]:
            part["resume_facs"] = "scan_one"
        documents = [(record["path"], verse)]
        before = etree.tostring(verse)
        del parts[3]["resume_facs"]
        with self.assertRaisesRegex(ValueError, "requires its verified source page"):
            add_aligned_verse_parts(documents, [record])
        parts[3]["resume_facs"] = "scan_one"
        self.assertEqual(etree.tostring(verse), before)
        parts[1]["xpath"], parts[2]["xpath"] = parts[2]["xpath"], parts[1]["xpath"]
        with self.assertRaisesRegex(ValueError, "original verse in order"):
            add_aligned_verse_parts(documents, [record])
        self.assertEqual(etree.tostring(verse), before)
        parts[1]["xpath"], parts[2]["xpath"] = parts[2]["xpath"], parts[1]["xpath"]
        self.assertEqual(add_aligned_verse_parts(documents, [record]), 5)
        self.assertEqual(
            verse.xpath("//tei:milestone[@unit='verse-part']/@corresp", namespaces=NS),
            [reference + "/" + name for name in names],
        )
        self.assertEqual(
            verse.xpath("//tei:p[5]/tei:pb/@facs", namespaces=NS),
            ["scan_one", "later_scan"],
        )
        self.assertEqual(
            verse.xpath(
                "//tei:seg[text()='Clause five']/following-sibling::*[1]/@unit",
                namespaces=NS,
            ),
            ["verse-part"],
        )

    def fixture(self):
        book = BIBLE + "jonah"
        old, rows = SID + "test/reading", SID + "test/rows"
        verses = [book + "/1/1", book + "/1/2"]

        def document(body, identity):
            return etree.fromstring(
                f'<tei:TEI xmlns:tei="http://www.tei-c.org/ns/1.0" '
                f'xmlns:j="http://jewishliturgy.org/ns/jlptei/2" xml:lang="he">'
                f"<tei:teiHeader><tei:fileDesc><tei:publicationStmt>"
                f'<tei:idno type="urn">{identity}@edition-he</tei:idno>'
                f"</tei:publicationStmt></tei:fileDesc></tei:teiHeader>"
                f"<tei:text><tei:body>{body}</tei:body></tei:text></tei:TEI>"
            )

        source_parts, row_parts = [], []
        for i, verse in enumerate(verses, 1):
            words = f'<tei:pb facs="scan{i}"/><tei:seg>Word{i} <j:divineName>Name</j:divineName>.</tei:seg>'
            source_parts.append(
                f'<tei:milestone unit="prayer-part" corresp="{old}/part_{i}"/>'
                f'<tei:milestone unit="chapter" corresp="{old}/chapter_{i}"/>'
                f'<tei:milestone unit="verse" corresp="{verse}"/>{words}'
                '<tei:milestone unit="verse"/><tei:milestone unit="chapter"/> '
            )
            row_parts.append(
                f'<tei:div corresp="{rows}/row_{i}"><tei:p>'
                f'<tei:milestone unit="chapter" corresp="{rows}/chapter_{i}" source="{book}/1"/>'
                f'<tei:milestone unit="verse" corresp="{rows}/verse_{i}"/>'
                f'<tei:seg source="{verse}" type="quotation">{words}</tei:seg>'
                '<tei:milestone unit="verse"/><tei:milestone unit="chapter"/>'
                "</tei:p></tei:div>"
            )
        source = document(
            f'<tei:div corresp="{old}"><tei:p>{"".join(source_parts)}</tei:p></tei:div>',
            old,
        )
        row = document(
            f'<tei:div corresp="{rows}">{"".join(row_parts)}</tei:div>', rows
        )
        reference = document(
            f'<tei:div corresp="{book}">'
            + "".join(
                f'<tei:milestone unit="verse" corresp="{verse}"/>' for verse in verses
            )
            + "</tei:div>",
            book,
        )
        documents = {
            "edition-he/reading.xml": source,
            "edition-he/rows.xml": row,
            "reference-he/jonah.xml": reference,
        }
        specification = {
            "work": book,
            "extent": {
                "kind": "book",
                "reference_path": "reference-he/jonah.xml",
                "chapters": [{"target": book + "/1", "verses": verses}],
            },
            "providers": {"he": {"path": "edition-he/jonah.xml"}},
            "callers": {
                "he": {
                    "path": "edition-he/reading.xml",
                    "root": old,
                    "retire_subordinate_aliases": True,
                    "notes": [],
                }
            },
            "documentary_callers": {
                "he": {
                    "path": "edition-he/rows.xml",
                    "root": rows,
                    "verses": [
                        {"identity": rows + f"/row_{i}", "target": verse}
                        for i, verse in enumerate(verses, 1)
                    ],
                    "notes": [],
                }
            },
        }
        return documents, specification

    def test_complete_book_keeps_continuous_paragraph_and_shared_rows(self):
        documents, spec = self.fixture()
        before = {p: etree.tostring(r) for p, r in documents.items()}
        outputs, receipt = factor_scripture_work(documents.items(), spec)
        result = {str(p): r for p, r in outputs}
        provider = result["edition-he/jonah.xml"]
        self.assertEqual(len(provider.xpath("//tei:body//tei:p", namespaces=NS)), 1)
        self.assertEqual(
            provider.xpath("//tei:milestone[@unit='chapter']/@corresp", namespaces=NS),
            [BIBLE + "jonah/1"],
        )
        self.assertEqual(len(provider.xpath("//tei:pb", namespaces=NS)), 2)
        self.assertEqual(
            len(result["edition-he/rows.xml"].xpath("//j:transclude", namespaces=NS)), 2
        )
        self.assertEqual(receipt["witnesses"][0]["verses"], 2)
        self.assertEqual(before, {p: etree.tostring(r) for p, r in documents.items()})

    def test_complete_chapter_in_one_row_reuses_the_chapter_without_splitting_it(self):
        documents, spec = self.fixture()
        spec["extent"]["kind"] = "chapter"
        chapter = spec["work"] = BIBLE + "jonah/1"
        source_root = documents["edition-he/reading.xml"].find(".//" + T + "body")[0]
        row_root = documents["edition-he/rows.xml"].find(".//" + T + "body")[0]
        paragraph = source_root[0]
        division = etree.SubElement(source_root, T + "div", corresp=chapter)
        division.append(paragraph)
        current = list(paragraph)
        for part in (current[:7], current[7:]):
            verse = etree.SubElement(paragraph, T + "seg")
            for marker in part:
                if marker.get("unit") == "prayer-part":
                    paragraph.remove(marker)
                else:
                    verse.append(marker)
        alias = source_root.get("corresp") + "/literal_verse_2"
        starts = paragraph.xpath(
            './/tei:milestone[@unit="verse"][@corresp]', namespaces=NS
        )
        starts[1].set("corresp", alias)
        records = spec["documentary_callers"]["he"].pop("verses")
        spec["providers"]["he"]["source_verses"] = [
            {"source": starts[i].get("corresp"), "target": r["target"]}
            for i, r in enumerate(records)
        ]
        groups = list(row_root)
        holder = etree.SubElement(row_root, T + "p")
        wrapper = etree.SubElement(holder, T + "seg", source=chapter, type="quotation")
        for group, record in zip(groups, records, strict=True):
            verse = etree.SubElement(
                wrapper, T + "seg", source=record["target"], type="quotation"
            )
            for child in list(group[0]):
                if child.tag == T + "seg":
                    verse.extend(list(child))
                else:
                    verse.append(child)
            verse.tail = " "
            row_root.remove(group)
        spec["documentary_callers"]["he"]["whole_chapter"] = (
            holder.getroottree().getpath(holder)
        )
        outputs, _ = factor_scripture_work(documents.items(), spec)
        result = {str(path): xml for path, xml in outputs}
        call = result["edition-he/rows.xml"].xpath("//j:transclude", namespaces=NS)
        self.assertEqual(
            [(c.get("target"), c.get("layout")) for c in call],
            [(chapter + "@edition-he", "caller")],
        )
        self.assertEqual(
            result["edition-he/jonah.xml"].xpath(
                "//tei:milestone[@unit='verse']/@corresp", namespaces=NS
            ),
            [r["target"] for r in records],
        )
        page = etree.Element(T + "pb", facs="unbound-new-page")
        for index in (0, len(wrapper[0])):
            with self.subTest(index=index):
                wrapper[0].insert(index, page)
                with self.assertRaisesRegex(ValueError, "content outside its bounds"):
                    factor_scripture_work(documents.items(), spec)
                wrapper[0].remove(page)
        paragraph.insert(1, page)
        with self.assertRaisesRegex(ValueError, "page transitions differ"):
            factor_scripture_work(documents.items(), spec)
        paragraph.remove(page)
        wrapper[1].set("source", records[0]["target"])
        with self.assertRaisesRegex(ValueError, "missing or reordered verse"):
            factor_scripture_work(documents.items(), spec)

    def test_mismatched_words_points_pages_or_names_fail_without_mutation(self):
        for kind in ("word", "page", "name"):
            with self.subTest(kind=kind):
                documents, spec = self.fixture()
                row = documents["edition-he/rows.xml"]
                if kind == "word":
                    row.find(".//" + T + "seg").text = "Other"
                elif kind == "page":
                    row.find(".//" + T + "pb").set("facs", "wrong")
                else:
                    row.xpath("//j:divineName", namespaces=NS)[0].tag = T + "seg"
                before = {p: etree.tostring(r) for p, r in documents.items()}
                with self.assertRaises(ValueError):
                    factor_scripture_work(documents.items(), spec)
                self.assertEqual(
                    before, {p: etree.tostring(r) for p, r in documents.items()}
                )

    def test_incoming_retired_reference_and_incomplete_extent_fail(self):
        for kind in ("incoming", "extent", "collision"):
            with self.subTest(kind=kind):
                documents, spec = self.fixture()
                if kind == "incoming":
                    documents["reference-he/jonah.xml"].set(
                        "source", SID + "test/reading/part_1@edition-he"
                    )
                elif kind == "extent":
                    spec["extent"]["chapters"][0]["verses"].pop()
                else:
                    documents["edition-he/jonah.xml"] = deepcopy(
                        documents["edition-he/reading.xml"]
                    )
                with self.assertRaises(ValueError):
                    factor_scripture_work(documents.items(), spec)

    def test_new_filename_does_not_allow_a_competing_same_edition_provider(self):
        documents, spec = self.fixture()
        competitor = deepcopy(documents["reference-he/jonah.xml"])
        documents["edition-he/competing.xml"] = competitor
        with self.assertRaisesRegex(ValueError, "already has an edition provider"):
            factor_scripture_work(documents.items(), spec)

    def test_release_leaves_the_printed_quotation_and_rejects_existing_calls(self):
        verse = BIBLE + "psalms/121/2"
        path = Path("edition-he/kaddish.xml")
        donor = etree.fromstring(
            f'<tei:TEI xmlns:tei="{T[1:-1]}"><tei:text><tei:body><tei:p>'
            f'<tei:milestone unit="verse" corresp="{verse}"/>'
            '<tei:pb facs="source_scan"/>'
            f'<tei:seg type="quotation" source="{verse}">Printed words.</tei:seg>'
            '<tei:milestone unit="verse"/></tei:p></tei:body></tei:text></tei:TEI>'
        )
        binding = {
            "path": str(path),
            "verse": verse,
            "xpath": "/tei:TEI/tei:text/tei:body/tei:p/tei:milestone[1]",
        }
        source = Path("edition-he/moon.xml")
        originals = {path: donor}
        changed = {}
        _release_embedded_verse(originals, changed, binding, source, [verse])
        expected = deepcopy(donor)
        del expected.find(".//" + T + "milestone").attrib["corresp"]
        self.assertEqual(etree.tostring(changed[path]), etree.tostring(expected))
        changed.clear()
        for target in (
            verse + "@edition-he",
            verse + "/a",
            BIBLE + "psalms/121/1-2@edition-he",
        ):
            with self.subTest(target=target):
                originals[Path("other-he/prayer.xml")] = etree.Element(
                    T + "ref", target=target
                )
                with self.assertRaisesRegex(ValueError, "existing verse caller"):
                    _release_embedded_verse(
                        originals, changed, binding, source, [verse]
                    )
                self.assertFalse(changed)

    def test_local_citation_and_intrinsic_note_have_distinct_owners(self):
        documents, spec = self.fixture()
        source, row = (
            documents["edition-he/" + name + ".xml"] for name in ("reading", "rows")
        )
        xml_id = "{http://www.w3.org/XML/1998/namespace}id"
        for root, prefix, kind in (
            (source, "", "callers"),
            (row, "row_", "documentary_callers"),
        ):
            first_block = root.find(".//" + T + "p")
            citation = etree.Element(T + "anchor", {xml_id: prefix + "citation"})
            first_block.insert(0, citation)
            inner = root.xpath("//j:divineName", namespaces=NS)[0]
            anchor = etree.Element(T + "anchor", {xml_id: prefix + "intrinsic"})
            inner.addnext(anchor)
            # Preserve the note position inside the exact verse/quotation payload.
            notes = etree.SubElement(root, T + "standOff", type="notes")
            for name, note_type, wording in (
                ("citation", "citation", "Book title"),
                ("intrinsic", "commentary", "Printed spelling"),
            ):
                note = etree.SubElement(
                    notes, T + "note", type=note_type, target="#" + prefix + name
                )
                note.text = wording
                binding = {
                    "xpath": f"/tei:TEI/tei:standOff/tei:note[@target='{note.get('target')}']",
                    "target": note.get("target"),
                    "owner": "caller"
                    if name == "citation"
                    else ("provider" if kind == "callers" else "duplicate"),
                }
                if binding["owner"] == "duplicate":
                    binding["provider_target"] = "#intrinsic"
                spec[kind]["he"]["notes"].append(binding)
        instruction = etree.SubElement(
            row.find(".//" + T + "body").find(T + "div"), T + "note", type="instruction"
        )
        instruction.text = "Stop here"
        outputs, _ = factor_scripture_work(documents.items(), spec)
        result = {str(p): r for p, r in outputs}
        provider = result["edition-he/jonah.xml"]
        self.assertEqual(
            provider.xpath("//tei:standOff/tei:note/text()", namespaces=NS),
            ["Printed spelling"],
        )
        self.assertEqual(
            result["edition-he/reading.xml"].xpath(
                "//j:transclude/@xml:id", namespaces=NS
            ),
            ["citation"],
        )
        self.assertEqual(
            result["edition-he/rows.xml"].xpath(
                "//tei:note[@type='instruction']/text()", namespaces=NS
            ),
            ["Stop here"],
        )
        self.assertEqual(
            result["edition-he/rows.xml"].xpath(
                "//tei:standOff/tei:note/text()", namespaces=NS
            ),
            ["Book title"],
        )

    def test_unknown_notes_and_words_outside_verses_fail(self):
        for kind in ("note", "word"):
            with self.subTest(kind=kind):
                documents, spec = self.fixture()
                source = documents["edition-he/reading.xml"]
                if kind == "note":
                    notes = etree.SubElement(source, T + "standOff", type="notes")
                    etree.SubElement(
                        notes, T + "note", target="#unbound"
                    ).text = "Unaccounted"
                else:
                    source.find(".//" + T + "p").text = "Unaccounted words"
                with self.assertRaises(ValueError):
                    factor_scripture_work(documents.items(), spec)

    def test_wordless_foreign_content_and_empty_verses_are_not_complete_scripture(self):
        for kind in ("call", "scope", "empty"):
            with self.subTest(kind=kind):
                documents, spec = self.fixture()
                source = documents["edition-he/reading.xml"]
                body = source.find(".//" + T + "body").find(T + "div")
                if kind == "call":
                    etree.SubElement(
                        body,
                        "{http://jewishliturgy.org/ns/jlptei/2}transclude",
                        target="urn:x-opensiddur:text:prayer:unrelated",
                    )
                elif kind == "scope":
                    etree.SubElement(
                        body,
                        T + "milestone",
                        unit="prayer-part",
                        corresp="urn:x-opensiddur:text:prayer:unrelated",
                    )
                else:
                    for segment in source.xpath("//tei:seg", namespaces=NS):
                        segment.clear()
                with self.assertRaises(ValueError):
                    factor_scripture_work(documents.items(), spec)

    def test_row_words_outside_mapped_verses_and_foreign_publication_fail(self):
        for kind in ("words", "publication"):
            with self.subTest(kind=kind):
                documents, spec = self.fixture()
                row = documents["edition-he/rows.xml"]
                if kind == "words":
                    etree.SubElement(
                        row.find(".//" + T + "body"), T + "p"
                    ).text = "Unowned prayer words"
                else:
                    row.find(".//" + T + "idno").text = SID + "foreign@foreign-edition"
                with self.assertRaises(ValueError):
                    factor_scripture_work(documents.items(), spec)

    def test_words_in_the_final_payload_tail_are_part_of_the_verse(self):
        documents, spec = self.fixture()
        source = documents["edition-he/reading.xml"]
        source.find(".//" + T + "seg").tail = " More verse words"
        with self.assertRaisesRegex(ValueError, "differs in words"):
            factor_scripture_work(documents.items(), spec)


if __name__ == "__main__":
    unittest.main()
