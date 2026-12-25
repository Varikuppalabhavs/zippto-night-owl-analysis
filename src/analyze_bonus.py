"""Bonus: observed daytime halo, randomized daytime spillover and demand forecast."""
from pathlib import Path

import numpy as np
import pandas as pd

from analyze_experiment import compare, markdown_table

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw"
CLEAN = ROOT / "data/cleaned"
DASH = ROOT / "dashboard/data"
REPORT = ROOT / "report"


def predict(history, model, horizon):
    history = np.asarray(history, dtype=float)
    if model == "Last week":
        return np.repeat(history[-1], horizon)
    if model == "Trailing 4-week average":
        return np.repeat(history[-4:].mean(), horizon)
    if model == "Linear trend":
        slope, intercept = np.polyfit(np.arange(len(history)), history, 1)
        return np.maximum(0, intercept + slope * np.arange(len(history), len(history) + horizon))
    raise ValueError("Unknown model")


def main():
    DASH.mkdir(parents=True, exist_ok=True)
    REPORT.mkdir(parents=True, exist_ok=True)
    orders = pd.read_csv(CLEAN / "orders_cleaned.csv", low_memory=False)
    a = pd.read_csv(RAW / "experiment_assignment.csv")
    d = orders[orders.status.eq("DELIVERED")].copy()
    d["night"] = d["order_hour_ist"].between(0, 3)
    assert a["customer_id"].is_unique and d["order_id"].is_unique
    post = d.week_num.ge(9)
    night = d[post & d.night]
    day_pre = d[~post & ~d.night].groupby("customer_id").size()
    day_post = d[post & ~d.night].groupby("customer_id").size()
    night_post = night.groupby("customer_id").size()
    users = a[["customer_id", "experiment_group"]].copy()
    users["day_pre"] = users.customer_id.map(day_pre).fillna(0)
    users["day_post"] = users.customer_id.map(day_post).fillna(0)
    users["night_post"] = users.customer_id.map(night_post).fillna(0)
    users["day_change"] = users["day_post"] - users["day_pre"]
    users["cohort"] = np.where(users.night_post.gt(0), "Night adopters", "No night orders")
    halo = users.groupby("cohort", as_index=False).agg(
        assigned_users=("customer_id", "size"),
        pre_day_orders_per_user=("day_pre", "mean"),
        post_day_orders_per_user=("day_post", "mean"),
        change_in_day_orders_per_user=("day_change", "mean")
    )
    # Customers are classified after launch; a night-adopter comparison is
    # descriptive, NOT causal. The randomized ITT on day orders is separate.
    assert int(halo.assigned_users.sum()) == len(a)
    assert users.night_post.sum() == len(night)
    assert users.day_post.sum() == len(d[post & ~d.night])
    itt = pd.DataFrame([
        compare(users, "Post-launch day orders per assigned user", "day_post"),
        compare(users, "Change in day orders/user vs pre-launch", "day_change")
    ])
    itt.loc[itt.metric.str.startswith("Change"), "relative_lift_pct"] = np.nan

    # Eight full weeks after launch. Walk forward one week at a time; compare
    # three deliberately simple candidate methods using MAE (no future leakage).
    history = night.groupby("week_num").size().reindex(range(9, 17), fill_value=0)
    models = ["Last week", "Trailing 4-week average", "Linear trend"]
    scores = []
    for model in models:
        actual, predicted = [], []
        for index in range(4, len(history)):
            actual.append(history.iloc[index])
            predicted.append(predict(history.iloc[:index], model, 1)[0])
        errors = np.abs(np.array(actual) - predicted)
        scores.append({"model": model, "backtest_mae": errors.mean(),
                       "backtest_max_error": errors.max(), "n_test_weeks": len(errors)})
    backtest = pd.DataFrame(scores).sort_values("backtest_mae").reset_index(drop=True)
    best = backtest.iloc[0]["model"]
    forecast_values = np.rint(predict(history, best, 4)).astype(int)
    fit = pd.DataFrame({
        "week_num": list(range(9, 21)),
        "week_start": [(pd.Timestamp("2026-08-03") + pd.Timedelta(weeks=w-1)).date()
                       for w in range(9, 21)],
        "type": ["Actual"] * 8 + ["Forecast"] * 4,
        "night_orders": list(history.values) + list(forecast_values),
    })
    assert fit.loc[fit.type.eq("Actual"), "night_orders"].sum() == len(night)
    for name, df in [("bonus_halo_cohorts", halo), ("bonus_halo_itt", itt),
                     ("bonus_forecast", fit), ("bonus_forecast_backtest", backtest)]:
        df.to_csv(DASH / f"{name}.csv", index=False)

    h = halo.set_index("cohort")
    adoption_gap = h.loc["Night adopters", "post_day_orders_per_user"] - h.loc["No night orders", "post_day_orders_per_user"]
    pre_gap = h.loc["Night adopters", "pre_day_orders_per_user"] - h.loc["No night orders", "pre_day_orders_per_user"]
    report = [
        "# Bonus analyses — halo effect and night demand", "",
        "## Daytime halo", "",
        "All 42,000 assigned users, including users with zero orders. Pre-period: "
        "weeks 1–8; post-period: weeks 9–16. Adopters are customers with at least "
        "one delivered night order in the post-period.", "", markdown_table(halo), "",
        f"Post-period daytime frequency gap (adopters minus non-adopters): {adoption_gap:+.4f}. "
        f"Pre-period gap: {pre_gap:+.4f}. These cohorts are defined by post-launch "
        "behaviour, so differences can reflect selection, existing habits or unmeasured factors; "
        "they do not establish that night ordering causes daytime ordering.", "",
        "### Randomized spillover: free delivery versus control", "",
        markdown_table(itt), "",
        "This intention-to-treat comparison estimates the effect of assignment to free night "
        "delivery on daytime frequency. It does not estimate the causal effect of choosing "
        "to order at night. The pre/post change comparison is a supporting check.", "",
        "## Four-week night demand forecast", "",
        markdown_table(backtest), "",
        f"Chosen model: **{best}** (lowest rolling one-week-ahead MAE). "
        "Training uses only the eight observed post-launch weeks. The backtest starts "
        "with four weeks of training, predicts the next week and expands the training window.",
        "", markdown_table(fit[fit.type.eq("Forecast")]), "",
        f"Forecast four-week total: **{forecast_values.sum():,} delivered night orders**. "
        "These are forecasts from the dataset cutoff, not measured December results. The "
        "backtest has only four one-step errors; it cannot calibrate a reliable four-week "
        "prediction interval. Treat the forecast as a short-term planning baseline rather "
        "than a precise projection; holidays, pricing, and operational changes can shift demand.",
    ]
    (REPORT / "bonus_readout.md").write_text("\n".join(report), encoding="utf-8")
    print("HALO (observational):")
    print(halo.round(4).to_string(index=False))
    print("\nRandomized daytime spillover:")
    print(itt.to_string(index=False, float_format=lambda x: f"{x:.5g}"))
    print("\nForecast backtest:")
    print(backtest.round(2).to_string(index=False))
    print("\nFour-week forecast:")
    print(fit[fit.type.eq("Forecast")].to_string(index=False))
    print(f"4-week total: {forecast_values.sum():,}")
    print("Bonus checks passed. Results saved to dashboard/data and report/bonus_readout.md.")


if __name__ == "__main__":
    main()
