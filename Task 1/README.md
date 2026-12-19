# Task 01 — Prepare Time Series (Simulated Demand Forecasting)

## 1. Overview
This submission prepares a demand-forecasting time series from fictional practice data (`practice-data.csv`) by:
1. Validating schema and documented field constraints without silently replacing missing values.
2. Sorting records chronologically per SKU (`(sku, date)` ascending, preserving `sku` as text).
3. Detecting daily cadence gaps **strictly causally** — using only each SKU's immediately preceding observed date (`prev_date`), with zero lookahead into future observations or other SKUs.

> **Data Notice:** All supplied and generated datasets (`practice-data.csv` and `synthetic_inputs/*.csv`) are synthetic/fictional practice data containing no credentials, PII, or production records.

---

## 2. Repository / Directory Structure

| Path | Role |
|---|---|
| `practice-data.csv` | Original supplied practice input (160 records, 4 fields; preserved unmodified) |
| `data-dictionary.csv` | Original supplied schema & units reference (preserved unmodified) |
| `validation-template.csv` | Original supplied validation template (preserved unmodified) |
| `ASSUMPTIONS.md` | Initial work file documenting input schema, constraints, and causal assumptions prior to transformation |
| `prepare_time_series.py` | Reproducible Python CLI pipeline (`load_and_validate_csv` -> `prepare_clean_series` -> outputs) |
| `outputs/clean-series.csv` | **Primary deliverable (`Clean series`)** generated from `practice-data.csv` (160 rows sorted by `(sku, date)`) |
| `outputs/gap-report.csv` | Causal gap events detected in `practice-data.csv` (0 gap events) |
| `synthetic_inputs/` | Clearly labeled synthetic inputs for gap detection, empty-input, and constraint-violation testing |
| `outputs/clean-series-synthetic-gaps.csv` | Clean series output from `synthetic_inputs/synthetic-unsorted-with-gaps.csv` |
| `outputs/gap-report-synthetic-gaps.csv` | Gap report demonstrating causal detection of 3 gap events (5 missing days) |
| `tests/test_prepare_time_series.py` | Automated `pytest` suite (`T01`–`T05`) |
| `validation-results.csv` | Completed validation table (expected, observed, pass/fail, evidence) |
| `outputs/validation-evidence.log` | Captured stdout/stderr log from running the pipeline and `pytest` suite |

---

## 3. Tools & Setup (Reproducibility)

- **Runtime:** Python 3.12.10 (standard library only for `prepare_time_series.py`: `argparse`, `csv`, `dataclasses`, `datetime`, `pathlib`, `typing`).
- **Testing:** `pytest` 9.1.1.
- **Reproduce from `Task 1/`:**
  ```powershell
  python prepare_time_series.py --input practice-data.csv --output outputs/clean-series.csv --gap-report outputs/gap-report.csv
  python prepare_time_series.py --input synthetic_inputs/synthetic-unsorted-with-gaps.csv --output outputs/clean-series-synthetic-gaps.csv --gap-report outputs/gap-report-synthetic-gaps.csv
  python -m pytest -v tests/test_prepare_time_series.py
  ```

---

## 4. Original-to-Output Workflow

```text
[practice-data.csv] (160 rows sorted by date, sku)
        │
        ▼
1. Schema & Constraint Validation (load_and_validate_csv)
   - Verify non-empty file and required columns: date, sku, units, promotion
   - Parse date strictly as ISO YYYY-MM-DD; preserve sku as non-empty text
   - Enforce unique (sku, date) pairs, units >= 0 (if present), promotion in {0,1} (if present)
   - Preserve blank units/promotion verbatim (no silent imputation)
        │
        ▼
2. Causal Sort & Gap Detection (prepare_clean_series)
   - Sort ascending by (sku, date)
   - Track only last_seen_by_sku[sku] (no future rows, no cross-SKU max date)
   - Compute prev_date, days_since_prev, gap_detected = (days_since_prev > 1), gap_days
        │
        ▼
[outputs/clean-series.csv] + [outputs/gap-report.csv]
```

### Summary of Changes from Original Input
- **Original (`practice-data.csv`):** 160 rows ordered by `(date, sku)`, spanning `2026-01-01` to `2026-02-23` (`SKU-01`: 54 rows ending `2026-02-23`; `SKU-02`: 53 rows ending `2026-02-22`; `SKU-03`: 53 rows ending `2026-02-22`).
- **Prepared (`outputs/clean-series.csv`):** All 160 rows preserved verbatim for `date`, `sku`, `units`, `promotion`, reordered by `(sku, date)`, and enriched with causal metadata (`prev_date`, `days_since_prev`, `gap_detected`, `gap_days`).
- **Causal No-Lookahead Detail:** `SKU-02` and `SKU-03` are intentionally **not** extended to `2026-02-23`, because using `SKU-01`'s `2026-02-23` date to flag or pad trailing dates on other SKUs would leak future/cross-series information.

---

## 5. Assumptions & Limitations

### Documented Assumptions
- Detailed in [ASSUMPTIONS.md](ASSUMPTIONS.md): daily calendar cadence (`1` day), unique `(sku, date)` key, ISO `YYYY-MM-DD` date format, `sku` as text, `units >= 0` when present, `promotion in {0, 1}` when present, and blank values preserved rather than imputed.

### Limitations
1. **Trailing gaps before the next observation:** Because gap detection is strictly causal (no future values), a missing day is detected only when the *next* observation for that SKU arrives; a SKU that simply stops reporting after its last observed date cannot be flagged as a gap without assuming a global future cutoff date.
2. **Fixed calendar-day cadence:** The pipeline defaults to a 1-day cadence (`--cadence-days 1`). Weekly, business-day, or store-holiday calendars would require passing `--cadence-days` or a holiday calendar.
3. **Practice dataset has zero internal gaps:** `practice-data.csv` happens to have contiguous daily dates within each SKU (`gap_events=0`), so actual gap-flagging behavior is demonstrated and verified using `synthetic_inputs/synthetic-unsorted-with-gaps.csv`.

---

## 6. Validation Evidence

All 5 automated test cases in `tests/test_prepare_time_series.py` passed (`5 passed in 0.04s` in `outputs/validation-evidence.log`), and results are recorded in [validation-results.csv](validation-results.csv):

- **T01 (Normal input — `practice-data.csv`):** Expected 160 rows sorted by `(sku, date)`, 0 gaps, text SKUs preserved -> Observed 160 rows, 3 SKUs, 0 gaps, 0 silent imputations -> **PASS**.
- **T02 (Missing or empty input):** Expected `TimeSeriesValidationError` for missing path and `synthetic-empty-header-only.csv` -> Observed exact errors raised -> **PASS**.
- **T03 (Constraint violations):** Expected `TimeSeriesValidationError` for negative `units` and duplicate `(sku, date)` -> Observed exact errors raised -> **PASS**.
- **T04 (Synthetic gaps & missing-value preservation):** Expected 3 causal gap events (5 missing days) and preserved blank `units` on `SYNTH-SKU-02` `2026-03-02` -> Observed exact match in `outputs/clean-series-synthetic-gaps.csv` & `outputs/gap-report-synthetic-gaps.csv` -> **PASS**.
- **T05 (Causal invariance / no future leakage):** Expected identical prefix outputs when future observations after `2026-03-04` are removed -> Observed identical rows -> **PASS**.
