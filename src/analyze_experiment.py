"""M4: randomized free-delivery experiment, using customer-level inference.

Run: py src/analyze_experiment.py
Requires pandas and NumPy (installed with pandas). No SciPy needed.
"""
import json
from math import erfc, sqrt
from pathlib import Path
from statistics import NormalDist

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw"
CLEANED = ROOT / "data/cleaned"
REPORT = ROOT / "report"
CONTROL = "control"
TREATMENT = "free_delivery"
LAUNCH = pd.Timestamp("2026-09-28")
Z_95 = NormalDist().inv_cdf(0.975)


def flag(series):
    """Read the explicit booleans written by clean_data.py."""
    out = series.astype(str).str.lower().map({"true": True, "false": False})
    if out.isna().any():
        raise ValueError(f"Unexpected values in {series.name}")
    return out


def estimate(df, group, numerator, denominator=None):
    """Group mean, or ratio of totals with customer-level delta-method SE."""
    subset = df[df["experiment_group"] == group]
    x = subset[numerator].to_numpy(dtype=float)
    if denominator is None:
        return x.mean(), x.var(ddof=1) / len(x)
    y = subset[denominator].to_numpy(dtype=float)
    ratio = x.sum() / y.sum()
    # Influence function accounts for multiple orders belonging to one user.
    influence = (x - ratio * y) / y.mean()
    return ratio, influence.var(ddof=1) / len(x)


def compare(df, metric, numerator, denominator=None):
    """Free-delivery minus control, nominal 95% CI and two-sided Wald p."""
    c, vc = estimate(df, CONTROL, numerator, denominator)
    t, vt = estimate(df, TREATMENT, numerator, denominator)
    difference = t - c
    se = sqrt(vc + vt)
    return {
        "metric": metric,
        "control": c,
        "free_delivery": t,
        "difference": difference,
        "relative_lift_pct": 100 * difference / c if c != 0 else np.nan,
        "ci95_low": difference - Z_95 * se,
        "ci95_high": difference + Z_95 * se,
        "p_value": max(1e-300, erfc(abs(difference / se) / sqrt(2))) if se > 0
        else (1.0 if difference == 0 else 0.0),
    }


def balance_row(df, metric, column):
    """Baseline standardized mean difference (treatment minus control)."""
    c = df.loc[df["experiment_group"] == CONTROL, column]
    t = df.loc[df["experiment_group"] == TREATMENT, column]
    pooled_sd = sqrt((c.var() + t.var()) / 2)
    return {"baseline_metric": metric, "control": c.mean(),
            "free_delivery": t.mean(),
            "smd": (t.mean() - c.mean()) / pooled_sd if pooled_sd else 0.0}


def markdown_table(df, decimals=4):
    def fmt(x):
        if pd.isna(x):
            return "—"
        if isinstance(x, (float, np.floating)):
            if 0 < abs(x) < 0.001:
                return f"{x:.2e}"
            return f"{x:.{decimals}f}"
        return str(x)
    return "\n".join([
        "| " + " | ".join(map(str, df.columns)) + " |",
        "| " + " | ".join(["---"] * len(df.columns)) + " |",
        *["| " + " | ".join(fmt(x) for x in row) + " |"
          for row in df.itertuples(index=False, name=None)],
    ])


def main():
    REPORT.mkdir(parents=True, exist_ok=True)
    assignments = pd.read_csv(RAW / "experiment_assignment.csv")
    customers = pd.read_csv(RAW / "customers.csv")
    orders = pd.read_csv(CLEANED / "orders_cleaned.csv", low_memory=False)
    cost = json.loads((RAW / "cost_sheet.json").read_text(encoding="utf-8"))
    rider_cost = pd.read_csv(RAW / "cost_rider_by_hour.csv").set_index("hour")[
        "rider_cost_per_order"
    ]
    store_nights = pd.read_csv(CLEANED / "store_nights.csv")

    assert assignments["customer_id"].is_unique
    assert set(assignments["experiment_group"]) == {CONTROL, TREATMENT}
    assert pd.to_datetime(assignments["assigned_at"]).eq(LAUNCH).all()
    users = assignments.merge(customers, on="customer_id", how="left",
                              validate="one_to_one")
    assert users["city"].notna().all()
    assert orders["order_id"].is_unique
    orders["is_night"] = flag(orders["is_night"])
    orders["since_launch"] = flag(orders["since_launch"])
    delivered = orders[orders["status"] == "DELIVERED"].copy()
    assert delivered["customer_id"].isin(users["customer_id"]).all()

    # 1. Randomization: sample ratio mismatch and pre-treatment balance.
    counts = users["experiment_group"].value_counts()
    expected = len(users) / 2
    srm_chi2 = sum((counts[g] - expected) ** 2 / expected
                   for g in (CONTROL, TREATMENT))
    srm_p = erfc(sqrt(srm_chi2 / 2))  # chi-square with 1 df, 50:50 target
    pre = delivered[~delivered["since_launch"]].groupby("customer_id").agg(
        pre_orders=("order_id", "size"), pre_gmv=("gmv", "sum")
    )
    users = users.merge(pre, on="customer_id", how="left")
    users[["pre_orders", "pre_gmv"]] = users[["pre_orders", "pre_gmv"]].fillna(0)
    users["signup_age_days"] = (LAUNCH - pd.to_datetime(users["signup_date"])).dt.days
    balance = [
        balance_row(users, "Pre-launch orders per user", "pre_orders"),
        balance_row(users, "Pre-launch GMV per user (INR)", "pre_gmv"),
        balance_row(users, "Signup age at launch (days)", "signup_age_days"),
    ]
    for city in sorted(users["city"].unique()):
        col = "city_indicator"
        users[col] = users["city"].eq(city).astype(int)
        balance.append(balance_row(users, f"{city} share", col))
    balance = pd.DataFrame(balance)
    users.drop(columns="city_indicator", inplace=True)

    # 2. Analyze all assigned users, not just those who actually ordered.
    night = delivered[delivered["since_launch"] & delivered["is_night"]].copy()
    night = night.merge(assignments[["customer_id", "experiment_group"]],
                        on="customer_id", how="left", validate="many_to_one")
    night["rider_cost"] = night["order_hour_ist"].map(rider_cost)
    assert night["rider_cost"].notna().all()
    night["variable_margin"] = (
        cost["gross_margin_on_goods"] * (night["gmv"] - night["discount"])
        + night["delivery_fee"] - night["rider_cost"]
        - cost["packaging_cost_per_order"]
    )
    # For fully loaded descriptive economics, allocate each store-night's
    # fixed cost equally over its delivered orders, across BOTH groups.
    night = night.merge(
        store_nights[["store_id", "night_date", "night_orders", "store_cost"]],
        left_on=["store_id", "order_date_ist"], right_on=["store_id", "night_date"],
        how="left", validate="many_to_one",
    )
    assert night["night_orders"].notna().all() and night["night_orders"].gt(0).all()
    night["allocated_store_cost"] = night["store_cost"] / night["night_orders"]
    unused_cost = store_nights.loc[store_nights["night_orders"].eq(0), "store_cost"].sum()
    assert abs(night["allocated_store_cost"].sum() + unused_cost -
               store_nights["store_cost"].sum()) < 0.01
    night["loaded_margin"] = night["variable_margin"] - night["allocated_store_cost"]
    per_user = night.groupby("customer_id").agg(
        night_orders=("order_id", "size"),
        night_gmv=("gmv", "sum"),
        variable_margin=("variable_margin", "sum"),
        loaded_margin=("loaded_margin", "sum")
    )
    users = users.merge(per_user, on="customer_id", how="left")
    users[list(per_user.columns)] = users[list(per_user.columns)].fillna(0)
    # If there are zero-order nights, distribute that unallocated fixed cost
    # equally across assigned users for the descriptive loaded margin.
    # Actual dataset: zero such nights.
    users["loaded_margin"] -= unused_cost / len(users)
    users["conversion_pct"] = 100 * users["night_orders"].gt(0).astype(int)

    results = pd.DataFrame([
        compare(users, "Night conversion (%)", "conversion_pct"),
        compare(users, "Night frequency (orders per assigned user)", "night_orders"),
        compare(users, "Night AOV (INR per delivered order)", "night_gmv", "night_orders"),
        compare(users, "Night variable margin (INR per assigned user)", "variable_margin"),
        compare(users, "Night variable margin (INR per order)", "variable_margin", "night_orders"),
        compare(users, "Night loaded margin (INR per assigned user)", "loaded_margin"),
        compare(users, "Night loaded margin (INR per order)", "loaded_margin", "night_orders"),
    ])
    # Percent lift is not interpretable when the control margin is negative.
    margin_mask = results["metric"].str.contains("margin") & results["control"].le(0)
    results.loc[margin_mask, "relative_lift_pct"] = np.nan

    # Check what was actually delivered; do not exclude people for compliance.
    fee = night.groupby("experiment_group").agg(
        night_orders=("order_id", "size"), mean_fee=("delivery_fee", "mean"),
        zero_fee_pct=("delivery_fee", lambda x: 100 * x.eq(0).mean()),
    ).reset_index()
    assert int(users["night_orders"].sum()) == len(night)
    assert abs(users["loaded_margin"].sum() -
               (night["variable_margin"].sum() - store_nights["store_cost"].sum())) < 0.01
    core = pd.read_csv(CLEANED / "unit_economics_by_band.csv")
    core_night = core[core["hour_band"] == "Night"].iloc[0]
    assert int(core_night["orders"]) == len(night)
    assert abs(core_night["contribution_margin"] - users["loaded_margin"].sum()) < 0.01

    # 3. Novelty effect: weekly ITT frequency and a paired early/late contrast.
    weeks = list(range(9, 17))
    weekly_counts = night.groupby(["customer_id", "week_num"]).size().unstack(fill_value=0)
    weekly_counts = weekly_counts.reindex(columns=weeks, fill_value=0)
    weekly_counts.columns = [f"week_{w}" for w in weeks]
    users = users.merge(weekly_counts, on="customer_id", how="left")
    week_cols = [f"week_{w}" for w in weeks]
    users[week_cols] = users[week_cols].fillna(0)
    assert users[week_cols].sum(axis=1).eq(users["night_orders"]).all()
    weekly = pd.DataFrame([
        {"week_num": w, "week_start": (LAUNCH + pd.Timedelta(weeks=w-9)).date(),
         **compare(users, f"Week {w}", f"week_{w}")}
        for w in weeks
    ])
    # Late minus early within each customer, then treatment minus control.
    # This retains within-customer correlation across weeks.
    users["early_weekly"] = users[["week_9", "week_10"]].mean(axis=1)
    users["late_weekly"] = users[["week_15", "week_16"]].mean(axis=1)
    users["late_minus_early"] = users["late_weekly"] - users["early_weekly"]
    novelty = pd.DataFrame([compare(
        users, "Change in weekly orders/user: last 2 weeks minus first 2",
        "late_minus_early"
    )])
    novelty["relative_lift_pct"] = np.nan

    results.to_csv(CLEANED / "experiment_results.csv", index=False)
    balance.to_csv(CLEANED / "experiment_balance.csv", index=False)
    weekly.to_csv(CLEANED / "experiment_weekly.csv", index=False)
    novelty.to_csv(CLEANED / "experiment_novelty.csv", index=False)
    fee.to_csv(CLEANED / "experiment_fee_check.csv", index=False)

    report = [
        "# M4 — Free-delivery experiment readout", "",
        "## Randomization and treatment delivery", "",
        f"Assigned users: control **{counts[CONTROL]:,}**, free delivery "
        f"**{counts[TREATMENT]:,}**. Sample-ratio mismatch (50:50 allocation): "
        f"chi-square = {srm_chi2:.4f}, p = {srm_p:.4f}.",
        "",
        "Baseline balance is measured before assignment. City shares are proportions; "
        "SMD is the standardized mean difference (absolute values below 0.1 are "
        "a descriptive rule of thumb, not proof of perfect randomization).",
        "", markdown_table(balance), "", markdown_table(fee, 2), "",
        "## Outcomes (28 September–22 November 2026)", "",
        markdown_table(results), "",
        "- Treatment minus control is the absolute difference; conversion difference "
        "is in percentage points. Frequency and margin per assigned user include "
        "all 42,000 assigned users, including non-orderers.",
        "- Normal-approximation 95% confidence intervals and two-sided p-values "
        "use a customer as the independent unit. P-values below 1e-300 are reported at that conservative floor. AOV and margin per order use "
        "ratio-of-totals estimators with a customer-level delta-method variance.",
        "- Frequency is the main experiment outcome. Other tests and the novelty "
        "contrast are exploratory; p-values are nominal, not multiplicity-adjusted.",
        "- Variable margin per assigned user measures incremental operating "
        "economics before shared fixed costs. Loaded margin allocates the shared "
        "store-night cost by observed orders; its confidence intervals are approximate "
        "conditional on that allocation and are not a causal fixed-cost effect.",
        "- AOV and per-order margin are conditional ratio metrics: group differences "
        "may also reflect changes in who orders and what they buy.",
        "- Margin uses the cost-sheet formula (22% × (GMV − discount), plus fee, "
        "less rider and packaging). Refund-adjusted sensitivity is reported in M2.",
        "",
        "## Novelty effect", "",
        markdown_table(weekly.drop(columns=["metric", "week_start"])), "",
        "Compare weekly orders per assigned customer in the first two and last two "
        "weeks. The difference in within-customer changes tests whether the effect "
        "weakened between the periods.", "",
        markdown_table(novelty), "",
        "Negative treatment-minus-control change indicates a fading lift. "
        "This is evidence consistent with novelty, not proof of the mechanism. "
        "The experiment covers eight weeks, not long-term retention.",
    ]
    (REPORT / "experiment_readout.md").write_text("\n".join(report), encoding="utf-8")

    print(f"Assigned users: {counts[CONTROL]} control / {counts[TREATMENT]} free delivery")
    print(f"50:50 sample ratio check: chi-square={srm_chi2:.4f}, p={srm_p:.4f}")
    print(f"Maximum absolute baseline SMD: {balance['smd'].abs().max():.4f}")
    print("\nTreatment delivery:")
    print(fee.round(4).to_string(index=False))
    print("\nExperiment outcomes (difference = free delivery - control):")
    print(results.to_string(index=False, float_format=lambda x: f"{x:.5g}"))
    print("\nWeekly orders per assigned user:")
    print(weekly[["week_num", "control", "free_delivery", "difference",
                  "relative_lift_pct", "ci95_low", "ci95_high"]].round(5).to_string(index=False))
    print("\nNovelty contrast:")
    print(novelty.to_string(index=False, float_format=lambda x: f"{x:.5g}"))
    print("\nM4 checks passed. See report/experiment_readout.md.")


if __name__ == "__main__":
    main()
