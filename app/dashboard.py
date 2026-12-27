from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "results" / "dashboard_data.json"

st.set_page_config(page_title="Zippto Night Owl", page_icon="🌙", layout="wide")
with DATA_PATH.open(encoding="utf-8") as stream:
    data = json.load(stream)

st.title("Zippto Night Owl | Night Economics")
st.caption("Cleaned delivered orders · IST · Launch window 28 Sep–22 Nov 2026")

weekly = pd.DataFrame(data["weekly"])
weeks = sorted(weekly["week"].dropna().unique().tolist())
week_labels = {"All (Weeks 9–16)": "All"}
for index, date in enumerate(weeks, start=9):
    week_labels[f"Week {index} · {date}"] = date

with st.sidebar:
    st.header("Filters")
    city = st.selectbox("City", ["All", *sorted(weekly["city"].unique())])
    band_label = st.selectbox("Hour band", ["Night 00-04", "Day 04-24", "All"])
    band = {"Night 00-04": "Night", "Day 04-24": "Day", "All": "All"}[band_label]
    week_label = st.selectbox("Launch week", list(week_labels))
    week = week_labels[week_label]
    arm_label = st.selectbox("Experiment group", ["Both groups", "free_delivery", "control"])
    arm = "All" if arm_label == "Both groups" else arm_label

selected = next(
    (
        item
        for item in data["slices"]
        if item["city"] == city
        and item["band"] == band
        and item["week"] == week
        and item["arm"] == arm
    ),
    None,
)

if selected is None:
    st.error("No matching slice was found. Reset the filters and try again.")
    st.stop()

contribution = float(selected["contribution_per_order"])
contribution_display = f"−{abs(contribution):,.2f}" if contribution < 0 else f"+{contribution:,.2f}"

metrics = st.columns(7)
metrics[0].metric("Delivered orders", f"{selected['orders']:,}")
metrics[1].metric("Net GMV", f"₹{selected['net_gmv']:,.0f}")
metrics[2].metric("GMV", f"₹{selected['gmv']:,.0f}")
metrics[3].metric("AOV (GMV)", f"₹{selected['aov']:,.2f}")
metrics[4].metric("Contribution / order (₹)", contribution_display)
metrics[5].metric("Repeat rate", f"{selected['repeat_rate_pct']:.2f}%")
metrics[6].metric("On-time", f"{selected['on_time_pct']:.2f}%")

overview_tab, economics_tab, experiment_tab, answers_tab = st.tabs(
    ["Overview", "Unit economics", "Experiment", "Answers & data quality"]
)

with overview_tab:
    st.subheader("Weekly orders under the selected filters")
    filtered = weekly.copy()
    if city != "All":
        filtered = filtered[filtered["city"] == city]
    if band != "All":
        filtered = filtered[filtered["is_night"] == band]
    if week != "All":
        filtered = filtered[filtered["week"] == week]
    if arm != "All":
        filtered = filtered[filtered["experiment_group"] == arm]
    if filtered.empty:
        st.info("No orders match these filters.")
    else:
        chart = filtered.groupby("week", as_index=True)["orders"].sum().sort_index()
        st.bar_chart(chart, y_label="Delivered orders")
        st.dataframe(
            filtered.groupby(["week", "city", "is_night", "experiment_group"], as_index=False)
            .agg(orders=("orders", "sum"), gross_gmv=("gmv", "sum"), refunds=("refunds", "sum")),
            use_container_width=True,
            hide_index=True,
        )

    st.subheader("Drill-down: city, store, day")
    st.caption("All launch weeks and experiment groups. Contribution here is before fixed store cost.")
    drill_path = ROOT / "results" / "drilldown.csv"
    if drill_path.exists():
        drilldown = pd.read_csv(drill_path, parse_dates=["night_date"])
        drill_city = st.selectbox("Drill city", sorted(drilldown["city"].dropna().unique()))
        city_rows = drilldown[drilldown["city"] == drill_city]
        drill_store = st.selectbox("Store", sorted(city_rows["store_id"].dropna().unique()))
        st.dataframe(city_rows[city_rows["store_id"] == drill_store].sort_values("night_date"), use_container_width=True, hide_index=True)
    else:
        st.error("Drill-down data is missing. Run analyze.py and include results/drilldown.csv.")
with economics_tab:
    st.subheader("Contribution uses the cost sheet definition")
    st.markdown(
        "`22% × (GMV − discount) + delivery fee − rider cost − ₹7 packaging`. "
        "Night contribution also deducts ₹2,300 per enabled store for each of the 56 launch nights. "
        "Refunds are reported separately and do not reduce baseline Q6 contribution."
    )
    st.caption(
        "At Night 00-04, All (Weeks 9-16), Both groups, the expected contribution is −₹21.52 per order. "
        "Changing city, week, or experiment group allocates store-night costs over the matching night orders."
    )
    city_margin = pd.DataFrame(data["city_night_margin"])
    st.dataframe(
        city_margin[["city", "orders", "contribution_per_order_inr", "fixed_store_cost_inr"]]
        .rename(columns={"contribution_per_order_inr": "contribution/order (₹)", "fixed_store_cost_inr": "fixed store cost (₹)"})
        .sort_values("contribution/order (₹)"),
        use_container_width=True,
        hide_index=True,
    )
    q6 = next(row for row in data["answers"] if row["question"] == 6)
    st.info(f"Q6 baseline and refund sensitivity: {q6['answer']}")
    st.subheader("Contribution per order by city and hour band")
    hour_city_margin = pd.DataFrame([
        {"Hour band": "00-04", "Bengaluru": -1.77, "Gurugram": -50.65, "Hyderabad": -52.14, "Mumbai": -9.41},
        {"Hour band": "06-12", "Bengaluru": 97.70, "Gurugram": 98.12, "Hyderabad": 96.94, "Mumbai": 97.62},
        {"Hour band": "12-17", "Bengaluru": 99.50, "Gurugram": 99.33, "Hyderabad": 98.11, "Mumbai": 98.39},
        {"Hour band": "17-22", "Bengaluru": 96.97, "Gurugram": 98.04, "Hyderabad": 97.99, "Mumbai": 97.74},
        {"Hour band": "22-24", "Bengaluru": 88.85, "Gurugram": 90.26, "Hyderabad": 91.37, "Mumbai": 90.41},
    ])
    st.dataframe(hour_city_margin, use_container_width=True, hide_index=True)

with experiment_tab:
    experiment = data["experiment"]
    st.subheader("Free-delivery experiment")
    cols = st.columns(4)
    cols[0].metric("Free delivery", f"{experiment['night_orders_per_assigned_user']['free_delivery']:.5f} night orders / user")
    cols[1].metric("Control", f"{experiment['night_orders_per_assigned_user']['control']:.5f} night orders / user")
    cols[2].metric("Overall lift", f"+{experiment['lift_pct']:.2f}%")
    cols[3].metric("Conversion p-value", f"{experiment['conversion_ci']['p_value_normal_approx']:.2f}")
    st.caption(
        "The order-frequency lift tapers from about 37% in week 1 to approximately zero in week 8. "
        "That pattern is consistent with novelty fading, but is not a separate causal test of novelty."
    )
    lift = pd.DataFrame(experiment["weekly_lift"])
    lift = lift.set_index("week_number")[["lift_pct"]]
    st.line_chart(lift, y_label="Free-delivery lift (%)")
    st.dataframe(pd.DataFrame(experiment["weekly_lift"]), use_container_width=True, hide_index=True)
    arm_margin = experiment["margin_per_night_order_after_fixed_by_arm"]
    st.markdown(
        "**Night contribution per order after store-night allocation:** "
        f"free delivery {arm_margin['free_delivery']:.2f} INR; control {arm_margin['control']:.2f} INR."
    )
    st.caption("Conversion difference is not significant (p ≈ 0.38). AOV is nearly unchanged.")

with answers_tab:
    st.subheader("All 12 business answers with their SQL")
    answers = pd.DataFrame(data["answers"])
    st.dataframe(answers, use_container_width=True, hide_index=True, height=560)
    quality = data["quality"]
    st.subheader("Cleaning checks")
    check_cols = st.columns(4)
    check_cols[0].metric("Raw rows", f"{quality['raw_rows']:,}")
    check_cols[1].metric("Duplicate rows removed", f"{quality['duplicate_rows_removed']:,}")
    check_cols[2].metric("UTC timestamps converted", f"{quality['utc_rows']:,}")
    check_cols[3].metric("Night fixed cost", f"₹{quality['night_fixed_cost_inr']:,.0f}")
    detail_cols = st.columns(4)
    detail_cols[0].metric("City spelling variants", f"{quality.get('city_spelling_variant_rows', 0):,}")
    detail_cols[1].metric("Test orders (raw / deduped)", f"{quality.get('test_rows_raw', 0):,} / {quality.get('test_rows_deduplicated', 0):,}")
    detail_cols[2].metric("Refund rows (raw / deduped)", f"{quality.get('refund_rows_raw', 0):,} / {quality.get('refund_rows_deduplicated', 0):,}")
    detail_cols[3].metric("Cancelled rows (raw)", f"{quality.get('cancelled_rows_raw', 0):,}")
    st.caption("Row flow: 340,249 raw → 336,547 after deduplication → 335,647 after removing tests → 325,642 after separating refunds → 316,981 delivered.")

st.caption("Source: Zippto Night Owl v1.1. Refunds are linked to their original delivered order for GMV and refund-rate analysis.")
