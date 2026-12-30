"""Check fleet-wide dependency version compliance against latest remote SemVer tags.

Scans sibling ``ed-*`` repositories and ``ed-integration-smoke`` (last), queries
their git remotes for the latest ``vX.Y.Z`` SemVer tag, and verifies that every
``[tool.uv.sources]`` pin matches the latest remote release.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tomllib
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.table import Table

SEMVER_TAG_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")
GITHUB_REPO_RE = re.compile(r"https://github\.com/[^/]+/(ed-[a-z0-9-]+?)(?:\.git)?/?$")
DEFAULT_OUT_PATH = Path(".local/fleet_version_compliance.json")


@dataclass(frozen=True)
class PinCheck:
    """Single dependency pin comparison result."""

    consumer: str
    dependency: str
    pinned: str
    latest_remote: str
    status: str


def parse_semver(tag: str) -> tuple[int, int, int] | None:
    """Parse ``vX.Y.Z`` or ``X.Y.Z`` into a sortable integer tuple."""
    match = SEMVER_TAG_RE.match(tag.strip())
    if not match:
        return None
    return (int(match.group(1)), int(match.group(2)), int(match.group(3)))


def fetch_latest_remote_tag(remote_target: str | Path, *, is_dir: bool) -> str | None:
    """Return the highest SemVer tag on ``origin`` (or remote URL)."""
    cmd = ["git"]
    if is_dir:
        cmd.extend(["-C", str(remote_target), "ls-remote", "--tags", "--refs", "origin"])
    else:
        cmd.extend(["ls-remote", "--tags", "--refs", str(remote_target)])

    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        return None

    best_tuple: tuple[int, int, int] | None = None
    best_tag: str | None = None
    for line in result.stdout.splitlines():
        parts = line.split("\t", maxsplit=1)
        if len(parts) != 2:
            continue
        ref = parts[1]
        if not ref.startswith("refs/tags/"):
            continue
        tag = ref.removeprefix("refs/tags/")
        parsed = parse_semver(tag)
        if parsed is None:
            continue
        if best_tuple is None or parsed > best_tuple:
            best_tuple = parsed
            best_tag = tag
    return best_tag


def discover_fleet_repos(workspace_root: Path, smoke_repo: Path) -> list[Path]:
    """Return sibling ``ed-*`` repos sorted alphabetically, with ``ed-integration-smoke`` last."""
    repos: list[Path] = []
    for entry in sorted(workspace_root.iterdir()):
        if not entry.is_dir():
            continue
        if entry.name == smoke_repo.name:
            continue
        if entry.name.startswith("ed-") and (entry / "pyproject.toml").is_file():
            repos.append(entry)
    if (smoke_repo / "pyproject.toml").is_file():
        repos.append(smoke_repo)
    return repos


def load_uv_sources(pyproject_path: Path) -> dict[str, dict[str, Any]]:
    """Load ``[tool.uv.sources]`` from a ``pyproject.toml`` file."""
    with pyproject_path.open("rb") as fh:
        data = tomllib.load(fh)
    tool = data.get("tool", {})
    uv = tool.get("uv", {}) if isinstance(tool, dict) else {}
    sources = uv.get("sources", {}) if isinstance(uv, dict) else {}
    if not isinstance(sources, dict):
        return {}
    return {
        str(name): spec
        for name, spec in sources.items()
        if isinstance(spec, dict)
    }


def extract_pin(spec: dict[str, Any]) -> str:
    """Extract the pinned tag/rev/branch from a ``[tool.uv.sources]`` entry."""
    for key in ("tag", "rev", "branch"):
        val = spec.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    if spec.get("editable") or "path" in spec:
        return "local-path"
    return "unpinned"


def resolve_dep_repo_name(dep_name: str, spec: dict[str, Any]) -> str:
    """Determine the canonical repository name for a dependency."""
    git_url = spec.get("git")
    if isinstance(git_url, str):
        match = GITHUB_REPO_RE.match(git_url.strip())
        if match:
            return match.group(1)
    return dep_name


def evaluate_fleet(workspace_root: Path, smoke_repo: Path) -> tuple[dict[str, str], list[PinCheck]]:
    """Collect latest remote tags for all fleet repos and evaluate ``[tool.uv.sources]`` pins."""
    repos = discover_fleet_repos(workspace_root, smoke_repo)
    latest_tags: dict[str, str] = {}

    for repo in repos:
        tag = fetch_latest_remote_tag(repo, is_dir=True)
        latest_tags[repo.name] = tag if tag is not None else "unknown"

    checks: list[PinCheck] = []
    for repo in repos:
        sources = load_uv_sources(repo / "pyproject.toml")
        for dep_name, spec in sorted(sources.items()):
            repo_key = resolve_dep_repo_name(dep_name, spec)
            if not repo_key.startswith("ed-"):
                continue

            if repo_key not in latest_tags:
                git_url = spec.get("git")
                if isinstance(git_url, str):
                    remote_tag = fetch_latest_remote_tag(git_url, is_dir=False)
                    latest_tags[repo_key] = remote_tag if remote_tag is not None else "unknown"
                else:
                    latest_tags[repo_key] = "unknown"

            pinned = extract_pin(spec)
            latest = latest_tags[repo_key]
            pinned_ver = parse_semver(pinned)
            latest_ver = parse_semver(latest)

            if latest == "unknown" or latest_ver is None:
                status = "UNKNOWN"
            elif pinned_ver is None:
                status = "OUTDATED"
            elif pinned_ver == latest_ver:
                status = "OK"
            else:
                status = "OUTDATED"

            checks.append(
                PinCheck(
                    consumer=repo.name,
                    dependency=dep_name,
                    pinned=pinned,
                    latest_remote=latest,
                    status=status,
                )
            )

    return latest_tags, checks


def render_table(console: Console, latest_tags: dict[str, str], checks: list[PinCheck]) -> None:
    """Print latest tags and pin compliance tables."""
    tag_table = Table(title="Fleet Latest Remote Tags")
    tag_table.add_column("Repository", style="cyan")
    tag_table.add_column("Latest Remote Tag", style="green")
    for repo_name in sorted(latest_tags):
        tag_table.add_row(repo_name, latest_tags[repo_name])
    console.print(tag_table)

    pin_table = Table(title="Fleet Dependency Pin Compliance")
    pin_table.add_column("Consumer", style="cyan")
    pin_table.add_column("Dependency", style="white")
    pin_table.add_column("Pinned", style="yellow")
    pin_table.add_column("Latest Remote", style="green")
    pin_table.add_column("Status")

    for item in checks:
        if item.status == "OK":
            status_str = "[green]OK[/green]"
        elif item.status == "OUTDATED":
            status_str = "[red]OUTDATED[/red]"
        else:
            status_str = "[yellow]UNKNOWN[/yellow]"
        pin_table.add_row(
            item.consumer,
            item.dependency,
            item.pinned,
            item.latest_remote,
            status_str,
        )
    console.print(pin_table)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(
        description="Verify ed-* dependency pins match latest remote SemVer tags."
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="emit_json",
        help="Emit JSON report to stdout instead of Rich tables.",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Optional path to write JSON compliance report.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit with code 1 if any dependency pin is OUTDATED or UNKNOWN.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Run fleet version compliance check."""
    args = parse_args(argv)
    smoke_repo = Path(__file__).resolve().parents[1]
    workspace_root = smoke_repo.parent

    latest_tags, checks = evaluate_fleet(workspace_root, smoke_repo)
    ok_count = sum(1 for c in checks if c.status == "OK")
    outdated_count = sum(1 for c in checks if c.status != "OK")

    payload: dict[str, Any] = {
        "latest_tags": latest_tags,
        "checks": [asdict(c) for c in checks],
        "summary": {
            "total_pins": len(checks),
            "ok": ok_count,
            "non_ok": outdated_count,
        },
    }

    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    if args.emit_json:
        print(json.dumps(payload, indent=2))
    else:
        console = Console()
        render_table(console, latest_tags, checks)
        console.print(
            f"Summary: {len(checks)} pins checked, "
            f"{ok_count} OK, {outdated_count} non-OK."
        )

    if args.strict and outdated_count > 0:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
