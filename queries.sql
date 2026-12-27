-- DuckDB equivalents for the reported metrics, using the prepared analysis tables.
-- The submitted cleaning and aggregation pipeline is in analyze.py.
-- cleaned_delivered_orders has one row per cleaned delivered, non-test order.
-- is_night marks 00:00-04:00 IST; since_launch starts 2026-09-28 IST.

-- Q1: delivered orders across all 16 weeks
SELECT COUNT(*) AS delivered_orders
FROM cleaned_delivered_orders;

-- Q2: net GMV by city since launch
SELECT city,
       SUM(gmv) - SUM(refund_gmv) AS net_gmv
FROM cleaned_delivered_orders
WHERE since_launch
GROUP BY city
ORDER BY net_gmv DESC;

-- Q3: night share since launch
SELECT 100.0 * COUNT(*) FILTER (WHERE is_night) / COUNT(*) AS night_share_pct
FROM cleaned_delivered_orders
WHERE since_launch;

-- Q4: average GMV for night and day orders
SELECT is_night, AVG(gmv) AS average_order_value
FROM cleaned_delivered_orders
WHERE since_launch
GROUP BY is_night
ORDER BY is_night DESC;

-- Q5: on-time delivery rate for night and day orders
SELECT is_night,
       100.0 * AVG(CASE WHEN delivered_minutes <= promised_minutes THEN 1.0 ELSE 0.0 END) AS on_time_pct
FROM cleaned_delivered_orders
WHERE since_launch
GROUP BY is_night
ORDER BY is_night DESC;

-- Q6: contribution per order; refunds are excluded from this cost-sheet baseline.
-- variable_contribution = 22% * (GMV - discount) + delivery fee - rider cost - packaging.
SELECT is_night,
       (SUM(variable_contribution) - CASE WHEN is_night THEN 2060800.0 ELSE 0 END) / COUNT(*) AS contribution_per_order,
       (SUM(variable_contribution) - SUM(refund_gmv) - CASE WHEN is_night THEN 2060800.0 ELSE 0 END) / COUNT(*) AS contribution_after_full_refunds
FROM cleaned_delivered_orders
WHERE since_launch
GROUP BY is_night
ORDER BY is_night DESC;

-- Q7: city with the lowest night contribution per order
SELECT orders.city,
       (SUM(orders.variable_contribution) - costs.fixed_store_cost_inr) / COUNT(*) AS contribution_per_order
FROM cleaned_delivered_orders AS orders
JOIN night_fixed_cost_by_city AS costs USING (city)
WHERE orders.since_launch AND orders.is_night
GROUP BY orders.city, costs.fixed_store_cost_inr
ORDER BY contribution_per_order
LIMIT 1;

-- Q8: share of night-order customers who placed at least two night orders
WITH customer_night_orders AS (
    SELECT customer_id, COUNT(*) AS night_orders
    FROM cleaned_delivered_orders
    WHERE since_launch AND is_night
    GROUP BY customer_id
)
SELECT 100.0 * COUNT(*) FILTER (WHERE night_orders >= 2) / COUNT(*) AS repeat_rate_pct
FROM customer_night_orders;

-- Q9: refunded GMV as a share of GMV
SELECT is_night,
       100.0 * SUM(refund_gmv) / SUM(gmv) AS refund_rate_pct
FROM cleaned_delivered_orders
WHERE since_launch
GROUP BY is_night
ORDER BY is_night DESC;

-- Q10: extra raw rows removed when keeping one row per order ID
SELECT COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_rows_removed
FROM raw_orders;

-- Q11: raw timestamps recorded in UTC (ISO timestamps ending in Z)
SELECT COUNT(*) AS utc_timestamp_rows
FROM raw_orders
WHERE created_at LIKE '%Z';

-- Q12: night orders per assigned user by experiment group
WITH assigned_users AS (
    SELECT experiment_group, COUNT(DISTINCT customer_id) AS users
    FROM experiment_assignment
    GROUP BY experiment_group
), night_orders AS (
    SELECT assignment.experiment_group, COUNT(*) AS orders
    FROM cleaned_delivered_orders AS orders
    JOIN experiment_assignment AS assignment USING (customer_id)
    WHERE orders.since_launch AND orders.is_night
    GROUP BY assignment.experiment_group
)
SELECT
    MAX(CASE WHEN assigned_users.experiment_group = 'free_delivery'
             THEN COALESCE(night_orders.orders, 0) * 1.0 / assigned_users.users END) AS free_orders_per_user,
    MAX(CASE WHEN assigned_users.experiment_group = 'control'
             THEN COALESCE(night_orders.orders, 0) * 1.0 / assigned_users.users END) AS control_orders_per_user,
    100.0 * (
        MAX(CASE WHEN assigned_users.experiment_group = 'free_delivery'
                 THEN COALESCE(night_orders.orders, 0) * 1.0 / assigned_users.users END)
        / MAX(CASE WHEN assigned_users.experiment_group = 'control'
                   THEN COALESCE(night_orders.orders, 0) * 1.0 / assigned_users.users END) - 1
    ) AS lift_pct
FROM assigned_users
LEFT JOIN night_orders USING (experiment_group);
