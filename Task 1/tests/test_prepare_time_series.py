"""Validation tests for Task 01 causal time-series preparation pipeline."""

from __future__ import annotations

import csv
import sys
from pathlib import Path

import pytest

TASK_DIR = Path(__file__).resolve().parent.parent
if str(TASK_DIR) not in sys.path:
    sys.path.insert(0, str(TASK_DIR))

from prepare_time_series import (  # noqa: E402
    TimeSeriesValidationError,
    load_and_validate_csv,
    prepare_clean_series,
    run_pipeline,
)


def test_t01_normal_input_practice_data(tmp_path: Path) -> None:
    """T01: Practice input sorts by (sku, date), preserves 160 rows, finds 0 internal gaps."""
    out_csv = tmp_path / "clean-series.csv"
    gap_csv = tmp_path / "gap-report.csv"

    summary = run_pipeline(
        input_path=TASK_DIR / "practice-data.csv",
        output_path=out_csv,
        gap_report_path=gap_csv,
    )

    assert summary.input_rows == 160
    assert summary.output_rows == 160
    assert summary.sku_count == 3
    assert summary.gap_events == 0
    assert summary.total_missing_days == 0
    assert summary.missing_units_count == 0
    assert summary.missing_promotion_count == 0

    with out_csv.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))

    assert len(rows) == 160
    # Verify monotonic (sku, date) ordering and text preservation of sku.
    keys = [(row["sku"], row["date"]) for row in rows]
    assert keys == sorted(keys)
    assert rows[0]["sku"] == "SKU-01"
    assert rows[0]["date"] == "2026-01-01"
    assert rows[0]["prev_date"] == ""
    assert rows[0]["gap_detected"] == "False"
    # SKU-01 ends 2026-02-23 while SKU-02/SKU-03 end 2026-02-22; no cross-SKU padding.
    assert [r for r in rows if r["sku"] == "SKU-01"][-1]["date"] == "2026-02-23"
    assert [r for r in rows if r["sku"] == "SKU-02"][-1]["date"] == "2026-02-22"
    assert [r for r in rows if r["sku"] == "SKU-03"][-1]["date"] == "2026-02-22"


def test_t02_missing_or_empty_input(tmp_path: Path) -> None:
    """T02: Missing file and header-only empty CSV raise explicit TimeSeriesValidationError."""
    missing_file = tmp_path / "does-not-exist.csv"
    with pytest.raises(TimeSeriesValidationError, match="not found"):
        run_pipeline(
            input_path=missing_file,
            output_path=tmp_path / "out1.csv",
        )

    empty_file = TASK_DIR / "synthetic_inputs" / "synthetic-empty-header-only.csv"
    with pytest.raises(TimeSeriesValidationError, match="0 data rows"):
        run_pipeline(
            input_path=empty_file,
            output_path=tmp_path / "out2.csv",
        )


def test_t03_constraint_violations(tmp_path: Path) -> None:
    """T03: Negative units and duplicate (sku, date) keys violate documented constraints."""
    neg_file = (
        TASK_DIR
        / "synthetic_inputs"
        / "synthetic-constraint-violation-negative-units.csv"
    )
    with pytest.raises(TimeSeriesValidationError, match="units >= 0"):
        run_pipeline(
            input_path=neg_file,
            output_path=tmp_path / "out_neg.csv",
        )

    dup_file = (
        TASK_DIR
        / "synthetic_inputs"
        / "synthetic-constraint-violation-duplicate-key.csv"
    )
    with pytest.raises(TimeSeriesValidationError, match="duplicate"):
        run_pipeline(
            input_path=dup_file,
            output_path=tmp_path / "out_dup.csv",
        )


def test_t04_synthetic_gap_detection_and_missing_value_preservation(
    tmp_path: Path,
) -> None:
    """T04: Unsorted synthetic input detects gaps causally and preserves blank units."""
    synth_input = TASK_DIR / "synthetic_inputs" / "synthetic-unsorted-with-gaps.csv"
    out_csv = tmp_path / "synth-clean.csv"
    gap_csv = tmp_path / "synth-gaps.csv"

    summary = run_pipeline(
        input_path=synth_input,
        output_path=out_csv,
        gap_report_path=gap_csv,
    )

    assert summary.input_rows == 6
    assert summary.output_rows == 6
    assert summary.sku_count == 2
    assert summary.gap_events == 3
    assert summary.total_missing_days == 5
    assert summary.missing_units_count == 1

    with out_csv.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))

    # Blank units on 2026-03-02 for SYNTH-SKU-02 must NOT be silently replaced.
    sku2_mar02 = next(
        r for r in rows if r["sku"] == "SYNTH-SKU-02" and r["date"] == "2026-03-02"
    )
    assert sku2_mar02["units"] == ""
    assert sku2_mar02["gap_detected"] == "False"
    assert sku2_mar02["gap_days"] == "0"

    with gap_csv.open("r", encoding="utf-8", newline="") as handle:
        gaps = list(csv.DictReader(handle))

    assert gaps == [
        {
            "sku": "SYNTH-SKU-01",
            "prev_date": "2026-03-01",
            "current_date": "2026-03-04",
            "days_since_prev": "3",
            "gap_days": "2",
        },
        {
            "sku": "SYNTH-SKU-01",
            "prev_date": "2026-03-04",
            "current_date": "2026-03-06",
            "days_since_prev": "2",
            "gap_days": "1",
        },
        {
            "sku": "SYNTH-SKU-02",
            "prev_date": "2026-03-02",
            "current_date": "2026-03-05",
            "days_since_prev": "3",
            "gap_days": "2",
        },
    ]


def test_t05_causal_invariance_no_future_leakage() -> None:
    """T05: Appending or altering future observations never changes earlier rows' outputs."""
    synth_input = TASK_DIR / "synthetic_inputs" / "synthetic-unsorted-with-gaps.csv"
    records, mu, mp = load_and_validate_csv(synth_input)
    baseline_clean, _, _ = prepare_clean_series(records, 1, mu, mp)

    # Filter out future dates after 2026-03-04 and re-run.
    truncated_records = [r for r in records if r.date_str <= "2026-03-04"]
    truncated_clean, _, _ = prepare_clean_series(truncated_records, 1, 0, 0)

    baseline_prefix = [
        r.to_csv_row() for r in baseline_clean if r.date_str <= "2026-03-04"
    ]
    truncated_rows = [r.to_csv_row() for r in truncated_clean]
    assert baseline_prefix == truncated_rows
