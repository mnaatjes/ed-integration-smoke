"""Fleet facade compliance gate evaluating FAC-01 through FAC-10 across ed-* packages."""

from __future__ import annotations

import argparse
import importlib
import inspect
import json
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.table import Table


@dataclass(frozen=True, slots=True)
class PackageSpec:
    """Expected archetype and lifecycle contract for an ed-* fleet package."""

    dist_name: str
    module_name: str
    archetype: str  # daemon | stateless | stateful_sync | stateful_async | stateful_both | harness
    facade_class: str | None = None
    expects_factory: bool = False
    expects_sync_close: bool = False
    expects_async_close: bool = False
    expects_subscribe: bool = False
    expects_base_error: bool = False
    expected_return_types: tuple[str, ...] = ()


FLEET_SPECS: tuple[PackageSpec, ...] = (
    PackageSpec("ed-telemetry", "ed_telemetry", "daemon"),
    PackageSpec(
        "ed-transport",
        "ed_transport",
        "stateful_both",
        facade_class="TransportClient",
        expects_factory=True,
        expects_sync_close=True,
        expects_async_close=True,
        expects_base_error=True,
    ),
    PackageSpec(
        "ed-schema",
        "ed_schema",
        "stateless",
        facade_class="SchemaEngine",
        expects_factory=True,
        expects_base_error=True,
    ),
    PackageSpec(
        "ed-models",
        "ed_models",
        "stateless",
        facade_class="EliteDomainFacade",
        expects_factory=True,
    ),
    PackageSpec("ed-client-core", "ed_client_core", "stateless"),
    PackageSpec(
        "ed-event-client",
        "ed_event_client",
        "stateful_async",
        facade_class="EliteEventClient",
        expects_factory=True,
        expects_async_close=True,
        expects_subscribe=True,
        expects_base_error=True,
    ),
    PackageSpec(
        "ed-state-client",
        "ed_state_client",
        "stateful_sync",
        facade_class="EdStateClient",
        expects_factory=True,
        expects_subscribe=True,
        expected_return_types=(
            "GameState",
            "LocationState",
            "ShipState",
            "SystemExplorationState",
        ),
    ),
    PackageSpec(
        "ed-translator",
        "ed_translator",
        "stateless",
        facade_class="EdTranslator",
        expects_factory=True,
        expects_base_error=True,
    ),
    PackageSpec(
        "ed-connector",
        "ed_connector",
        "stateful_both",
        facade_class="EdConnector",
        expects_factory=True,
        expects_async_close=True,
        expects_base_error=True,
    ),
    PackageSpec(
        "ed-harness",
        "ed_harness",
        "harness",
        facade_class="HarnessSupervisor",
        expects_factory=True,
        expects_sync_close=True,
    ),
)


@dataclass(frozen=True, slots=True)
class AuditFinding:
    """Single FAC-* compliance finding for a fleet package."""

    rule: str
    severity: str  # WARN | PASS
    message: str


@dataclass(frozen=True, slots=True)
class PackageAuditResult:
    """Aggregated facade audit result for one package."""

    package: str
    archetype: str
    passed: bool
    warnings: list[AuditFinding]


def _import_package(spec: PackageSpec, workspace_root: Path) -> Any:
    """Import package from .venv, falling back to sibling src/ checkout if present."""
    try:
        return importlib.import_module(spec.module_name)
    except ModuleNotFoundError:
        sibling_src = workspace_root.parent / spec.dist_name / "src"
        if sibling_src.exists() and str(sibling_src) not in sys.path:
            sys.path.insert(0, str(sibling_src))
            return importlib.import_module(spec.module_name)
        raise


def _audit_package(spec: PackageSpec, workspace_root: Path) -> PackageAuditResult:
    warnings: list[AuditFinding] = []
    try:
        mod = _import_package(spec, workspace_root)
    except ModuleNotFoundError:
        warnings.append(
            AuditFinding("SKIP", "WARN", f"{spec.dist_name} not installed in .venv")
        )
        return PackageAuditResult(spec.dist_name, spec.archetype, False, warnings)
    except Exception as exc:
        warnings.append(AuditFinding("IMPORT", "WARN", f"Cannot import {spec.module_name}: {exc}"))
        return PackageAuditResult(spec.dist_name, spec.archetype, False, warnings)

    all_exports: list[str] | None = getattr(mod, "__all__", None)
    export_set = set(all_exports or [])

    # FAC-01: Explicit __all__ (sorted) + __version__
    if spec.archetype != "daemon":
        if not isinstance(all_exports, list) or not all_exports:
            warnings.append(
                AuditFinding("FAC-01", "WARN", "Missing or empty __all__ in __init__.py")
            )
        else:
            if "__version__" not in export_set:
                warnings.append(
                    AuditFinding("FAC-01", "WARN", "Missing '__version__' in __all__")
                )
            if all_exports != sorted(all_exports):
                warnings.append(
                    AuditFinding("FAC-01", "WARN", "__all__ is not alphabetically sorted")
                )
    elif len(export_set) <= 1:
        warnings.append(
            AuditFinding(
                "FAC-01",
                "WARN",
                "Daemon exports only __version__ (no Python client/DTO facade)",
            )
        )

    # FAC-02: Factory function create_* / open_*
    if spec.expects_factory and not any(
        x.startswith(("create_", "open_")) for x in export_set
    ):
        warnings.append(
            AuditFinding("FAC-02", "WARN", "No create_*/open_* factory exported in __all__")
        )

    # FAC-03: Lifecycle symmetry (sync/async close + context manager)
    if spec.facade_class and hasattr(mod, spec.facade_class):
        cls = getattr(mod, spec.facade_class)
        if spec.expects_sync_close and (
            not hasattr(cls, "close") or not hasattr(cls, "__enter__")
        ):
            warnings.append(
                AuditFinding(
                    "FAC-03",
                    "WARN",
                    f"{spec.facade_class} missing symmetric sync close()/__enter__/__exit__",
                )
            )
        if spec.expects_async_close:
            async_cls = getattr(mod, f"Async{spec.facade_class}", cls)
            if not hasattr(async_cls, "aclose") or not hasattr(async_cls, "__aenter__"):
                warnings.append(
                    AuditFinding(
                        "FAC-03",
                        "WARN",
                        f"{async_cls.__name__} missing async aclose()/__aenter__/__aexit__",
                    )
                )
        if spec.expects_subscribe and not hasattr(cls, "subscribe"):
            warnings.append(
                AuditFinding("FAC-06", "WARN", f"{spec.facade_class} missing subscribe()")
            )

    # FAC-04: Expected return types exported in __all__
    for ret_type in spec.expected_return_types:
        if ret_type not in export_set:
            warnings.append(
                AuditFinding(
                    "FAC-04", "WARN", f"Return/slice type '{ret_type}' missing from __all__"
                )
            )

    # FAC-05: Base exception exported
    if spec.expects_base_error and not any(x.endswith("Error") for x in export_set):
        warnings.append(
            AuditFinding("FAC-05", "WARN", "No *Error exception exported in __all__")
        )

    # FAC-09: .importlinter check when sibling checkout is present
    sibling_repo = workspace_root.parent / spec.dist_name
    if sibling_repo.exists() and not (sibling_repo / ".importlinter").exists():
        warnings.append(
            AuditFinding("FAC-09", "WARN", f"Missing .importlinter in {spec.dist_name}")
        )

    # FAC-10: Dead cli_health.py stub check in installed package
    mod_file = inspect.getfile(mod)
    pkg_root = Path(mod_file).parent
    cli_health = pkg_root / "adapters" / "driving" / "cli_health.py"
    if cli_health.exists() and spec.archetype != "daemon":
        warnings.append(
            AuditFinding("FAC-10", "WARN", "Unused adapters/driving/cli_health.py stub present")
        )

    return PackageAuditResult(
        package=spec.dist_name,
        archetype=spec.archetype,
        passed=len(warnings) == 0,
        warnings=warnings,
    )


def main(argv: list[str] | None = None) -> int:
    """Run FAC-01..FAC-10 audit across installed ed-* fleet packages."""
    parser = argparse.ArgumentParser(
        description="Audit installed ed-* fleet facades (RFC 0030)."
    )
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON output.")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit with code 1 if any FAC-* warning is found (default: warning mode, exit 0).",
    )
    args = parser.parse_args(argv)

    workspace_root = Path(__file__).resolve().parents[1]
    results = [_audit_package(spec, workspace_root) for spec in FLEET_SPECS]
    total_warnings = sum(len(r.warnings) for r in results)

    if args.json:
        payload: dict[str, Any] = {
            "strict": args.strict,
            "total_packages": len(results),
            "total_warnings": total_warnings,
            "packages": [asdict(r) for r in results],
        }
        print(json.dumps(payload, indent=2))
    else:
        console = Console(highlight=False)
        table = Table(title="Fleet Facade Audit (RFC 0030 / FAC-01..FAC-10)")
        table.add_column("Package", style="bold cyan")
        table.add_column("Archetype")
        table.add_column("Status")
        table.add_column("Findings")
        for r in results:
            status = (
                "[green]PASS[/green]"
                if r.passed
                else f"[yellow]WARN ({len(r.warnings)})[/yellow]"
            )
            detail = (
                "All checks passed"
                if r.passed
                else "\n".join(f"[{w.rule}] {w.message}" for w in r.warnings)
            )
            table.add_row(r.package, r.archetype, status, detail)
        console.print(table)
        console.print(
            f"[dim]Summary: {len(results)} packages audited, {total_warnings} warnings "
            f"(mode={'strict' if args.strict else 'warning'}).[/dim]"
        )

    if args.strict and total_warnings > 0:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
