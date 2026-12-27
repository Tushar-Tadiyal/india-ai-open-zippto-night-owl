-- 05_case_questions.sql
-- Exact queries for all 12 business questions in questions.md.

-- Q1: How many delivered orders are there after cleaning (all 16 weeks)?
CREATE OR REPLACE VIEW v_q01_delivered_orders AS
SELECT COUNT(*) AS delivered_orders
FROM orders_delivered;

-- Q2: What is the net GMV (GMV minus refunds) by city since launch? Rank the cities.
CREATE OR REPLACE VIEW v_q02_net_gmv_by_city_since_launch AS
SELECT
    net_gmv_rank AS rank,
    city,
    orders,
    ROUND(gross_gmv, 2) AS gross_gmv_inr,
    ROUND(refunded_gmv, 2) AS refunded_gmv_inr,
    ROUND(net_gmv, 2) AS net_gmv_inr
FROM v_city_net_gmv_since_launch
ORDER BY rank;

-- Q3: What share of orders since launch are night orders (%)?
CREATE OR REPLACE VIEW v_q03_night_share_since_launch AS
SELECT
    COUNT(*) AS total_orders_since_launch,
    SUM(CASE WHEN order_window = 'Night' THEN 1 ELSE 0 END) AS night_orders_since_launch,
    ROUND(100.0 * SUM(CASE WHEN order_window = 'Night' THEN 1 ELSE 0 END) / COUNT(*), 4) AS night_share_pct
FROM orders_delivered
WHERE since_launch = TRUE;

-- Q4: What is the average order value (GMV) of night orders and of day orders since launch?
CREATE OR REPLACE VIEW v_q04_aov_since_launch AS
SELECT
    order_window,
    orders,
    ROUND(aov_gmv, 2) AS aov_gmv_inr
FROM v_unit_economics_window_since_launch
ORDER BY order_window;

-- Q5: What is the on-time % (delivered within the promised minutes) for night and for day orders since launch?
CREATE OR REPLACE VIEW v_q05_on_time_pct_since_launch AS
SELECT
    order_window,
    orders,
    ROUND(100.0 * on_time_rate, 4) AS on_time_pct
FROM v_unit_economics_window_since_launch
ORDER BY order_window;

-- Q6: What is the contribution margin per order for night and for day orders since launch?
CREATE OR REPLACE VIEW v_q06_cm_per_order_since_launch AS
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

-- Q7: Which city has the most negative contribution margin per night order?
CREATE OR REPLACE VIEW v_q07_city_night_cm_ranking AS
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

-- Q8: What is the night repeat rate since launch?
CREATE OR REPLACE VIEW v_q08_night_repeat_rate AS
SELECT
    night_customers_1plus,
    night_customers_2plus,
    ROUND(100.0 * night_repeat_rate, 4) AS night_repeat_rate_pct
FROM v_night_repeat_rate_since_launch;

-- Q9: What is the refund rate (refunded GMV as % of GMV) for night and for day orders since launch?
-- Refunds are attributed via parent DELIVERED order's night/day window (orders_refunded_attributed).
CREATE OR REPLACE VIEW v_q09_refund_rate_since_launch AS
SELECT
    order_window,
    ROUND(gross_gmv, 2) AS gross_gmv_inr,
    ROUND(refunded_gmv, 2) AS refunded_gmv_inr,
    ROUND(100.0 * refund_rate, 4) AS refund_rate_pct
FROM v_unit_economics_window_since_launch
ORDER BY order_window;

-- Q10 & Q11 are verified directly from raw orders.csv (and recorded in reconciliation.json):
-- Q10: duplicate order rows removed; Q11: raw rows stamped in UTC.
CREATE OR REPLACE VIEW v_q10_q11_raw_audit AS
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

-- Q12: Experiment night orders per assigned user & % lift.
CREATE OR REPLACE VIEW v_q12_experiment_lift AS
WITH grp AS (
    SELECT * FROM v_experiment_summary
)
SELECT
    c.assigned_users AS control_users,
    c.total_night_orders AS control_night_orders,
    ROUND(c.night_orders_per_user, 6) AS control_night_orders_per_user,
    t.assigned_users AS free_delivery_users,
    t.total_night_orders AS free_delivery_night_orders,
    ROUND(t.night_orders_per_user, 6) AS free_delivery_night_orders_per_user,
    ROUND(100.0 * (t.night_orders_per_user - c.night_orders_per_user) / c.night_orders_per_user, 4) AS pct_lift
FROM grp AS c
CROSS JOIN grp AS t
WHERE c.experiment_group = 'control'
  AND t.experiment_group = 'free_delivery';
