"""Causal time-series preparation pipeline for Task 01 (Prepare time series).

Reads a demand-forecasting CSV with fields (date, sku, units, promotion),
validates documented schema and value constraints without silently replacing
missing values, sorts records by (sku, date), and detects calendar-day gaps
strictly causally (using only each SKU's immediately preceding observation).
"""

from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

REQUIRED_FIELDS: Tuple[str, ...] = ("date", "sku", "units", "promotion")
CLEAN_SERIES_FIELDS: Tuple[str, ...] = (
    "date",
    "sku",
    "units",
    "promotion",
    "prev_date",
    "days_since_prev",
    "gap_detected",
    "gap_days",
)
GAP_REPORT_FIELDS: Tuple[str, ...] = (
    "sku",
    "prev_date",
    "current_date",
    "days_since_prev",
    "gap_days",
)


class TimeSeriesValidationError(ValueError):
    """Raised when input files or records violate documented constraints."""


@dataclass(frozen=True)
class RawRecord:
    """Validated input record preserving missing numeric/flag values as empty strings."""

    parsed_date: date
    date_str: str
    sku: str
    units: str
    promotion: str


@dataclass(frozen=True)
class CleanRecord:
    """Prepared output record with causal gap-detection metadata."""

    date_str: str
    sku: str
    units: str
    promotion: str
    prev_date: str
    days_since_prev: str
    gap_detected: bool
    gap_days: int

    def to_csv_row(self) -> Dict[str, str]:
        return {
            "date": self.date_str,
            "sku": self.sku,
            "units": self.units,
            "promotion": self.promotion,
            "prev_date": self.prev_date,
            "days_since_prev": self.days_since_prev,
            "gap_detected": "True" if self.gap_detected else "False",
            "gap_days": str(self.gap_days),
        }


@dataclass(frozen=True)
class GapEvent:
    """Detected gap between two consecutive observed dates for a single SKU."""

    sku: str
    prev_date: str
    current_date: str
    days_since_prev: int
    gap_days: int

    def to_csv_row(self) -> Dict[str, str]:
        return {
            "sku": self.sku,
            "prev_date": self.prev_date,
            "current_date": self.current_date,
            "days_since_prev": str(self.days_since_prev),
            "gap_days": str(self.gap_days),
        }


@dataclass(frozen=True)
class PipelineSummary:
    """Execution metrics for reporting and validation evidence."""

    input_rows: int
    output_rows: int
    sku_count: int
    gap_events: int
    total_missing_days: int
    missing_units_count: int
    missing_promotion_count: int


def _parse_iso_date(raw_date: str, row_num: int) -> date:
    if not raw_date or len(raw_date) != 10:
        raise TimeSeriesValidationError(
            f"Row {row_num}: invalid ISO date {raw_date!r}; expected YYYY-MM-DD."
        )
    try:
        return datetime.strptime(raw_date, "%Y-%m-%d").date()
    except ValueError as exc:
        raise TimeSeriesValidationError(
            f"Row {row_num}: invalid ISO date {raw_date!r}; expected YYYY-MM-DD."
        ) from exc


def _validate_units(raw_units: str, row_num: int) -> str:
    # Preserve blank values verbatim rather than silently imputing 0 or mean.
    if raw_units == "":
        return ""
    try:
        value = int(raw_units)
    except ValueError as exc:
        raise TimeSeriesValidationError(
            f"Row {row_num}: units {raw_units!r} must be a non-negative integer or blank."
        ) from exc
    if value < 0:
        raise TimeSeriesValidationError(
            f"Row {row_num}: units {value} violates constraint units >= 0."
        )
    return str(value)


def _validate_promotion(raw_promo: str, row_num: int) -> str:
    # Preserve blank values verbatim rather than silently imputing 0.
    if raw_promo == "":
        return ""
    if raw_promo not in ("0", "1"):
        raise TimeSeriesValidationError(
            f"Row {row_num}: promotion {raw_promo!r} violates constraint promotion in {{0, 1}}."
        )
    return raw_promo


def load_and_validate_csv(input_path: Path) -> Tuple[List[RawRecord], int, int]:
    """Load CSV, verify schema/constraints, and preserve blank units/promotions."""
    if not input_path.exists():
        raise TimeSeriesValidationError(f"Input file not found: {input_path}")
    if not input_path.is_file():
        raise TimeSeriesValidationError(f"Input path is not a file: {input_path}")

    with input_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise TimeSeriesValidationError(f"Input file is empty: {input_path}")

        missing_cols = [col for col in REQUIRED_FIELDS if col not in reader.fieldnames]
        if missing_cols:
            raise TimeSeriesValidationError(
                f"Missing required column(s): {', '.join(missing_cols)}"
            )

        records: List[RawRecord] = []
        seen_keys: set[Tuple[str, date]] = set()
        missing_units_count = 0
        missing_promotion_count = 0

        for idx, row in enumerate(reader, start=2):
            raw_date = (row.get("date") or "").strip()
            raw_sku = (row.get("sku") or "").strip()
            raw_units = (row.get("units") or "").strip()
            raw_promo = (row.get("promotion") or "").strip()

            if not raw_sku:
                raise TimeSeriesValidationError(f"Row {idx}: sku must be a non-empty string.")

            parsed_date = _parse_iso_date(raw_date, idx)
            key = (raw_sku, parsed_date)
            if key in seen_keys:
                raise TimeSeriesValidationError(
                    f"Row {idx}: duplicate (sku, date) key ({raw_sku!r}, {raw_date!r})."
                )
            seen_keys.add(key)

            units = _validate_units(raw_units, idx)
            promotion = _validate_promotion(raw_promo, idx)
            if units == "":
                missing_units_count += 1
            if promotion == "":
                missing_promotion_count += 1

            records.append(
                RawRecord(
                    parsed_date=parsed_date,
                    date_str=parsed_date.isoformat(),
                    sku=raw_sku,
                    units=units,
                    promotion=promotion,
                )
            )

    if not records:
        raise TimeSeriesValidationError(f"Input file contains header only (0 data rows): {input_path}")

    return records, missing_units_count, missing_promotion_count


def prepare_clean_series(
    records: Sequence[RawRecord],
    expected_cadence_days: int = 1,
    missing_units_count: int = 0,
    missing_promotion_count: int = 0,
) -> Tuple[List[CleanRecord], List[GapEvent], PipelineSummary]:
    """Sort records by (sku, date) and detect gaps strictly causally per SKU."""
    if expected_cadence_days < 1:
        raise TimeSeriesValidationError("expected_cadence_days must be >= 1.")

    sorted_records = sorted(records, key=lambda r: (r.sku, r.parsed_date))
    last_seen_by_sku: Dict[str, date] = {}
    clean_records: List[CleanRecord] = []
    gap_events: List[GapEvent] = []

    for rec in sorted_records:
        # Causal lookup: only inspect the immediately preceding observed date for this SKU.
        prev_date = last_seen_by_sku.get(rec.sku)
        if prev_date is None:
            prev_date_str = ""
            days_since_prev_str = ""
            gap_detected = False
            gap_days = 0
        else:
            delta_days = (rec.parsed_date - prev_date).days
            prev_date_str = prev_date.isoformat()
            days_since_prev_str = str(delta_days)
            gap_detected = delta_days > expected_cadence_days
            gap_days = max(0, delta_days - expected_cadence_days)
            if gap_detected:
                gap_events.append(
                    GapEvent(
                        sku=rec.sku,
                        prev_date=prev_date_str,
                        current_date=rec.date_str,
                        days_since_prev=delta_days,
                        gap_days=gap_days,
                    )
                )

        last_seen_by_sku[rec.sku] = rec.parsed_date
        clean_records.append(
            CleanRecord(
                date_str=rec.date_str,
                sku=rec.sku,
                units=rec.units,
                promotion=rec.promotion,
                prev_date=prev_date_str,
                days_since_prev=days_since_prev_str,
                gap_detected=gap_detected,
                gap_days=gap_days,
            )
        )

    summary = PipelineSummary(
        input_rows=len(records),
        output_rows=len(clean_records),
        sku_count=len(last_seen_by_sku),
        gap_events=len(gap_events),
        total_missing_days=sum(g.gap_days for g in gap_events),
        missing_units_count=missing_units_count,
        missing_promotion_count=missing_promotion_count,
    )
    return clean_records, gap_events, summary


def write_clean_series(output_path: Path, clean_records: Sequence[CleanRecord]) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CLEAN_SERIES_FIELDS)
        writer.writeheader()
        for rec in clean_records:
            writer.writerow(rec.to_csv_row())


def write_gap_report(gap_report_path: Path, gap_events: Sequence[GapEvent]) -> None:
    gap_report_path.parent.mkdir(parents=True, exist_ok=True)
    with gap_report_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=GAP_REPORT_FIELDS)
        writer.writeheader()
        for event in gap_events:
            writer.writerow(event.to_csv_row())


def run_pipeline(
    input_path: Path,
    output_path: Path,
    gap_report_path: Optional[Path] = None,
    expected_cadence_days: int = 1,
) -> PipelineSummary:
    """Execute end-to-end load, validate, sort, causal gap detection, and write."""
    records, missing_units, missing_promo = load_and_validate_csv(input_path)
    clean_records, gap_events, summary = prepare_clean_series(
        records,
        expected_cadence_days=expected_cadence_days,
        missing_units_count=missing_units,
        missing_promotion_count=missing_promo,
    )
    write_clean_series(output_path, clean_records)
    if gap_report_path is not None:
        write_gap_report(gap_report_path, gap_events)
    return summary


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Sort demand time series by SKU and date, and detect gaps without using future values."
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("practice-data.csv"),
        help="Path to input CSV (default: practice-data.csv)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("outputs/clean-series.csv"),
        help="Path to output clean series CSV (default: outputs/clean-series.csv)",
    )
    parser.add_argument(
        "--gap-report",
        type=Path,
        default=Path("outputs/gap-report.csv"),
        help="Path to output gap report CSV (default: outputs/gap-report.csv)",
    )
    parser.add_argument(
        "--cadence-days",
        type=int,
        default=1,
        help="Expected cadence in calendar days (default: 1)",
    )
    args = parser.parse_args(argv)

    summary = run_pipeline(
        input_path=args.input,
        output_path=args.output,
        gap_report_path=args.gap_report,
        expected_cadence_days=args.cadence_days,
    )
    print(
        f"Prepared clean series: input_rows={summary.input_rows}, "
        f"output_rows={summary.output_rows}, skus={summary.sku_count}, "
        f"gap_events={summary.gap_events}, total_missing_days={summary.total_missing_days}, "
        f"missing_units_preserved={summary.missing_units_count}, "
        f"missing_promotion_preserved={summary.missing_promotion_count}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
