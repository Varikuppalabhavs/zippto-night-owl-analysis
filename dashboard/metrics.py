"""Pure metric functions (used by the app and easy to verify independently)."""
import pandas as pd


def filter_rows(df, cities, band, weeks, group, store):
    mask = df["city"].isin(cities) & df["week_num"].between(*weeks)
    if band != "All":
        mask &= df["hour_band"].eq(band)
    if group != "All":
        mask &= df["experiment_group"].eq(group)
    if store != "All stores":
        mask &= df["store_id"].eq(store)
    return df.loc[mask]


def summary(metrics, customer_counts):
    totals = metrics.select_dtypes("number").sum()
    n = int(totals["orders"])
    users = customer_counts.groupby("user_key")["orders"].sum()
    cm = totals["variable_margin"] - totals["store_cost"]
    return {
        "orders": n,
        "gmv": totals["gmv"],
        "net_gmv": totals["net_gmv"],
        "aov": totals["gmv"] / n if n else None,
        "margin": cm,
        "margin_per_order": cm / n if n else None,
        "repeat_rate": 100 * users.ge(2).mean() if len(users) else None,
        "on_time": 100 * totals["on_time"] / n if n else None,
        "refund_rate": 100 * totals["refund_gmv"] / totals["gmv"] if totals["gmv"] else None,
        "customers": int(len(users)),
        "store_cost": totals["store_cost"],
        "variable_margin": totals["variable_margin"],
    }


def breakdown(metrics, dimensions):
    sums = metrics.groupby(dimensions, as_index=False)[
        ["orders", "gmv", "net_gmv", "refund_gmv", "on_time", "net_revenue",
         "rider_cost", "packaging_cost", "variable_margin", "store_cost"]
    ].sum()
    sums["cm"] = sums["variable_margin"] - sums["store_cost"]
    denominator = sums["orders"].replace(0, float("nan"))
    sums["margin_per_order"] = sums["cm"] / denominator
    sums["aov"] = sums["gmv"] / denominator
    sums["on_time_pct"] = 100 * sums["on_time"] / denominator
    return sums
