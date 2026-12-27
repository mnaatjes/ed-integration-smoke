"""Spansh-to-ed-models normalization collection, evaluation, and HiTL reporting."""

from __future__ import annotations

from exobio_scout.normalizers.collector import SpanshCorpusInventory, collect_spansh_inventory
from exobio_scout.normalizers.evaluator import EvaluationReport, evaluate_normalization
from exobio_scout.normalizers.hitl_report import write_hitl_report
from exobio_scout.normalizers.ports import PropertyNormalizerPort
from exobio_scout.normalizers.spansh import SpanshNormalizer

__all__ = [
    "EvaluationReport",
    "PropertyNormalizerPort",
    "SpanshCorpusInventory",
    "SpanshNormalizer",
    "collect_spansh_inventory",
    "evaluate_normalization",
    "write_hitl_report",
]
