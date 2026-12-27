-- 01_schema_views.sql
-- Single source of truth for dimensions, cleaned order facts,
-- parent-order refund attribution, per-order economics, and store-night calendar spine.

CREATE OR REPLACE VIEW cost_params AS
SELECT
    CAST(gross_margin_on_goods AS DOUBLE) AS gross_margin_on_goods,
    CAST(packaging_cost_per_order AS DOUBLE) AS packaging_cost_per_order,
    CAST(night_store_cost_per_store_per_night_inr AS DOUBLE) AS night_store_cost_per_store_per_night_inr
FROM read_json_auto('../cost_sheet.json');

CREATE OR REPLACE VIEW dim_stores AS
SELECT
    store_id,
    city,
    CAST(night_enabled AS BOOLEAN) AS night_enabled
FROM read_csv_auto('../stores.csv', header = TRUE);

CREATE OR REPLACE VIEW dim_customers AS
SELECT
    customer_id,
    city,
    CAST(signup_date AS DATE) AS signup_date
FROM read_csv_auto('../customers.csv', header = TRUE);

CREATE OR REPLACE VIEW dim_riders AS
SELECT
    rider_id,
    city
FROM read_csv_auto('../riders.csv', header = TRUE);

CREATE OR REPLACE VIEW dim_experiment AS
SELECT
    customer_id,
    experiment_group,
    CAST(assigned_at AS DATE) AS assigned_at
FROM read_csv_auto('../experiment_assignment.csv', header = TRUE);

CREATE OR REPLACE VIEW cost_rider_by_hour AS
SELECT
    CAST(hour AS INTEGER) AS hour,
    CAST(rider_cost_per_order AS DOUBLE) AS rider_cost_per_order
FROM read_csv_auto('../cost_rider_by_hour.csv', header = TRUE);

CREATE OR REPLACE VIEW orders_cleaned AS
SELECT *
FROM read_parquet('data/cleaned/orders_cleaned.parquet');

CREATE OR REPLACE VIEW orders_delivered AS
SELECT
    d.*,
    CASE
        WHEN d.order_hour_ist IN (0, 1, 2, 3) THEN 'Night'
        ELSE 'Day'
    END AS order_window,
    CASE
        WHEN d.order_hour_ist IN (0, 1, 2, 3) THEN '00:00-04:00 (Night)'
        WHEN d.order_hour_ist IN (4, 5) THEN '04:00-06:00 (Early Morning)'
        WHEN d.order_hour_ist BETWEEN 6 AND 21 THEN '06:00-22:00 (Day Peak)'
        ELSE '22:00-24:00 (Late Evening)'
    END AS hour_band,
    (d.created_at_ist >= TIMESTAMP '2026-09-28 00:00:00') AS since_launch,
    (d.delivered_minutes <= d.promised_minutes) AS is_on_time,
    DATE_TRUNC('week', d.created_at_ist)::DATE AS order_week_ist
FROM read_parquet('data/cleaned/orders_delivered.parquet') AS d;

-- Attribute every REFUNDED row to its parent DELIVERED order via base_order_id
-- so night/day window and launch cohort reflect the original order, not refund processing time.
CREATE OR REPLACE VIEW orders_refunded_attributed AS
SELECT
    r.order_id AS refund_order_id,
    r.base_order_id,
    d.customer_id,
    d.store_id,
    d.city,
    d.created_at_ist AS parent_created_at_ist,
    CAST(d.order_date_ist AS DATE) AS parent_order_date_ist,
    d.order_hour_ist AS parent_order_hour_ist,
    d.order_window AS parent_order_window,
    d.since_launch AS parent_since_launch,
    r.created_at_ist AS refund_created_at_ist,
    r.gmv AS refund_gmv,
    ABS(r.gmv) AS abs_refund_gmv
FROM read_parquet('data/cleaned/orders_refunded.parquet') AS r
INNER JOIN orders_delivered AS d
    ON r.base_order_id = d.order_id;

CREATE OR REPLACE VIEW order_economics AS
WITH refund_by_order AS (
    SELECT
        base_order_id,
        SUM(refund_gmv) AS refund_gmv,
        SUM(abs_refund_gmv) AS abs_refund_gmv
    FROM orders_refunded_attributed
    GROUP BY base_order_id
)
SELECT
    d.order_id,
    d.customer_id,
    e.experiment_group,
    d.store_id,
    s.night_enabled AS store_night_enabled,
    d.rider_id,
    d.city,
    d.created_at_ist,
    CAST(d.order_date_ist AS DATE) AS order_date_ist,
    d.order_week_ist,
    d.order_hour_ist,
    d.order_window,
    d.hour_band,
    d.since_launch,
    d.gmv,
    d.discount,
    d.delivery_fee,
    d.promo_code,
    d.promised_minutes,
    d.delivered_minutes,
    d.is_on_time,
    COALESCE(ref.refund_gmv, 0.0) AS refund_gmv,
    COALESCE(ref.abs_refund_gmv, 0.0) AS abs_refund_gmv,
    (d.gmv + COALESCE(ref.refund_gmv, 0.0)) AS net_gmv,
    (cp.gross_margin_on_goods * (d.gmv - d.discount) + d.delivery_fee) AS net_revenue,
    rh.rider_cost_per_order AS rider_cost,
    cp.packaging_cost_per_order AS packaging_cost,
    (
        (cp.gross_margin_on_goods * (d.gmv - d.discount) + d.delivery_fee)
        - rh.rider_cost_per_order
        - cp.packaging_cost_per_order
    ) AS var_contribution_margin
FROM orders_delivered AS d
CROSS JOIN cost_params AS cp
INNER JOIN cost_rider_by_hour AS rh
    ON d.order_hour_ist = rh.hour
INNER JOIN dim_stores AS s
    ON d.store_id = s.store_id
INNER JOIN dim_experiment AS e
    ON d.customer_id = e.customer_id
LEFT JOIN refund_by_order AS ref
    ON d.order_id = ref.base_order_id;

-- Store-night calendar spine for all night-enabled stores since launch (including 0-order nights).
CREATE OR REPLACE VIEW store_nights_since_launch AS
WITH bounds AS (
    SELECT
        DATE '2026-09-28' AS launch_date,
        MAX(CAST(order_date_ist AS DATE)) AS max_delivered_date
    FROM orders_delivered
),
calendar_nights AS (
    SELECT
        CAST(gs.dt AS DATE) AS night_date
    FROM bounds AS b,
         generate_series(b.launch_date, b.max_delivered_date, INTERVAL 1 DAY) AS gs(dt)
),
night_orders_agg AS (
    SELECT
        store_id,
        order_date_ist AS night_date,
        COUNT(*) AS night_orders,
        SUM(gmv) AS gmv,
        SUM(net_gmv) AS net_gmv,
        SUM(discount) AS discount,
        SUM(delivery_fee) AS delivery_fee,
        SUM(net_revenue) AS net_revenue,
        SUM(rider_cost) AS rider_cost,
        SUM(packaging_cost) AS packaging_cost,
        SUM(var_contribution_margin) AS var_contribution_margin,
        SUM(CASE WHEN is_on_time THEN 1 ELSE 0 END) AS on_time_orders
    FROM order_economics
    WHERE since_launch = TRUE
      AND order_window = 'Night'
    GROUP BY store_id, order_date_ist
)
SELECT
    s.store_id,
    s.city,
    c.night_date,
    DATE_TRUNC('week', c.night_date)::DATE AS night_week_ist,
    COALESCE(n.night_orders, 0) AS night_orders,
    (COALESCE(n.night_orders, 0) = 0) AS is_zero_order_night,
    COALESCE(n.gmv, 0.0) AS gmv,
    COALESCE(n.net_gmv, 0.0) AS net_gmv,
    COALESCE(n.discount, 0.0) AS discount,
    COALESCE(n.delivery_fee, 0.0) AS delivery_fee,
    COALESCE(n.net_revenue, 0.0) AS net_revenue,
    COALESCE(n.rider_cost, 0.0) AS rider_cost,
    COALESCE(n.packaging_cost, 0.0) AS packaging_cost,
    cp.night_store_cost_per_store_per_night_inr AS night_store_cost,
    COALESCE(n.var_contribution_margin, 0.0) - cp.night_store_cost_per_store_per_night_inr AS total_contribution_margin,
    COALESCE(n.on_time_orders, 0) AS on_time_orders
FROM dim_stores AS s
CROSS JOIN calendar_nights AS c
CROSS JOIN cost_params AS cp
LEFT JOIN night_orders_agg AS n
    ON s.store_id = n.store_id
   AND c.night_date = n.night_date
WHERE s.night_enabled = TRUE;
