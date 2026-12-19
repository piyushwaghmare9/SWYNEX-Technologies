# Initial Work File: Input Assumptions & Constraints (Task 01)

**Project:** Simulated Demand Forecasting — Prepare Time Series  
**Created Before Transformation:** Yes (recorded prior to generating `outputs/clean-series.csv`)  
**Primary Input:** `practice-data.csv` (160 records, 4 fields, fictional/synthetic practice data)  
**Data Dictionary:** `data-dictionary.csv`

---

## 1. Input Schema & Field Definitions

From `data-dictionary.csv`:

| Field | Example | Meaning / Unit | Preservation Rule |
|---|---|---|---|
| `date` | `2026-01-01` | ISO-8601 calendar date (`YYYY-MM-DD`) | Parse strictly as `YYYY-MM-DD`; format output as ISO `YYYY-MM-DD`. |
| `sku` | `SKU-01` | Synthetic identifier; preserve as text | Read and write strictly as string (no numeric coercion or whitespace stripping ambiguity). |
| `units` | `21` | Units sold/demanded; fictional practice value | Non-negative integer (`>= 0`). Missing values (`""`) must **not** be silently replaced. |
| `promotion` | `0` | Promotion indicator (`0` or `1`); fictional practice value | Binary integer (`0` or `1`). Missing values (`""`) must **not** be silently replaced. |

---

## 2. Documented Assumptions & Constraints

1. **Synthetic / Fictional Scope:** All data in `practice-data.csv` and `synthetic_inputs/` is strictly synthetic/fictional practice data. No credentials, PII, or production systems are used.
2. **Required Columns:** Input CSV must be non-empty (must exist, contain a header row with at least `date`, `sku`, `units`, `promotion`, and contain at least 1 data row).
3. **Key Integrity:** `date` and `sku` must be non-empty on every row, and `(sku, date)` pairs must be unique (no duplicate timestamps per SKU).
4. **Value Constraints:**
   - `date` must match `YYYY-MM-DD` and represent a valid calendar date.
   - `units`, when non-empty, must parse as an integer `>= 0`.
   - `promotion`, when non-empty, must be `"0"` or `"1"`.
   - Empty `units` or `promotion` cells are **preserved as empty (`""`)** and counted/reported in execution logs — never silently filled with `0`, mean, forward-fill, or backward-fill.
5. **Sorting Specification:** Output records are sorted chronologically per SKU by `(sku, date)` in ascending order (`sku` lexicographical, `date` chronological).
6. **Expected Cadence & Causal Gap Detection (No Future Values):**
   - Expected sampling cadence per SKU is **daily (1 calendar day)**.
   - Gap detection is strictly **causal (backward-looking only)**:
     - For the first observed record of each SKU, there is no prior observation (`prev_date = ""`, `days_since_prev = ""`, `gap_detected = False`, `gap_days = 0`).
     - For every subsequent record $t_i$ of that SKU, only the immediately preceding observed date $t_{i-1}$ (`prev_date`) is used:
       - `days_since_prev = (t_i - t_{i-1}).days`
       - `gap_detected = days_since_prev > 1`
       - `gap_days = max(0, days_since_prev - 1)`
   - **No lookahead / no future leakage:** A record's gap status never inspects $t_{i+1}$, global `max(date)` across SKUs, or future values. In `practice-data.csv`, `SKU-01` has 54 rows ending `2026-02-23`, whereas `SKU-02` and `SKU-03` have 53 rows ending `2026-02-22`; `SKU-02` and `SKU-03` are intentionally **not** padded to `2026-02-23`, because doing so would leak future/cross-SKU horizon information.
