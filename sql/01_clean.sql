-- Cleaning pipeline (DuckDB). Run from the repo root: python run_pipeline.py
CREATE OR REPLACE TABLE raw_orders AS
SELECT * FROM read_csv('data/raw/orders.csv', header=true, all_varchar=true);
CREATE OR REPLACE TABLE customers  AS SELECT * FROM read_csv_auto('data/raw/customers.csv');
CREATE OR REPLACE TABLE stores     AS SELECT * FROM read_csv_auto('data/raw/stores.csv');
CREATE OR REPLACE TABLE experiment AS SELECT * FROM read_csv_auto('data/raw/experiment_assignment.csv');
CREATE OR REPLACE TABLE rider_cost AS SELECT * FROM read_csv_auto('data/raw/cost_rider_by_hour.csv');

-- Fix 1: one timezone. Rows stamped '...Z' are UTC (all legacy_pos): add 5h30m to get IST.
-- Fix 2: canonical city names (13 spellings -> 4).
CREATE OR REPLACE TABLE typed AS
SELECT
  order_id, customer_id, store_id, rider_id, city AS city_raw,
  CASE lower(trim(city))
    WHEN 'bengaluru' THEN 'Bengaluru' WHEN 'bangalore' THEN 'Bengaluru' WHEN 'blr' THEN 'Bengaluru'
    WHEN 'mumbai' THEN 'Mumbai' WHEN 'bombay' THEN 'Mumbai'
    WHEN 'gurugram' THEN 'Gurugram' WHEN 'gurgaon' THEN 'Gurugram'
    WHEN 'hyderabad' THEN 'Hyderabad' WHEN 'hyd' THEN 'Hyderabad' END AS city,
  created_at AS created_at_raw, ends_with(created_at, 'Z') AS was_utc,
  replace(replace(created_at, 'T', ' '), 'Z', '')::TIMESTAMP
    + CASE WHEN ends_with(created_at, 'Z') THEN INTERVAL 330 MINUTE ELSE INTERVAL 0 MINUTE END AS created_ist,
  source_system, status, gmv::DOUBLE AS gmv, discount::DOUBLE AS discount,
  delivery_fee::DOUBLE AS delivery_fee, nullif(promo_code, '') AS promo_code,
  promised_minutes::INT AS promised_minutes, nullif(delivered_minutes, '')::DOUBLE AS delivered_minutes,
  lower(is_test) = 'true' AS is_test
FROM raw_orders;

-- Fix 3: duplicates. The same order arrives twice (exact copy, or app + legacy_pos copy that differ
-- only in city spelling / timezone). After fixes 1 and 2 the copies are identical, so keep one per order_id.
CREATE OR REPLACE TABLE dedup AS
SELECT * FROM typed
QUALIFY row_number() OVER (PARTITION BY order_id ORDER BY was_utc, city_raw) = 1;

-- Fix 4: test orders (is_test, GMV = 1, customer C_TEST_QA).
CREATE OR REPLACE TABLE no_test AS SELECT * FROM dedup WHERE NOT is_test;

-- Fix 5: refunds are negative rows with id '<order_id>-R', stamped 6h after the order.
-- Fold them onto the parent so a refund counts in the parent's day/night bucket.
CREATE OR REPLACE TABLE refunds AS
SELECT regexp_replace(order_id, '-R$', '') AS order_id, -gmv AS refund_amt, created_ist AS refunded_at
FROM no_test WHERE status = 'REFUNDED';

-- Analysis table: delivered, de-duplicated, non-test orders with costs attached.
-- Night store cost (cost sheet): INR 2300 per night-enabled store per night, spread over that
-- store-night's orders. Store-nights with no orders are spread over all night orders so none is lost.
CREATE OR REPLACE TABLE orders_clean AS
WITH base AS (
  SELECT o.*, coalesce(r.refund_amt, 0) AS refund_amt,
         hour(o.created_ist) AS hr, hour(o.created_ist) < 4 AS is_night,
         o.created_ist >= TIMESTAMP '2026-09-28' AS since_launch,
         CAST(floor(date_diff('day', DATE '2026-08-03', o.created_ist::DATE) / 7) AS INT) + 1 AS week_no
  FROM no_test o LEFT JOIN refunds r USING (order_id)
  WHERE o.status = 'DELIVERED'
), store_night AS (
  SELECT store_id, created_ist::DATE AS d, count(*) AS n FROM base WHERE is_night AND since_launch GROUP BY 1, 2
), empty_cost AS (   -- cost of night-enabled store-nights with zero orders, per night order
  SELECT ((SELECT count(*) FROM stores WHERE night_enabled)
          * (date_diff('day', DATE '2026-09-28', (SELECT max(created_ist)::DATE FROM base)) + 1)
          - (SELECT count(*) FROM store_night)) * 2300.0 / (SELECT sum(n) FROM store_night) AS per_order
), costed AS (
  SELECT b.*, e.experiment_group,
    (0.22 * (b.gmv - b.discount) + b.delivery_fee)::DOUBLE AS net_revenue,
    c.rider_cost_per_order::DOUBLE AS rider_cost, 7.0::DOUBLE AS packaging_cost,
    CASE WHEN b.is_night AND b.since_launch THEN 2300.0 / s.n + x.per_order ELSE 0 END::DOUBLE AS night_store_cost
  FROM base b
  CROSS JOIN empty_cost x
  JOIN rider_cost c ON c.hour = b.hr
  LEFT JOIN store_night s ON s.store_id = b.store_id AND s.d = b.created_ist::DATE
  LEFT JOIN experiment e USING (customer_id)
)
SELECT order_id, customer_id, store_id, rider_id, city, created_ist, week_no, hr,
  CASE WHEN hr < 4 THEN '00-04 Night' WHEN hr < 8 THEN '04-08' WHEN hr < 12 THEN '08-12'
       WHEN hr < 16 THEN '12-16' WHEN hr < 20 THEN '16-20' ELSE '20-24' END AS hour_band,
  is_night, since_launch, experiment_group, gmv, discount, delivery_fee, promo_code,
  promised_minutes, delivered_minutes, delivered_minutes <= promised_minutes AS on_time,
  refund_amt, net_revenue, rider_cost, packaging_cost, night_store_cost,
  net_revenue - rider_cost - packaging_cost - night_store_cost AS cm
FROM costed;

-- Audit trail: row counts at each cleaning step.
CREATE OR REPLACE TABLE cleaning_log AS
SELECT * FROM (VALUES
 (0, 'Raw rows', (SELECT count(*) FROM raw_orders)),
 (1, 'After de-duplication (UTC and city fixed first)', (SELECT count(*) FROM dedup)),
 (2, 'After removing test orders', (SELECT count(*) FROM no_test)),
 (3, 'After folding refund rows onto parent orders', (SELECT count(*) FROM no_test WHERE status <> 'REFUNDED')),
 (4, 'Delivered orders (analysis table)', (SELECT count(*) FROM orders_clean))
) t(step, stage, row_count);
