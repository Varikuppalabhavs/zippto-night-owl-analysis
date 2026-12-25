"""Build compact public dashboard data from the private local source files."""
import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw"
CLEAN = ROOT / "data/cleaned"
OUT = ROOT / "dashboard/data"
GROUP = ["city", "store_id", "week_num", "hour_band", "hour", "experiment_group"]
MEASURES = ["orders", "gmv", "refund_gmv", "net_gmv", "discounts", "delivery_fees",
            "net_revenue", "rider_cost", "packaging_cost", "variable_margin",
            "store_cost", "on_time"]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    raw = pd.read_csv(CLEAN / "orders_cleaned.csv", low_memory=False)
    a = pd.read_csv(RAW / "experiment_assignment.csv")
    cost = json.loads((RAW / "cost_sheet.json").read_text(encoding="utf-8"))
    rider = pd.read_csv(RAW / "cost_rider_by_hour.csv").set_index("hour")[
        "rider_cost_per_order"
    ]
    nights = pd.read_csv(CLEAN / "store_nights.csv")
    assert a["customer_id"].is_unique and raw["order_id"].is_unique

    # Link refunds to the original delivery, not the refund timestamp.
    refunds = -raw.loc[raw.status.eq("REFUNDED")].groupby("base_order_id").gmv.sum()
    d = raw.loc[raw.status.eq("DELIVERED")].copy()
    d["refund_gmv"] = d["base_order_id"].map(refunds).fillna(0)
    d["net_gmv"] = d["gmv"] - d["refund_gmv"]
    d["hour"] = d["order_hour_ist"].astype(int)
    d["hour_band"] = np.where(d["hour"].between(0, 3), "Night", "Day")
    d = d.merge(a[["customer_id", "experiment_group"]], on="customer_id",
                how="left", validate="many_to_one")
    assert d["experiment_group"].notna().all()
    d["orders"] = 1
    d["on_time"] = d["delivered_minutes"].le(d["promised_minutes"]).astype(int)
    d["discounts"] = d["discount"]
    d["delivery_fees"] = d["delivery_fee"]
    d["net_revenue"] = cost["gross_margin_on_goods"] * (d["gmv"] - d["discount"]) + d["delivery_fee"]
    d["rider_cost"] = d["hour"].map(rider)
    d["packaging_cost"] = cost["packaging_cost_per_order"]
    d["variable_margin"] = d["net_revenue"] - d["rider_cost"] - d["packaging_cost"]

    # Allocate common overhead across every delivered order on the store-night,
    # BEFORE any dashboard filters. This keeps treatment/control totals additive.
    active_nights = nights[nights["night_orders"].gt(0)].copy()
    active_nights["cost_per_order"] = active_nights["store_cost"] / active_nights["night_orders"]
    d = d.merge(active_nights[["store_id", "night_date", "cost_per_order"]],
                left_on=["store_id", "order_date_ist"],
                right_on=["store_id", "night_date"], how="left", validate="many_to_one")
    post_night = d["hour_band"].eq("Night") & d["week_num"].ge(9)
    assert d.loc[post_night, "cost_per_order"].notna().all()
    d["store_cost"] = d["cost_per_order"].where(post_night, 0).fillna(0)
    metrics = d.groupby(GROUP, as_index=False)[MEASURES].sum()

    # If a store-night has no orders, preserve its fixed cost as a zero-order row.
    # No actual zero-order nights exist in the v1.1 dataset. If one exists later,
    # split its cost across experiment groups using city assignment proportions.
    zero = nights[nights["night_orders"].eq(0)]
    if not zero.empty:
        customers = pd.read_csv(RAW / "customers.csv")
        shares = a.merge(customers[["customer_id", "city"]], on="customer_id")
        shares = shares.groupby(["city", "experiment_group"]).size().rename("n").reset_index()
        shares["share"] = shares["n"] / shares.groupby("city")["n"].transform("sum")
        extra = zero.merge(shares, on="city", how="left")
        extra["week_num"] = ((pd.to_datetime(extra["night_date"]) -
                              pd.Timestamp("2026-08-03")).dt.days // 7) + 1
        extra["hour_band"], extra["hour"] = "Night", -1
        extra["store_cost"] *= extra["share"]
        for col in MEASURES:
            if col != "store_cost":
                extra[col] = 0
        metrics = pd.concat([metrics, extra[GROUP + MEASURES]], ignore_index=True)
    assert abs(metrics["store_cost"].sum() - nights["store_cost"].sum()) < 0.01
    assert metrics["orders"].sum() == len(d)

    # A separate customer-count table enables exact repeat rates under combined
    # filters. IDs are remapped to anonymous keys; NO monetary, order ID, rider
    # ID, original customer ID or precise timestamp is exposed in this table.
    ids = np.sort(a["customer_id"].unique())
    remap = dict(zip(ids, np.random.default_rng(2026).permutation(len(ids))))
    d["user_key"] = d["customer_id"].map(remap)
    repeat = d.groupby(GROUP + ["user_key"], as_index=False).size().rename(columns={"size": "orders"})
    assert repeat["orders"].sum() == len(d)

    # Check against previous independent SQL outputs.
    core = pd.read_csv(CLEAN / "unit_economics_by_band.csv").set_index("hour_band")
    launch = metrics[metrics["week_num"].ge(9)]
    for band in ("Night", "Day"):
        rows = launch[launch["hour_band"].eq(band)]
        margin = rows["variable_margin"].sum() - rows["store_cost"].sum()
        assert rows["orders"].sum() == core.loc[band, "orders"]
        assert abs(margin - core.loc[band, "contribution_margin"]) < 0.01
    users = d.loc[post_night].groupby("user_key").size()
    repeat_rate = (users >= 2).mean() * 100
    assert round(repeat_rate, 2) == 85.72

    metrics.round(6).to_csv(OUT / "metrics.csv.gz", index=False, compression="gzip")
    repeat.to_csv(OUT / "customer_counts.csv.gz", index=False, compression="gzip")
    for name in ["experiment_results.csv", "experiment_weekly.csv",
                 "experiment_balance.csv", "experiment_novelty.csv",
                 "experiment_fee_check.csv"]:
        shutil.copy2(CLEAN / name, OUT / name)
    print(f"Dashboard prepared: {len(d):,} delivered orders, {len(metrics):,} aggregated metric rows.")
    print(f"Night repeat rate since launch: {repeat_rate:.2f}%")
    print(f"Fixed store costs: INR {metrics['store_cost'].sum():,.0f}")
    print("All dashboard reconciliation checks passed.")
    print("Public dashboard files: dashboard/data/ (no raw order CSVs needed).")


if __name__ == "__main__":
    main()
