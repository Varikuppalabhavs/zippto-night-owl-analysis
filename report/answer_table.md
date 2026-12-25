# The 12 business questions

All figures use cleaned delivered orders and IST. Currency: INR.

## Q1. Delivered orders after cleaning (all 16 weeks)

delivered_orders: 316981

```sql
SELECT COUNT(*) AS delivered_orders FROM delivered_orders;
```

## Q2. Net GMV by city since launch, ranked

city: Bengaluru, net_gmv_inr: 32123771.74; city: Mumbai, net_gmv_inr: 29164027.49; city: Gurugram, net_gmv_inr: 17017372.66; city: Hyderabad, net_gmv_inr: 16815852.52

```sql
SELECT city, ROUND(SUM(net_gmv), 2) AS net_gmv_inr
FROM launch_orders GROUP BY city ORDER BY SUM(net_gmv) DESC;
```

## Q3. Night share of orders since launch (%)

night_share_pct: 16.89

```sql
SELECT ROUND(100.0 * SUM(is_night) / COUNT(*), 2) AS night_share_pct
FROM launch_orders;
```

## Q4. Average order value (gross GMV) by hour band

hour_band: Day, aov_inr: 575.3; hour_band: Night, aov_inr: 475.08

```sql
SELECT hour_band, ROUND(AVG(gmv), 2) AS aov_inr
FROM launch_orders GROUP BY hour_band;
```

## Q5. On-time delivery (%) by hour band

hour_band: Day, on_time_pct: 66.58; hour_band: Night, on_time_pct: 80.31

```sql
SELECT hour_band,
       ROUND(100.0 * AVG(CASE WHEN delivered_minutes <= promised_minutes
                              THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct
FROM launch_orders GROUP BY hour_band;
```

## Q6. Contribution margin per order by hour band

hour_band: Day, margin_per_order_inr: 97.17; hour_band: Night, margin_per_order_inr: -21.52

```sql
SELECT hour_band,
       ROUND(SUM(contribution_margin) / NULLIF(SUM(orders), 0), 2)
           AS margin_per_order_inr
FROM unit_economics_city_band GROUP BY hour_band;
```

## Q7. City with most negative night contribution margin per order

city: Hyderabad, margin_per_order_inr: -52.14

```sql
SELECT city, ROUND(margin_per_order, 2) AS margin_per_order_inr
FROM unit_economics_city_band WHERE hour_band = 'Night' AND orders > 0
ORDER BY margin_per_order ASC LIMIT 1;
```

## Q8. Night repeat rate (%)

night_customers: 8968, repeat_customers: 7687, repeat_rate_pct: 85.72

```sql
WITH per_customer AS (
    SELECT customer_id, COUNT(*) AS night_orders
    FROM launch_orders WHERE is_night = 1 GROUP BY customer_id
)
SELECT COUNT(*) AS night_customers,
       SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS repeat_customers,
       ROUND(100.0 * AVG(CASE WHEN night_orders >= 2 THEN 1.0 ELSE 0.0 END), 2)
           AS repeat_rate_pct
FROM per_customer;
```

## Q9. Refund rate (% of gross GMV) by hour band

hour_band: Day, refund_rate_pct: 1.81; hour_band: Night, refund_rate_pct: 2.72

```sql
SELECT hour_band, ROUND(100.0 * SUM(refund_gmv) / SUM(gmv), 2) AS refund_rate_pct
FROM launch_orders GROUP BY hour_band;
```

## Q10. Duplicate rows removed

duplicate_rows_removed: 3691

```sql
SELECT value AS duplicate_rows_removed FROM cleaning_log
WHERE metric = 'total_duplicate_rows_removed';
```

## Q11. Raw rows with UTC timestamps

raw_utc_rows: 102224

```sql
SELECT value AS raw_utc_rows FROM cleaning_log WHERE metric = 'raw_utc_rows';
```

## Q12. Night orders per assigned user and free-delivery lift (%)

experiment_group: control, assigned_users: 20902, night_orders: 13589, night_orders_per_user: 0.650129; experiment_group: free_delivery, assigned_users: 21098, night_orders: 15754, night_orders_per_user: 0.746706, lift_pct_vs_control: 14.85

```sql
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
```
