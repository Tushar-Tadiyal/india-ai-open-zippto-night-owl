-- 03_night_window.sql
-- Night window (00:00-04:00 IST) diagnostics: hourly curve, store-level economics, and repeat rate.

CREATE OR REPLACE VIEW v_hourly_profile_since_launch AS
SELECT
    order_hour_ist,
    order_window,
    COUNT(*) AS orders,
    SUM(gmv) AS gross_gmv,
    SUM(net_gmv) AS net_gmv,
    AVG(gmv) AS aov_gmv,
    AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) AS on_time_rate,
    AVG(net_revenue) AS net_revenue_per_order,
    AVG(rider_cost) AS rider_cost_per_order,
    AVG(var_contribution_margin) AS var_cm_per_order
FROM order_economics
WHERE since_launch = TRUE
GROUP BY order_hour_ist, order_window
ORDER BY order_hour_ist;

CREATE OR REPLACE VIEW v_night_store_performance AS
SELECT
    store_id,
    city,
    COUNT(*) AS total_nights,
    SUM(CASE WHEN is_zero_order_night THEN 1 ELSE 0 END) AS zero_order_nights,
    SUM(night_orders) AS night_orders,
    AVG(night_orders) AS avg_orders_per_night,
    SUM(gmv) AS gross_gmv,
    SUM(net_gmv) AS net_gmv,
    SUM(net_revenue) AS total_net_revenue,
    SUM(rider_cost) AS total_rider_cost,
    SUM(packaging_cost) AS total_packaging_cost,
    SUM(night_store_cost) AS total_night_store_cost,
    SUM(total_contribution_margin) AS total_contribution_margin,
    CASE
        WHEN SUM(night_orders) > 0 THEN SUM(total_contribution_margin) / SUM(night_orders)
        ELSE NULL
    END AS cm_per_order,
    CASE
        WHEN SUM(night_orders) > 0 THEN SUM(on_time_orders) * 1.0 / SUM(night_orders)
        ELSE NULL
    END AS on_time_rate
FROM store_nights_since_launch
GROUP BY store_id, city
ORDER BY total_contribution_margin ASC;

CREATE OR REPLACE VIEW v_night_weekly_trend AS
SELECT
    night_week_ist,
    city,
    SUM(night_orders) AS night_orders,
    SUM(zero_order_nights_flag) AS zero_order_store_nights,
    SUM(net_revenue) AS total_net_revenue,
    SUM(night_store_cost) AS total_night_store_cost,
    SUM(total_contribution_margin) AS total_contribution_margin,
    CASE
        WHEN SUM(night_orders) > 0 THEN SUM(total_contribution_margin) / SUM(night_orders)
        ELSE NULL
    END AS cm_per_order
FROM (
    SELECT
        *,
        CASE WHEN is_zero_order_night THEN 1 ELSE 0 END AS zero_order_nights_flag
    FROM store_nights_since_launch
) AS t
GROUP BY night_week_ist, city
ORDER BY night_week_ist, city;

CREATE OR REPLACE VIEW v_night_repeat_rate_since_launch AS
WITH cust_night AS (
    SELECT
        customer_id,
        COUNT(*) AS night_orders
    FROM orders_delivered
    WHERE since_launch = TRUE
      AND order_window = 'Night'
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS night_customers_1plus,
    SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS night_customers_2plus,
    (SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) * 1.0 / COUNT(*)) AS night_repeat_rate
FROM cust_night;
