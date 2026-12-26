-- The 12 business questions. Each query starts with "-- Qn:"
-- Q1: delivered orders after cleaning
SELECT count(*) AS delivered_orders FROM orders_clean;
-- Q2: net GMV by city since launch, ranked
SELECT rank() OVER (ORDER BY sum(gmv - refund_amt) DESC) AS rank, city, round(sum(gmv - refund_amt), 2) AS net_gmv
FROM orders_clean WHERE since_launch GROUP BY city ORDER BY rank;
-- Q3: night share of orders since launch (%)
SELECT round(100.0 * avg(is_night::INT), 2) AS night_share_pct FROM orders_clean WHERE since_launch;
-- Q4: AOV (GMV) night vs day since launch
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS period, round(avg(gmv), 2) AS aov
FROM orders_clean WHERE since_launch GROUP BY 1 ORDER BY 1 DESC;
-- Q5: on-time % night vs day since launch
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS period, round(100.0 * avg(on_time::INT), 2) AS on_time_pct
FROM orders_clean WHERE since_launch GROUP BY 1 ORDER BY 1 DESC;
-- Q6: contribution margin per order night vs day since launch
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS period, round(avg(cm), 2) AS cm_per_order
FROM orders_clean WHERE since_launch GROUP BY 1 ORDER BY 1 DESC;
-- Q7: city with the most negative margin per night order (each city bears its own store-night cost)
WITH o AS (
  SELECT city, count(*) AS n, sum(net_revenue - rider_cost - packaging_cost) AS pre_store
  FROM orders_clean WHERE since_launch AND is_night GROUP BY city
), s AS (
  SELECT city, count(*) * 2300.0 * (SELECT date_diff('day', DATE '2026-09-28', max(created_ist)::DATE) + 1 FROM orders_clean) AS store_cost
  FROM stores WHERE night_enabled GROUP BY city
)
SELECT city, round((pre_store - store_cost) / n, 2) AS cm_per_night_order, n AS night_orders
FROM o JOIN s USING (city) ORDER BY cm_per_night_order;
-- Q8: night repeat rate (%)
WITH c AS (SELECT customer_id, count(*) AS n FROM orders_clean WHERE since_launch AND is_night GROUP BY 1)
SELECT round(100.0 * avg((n >= 2)::INT), 2) AS night_repeat_pct, count(*) AS night_customers FROM c;
-- Q9: refund rate (refunded GMV / GMV) night vs day since launch
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS period, round(100.0 * sum(refund_amt) / sum(gmv), 3) AS refund_rate_pct
FROM orders_clean WHERE since_launch GROUP BY 1 ORDER BY 1 DESC;
-- Q10: duplicate rows removed
SELECT (SELECT count(*) FROM typed) - (SELECT count(*) FROM dedup) AS duplicate_rows_removed;
-- Q11: raw rows stamped in UTC
SELECT count(*) AS utc_rows FROM raw_orders WHERE ends_with(created_at, 'Z');
-- Q12: night orders per assigned user since launch, by experiment group
WITH u AS (
  SELECT e.experiment_group, e.customer_id, count(o.order_id) AS n
  FROM experiment e LEFT JOIN orders_clean o
    ON o.customer_id = e.customer_id AND o.is_night AND o.since_launch
  GROUP BY 1, 2
), g AS (SELECT experiment_group, count(*) AS users, sum(n) AS night_orders, avg(n) AS per_user FROM u GROUP BY 1)
SELECT experiment_group, users, night_orders, round(per_user, 4) AS night_orders_per_user,
  round(100 * (per_user / max(per_user) FILTER (WHERE experiment_group = 'control') OVER () - 1), 2) AS lift_vs_control_pct
FROM g ORDER BY experiment_group;
