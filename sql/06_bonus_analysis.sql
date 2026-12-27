-- 06_bonus_analysis.sql
-- Bonus 1: Do night users order more during the day too? (Cross-sectional + Pre/Post DiD)
-- Bonus 2: Daily night demand history for 4-week forecasting.

CREATE OR REPLACE VIEW v_bonus_user_day_behavior AS
WITH night_adopters AS (
    SELECT DISTINCT customer_id
    FROM order_economics
    WHERE since_launch = TRUE
      AND order_window = 'Night'
),
user_periods AS (
    SELECT
        customer_id,
        SUM(CASE WHEN since_launch = FALSE AND order_window = 'Day' THEN 1 ELSE 0 END) AS pre_day_orders,
        SUM(CASE WHEN since_launch = FALSE AND order_window = 'Day' THEN gmv ELSE 0.0 END) AS pre_day_gmv,
        SUM(CASE WHEN since_launch = TRUE AND order_window = 'Day' THEN 1 ELSE 0 END) AS post_day_orders,
        SUM(CASE WHEN since_launch = TRUE AND order_window = 'Day' THEN gmv ELSE 0.0 END) AS post_day_gmv,
        SUM(CASE WHEN since_launch = TRUE AND order_window = 'Night' THEN 1 ELSE 0 END) AS post_night_orders
    FROM order_economics
    GROUP BY customer_id
)
SELECT
    c.customer_id,
    c.city,
    CASE WHEN na.customer_id IS NOT NULL THEN 'Night Adopter' ELSE 'Day-Only User' END AS user_segment,
    COALESCE(u.pre_day_orders, 0) AS pre_day_orders,
    COALESCE(u.pre_day_gmv, 0.0) AS pre_day_gmv,
    COALESCE(u.post_day_orders, 0) AS post_day_orders,
    COALESCE(u.post_day_gmv, 0.0) AS post_day_gmv,
    COALESCE(u.post_night_orders, 0) AS post_night_orders,
    (COALESCE(u.post_day_orders, 0) - COALESCE(u.pre_day_orders, 0)) AS did_day_orders_change,
    (COALESCE(u.post_day_gmv, 0.0) - COALESCE(u.pre_day_gmv, 0.0)) AS did_day_gmv_change
FROM dim_customers AS c
LEFT JOIN night_adopters AS na
    ON c.customer_id = na.customer_id
LEFT JOIN user_periods AS u
    ON c.customer_id = u.customer_id;

CREATE OR REPLACE VIEW v_bonus_day_vs_night_users_summary AS
SELECT
    user_segment,
    COUNT(*) AS users,
    AVG(pre_day_orders) AS pre_day_orders_per_user,
    AVG(post_day_orders) AS post_day_orders_per_user,
    AVG(did_day_orders_change) AS day_orders_change_post_minus_pre,
    AVG(pre_day_gmv) AS pre_day_gmv_per_user,
    AVG(post_day_gmv) AS post_day_gmv_per_user,
    (SUM(post_day_gmv) / NULLIF(SUM(post_day_orders), 0)) AS post_day_aov_gmv,
    (SUM(CASE WHEN post_day_orders > 0 THEN 1 ELSE 0 END) * 1.0 / COUNT(*)) AS post_day_active_rate
FROM v_bonus_user_day_behavior
GROUP BY user_segment
ORDER BY user_segment DESC;

CREATE OR REPLACE VIEW v_bonus_daily_night_demand AS
SELECT
    order_date_ist AS night_date,
    city,
    COUNT(*) AS night_orders,
    SUM(gmv) AS gross_gmv,
    SUM(net_gmv) AS net_gmv,
    SUM(var_contribution_margin) AS total_var_cm
FROM order_economics
WHERE since_launch = TRUE
  AND order_window = 'Night'
GROUP BY order_date_ist, city
ORDER BY night_date, city;
