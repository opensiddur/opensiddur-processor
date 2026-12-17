"""Absent translations stay absent without losing genuine service context."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from lxml import etree

from opensiddur.importer.marmorstein_yom_kippur_day import (
    PROJECTS,
    build,
    continuation,
    neilah_close,
    roundtrip,
)
from opensiddur.tests.importer.test_marmorstein_yom_kippur_day_neilah_close import (
    NS,
    fixture,
)

T = "{http://www.tei-c.org/ns/1.0}"
J = "{http://jewishliturgy.org/ns/jlptei/2}"


class TestAbsentServices(unittest.TestCase):
    def test_prune_only_empty_structure_preserves_events_and_tail_words(self):
        root = etree.fromstring(
            f'<TEI xmlns="{T[1:-1]}" xmlns:j="{J[1:-1]}"><text><body><div corresp="root"><div corresp="empty"><div/></div>tail words<div><pb n="3"/></div><div><note>Rubric</note></div><div><head>Heading</head></div><div facs="page"/><div><j:conditional xml:id="c"/><j:endConditional target="#c"/></div></div></body></text></TEI>'
        )
        words = "".join(root.itertext())
        continuation.prune_empty_service_divisions(root)
        self.assertEqual(words, "".join(root.itertext()))
        self.assertFalse(root.xpath('//*[@corresp="empty"]'))
        self.assertEqual(5, len(root.find(".//" + T + "body/" + T + "div")))
        self.assertTrue(continuation.service_has_content(root))
        scopes = etree.fromstring(
            f'<TEI xmlns="{T[1:-1]}" xmlns:j="{J[1:-1]}"><text><body><div><j:declare><fs><f><string>setting</string></f></fs></j:declare><j:endDeclare target="#x"/></div></body></text></TEI>'
        )
        self.assertFalse(continuation.service_has_content(scopes))
        continuation.prune_empty_service_divisions(scopes)
        self.assertEqual(1, len(scopes.findall(".//" + T + "div")))

    def prepare(self, directory):
        source, projects, batch = fixture(directory)
        data = json.loads((batch / "encoding_recipe.json").read_text())
        for unit, item in zip(data["units"], data["order"], strict=True):
            if item["service"] == "memorial":
                continue
            unit["languages"].pop("en")
            item["witnesses"] = ["he"]
            for span in item["ranges"]:
                span["witnesses"] = ["he"]
                for part in span["parts"]:
                    part["witnesses"] = ["he"]
        (batch / "encoding_recipe.json").write_text(json.dumps(data))
        if not (batch / "resolved.json").exists():
            (batch / "resolved.json").write_text(json.dumps(data))
        return source, projects

    def run_stage(self, source, projects):
        with patch.object(neilah_close, "validate", return_value=(True, [])):
            return neilah_close.main(
                ["--source-root", str(source), "--project-directory", str(projects)]
            )

    def test_missing_counterparts_cleanup_and_idempotent_partial_index(self):
        with tempfile.TemporaryDirectory() as temporary:
            source, projects = self.prepare(Path(temporary))
            directory = projects / PROJECTS["en"]
            # Mimic formerly generated empty counterparts and their stale calls.
            index = etree.parse(str(directory / "index.xml"))
            section = index.find(T + "text/" + T + "body/" + T + "div")
            from opensiddur.tests.importer.test_marmorstein_yom_kippur_day_musaf_close_minchah import (
                provider,
            )

            for phase, (urn, stem) in neilah_close.SERVICES.items():
                if phase == "memorial":
                    continue
                empty = provider("en", urn)
                body = empty.find(T + "text/" + T + "body/" + T + "div")
                body.clear()
                body.set("corresp", urn)
                (directory / (stem + ".xml")).write_bytes(etree.tostring(empty))
                if phase != "neilah_close":
                    etree.SubElement(
                        section,
                        J + "transclude",
                        target=urn + "@" + PROJECTS["en"],
                        type="external",
                    )
            (directory / "index.xml").write_bytes(etree.tostring(index))
            self.assertEqual(0, self.run_stage(source, projects))
            reviewed = neilah_close.installed_root_witnesses(source, projects)
            self.assertEqual(
                {
                    urn: (["he", "en"] if phase == "memorial" else ["he"])
                    for phase, (urn, _) in neilah_close.SERVICES.items()
                    if phase != "neilah_close"
                },
                reviewed,
            )
            for phase, (_, stem) in neilah_close.SERVICES.items():
                self.assertEqual(
                    phase == "memorial", (directory / (stem + ".xml")).exists()
                )
            calls = etree.parse(str(directory / "index.xml")).xpath(
                "//j:transclude/@target", namespaces=NS
            )
            for phase, (urn, _) in neilah_close.SERVICES.items():
                self.assertEqual(
                    phase == "memorial", urn + "@" + PROJECTS["en"] in calls
                )
            before = {p: p.read_bytes() for p in projects.rglob("*.xml")}
            self.run_stage(source, projects)
            self.assertEqual(
                before, {p: p.read_bytes() for p in projects.rglob("*.xml")}
            )

    def test_existing_real_translation_is_not_deleted(self):
        with tempfile.TemporaryDirectory() as temporary:
            source, projects = self.prepare(Path(temporary))
            from opensiddur.tests.importer.test_marmorstein_yom_kippur_day_musaf_close_minchah import (
                provider,
            )

            urn, stem = neilah_close.SERVICES["maariv"]
            (projects / PROJECTS["en"] / (stem + ".xml")).write_bytes(
                etree.tostring(provider("en", urn))
            )
            before = {p: p.read_bytes() for p in projects.rglob("*.xml")}
            with self.assertRaisesRegex(ValueError, "existing nonempty"):
                self.run_stage(source, projects)
            self.assertEqual(
                before, {p: p.read_bytes() for p in projects.rglob("*.xml")}
            )

    def test_source_apparatus_and_front_back_block_empty_service_deletion(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            witness_header,
        )
        from opensiddur.importer.scan.authoring import element
        from opensiddur.importer.util.validation import validate

        for location in ("standOff", "front", "back"):
            with (
                self.subTest(location=location),
                tempfile.TemporaryDirectory() as temporary,
            ):
                source, projects = self.prepare(Path(temporary))
                urn, stem = neilah_close.SERVICES["maariv"]
                root, body = witness_header("en", PROJECTS["en"], "Memorial", urn)
                division = element(body, "div", corresp=urn)
                anchor = element(element(division, "p"), "anchor")
                anchor.set("{http://www.w3.org/XML/1998/namespace}id", "here")
                if location == "standOff":
                    apparatus = etree.Element(T + "standOff", type="notes")
                    root.find(T + "text").addprevious(apparatus)
                    element(
                        apparatus,
                        "note",
                        "Actual source apparatus",
                        type="commentary",
                        target="#here",
                    )
                else:
                    outside = etree.Element(T + location)
                    element(outside, "p", "Actual source words")
                    text = root.find(T + "text")
                    text.insert(0, outside) if location == "front" else text.append(
                        outside
                    )
                ok, errors = validate(etree.tostring(root, encoding="unicode"))
                self.assertTrue(ok, errors)
                self.assertTrue(continuation.service_has_content(root))
                self.assertFalse(continuation.service_is_empty_skeleton(root))
                (projects / PROJECTS["en"] / (stem + ".xml")).write_bytes(
                    etree.tostring(root)
                )
                before = {p: p.read_bytes() for p in projects.rglob("*.xml")}
                with self.assertRaisesRegex(ValueError, "existing nonempty"):
                    self.run_stage(source, projects)
                self.assertEqual(
                    before, {p: p.read_bytes() for p in projects.rglob("*.xml")}
                )

    def test_nonpadding_addressable_division_is_not_a_deletable_skeleton(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            witness_header,
        )
        from opensiddur.importer.scan.authoring import element
        from opensiddur.importer.util.validation import validate

        root, body = witness_header(
            "en", PROJECTS["en"], "Source", "urn:x-opensiddur:text:siddur:test/service"
        )
        outer = element(
            body, "div", corresp="urn:x-opensiddur:text:siddur:test/service"
        )
        element(outer, "div", corresp="urn:x-opensiddur:text:prayer:source_scope")
        ok, errors = validate(etree.tostring(root, encoding="unicode"))
        self.assertTrue(ok, errors)
        self.assertFalse(continuation.service_is_empty_skeleton(root))

    def test_second_direct_provider_division_is_never_a_deletable_skeleton(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            witness_header,
        )
        from opensiddur.importer.scan.authoring import element
        from opensiddur.importer.util.validation import validate

        root, body = witness_header(
            "en", PROJECTS["en"], "Source", "urn:x-opensiddur:text:siddur:test/service"
        )
        element(body, "div", corresp="urn:x-opensiddur:text:siddur:test/service")
        element(body, "div", corresp="urn:x-opensiddur:text:prayer:another_provider")
        ok, errors = validate(etree.tostring(root, encoding="unicode"))
        self.assertTrue(ok, errors)
        self.assertFalse(continuation.service_is_empty_skeleton(root))

    def test_ungrouped_publisher_fails_before_writing_absent_counterpart(self):
        from opensiddur.tests.importer.test_marmorstein_yom_kippur_day_musaf_close_minchah import (
            synthetic_batch,
        )

        with tempfile.TemporaryDirectory() as temporary:
            source, projects = synthetic_batch(Path(temporary))
            batch = next(source.rglob("encoding_recipe.json")).parent
            data = json.loads((batch / "encoding_recipe.json").read_text())
            data["title"] = {"he": "מקור", "en": "Source"}
            for unit, item in zip(data["units"], data["order"], strict=True):
                unit["languages"].pop("en")
                item.pop("service")
                item["witnesses"] = ["he"]
                for span in item["ranges"]:
                    span["witnesses"] = ["he"]
                    for part in span["parts"]:
                        part["witnesses"] = ["he"]
            before = {p: p.read_bytes() for p in projects.rglob("*.xml")}
            with (
                patch.object(continuation, "current_recipe", return_value=data),
                self.assertRaisesRegex(ValueError, "counterpart-aware"),
            ):
                continuation.main(
                    [
                        "--source-root",
                        str(source),
                        "--project-directory",
                        str(projects),
                    ],
                    batch_name=str(batch.relative_to(source / neilah_close.BOOK)),
                )
            self.assertEqual(
                before, {p: p.read_bytes() for p in projects.rglob("*.xml")}
            )

    def test_obsolete_writer_cannot_remove_index_or_unrelated_project(self):
        for path in (
            Path(PROJECTS["en"]) / "index.xml",
            Path("unrelated") / "empty.xml",
        ):
            with (
                self.subTest(path=path),
                self.assertRaisesRegex(ValueError, "owned non-index"),
            ):
                roundtrip.write_documents([], obsolete_paths=[path])


class TestAtomicObsolete(unittest.TestCase):
    def test_deletion_only_after_success_and_unchanged_originals(self):
        for outcome in ("success", "failure", "concurrent", "index"):
            with (
                self.subTest(outcome=outcome),
                tempfile.TemporaryDirectory() as temporary,
            ):
                base = Path(temporary)
                source, projects = base / "source", base / "project"
                source.mkdir()
                directory = projects / PROJECTS["en"]
                directory.mkdir(parents=True)
                obsolete, kept, index = (
                    directory / "empty.xml",
                    directory / "real.xml",
                    directory / "index.xml",
                )
                for path, words in (
                    (obsolete, b"empty"),
                    (kept, b"real English"),
                    (index, b"index"),
                ):
                    path.write_bytes(words)

                def staged(args, outcome=outcome, obsolete=obsolete):
                    dest = args.project_directory / PROJECTS["en"]
                    (
                        dest / ("index.xml" if outcome == "index" else "empty.xml")
                    ).unlink()
                    (dest / "new.xml").write_bytes(b"new")
                    if outcome == "failure":
                        raise ValueError("late validation failure")
                    if outcome == "concurrent":
                        obsolete.write_bytes(b"concurrent edit")

                with patch.object(build, "_build", side_effect=staged):
                    args = [
                        "--source-root",
                        str(source),
                        "--project-directory",
                        str(projects),
                    ]
                    if outcome == "success":
                        self.assertEqual(0, build.main(args))
                    else:
                        with self.assertRaises(ValueError):
                            build.main(args)
                self.assertEqual(b"real English", kept.read_bytes())
                self.assertEqual(b"index", index.read_bytes())
                self.assertEqual(outcome == "success", (directory / "new.xml").exists())
                if outcome == "success":
                    self.assertFalse(obsolete.exists())
                else:
                    self.assertEqual(
                        b"concurrent edit" if outcome == "concurrent" else b"empty",
                        obsolete.read_bytes(),
                    )
