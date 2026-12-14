"""Declarative smoke_registry.toml loader, legality validator, and command builder."""

from __future__ import annotations

import re
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path

ALLOWED_PLACEHOLDERS: frozenset[str] = frozenset(
    {"base_url", "api_key", "log_dir", "db_dir", "telemetry_version"}
)
WORKER_MODULE_PREFIX = "ed_smoke_harness.workers."
_NAME_RE = re.compile(r"^[a-zA-Z0-9_-]+$")
_MODULE_SEGMENT_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")
_PLACEHOLDER_RE = re.compile(r"\{([a-zA-Z0-9_]+)\}")


class RegistryValidationError(ValueError):
    """Raised when smoke_registry.toml violates schema or worker legality invariants."""


@dataclass(frozen=True, slots=True)
class WorkerSpec:
    """Declarative specification for a supervised headless worker."""

    name: str
    module: str
    enabled: bool
    profiles: tuple[str, ...]
    args: tuple[str, ...]
    restart_on_failure: bool = False


@dataclass(frozen=True, slots=True)
class SmokeRegistry:
    """Validated root configuration loaded from smoke_registry.toml."""

    base_url: str
    log_dir: str
    db_dir: str
    strict_version: bool
    workers: tuple[WorkerSpec, ...]


def _validate_module_path(module: str) -> None:
    if not module.startswith(WORKER_MODULE_PREFIX):
        raise RegistryValidationError(
            f"Illegal worker module {module!r}: must start with {WORKER_MODULE_PREFIX!r}"
        )
    suffix = module[len(WORKER_MODULE_PREFIX) :]
    if not suffix:
        raise RegistryValidationError(f"Illegal worker module {module!r}: missing submodule name")
    for part in suffix.split("."):
        if not _MODULE_SEGMENT_RE.match(part):
            raise RegistryValidationError(
                f"Illegal worker module {module!r}: invalid segment {part!r}"
            )


def _validate_args(worker_name: str, args: list[object]) -> tuple[str, ...]:
    validated: list[str] = []
    for item in args:
        if not isinstance(item, str):
            raise RegistryValidationError(
                f"Worker {worker_name!r} has non-string arg: {item!r}"
            )
        for token in _PLACEHOLDER_RE.findall(item):
            if token not in ALLOWED_PLACEHOLDERS:
                raise RegistryValidationError(
                    f"Worker {worker_name!r} uses disallowed placeholder '{{{token}}}'. "
                    f"Allowed: {sorted(ALLOWED_PLACEHOLDERS)}"
                )
        validated.append(item)
    return tuple(validated)


def load_registry(path: Path) -> SmokeRegistry:
    """Load and validate smoke_registry.toml."""
    if not path.exists():
        raise RegistryValidationError(f"Registry file not found: {path}")

    with path.open("rb") as fh:
        raw = tomllib.load(fh)

    defaults = raw.get("defaults", {})
    if not isinstance(defaults, dict):
        raise RegistryValidationError("[defaults] must be a TOML table")

    base_url = str(defaults.get("base_url", "http://michael-desktop:8080"))
    log_dir = str(defaults.get("log_dir", ".local/logs"))
    db_dir = str(defaults.get("db_dir", ".local/db"))
    strict_version = bool(defaults.get("strict_version", True))

    raw_workers = raw.get("workers", [])
    if not isinstance(raw_workers, list):
        raise RegistryValidationError("[[workers]] must be a TOML array of tables")

    seen_names: set[str] = set()
    specs: list[WorkerSpec] = []
    for entry in raw_workers:
        if not isinstance(entry, dict):
            raise RegistryValidationError("Each [[workers]] entry must be a TOML table")

        name = entry.get("name")
        if not isinstance(name, str) or not _NAME_RE.match(name):
            raise RegistryValidationError(f"Invalid worker name: {name!r}")
        if name in seen_names:
            raise RegistryValidationError(f"Duplicate worker name: {name!r}")
        seen_names.add(name)

        module = entry.get("module")
        if not isinstance(module, str):
            raise RegistryValidationError(f"Worker {name!r} missing string 'module'")
        _validate_module_path(module)

        enabled = bool(entry.get("enabled", True))
        raw_profiles = entry.get("profiles", ["default"])
        if not isinstance(raw_profiles, list) or not all(isinstance(p, str) for p in raw_profiles):
            raise RegistryValidationError(f"Worker {name!r} 'profiles' must be a list of strings")

        raw_args = entry.get("args", [])
        if not isinstance(raw_args, list):
            raise RegistryValidationError(f"Worker {name!r} 'args' must be a list of strings")
        args = _validate_args(name, raw_args)

        restart_on_failure = bool(entry.get("restart_on_failure", False))
        specs.append(
            WorkerSpec(
                name=name,
                module=module,
                enabled=enabled,
                profiles=tuple(raw_profiles),
                args=args,
                restart_on_failure=restart_on_failure,
            )
        )

    return SmokeRegistry(
        base_url=base_url,
        log_dir=log_dir,
        db_dir=db_dir,
        strict_version=strict_version,
        workers=tuple(specs),
    )


def select_workers(
    registry: SmokeRegistry,
    profile: str = "default",
    only: tuple[str, ...] = (),
) -> tuple[WorkerSpec, ...]:
    """Filter workers by explicit --only names or enabled profile membership."""
    if only:
        by_name = {w.name: w for w in registry.workers}
        missing = [name for name in only if name not in by_name]
        if missing:
            raise RegistryValidationError(f"Unknown worker(s) requested via --only: {missing}")
        return tuple(by_name[name] for name in only)

    return tuple(w for w in registry.workers if w.enabled and profile in w.profiles)


def build_worker_command(spec: WorkerSpec, context: dict[str, str]) -> list[str]:
    """Build argv list invoking the worker module under the active Python interpreter."""
    interpolated: list[str] = []
    for arg in spec.args:
        interpolated.append(arg.format(**context))
    return [sys.executable, "-m", spec.module, *interpolated]
