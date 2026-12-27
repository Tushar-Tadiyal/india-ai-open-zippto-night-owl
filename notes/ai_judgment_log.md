# M7 AI Judgment Log — Where AI Helped, How We Verified It & Where AI Was Wrong

---

## 1. Where AI Accelerated Work
- **Systematic Raw Data Audit:** Rapidly profiled `340,249` rows across all 6 data files, surfacing trailing whitespace in `'bengaluru '` (`11,624` rows) and `'hyderabad '` (`9,041` rows), `2,569` cross-system `app` vs. `legacy_pos` duplicate pairs, and UTC vs. IST timezone splits (`102,224` UTC rows).
- **Single-Source-of-Truth DuckDB SQL Architecture:** Structured `sql/01`–`05` with a `generate_series` store-night calendar spine (`896` store-nights) and SciPy statistical pipeline (`ab_stats.json` with SRM, A/A balance, Welch 95% CIs, and weekly novelty regression) driving both `answers_table.md` and `app.py`.
- **Boardroom UX & Accessibility Polish:** Translated technical metrics into plain business language, built Light/Dark theme-adaptive CSS, Indian `K/L/Cr` vs. `Exact` formatting, and automated browser QA across all 4 dashboard tabs.

---

## 2. How AI Outputs Were Checked & Verified
- **Independent Python vs. SQL Cross-Checks & `pytest`:** Built [test_cleaning.py](file:///c:/Users/tusha/Downloads/Tushar%20Accio%20Project/india-ai-open-zippto-night-owl/tests/test_cleaning.py) asserting exact reconciliation counts (`340,249` raw → `335,647` unique non-test orders → `316,981` delivered + `10,005` refunded + `8,661` cancelled), canonical city alignment with `stores.csv` and `riders.csv`, and zero rows on the `04:00:00 IST` boundary.
- **Zero-NaN KPI Assertions:** `src/run_duckdb.py` asserts zero `NaN` values across all 21 DuckDB views before saving results.
- **Automated Browser QA (`http://localhost:8501`):** Verified live rendering across `1440×900` Light and Dark themes, Compact vs. Exact toggles, chart legend positioning, and HTML table alignment.

---

## 3. Where AI Was Wrong & How It Was Caught

### Primary Analytical Error: Refund Linkage & Timestamp Attribution
- **Initial AI Assumption:** When reading `questions.md` (*"Refunds are separate negative rows linked by `order_id`"*), the initial check assumed `REFUNDED` rows shared the exact same `order_id` string as `DELIVERED` rows and could be filtered directly by their own `created_at_ist` timestamp.
- **Why That Was Wrong:** Profiling `orders.csv` revealed `0` `order_id`s with multiple statuses because `REFUNDED` rows append `-R` (`O0306630-R`), and their `created_at_ist` is the **refund-processing timestamp**, not the original order timestamp. Grouping refunds by their own timestamp yielded **0%** night refund rate (because `2,946` night orders were refunded during day hours and `1,357` day orders during night hours, plus `33` pre-launch orders refunded post-launch).
- **The Fix:** Extracted `base_order_id` (`order_id` minus `-R`) in `clean_orders.py`, verified `10,005 / 10,005` join 1-to-1 to `orders_delivered`, and enforced parent-order attribution in `sql/01_schema_views.sql` (`orders_refunded_attributed`), surfacing the true **2.72% Night** vs. **1.81% Day** refund rate.

### Secondary Engineering & UI Mistakes Caught During Verification
- **Store-Night Spine Upper Bound:** Using `MAX(order_date_ist)` from `orders_cleaned` (`2026-11-23` due to a late refund timestamp) would have created 57 nights instead of the true **56** delivered nights (`2026-09-28` to `2026-11-22`). Fixed by bounding `generate_series` to `orders_delivered`.
- **Dashboard Print/PDF & Layout Defects:** Initial `st.dataframe` canvas tables clipped `Var CM / Night Ord` and misaligned cells in PDF exports, and a 6-column KPI grid clipped the 6th card next to the menu. Caught via PDF review and live browser inspection, and fixed by replacing `st.dataframe` with semantic HTML tables (`render_html_table`) and a 3×2 CSS grid.
