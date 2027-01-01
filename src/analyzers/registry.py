"""Canonical registry for CLI-togglable EnvelopeAnalyzerPort implementations."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from ed_harness import EnvelopeAnalyzerPort

from analyzers.canonical_key_catalog import CanonicalKeyCatalogAnalyzer
from analyzers.eddn_context_readiness import EddnContextReadinessAnalyzer
from analyzers.event_counts import EventCountsAnalyzer
from analyzers.file_delta_cadence import FileDeltaCadenceAnalyzer
from analyzers.hydration_coverage import HydrationCoverageAnalyzer
from analyzers.sequence_latency import SequenceLatencyAnalyzer
from analyzers.state_transition_audit import StateTransitionAuditAnalyzer
from analyzers.status_journal_drift import StatusJournalDriftAnalyzer
from analyzers.timing_skew import TimingSkewAnalyzer
from analyzers.value_divergence import ValueDivergenceAnalyzer

AnalyzerFactory = Callable[[], EnvelopeAnalyzerPort]

_REGISTRY: dict[str, AnalyzerFactory] = {}


def register_analyzer(name: str, factory: AnalyzerFactory) -> None:
    """Register an analyzer factory under a canonical CLI name."""
    _REGISTRY[name] = factory


def list_analyzers() -> list[str]:
    """Return sorted canonical analyzer names."""
    return sorted(_REGISTRY)


def build_analyzers(names: Sequence[str]) -> list[EnvelopeAnalyzerPort]:
    """Instantiate selected analyzers by canonical name (supports 'all' or CSV items)."""
    expanded: list[str] = []
    for raw in names:
        for part in raw.split(","):
            token = part.strip()
            if not token:
                continue
            if token == "all":
                expanded.extend(list_analyzers())
            else:
                expanded.append(token)

    seen: set[str] = set()
    instances: list[EnvelopeAnalyzerPort] = []
    for name in expanded:
        if name in seen:
            continue
        if name not in _REGISTRY:
            raise ValueError(f"Unknown analyzer '{name}'. Valid: {list_analyzers()}")
        seen.add(name)
        instances.append(_REGISTRY[name]())
    return instances


register_analyzer("canonical-key-catalog", CanonicalKeyCatalogAnalyzer)
register_analyzer("eddn-context-readiness", EddnContextReadinessAnalyzer)
register_analyzer("event-counts", EventCountsAnalyzer)
register_analyzer("file-delta-cadence", FileDeltaCadenceAnalyzer)
register_analyzer("hydration-coverage", HydrationCoverageAnalyzer)
register_analyzer("sequence-latency", SequenceLatencyAnalyzer)
register_analyzer("state-transition-audit", StateTransitionAuditAnalyzer)
register_analyzer("status-journal-drift", StatusJournalDriftAnalyzer)
register_analyzer("timing-skew", TimingSkewAnalyzer)
register_analyzer("value-divergence", ValueDivergenceAnalyzer)
