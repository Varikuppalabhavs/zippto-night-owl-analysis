from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from metrics import breakdown, filter_rows, summary
from bonus import render_bonuses
from ask_data import render_chat

DATA = Path(__file__).resolve().parent / "data"
st.set_page_config(page_title="Zippto | Night Owl", page_icon="🌙", layout="wide")

st.markdown("""
<style>
    .block-container {padding-top: 1.8rem; padding-bottom: 2rem;}
    h1 {letter-spacing: -.045em !important;}
    [data-testid="stMetric"] {background: #fff; border: 1px solid #e0e5ee;
      border-radius: 12px; padding: 16px 15px; min-height: 116px;}
    [data-testid="stMetricLabel"] {color: #53647c;}
    [data-testid="stMetricValue"] {font-weight: 650; letter-spacing: -.03em;}
    .scope {font-size: .85rem; color: #66758c; padding: 5px 0 14px;}
</style>
""", unsafe_allow_html=True)


@st.cache_data
def load_data():
    return (
        pd.read_csv(DATA / "metrics.csv.gz"),
        pd.read_csv(DATA / "customer_counts.csv.gz"),
        pd.read_csv(DATA / "experiment_results.csv"),
        pd.read_csv(DATA / "experiment_weekly.csv"),
        pd.read_csv(DATA / "experiment_balance.csv"),
        pd.read_csv(DATA / "experiment_novelty.csv"),
        pd.read_csv(DATA / "experiment_fee_check.csv"),
    )


if not (DATA / "metrics.csv.gz").exists():
    st.error("Dashboard dataset missing. Run: py src/prepare_dashboard.py")
    st.stop()

data, customers, experiment, weekly, balance, novelty, fees = load_data()
st.title("Zippto · Night Owl")
st.caption("Delivery profitability, customer behaviour and the free-delivery experiment")

with st.sidebar:
    st.header("Performance filters")
    cities = st.multiselect("City", sorted(data.city.unique()), default=sorted(data.city.unique()))
    band = st.radio("Hour band (IST)", ["Night", "Day", "All"])
    weeks = st.slider("Week", 1, 16, (9, 16))
    group = st.selectbox("Experiment group", ["All", "control", "free_delivery"],
                         format_func=lambda x: {"All": "All assigned users",
                         "control": "Control", "free_delivery": "Free delivery"}[x])
    stores = sorted(data.loc[data.city.isin(cities), "store_id"].unique())
    store = st.selectbox("Drill into a store", ["All stores"] + stores)
    st.caption("Weeks 1–8: before launch. Weeks 9–16: Night Owl live. "
               "Before launch, the group filter refers to eventual assignment.")

f = filter_rows(data, cities, band, weeks, group, store)
r = filter_rows(customers, cities, band, weeks, group, store)
s = summary(f, r)


def money(x, digits=2):
    if x is None or pd.isna(x):
        return "—"
    sign = "−" if x < 0 else ""
    return f"{sign}₹{abs(x):,.{digits}f}"


def pct(x):
    return "—" if x is None or pd.isna(x) else f"{x:.2f}%"


def metric_row(items):
    for col, (label, value, help_text) in zip(st.columns(len(items)), items):
        col.metric(label, value, help=help_text)


def bar(df, x, y, label, x_title=None, y_title=None, money_axis=False, horizontal=False):
    df = df.dropna(subset=[y])
    cat = alt.X(f"{x}:N", title=x_title or x, sort=None)
    num = alt.Y(f"{y}:Q", title=y_title or label,
                axis=alt.Axis(format=",.0f" if money_axis else "~s"))
    if horizontal:
        cat = alt.Y(f"{x}:N", title=x_title or x, sort="-x")
        num = alt.X(f"{y}:Q", title=y_title or label, axis=alt.Axis(format=",.0f"))
    ch = alt.Chart(df).mark_bar(cornerRadiusEnd=3).encode(
        x=num if horizontal else cat,
        y=cat if horizontal else num,
        color=alt.condition(alt.datum[y] < 0, alt.value("#d95f59"), alt.value("#456fbc")),
        tooltip=[alt.Tooltip(f"{x}:N", title=x_title or x),
                 alt.Tooltip(f"{y}:Q", title=label, format=",.2f")]
    ).properties(height=260)
    st.altair_chart(ch, use_container_width=True)


def trend(df, y, label, money_axis=False):
    ch = alt.Chart(df).mark_line(point=alt.OverlayMarkDef(filled=True, size=65),
                                 strokeWidth=2.5, color="#456fbc").encode(
        x=alt.X("week_num:O", title="Week"),
        y=alt.Y(f"{y}:Q", title=label, axis=alt.Axis(format=",.0f" if money_axis else "~s")),
        tooltip=[alt.Tooltip("week_num:O", title="Week"),
                 alt.Tooltip(f"{y}:Q", title=label, format=",.2f")]
    ).properties(height=230)
    st.altair_chart(ch, use_container_width=True)


performance, experiments, bonuses, chat, method = st.tabs(["Performance", "Free-delivery experiment", "Bonus analyses", "Ask the Data", "Metric definitions"])

with performance:
    st.markdown(f"**{band} orders · Weeks {weeks[0]}–{weeks[1]} · "
                f"{len(cities)} selected cities**")
    if s["orders"] == 0:
        st.info("No delivered orders match these filters. Any applicable fixed cost is still included.")
    metric_row([
        ("Delivered orders", f"{s['orders']:,}", "Delivered orders only."),
        ("Gross GMV", money(s["gmv"], 0), "Before linked refunds and discounts."),
        ("AOV", money(s["aov"]), "Gross GMV / delivered orders."),
    ])
    metric_row([
        ("Margin / order", money(s["margin_per_order"]), "Includes allocated fixed night store costs."),
        ("Repeat rate", pct(s["repeat_rate"]), "Share of distinct purchasing users with 2+ orders within selected filters."),
        ("On-time delivery", pct(s["on_time"]), "Delivered minutes ≤ promised minutes."),
    ])
    cols = st.columns(3)
    cols[0].caption(f"Net GMV after refunds: **{money(s['net_gmv'], 0)}**")
    cols[1].caption(f"Total contribution: **{money(s['margin'], 0)}**")
    cols[2].caption(f"Refund rate: **{pct(s['refund_rate'])}**")

    st.divider()
    if not f.empty:
        by_week = breakdown(f, ["week_num"])
        by_city = breakdown(f, ["city"])
        left, right = st.columns(2)
        with left:
            st.subheader("Weekly order volume")
            trend(by_week, "orders", "Orders")
        with right:
            st.subheader("Weekly contribution / order")
            trend(by_week, "margin_per_order", "Margin (₹)", True)
        left, right = st.columns(2)
        with left:
            st.subheader("Contribution per order by city")
            bar(by_city, "city", "margin_per_order", "Margin / order", "City", "Margin (₹)", True, True)
        with right:
            st.subheader("GMV by city")
            bar(by_city, "city", "gmv", "GMV", "City", "GMV (₹)", True, True)

        st.divider()
        st.subheader("Margin build-up")
        waterfall = pd.DataFrame({
            "component": ["Net revenue", "Rider", "Packaging", "Night store", "Contribution"],
            "amount": [f["net_revenue"].sum(), -f["rider_cost"].sum(),
                       -f["packaging_cost"].sum(), -f["store_cost"].sum(), s["margin"]]
        })
        bar(waterfall, "component", "amount", "Amount", "Component", "Total INR", True)
        st.caption("Revenue less rider, packaging and fixed store costs. Refunds are accounted for separately in net GMV.")

        st.subheader("Store and hour drill-down")
        st.caption("Choose a city and store in the sidebar to explore its hours and weekly performance.")
        left, right = st.columns(2)
        with left:
            by_store = breakdown(f, ["store_id"])
            bar(by_store, "store_id", "margin_per_order", "Margin / order",
                "Store", "Margin (₹)", True, True)
        with right:
            by_hour = breakdown(f[f["hour"].ge(0)], ["hour"])
            bar(by_hour, "hour", "orders", "Orders", "Hour (IST)", "Orders")
        detail = breakdown(f, ["city", "store_id", "hour_band"])
        st.dataframe(detail[["city", "store_id", "hour_band", "orders", "gmv", "aov",
                             "margin_per_order", "on_time_pct"]].round(2),
                     hide_index=True, use_container_width=True)
        st.download_button("Download filtered summary (CSV)", detail.to_csv(index=False),
                           file_name="zippto_filtered_summary.csv", mime="text/csv")

with experiments:
    st.subheader("Free delivery lifted frequency, not profitability")
    st.caption("Fixed scope: all 42,000 assigned users, weeks 9–16. "
               "The performance filter does not change the randomized experiment readout.")
    freq = experiment[experiment.metric.str.contains("frequency")].iloc[0]
    conv = experiment[experiment.metric.str.contains("conversion")].iloc[0]
    margin = experiment[experiment.metric.str.contains("variable margin .*assigned user", regex=True)].iloc[0]
    metric_row([
        ("Frequency lift", f"{freq.relative_lift_pct:+.2f}%", "ITT frequency; all assigned users."),
        ("Conversion change", f"{conv.difference:+.2f} pp", "Not statistically significant at 5%."),
        ("Variable margin / user change", money(margin.difference), "Treatment minus control, before fixed costs."),
    ])
    st.subheader("Does the uplift persist?")
    wk = weekly.copy()
    wk["week"] = wk["week_num"] - 8
    chart = alt.Chart(wk).mark_line(point=True, strokeWidth=2.5, color="#456fbc").encode(
        x=alt.X("week:O", title="Week since launch"),
        y=alt.Y("relative_lift_pct:Q", title="Frequency lift vs control (%)"),
        tooltip=[alt.Tooltip("week:O"), alt.Tooltip("relative_lift_pct:Q", format=".2f")]
    )
    zero = alt.Chart(pd.DataFrame({"zero": [0]})).mark_rule(color="#97a5b9", strokeDash=[5, 4]).encode(y="zero:Q")
    st.altair_chart((chart + zero).properties(height=280), use_container_width=True)
    st.caption("Lift falls from 36.57% in the first week to approximately zero in the eighth week.")

    st.subheader("Experiment estimates and 95% confidence intervals")
    table = experiment.copy()
    table["p_value"] = table["p_value"].map(lambda x: f"{x:.3g}")
    table["relative_lift_pct"] = table["relative_lift_pct"].round(2)
    for c in ["control", "free_delivery", "difference", "ci95_low", "ci95_high"]:
        table[c] = table[c].round(4)
    st.dataframe(table, hide_index=True, use_container_width=True)
    st.caption("Customer-level normal approximations; ratio-of-totals variance for order metrics. "
               "Fully loaded margin comparisons are descriptive; tests are nominal.")
    st.subheader("Randomization and treatment delivery")
    st.write("Assigned: 20,902 control and 21,098 free delivery. 50:50 allocation test p = 0.3389; "
             "maximum absolute baseline SMD = 0.0255.")
    st.dataframe(balance.round(4), hide_index=True, use_container_width=True)
    st.dataframe(fees.round(2), hide_index=True, use_container_width=True)
    st.subheader("Novelty contrast")
    st.dataframe(novelty, hide_index=True, use_container_width=True)
    st.caption("Compares customers' last two weeks with their first two weeks. The negative contrast is consistent with novelty; causality of this mechanism is not established.")

with bonuses:
    render_bonuses(DATA)

with chat:
    render_chat(data, customers, DATA)

with method:
    st.subheader("Definitions and accounting")
    st.markdown("""
- **Night:** 00:00–03:59 IST; day is everything else. Launch: 28 September 2026 (week 9).
- **Orders:** cleaned delivered orders only. Test and duplicate orders excluded.
- **GMV / AOV:** gross delivered GMV; AOV is gross GMV divided by delivered orders. Net GMV subtracts linked refunds.
- **Margin:** 22% × (GMV − discount) + delivery fee − rider cost − packaging − allocated night store costs, matching the supplied cost sheet.
- **Night fixed cost:** ₹2,300 per enabled store per night, including nights with no orders. For filtered views, it is allocated across the full store-night's orders before filtering; experiment-group comparisons of loaded margin are descriptive.
- **Repeat rate:** customers with at least two delivered orders in the current selection divided by customers with at least one.
- **On-time:** delivered within the promised minutes.
- **Experiment:** intention-to-treat, comparing all assigned users including non-orderers; the experiment tab always shows the full post-launch population.
- **Data:** dashboard uses aggregated monetary statistics and separate anonymous customer order counts (no original order/customer IDs or raw timestamps).
""")
