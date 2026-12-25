"""Zippto Night Owl: M2 unit economics and M3 business questions.

Run from the existing repo: py src/analyze_core.py
Requires pandas (already used by clean_data.py); sqlite3 is built in.
"""
import json
import sqlite3
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw"
CLEANED = ROOT / "data/cleaned"
SQL_DIR = ROOT / "sql"
REPORT = ROOT / "report"

# All monetary amounts are INR. Refunds inherit the original order's city,
# hour band and week, even if the refund was recorded later.
SETUP_SQL = """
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
"""

QUERIES = [
    ("Q1", "Delivered orders after cleaning (all 16 weeks)", """
SELECT COUNT(*) AS delivered_orders FROM delivered_orders;
"""),
    ("Q2", "Net GMV by city since launch, ranked", """
SELECT city, ROUND(SUM(net_gmv), 2) AS net_gmv_inr
FROM launch_orders GROUP BY city ORDER BY SUM(net_gmv) DESC;
"""),
    ("Q3", "Night share of orders since launch (%)", """
SELECT ROUND(100.0 * SUM(is_night) / COUNT(*), 2) AS night_share_pct
FROM launch_orders;
"""),
    ("Q4", "Average order value (gross GMV) by hour band", """
SELECT hour_band, ROUND(AVG(gmv), 2) AS aov_inr
FROM launch_orders GROUP BY hour_band;
"""),
    ("Q5", "On-time delivery (%) by hour band", """
SELECT hour_band,
       ROUND(100.0 * AVG(CASE WHEN delivered_minutes <= promised_minutes
                              THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct
FROM launch_orders GROUP BY hour_band;
"""),
    ("Q6", "Contribution margin per order by hour band", """
SELECT hour_band,
       ROUND(SUM(contribution_margin) / NULLIF(SUM(orders), 0), 2)
           AS margin_per_order_inr
FROM unit_economics_city_band GROUP BY hour_band;
"""),
    ("Q7", "City with most negative night contribution margin per order", """
SELECT city, ROUND(margin_per_order, 2) AS margin_per_order_inr
FROM unit_economics_city_band WHERE hour_band = 'Night' AND orders > 0
ORDER BY margin_per_order ASC LIMIT 1;
"""),
    ("Q8", "Night repeat rate (%)", """
WITH per_customer AS (
    SELECT customer_id, COUNT(*) AS night_orders
    FROM launch_orders WHERE is_night = 1 GROUP BY customer_id
)
SELECT COUNT(*) AS night_customers,
       SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS repeat_customers,
       ROUND(100.0 * AVG(CASE WHEN night_orders >= 2 THEN 1.0 ELSE 0.0 END), 2)
           AS repeat_rate_pct
FROM per_customer;
"""),
    ("Q9", "Refund rate (% of gross GMV) by hour band", """
SELECT hour_band, ROUND(100.0 * SUM(refund_gmv) / SUM(gmv), 2) AS refund_rate_pct
FROM launch_orders GROUP BY hour_band;
"""),
    ("Q10", "Duplicate rows removed", """
SELECT value AS duplicate_rows_removed FROM cleaning_log
WHERE metric = 'total_duplicate_rows_removed';
"""),
    ("Q11", "Raw rows with UTC timestamps", """
SELECT value AS raw_utc_rows FROM cleaning_log WHERE metric = 'raw_utc_rows';
"""),
    ("Q12", "Night orders per assigned user and free-delivery lift (%)", """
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
"""),
]

BAND_SQL = """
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
"""


def build_database():
    """Load the existing cleaned file plus original small reference tables."""
    con = sqlite3.connect(":memory:")
    orders = pd.read_csv(CLEANED / "orders_cleaned.csv", low_memory=False)
    for col in ("is_night", "since_launch"):
        # Explicit conversion avoids treating the string 'False' as True.
        mapped = orders[col].astype(str).str.lower().map(
            {"true": 1, "false": 0, "1": 1, "0": 0}
        )
        if mapped.isna().any():
            raise ValueError(f"Invalid boolean values in {col}")
        orders[col] = mapped.astype(int)
    assert orders["order_id"].is_unique, "Duplicate IDs remain"
    assert orders["created_at_ist"].notna().all(), "Invalid timestamps remain"
    assert orders["city"].notna().all(), "Unmapped cities remain"
    orders.to_sql("orders", con, index=False)
    con.execute("CREATE INDEX idx_orders_base ON orders(base_order_id)")
    con.execute("CREATE INDEX idx_orders_status ON orders(status)")

    stores = pd.read_csv(RAW / "stores.csv")
    stores["night_enabled"] = (
        stores["night_enabled"].astype(str).str.lower().map({"true": 1, "false": 0})
    )
    stores.to_sql("stores", con, index=False)
    pd.read_csv(RAW / "cost_rider_by_hour.csv").to_sql("rider_cost", con, index=False)
    assignments = pd.read_csv(RAW / "experiment_assignment.csv")
    assert assignments["customer_id"].is_unique, "Multiple assignment rows per customer"
    assignments.to_sql("experiment_assignment", con, index=False)
    costs = json.loads((RAW / "cost_sheet.json").read_text(encoding="utf-8"))
    pd.DataFrame([costs]).to_sql("cost_config", con, index=False)
    audit = json.loads((CLEANED / "cleaning_log.json").read_text(encoding="utf-8"))
    pd.DataFrame(list(audit.items()), columns=["metric", "value"]).to_sql(
        "cleaning_log", con, index=False
    )
    con.executescript(SETUP_SQL)
    return con


def main():
    SQL_DIR.mkdir(parents=True, exist_ok=True)
    REPORT.mkdir(parents=True, exist_ok=True)
    with build_database() as con:
        # Validate that all delivered orders have known rider costs, valid
        # service times and assignments; refunds all link back to deliveries.
        assert con.execute(
            """SELECT COUNT(*) FROM delivered_orders
               WHERE rider_cost IS NULL OR delivered_minutes IS NULL
                  OR promised_minutes IS NULL"""
        ).fetchone()[0] == 0
        assert con.execute(
            """SELECT COUNT(*) FROM launch_orders o
               LEFT JOIN experiment_assignment a USING(customer_id)
               WHERE a.customer_id IS NULL"""
        ).fetchone()[0] == 0
        assert con.execute(
            """SELECT COUNT(*) FROM refunds f LEFT JOIN delivered_orders o
               ON f.base_order_id = o.base_order_id WHERE o.order_id IS NULL"""
        ).fetchone()[0] == 0
        city_band = pd.read_sql_query(
            "SELECT * FROM unit_economics_city_band ORDER BY city, hour_band", con
        )
        band = pd.read_sql_query(BAND_SQL, con)
        store_nights = pd.read_sql_query(
            "SELECT * FROM store_nights ORDER BY night_date, store_id", con
        )
        # Reconciliation: counts and all fixed costs must add up.
        assert city_band["orders"].sum() == con.execute(
            "SELECT COUNT(*) FROM launch_orders"
        ).fetchone()[0]
        assert city_band["store_cost"].sum() == store_nights["store_cost"].sum()
        assert abs(city_band["contribution_margin"].sum() -
                   (city_band["net_revenue"].sum() - city_band["rider_cost"].sum()
                    - city_band["packaging_cost"].sum() - store_nights["store_cost"].sum())) < 0.01
        assert store_nights["night_orders"].sum() == con.execute(
            "SELECT COUNT(*) FROM launch_orders WHERE is_night = 1"
        ).fetchone()[0]

        city_band.round(4).to_csv(CLEANED / "unit_economics_by_city_band.csv", index=False)
        band.round(4).to_csv(CLEANED / "unit_economics_by_band.csv", index=False)
        store_nights.to_csv(CLEANED / "store_nights.csv", index=False)

        table = []
        sql_text = ["-- Run after initializing the source tables with analyze_core.py.", SETUP_SQL]
        md = ["# The 12 business questions", "",
              "All figures use cleaned delivered orders and IST. Currency: INR.", ""]
        for number, question, query in QUERIES:
            result = pd.read_sql_query(query, con)
            answer = "; ".join(
                ", ".join(f"{k}: {v}" for k, v in row.items() if pd.notna(v))
                for row in result.to_dict(orient="records")
            )
            table.append({"question_id": number, "question": question,
                          "answer": answer, "query": query.strip()})
            sql_text.extend([f"-- {number}: {question}", query.strip(), ""])
            md.extend([f"## {number}. {question}", "", answer, "",
                       "```sql", query.strip(), "```", ""])
            print(f"{number}: {answer}")

        sql_text.extend(["-- M2: aggregated margin by band", BAND_SQL])
        (SQL_DIR / "business_questions.sql").write_text("\n".join(sql_text), encoding="utf-8")
        pd.DataFrame(table).to_csv(REPORT / "answer_table.csv", index=False)
        (REPORT / "answer_table.md").write_text("\n".join(md), encoding="utf-8")
        print("\nM2: Unit economics by city and band")
        print(city_band[["city", "hour_band", "orders", "store_cost",
                         "margin_per_order"]].round(2).to_string(index=False))
        print(f"\nStore-nights: {len(store_nights)}; zero-order nights: "
              f"{int((store_nights['night_orders'] == 0).sum())}")
        print("All reconciliation checks passed.")


if __name__ == "__main__":
    main()
