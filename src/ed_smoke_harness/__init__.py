"""DEPRECATED: Declarative test-session harness, preflight gate, and diagnostics persistence.

Superseded by standalone `mnaatjes/ed-harness` (>= v0.3.0). See RFC 0020.
"""

import warnings

from ed_smoke_harness.corpus_store import CorpusStore
from ed_smoke_harness.reporter import WorkerReporter
from ed_smoke_harness.store import DiagnosticsStore, EcosystemVersions, collect_ecosystem_versions

warnings.warn(
    "ed_smoke_harness is deprecated and superseded by mnaatjes/ed-harness (>= v0.3.0). "
    "See architecture/rfcs/0020_legacy_worker_decomposition_plan.md.",
    DeprecationWarning,
    stacklevel=2,
)

__all__ = [
    "CorpusStore",
    "DiagnosticsStore",
    "EcosystemVersions",
    "WorkerReporter",
    "collect_ecosystem_versions",
]
