-- 04_experiment.sql
-- A/B Experiment evaluation: randomisation checks, conversion, frequency, AOV,
-- margin, and weekly novelty effect checks (since launch 2026-09-28 00:00 IST).

CREATE OR REPLACE VIEW v_experiment_user_level AS
WITH user_orders_since_launch AS (
    SELECT
        customer_id,
        SUM(CASE WHEN order_window = 'Night' THEN 1 ELSE 0 END) AS night_orders,
        SUM(CASE WHEN order_window = 'Day' THEN 1 ELSE 0 END) AS day_orders,
        COUNT(*) AS total_orders,
        SUM(CASE WHEN order_window = 'Night' THEN gmv ELSE 0.0 END) AS night_gmv,
        SUM(CASE WHEN order_window = 'Night' THEN delivery_fee ELSE 0.0 END) AS night_delivery_fee,
        SUM(CASE WHEN order_window = 'Night' THEN var_contribution_margin ELSE 0.0 END) AS night_var_cm,
        SUM(var_contribution_margin) AS total_var_cm
    FROM order_economics
    WHERE since_launch = TRUE
    GROUP BY customer_id
)
SELECT
    e.customer_id,
    e.experiment_group,
    c.city,
    c.signup_date,
    COALESCE(u.night_orders, 0) AS night_orders,
    COALESCE(u.day_orders, 0) AS day_orders,
    COALESCE(u.total_orders, 0) AS total_orders,
    COALESCE(u.night_gmv, 0.0) AS night_gmv,
    COALESCE(u.night_delivery_fee, 0.0) AS night_delivery_fee,
    COALESCE(u.night_var_cm, 0.0) AS night_var_cm,
    COALESCE(u.total_var_cm, 0.0) AS total_var_cm
FROM dim_experiment AS e
INNER JOIN dim_customers AS c
    ON e.customer_id = c.customer_id
LEFT JOIN user_orders_since_launch AS u
    ON e.customer_id = u.customer_id;

CREATE OR REPLACE VIEW v_experiment_summary AS
SELECT
    experiment_group,
    COUNT(*) AS assigned_users,
    SUM(CASE WHEN night_orders > 0 THEN 1 ELSE 0 END) AS night_ordering_users,
    (SUM(CASE WHEN night_orders > 0 THEN 1 ELSE 0 END) * 1.0 / COUNT(*)) AS night_conversion_rate,
    SUM(night_orders) AS total_night_orders,
    AVG(night_orders) AS night_orders_per_user,
    AVG(CASE WHEN night_orders > 0 THEN night_orders ELSE NULL END) AS night_orders_per_buyer,
    AVG(day_orders) AS day_orders_per_user,
    AVG(total_orders) AS total_orders_per_user,
    SUM(night_gmv) AS total_night_gmv,
    (SUM(night_gmv) / NULLIF(SUM(night_orders), 0)) AS night_aov_gmv,
    SUM(night_delivery_fee) AS total_night_delivery_fee,
    SUM(night_var_cm) AS total_night_var_cm,
    (SUM(night_var_cm) / NULLIF(SUM(night_orders), 0)) AS var_cm_per_night_order,
    AVG(night_var_cm) AS night_var_cm_per_user,
    AVG(total_var_cm) AS total_var_cm_per_user
FROM v_experiment_user_level
GROUP BY experiment_group
ORDER BY experiment_group;

CREATE OR REPLACE VIEW v_experiment_by_city AS
SELECT
    city,
    experiment_group,
    COUNT(*) AS assigned_users,
    SUM(night_orders) AS total_night_orders,
    AVG(night_orders) AS night_orders_per_user,
    (SUM(night_gmv) / NULLIF(SUM(night_orders), 0)) AS night_aov_gmv,
    AVG(day_orders) AS day_orders_per_user,
    SUM(night_var_cm) AS total_night_var_cm,
    (SUM(night_var_cm) / NULLIF(SUM(night_orders), 0)) AS var_cm_per_night_order
FROM v_experiment_user_level
GROUP BY city, experiment_group
ORDER BY city, experiment_group;

-- Randomisation balance check across cities (Sample Ratio Mismatch check).
CREATE OR REPLACE VIEW v_experiment_randomisation_city AS
SELECT
    city,
    COUNT(*) AS total_users,
    SUM(CASE WHEN experiment_group = 'control' THEN 1 ELSE 0 END) AS control_users,
    SUM(CASE WHEN experiment_group = 'free_delivery' THEN 1 ELSE 0 END) AS free_delivery_users,
    ROUND(100.0 * SUM(CASE WHEN experiment_group = 'free_delivery' THEN 1 ELSE 0 END) / COUNT(*), 2) AS free_delivery_share_pct
FROM v_experiment_user_level
GROUP BY city
ORDER BY city;

-- Pre-launch A/A baseline balance check (Weeks 1-8: 2026-08-03 to 2026-09-27 IST).
CREATE OR REPLACE VIEW v_experiment_pre_launch_user_level AS
WITH pre_orders AS (
    SELECT
        customer_id,
        COUNT(*) AS pre_orders,
        SUM(gmv) AS pre_gmv,
        SUM(var_contribution_margin) AS pre_var_cm
    FROM order_economics
    WHERE since_launch = FALSE
    GROUP BY customer_id
)
SELECT
    e.customer_id,
    e.experiment_group,
    COALESCE(p.pre_orders, 0) AS pre_orders,
    COALESCE(p.pre_gmv, 0.0) AS pre_gmv,
    COALESCE(p.pre_var_cm, 0.0) AS pre_var_cm
FROM dim_experiment AS e
LEFT JOIN pre_orders AS p
    ON e.customer_id = p.customer_id;

CREATE OR REPLACE VIEW v_experiment_pre_launch_balance AS
SELECT
    experiment_group,
    COUNT(*) AS assigned_users,
    SUM(CASE WHEN pre_orders > 0 THEN 1 ELSE 0 END) AS active_pre_users,
    AVG(pre_orders) AS pre_orders_per_user,
    (SUM(pre_gmv) / NULLIF(SUM(pre_orders), 0)) AS pre_aov_gmv,
    AVG(pre_gmv) AS pre_gmv_per_user,
    AVG(pre_var_cm) AS pre_var_cm_per_user
FROM v_experiment_pre_launch_user_level
GROUP BY experiment_group
ORDER BY experiment_group;

-- Weekly novelty effect check across post-launch Weeks 9-16.
CREATE OR REPLACE VIEW v_experiment_weekly_novelty AS
WITH group_sizes AS (
    SELECT
        experiment_group,
        COUNT(*) AS assigned_users
    FROM dim_experiment
    GROUP BY experiment_group
),
weekly_orders AS (
    SELECT
        order_week_ist,
        experiment_group,
        COUNT(DISTINCT customer_id) AS weekly_night_buyers,
        COUNT(*) AS night_orders,
        AVG(gmv) AS night_aov_gmv,
        AVG(var_contribution_margin) AS var_cm_per_night_order,
        SUM(var_contribution_margin) AS total_night_var_cm
    FROM order_economics
    WHERE since_launch = TRUE
      AND order_window = 'Night'
    GROUP BY order_week_ist, experiment_group
),
paired AS (
    SELECT
        w.order_week_ist,
        w.experiment_group,
        g.assigned_users,
        w.weekly_night_buyers,
        (w.weekly_night_buyers * 1.0 / g.assigned_users) AS weekly_conversion_rate,
        w.night_orders,
        (w.night_orders * 1.0 / g.assigned_users) AS night_orders_per_user,
        w.night_aov_gmv,
        w.var_cm_per_night_order,
        w.total_night_var_cm
    FROM weekly_orders AS w
    INNER JOIN group_sizes AS g
        ON w.experiment_group = g.experiment_group
)
SELECT
    c.order_week_ist,
    c.night_orders AS control_orders,
    f.night_orders AS free_delivery_orders,
    c.night_orders_per_user AS control_orders_per_user,
    f.night_orders_per_user AS free_delivery_orders_per_user,
    100.0 * (f.night_orders_per_user - c.night_orders_per_user) / c.night_orders_per_user AS weekly_lift_pct,
    c.weekly_conversion_rate AS control_conv_rate,
    f.weekly_conversion_rate AS free_delivery_conv_rate,
    c.night_aov_gmv AS control_aov_gmv,
    f.night_aov_gmv AS free_delivery_aov_gmv,
    c.var_cm_per_night_order AS control_var_cm_per_order,
    f.var_cm_per_night_order AS free_delivery_var_cm_per_order
FROM paired AS c
INNER JOIN paired AS f
    ON c.order_week_ist = f.order_week_ist
WHERE c.experiment_group = 'control'
  AND f.experiment_group = 'free_delivery'
ORDER BY c.order_week_ist;
