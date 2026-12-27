# Zippto Night Owl: answer table

Results use cleaned, delivered, non-test orders. Night is 00:00–04:00 IST; launch starts 28 Sep 2026 IST.

| # | Metric | Answer |
|---:|---|---|
| 1 | Clean delivered orders, all 16 weeks | 316,981 |
| 2 | Ranked net GMV by city since launch (INR) | Bengaluru: ₹32,123,771.74; Mumbai: ₹29,164,027.49; Gurugram: ₹17,017,372.66; Hyderabad: ₹16,815,852.52 |
| 3 | Night share of delivered orders since launch | 16.89% (29,343/173,726) |
| 4 | AOV GMV since launch: night / day | ₹475.08 / ₹575.30 |
| 5 | On-time since launch: night / day | 80.31% / 66.58% |
| 6 | Contribution margin/order: night / day; full-refund sensitivity | ₹-21.52 / ₹97.17; sensitivity ₹-34.44 / ₹86.76 |
| 7 | Most negative night margin/order city | Hyderabad: ₹-52.14 |
| 8 | Night repeat rate | 85.72% (7,687/8,968) |
| 9 | Refunded GMV / GMV: night / day | 2.72% / 1.81% |
| 10 | Duplicate order rows removed | 3,702 |
| 11 | Raw rows timestamped in UTC (Z) | 102,224 |
| 12 | Night orders per assigned user: free / control; lift | 0.74671 / 0.65013; +14.85% |

## Queries

### Q1: Clean delivered orders, all 16 weeks

```sql
SELECT COUNT(*) AS delivered_orders
FROM cleaned_delivered_orders;
```

### Q2: Ranked net GMV by city since launch (INR)

```sql
SELECT city,
       SUM(gmv) - SUM(refund_gmv) AS net_gmv
FROM cleaned_delivered_orders
WHERE since_launch
GROUP BY city
ORDER BY net_gmv DESC;
```

### Q3: Night share of delivered orders since launch

```sql
SELECT 100.0 * COUNT(*) FILTER (WHERE is_night) / COUNT(*) AS night_share_pct
FROM cleaned_delivered_orders
WHERE since_launch;
```

### Q4: AOV GMV since launch: night / day

```sql
SELECT is_night, AVG(gmv) AS average_order_value
FROM cleaned_delivered_orders
WHERE since_launch
GROUP BY is_night
ORDER BY is_night DESC;
```

### Q5: On-time since launch: night / day

```sql
SELECT is_night,
       100.0 * AVG(CASE WHEN delivered_minutes <= promised_minutes THEN 1.0 ELSE 0.0 END) AS on_time_pct
FROM cleaned_delivered_orders
WHERE since_launch
GROUP BY is_night
ORDER BY is_night DESC;
```

### Q6: Contribution margin/order: night / day; full-refund sensitivity

```sql
-- variable_contribution = 22% * (GMV - discount) + delivery fee - rider cost - packaging.
SELECT is_night,
       (SUM(variable_contribution) - CASE WHEN is_night THEN 2060800.0 ELSE 0 END) / COUNT(*) AS contribution_per_order,
       (SUM(variable_contribution) - SUM(refund_gmv) - CASE WHEN is_night THEN 2060800.0 ELSE 0 END) / COUNT(*) AS contribution_after_full_refunds
FROM cleaned_delivered_orders
WHERE since_launch
GROUP BY is_night
ORDER BY is_night DESC;
```

### Q7: Most negative night margin/order city

```sql
SELECT orders.city,
       (SUM(orders.variable_contribution) - costs.fixed_store_cost_inr) / COUNT(*) AS contribution_per_order
FROM cleaned_delivered_orders AS orders
JOIN night_fixed_cost_by_city AS costs USING (city)
WHERE orders.since_launch AND orders.is_night
GROUP BY orders.city, costs.fixed_store_cost_inr
ORDER BY contribution_per_order
LIMIT 1;
```

### Q8: Night repeat rate

```sql
WITH customer_night_orders AS (
    SELECT customer_id, COUNT(*) AS night_orders
    FROM cleaned_delivered_orders
    WHERE since_launch AND is_night
    GROUP BY customer_id
)
SELECT 100.0 * COUNT(*) FILTER (WHERE night_orders >= 2) / COUNT(*) AS repeat_rate_pct
FROM customer_night_orders;
```

### Q9: Refunded GMV / GMV: night / day

```sql
SELECT is_night,
       100.0 * SUM(refund_gmv) / SUM(gmv) AS refund_rate_pct
FROM cleaned_delivered_orders
WHERE since_launch
GROUP BY is_night
ORDER BY is_night DESC;
```

### Q10: Duplicate order rows removed

```sql
SELECT COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_rows_removed
FROM raw_orders;
```

### Q11: Raw rows timestamped in UTC (Z)

```sql
SELECT COUNT(*) AS utc_timestamp_rows
FROM raw_orders
WHERE created_at LIKE '%Z';
```

### Q12: Night orders per assigned user: free / control; lift

```sql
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
```
