-- 02_unit_economics.sql
-- Unit economics views since launch (Night vs Day, by hour band, and by city).

CREATE OR REPLACE VIEW v_unit_economics_window_since_launch AS
WITH order_agg AS (
    SELECT
        order_window,
        COUNT(*) AS orders,
        SUM(gmv) AS gross_gmv,
        SUM(abs_refund_gmv) AS refunded_gmv,
        SUM(net_gmv) AS net_gmv,
        SUM(discount) AS total_discount,
        SUM(delivery_fee) AS total_delivery_fee,
        SUM(net_revenue) AS total_net_revenue,
        SUM(rider_cost) AS total_rider_cost,
        SUM(packaging_cost) AS total_packaging_cost,
        SUM(var_contribution_margin) AS total_var_cm,
        AVG(gmv) AS aov_gmv,
        AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) AS on_time_rate
    FROM order_economics
    WHERE since_launch = TRUE
    GROUP BY order_window
),
store_night_cost_agg AS (
    SELECT
        'Night' AS order_window,
        COUNT(*) AS store_nights,
        SUM(CASE WHEN is_zero_order_night THEN 1 ELSE 0 END) AS zero_order_store_nights,
        SUM(night_store_cost) AS total_night_store_cost
    FROM store_nights_since_launch
)
SELECT
    o.order_window,
    o.orders,
    o.gross_gmv,
    o.refunded_gmv,
    o.net_gmv,
    (o.refunded_gmv / o.gross_gmv) AS refund_rate,
    o.aov_gmv,
    o.on_time_rate,
    o.total_discount,
    o.total_delivery_fee,
    o.total_net_revenue,
    o.total_rider_cost,
    o.total_packaging_cost,
    COALESCE(sn.store_nights, 0) AS store_nights,
    COALESCE(sn.zero_order_store_nights, 0) AS zero_order_store_nights,
    COALESCE(sn.total_night_store_cost, 0.0) AS total_night_store_cost,
    (o.total_var_cm - COALESCE(sn.total_night_store_cost, 0.0)) AS total_contribution_margin,
    (o.total_net_revenue / o.orders) AS net_revenue_per_order,
    (o.total_rider_cost / o.orders) AS rider_cost_per_order,
    (o.total_packaging_cost / o.orders) AS packaging_cost_per_order,
    (COALESCE(sn.total_night_store_cost, 0.0) / o.orders) AS night_store_cost_per_order,
    ((o.total_var_cm - COALESCE(sn.total_night_store_cost, 0.0)) / o.orders) AS cm_per_order
FROM order_agg AS o
LEFT JOIN store_night_cost_agg AS sn
    ON o.order_window = sn.order_window
ORDER BY o.order_window;

CREATE OR REPLACE VIEW v_unit_economics_city_window_since_launch AS
WITH order_agg AS (
    SELECT
        city,
        order_window,
        COUNT(*) AS orders,
        SUM(gmv) AS gross_gmv,
        SUM(abs_refund_gmv) AS refunded_gmv,
        SUM(net_gmv) AS net_gmv,
        SUM(discount) AS total_discount,
        SUM(delivery_fee) AS total_delivery_fee,
        SUM(net_revenue) AS total_net_revenue,
        SUM(rider_cost) AS total_rider_cost,
        SUM(packaging_cost) AS total_packaging_cost,
        SUM(var_contribution_margin) AS total_var_cm,
        AVG(gmv) AS aov_gmv,
        AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) AS on_time_rate
    FROM order_economics
    WHERE since_launch = TRUE
    GROUP BY city, order_window
),
store_night_city AS (
    SELECT
        city,
        'Night' AS order_window,
        COUNT(*) AS store_nights,
        SUM(CASE WHEN is_zero_order_night THEN 1 ELSE 0 END) AS zero_order_store_nights,
        SUM(night_store_cost) AS total_night_store_cost
    FROM store_nights_since_launch
    GROUP BY city
)
SELECT
    o.city,
    o.order_window,
    o.orders,
    o.gross_gmv,
    o.refunded_gmv,
    o.net_gmv,
    (o.refunded_gmv / o.gross_gmv) AS refund_rate,
    o.aov_gmv,
    o.on_time_rate,
    o.total_net_revenue,
    o.total_rider_cost,
    o.total_packaging_cost,
    COALESCE(sn.store_nights, 0) AS store_nights,
    COALESCE(sn.zero_order_store_nights, 0) AS zero_order_store_nights,
    COALESCE(sn.total_night_store_cost, 0.0) AS total_night_store_cost,
    (o.total_var_cm - COALESCE(sn.total_night_store_cost, 0.0)) AS total_contribution_margin,
    (o.total_net_revenue / o.orders) AS net_revenue_per_order,
    (o.total_rider_cost / o.orders) AS rider_cost_per_order,
    (o.total_packaging_cost / o.orders) AS packaging_cost_per_order,
    (COALESCE(sn.total_night_store_cost, 0.0) / o.orders) AS night_store_cost_per_order,
    ((o.total_var_cm - COALESCE(sn.total_night_store_cost, 0.0)) / o.orders) AS cm_per_order
FROM order_agg AS o
LEFT JOIN store_night_city AS sn
    ON o.city = sn.city
   AND o.order_window = sn.order_window
ORDER BY o.city, o.order_window;

-- Hour-band unit economics matching the 3 rider cost tiers (00-04: INR 58, 04-06 & 22-24: INR 42, 06-22: INR 34).
CREATE OR REPLACE VIEW v_unit_economics_hour_band_since_launch AS
WITH order_agg AS (
    SELECT
        hour_band,
        COUNT(*) AS orders,
        SUM(gmv) AS gross_gmv,
        SUM(abs_refund_gmv) AS refunded_gmv,
        SUM(net_gmv) AS net_gmv,
        AVG(gmv) AS aov_gmv,
        AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) AS on_time_rate,
        SUM(net_revenue) AS total_net_revenue,
        SUM(rider_cost) AS total_rider_cost,
        SUM(packaging_cost) AS total_packaging_cost,
        SUM(var_contribution_margin) AS total_var_cm
    FROM order_economics
    WHERE since_launch = TRUE
    GROUP BY hour_band
),
store_night_cost_agg AS (
    SELECT
        '00:00-04:00 (Night)' AS hour_band,
        SUM(night_store_cost) AS total_night_store_cost
    FROM store_nights_since_launch
)
SELECT
    o.hour_band,
    o.orders,
    o.gross_gmv,
    o.net_gmv,
    (o.refunded_gmv / o.gross_gmv) AS refund_rate,
    o.aov_gmv,
    o.on_time_rate,
    (o.total_net_revenue / o.orders) AS net_revenue_per_order,
    (o.total_rider_cost / o.orders) AS rider_cost_per_order,
    (o.total_packaging_cost / o.orders) AS packaging_cost_per_order,
    (COALESCE(sn.total_night_store_cost, 0.0) / o.orders) AS night_store_cost_per_order,
    ((o.total_var_cm - COALESCE(sn.total_night_store_cost, 0.0)) / o.orders) AS cm_per_order,
    (o.total_var_cm - COALESCE(sn.total_night_store_cost, 0.0)) AS total_contribution_margin
FROM order_agg AS o
LEFT JOIN store_night_cost_agg AS sn
    ON o.hour_band = sn.hour_band
ORDER BY o.hour_band;

CREATE OR REPLACE VIEW v_unit_economics_city_hour_band_since_launch AS
WITH order_agg AS (
    SELECT
        city,
        hour_band,
        COUNT(*) AS orders,
        SUM(gmv) AS gross_gmv,
        SUM(net_gmv) AS net_gmv,
        AVG(gmv) AS aov_gmv,
        AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) AS on_time_rate,
        SUM(net_revenue) AS total_net_revenue,
        SUM(rider_cost) AS total_rider_cost,
        SUM(packaging_cost) AS total_packaging_cost,
        SUM(var_contribution_margin) AS total_var_cm
    FROM order_economics
    WHERE since_launch = TRUE
    GROUP BY city, hour_band
),
store_night_city AS (
    SELECT
        city,
        '00:00-04:00 (Night)' AS hour_band,
        SUM(night_store_cost) AS total_night_store_cost
    FROM store_nights_since_launch
    GROUP BY city
)
SELECT
    o.city,
    o.hour_band,
    o.orders,
    o.gross_gmv,
    o.net_gmv,
    o.aov_gmv,
    o.on_time_rate,
    (o.total_net_revenue / o.orders) AS net_revenue_per_order,
    (o.total_rider_cost / o.orders) AS rider_cost_per_order,
    (o.total_packaging_cost / o.orders) AS packaging_cost_per_order,
    (COALESCE(sn.total_night_store_cost, 0.0) / o.orders) AS night_store_cost_per_order,
    ((o.total_var_cm - COALESCE(sn.total_night_store_cost, 0.0)) / o.orders) AS cm_per_order,
    (o.total_var_cm - COALESCE(sn.total_night_store_cost, 0.0)) AS total_contribution_margin
FROM order_agg AS o
LEFT JOIN store_night_city AS sn
    ON o.city = sn.city
   AND o.hour_band = sn.hour_band
ORDER BY o.city, o.hour_band;

CREATE OR REPLACE VIEW v_city_net_gmv_since_launch AS
SELECT
    city,
    COUNT(*) AS orders,
    SUM(gmv) AS gross_gmv,
    SUM(abs_refund_gmv) AS refunded_gmv,
    SUM(net_gmv) AS net_gmv,
    RANK() OVER (ORDER BY SUM(net_gmv) DESC) AS net_gmv_rank
FROM order_economics
WHERE since_launch = TRUE
GROUP BY city
ORDER BY net_gmv_rank;
