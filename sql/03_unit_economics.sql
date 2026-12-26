-- Margin build-up per order since launch. Each block starts with "-- name:"
-- name: by_hour_band
SELECT hour_band, count(*) AS orders, round(avg(gmv),2) AS gmv, round(avg(discount),2) AS discount,
  round(avg(net_revenue),2) AS net_revenue, round(avg(rider_cost),2) AS rider, round(avg(packaging_cost),2) AS packaging,
  round(avg(night_store_cost),2) AS night_store, round(avg(cm),2) AS cm_per_order, round(sum(cm),0) AS total_cm
FROM orders_clean WHERE since_launch GROUP BY 1 ORDER BY 1;
-- name: by_city_period
WITH s AS (SELECT city, count(*)*2300.0*56 AS store_cost FROM stores WHERE night_enabled GROUP BY city),
o AS (SELECT city, is_night, count(*) AS orders, sum(net_revenue) AS rev, sum(rider_cost) AS rider, sum(packaging_cost) AS pack
      FROM orders_clean WHERE since_launch GROUP BY 1,2)
SELECT city, CASE WHEN is_night THEN 'night' ELSE 'day' END AS period, orders, round(rev/orders,2) AS net_revenue,
  round(rider/orders,2) AS rider, round(pack/orders,2) AS packaging,
  round(CASE WHEN is_night THEN store_cost/orders ELSE 0 END,2) AS night_store,
  round((rev-rider-pack-CASE WHEN is_night THEN store_cost ELSE 0 END)/orders,2) AS cm_per_order,
  round(rev-rider-pack-CASE WHEN is_night THEN store_cost ELSE 0 END,0) AS total_cm
FROM o JOIN s USING (city) ORDER BY period DESC, cm_per_order;
-- name: by_store_night
SELECT store_id, city, count(*) AS night_orders, round(count(*)/56.0,1) AS orders_per_night,
  round((sum(net_revenue - rider_cost - packaging_cost) - 56*2300.0)/count(*),2) AS cm_per_order,
  round(sum(net_revenue - rider_cost - packaging_cost) - 56*2300.0,0) AS total_cm
FROM orders_clean WHERE since_launch AND is_night GROUP BY 1,2 ORDER BY cm_per_order;
-- name: by_group_night
SELECT experiment_group, count(*) AS orders, round(avg(gmv),2) AS aov, round(avg(delivery_fee),2) AS fee,
  round(avg(discount),2) AS discount, round(avg(net_revenue),2) AS net_revenue, round(avg(cm),2) AS cm_per_order
FROM orders_clean WHERE since_launch AND is_night GROUP BY 1 ORDER BY 1;
-- name: refund_sensitivity
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS period, round(avg(cm),2) AS cm_per_order,
  round(avg(cm - 0.22*refund_amt),2) AS cm_if_margin_reversed, round(avg(cm - refund_amt),2) AS cm_if_full_refund_cost
FROM orders_clean WHERE since_launch GROUP BY 1 ORDER BY 1 DESC;
-- name: weekly
SELECT week_no, CASE WHEN is_night THEN 'night' ELSE 'day' END AS period, count(*) AS orders, round(avg(cm),2) AS cm_per_order
FROM orders_clean WHERE since_launch GROUP BY 1,2 ORDER BY 1,2;
