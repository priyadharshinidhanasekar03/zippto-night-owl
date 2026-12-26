# Answer table

Queries run on `orders_clean`, built by [`sql/01_clean.sql`](sql/01_clean.sql).

| # | Question | Answer |
|---|---|---|
| 1 | Delivered orders, 16 weeks | 316,981 |
| 2 | Net GMV by city since launch | 1. Bengaluru ₹32,123,771.74<br/>2. Mumbai ₹29,164,027.49<br/>3. Gurugram ₹17,017,372.66<br/>4. Hyderabad ₹16,815,852.52 |
| 3 | Night share of orders | 16.89% |
| 4 | AOV night / day | Night ₹475.08, day ₹575.30 |
| 5 | On-time % night / day | Night 80.31%, day 66.58% |
| 6 | Contribution margin per order | Night −₹21.52, day ₹97.17 |
| 7 | Worst city per night order | Hyderabad (−₹52.14) |
| 8 | Night repeat rate | 85.72% |
| 9 | Refund rate night / day | Night 2.719%, day 1.81% |
| 10 | Duplicate rows removed | 3,702 |
| 11 | Raw rows in UTC | 102,224 |
| 12 | Night orders per assigned user | Control 0.6501, free 0.7467; lift +14.85% |

## Q1. Delivered orders, 16 weeks

```sql
SELECT count(*) AS delivered_orders FROM orders_clean;
```

## Q2. Net GMV by city since launch

```sql
SELECT rank() OVER (ORDER BY sum(gmv - refund_amt) DESC) AS rank, city, round(sum(gmv - refund_amt), 2) AS net_gmv
FROM orders_clean WHERE since_launch GROUP BY city ORDER BY rank;
```

## Q3. Night share of orders

```sql
SELECT round(100.0 * avg(is_night::INT), 2) AS night_share_pct FROM orders_clean WHERE since_launch;
```

## Q4. AOV night / day

```sql
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS period, round(avg(gmv), 2) AS aov
FROM orders_clean WHERE since_launch GROUP BY 1 ORDER BY 1 DESC;
```

## Q5. On-time % night / day

```sql
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS period, round(100.0 * avg(on_time::INT), 2) AS on_time_pct
FROM orders_clean WHERE since_launch GROUP BY 1 ORDER BY 1 DESC;
```

## Q6. Contribution margin per order

```sql
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS period, round(avg(cm), 2) AS cm_per_order
FROM orders_clean WHERE since_launch GROUP BY 1 ORDER BY 1 DESC;
```

## Q7. Worst city per night order

```sql
WITH o AS (
  SELECT city, count(*) AS n, sum(net_revenue - rider_cost - packaging_cost) AS pre_store
  FROM orders_clean WHERE since_launch AND is_night GROUP BY city
), s AS (
  SELECT city, count(*) * 2300.0 * (SELECT date_diff('day', DATE '2026-09-28', max(created_ist)::DATE) + 1 FROM orders_clean) AS store_cost
  FROM stores WHERE night_enabled GROUP BY city
)
SELECT city, round((pre_store - store_cost) / n, 2) AS cm_per_night_order, n AS night_orders
FROM o JOIN s USING (city) ORDER BY cm_per_night_order;
```

## Q8. Night repeat rate

```sql
WITH c AS (SELECT customer_id, count(*) AS n FROM orders_clean WHERE since_launch AND is_night GROUP BY 1)
SELECT round(100.0 * avg((n >= 2)::INT), 2) AS night_repeat_pct, count(*) AS night_customers FROM c;
```

## Q9. Refund rate night / day

```sql
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS period, round(100.0 * sum(refund_amt) / sum(gmv), 3) AS refund_rate_pct
FROM orders_clean WHERE since_launch GROUP BY 1 ORDER BY 1 DESC;
```

## Q10. Duplicate rows removed

```sql
SELECT (SELECT count(*) FROM typed) - (SELECT count(*) FROM dedup) AS duplicate_rows_removed;
```

## Q11. Raw rows in UTC

```sql
SELECT count(*) AS utc_rows FROM raw_orders WHERE ends_with(created_at, 'Z');
```

## Q12. Night orders per assigned user

```sql
WITH u AS (
  SELECT e.experiment_group, e.customer_id, count(o.order_id) AS n
  FROM experiment e LEFT JOIN orders_clean o
    ON o.customer_id = e.customer_id AND o.is_night AND o.since_launch
  GROUP BY 1, 2
), g AS (SELECT experiment_group, count(*) AS users, sum(n) AS night_orders, avg(n) AS per_user FROM u GROUP BY 1)
SELECT experiment_group, users, night_orders, round(per_user, 4) AS night_orders_per_user,
  round(100 * (per_user / max(per_user) FILTER (WHERE experiment_group = 'control') OVER () - 1), 2) AS lift_vs_control_pct
FROM g ORDER BY experiment_group;
```
