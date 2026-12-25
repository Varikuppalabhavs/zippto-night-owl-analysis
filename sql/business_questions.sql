-- Run after initializing the source tables with analyze_core.py.

CREATE VIEW refunds AS
SELECT base_order_id, SUM(-gmv) AS refund_gmv
FROM orders
WHERE status = 'REFUNDED'
GROUP BY base_order_id;

CREATE VIEW delivered_orders AS
SELECT o.*,
       CASE WHEN o.is_night = 1 THEN 'Night' ELSE 'Day' END AS hour_band,
       COALESCE(f.refund_gmv, 0) AS refund_gmv,
       o.gmv - COALESCE(f.refund_gmv, 0) AS net_gmv,
       c.gross_margin_on_goods * (o.gmv - o.discount) AS goods_margin,
       c.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee AS net_revenue,
       r.rider_cost_per_order AS rider_cost,
       c.packaging_cost_per_order AS packaging_cost,
       c.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee
           - r.rider_cost_per_order - c.packaging_cost_per_order AS variable_margin
FROM orders o
LEFT JOIN refunds f ON o.base_order_id = f.base_order_id
LEFT JOIN rider_cost r ON o.order_hour_ist = r.hour
CROSS JOIN cost_config c
WHERE o.status = 'DELIVERED';

CREATE VIEW launch_orders AS
SELECT * FROM delivered_orders WHERE since_launch = 1;

-- Calendar x enabled stores: fixed costs exist even on nights with no orders.
CREATE VIEW store_nights AS
WITH RECURSIVE dates(night_date) AS (
    SELECT '2026-09-28'
    UNION ALL
    SELECT date(night_date, '+1 day')
    FROM dates
    WHERE night_date < (SELECT MAX(order_date_ist) FROM launch_orders)
),
night_counts AS (
    SELECT store_id, order_date_ist, COUNT(*) AS night_orders
    FROM launch_orders
    WHERE is_night = 1
    GROUP BY store_id, order_date_ist
)
SELECT s.store_id, s.city, d.night_date,
       COALESCE(n.night_orders, 0) AS night_orders,
       c.night_store_cost_per_store_per_night_inr AS store_cost
FROM stores s
CROSS JOIN dates d
CROSS JOIN cost_config c
LEFT JOIN night_counts n
    ON s.store_id = n.store_id AND d.night_date = n.order_date_ist
WHERE s.night_enabled = 1;

CREATE VIEW unit_economics_city_band AS
WITH sales AS (
    SELECT city, hour_band, COUNT(*) AS orders,
           SUM(gmv) AS gmv, SUM(refund_gmv) AS refund_gmv,
           SUM(net_gmv) AS net_gmv, SUM(discount) AS discounts,
           SUM(goods_margin) AS goods_margin,
           SUM(delivery_fee) AS delivery_fees,
           SUM(net_revenue) AS net_revenue,
           SUM(rider_cost) AS rider_cost,
           SUM(packaging_cost) AS packaging_cost,
           SUM(variable_margin) AS variable_margin
    FROM launch_orders
    GROUP BY city, hour_band
),
fixed AS (
    SELECT city, SUM(store_cost) AS store_cost
    FROM store_nights GROUP BY city
),
bands AS (
    SELECT 'Night' AS hour_band UNION ALL SELECT 'Day'
),
grid AS (
    SELECT DISTINCT s.city, b.hour_band
    FROM stores s CROSS JOIN bands b
),
totals AS (
    SELECT g.city, g.hour_band, COALESCE(a.orders, 0) AS orders,
           COALESCE(a.gmv, 0) AS gmv,
           COALESCE(a.refund_gmv, 0) AS refund_gmv,
           COALESCE(a.net_gmv, 0) AS net_gmv,
           COALESCE(a.discounts, 0) AS discounts,
           COALESCE(a.goods_margin, 0) AS goods_margin,
           COALESCE(a.delivery_fees, 0) AS delivery_fees,
           COALESCE(a.net_revenue, 0) AS net_revenue,
           COALESCE(a.rider_cost, 0) AS rider_cost,
           COALESCE(a.packaging_cost, 0) AS packaging_cost,
           COALESCE(a.variable_margin, 0) AS variable_margin,
           CASE WHEN g.hour_band = 'Night'
                THEN COALESCE(f.store_cost, 0) ELSE 0 END AS store_cost
    FROM grid g
    LEFT JOIN sales a ON g.city = a.city AND g.hour_band = a.hour_band
    LEFT JOIN fixed f ON g.city = f.city
)
SELECT t.*,
       variable_margin - store_cost AS contribution_margin,
       (variable_margin - store_cost) / NULLIF(orders, 0) AS margin_per_order,
       -- Separate sensitivity, not a replacement for the cost-sheet definition.
       variable_margin - store_cost
           - c.gross_margin_on_goods * refund_gmv AS refund_adjusted_margin,
       (variable_margin - store_cost - c.gross_margin_on_goods * refund_gmv)
           / NULLIF(orders, 0) AS refund_adjusted_margin_per_order
FROM totals t CROSS JOIN cost_config c;

-- Q1: Delivered orders after cleaning (all 16 weeks)
SELECT COUNT(*) AS delivered_orders FROM delivered_orders;

-- Q2: Net GMV by city since launch, ranked
SELECT city, ROUND(SUM(net_gmv), 2) AS net_gmv_inr
FROM launch_orders GROUP BY city ORDER BY SUM(net_gmv) DESC;

-- Q3: Night share of orders since launch (%)
SELECT ROUND(100.0 * SUM(is_night) / COUNT(*), 2) AS night_share_pct
FROM launch_orders;

-- Q4: Average order value (gross GMV) by hour band
SELECT hour_band, ROUND(AVG(gmv), 2) AS aov_inr
FROM launch_orders GROUP BY hour_band;

-- Q5: On-time delivery (%) by hour band
SELECT hour_band,
       ROUND(100.0 * AVG(CASE WHEN delivered_minutes <= promised_minutes
                              THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct
FROM launch_orders GROUP BY hour_band;

-- Q6: Contribution margin per order by hour band
SELECT hour_band,
       ROUND(SUM(contribution_margin) / NULLIF(SUM(orders), 0), 2)
           AS margin_per_order_inr
FROM unit_economics_city_band GROUP BY hour_band;

-- Q7: City with most negative night contribution margin per order
SELECT city, ROUND(margin_per_order, 2) AS margin_per_order_inr
FROM unit_economics_city_band WHERE hour_band = 'Night' AND orders > 0
ORDER BY margin_per_order ASC LIMIT 1;

-- Q8: Night repeat rate (%)
WITH per_customer AS (
    SELECT customer_id, COUNT(*) AS night_orders
    FROM launch_orders WHERE is_night = 1 GROUP BY customer_id
)
SELECT COUNT(*) AS night_customers,
       SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS repeat_customers,
       ROUND(100.0 * AVG(CASE WHEN night_orders >= 2 THEN 1.0 ELSE 0.0 END), 2)
           AS repeat_rate_pct
FROM per_customer;

-- Q9: Refund rate (% of gross GMV) by hour band
SELECT hour_band, ROUND(100.0 * SUM(refund_gmv) / SUM(gmv), 2) AS refund_rate_pct
FROM launch_orders GROUP BY hour_band;

-- Q10: Duplicate rows removed
SELECT value AS duplicate_rows_removed FROM cleaning_log
WHERE metric = 'total_duplicate_rows_removed';

-- Q11: Raw rows with UTC timestamps
SELECT value AS raw_utc_rows FROM cleaning_log WHERE metric = 'raw_utc_rows';

-- Q12: Night orders per assigned user and free-delivery lift (%)
WITH night_counts AS (
    SELECT customer_id, COUNT(*) AS night_orders
    FROM launch_orders WHERE is_night = 1 GROUP BY customer_id
),
per_group AS (
    SELECT a.experiment_group, COUNT(*) AS assigned_users,
           SUM(COALESCE(n.night_orders, 0)) AS night_orders,
           AVG(1.0 * COALESCE(n.night_orders, 0)) AS orders_per_user
    FROM experiment_assignment a
    LEFT JOIN night_counts n ON a.customer_id = n.customer_id
    GROUP BY a.experiment_group
)
SELECT experiment_group, assigned_users, night_orders,
       ROUND(orders_per_user, 6) AS night_orders_per_user,
       CASE WHEN experiment_group = 'free_delivery' THEN
         ROUND(100.0 * (orders_per_user /
           (SELECT orders_per_user FROM per_group WHERE experiment_group = 'control')
           - 1), 2)
       END AS lift_pct_vs_control
FROM per_group ORDER BY experiment_group;

-- M2: aggregated margin by band

SELECT hour_band, SUM(orders) AS orders,
       SUM(gmv) AS gmv, SUM(refund_gmv) AS refund_gmv, SUM(net_gmv) AS net_gmv,
       SUM(discounts) AS discounts, SUM(goods_margin) AS goods_margin,
       SUM(delivery_fees) AS delivery_fees, SUM(net_revenue) AS net_revenue,
       SUM(rider_cost) AS rider_cost, SUM(packaging_cost) AS packaging_cost,
       SUM(variable_margin) AS variable_margin, SUM(store_cost) AS store_cost,
       SUM(contribution_margin) AS contribution_margin,
       SUM(contribution_margin) / NULLIF(SUM(orders), 0) AS margin_per_order,
       SUM(refund_adjusted_margin) AS refund_adjusted_margin,
       SUM(refund_adjusted_margin) / NULLIF(SUM(orders), 0)
           AS refund_adjusted_margin_per_order
FROM unit_economics_city_band GROUP BY hour_band;
