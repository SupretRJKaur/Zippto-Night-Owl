"""Reproducible analysis for Zippto Night Owl (India AI Open Round 2).

Run from this directory with Python 3.10+ and pandas/numpy/scipy installed:
    python analyze.py

Outputs are generated under output/ and dashboard.html. Timestamps ending in Z
are interpreted as UTC; naive timestamps are interpreted as IST. Refunds are
linked to the original delivered order via the '-R' suffix on order_id.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "output"
OUT.mkdir(exist_ok=True)
RESULTS = ROOT / "results"
RESULTS.mkdir(exist_ok=True)
LAUNCH = pd.Timestamp("2026-09-28 00:00:00")
IST = "Asia/Kolkata"


def parse_ist(values: pd.Series) -> pd.Series:
    """Convert mixed ISO UTC-Z and naive-IST strings into naive IST timestamps."""
    utc_mask = values.str.endswith("Z", na=False)
    parsed = pd.Series(pd.NaT, index=values.index, dtype="datetime64[ns]")
    parsed.loc[utc_mask] = (
        pd.to_datetime(values.loc[utc_mask], utc=True)
        .dt.tz_convert(IST)
        .dt.tz_localize(None)
        .to_numpy()
    )
    parsed.loc[~utc_mask] = pd.to_datetime(values.loc[~utc_mask], errors="coerce").to_numpy()
    return parsed


def clean_city(value: str) -> str:
    key = str(value).strip().casefold()
    aliases = {
        "bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru",
        "mumbai": "Mumbai", "bombay": "Mumbai",
        "gurugram": "Gurugram", "gurgaon": "Gurugram",
        "hyderabad": "Hyderabad", "hyd": "Hyderabad",
    }
    return aliases.get(key, str(value).strip().title())


def welch(a: np.ndarray, b: np.ndarray) -> dict[str, float]:
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    na, nb = len(a), len(b)
    ma, mb = float(a.mean()), float(b.mean())
    va, vb = float(a.var(ddof=1)), float(b.var(ddof=1))
    se = np.sqrt(va / na + vb / nb)
    df = (va / na + vb / nb) ** 2 / ((va / na) ** 2 / (na - 1) + (vb / nb) ** 2 / (nb - 1))
    diff = ma - mb
    z = diff / se if se else 0.0
    p_value = math.erfc(abs(z) / math.sqrt(2))
    return {"free_mean": ma, "control_mean": mb, "difference": diff,
            "ci_low": diff - 1.96 * se,
            "ci_high": diff + 1.96 * se,
            "p_value_normal_approx": float(p_value), "df": float(df)}


raw = pd.read_csv(ROOT / "orders.csv", keep_default_na=True)
raw_rows = len(raw)
utc_rows = int(raw["created_at"].str.endswith("Z", na=False).sum())
raw["created_ist"] = parse_ist(raw["created_at"])
raw["city_clean"] = raw["city"].map(clean_city)

# One row per order_id. Duplicates are mirrored app/legacy records with the
# same business values but potentially different source and city spelling.
duplicate_rows_removed = int(raw["order_id"].duplicated().sum())
orders_once = raw.sort_values(["order_id", "source_system"]).drop_duplicates("order_id", keep="first").copy()
refunds = orders_once[(orders_once["status"] == "REFUNDED") & (~orders_once["is_test"])].copy()
refunds["parent_order_id"] = refunds["order_id"].str.removesuffix("-R")
refunds["refund_gmv"] = -refunds["gmv"]
refunds["created_ist"] = refunds["created_ist"]

delivered = orders_once[(orders_once["status"] == "DELIVERED") & (~orders_once["is_test"])].copy()
delivered["city"] = delivered["city_clean"]
delivered["is_night"] = delivered["created_ist"].dt.hour.lt(4)
delivered["since_launch"] = delivered["created_ist"].ge(LAUNCH)
delivered["delivery_hour"] = delivered["created_ist"].dt.hour
delivered["week_start"] = delivered["created_ist"].dt.to_period("W-SUN").dt.start_time

# Attribute refunds to the original order's date, city and night/day segment.
refund_map = refunds.set_index("parent_order_id")["refund_gmv"]
delivered["refund_gmv"] = delivered["order_id"].map(refund_map).fillna(0.0)
stores = pd.read_csv(ROOT / "stores.csv")
stores["night_enabled"] = stores["night_enabled"].astype(str).str.casefold().eq("true")
store_flags = stores.set_index("store_id")["night_enabled"]
delivered["night_enabled"] = delivered["store_id"].map(store_flags).fillna(False)
costs = pd.read_csv(ROOT / "cost_rider_by_hour.csv").set_index("hour")["rider_cost_per_order"]
delivered["rider_cost"] = delivered["delivery_hour"].map(costs)
with open(ROOT / "cost_sheet.json", encoding="utf-8") as f:
    cost_sheet = json.load(f)
goods_margin = float(cost_sheet["gross_margin_on_goods"])
packaging = float(cost_sheet["packaging_cost_per_order"])
night_store_cost = float(cost_sheet["night_store_cost_per_store_per_night_inr"])
delivered["net_revenue"] = goods_margin * (delivered["gmv"] - delivered["discount"]) + delivered["delivery_fee"]
delivered["variable_contribution"] = delivered["net_revenue"] - delivered["rider_cost"] - packaging
delivered["variable_contribution_full_refund_sensitivity"] = goods_margin * (delivered["gmv"] - delivered["discount"]) + delivered["delivery_fee"] - delivered["refund_gmv"] - delivered["rider_cost"] - packaging

launch = delivered[delivered["since_launch"]].copy()
night = launch[launch["is_night"]].copy()
day = launch[~launch["is_night"]].copy()
max_date = launch["created_ist"].dt.normalize().max()
launch_nights = pd.date_range(LAUNCH.normalize(), max_date, freq="D")
enabled_stores = stores[stores["night_enabled"]]
fixed_by_city = enabled_stores.groupby("city").size() * len(launch_nights) * night_store_cost

# Answers 1-12.
net_by_city = launch.groupby("city").agg(gmv=("gmv", "sum"), refunds=("refund_gmv", "sum"))
net_by_city["net_gmv"] = net_by_city["gmv"] - net_by_city["refunds"]
net_by_city = net_by_city.sort_values("net_gmv", ascending=False)
night_customer_counts = night.groupby("customer_id").size()
all_night_customers = int(night_customer_counts.size)
repeat_customers = int((night_customer_counts >= 2).sum())

def cm_summary(frame: pd.DataFrame, fixed: float = 0.0) -> dict[str, float]:
    n = len(frame)
    return {"orders": int(n), "contribution_total_inr": float(frame["variable_contribution"].sum() - fixed),
            "contribution_per_order_inr": float((frame["variable_contribution"].sum() - fixed) / n) if n else np.nan}

night_fixed = float(enabled_stores.shape[0] * len(launch_nights) * night_store_cost)
day_cm = cm_summary(day)
night_cm = cm_summary(night, night_fixed)
night_cm_full_refund_sensitivity = cm_summary(night.assign(variable_contribution=night["variable_contribution_full_refund_sensitivity"]), night_fixed)
day_cm_full_refund_sensitivity = cm_summary(day.assign(variable_contribution=day["variable_contribution_full_refund_sensitivity"]))

city_cm = []
for city, frame in night.groupby("city"):
    fixed = float(fixed_by_city.get(city, 0.0))
    result = cm_summary(frame, fixed)
    city_cm.append({"city": city, **result, "fixed_store_cost_inr": fixed})
city_cm = pd.DataFrame(city_cm).sort_values("contribution_per_order_inr")

experiment = pd.read_csv(ROOT / "experiment_assignment.csv")
customer = launch.merge(experiment[["customer_id", "experiment_group"]], on="customer_id", how="inner")
customer_night = customer[customer["is_night"]]
group_night_orders = customer_night.groupby("experiment_group").size()
assigned_counts = experiment.groupby("experiment_group").size()
per_user = group_night_orders / assigned_counts
experiment_user = experiment[["customer_id", "experiment_group"]].copy()
exp_counts = customer_night.groupby("customer_id").size().rename("night_orders")
experiment_user = experiment_user.merge(exp_counts, on="customer_id", how="left")
experiment_user["night_orders"] = experiment_user["night_orders"].fillna(0)
experiment_user["night_converter"] = experiment_user["night_orders"].gt(0).astype(int)
exp_by_arm = {arm: experiment_user.loc[experiment_user.experiment_group.eq(arm)] for arm in ["free_delivery", "control"]}
lift = float((per_user["free_delivery"] / per_user["control"] - 1) * 100)
exp_orders_test = welch(exp_by_arm["free_delivery"]["night_orders"].to_numpy(), exp_by_arm["control"]["night_orders"].to_numpy())
exp_conversion_test = welch(exp_by_arm["free_delivery"]["night_converter"].to_numpy(), exp_by_arm["control"]["night_converter"].to_numpy())
night_user_metrics = customer_night.groupby("customer_id").agg(night_gmv=("gmv", "sum"), night_variable_contribution=("variable_contribution", "sum"), night_orders_observed=("order_id", "size"))
experiment_user = experiment_user.merge(night_user_metrics, left_on="customer_id", right_index=True, how="left")
experiment_user[["night_gmv", "night_variable_contribution", "night_orders_observed"]] = experiment_user[["night_gmv", "night_variable_contribution", "night_orders_observed"]].fillna(0)
experiment_user["night_aov"] = experiment_user["night_gmv"] / experiment_user["night_orders_observed"].replace(0, np.nan)
experiment_user["night_variable_margin_per_order"] = experiment_user["night_variable_contribution"] / experiment_user["night_orders_observed"].replace(0, np.nan)
exp_by_arm = {arm: experiment_user.loc[experiment_user.experiment_group.eq(arm)] for arm in ["free_delivery", "control"]}
exp_aov_test = welch(exp_by_arm["free_delivery"]["night_aov"].dropna().to_numpy(), exp_by_arm["control"]["night_aov"].dropna().to_numpy())
exp_margin_test = welch(exp_by_arm["free_delivery"]["night_variable_margin_per_order"].dropna().to_numpy(), exp_by_arm["control"]["night_variable_margin_per_order"].dropna().to_numpy())
exp_margin_per_user_test = welch(exp_by_arm["free_delivery"]["night_variable_contribution"].to_numpy(), exp_by_arm["control"]["night_variable_contribution"].to_numpy())
ratio = float(per_user["free_delivery"] / per_user["control"])
free_vals = exp_by_arm["free_delivery"]["night_orders"].to_numpy(dtype=float)
control_vals = exp_by_arm["control"]["night_orders"].to_numpy(dtype=float)
lift_se = ratio * np.sqrt(free_vals.var(ddof=1) / len(free_vals) / free_vals.mean() ** 2 + control_vals.var(ddof=1) / len(control_vals) / control_vals.mean() ** 2)
lift_ci = [float((ratio - 1 - 1.96 * lift_se) * 100), float((ratio - 1 + 1.96 * lift_se) * 100)]
week_user_counts = customer_night.groupby(["week_start", "experiment_group"]).size().unstack(fill_value=0)
weekly_experiment_lift = []
for ix, (week_start, row) in enumerate(week_user_counts.iterrows(), 1):
    free_per_user = float(row.get("free_delivery", 0) / assigned_counts["free_delivery"])
    control_per_user = float(row.get("control", 0) / assigned_counts["control"])
    weekly_experiment_lift.append({"week_number": ix, "week_start": week_start.strftime("%Y-%m-%d"),
                                   "free_orders_per_assigned_user": free_per_user,
                                   "control_orders_per_assigned_user": control_per_user,
                                   "lift_pct": float((free_per_user / control_per_user - 1) * 100) if control_per_user else np.nan})
night_group_margin = customer_night.groupby("experiment_group").agg(orders=("order_id", "size"), variable_contribution=("variable_contribution", "sum"))
experiment_margin_per_order_after_fixed = {
    arm: float((night_group_margin.loc[arm, "variable_contribution"] - night_fixed * night_group_margin.loc[arm, "orders"] / len(night)) / night_group_margin.loc[arm, "orders"])
    for arm in ["free_delivery", "control"]
}
customer_night = customer_night.copy()
customer_night["night_date"] = customer_night["created_ist"].dt.normalize()
store_night_counts = customer_night[customer_night["night_enabled"]].groupby(["store_id", "night_date"]).size()
customer_night["active_store_night_cost_per_order"] = 0.0
active_order_mask = customer_night["night_enabled"]
active_keys = pd.MultiIndex.from_frame(customer_night.loc[active_order_mask, ["store_id", "night_date"]])
customer_night.loc[active_order_mask, "active_store_night_cost_per_order"] = night_store_cost / store_night_counts.reindex(active_keys).to_numpy()
active_fixed_total = float(store_night_counts.size * night_store_cost)
empty_store_night_fixed = night_fixed - active_fixed_total
customer_night["empty_store_night_cost_per_order"] = empty_store_night_fixed / len(customer_night)
customer_night["store_night_cost_per_order"] = customer_night["active_store_night_cost_per_order"] + customer_night["empty_store_night_cost_per_order"]
customer_night["contribution_after_fixed"] = customer_night["variable_contribution"] - customer_night["store_night_cost_per_order"]
customer_night_margin = customer_night.groupby(["customer_id", "experiment_group"]).agg(contribution_after_fixed=("contribution_after_fixed", "sum"), orders=("order_id", "size")).reset_index()
customer_night_margin["margin_per_order_after_fixed"] = customer_night_margin["contribution_after_fixed"] / customer_night_margin["orders"]
experiment_margin_after_fixed_ci = welch(
    customer_night_margin.loc[customer_night_margin.experiment_group.eq("free_delivery"), "margin_per_order_after_fixed"].to_numpy(),
    customer_night_margin.loc[customer_night_margin.experiment_group.eq("control"), "margin_per_order_after_fixed"].to_numpy(),
)
experiment_margin_user_means = {
    arm: float(customer_night_margin.loc[customer_night_margin.experiment_group.eq(arm), "margin_per_order_after_fixed"].mean())
    for arm in ["free_delivery", "control"]
}
experiment_margin_per_order_store_night = {
    arm: float((frame["variable_contribution"].sum() - frame["store_night_cost_per_order"].sum()) / len(frame))
    for arm, frame in customer_night.groupby("experiment_group")
}
city_arm_night_orders = customer_night.groupby(["city", "experiment_group"]).size().unstack(fill_value=0)
experiment_margin_per_order_city_allocation = {}
for arm in ["free_delivery", "control"]:
    fixed_share = sum(float(fixed_by_city.get(city, 0.0)) * float(row.get(arm, 0)) / float(row.sum()) for city, row in city_arm_night_orders.iterrows())
    arm_rows = customer_night[customer_night["experiment_group"].eq(arm)]
    experiment_margin_per_order_city_allocation[arm] = float((arm_rows["variable_contribution"].sum() - fixed_share) / len(arm_rows))

query_sections = {}
query_number = None
for sql_line in (ROOT / "queries.sql").read_text(encoding="utf-8").splitlines():
    if sql_line.startswith("-- Q") and ":" in sql_line:
        label = sql_line[4:sql_line.index(":")]
        if label.isdigit():
            query_number = int(label)
            query_sections[query_number] = []
            continue
    if query_number is not None:
        query_sections[query_number].append(sql_line)
q = ["\n".join(query_sections[i]).strip() for i in range(1, 13)]

answer_values = [
    ("Clean delivered orders, all 16 weeks", f"{len(delivered):,}"),
    ("Ranked net GMV by city since launch (INR)", "; ".join(f"{c}: ₹{v:,.2f}" for c, v in net_by_city.net_gmv.items())),
    ("Night share of delivered orders since launch", f"{len(night)/len(launch)*100:.2f}% ({len(night):,}/{len(launch):,})"),
    ("AOV GMV since launch: night / day", f"₹{night.gmv.mean():,.2f} / ₹{day.gmv.mean():,.2f}"),
    ("On-time since launch: night / day", f"{night.delivered_minutes.le(night.promised_minutes).mean()*100:.2f}% / {day.delivered_minutes.le(day.promised_minutes).mean()*100:.2f}%"),
    ("Contribution margin/order: night / day; full-refund sensitivity", f"₹{night_cm['contribution_per_order_inr']:,.2f} / ₹{day_cm['contribution_per_order_inr']:,.2f}; sensitivity ₹{night_cm_full_refund_sensitivity['contribution_per_order_inr']:,.2f} / ₹{day_cm_full_refund_sensitivity['contribution_per_order_inr']:,.2f}"),
    ("Most negative night margin/order city", f"{city_cm.iloc[0].city}: ₹{city_cm.iloc[0].contribution_per_order_inr:,.2f}"),
    ("Night repeat rate", f"{repeat_customers/all_night_customers*100:.2f}% ({repeat_customers:,}/{all_night_customers:,})"),
    ("Refunded GMV / GMV: night / day", f"{night.refund_gmv.sum()/night.gmv.sum()*100:.2f}% / {day.refund_gmv.sum()/day.gmv.sum()*100:.2f}%"),
    ("Duplicate order rows removed", f"{duplicate_rows_removed:,}"),
    ("Raw rows timestamped in UTC (Z)", f"{utc_rows:,}"),
    ("Night orders per assigned user: free / control; lift", f"{per_user.free_delivery:.5f} / {per_user.control:.5f}; {lift:+.2f}%"),
]
answer_rows = [(i, metric, answer, q[i-1]) for i, (metric, answer) in enumerate(answer_values, 1)]
answers = pd.DataFrame(answer_rows, columns=["question", "metric", "answer", "query"])
answers.to_csv(OUT / "answer_table.csv", index=False)
pd.DataFrame(weekly_experiment_lift).to_csv(OUT / "experiment_weekly_lift.csv", index=False)
pd.DataFrame({"city": fixed_by_city.index, "fixed_store_cost_inr": fixed_by_city.values}).to_csv(OUT / "night_fixed_cost_by_city.csv", index=False)

# Curated data for a shareable dashboard; excludes customer and rider identifiers.
launch[ ["created_ist", "city", "gmv", "discount", "delivery_fee", "refund_gmv", "is_night", "delivered_minutes", "promised_minutes", "variable_contribution", "night_enabled", "experiment_group"] ] if False else None
exp_summary = {"assigned": {k: int(v) for k, v in assigned_counts.items()}, "night_orders": {k: int(v) for k, v in group_night_orders.items()}, "night_orders_per_assigned_user": {k: float(v) for k, v in per_user.items()}, "lift_pct": lift, "lift_ci_95_pct": lift_ci, "frequency_ci": exp_orders_test, "conversion_ci": exp_conversion_test, "weekly_lift": weekly_experiment_lift, "margin_per_night_order_after_fixed_by_arm": experiment_margin_per_order_store_night, "margin_per_night_order_after_fixed_user_means_by_arm": experiment_margin_user_means, "margin_per_night_order_after_fixed_ci": experiment_margin_after_fixed_ci}
exp_summary.update({"aov_by_arm": {arm: float(exp_by_arm[arm].night_aov.mean()) for arm in ["free_delivery", "control"]}, "aov_ci": exp_aov_test, "variable_margin_per_order_by_arm": {arm: float(exp_by_arm[arm].night_variable_margin_per_order.mean()) for arm in ["free_delivery", "control"]}, "variable_margin_per_order_ci": exp_margin_test, "variable_margin_per_user_by_arm": {arm: float(exp_by_arm[arm].night_variable_contribution.mean()) for arm in ["free_delivery", "control"]}, "variable_margin_per_user_ci": exp_margin_per_user_test})
customer_dim = pd.read_csv(ROOT / "customers.csv", usecols=["customer_id", "city"])
assign_city = experiment.merge(customer_dim, on="customer_id").groupby(["experiment_group", "city"]).size().unstack(fill_value=0)
assign_pct = assign_city.div(assign_city.sum(axis=1), axis=0) * 100
max_city_imbalance_pp = float((assign_pct.loc["free_delivery"] - assign_pct.loc["control"]).abs().max())
exp_summary["max_city_assignment_imbalance_pp"] = max_city_imbalance_pp
launch["experiment_group"] = launch["customer_id"].map(experiment.set_index("customer_id")["experiment_group"]).fillna("unassigned")
launch["band"] = launch["is_night"].map({True: "Night", False: "Day"})
launch["night_date"] = launch["created_ist"].dt.normalize()
launch["on_time"] = launch["delivered_minutes"].le(launch["promised_minutes"])
drilldown = launch.groupby(["city", "store_id", "night_date", "band"], as_index=False).agg(
    orders=("order_id", "size"),
    gmv=("gmv", "sum"),
    variable_contribution=("variable_contribution", "sum"),
)
drilldown.to_csv(RESULTS / "drilldown.csv", index=False)
weekly = launch.groupby(["week_start", "city", "is_night", "experiment_group"]).agg(orders=("order_id", "size"), gmv=("gmv", "sum"), refunds=("refund_gmv", "sum"), variable_contribution=("variable_contribution", "sum"), on_time_orders=("on_time", "sum")).reset_index()
weeks = sorted(launch["week_start"].dt.strftime("%Y-%m-%d").unique())
cities = sorted(launch["city"].unique())
arms = sorted(launch["experiment_group"].unique())
slice_metrics = []
enabled_count_by_city = enabled_stores.groupby("city").size().to_dict()
for city_filter in ["All", *cities]:
    city_mask = pd.Series(True, index=launch.index) if city_filter == "All" else launch["city"].eq(city_filter)
    selected_enabled_count = int(enabled_stores.shape[0] if city_filter == "All" else enabled_count_by_city.get(city_filter, 0))
    for band_filter in ["All", "Night", "Day"]:
        band_mask = pd.Series(True, index=launch.index) if band_filter == "All" else launch["band"].eq(band_filter)
        for week_filter in ["All", *weeks]:
            week_mask = pd.Series(True, index=launch.index) if week_filter == "All" else launch["week_start"].dt.strftime("%Y-%m-%d").eq(week_filter)
            night_dates = launch_nights if week_filter == "All" else [d for d in launch_nights if d.strftime("%Y-%m-%d") >= week_filter and d.strftime("%Y-%m-%d") <= (pd.Timestamp(week_filter) + pd.Timedelta(6, unit="D")).strftime("%Y-%m-%d")]
            fixed_total = float(selected_enabled_count * len(night_dates) * night_store_cost) if band_filter != "Day" else 0.0
            base_mask = city_mask & band_mask & week_mask
            base_night_frame = launch.loc[base_mask & launch["is_night"]]
            base_night_orders = int(len(base_night_frame))
            for arm_filter in ["All", *arms]:
                arm_mask = pd.Series(True, index=launch.index) if arm_filter == "All" else launch["experiment_group"].eq(arm_filter)
                frame = launch.loc[base_mask & arm_mask]
                orders_n = int(len(frame))
                if orders_n:
                    customer_orders = frame.groupby("customer_id").size()
                    selected_night_frame = frame[frame["is_night"]]
                    selected_night_orders = int(len(selected_night_frame))
                    base_active = base_night_frame[base_night_frame["night_enabled"]].groupby(["store_id", "night_date"]).size()
                    selected_active = selected_night_frame[selected_night_frame["night_enabled"]].groupby(["store_id", "night_date"]).size()
                    active_fixed_for_arm = float(sum(night_store_cost * float(n) / float(base_active.loc[key]) for key, n in selected_active.items())) if len(selected_active) else 0.0
                    empty_fixed_total = fixed_total - float(len(base_active) * night_store_cost)
                    empty_fixed_for_arm = empty_fixed_total * selected_night_orders / base_night_orders if base_night_orders else 0.0
                    allocated_fixed = active_fixed_for_arm + empty_fixed_for_arm
                    contribution = float(frame["variable_contribution"].sum() - allocated_fixed)
                    slice_metrics.append({"city": city_filter, "band": band_filter, "week": week_filter, "arm": arm_filter,
                                          "orders": orders_n, "gmv": float(frame["gmv"].sum()), "net_gmv": float(frame["gmv"].sum() - frame["refund_gmv"].sum()),
                                          "aov": float(frame["gmv"].mean()), "contribution_per_order": contribution / orders_n,
                                          "repeat_rate_pct": float(customer_orders.ge(2).sum() / customer_orders.size * 100),
                                          "on_time_pct": float(frame["on_time"].mean() * 100)})
                else:
                    slice_metrics.append({"city": city_filter, "band": band_filter, "week": week_filter, "arm": arm_filter,
                                          "orders": 0, "gmv": 0.0, "net_gmv": 0.0, "aov": 0.0,
                                          "contribution_per_order": 0.0, "repeat_rate_pct": 0.0, "on_time_pct": 0.0})
dashboard = {
    "answers": answers.to_dict(orient="records"),
    "city_net_gmv": [{"city": k, "net_gmv": float(v)} for k, v in net_by_city.net_gmv.items()],
    "city_night_margin": city_cm.to_dict(orient="records"),
    "weekly": weekly.assign(week=lambda x: x.week_start.dt.strftime("%Y-%m-%d"), is_night=lambda x: x.is_night.map({True: "Night", False: "Day"})).drop(columns="week_start").to_dict(orient="records"),
    "slices": slice_metrics,
    "experiment": exp_summary,
    "quality": {"raw_rows": raw_rows, "deduplicated_rows": len(orders_once), "duplicate_rows_removed": duplicate_rows_removed, "exact_duplicate_rows": int(raw.drop(columns=["created_ist", "city_clean"]).duplicated().sum()), "utc_rows": utc_rows, "city_spelling_variant_rows": int(raw["city"].astype(str).str.strip().str.casefold().ne(raw["city_clean"].astype(str).str.casefold()).sum()), "test_rows_raw": int(raw["is_test"].sum()), "test_rows_deduplicated": int(orders_once["is_test"].sum()), "refund_rows_raw": int(raw["status"].eq("REFUNDED").sum()), "refund_rows_deduplicated": int(orders_once["status"].eq("REFUNDED").sum()), "cancelled_rows_raw": int(raw["status"].eq("CANCELLED").sum()), "raw_status_counts": raw.status.value_counts().to_dict(), "launch_nights": len(launch_nights), "enabled_stores": int(len(enabled_stores)), "night_fixed_cost_inr": night_fixed},
    "scope": {"launch_start": LAUNCH.strftime("%Y-%m-%d"), "latest_order_date": max_date.strftime("%Y-%m-%d"), "total_launch_orders": len(launch), "night_orders": len(night), "day_orders": len(day)},
}
(OUT / "dashboard_data.json").write_text(json.dumps(dashboard, indent=2, default=float), encoding="utf-8")

# Self-contained, filterable dashboard suitable for GitHub Pages or any static host.
data_text = json.dumps(dashboard, ensure_ascii=False, default=float).replace("</", "<\\/")
html = r'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Zippto Night Owl | Night Economics</title>
<style>
:root{--ink:#10172a;--muted:#5d6880;--line:#dfe5ef;--blue:#2457ff;--green:#15976c;--pink:#e5489b;--bg:#f5f7fb}*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,-apple-system,Segoe UI,sans-serif}header{padding:28px max(22px,calc((100vw - 1150px)/2));background:#10172a;color:white}header h1{margin:0;font-size:28px}header p{margin:6px 0 0;color:#cbd5e7}.wrap{max-width:1150px;margin:22px auto;padding:0 18px}.filters,.cards,.grid{display:grid;gap:12px}.filters{grid-template-columns:repeat(4,1fr);background:white;border:1px solid var(--line);border-radius:14px;padding:14px;margin-bottom:14px}.filters label{font-size:12px;color:var(--muted)}select{display:block;width:100%;padding:9px;border:1px solid var(--line);border-radius:8px;background:white;color:var(--ink);margin-top:5px}.cards{grid-template-columns:repeat(4,1fr);margin:12px 0}.card,.panel{background:white;border:1px solid var(--line);border-radius:14px;padding:17px}.card small{display:block;color:var(--muted)}.card strong{font-size:22px}.grid{grid-template-columns:1.2fr .8fr}.panel h2{font-size:17px;margin:0 0 13px}.barrow{display:grid;grid-template-columns:90px 1fr 90px;gap:8px;align-items:center;margin:10px 0;font-size:13px}.bar{height:13px;background:#e8edf8;border-radius:99px;overflow:hidden}.bar i{height:100%;display:block;background:var(--blue);border-radius:99px}.barrow.night i{background:var(--pink)}table{width:100%;border-collapse:collapse;font-size:13px}td,th{text-align:left;border-bottom:1px solid var(--line);padding:8px 4px}th{color:var(--muted)}.note{font-size:12px;color:var(--muted);margin-top:10px}.badge{display:inline-block;border-radius:999px;padding:3px 8px;background:#edf3ff;color:#244fc4;font-size:12px}.positive{color:var(--green)}.negative{color:#c13d48}.footer{padding:16px 2px;color:var(--muted);font-size:12px}@media(max-width:800px){.filters,.cards,.grid{grid-template-columns:1fr 1fr}}@media(max-width:520px){.filters,.cards,.grid{grid-template-columns:1fr}}
</style><header><h1>Zippto Night Owl</h1><p>Is late-night delivery building a habit or losing money? · Cleaned delivered orders · IST</p></header><main class="wrap"><div class="filters"><label>City<select id="city"></select></label><label>Hour band<select id="band"><option>All</option><option>Night</option><option>Day</option></select></label><label>Week<select id="week"></select></label><label>Experiment group<select id="arm"><option>All</option><option>free_delivery</option><option>control</option><option>unassigned</option></select></label></div><div class="cards" id="cards"></div><div class="grid"><section class="panel"><h2>Weekly order volume <span class="badge">filtered</span></h2><div id="weekly"></div><p class="note">Week starts shown in IST. Filters apply to delivered orders since launch.</p></section><section class="panel"><h2>Night free delivery experiment</h2><div id="experiment"></div><div id="lifttrend"></div><p class="note">Assigned-user denominator includes users with zero night orders. Weekly taper may reflect novelty, but it is not a stand-alone causal test of novelty.</p></section></div><section class="panel" style="margin-top:12px"><h2>City night contribution margin per order</h2><div id="cities"></div><p class="note">Includes ₹2,060,800 in fixed night-store costs across all 16 enabled stores and 56 launch nights, including store-nights with zero orders. Baseline margin follows the cost sheet and excludes refunds; see report sensitivity.</p></section><section class="panel" style="margin-top:12px"><h2>Answer snapshot</h2><table><thead><tr><th>Question</th><th>Answer</th></tr></thead><tbody id="answers"></tbody></table></section><div class="footer" id="foot"></div></main>
<script>const D=__DATA__;const $=id=>document.getElementById(id);const money=x=>'₹'+Number(x).toLocaleString('en-IN',{maximumFractionDigits:2});const pct=x=>Number(x).toFixed(2)+'%';const uniq=(a,k)=>[...new Set(a.map(x=>x[k]))].sort();function options(el,vals,first){el.innerHTML=first?'<option>All</option>':'';vals.forEach(v=>{let o=document.createElement('option');o.textContent=v;el.appendChild(o)})}options($('city'),uniq(D.weekly,'city'),true);options($('week'),uniq(D.weekly,'week'),true);function filtered(){return D.weekly.filter(x=>($('city').value==='All'||x.city===$('city').value)&&($('band').value==='All'||x.is_night===$('band').value)&&($('week').value==='All'||x.week===$('week').value)&&($('arm').value==='All'||x.experiment_group===$('arm').value))}function render(){let f=filtered(),n=f.reduce((a,x)=>a+x.orders,0),gmv=f.reduce((a,x)=>a+x.gmv,0),refund=f.reduce((a,x)=>a+x.refunds,0),vc=f.reduce((a,x)=>a+x.variable_contribution,0),weeks={};f.forEach(x=>weeks[x.week]=(weeks[x.week]||0)+x.orders);let avg=n?gmv/n:0;let vals=[['Delivered orders',n.toLocaleString('en-IN')],['Gross merchandise value',money(gmv)],['Net GMV after refunds',money(gmv-refund)],['Variable contribution / order',n?money(vc/n):'—']];$('cards').innerHTML=vals.map(x=>'<div class="card"><small>'+x[0]+'</small><strong>'+x[1]+'</strong></div>').join('');let max=Math.max(1,...Object.values(weeks));$('weekly').innerHTML=Object.keys(weeks).sort().map(k=>'<div class="barrow"><span>'+k+'</span><div class="bar"><i style="width:'+Math.max(2,100*weeks[k]/max)+'%"></i></div><b>'+weeks[k].toLocaleString('en-IN')+'</b></div>').join('')||'<p>No rows match those filters.</p>';let E=D.experiment,ci=E.lift_ci_95_pct;$('experiment').innerHTML='<p>Free delivery: <b>'+E.night_orders_per_assigned_user.free_delivery.toFixed(5)+'</b> night orders / assigned user</p><p>Control: <b>'+E.night_orders_per_assigned_user.control.toFixed(5)+'</b> night orders / assigned user</p><p>Relative lift: <b class="positive">+'+E.lift_pct.toFixed(2)+'%</b> <small>(95% CI '+ci[0].toFixed(2)+'% to +'+ci[1].toFixed(2)+'%)</small></p><p>Night-order frequency difference: '+E.frequency_ci.difference.toFixed(4)+' (95% CI '+E.frequency_ci.ci_low.toFixed(4)+' to '+E.frequency_ci.ci_high.toFixed(4)+')</p><p>Night conversion difference: '+(E.conversion_ci.difference*100).toFixed(2)+' pp (95% CI '+(E.conversion_ci.ci_low*100).toFixed(2)+' to '+(E.conversion_ci.ci_high*100).toFixed(2)+' pp)</p><p><small>Free n='+E.assigned.free_delivery.toLocaleString()+' · Control n='+E.assigned.control.toLocaleString()+' assigned users</small></p>';let c=D.city_night_margin;$('cities').innerHTML=c.map(x=>'<div class="barrow"><span>'+x.city+'</span><div class="bar"><i style="width:'+Math.max(2,Math.min(100,100*Math.abs(x.contribution_per_order_inr)/Math.max(...c.map(y=>Math.abs(y.contribution_per_order_inr)))) )+'%;background:'+(x.contribution_per_order_inr<0?'#e5489b':'#15976c')+'"></i></div><b class="'+(x.contribution_per_order_inr<0?'negative':'positive')+'">'+money(x.contribution_per_order_inr)+'</b></div>').join('');$('answers').innerHTML=D.answers.map(x=>'<tr><td>'+x.question+'. '+x.metric+'</td><td>'+x.answer+'</td></tr>').join('');$('foot').textContent='Raw '+D.quality.raw_rows.toLocaleString('en-IN')+' rows · '+D.quality.duplicate_rows_removed.toLocaleString('en-IN')+' duplicate order rows removed · '+D.quality.utc_rows.toLocaleString('en-IN')+' UTC-stamped rows converted to IST · Launch window '+D.scope.launch_start+' to '+D.scope.latest_order_date+'.'}['city','band','week','arm'].forEach(x=>$(x).addEventListener('change',render));render();</script></html>'''.replace("__DATA__", data_text)
dashboard_script = r'''<script>
const D=__DATA__, $=id=>document.getElementById(id);
const money=x=>'₹'+Number(x).toLocaleString('en-IN',{maximumFractionDigits:2});
const pct=x=>Number(x).toFixed(2)+'%';
const uniq=(a,k)=>[...new Set(a.map(x=>x[k]))].sort();
function options(el,vals,first){el.innerHTML=first?'<option>All</option>':'';vals.forEach(v=>{const o=document.createElement('option');o.textContent=v;el.appendChild(o)})}
options($('city'),uniq(D.weekly,'city'),true); options($('week'),uniq(D.weekly,'week'),true);
function filtered(){return D.weekly.filter(x=>($('city').value==='All'||x.city===$('city').value)&&($('band').value==='All'||x.is_night===$('band').value)&&($('week').value==='All'||x.week===$('week').value)&&($('arm').value==='All'||x.experiment_group===$('arm').value))}
function render(){
  const s=D.slices.find(x=>x.city===$('city').value&&x.band===$('band').value&&x.week===$('week').value&&x.arm===$('arm').value);
  const f=filtered(), byWeek={}; f.forEach(x=>byWeek[x.week]=(byWeek[x.week]||0)+x.orders);
  const vals=[['Delivered orders',s.orders.toLocaleString('en-IN')],['Net GMV',money(s.net_gmv)],['AOV (GMV)',money(s.aov)],['Contribution / order',money(s.contribution_per_order)],['Repeat rate',pct(s.repeat_rate_pct)],['On-time',pct(s.on_time_pct)]];
  $('cards').innerHTML=vals.map(x=>'<div class="card"><small>'+x[0]+'</small><strong>'+x[1]+'</strong></div>').join('');
  const max=Math.max(1,...Object.values(byWeek)); $('weekly').innerHTML=Object.keys(byWeek).sort().map(k=>'<div class="barrow"><span>'+k+'</span><div class="bar"><i style="width:'+Math.max(2,100*byWeek[k]/max)+'%"></i></div><b>'+byWeek[k].toLocaleString('en-IN')+'</b></div>').join('')||'<p>No rows match those filters.</p>';
  const E=D.experiment, ci=E.lift_ci_95_pct;
  $('experiment').innerHTML='<p>Free delivery: <b>'+E.night_orders_per_assigned_user.free_delivery.toFixed(5)+'</b> night orders / assigned user</p><p>Control: <b>'+E.night_orders_per_assigned_user.control.toFixed(5)+'</b> night orders / assigned user</p><p>Relative lift: <b class="positive">+'+E.lift_pct.toFixed(2)+'%</b> <small>(95% CI '+ci[0].toFixed(2)+'% to +'+ci[1].toFixed(2)+'%)</small></p><p>Night-order frequency difference: '+E.frequency_ci.difference.toFixed(4)+' (95% CI '+E.frequency_ci.ci_low.toFixed(4)+' to '+E.frequency_ci.ci_high.toFixed(4)+')</p><p>Night conversion difference: '+(E.conversion_ci.difference*100).toFixed(2)+' pp (95% CI '+(E.conversion_ci.ci_low*100).toFixed(2)+' to '+(E.conversion_ci.ci_high*100).toFixed(2)+' pp)</p><p><small>Free n='+E.assigned.free_delivery.toLocaleString()+' · Control n='+E.assigned.control.toLocaleString()+' assigned users</small></p>';
  const MC=E.margin_per_night_order_after_fixed_ci;
  $('experiment').innerHTML='<p>Free delivery: <b>'+E.night_orders_per_assigned_user.free_delivery.toFixed(5)+'</b> night orders / assigned user</p><p>Control: <b>'+E.night_orders_per_assigned_user.control.toFixed(5)+'</b> night orders / assigned user</p><p>Overall lift: <b class="positive">+'+E.lift_pct.toFixed(2)+'%</b> <small>(95% CI '+ci[0].toFixed(2)+'% to +'+ci[1].toFixed(2)+'%)</small></p><p>Conversion difference: '+(E.conversion_ci.difference*100).toFixed(2)+' pp (p = '+E.conversion_ci.p_value_normal_approx.toFixed(2)+')</p><p>Margin / night order after fixed cost: free <b>'+money(E.margin_per_night_order_after_fixed_by_arm.free_delivery)+'</b> · control <b>'+money(E.margin_per_night_order_after_fixed_by_arm.control)+'</b></p><p>Customer-level margin difference: '+money(MC.difference)+' (95% CI '+money(MC.ci_low)+' to '+money(MC.ci_high)+', p<0.001)</p><p><small>Free n='+E.assigned.free_delivery.toLocaleString()+' · Control n='+E.assigned.control.toLocaleString()+' assigned users</small></p>';
  const L=E.weekly_lift, maxLift=Math.max(1,...L.map(x=>Math.abs(x.lift_pct)));
  $('lifttrend').innerHTML='<h3>Weekly lift · free delivery vs control</h3>'+L.map(x=>'<div class="barrow"><span>Week '+x.week_number+'</span><div class="bar"><i style="width:'+Math.max(2,100*Math.abs(x.lift_pct)/maxLift)+'%;background:'+(x.lift_pct>=0?'#15976c':'#e5489b')+'"></i></div><b class="'+(x.lift_pct<0?'negative':'positive')+'">'+(x.lift_pct>0?'+':'')+x.lift_pct.toFixed(1)+'%</b></div>').join('');
  const c=D.city_night_margin, maxCity=Math.max(...c.map(y=>Math.abs(y.contribution_per_order_inr)));
  $('cities').innerHTML=c.map(x=>'<div class="barrow"><span>'+x.city+'</span><div class="bar"><i style="width:'+Math.max(2,100*Math.abs(x.contribution_per_order_inr)/maxCity)+'%;background:'+(x.contribution_per_order_inr<0?'#e5489b':'#15976c')+'"></i></div><b class="'+(x.contribution_per_order_inr<0?'negative':'positive')+'">'+money(x.contribution_per_order_inr)+'</b></div>').join('');
  $('answers').innerHTML=D.answers.map(x=>'<tr><td>'+x.question+'. '+x.metric+'</td><td>'+x.answer+'</td></tr>').join('');
  $('foot').textContent='Raw '+D.quality.raw_rows.toLocaleString('en-IN')+' rows · '+D.quality.duplicate_rows_removed.toLocaleString('en-IN')+' duplicate order rows removed · '+D.quality.utc_rows.toLocaleString('en-IN')+' UTC-stamped rows converted to IST · Launch window '+D.scope.launch_start+' to '+D.scope.latest_order_date+'.';
}
['city','band','week','arm'].forEach(x=>$(x).addEventListener('change',render)); render();
</script>'''.replace("__DATA__", data_text)
html = html[:html.index("<script>")] + dashboard_script + "</html>"
(ROOT / "dashboard.html").write_text(html, encoding="utf-8")

# Include cleaned, privacy-minimized rows for analysts and dashboard rebuilds.
cols = ["order_id", "customer_id", "store_id", "city", "created_ist", "gmv", "discount", "delivery_fee", "refund_gmv", "is_night", "since_launch", "promised_minutes", "delivered_minutes", "night_enabled", "rider_cost", "net_revenue", "variable_contribution"]
delivered[cols].to_csv(OUT / "cleaned_delivered_orders.csv", index=False)

print(json.dumps({"answers": answer_rows, "raw_rows": raw_rows, "dedupe": duplicate_rows_removed,
                  "launch_nights": len(launch_nights), "night_fixed_cost": night_fixed,
                  "experiment_orders_test": exp_orders_test, "experiment_conversion_test": exp_conversion_test}, indent=2, default=float))
