"""Generate the Human-in-the-Loop (HiTL) normalization review Markdown document."""

from __future__ import annotations

import argparse
import datetime as dt
from pathlib import Path

from exobio_scout.normalizers.collector import (
    DEFAULT_ANALYTICS_DIR,
    DEFAULT_SAMPLE,
    collect_spansh_inventory,
)
from exobio_scout.normalizers.evaluator import EvaluationReport, evaluate_normalization

DEFAULT_HITL_PATH = Path("architecture/research/exobio/normalization_hitl_review.md")


def write_hitl_report(
    report: EvaluationReport,
    out_path: Path = DEFAULT_HITL_PATH,
) -> Path:
    """Write the HiTL Markdown review document for unresolved Spansh-to-ed-models mappings."""
    today = dt.date.today().isoformat()
    auto_fields = [f for f in report.field_matches if f.status == "auto"]
    hitl_fields = [f for f in report.field_matches if f.status == "hitl"]

    lines = [
        "---",
        'title: "Spansh-to-ed-models Normalization HiTL Review"',
        'tags: ["research", "normalization", "spansh", "ed-models", "hitl"]',
        f'created_at: "{today}"',
        f'last_updated_at: "{today}"',
        "---",
        "",
        "# Spansh-to-`ed-models` Normalization HiTL Review",
        "",
        f"- **Auto-matched fields:** {len(auto_fields)}",
        f"- **Unresolved (HiTL) fields:** {len(hitl_fields)}",
        f"- **Categorical values requiring HiTL mapping:** {len(report.value_matches)}",
        "",
        "## 1. Auto-Matched Property Keys (Sanity Check)",
        "",
        "| Scope | Spansh Key | `ed-models` Field | Models |",
        "| --- | --- | --- | --- |",
    ]
    for f in auto_fields:
        lines.append(
            f"| {f.spansh_scope} | `{f.spansh_key}` | "
            f"`{f.primary_field}` ({f.primary_score:.2f}) | "
            f"{', '.join(f.matched_models)} |"
        )

    lines.extend(
        [
            "",
            "## 2. Unresolved Property Keys (HiTL Required)",
            "",
            "| Approved | Scope | Spansh Key | Spansh Type | Primary (`ed-models`) | "
            "Secondary (`ed-models`) |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
    )
    for f in hitl_fields:
        p_str = f"`{f.primary_field}` ({f.primary_score:.2f})" if f.primary_field else "-"
        s_str = f"`{f.secondary_field}` ({f.secondary_score:.2f})" if f.secondary_field else "-"
        lines.append(
            f"| [ ] | {f.spansh_scope} | `{f.spansh_key}` | `{f.spansh_type}` | {p_str} | {s_str} |"
        )

    lines.extend(
        [
            "",
            "## 3. Categorical Values (HiTL Required)",
            "",
            "| Approved | Category | Spansh Value | Spansh Type | Primary Suggestion | "
            "Secondary Suggestion |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
    )
    for v in report.value_matches:
        lines.append(
            f"| [ ] | {v.category} | `{v.spansh_value}` | `{v.spansh_type}` | "
            f"`{v.primary_suggestion}` ({v.primary_score:.2f}) | `{v.secondary_suggestion}` |"
        )
    lines.append("")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="exobio_norm_hitl",
        description="Collect Spansh properties/values, evaluate against ed-models, and emit HiTL.",
    )
    parser.add_argument("--sample-path", type=Path, default=DEFAULT_SAMPLE)
    parser.add_argument("--analytics-dir", type=Path, default=DEFAULT_ANALYTICS_DIR)
    parser.add_argument("--out-path", type=Path, default=DEFAULT_HITL_PATH)
    args = parser.parse_args()

    inv = collect_spansh_inventory(
        sample_path=args.sample_path,
        analytics_dir=args.analytics_dir,
    )
    report = evaluate_normalization(inv)
    out = write_hitl_report(report, out_path=args.out_path)
    print(f"Wrote HiTL review -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
