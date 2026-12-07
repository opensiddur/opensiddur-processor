"""GitHub Actions orchestration for the monthly import (stdlib-only until prepare).

The state file and logs are retained as artifacts before publication. Existing remote
branches are never refreshed: recovery is deliberate, using those artifacts.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
REPOSITORIES = (
    ("processor", "opensiddur-processor", ".", "main"),
    ("sources", "sourcetexts", "sourcetexts", "master"),
    ("projects", "opensiddur-projects", "opensiddur-projects", "main"),
)
RELEVANT_PATHS = (
    "posts/",
    "categories and tags/categories.json",
    "contributors/contributors_by_id.json",
)
PROCESSOR_PATHS = {
    "specs/opensiddur_org/post_urns.jsonl",
    "opensiddur/importer/opensiddur_org/licence_decisions.yaml",
    "opensiddur/importer/opensiddur_org/post_decisions.yaml",
}


def command(
    args: list[str], *, cwd: Path = ROOT, check: bool = True, input: str | None = None
) -> subprocess.CompletedProcess:
    return subprocess.run(
        args, cwd=cwd, check=check, input=input, capture_output=True, text=True
    )


def gh_error_detail(error: BaseException) -> str:
    """What a failed ``gh`` command said, which is otherwise lost. Only ``gh``: its messages
    never echo the token, unlike a credentialed ``git`` URL. Any token is masked anyway."""
    if not isinstance(error, subprocess.CalledProcessError):
        return ""
    if not error.cmd or error.cmd[0] != "gh":
        return ""
    text = (error.stderr or "").strip() or (error.output or "").strip()
    for name in ("GH_TOKEN", "GITHUB_TOKEN", "IMPORT_TOKEN"):
        token = os.environ.get(name)
        if token:
            text = text.replace(token, "***")
    return f"gh said: {text}" if text else ""


def git(directory: Path, *args: str, check: bool = True, input: str | None = None):
    return command(["git", *args], cwd=directory, check=check, input=input)


def save(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    temporary.replace(path)


def repositories(root: Path) -> list[dict]:
    return [
        {
            "key": key,
            "repository": f"opensiddur/{name}",
            "directory": str((root / path).resolve()),
            "base": base,
        }
        for key, name, path, base in REPOSITORIES
    ]


def existing_branches(repos: list[dict], branch: str) -> list[dict]:
    existing = []
    for repo in repos:
        result = git(
            Path(repo["directory"]),
            "ls-remote",
            "--exit-code",
            "--heads",
            "origin",
            f"refs/heads/{branch}",
            check=False,
        )
        if result.returncode == 2:
            continue
        result.check_returncode()
        pulls = command(
            [
                "gh",
                "pr",
                "list",
                "--repo",
                repo["repository"],
                "--head",
                branch,
                "--state",
                "all",
                "--json",
                "url",
            ]
        )
        existing.append(
            {"repository": repo["repository"], "prs": json.loads(pulls.stdout)}
        )
    return existing


def preflight(root: Path, upstream: Path, state_path: Path, month: str) -> dict:
    # Reject an invalid dispatch month before using it as a branch name.
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month):
        raise ValueError(f"Invalid month: {month}")
    repos = repositories(root)
    state = {
        "schema_version": 1,
        "phase": "preflight",
        "branch": f"feat/opensiddur-org-update-{month}",
        "month": month,
        "upstream_directory": str(upstream),
        "repositories": repos,
    }
    save(state_path, state)
    for repo in repos:
        directory = Path(repo["directory"])
        if git(directory, "status", "--porcelain", "--ignore-submodules=all").stdout:
            raise RuntimeError(f"Checkout is not clean: {directory}")
        repo["base_sha"] = git(directory, "rev-parse", "HEAD").stdout.strip()
    manifest = json.loads(
        (root / "sourcetexts/sources/opensiddur_org/manifest.json").read_text(
            encoding="utf-8"
        )
    )
    baseline = manifest.get("upstream_commit", "")
    if not isinstance(baseline, str) or not re.fullmatch(r"[0-9a-f]{40}", baseline):
        raise ValueError("Manifest has no valid upstream_commit baseline")
    if not (upstream / ".git").exists():
        command(
            [
                "git",
                "clone",
                "--filter=blob:none",
                "--no-checkout",
                "--single-branch",
                "--branch",
                "master",
                "https://github.com/aharonium/opensiddur.org.git",
                str(upstream),
            ]
        )
    else:
        git(upstream, "fetch", "origin", "master")
    commit = git(
        upstream, "rev-parse", "--verify", "origin/master^{commit}"
    ).stdout.strip()
    git(upstream, "cat-file", "-e", f"{baseline}^{{commit}}")
    git(upstream, "merge-base", "--is-ancestor", baseline, commit)
    state.update(
        baseline=baseline,
        upstream_commit=commit,
        export_date=git(upstream, "show", "-s", "--format=%cs", commit).stdout.strip(),
    )
    changed = git(
        upstream, "log", "--format=%H", f"{baseline}..{commit}", "--", *RELEVANT_PATHS
    ).stdout
    state["phase"] = "eligible" if changed else "unchanged"
    if changed:
        state["existing"] = existing_branches(repos, state["branch"])
        if state["existing"]:
            state["phase"] = "existing-branches"
    save(state_path, state)
    return state


def changed_files(directory: Path) -> set[str]:
    tracked = git(directory, "diff", "--name-only", "--no-renames", "-z", "HEAD").stdout
    untracked = git(
        directory, "ls-files", "--others", "--exclude-standard", "-z"
    ).stdout
    return set(filter(None, (tracked + untracked).split("\0")))


def allowed_file(key: str, path: str, project_names: set[str]) -> bool:
    parts = Path(path).parts
    if key == "processor":
        return path in PROCESSOR_PATHS or (
            len(parts) == 3
            and parts[:2] == ("specs", "urn_registry")
            and path.endswith(".jsonl")
        )
    if key == "sources":
        return path.startswith("sources/opensiddur_org/")
    return len(parts) >= 3 and parts[0] == "project" and parts[1] in project_names


def logged(args: list[str], path: Path, root: Path) -> int:
    phase = path.stem.removeprefix("opensiddur_org_")
    print(f"Starting {phase}; retaining output in {path.name}", flush=True)
    start = time.monotonic()
    with path.open("w", encoding="utf-8") as log:
        # Keep the artifacts, but expose output immediately in Actions too. Force
        # unbuffered Python output even when this helper is invoked outside CI.
        with subprocess.Popen(
            args,
            cwd=root,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            env={**os.environ, "PYTHONUNBUFFERED": "1"},
        ) as process:
            for line in process.stdout:
                print(line, end="", flush=True)
                log.write(line)
                log.flush()
            code = process.wait()
    print(
        f"Finished {phase} in {time.monotonic() - start:.1f}s (exit {code})", flush=True
    )
    return code


def prepare(root: Path, state_path: Path) -> dict:
    # Heavy importer dependencies must not be imported by the preflight job.
    from opensiddur.importer.opensiddur_org.naming import imported_projects

    state = json.loads(state_path.read_text(encoding="utf-8"))
    if state["phase"] != "eligible":
        raise RuntimeError("Only an eligible preflight can be prepared")
    output = state_path.parent
    project_directory = root / "opensiddur-projects/project"
    print("Finding previously imported project directories", flush=True)
    old_projects = {
        p.name
        for projects in imported_projects(project_directory).values()
        for p in projects
    }
    print(f"Found {len(old_projects)} imported projects", flush=True)
    for repo in state["repositories"]:
        directory = Path(repo["directory"])
        if (
            git(directory, "rev-parse", "HEAD").stdout.strip() != repo["base_sha"]
            or git(directory, "status", "--porcelain", "--ignore-submodules=all").stdout
        ):
            raise RuntimeError(f"Checkout changed after preflight: {directory}")
        git(directory, "switch", "-c", state["branch"])
        print(
            f"Created local branch {state['branch']} in {repo['repository']}",
            flush=True,
        )
    report_path = output / f"opensiddur_org_update_{state['export_date']}.md"
    status_path = output / "opensiddur_org_update_status.json"
    state.update(
        phase="updating", report_path=str(report_path), status_path=str(status_path)
    )
    save(state_path, state)
    update_code = logged(
        [
            sys.executable,
            "-m",
            "opensiddur.importer.opensiddur_org.update",
            "--upstream-dir",
            state["upstream_directory"],
            "--ref",
            state["upstream_commit"],
            "--no-fetch",
            "--prune",
            "--report",
            str(report_path),
            "--status-json",
            str(status_path),
        ],
        output / "opensiddur_org_update.log",
        root,
    )
    # A per-post conversion failure returns 1 *after* writing a complete report. An
    # exception, missing report, or invalid status must never publish a partial import.
    status = json.loads(status_path.read_text(encoding="utf-8"))
    if (
        update_code not in (0, 1)
        or not report_path.is_file()
        or status.get("schema_version") != 1
        or status.get("upstream_commit") != state["upstream_commit"]
    ):
        raise RuntimeError(
            "Updater did not produce a complete report for the pinned export"
        )
    state["review_reasons"] = status["review_reasons"]
    state["checks"] = {"update": update_code}
    database = output / "opensiddur_org_reference.db"
    common = ["--project-directory", str(project_directory)]
    reference = [*common, "--reference-db", str(database)]
    checks = [
        ("refdb", "opensiddur.exporter.refdb", reference),
        ("registry", "opensiddur.common.urn_registry", ["--check", *reference]),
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
        (
            "references",
            "opensiddur.exporter.validate_urn_references",
            [
                *[p.name for p in sorted(project_directory.iterdir()) if p.is_dir()],
                *reference,
            ],
        ),
    ]
    for name, module, args in checks:
        state["checks"][name] = logged(
            [sys.executable, "-m", module, *args],
            output / f"opensiddur_org_{name}.log",
            root,
        )
        save(state_path, state)
    project_names = old_projects | {
        p.name
        for projects in imported_projects(project_directory).values()
        for p in projects
    }
    # Inspect every repository before committing anything. This is deliberately an
    # allowlist, not `git add .`: in particular, release submodule pins are untouched.
    for repo in state["repositories"]:
        files = changed_files(Path(repo["directory"]))
        if repo["key"] == "processor":
            files -= {"sourcetexts", "opensiddur-projects"}
        unexpected = sorted(
            p for p in files if not allowed_file(repo["key"], p, project_names)
        )
        if unexpected:
            raise RuntimeError(
                f"Unexpected changes in {repo['repository']}: {unexpected}"
            )
        repo["files"] = sorted(files)
    for repo in state["repositories"]:
        if not repo["files"]:
            continue
        print(
            f"Committing {len(repo['files'])} changed files and bundling {repo['repository']}",
            flush=True,
        )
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
            f"Update opensiddur.org import for {state['month']}",
        )
        repo["commit"] = git(directory, "rev-parse", "HEAD").stdout.strip()
        bundle = output / f"opensiddur_org_{repo['key']}.bundle"
        git(
            directory,
            "bundle",
            "create",
            str(bundle),
            state["branch"],
            f"^{repo['base_sha']}",
        )
        repo["bundle"] = bundle.name
    state.update(
        phase="prepared",
        draft=bool(state["review_reasons"]) or any(state["checks"].values()),
    )
    save(state_path, state)
    print(
        f"Import prepared; PRs will be {'draft' if state['draft'] else 'ready for review'}",
        flush=True,
    )
    return state


#: GitHub refuses a pull request body longer than 65536 characters. Sizes here are UTF-8
#: bytes, which is never fewer than characters however GitHub counts, and the margin leaves
#: room for the links, which are filled in after the first PR is created.
PR_BODY_LIMIT = 60_000

#: Report sections that list every post they cover, and so grow with the export, in the
#: order they are given up. **Needs review** is never among them: it is what a reviewer needs.
LISTING_SECTIONS = ("Converted", "URNs of new posts")


def _size(text: str) -> int:
    return len(text.encode("utf-8"))


def _without_sections(report: str, sections: tuple[str, ...], pointer: str) -> str:
    kept, skipping = [], False
    for line in report.split("\n"):
        if line.startswith("## "):
            skipping = line[3:].strip() in sections
            kept.append(line)
            if skipping:
                kept += ["", f"Too long to list here. {pointer}", ""]
            continue
        if not skipping:
            kept.append(line)
    return "\n".join(kept)


def fit_report(report: str, limit: int, report_name: str) -> str:
    """``report``, shortened to ``limit`` UTF-8 bytes if need be. The listing sections go
    first, one at a time (the post counts above them remain), then the tail is cut at a line
    boundary. The full report is always in the run's artifacts as ``report_name``."""
    if _size(report) <= limit:
        return report
    pointer = f"The full report is `{report_name}` in the run's artifacts."
    shortened = report
    for number in range(1, len(LISTING_SECTIONS) + 1):
        shortened = _without_sections(report, LISTING_SECTIONS[:number], pointer)
        if _size(shortened) <= limit:
            return shortened
    note = f"\n*Shortened to fit a pull request description. {pointer}*\n"
    room = max(0, limit - _size(note))
    cut = shortened.encode("utf-8")[:room].decode("utf-8", errors="ignore")
    return cut[: cut.rfind("\n") + 1] + note


def pr_body(state: dict, run_url: str) -> str:
    report_path = Path(state["report_path"])
    tail = "\n## Automated validation\n\n"
    tail += "\n".join(
        f"- {name}: {'passed' if code == 0 else f'FAILED (exit {code})'}"
        for name, code in state["checks"].items()
    )
    tail += f"\n\n[Run, logs, and review artifacts]({run_url}#artifacts).\n\n## Companion PRs\n\n"
    for repo in state["repositories"]:
        link = repo.get("pr")
        tail += (
            f"- [{repo['repository']}]({link})\n"
            if link
            else f"- {repo['repository']}: {'publication pending' if repo.get('commit') else 'no changes'}\n"
        )
    tail += (
        "\nMerge the processor PR first, delete its companion branch, then re-run the projects check "
        "before merging the data PRs. Omit repositories with no changes. "
        "Resolve every Needs review item and failing check before marking drafts ready. "
        "Merging is manual.\n"
    )
    report = fit_report(
        report_path.read_text(encoding="utf-8"),
        PR_BODY_LIMIT - _size(tail),
        report_path.name,
    )
    return report + tail


def publish(state_path: Path, maintainer: str, run_url: str) -> dict:
    state = json.loads(state_path.read_text(encoding="utf-8"))
    if state["phase"] != "prepared":
        raise RuntimeError("Only a fully prepared import can be published")
    # Recheck all three repositories immediately before the first remote write.
    if existing_branches(state["repositories"], state["branch"]):
        raise RuntimeError(
            "Monthly branches now exist; preserving them. Recover using the run artifacts."
        )
    changed = [repo for repo in state["repositories"] if repo.get("commit")]
    state.update(phase="publishing", run_url=run_url)
    save(state_path, state)
    body_path = state_path.parent / "opensiddur_org_pr_body.md"
    for repo in changed:
        # The empty lease requires the remote ref to be absent, even if someone races
        # our preflight. It cannot overwrite an existing branch.
        git(
            Path(repo["directory"]),
            "push",
            f"--force-with-lease=refs/heads/{state['branch']}:",
            "origin",
            f"{repo['commit']}:refs/heads/{state['branch']}",
        )
        repo["pushed"] = True
        save(state_path, state)
    # Create all PRs as drafts first; only promote a clean, fully linked set.
    for repo in changed:
        body_path.write_text(pr_body(state, run_url), encoding="utf-8")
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
                f"Update opensiddur.org import for {state['month']}",
                "--body-file",
                str(body_path),
            ]
        )
        repo["pr"] = result.stdout.strip()
        save(state_path, state)
    body_path.write_text(pr_body(state, run_url), encoding="utf-8")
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
                str(body_path),
            ]
        )
    if changed:
        first = min(
            changed,
            key=lambda repo: ("processor", "projects", "sources").index(repo["key"]),
        )
        command(
            [
                "gh",
                "pr",
                "edit",
                first["pr"],
                "--repo",
                first["repository"],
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
    lines = [
        f"## opensiddur.org import: {state['phase']}",
        "",
        f"Branch: `{state['branch']}`.",
        "",
    ]
    for item in state.get("existing", []):
        lines.append(
            f"- Preserved {item['repository']}: "
            + ", ".join(pr["url"] for pr in item["prs"])
        )
    for repo in state["repositories"]:
        if repo.get("pr"):
            lines.append(f"- {repo['pr']}")
    for reason in state.get("review_reasons", []):
        lines.append(f"- {reason['post_id']}: {reason['message']}")
    for name, code in state.get("checks", {}).items():
        lines.append(f"- {name}: exit {code}")
    if state.get("error"):
        lines += [
            "",
            state["error"],
            "",
            "See retained artifacts; existing branches are never overwritten.",
        ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action", choices=("preflight", "prepare", "publish", "summary")
    )
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument(
        "--upstream-dir", type=Path, default=ROOT.parent / "opensiddur.org"
    )
    parser.add_argument("--month", default=datetime.now(UTC).strftime("%Y-%m"))
    parser.add_argument("--maintainer", default="EfraimFeinstein")
    parser.add_argument("--run-url", default="")
    args = parser.parse_args(argv)
    try:
        if args.action == "preflight":
            state = preflight(ROOT, args.upstream_dir.resolve(), args.state, args.month)
            if os.environ.get("GITHUB_OUTPUT"):
                with Path(os.environ["GITHUB_OUTPUT"]).open(
                    "a", encoding="utf-8"
                ) as output:
                    output.write(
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
                ) as output:
                    output.write(text)
        return 0
    except (
        OSError,
        ValueError,
        KeyError,
        RuntimeError,
        subprocess.CalledProcessError,
    ) as error:
        # Do not print captured commands/outputs: a credentialed subprocess may have
        # included credentials in its error text. GitHub masks its registered secrets.
        message = f"{type(error).__name__}: {error}"
        print(message, file=sys.stderr)
        detail = gh_error_detail(error)
        if detail:
            print(detail, file=sys.stderr)
            message += f"\n{detail}"
        if args.state.is_file():
            state = json.loads(args.state.read_text(encoding="utf-8"))
            state.update(error=message, failed_phase=state["phase"], phase="failed")
            save(args.state, state)
        return 1


if __name__ == "__main__":
    sys.exit(main())
