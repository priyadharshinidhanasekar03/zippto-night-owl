"""Second, independent implementation of the 12 answers in plain pandas (no SQL, no shared tables).
Compares against reports/answers.json and fails loudly on any mismatch."""
import json, os, pathlib
import pandas as pd
os.chdir(pathlib.Path(__file__).resolve().parents[1])
raw = pd.read_csv("data/raw/orders.csv", dtype={"promo_code": str})
ex = pd.read_csv("data/raw/experiment_assignment.csv"); st = pd.read_csv("data/raw/stores.csv")
rider = pd.read_csv("data/raw/cost_rider_by_hour.csv").set_index("hour").rider_cost_per_order
z = raw.created_at.str.endswith("Z")
raw["ts"] = pd.to_datetime(raw.created_at.str.rstrip("Z").str.replace("T", " "))
raw.loc[z, "ts"] += pd.Timedelta(hours=5, minutes=30)
names = {"bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru", "mumbai": "Mumbai", "bombay": "Mumbai",
         "gurugram": "Gurugram", "gurgaon": "Gurugram", "hyderabad": "Hyderabad", "hyd": "Hyderabad"}
raw["city"] = raw.city.str.strip().str.lower().map(names)
d = raw.drop_duplicates("order_id"); d = d[~d.is_test]
r = d[d.status == "REFUNDED"]; refund = pd.Series(-r.gmv.values, index=r.order_id.str[:-2])
o = d[d.status == "DELIVERED"].copy()
o["ref"] = o.order_id.map(refund).fillna(0); o["night"] = o.ts.dt.hour < 4
p = o[o.ts >= "2026-09-28"].copy()
p["pre"] = 0.22 * (p.gmv - p.discount) + p.delivery_fee - p.ts.dt.hour.map(rider) - 7
n_nights = (p.ts.max().normalize() - pd.Timestamp("2026-09-28")).days + 1
night = p[p.night]; en = st[st.night_enabled]
cm_night = (night.pre.sum() - len(en) * n_nights * 2300) / len(night)
city_cm = {c: (night[night.city == c].pre.sum() - (en.city == c).sum() * n_nights * 2300) / (night.city == c).sum() for c in en.city.unique()}
per_user = night.groupby("customer_id").size()
g = ex.assign(n=ex.customer_id.map(per_user).fillna(0)).groupby("experiment_group").n.mean()
mine = {
    1: [len(o)],
    2: list((p.gmv - p.ref).groupby(p.city).sum().sort_values(ascending=False).round(2)),
    3: [round(100 * p.night.mean(), 2)],
    4: [round(night.gmv.mean(), 2), round(p[~p.night].gmv.mean(), 2)],
    5: [round(100 * (x.delivered_minutes <= x.promised_minutes).mean(), 2) for x in (night, p[~p.night])],
    6: [round(cm_night, 2), round(p[~p.night].pre.mean(), 2)],
    7: [min(city_cm, key=city_cm.get)],
    8: [round(100 * (per_user >= 2).mean(), 2)],
    9: [round(100 * x.ref.sum() / x.gmv.sum(), 3) for x in (night, p[~p.night])],
    10: [len(raw) - raw.order_id.nunique()],
    11: [int(z.sum())],
    12: [round(g["control"], 4), round(g["free_delivery"], 4), round(100 * (g["free_delivery"] / g["control"] - 1), 2)],
}
cols = {1: ["delivered_orders"], 2: ["net_gmv"], 3: ["night_share_pct"], 4: ["aov"], 5: ["on_time_pct"], 6: ["cm_per_order"],
        7: ["city"], 8: ["night_repeat_pct"], 9: ["refund_rate_pct"], 10: ["duplicate_rows_removed"], 11: ["utc_rows"]}
bad = 0
for a in json.loads(pathlib.Path("reports/answers.json").read_text()):
    q, res = a["q"], a["result"]
    if q == 12: sql = [res[0]["night_orders_per_user"], res[1]["night_orders_per_user"], res[1]["lift_vs_control_pct"]]
    elif q == 7: sql = [res[0]["city"]]
    else: sql = [row[cols[q][0]] for row in res]
    ok = len(sql) == len(mine[q]) and all(x == y if isinstance(x, str) else abs(float(x) - float(y)) < 0.011 for x, y in zip(sql, mine[q]))
    bad += not ok
    print(f"Q{q:<3}{'OK  ' if ok else 'FAIL'} sql={sql} pandas={[v.item() if hasattr(v, 'item') else v for v in mine[q]]}")
raise SystemExit(bad)
