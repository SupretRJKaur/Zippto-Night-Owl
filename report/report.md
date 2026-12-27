# Zippto Night Owl: decision report

**Prepared for:** CFO and growth team  
**Window:** launch orders from 28 Sep 2026 through 22 Nov 2026, IST  
**Scope:** delivered, non-test orders after one-row-per-order cleanup

## Executive decision

**Do not expand the current night offer or keep blanket free delivery as-is.** Keep the late-night service available while the team tests a better-priced offer and fixes the unit economics. Night demand and repeat behavior are real, but this dataset does not show a positive contribution after store costs.

- Night demand is **29,343 orders**, or **16.89%** of 173,726 delivered orders since launch. **85.72%** of customers who placed at least one night order placed two or more.
- Cost-sheet contribution is **-₹21.52 per night order** after rider, packaging, and all enabled-store night costs, versus **+₹97.17** in the day. Night costs include ₹2,060,800 for 16 stores across 56 nights, including nights with no orders. If full refunded GMV is charged dollar-for-dollar as a sensitivity, the figures are **-₹34.44 / +₹86.76**.
- The randomized free-delivery group placed **0.7467 night orders per assigned user**, versus **0.6501** in control: **+14.85% overall lift** (approx. 95% CI **+9.99% to +19.72%**). The lift tapered from **+36.57% in week 1** to **-0.03% in week 8**, consistent with a novelty effect fading over time. Night conversion was **21.53% vs 21.18%**, a **+0.35 percentage point** difference (95% CI **-0.43 to +1.14 pp**, p≈0.377). Per-customer average night AOV was nearly unchanged (**₹473.89 vs ₹474.34**); free delivery reduced contribution.

**Action:** test a minimum basket, a narrower free-delivery eligibility rule, or a time/city-targeted incentive. Keep a holdout. Decide on rollout using incremental contribution per assigned user, not order lift alone. Hyderabad is the weakest city on night contribution at **-₹52.14 per order**; start the cost and demand review there.

## Answers to the 12 questions

Values are computed by [`analyze.py`](analyze.py); the appendix SQL reproduces them. Full queries and table assumptions are in [`queries.sql`](queries.sql). The cleaned row extract is generated locally and is not included in the public bundle.

| # | Question | Answer | Method |
|---:|---|---|---|
| 1 | Clean delivered orders, all 16 weeks | 316,981 | `SELECT COUNT(*) FROM cleaned_delivered_orders;` |
| 2 | Net GMV by city since launch, ranked | Bengaluru ₹32,123,771.74; Mumbai ₹29,164,027.49; Gurugram ₹17,017,372.66; Hyderabad ₹16,815,852.52 | `SELECT city, SUM(gmv)-SUM(refund_gmv) ... GROUP BY city ORDER BY net_gmv DESC;` |
| 3 | Night share of delivered launch orders | 16.89% (29,343 / 173,726) | Night order count / all delivered launch orders |
| 4 | Night / day AOV (GMV) | ₹475.08 / ₹575.30 | `AVG(gmv)` grouped by `is_night` |
| 5 | Night / day on-time rate | 80.31% / 66.58% | `AVG(delivered_minutes <= promised_minutes)` grouped by `is_night` |
| 6 | Night / day contribution per order | **-₹21.52 / +₹97.17**; dollar-for-dollar refund sensitivity **-₹34.44 / +₹86.76** | Net goods revenue + delivery fee - rider - packaging - night-store costs, per order; refund sensitivity separate |
| 7 | Most negative city night margin | Hyderabad, -₹52.14 per order | City night contribution, including full fixed store-night cost |
| 8 | Night repeat rate | 85.72% (7,687 / 8,968 night customers) | Customers with 2+ night orders / customers with 1+ |
| 9 | Night / day refund rate | 2.72% / 1.81% | Linked refunded GMV / delivered GMV, grouped by `is_night` |
| 10 | Duplicate order rows removed | 3,702 | Raw rows - distinct `order_id` values |
| 11 | Raw rows timestamped in UTC | 102,224 | Raw `created_at` strings ending in `Z` |
| 12 | Night orders per assigned user, free / control; lift | 0.74671 / 0.65013; +14.85% | Night orders / all assigned users; relative lift = free / control - 1 |

## Experiment readout

The assignment has **21,098 free-delivery users** and **20,902 control users**. City mix differs by at most **0.50 percentage points** between arms, a useful basic randomization check. User is the analysis unit for frequency, conversion, and variable contribution per user. AOV and variable margin per order are compared across users who made a night purchase; these are conditional metrics and can be affected by treatment-driven selection.

| Outcome | Free delivery | Control | Difference (free - control) | 95% CI |
|---|---:|---:|---:|---:|
| Night orders / assigned user | 0.7467 | 0.6501 | +0.0966 | +0.0670 to +0.1262 |
| Night conversion | 21.53% | 21.18% | +0.35 pp | -0.43 to +1.14 pp |
| Night AOV among purchasers | ₹473.89 | ₹474.34 | -₹0.45 | -₹6.45 to +₹5.56 |
| Contribution / night order after store-night cost allocation (order-weighted) | -₹32.91 | -₹8.31 | -₹24.60 | Customer-level margin comparison: -₹24.68 (95% CI -₹26.33 to -₹23.03; p<0.001) |
| Variable contribution / assigned user | ₹27.82 | ₹40.30 | -₹12.48 | -₹14.16 to -₹10.80 |

The frequency difference is statistically clear under a large-sample Welch comparison (normal-approx p≈1.6e-10). Conversion and AOV differences are not statistically distinguishable from zero (p≈0.377 and p≈0.884). The weekly lift tapers from 36.57% to approximately zero; that pattern is consistent with novelty fading, but week-by-week estimates are noisier than the overall randomized comparison. For treatment/control margin, each active store-night cost is spread over that store-night's orders; any zero-order store-night cost is spread over night orders. This data has orders in all 896 enabled store-nights. Under that allocation, the order-weighted arm margins are -₹32.91 and -₹8.31. The overall night margin uses the full fixed cost.


Assignment balance checks: the sample-ratio test has p=0.34. Before launch, orders per assigned user were 3.408 in free delivery and 3.414 in control (p=0.83); pre-launch GMV p=0.53; city mix p=0.49. Signup date differs (Welch p=0.009; KS p=0.021): free-delivery users signed up about three days later on average. This is a small baseline imbalance to keep in mind when interpreting the experiment.

Weekly lift, weeks 1-8: 36.6%, 27.2%, 12.0%, 14.4%, 10.2%, 12.5%, 7.5%, -0.0%.

Daytime habit check: day orders per assigned user were 3.454 with free delivery and 3.421 in control (+1.0%, p=0.28), so there is no detectable daytime habit effect.

## Cleaning and definitions

1. Read 340,249 raw rows. Remove **3,702** repeated rows by `order_id` (there are 1,133 exact duplicate rows; the rest are mirrored app/legacy records). Their business fields match; canonical city comes from the provided city strings after alias normalization.
2. Interpret `created_at` values ending in `Z` as UTC and convert to Asia/Kolkata. Interpret naive values as IST. There are **102,224 UTC-stamped rows**.
3. Exclude `is_test=True`, cancelled orders, and refund rows from the delivered-order base. Refund rows are separate negative-GMV rows with an `-R` suffix; link them to the original delivered order and attribute them to the original order's date, city, and hour band.
4. Night means local hour 00:00 through 03:59. Launch means local time on or after 28 Sep 2026 00:00. On-time means delivered minutes no greater than promised minutes.
5. Net GMV is delivered GMV less linked refund GMV. Refund rate is positive refunded GMV divided by delivered GMV. AOV uses the delivered order's GMV before refunds.
6. Cost-sheet contribution is `22% × (GMV - discount) + delivery fee - rider cost by IST order hour - ₹7 packaging`. Night contribution additionally subtracts `₹2,300 × enabled stores × every launch night`, including zero-order store-nights, before dividing by night delivered orders. Refunds do not change the Q6 baseline. A separate sensitivity charges refunded GMV dollar-for-dollar against contribution, yielding night/day margins of -₹34.44/+₹86.76.


### Additional data-quality counts

- City spelling variants were present in **102,359 raw rows** and were normalized before aggregation.
- Test orders: **917 raw**, **900 after deduplication**.
- Refund rows: **10,128 raw**, **10,005 after deduplication**; refunds are linked to original delivered orders and kept separate from the delivered-order base.
- Cancelled rows: **8,793 raw**.
- Row flow: **340,249 raw → 336,547 after deduplication → 335,647 after removing tests → 325,642 after separating refunds → 316,981 delivered orders**.

## Contribution by city and hour band

Contribution per order since launch, in INR. Night includes allocated night-store costs; other bands use the cost-sheet variable contribution.

| Hour band | Bengaluru | Gurugram | Hyderabad | Mumbai |
|---|---:|---:|---:|---:|
| 00–04 | -1.77 | -50.65 | -52.14 | -9.41 |
| 06–12 | 97.70 | 98.12 | 96.94 | 97.62 |
| 12–17 | 99.50 | 99.33 | 98.11 | 98.39 |
| 17–22 | 96.97 | 98.04 | 97.99 | 97.74 |
| 22–24 | 88.85 | 90.26 | 91.37 | 90.41 |

## Risks and next checks

- Launch covers eight weeks, and the last observed date is 22 Nov. Results may not represent a full seasonal cycle.
- Refunds are attributed to the original order. This avoids shifting refund rates into the wrong launch period or hour band.
- Free delivery raises frequency but lowers contribution. The estimated frequency lift does not by itself show that incremental profit is positive.
- The confidence intervals are large-sample normal approximations to Welch mean comparisons. Validate with a customer-level bootstrap and pre-register the next experiment's primary metric before a high-stakes rollout.
- Store fixed costs are allocated over all enabled store-nights, including zero-order nights. Excluding those nights would overstate night economics.

## AI assistance and judgment

AI helped draft the cleaning and analysis code, SQL, dashboard, and report. An AI-assisted review flagged the refund-treatment mismatch; the cost-sheet Q6 baseline excludes refunds, with a separate full-refund sensitivity. I asked for the week-by-week lift and for the answer table, report, and dashboard to use one margin definition.

Checks performed: `analyze.py` was rerun from the raw data. The answer table and dashboard data were rebuilt from that run; the Q6 slice and weekly lift were checked against the dashboard output.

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
