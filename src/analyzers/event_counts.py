"""Simple Event / Model Counter analyzer for smoke-testing analyzer pipelines."""

from __future__ import annotations

from collections import Counter
from typing import Any

from ed_harness import AnalyzerOutput, DataCategory, HarnessEnvelope
from ed_monitor import MetricRecord


class EventCountsAnalyzer:
    """Counts incoming envelopes by category, source, and topic."""

    def __init__(self, *, milestone_interval: int = 100) -> None:
        self._milestone_interval = milestone_interval
        self._total = 0
        self._by_category: Counter[str] = Counter()
        self._by_source: Counter[str] = Counter()
        self._by_topic: Counter[str] = Counter()
        self._seen_pairs: set[tuple[str, str]] = set()

    @property
    def name(self) -> str:
        return "event-counts"

    @property
    def categories(self) -> frozenset[DataCategory]:
        return frozenset(
            {"raw_telemetry", "hydrated_model", "rule_outcome", "observability_metric"}
        )

    def process(self, envelope: HarnessEnvelope[Any]) -> AnalyzerOutput:
        self._total += 1
        self._by_category[envelope.category] += 1
        self._by_source[envelope.source] += 1
        self._by_topic[envelope.topic] += 1

        findings: list[dict[str, Any]] = []
        pair = (envelope.source, envelope.topic)
        if pair not in self._seen_pairs:
            self._seen_pairs.add(pair)
            findings.append(
                {
                    "analyzer": self.name,
                    "event": "new_source_topic",
                    "category": envelope.category,
                    "source": envelope.source,
                    "topic": envelope.topic,
                    "total_seen": self._total,
                }
            )
        elif self._milestone_interval > 0 and self._total % self._milestone_interval == 0:
            findings.append(
                {
                    "analyzer": self.name,
                    "event": "milestone",
                    "total_seen": self._total,
                    "by_category": dict(self._by_category),
                }
            )

        metric = MetricRecord(
            timestamp_ns=envelope.timestamp_ns,
            source=f"analyzer.{self.name}",
            kind="counter",
            name="analyzer_event_total",
            value=float(self._total),
            detail=f"category={envelope.category} source={envelope.source} topic={envelope.topic}",
        )
        return AnalyzerOutput(metrics=[metric], findings=findings)

    def flush(self) -> AnalyzerOutput:
        return AnalyzerOutput()

    def summary(self) -> dict[str, Any]:
        return {
            "analyzer": self.name,
            "total": self._total,
            "by_category": dict(sorted(self._by_category.items())),
            "by_source": dict(sorted(self._by_source.items())),
            "top_topics": [
                {"topic": topic, "count": count} for topic, count in self._by_topic.most_common(15)
            ],
        }
