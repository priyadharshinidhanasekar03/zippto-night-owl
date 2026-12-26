"""Decision scenarios, break-evens, retention ('habit') and service-level checks."""
import json, os, pathlib
import numpy as np, pandas as pd
os.chdir(pathlib.Path(__file__).resolve().parents[1])
o = pd.read_parquet("app_data/orders.parquet"); e = pd.read_parquet("app_data/experiment.parquet")
st = pd.read_parquet("app_data/stores.parquet"); cust = pd.read_csv("data/raw/customers.csv")
o["var_cm"] = o.net_revenue - o.rider_cost - o.packaging_cost
post = o[o.since_launch]; night = post[post.is_night]
users = e.merge(cust, on="customer_id")
n_users = users.groupby(["city", "experiment_group"]).size()
stores = st[st.night_enabled].groupby("city").size()

# Monthly (30 nights) contribution by policy, using weeks 13-16 (after the novelty wore off)
late = night[night.week_no >= 13]; NIGHTS = 28
rows = []
for city in stores.index:
    for policy, arm in [("Everyone pays the fee", "control"), ("Free for everyone", "free_delivery")]:
        x = late[(late.city == city) & (late.experiment_group == arm)]
        per_store_night = len(x) / n_users[city, arm] * n_users[city].sum() / stores[city] / NIGHTS
        v = x.var_cm.mean()
        rows.append({"city": city, "policy": policy, "orders_per_store_night": per_store_night,
                     "var_cm_per_order": v, "breakeven_orders_per_store_night": 2300 / v,
                     "cm_per_order": v - 2300 / per_store_night,
                     "monthly_cm": (per_store_night * v - 2300) * stores[city] * 30,
                     "extra_fee_to_breakeven": max(0, 2300 / per_store_night - v)})
city_sc = pd.DataFrame(rows)
def total(policy, cities): return city_sc[(city_sc.policy == policy) & city_sc.city.isin(cities)].monthly_cm.sum()
allc = list(stores.index); dense = ["Bengaluru", "Mumbai"]
status = sum(total(p, allc) for p in city_sc.policy.unique()) / 2
policies = [
    ("Status quo: half free, 4 cities", status),
    ("Free for everyone, 4 cities", total("Free for everyone", allc)),
    ("End waiver, 4 cities", total("Everyone pays the fee", allc)),
    ("End waiver, Bengaluru + Mumbai only", total("Everyone pays the fee", dense)),
    ("Shut night delivery", 0.0),
]
sc = pd.DataFrame(policies, columns=["policy", "monthly_cm"]); sc["vs_status_quo"] = sc.monthly_cm - status

def repeat(df):
    c = df.groupby("customer_id").size(); return 100 * (c >= 2).mean(), len(c)
nw = night.groupby("week_no").customer_id.apply(set)
retention = [{"week": int(w - 8), "night_customers": len(nw[w]),
              "pct_back_next_week": 100 * len(nw[w] & nw[w + 1]) / len(nw[w]) if w + 1 in nw.index else None} for w in nw.index]
service = []
for name, x in [("night", night), ("day", post[~post.is_night])]:
    service.append({"period": name, "promise_min": int(x.promised_minutes.median()), "avg_minutes": x.delivered_minutes.mean(),
                    "on_time_vs_own_promise": 100 * x.on_time.mean(), "within_10_min": 100 * (x.delivered_minutes <= 10).mean(),
                    "within_15_min": 100 * (x.delivered_minutes <= 15).mean()})
out = {"city_scenarios": city_sc.to_dict("records"), "policies": sc.to_dict("records"),
       "night_repeat": repeat(night)[0], "day_repeat": repeat(post[~post.is_night])[0], "retention": retention, "service": service}
pathlib.Path("reports/scenarios.json").write_text(json.dumps(out, indent=1, default=float))
for k in ["city_scenarios", "policies", "retention", "service"]: print("\n", pd.DataFrame(out[k]).round(2).to_string(index=False))
print(out["night_repeat"], out["day_repeat"])
