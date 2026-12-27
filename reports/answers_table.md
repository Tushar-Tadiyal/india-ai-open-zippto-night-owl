# Zippto Night Owl — Answers Table (Q1–Q12)

All queries run against the single-source-of-truth DuckDB views defined in [01_schema_views.sql](file:///c:/Users/tusha/Downloads/Tushar%20Accio%20Project/india-ai-open-zippto-night-owl/sql/01_schema_views.sql) through [05_case_questions.sql](file:///c:/Users/tusha/Downloads/Tushar%20Accio%20Project/india-ai-open-zippto-night-owl/sql/05_case_questions.sql) via `python -m src.run_duckdb`.

- **Night window:** `00:00–04:00 IST` (`order_hour_ist IN (0, 1, 2, 3)`)
- **Since launch:** `created_at_ist >= 2026-09-28 00:00:00 IST` (Weeks 9–16, `56` nights across `16` night-enabled stores = `896` store-nights; `0` zero-order store-nights observed)
- **Refund attribution:** Every `REFUNDED` row (`<order_id>-R`) is joined to its parent `DELIVERED` order via `base_order_id` so net GMV and refund rates reflect the original order's window and launch cohort.

---

## Summary Table

| # | Question | Answer |
| :-: | :--- | :--- |
| **1** | Delivered orders after cleaning (all 16 weeks) | **316,981** |
| **2** | Net GMV (GMV minus refunds) by city since launch & rank | **1. Bengaluru:** ₹32,123,771.74 \| **2. Mumbai:** ₹29,164,027.49 \| **3. Gurugram:** ₹17,017,372.66 \| **4. Hyderabad:** ₹16,815,852.52 |
| **3** | Share of orders since launch that are night orders (%) | **16.89%** (`16.8904%`, `29,343 / 173,726`) |
| **4** | Average order value (GMV) of night and day orders since launch | **Night:** ₹475.08 \| **Day:** ₹575.30 |
| **5** | On-time % (`delivered_minutes <= promised_minutes`) since launch | **Night:** 80.31% (`80.3122%`) \| **Day:** 66.58% (`66.5840%`) |
| **6** | Contribution margin per order since launch (incl. night store cost) | **Night:** **-₹21.52** (`₹113.71 - ₹58.00 - ₹7.00 - ₹70.23`) \| **Day:** **+₹97.17** (`₹138.99 - ₹34.81 - ₹7.00 - ₹0.00`) |
| **7** | City with most negative contribution margin per night order | **Hyderabad** (**-₹52.14**/order; Gurugram -₹50.65, Mumbai -₹9.41, Bengaluru -₹1.77) |
| **8** | Night repeat rate (% of night customers with ≥ 2 night orders since launch) | **85.72%** (`85.7159%`, `7,687 / 8,968`) |
| **9** | Refund rate (`|refunded GMV| / GMV`) for night and day orders since launch | **Night:** 2.72% (`2.7188%`) \| **Day:** 1.81% (`1.8104%`) |
| **10** | Duplicate order rows removed | **3,702** total raw `order_id` duplicates (`3,685` non-test duplicates + `17` test duplicates) |
| **11** | Raw rows stamped in UTC | **102,224** (`source_system = 'legacy_pos'`) |
| **12** | Experiment: night orders per assigned user & % lift (`free_delivery` vs. `control`) | **free_delivery:** `0.746706` (`15,754 / 21,098`) \| **control:** `0.650129` (`13,589 / 20,902`) \| **Lift:** **+14.86%** (`+14.8550%`) |

---

## Detailed Results & DuckDB Queries

### Q1. Delivered orders after cleaning (all 16 weeks)
- **Result:** `316,981`
```sql
SELECT COUNT(*) AS delivered_orders
FROM orders_delivered;
```

### Q2. Net GMV by city since launch (ranked)
| Rank | City | Delivered Orders | Gross GMV (₹) | Refunded GMV (₹) | Net GMV (₹) |
| :-: | :--- | ---: | ---: | ---: | ---: |
| 1 | Bengaluru | 58,749 | 32,768,928.70 | 645,156.96 | **32,123,771.74** |
| 2 | Mumbai | 53,326 | 29,750,190.00 | 586,162.51 | **29,164,027.49** |
| 3 | Gurugram | 31,009 | 17,351,666.92 | 334,294.26 | **17,017,372.66** |
| 4 | Hyderabad | 30,642 | 17,133,019.82 | 317,167.30 | **16,815,852.52** |

```sql
SELECT
    RANK() OVER (ORDER BY SUM(net_gmv) DESC) AS rank,
    city,
    COUNT(*) AS orders,
    ROUND(SUM(gmv), 2) AS gross_gmv_inr,
    ROUND(SUM(abs_refund_gmv), 2) AS refunded_gmv_inr,
    ROUND(SUM(net_gmv), 2) AS net_gmv_inr
FROM order_economics
WHERE since_launch = TRUE
GROUP BY city
ORDER BY rank;
```

### Q3. Night share of orders since launch (%)
- **Result:** `16.8904%` (`29,343` night / `173,726` total)
```sql
SELECT
    COUNT(*) AS total_orders_since_launch,
    SUM(CASE WHEN order_window = 'Night' THEN 1 ELSE 0 END) AS night_orders_since_launch,
    ROUND(100.0 * SUM(CASE WHEN order_window = 'Night' THEN 1 ELSE 0 END) / COUNT(*), 4) AS night_share_pct
FROM orders_delivered
WHERE since_launch = TRUE;
```

### Q4. Average order value (GMV) — Night vs. Day since launch
- **Night:** `₹475.08` (`29,343` orders) | **Day:** `₹575.30` (`144,383` orders)
```sql
SELECT
    order_window,
    COUNT(*) AS orders,
    ROUND(AVG(gmv), 2) AS aov_gmv_inr
FROM order_economics
WHERE since_launch = TRUE
GROUP BY order_window
ORDER BY order_window;
```

### Q5. On-time % (`delivered_minutes <= promised_minutes`) — Night vs. Day since launch
- **Night:** `80.3122%` | **Day:** `66.5840%`
```sql
SELECT
    order_window,
    COUNT(*) AS orders,
    ROUND(100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END), 4) AS on_time_pct
FROM order_economics
WHERE since_launch = TRUE
GROUP BY order_window
ORDER BY order_window;
```

### Q6. Contribution margin per order — Night vs. Day since launch
| Window | Orders | Net Rev / Order (₹) | Rider Cost / Order (₹) | Packaging / Order (₹) | Night Store Cost / Order (₹) | CM / Order (₹) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| Day | 144,383 | 138.99 | 34.81 | 7.00 | 0.00 | **+97.17** |
| Night | 29,343 | 113.71 | 58.00 | 7.00 | 70.23 | **-21.52** |

```sql
SELECT
    order_window,
    orders,
    ROUND(net_revenue_per_order, 2) AS net_revenue_per_order_inr,
    ROUND(rider_cost_per_order, 2) AS rider_cost_per_order_inr,
    ROUND(packaging_cost_per_order, 2) AS packaging_cost_per_order_inr,
    ROUND(night_store_cost_per_order, 2) AS night_store_cost_per_order_inr,
    ROUND(cm_per_order, 2) AS cm_per_order_inr
FROM v_unit_economics_window_since_launch
ORDER BY order_window;
```

### Q7. City with most negative contribution margin per night order
| City | Night Orders | Store-Nights | Zero-Order Nights | Net Rev/Ord (₹) | Rider/Ord (₹) | Pkg/Ord (₹) | Store Cost/Ord (₹) | CM/Night Order (₹) | Total Night CM (₹) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Hyderabad** | 5,061 | 224 | 0 | 114.65 | 58.00 | 7.00 | 101.80 | **-52.14** | -263,896.17 |
| Gurugram | 5,239 | 224 | 0 | 112.68 | 58.00 | 7.00 | 98.34 | -50.65 | -265,379.95 |
| Mumbai | 8,973 | 224 | 0 | 113.01 | 58.00 | 7.00 | 57.42 | -9.41 | -84,421.58 |
| Bengaluru | 10,070 | 224 | 0 | 114.39 | 58.00 | 7.00 | 51.16 | -1.77 | -17,815.72 |

```sql
SELECT
    city,
    orders AS night_orders,
    store_nights,
    zero_order_store_nights,
    ROUND(net_revenue_per_order, 2) AS net_revenue_per_order_inr,
    ROUND(rider_cost_per_order, 2) AS rider_cost_per_order_inr,
    ROUND(packaging_cost_per_order, 2) AS packaging_cost_per_order_inr,
    ROUND(night_store_cost_per_order, 2) AS night_store_cost_per_order_inr,
    ROUND(cm_per_order, 2) AS cm_per_night_order_inr,
    ROUND(total_contribution_margin, 2) AS total_night_cm_inr
FROM v_unit_economics_city_window_since_launch
WHERE order_window = 'Night'
ORDER BY cm_per_order ASC;
```

### Q8. Night repeat rate since launch
- **Result:** `85.7159%` (`7,687` repeat customers out of `8,968` customers with ≥ 1 night order)
```sql
WITH cust_night AS (
    SELECT customer_id, COUNT(*) AS night_orders
    FROM orders_delivered
    WHERE since_launch = TRUE AND order_window = 'Night'
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS night_customers_1plus,
    SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS night_customers_2plus,
    ROUND(100.0 * SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) / COUNT(*), 4) AS night_repeat_rate_pct
FROM cust_night;
```

### Q9. Refund rate (`|refunded GMV| / GMV`) — Night vs. Day since launch
- **Night:** `2.7188%` (`₹378,998.28 / ₹13,940,154.26`) | **Day:** `1.8104%` (`₹1,503,782.75 / ₹83,063,651.18`)
```sql
SELECT
    order_window,
    ROUND(gross_gmv, 2) AS gross_gmv_inr,
    ROUND(refunded_gmv, 2) AS refunded_gmv_inr,
    ROUND(100.0 * refund_rate, 4) AS refund_rate_pct
FROM v_unit_economics_window_since_launch
ORDER BY order_window;
```

### Q10 & Q11. Duplicate order rows removed & raw UTC rows
- **Q10 (Duplicate rows removed):** `3,702` total duplicate `order_id` rows across raw `orders.csv` (`1,133` exact full-row duplicates + `2,569` cross-system `app`/`legacy_pos` duplicates; composed of `3,685` non-test duplicates and `17` test duplicates).
- **Q11 (Raw UTC rows):** `102,224` raw rows (`source_system = 'legacy_pos'`, ISO-8601 UTC ending in `Z`).
```sql
WITH raw_orders AS (
    SELECT * FROM read_csv_auto('../orders.csv', header = TRUE, sample_size = -1)
)
SELECT
    COUNT(*) AS raw_rows,
    COUNT(DISTINCT order_id) AS unique_raw_order_ids,
    COUNT(*) - COUNT(DISTINCT order_id) AS total_duplicate_order_rows,
    SUM(CASE WHEN is_test THEN 1 ELSE 0 END) AS test_rows_raw,
    SUM(CASE WHEN NOT is_test THEN 1 ELSE 0 END)
        - COUNT(DISTINCT CASE WHEN NOT is_test THEN order_id END) AS non_test_duplicate_rows,
    SUM(CASE WHEN source_system = 'legacy_pos' THEN 1 ELSE 0 END) AS raw_utc_rows
FROM raw_orders;
```

### Q12. A/B Experiment — Night orders per assigned user & % lift
- **`free_delivery`:** `0.746706` (`15,754 / 21,098` users)
- **`control`:** `0.650129` (`13,589 / 20,902` users)
- **Lift:** **`+14.8550%`** (Welch $t = 6.39$, $p = 1.66 \times 10^{-10}$; however, variable CM/night order fell from ₹61.99 to ₹37.26, reducing total night variable CM by -₹255,349, $p = 5.50 \times 10^{-48}$).
```sql
SELECT * FROM v_q12_experiment_lift;
```
