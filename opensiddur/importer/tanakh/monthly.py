"""Prepare and publish monthly Miqra/JPS updates; remote writes occur only in publish."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from opensiddur.importer.opensiddur_org.monthly import (
    changed_files,
    command,
    existing_branches,
    git,
    logged,
    save,
)

ROOT = Path(__file__).resolve().parents[3]
SOURCES = {
    "miqra_al_pi_hamasorah": "tanakh-miqra_al_pi_hamasorah-he",
    "jps1917": "tanakh-jps-1917-en",
}
DERIVED = ("chumash-opensiddur-he", "siddur_expanded-opensiddur-he")


def preflight(root: Path, state_path: Path, month: str) -> dict:
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month):
        raise ValueError("Invalid update month")
    repos = [
        dict(
            key=key,
            repository=f"opensiddur/{name}",
            base=base,
            directory=str(root / name),
        )
        for key, name, base in (
            ("sources", "sourcetexts", "master"),
            ("projects", "opensiddur-projects", "main"),
        )
    ]
    state = dict(
        schema_version=1,
        phase="preflight",
        month=month,
        branch=f"feat/tanakh-update-{month}",
        repositories=repos,
        checks={},
        review_reasons=[],
        downloads={},
    )
    save(state_path, state)
    if git(root, "status", "--porcelain", "--ignore-submodules=all").stdout:
        raise RuntimeError("Processor checkout is not clean")
    state["processor_sha"] = git(root, "rev-parse", "HEAD").stdout.strip()
    for repo in repos:
        directory = Path(repo["directory"])
        if git(directory, "status", "--porcelain").stdout:
            raise RuntimeError(f"Checkout is not clean: {directory}")
        repo["base_sha"] = git(directory, "rev-parse", "HEAD").stdout.strip()
    state["existing"] = existing_branches(repos, state["branch"])
    state["phase"] = "existing-branches" if state["existing"] else "eligible"
    save(state_path, state)
    return state


def payload(directory: Path) -> dict[str, str]:
    """Only actual source material; manifests carry fetch bookkeeping."""
    return {
        p.relative_to(directory).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(directory.rglob("*"))
        if p.is_file() and p.name != "manifest.json"
    }


def reconcile(source: Path, destination: Path) -> None:
    """Replace one explicitly owned tree, removing stale generated files."""
    if destination.exists():
        shutil.rmtree(destination)
    shutil.copytree(source, destination)


def download_source(key: str, source_root: Path, output: Path) -> dict:
    """A failed fetch cannot leak partially downloaded pages into the source PR."""
    from opensiddur.importer.jps1917.wikisource import download_book
    from opensiddur.importer.miqra_al_pi_hamasorah.download import (
        REPOSITORY,
        Client,
        download,
    )
    from opensiddur.importer.util.wikisource import resolve_contact_email

    before = payload(source_root / key)
    manifest_path = source_root / key / "manifest.json"
    previous = (
        json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest_path.exists()
        else {}
    )
    with tempfile.TemporaryDirectory(prefix="tanakh-download-", dir=output) as temp:
        staging = Path(temp)
        shutil.copytree(source_root / key, staging / key)
        if key == "miqra_al_pi_hamasorah":
            client = Client()
            branch = client.get_json(f"https://api.github.com/repos/{REPOSITORY}")[
                "default_branch"
            ]
            result = download(staging, commit=branch, client=client)
            provenance = result.commit
        else:
            manifest = download_book(resolve_contact_email(None), staging)
            provenance = manifest.get("downloaded_at", "")
        after = payload(staging / key)
        changed = before != after
        if changed:
            reconcile(staging / key, source_root / key)
        return dict(
            changed=changed,
            provenance=provenance,
            previous_provenance=previous.get(
                "commit", previous.get("downloaded_at", "unrecorded")
            ),
            files=sorted(
                p for p in before.keys() | after.keys() if before.get(p) != after.get(p)
            ),
        )


def meaningful_xml(path: Path) -> bytes:
    from lxml import etree

    tree = etree.parse(str(path))
    # Ignore this one provenance date, never publication dates or dates in the text.
    if path.parent.name == SOURCES["jps1917"]:
        ns = {"t": "http://www.tei-c.org/ns/1.0"}
        for date in tree.xpath(
            '//t:sourceDesc/t:bibl[t:distributor/t:ref[@target="https://en.wikisource.org"]]/t:date',
            namespaces=ns,
        ):
            date.text = ""
    return etree.tostring(tree, method="c14n")


def reconcile_projects(staging: Path, projects: Path, names: list[str]) -> None:
    # Keep a complete rollback snapshot until all owned project trees reconcile.
    with tempfile.TemporaryDirectory(prefix="tanakh-rollback-") as temp:
        backup = Path(temp)
        existed = {name for name in names if (projects / name).exists()}
        for name in existed:
            shutil.copytree(projects / name, backup / name)
        try:
            for name in names:
                generated = staging / name
                destination = projects / name
                for path in destination.glob("*.xml"):
                    if not (generated / path.name).exists():
                        path.unlink()
                destination.mkdir(parents=True, exist_ok=True)
                for path in generated.glob("*.xml"):
                    old = destination / path.name
                    if not old.exists() or meaningful_xml(old) != meaningful_xml(path):
                        shutil.copy2(path, old)
        except Exception:
            for name in names:
                destination = projects / name
                if destination.exists():
                    shutil.rmtree(destination)
                if name in existed:
                    shutil.copytree(backup / name, destination)
            raise


def rebuild(
    root: Path,
    stage: Path,
    source_root: Path,
    changed: list[str],
    output: Path,
    state: dict,
) -> None:
    """Build against a full staged corpus; no published project is modified here."""
    modules = {
        "miqra_al_pi_hamasorah": "miqra_al_pi_hamasorah.convert",
        "jps1917": "jps1917.convert_wikisource",
    }
    jobs = [
        (
            key,
            "opensiddur.importer." + modules[key],
            ["--project-dir", str(stage / SOURCES[key])],
        )
        for key in changed
    ]
    jobs += [
        ("humash", "opensiddur.importer.humash.build", ["--project-dir", str(stage)]),
        (
            "siddur_expanded",
            "opensiddur.importer.siddur_expanded.build",
            ["--project-directory", str(stage)],
        ),
    ]
    for name, module, args in jobs:
        # Clean the entire owned generated tree first, so stale files are detectable.
        destination = stage / (
            SOURCES[name] if name in SOURCES else DERIVED[0 if name == "humash" else 1]
        )
        shutil.rmtree(destination)
        code = logged(
            [
                sys.executable,
                "-m",
                module,
                *args,
                "--sourcetexts-root",
                str(source_root),
            ],
            output / f"tanakh_{name}.log",
            root,
        )
        state["checks"][name] = code
        if code:
            raise RuntimeError(f"{name} failed (exit {code}); see retained log")


def validate(
    root: Path, stage: Path, output: Path, state: dict, names: list[str]
) -> None:
    from opensiddur.importer.util.validation import validate as validate_xml

    for name in names:
        for path in sorted((stage / name).glob("*.xml")):
            ok, errors = validate_xml(path)
            if not ok:
                (output / "tanakh_schema.log").write_text(
                    f"{path}: {errors}", encoding="utf-8"
                )
                state["checks"]["schema"] = 1
                raise RuntimeError(f"Schema validation failed: {name}/{path.name}")
    state["checks"]["schema"] = 0
    database = output / "tanakh_reference.db"
    database.unlink(missing_ok=True)
    common = ["--project-directory", str(stage)]
    reference = [*common, "--reference-db", str(database)]
    all_names = sorted(p.name for p in stage.iterdir() if p.is_dir())
    checks = [
        ("versification", "opensiddur.exporter.validate_versification", common),
        ("features", "opensiddur.exporter.validate_features", common),
        (
            "names",
            "opensiddur.common.validate_names",
            [
                "--check",
                *common,
                "--settings-directory",
                str(root / "opensiddur-projects/settings"),
            ],
        ),
        ("refdb", "opensiddur.exporter.refdb", reference),
        (
            "references",
            "opensiddur.exporter.validate_urn_references",
            [*all_names, *reference],
        ),
    ]
    for name, module, args in checks:
        state["checks"][name] = logged(
            [sys.executable, "-m", module, *args], output / f"tanakh_{name}.log", root
        )
    if any(state["checks"].values()):
        raise RuntimeError("Validation failed; see retained logs")


def report(state: dict) -> str:
    lines = [f"# Tanakh source update, {state['month']}", "", "## Sources", ""]
    for key, result in state["downloads"].items():
        lines.append(f"- {key}: {result}")
    lines += ["", "## Chapter verse counts", ""]
    for project, chapters in state.get("chapters", {}).items():
        for item in chapters:
            lines.append(
                f"- {project}: {item['chapter']}: {item['before']} → {item['after']}"
            )
    lines += ["", "## Canonical verse reference changes", ""]
    for project, changes in state.get("verse_changes", {}).items():
        lines.append(
            f"- {project}: added {changes['added']}; removed {changes['removed']}"
        )
    lines += ["", "## Needs review", ""] + ["- " + r for r in state["review_reasons"]]
    for finding in state.get("impacts", []):
        lines.append(f"- {finding}")
    lines += ["", "## Checks", ""] + [
        f"- {k}: exit {v}" for k, v in state["checks"].items()
    ]
    lines += [
        "",
        "Merging is manual. Source and project PRs are companions; review both.",
        "",
    ]
    return "\n".join(lines)


def prepare(root: Path, state_path: Path) -> dict:
    from opensiddur.importer.tanakh.impact import (
        boundary_impacts,
        changed_chapters,
        verse_spans,
    )

    state = json.loads(state_path.read_text(encoding="utf-8"))
    if state["phase"] != "eligible":
        raise RuntimeError("Only an eligible preflight can be prepared")
    if git(root, "rev-parse", "HEAD").stdout.strip() != state["processor_sha"]:
        raise RuntimeError("Processor changed after preflight")
    for repo in state["repositories"]:
        directory = Path(repo["directory"])
        if (
            git(directory, "rev-parse", "HEAD").stdout.strip() != repo["base_sha"]
            or git(directory, "status", "--porcelain").stdout
        ):
            raise RuntimeError("Checkout changed after preflight")
        git(directory, "switch", "-c", state["branch"])
    output = state_path.parent
    source_root = root / "sourcetexts/sources"
    projects = root / "opensiddur-projects/project"
    changed = []
    state["phase"] = "preparing"
    save(state_path, state)
    for key in SOURCES:
        try:
            result = download_source(key, source_root, output)
            state["downloads"][key] = result
            if result["changed"]:
                changed.append(key)
        except Exception as error:
            state["downloads"][key] = dict(error=str(error))
            state["checks"][f"download_{key}"] = 1
            state["review_reasons"].append(f"{key} download failed: {error}")
        save(state_path, state)
    if changed:
        names = [SOURCES[k] for k in changed] + list(DERIVED)
        try:
            with tempfile.TemporaryDirectory(
                prefix="tanakh-projects-", dir=output
            ) as temp:
                stage = Path(temp) / "project"
                shutil.copytree(projects, stage)
                rebuild(root, stage, source_root, changed, output, state)
                affected = {}
                state["chapters"], state["verse_changes"] = {}, {}
                for key in changed:
                    name = SOURCES[key]
                    before, after = (
                        verse_spans(projects / name),
                        verse_spans(stage / name),
                    )
                    chapters, affected[name] = changed_chapters(before, after)
                    state["chapters"][name] = chapters
                    state["verse_changes"][name] = dict(
                        added=sorted(after.keys() - before.keys()),
                        removed=sorted(before.keys() - after.keys()),
                    )
                state["impacts"] = boundary_impacts(
                    projects, affected
                ) + boundary_impacts(stage, affected)
                if state["impacts"]:
                    state["review_reasons"].append(
                        "Changed verse spans affect transclusion boundaries or have uncertain mappings."
                    )
                validate(root, stage, output, state, names)
                if not any(state["checks"].values()):
                    reconcile_projects(stage, projects, names)
        except Exception as error:
            state["checks"]["prepare_projects"] = 1
            state["review_reasons"].append(str(error))
    allowed_projects = set(SOURCES.values()) | set(DERIVED)
    for repo in state["repositories"]:
        directory = Path(repo["directory"])
        files = changed_files(directory)
        allowed = (
            (lambda p: any(p.startswith(f"sources/{key}/") for key in changed))
            if repo["key"] == "sources"
            else (
                lambda p: (
                    len(Path(p).parts) >= 3
                    and Path(p).parts[:1] == ("project",)
                    and Path(p).parts[1] in allowed_projects
                )
            )
        )
        if any(not allowed(p) for p in files):
            raise RuntimeError(f"Unexpected changes in {repo['repository']}")
        if repo["key"] == "projects" and any(state["checks"].values()):
            if files:
                raise RuntimeError("Failed rebuild left project changes")
        repo["files"] = sorted(files)
    state["report_path"] = str(output / "tanakh_report.md")
    Path(state["report_path"]).write_text(report(state), encoding="utf-8")
    for repo in state["repositories"]:
        if not repo["files"]:
            continue
        directory = Path(repo["directory"])
        git(
            directory,
            "add",
            "-A",
            "--pathspec-from-file=-",
            "--pathspec-file-nul",
            input="\0".join(repo["files"]) + "\0",
        )
        git(
            directory,
            "-c",
            "user.name=github-actions[bot]",
            "-c",
            "user.email=41898282+github-actions[bot]@users.noreply.github.com",
            "commit",
            "-m",
            f"Update Tanakh sources for {state['month']}",
        )
        repo["commit"] = git(directory, "rev-parse", "HEAD").stdout.strip()
        save(state_path, state)
        bundle = output / f"tanakh_{repo['key']}.bundle"
        git(
            directory,
            "bundle",
            "create",
            str(bundle),
            state["branch"],
            f"^{repo['base_sha']}",
        )
        repo["bundle"] = bundle.name
        save(state_path, state)
    state.update(phase="prepared", draft=bool(state["review_reasons"]))
    save(state_path, state)
    return state


def pr_body(state: dict, run_url: str) -> str:
    body = Path(state["report_path"]).read_text(encoding="utf-8")
    body += f"\n[Run and review artifacts]({run_url})\n\n## Companion PRs\n\n"
    for repo in state["repositories"]:
        body += f"- {repo['repository']}: {repo.get('pr', 'pending' if repo.get('commit') else 'no changes')}\n"
    return body


def publish(state_path: Path, maintainer: str, run_url: str) -> dict:
    state = json.loads(state_path.read_text(encoding="utf-8"))
    if state["phase"] != "prepared":
        raise RuntimeError("Only a prepared update can be published")
    if existing_branches(state["repositories"], state["branch"]):
        raise RuntimeError(
            "Existing monthly branches preserved; recover from artifacts"
        )
    state["phase"] = "publishing"
    save(state_path, state)
    changed = [r for r in state["repositories"] if r.get("commit")]
    for repo in changed:
        git(
            Path(repo["directory"]),
            "push",
            f"--force-with-lease=refs/heads/{state['branch']}:",
            "origin",
            f"{repo['commit']}:refs/heads/{state['branch']}",
        )
        repo["pushed"] = True
        save(state_path, state)
    body = state_path.parent / "tanakh_pr_body.md"
    for repo in changed:
        body.write_text(pr_body(state, run_url), encoding="utf-8")
        result = command(
            [
                "gh",
                "pr",
                "create",
                "--repo",
                repo["repository"],
                "--base",
                repo["base"],
                "--head",
                state["branch"],
                "--draft",
                "--title",
                f"Update Tanakh sources for {state['month']}",
                "--body-file",
                str(body),
            ]
        )
        repo["pr"] = result.stdout.strip()
        save(state_path, state)
    body.write_text(pr_body(state, run_url), encoding="utf-8")
    for repo in changed:
        command(
            [
                "gh",
                "pr",
                "edit",
                repo["pr"],
                "--repo",
                repo["repository"],
                "--body-file",
                str(body),
                "--add-assignee",
                maintainer,
            ]
        )
    if not state["draft"]:
        for repo in changed:
            command(["gh", "pr", "ready", repo["pr"], "--repo", repo["repository"]])
            repo["ready"] = True
            save(state_path, state)
    state["phase"] = "published"
    save(state_path, state)
    return state


def summary(state: dict) -> str:
    return (
        f"## Tanakh import: {state['phase']}\n\n"
        + report(state)
        + "\n"
        + "\n".join(r["pr"] for r in state["repositories"] if r.get("pr"))
        + "\n"
        + state.get("error", "")
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action", choices=("preflight", "prepare", "publish", "summary")
    )
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--month", default=datetime.now(UTC).strftime("%Y-%m"))
    parser.add_argument("--maintainer", default="EfraimFeinstein")
    parser.add_argument("--run-url", default="")
    args = parser.parse_args(argv)
    args.state = args.state.resolve()
    try:
        if args.action == "preflight":
            state = preflight(ROOT, args.state, args.month)
            if os.environ.get("GITHUB_OUTPUT"):
                with Path(os.environ["GITHUB_OUTPUT"]).open(
                    "a", encoding="utf-8"
                ) as stream:
                    stream.write(
                        f"proceed={str(state['phase'] == 'eligible').lower()}\n"
                    )
        elif args.action == "prepare":
            prepare(ROOT, args.state)
        elif args.action == "publish":
            state = publish(args.state, args.maintainer, args.run_url)
            return int(any(state["checks"].values()))
        else:
            text = summary(json.loads(args.state.read_text(encoding="utf-8")))
            print(text)
            if os.environ.get("GITHUB_STEP_SUMMARY"):
                with Path(os.environ["GITHUB_STEP_SUMMARY"]).open(
                    "a", encoding="utf-8"
                ) as stream:
                    stream.write(text)
        return 0
    except Exception as error:
        print(f"{type(error).__name__}: {error}", file=sys.stderr)
        if args.state.exists():
            state = json.loads(args.state.read_text(encoding="utf-8"))
            state.update(error=str(error), failed_phase=state["phase"], phase="failed")
            save(args.state, state)
        return 1


if __name__ == "__main__":
    sys.exit(main())
