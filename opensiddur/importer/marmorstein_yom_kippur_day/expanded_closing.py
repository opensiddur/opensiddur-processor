"""Plan a bounded expanded closing module through the shared mahzor renderer."""

import re
from copy import deepcopy

import yaml
from lxml import etree

from opensiddur.common.urn_registry import COMPONENT_RE, load_registry
from opensiddur.exporter.feature_registry import check_fs_element
from opensiddur.importer.marmorstein_rosh_hashanah_1.build import expanded_order
from opensiddur.importer.scan.authoring import (
    XML,
    element,
    source_pointer,
    tei_document,
)

from . import EXPANDED, PROJECTS

T = "{http://www.tei-c.org/ns/1.0}"
ROOT = "urn:x-opensiddur:text:siddur:machzor_expanded/yom_kippur/conclusion/"
POST_FAST = [
    {"type": "opensiddur:holiday-aggregate", "features": {"aseret-ymei-tshuva": False}},
    {
        "type": "opensiddur:service-time",
        "features": {
            "shaharit": False,
            "minha": False,
            "maariv": True,
            "musaf": False,
            "neila": False,
            "slihot": False,
        },
    },
]


def _headings(value):
    if (
        not isinstance(value, dict)
        or not value
        or set(value) - {"he", "en"}
        or any(not isinstance(text, str) or not text.strip() for text in value.values())
    ):
        raise ValueError("Expanded headings require explicit language labels")


def _settings(structures):
    if not isinstance(structures, list) or not structures:
        raise ValueError("Expanded settings require a nonempty structure list")
    for structure in structures:
        if not isinstance(structure, dict):
            raise ValueError("Expanded settings require reviewed feature structures")
        if set(structure) == {"operator", "conditions"}:
            if structure["operator"] not in ("all", "any", "none", "one"):
                raise ValueError("Unsupported expanded condition operator")
            _settings(structure["conditions"])
        elif set(structure) == {"type", "features"}:
            if (
                not isinstance(structure["type"], str)
                or not structure["type"].startswith("opensiddur:")
                or not isinstance(structure["features"], dict)
                or not structure["features"]
                or any(
                    not isinstance(name, str)
                    or not name
                    or not isinstance(value, (bool, int, float, str))
                    for name, value in structure["features"].items()
                )
            ):
                raise ValueError("Expanded settings require registered named features")
        else:
            raise ValueError("Expanded settings require their exact reviewed fields")


def _order(order, registry, sections):
    if not isinstance(order, list) or not order:
        raise ValueError("Expanded closing requires a nonempty order")
    for item in order:
        if not isinstance(item, dict):
            raise ValueError("Expanded order must contain reviewed objects")
        if set(item) == {"reference"}:
            reference = item["reference"]
            if not isinstance(reference, dict) or set(reference) != {"target"}:
                raise ValueError("Expanded references accept one canonical target")
            target = reference["target"]
            if (
                not isinstance(target, str)
                or not target.startswith("urn:x-opensiddur:text:")
                or "@" in target
                or any(c.isspace() for c in target)
            ):
                raise ValueError("Expanded references must be edition-independent")
            record = registry.records.get(target)
            if record is None or record.status != "canonical":
                raise ValueError(
                    "Expanded reference must reuse a canonical identity: " + target
                )
        elif "section" in item:
            if (
                set(item)
                - {
                    "section",
                    "order",
                    "heads",
                    "rubrics",
                    "conditions",
                    "declarations",
                    "condition_rubrics",
                }
                or "order" not in item
            ):
                raise ValueError("Unsupported expanded section directive")
            section = item["section"]
            if (
                not isinstance(section, str)
                or COMPONENT_RE.fullmatch(section) is None
                or section in sections
            ):
                raise ValueError("Expanded section identities must be valid and unique")
            sections.add(section)
            for key in ("heads", "rubrics", "condition_rubrics"):
                if key in item:
                    _headings(item[key])
            for key in ("conditions", "declarations"):
                if key in item:
                    _settings(item[key])
            if "condition_rubrics" in item and not item.get("conditions"):
                raise ValueError("An expanded condition rubric requires its condition")
            _order(item["order"], registry, sections)
        else:
            raise ValueError(
                "Expanded closing supports canonical references and sections only"
            )


def plan(recipe, project_directory):
    """Return XML and settings artifacts; preserve every documentary source file."""
    if "expanded_closing" not in recipe:
        return [], []
    spec = recipe["expanded_closing"]
    if not isinstance(spec, dict) or set(spec) != {
        "stem",
        "urn",
        "title",
        "order",
        "dependencies",
    }:
        raise ValueError("Expanded closing requires its exact reviewed specification")
    stem, urn = spec["stem"], spec["urn"]
    if (
        not isinstance(stem, str)
        or stem == "index"
        or COMPONENT_RE.fullmatch(stem) is None
    ):
        raise ValueError("Invalid expanded closing filename")
    if (
        not isinstance(urn, str)
        or not urn.startswith(ROOT)
        or any(
            COMPONENT_RE.fullmatch(component) is None
            for component in urn[len(ROOT) :].split("/")
        )
    ):
        raise ValueError(
            "Expanded closing must have its own bounded structural identity"
        )
    _headings(spec["title"])
    if set(spec["title"]) != {"he", "en"}:
        raise ValueError("Expanded closing requires bilingual editorial titles")
    registry, _ = load_registry()
    _order(spec["order"], registry, {stem + "_post_fast"})
    dependencies = spec["dependencies"]
    if not isinstance(dependencies, list):
        raise ValueError("Expanded dependencies must be reviewed project records")
    projects = [PROJECTS["he"]]
    for dependency in dependencies:
        if not isinstance(dependency, dict) or set(dependency) != {
            "project",
            "source",
            "reason",
        }:
            raise ValueError("Expanded dependency requires project, source and reason")
        project = dependency["project"]
        if (
            not isinstance(project, str)
            or not re.fullmatch(r"[a-z0-9_]+-[a-z0-9_]+-[a-z0-9_]+-he", project)
            or project in projects
        ):
            raise ValueError("Expanded dependencies must name distinct Hebrew projects")
        source = dependency["source"]
        if not isinstance(source, str) or not re.fullmatch(
            re.escape("/" + project + "/index#") + r"[a-zA-Z_][a-zA-Z0-9_]*", source
        ):
            raise ValueError(
                "Expanded dependency must cite its own source bibliography"
            )
        if (
            not isinstance(dependency["reason"], str)
            or not dependency["reason"].strip()
        ):
            raise ValueError("Expanded dependency requires an explicit reason")
        projects.append(project)
    root, source = tei_document(
        "he",
        EXPANDED,
        urn,
        spec["title"]["he"],
        "Expanded closing module after Yom Kippur. This file does not claim a complete expanded Yom Kippur service.",
        transcription="Editorial recitation sequence derived from reviewed scan evidence",
    )
    source_pointer(source, f"/{PROJECTS['he']}/index#daytime_source_bibl")
    for dependency in dependencies:
        source_pointer(source, dependency["source"])
        element(source[-1], "note", dependency["reason"])
    body = element(element(root, "text"), "body")
    division = element(body, "div", corresp=urn)
    for language, title in spec["title"].items():
        element(division, "head", title).set(XML + "lang", language)
    expanded_order(
        division,
        [
            {
                "section": stem + "_post_fast",
                "declarations": deepcopy(POST_FAST),
                "order": deepcopy(spec["order"]),
            }
        ],
        {},
        {},
    )
    for fs in root.iter(T + "fs"):
        in_condition = any(
            node.tag.endswith("}conditional") for node in fs.iterancestors()
        )
        problems = check_fs_element(fs, in_condition=in_condition)
        if problems:
            raise ValueError("Invalid expanded settings: " + "; ".join(problems))
    path = project_directory / EXPANDED / (stem + ".xml")
    publication = (
        T + "teiHeader/" + T + "fileDesc/" + T + "publicationStmt/" + T + "idno"
    )
    for other in path.parent.glob("*.xml"):
        if other == path:
            continue
        try:
            candidate = etree.parse(str(other)).getroot()
        except etree.XMLSyntaxError as error:
            raise ValueError(
                "Cannot check existing expanded provider: " + str(other)
            ) from error
        claims_body = candidate.xpath(
            ".//tei:body//*[@corresp=$urn] | .//tei:body[@corresp=$urn]",
            namespaces={"tei": T[1:-1]},
            urn=urn,
        )
        if (
            candidate.findtext(publication) or ""
        ).strip() == urn + "@" + EXPANDED or claims_body:
            raise ValueError(
                "Expanded closing identity already exists at another file: "
                + str(other)
            )
    if path.exists():
        existing = etree.parse(str(path)).getroot()
        if existing.findtext(
            T + "teiHeader/" + T + "fileDesc/" + T + "publicationStmt/" + T + "idno"
        ) != urn + "@" + EXPANDED or not existing.xpath(
            "./tei:text/tei:body/tei:div[@corresp=$urn]",
            namespaces={"tei": T[1:-1]},
            urn=urn,
        ):
            raise ValueError("Expanded closing would overwrite an unrelated provider")
    declarations = {fs["type"]: fs["features"] for fs in POST_FAST}
    settings = {
        "requires_processor": ">=0.9.0.dev0",
        "book": {
            "project": EXPANDED,
            "file_name": stem + ".xml",
            "title": spec["title"]["en"],
        },
        "description": "Hebrew expanded closing module only; documentary Hebrew and English witnesses remain separate.",
        "annotations": projects,
        "priority": {
            "transclusion": projects + [EXPANDED],
            "instructions": [EXPANDED] + projects,
        },
        "declarations": declarations,
        "readings": {"abbreviations": "expanded"},
        "electronic": {"day": "none"},
        "typography": {
            "markers": {"scan_links": {"placement": "margin"}},
            "line_numbers": {"enabled": False},
        },
    }
    profile = project_directory.parent / "settings" / EXPANDED / (stem + ".yaml")
    if profile.exists():
        try:
            existing_settings = yaml.safe_load(profile.read_text(encoding="utf-8"))
        except yaml.YAMLError as error:
            raise ValueError(
                "Cannot identify existing expanded settings profile"
            ) from error
        book = (
            existing_settings.get("book")
            if isinstance(existing_settings, dict)
            else None
        )
        if (
            not isinstance(book, dict)
            or book.get("project") != EXPANDED
            or book.get("file_name") != stem + ".xml"
        ):
            raise ValueError(
                "Expanded closing would overwrite an unrelated settings profile"
            )
    return [(path, root)], [
        (profile, yaml.safe_dump(settings, allow_unicode=True, sort_keys=False))
    ]
