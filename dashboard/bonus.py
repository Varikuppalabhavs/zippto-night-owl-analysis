"""Render the two analytical bonuses in the existing Streamlit dashboard."""
import altair as alt
import pandas as pd
import streamlit as st


def render_bonuses(data_dir):
    st.subheader("Daytime halo and future demand")
    st.caption("Full population, independent of the performance filters.")
    try:
        cohort = pd.read_csv(data_dir / "bonus_halo_cohorts.csv")
        itt = pd.read_csv(data_dir / "bonus_halo_itt.csv")
        forecast = pd.read_csv(data_dir / "bonus_forecast.csv")
        backtest = pd.read_csv(data_dir / "bonus_forecast_backtest.csv")
    except FileNotFoundError:
        st.info("Run py src/analyze_bonus.py to generate the bonus analyses.")
        return

    st.markdown("#### Do night customers order more during the day?")
    bars = cohort.melt(id_vars=["cohort"], value_vars=["pre_day_orders_per_user", "post_day_orders_per_user"],
                       var_name="period", value_name="orders_per_user")
    bars["period"] = bars["period"].map({"pre_day_orders_per_user": "Before launch",
                                         "post_day_orders_per_user": "After launch"})
    chart = alt.Chart(bars).mark_bar(cornerRadiusEnd=3).encode(
        x=alt.X("cohort:N", title=None),
        xOffset=alt.XOffset("period:N", sort=["Before launch", "After launch"]),
        y=alt.Y("orders_per_user:Q", title="Day orders per user"),
        color=alt.Color("period:N", scale=alt.Scale(domain=["Before launch", "After launch"],
                                                    range=["#a0b3d5", "#456fbc"]), title=None),
        tooltip=["cohort:N", "period:N", alt.Tooltip("orders_per_user:Q", format=".4f")]
    ).properties(height=250)
    st.altair_chart(chart, use_container_width=True)
    st.dataframe(cohort.round(4), hide_index=True, use_container_width=True)
    st.caption("Night adopters are defined after launch; their comparison with non-adopters is observational, not causal.")
    st.markdown("#### Randomized daytime spillover")
    outcome = itt.iloc[0]
    a, b, c = st.columns(3)
    a.metric("Day frequency lift", f"{outcome.relative_lift_pct:+.2f}%")
    b.metric("Day orders / user effect", f"{outcome.difference:+.3f}")
    c.metric("p-value", f"{outcome.p_value:.3f}")
    st.dataframe(itt.round(5), hide_index=True, use_container_width=True)
    st.caption("No statistically significant daytime ordering effect. This tests assignment to free delivery, not whether choosing night orders causes daytime ordering.")

    st.divider()
    st.markdown("#### Four-week night demand forecast")
    future = forecast[forecast.type.eq("Forecast")]
    best = backtest.iloc[0]
    a, b, c = st.columns(3)
    a.metric("Forecast weekly demand", f"{future.night_orders.mean():,.0f}")
    b.metric("Forecast 4-week total", f"{future.night_orders.sum():,}")
    c.metric("Backtest MAE", f"{best.backtest_mae:.0f} orders")
    # Add the last historical point to the forecast path for a visible connection.
    last = forecast[forecast.type.eq("Actual")].tail(1).copy()
    last["type"] = "Forecast"
    plotted = pd.concat([forecast, last], ignore_index=True)
    chart = alt.Chart(plotted).mark_line(point=True, strokeWidth=2.5).encode(
        x=alt.X("week_num:O", title="Dataset week"),
        y=alt.Y("night_orders:Q", title="Delivered night orders", scale=alt.Scale(zero=False)),
        color=alt.Color("type:N", scale=alt.Scale(domain=["Actual", "Forecast"],
                                                  range=["#456fbc", "#d97706"]), title=None),
        strokeDash=alt.StrokeDash("type:N", title=None),
        tooltip=["week_num:O", "week_start:N", "type:N", alt.Tooltip("night_orders:Q", format=",")]
    ).properties(height=300)
    st.altair_chart(chart, use_container_width=True)
    st.write(f"Selected method: **{best['model']}**, evaluated by rolling one-week-ahead MAE.")
    st.dataframe(future, hide_index=True, use_container_width=True)
    st.dataframe(backtest.round(2), hide_index=True, use_container_width=True)
    st.caption("Only eight observed post-launch weeks and four backtest errors are available. "
               "Forecasts from the dataset cutoff are planning estimates, not measured future orders; "
               "the backtest does not support a reliable four-week prediction interval.")
