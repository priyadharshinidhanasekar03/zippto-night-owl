"""Experiment readout: randomisation checks, intention-to-treat effects with CIs, novelty, heterogeneity,
day-order spillover and the night-habit question. Run after run_pipeline.py."""
import json, os, pathlib
import numpy as np, pandas as pd
from scipy import stats
import statsmodels.formula.api as smf

os.chdir(pathlib.Path(__file__).resolve().parents[1])
o = pd.read_parquet("app_data/orders.parquet")
e = pd.read_parquet("app_data/experiment.parquet")[["customer_id", "experiment_group"]]
cust = pd.read_csv("data/raw/customers.csv", parse_dates=["signup_date"])
u = e.merge(cust, on="customer_id").set_index("customer_id")
T = (u.experiment_group == "free_delivery").astype(int)
o["var_cm"] = o.net_revenue - o.rider_cost - o.packaging_cost   # store cost is fixed: not changed by the arm
pre, post = o[~o.since_launch], o[o.since_launch]
night = post[post.is_night]

def per_user(df, col=None):
    g = df.groupby("customer_id")
    s = g.size() if col is None else g[col].sum()
    return s.reindex(u.index, fill_value=0).astype(float)

u["pre_orders"] = per_user(pre); u["pre_gmv"] = per_user(pre, "gmv"); u["pre_cm"] = per_user(pre, "var_cm")
u["tenure_days"] = (pd.Timestamp("2026-09-28") - u.signup_date).dt.days

# ---------- 1. randomisation ----------
n_c, n_t = int((T == 0).sum()), int(T.sum())
balance = [{"check": "Sample ratio (50/50)", "control": n_c, "free_delivery": n_t,
            "p_value": stats.chisquare([n_c, n_t]).pvalue, "std_diff": None}]
def smd(a, b): return (b.mean() - a.mean()) / np.sqrt((a.var() + b.var()) / 2)
for label, x in [("Pre-launch orders per user", u.pre_orders), ("Pre-launch GMV per user", u.pre_gmv),
                 ("Pre-launch variable CM per user", u.pre_cm), ("Days since signup", u.tenure_days.astype(float))]:
    a, b = x[T == 0], x[T == 1]
    balance.append({"check": label, "control": a.mean(), "free_delivery": b.mean(),
                    "p_value": stats.ttest_ind(a, b, equal_var=False).pvalue, "std_diff": smd(a, b)})
ct = pd.crosstab(u.city, u.experiment_group)
balance.append({"check": "City mix (chi-square)", "control": None, "free_delivery": None,
                "p_value": stats.chi2_contingency(ct)[1], "std_diff": None})

# ---------- 2. effects (per assigned user, ITT) ----------
def row(metric, a, b, diff, se, kind="per user"):
    return {"metric": metric, "control": a, "free_delivery": b, "diff": diff, "ci_low": diff - 1.96 * se,
            "ci_high": diff + 1.96 * se, "lift_pct": 100 * diff / abs(a) if a else None,
            "p_value": float(2 * stats.norm.sf(abs(diff / se))), "unit": kind}

def welch(metric, x):
    a, b = x[T == 0], x[T == 1]
    return row(metric, a.mean(), b.mean(), b.mean() - a.mean(), np.sqrt(a.var() / len(a) + b.var() / len(b)))

def cuped(metric, y, x):
    theta = np.cov(y, x)[0, 1] / x.var()
    adj = y - theta * (x - x.mean())
    r = welch(metric, adj)
    r["variance_reduction_pct"] = 100 * (1 - adj.var() / y.var())
    return r

def ratio(metric, col):
    """Per-order mean among night orders, delta-method SE clustered on user."""
    num, den = per_user(night, col), per_user(night)
    out = []
    for arm in (0, 1):
        y, n = num[T == arm], den[T == arm]
        R = y.sum() / n.sum()
        out.append((R, ((y - R * n) ** 2).sum() / (len(n) - 1) / len(n) / n.mean() ** 2))
    return row(metric, out[0][0], out[1][0], out[1][0] - out[0][0], np.sqrt(out[0][1] + out[1][1]), "per night order")

n_orders = per_user(night)
effects = [
    welch("Conversion: placed any night order", (n_orders > 0).astype(float)),
    welch("Frequency: night orders per assigned user", n_orders),
    ratio("Night AOV (GMV)", "gmv"),
    ratio("Night margin per order, before store cost", "var_cm"),
    welch("Night margin per user, before store cost", per_user(night, "var_cm")),
    cuped("Day orders per user (CUPED)", per_user(post[~post.is_night]), u.pre_orders),
    cuped("All orders per user (CUPED)", per_user(post), u.pre_orders),
    cuped("Total margin per user, day+night, before store cost (CUPED)", per_user(post, "var_cm"), u.pre_cm),
]
# Holm correction across the outcome family
p = np.array([r["p_value"] for r in effects]); order = p.argsort(); running = 0
for rank, i in enumerate(order):
    running = max(running, min(1, (len(p) - rank) * p[i])); effects[i]["p_holm"] = running

# ---------- 3. novelty ----------
weeks = sorted(night.week_no.unique())
pw = night.groupby(["customer_id", "week_no"]).size().unstack(fill_value=0).reindex(u.index, fill_value=0)[weeks]
weekly = []
for w in weeks:
    r = welch(f"week {w}", pw[w].astype(float)); r["week"] = int(w - 8); weekly.append(r)
# trend test: each user's own slope of weekly night orders, compared between arms
k = np.arange(1, len(weeks) + 1) - (len(weeks) + 1) / 2
slope = pd.Series(pw.values @ k / (k ** 2).sum(), index=u.index)
novelty_slope = welch("Change in night orders per user per week", slope)
first, last = pw[weeks[:4]].sum(axis=1).astype(float), pw[weeks[4:]].sum(axis=1).astype(float)
halves = [welch("Weeks 1-4", first), welch("Weeks 5-8", last), welch("Weeks 5-8 minus 1-4", last - first)]

# ---------- 4. heterogeneity by city ----------
by_city = []
for c in sorted(u.city.unique()):
    m = u.city == c
    a, b = n_orders[m & (T == 0)], n_orders[m & (T == 1)]
    by_city.append(row(c, a.mean(), b.mean(), b.mean() - a.mean(), np.sqrt(a.var() / len(a) + b.var() / len(b))))
inter = smf.ols("y ~ C(city) * t", data=pd.DataFrame({"y": n_orders, "t": T, "city": u.city})).fit(cov_type="HC1")
city_interaction_p = float(inter.wald_test(
    ", ".join(f"{x} = 0" for x in inter.params.index if ":t" in x), scalar=True).pvalue)

# ---------- 5. do night users order more in the day? (observational) ----------
u["adopter"] = (n_orders > 0).astype(int)
day_post = per_user(post[~post.is_night]); day_pre = per_user(pre[pre.hr >= 4])
change = day_post - day_pre
a, b = change[u.adopter == 0], change[u.adopter == 1]
habit = {
    "naive_day_orders_adopters": day_post[u.adopter == 1].mean(), "naive_day_orders_non_adopters": day_post[u.adopter == 0].mean(),
    "pre_day_orders_adopters": day_pre[u.adopter == 1].mean(), "pre_day_orders_non_adopters": day_pre[u.adopter == 0].mean(),
    "did": row("Day orders: adopters minus non-adopters, change pre to post", a.mean(), b.mean(), b.mean() - a.mean(),
               np.sqrt(a.var() / len(a) + b.var() / len(b))),
}
# Randomised version: day-order effect of the waiver, and the most a night order could be adding (upper CI)
d = effects[5]; dn = effects[1]["diff"]
habit["experiment_day_orders_per_extra_night_order"] = {"estimate": d["diff"] / dn, "ci_low": d["ci_low"] / dn, "ci_high": d["ci_high"] / dn}

# robustness: regression-adjust for the small signup-tenure imbalance, pre-period behaviour and city
rob = smf.ols("y ~ t + pre + tenure + C(city)", data=pd.DataFrame(
    {"y": n_orders, "t": T, "pre": u.pre_orders, "tenure": u.tenure_days, "city": u.city})).fit(cov_type="HC1")
adjusted = {"diff": rob.params["t"], "ci_low": rob.conf_int().loc["t", 0], "ci_high": rob.conf_int().loc["t", 1], "p_value": rob.pvalues["t"]}
print("adjusted frequency effect", adjusted)

res = {"adjusted_frequency": adjusted, "balance": balance, "effects": effects, "weekly": weekly, "novelty_slope": novelty_slope, "halves": halves,
       "by_city": by_city, "city_interaction_p": city_interaction_p, "habit": habit}
pathlib.Path("reports/experiment.json").write_text(json.dumps(res, indent=1, default=float))
for k_ in ["balance", "effects", "weekly", "halves", "by_city"]:
    print("\n", k_, "\n", pd.DataFrame(res[k_]).to_string(index=False))
print(novelty_slope, city_interaction_p, habit, sep="\n")
