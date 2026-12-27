# M1 Cleaning & Reconciliation Log

**Pipeline:** `python -m src.clean_orders` ([clean_orders.py](file:///c:/Users/tusha/Downloads/Tushar%20Accio%20Project/india-ai-open-zippto-night-owl/src/clean_orders.py))  
**Source (Read-Only):** `../orders.csv`, `../stores.csv`, `../riders.csv`, `../customers.csv`  
**Outputs (Gitignored):** `data/cleaned/orders_cleaned.parquet`, `data/cleaned/orders_delivered.parquet`, `data/cleaned/orders_refunded.parquet`, `data/cleaned/reconciliation.json`

---

## 1. Row-Level Reconciliation (Before & After)

| Stage | Count | Delta | Notes |
| :--- | ---: | ---: | :--- |
| Raw `orders.csv` rows | **340,249** | — | 16 weeks (`2026-08-03` to `2026-11-23` IST across all statuses) |
| Raw test rows (`is_test = True`) | 917 | -917 | `order_id` starts with `T`, `customer_id = C_TEST_QA` (`900` unique IDs + `17` duplicate test rows) |
| Non-test rows | 339,332 | — | 100% match `customers.csv` (`0` orphan `customer_id`s) |
| Non-test duplicate `order_id` rows removed | 3,685 | -3,685 | Total raw duplicate `order_id` rows = `3,702` (`1,133` exact full-row + `2,569` cross-system `app`/`legacy_pos`) |
| **Cleaned unique orders (`orders_cleaned.parquet`)** | **335,647** | — | Unique on `order_id`, all timestamps IST, all cities canonical |
| ↳ `DELIVERED` (`orders_delivered.parquet`) | **316,981** | — | `2026-08-03 06:00:31` to `2026-11-22 23:59:33` IST; `0` null `delivered_minutes` |
| ↳ `REFUNDED` (`orders_refunded.parquet`) | **10,005** | — | Every `order_id` is `<base_order_id>-R`; 100% link to a cleaned `DELIVERED` order |
| ↳ `CANCELLED` | **8,661** | — | Excluded from delivered analyses |

---

## 2. Every Data Quality Issue, Rows Affected & Fix

### A. Mixed UTC & IST Timestamps (`102,224` raw UTC rows) — Why Midnight Matters
- **Issue:** `app` (`238,025` raw rows) logs timestamps in naive IST (`YYYY-MM-DD HH:MM:SS`), whereas `legacy_pos` (`102,224` raw rows) logs timestamps in UTC ISO-8601 (`YYYY-MM-DDTHH:MM:SSZ`).
- **Why it matters for `00:00–04:00 IST`:** IST is `UTC + 05:30`. Without converting `legacy_pos` to `Asia/Kolkata`, late-night orders placed at `00:00–03:59 IST` appear as `18:30–22:29 UTC` on the **previous calendar day** (getting misclassified as daytime orders and shifting launch-night boundaries), while `05:30–09:29 IST` morning orders appear as `00:00–03:59 UTC` (falsely inflating the midnight window).
- **Fix:** Parsed `legacy_pos` timestamps as UTC and converted to tz-naive IST (`0` `NaT` failures). Verified `0` raw and `0` cleaned rows fall on the exact `04:00:00 IST` boundary.

### B. Duplicate Order Rows (`3,702` total raw duplicates; `3,685` non-test duplicates)
- **Issue:** `1,133` exact full-row duplicates plus `2,569` cross-system duplicates sharing the same `order_id` logged by both `app` and `legacy_pos` (differing only in `source_system`, raw UTC vs. IST representation, and/or city spelling).
- **Fix:** Normalized city and IST timestamp first, verified `0` duplicate `order_id` groups differ on any substantive column, and deduplicated deterministically on `order_id`.

### C. Test Orders (`917` raw rows / `900` unique IDs)
- **Issue:** `is_test = True` rows (`886` `DELIVERED`, `31` `CANCELLED`, `0` `REFUNDED`) use `order_id` prefix `T0...` and synthetic `customer_id = 'C_TEST_QA'`.
- **Fix:** Excluded all `is_test = True` rows prior to analytical tables.

### D. City Naming Inconsistencies (`13` raw variants → `4` canonical cities)
- **Fix:** Applied `str.strip().str.lower()` + canonical mapping and validated `0` mismatches against `stores.csv` and `riders.csv`.

| Canonical City | Raw Variants & Raw Row Counts | Raw Total | Cleaned Total (All Statuses) | Cleaned Delivered |
| :--- | :--- | ---: | ---: | ---: |
| **Bengaluru** | `'Bengaluru'` (`80,300`), `'bengaluru '` (`11,624` trailing space), `'Bangalore'` (`11,578`), `'BLR'` (`11,501`) | **115,003** | **113,433** | **107,135** |
| **Mumbai** | `'Mumbai'` (`72,839`), `'Bombay'` (`15,687`), `'mumbai'` (`15,577`) | **104,103** | **102,716** | **97,030** |
| **Gurugram** | `'Gurugram'` (`42,640`), `'Gurgaon'` (`9,228`), `'gurugram'` (`9,088`) | **60,956** | **60,086** | **56,772** |
| **Hyderabad** | `'Hyderabad'` (`42,111`), `'hyderabad '` (`9,041` trailing space), `'Hyd'` (`9,035`) | **60,187** | **59,412** | **56,044** |
| **Total** | **13 raw strings** | **340,249** | **335,647** | **316,981** |

### E. Refunds as Separate Negative Rows (`10,128` raw / `10,005` cleaned)
- **Issue:** `REFUNDED` rows carry negative `gmv` (`discount = 0`, `delivery_fee = 0`, `delivered_minutes = NaN`), `order_id` formatted as `<base_order_id>-R`, and `created_at_ist` reflecting the **refund-processing timestamp** (`2,946` night orders were refunded during day hours; `1,357` day orders during night hours; `33` pre-launch orders post-launch). Only `66 / 10,005` equal `-orig_gmv` (most are partial refunds).
- **Fix:** Preserved `REFUNDED` rows in `orders_refunded.parquet` with `base_order_id` extracted, verified `10,005 / 10,005` match a cleaned `DELIVERED` order, and joined via `base_order_id` in [01_schema_views.sql](file:///c:/Users/tusha/Downloads/Tushar%20Accio%20Project/india-ai-open-zippto-night-owl/sql/01_schema_views.sql) so Net GMV and refund rates inherit the parent order's time window and launch cohort.
