"""4-week night demand forecast per city: Poisson regression on day-of-week + trend, backtested on the last 14 nights."""
import os, pathlib
import numpy as np, pandas as pd, statsmodels.formula.api as smf, statsmodels.api as sm
os.chdir(pathlib.Path(__file__).resolve().parents[1])
o = pd.read_parquet("app_data/orders.parquet")
n = o[o.since_launch & o.is_night].copy(); n["date"] = n.created_ist.dt.normalize()
d = n.groupby(["city", "date"]).size().rename("orders").reset_index()
d["t"] = (d.date - d.date.min()).dt.days; d["dow"] = d.date.dt.dayofweek
MODELS = {"dow": "orders ~ C(dow)", "dow_trend": "orders ~ C(dow) + t", "flat": "orders ~ 1"}
def fit(f, x): return smf.glm(f, data=x, family=sm.families.Poisson()).fit(scale="X2")
bt = []
for city, g in d.groupby("city"):
    train, test = g[g.t < 42], g[g.t >= 42]
    for name, f in MODELS.items():
        p = fit(f, train).predict(test)
        bt.append({"city": city, "model": name, "wape_pct": 100 * np.abs(test.orders - p).sum() / test.orders.sum()})
bt = pd.DataFrame(bt); score = bt.groupby("model").wape_pct.mean(); best = score.idxmin()
print(score.round(2)); print("best:", best)
out = []
for city, g in d.groupby("city"):
    m = fit(MODELS[best], g)
    fut = pd.DataFrame({"date": pd.date_range(g.date.max() + pd.Timedelta(days=1), periods=28)})
    fut["t"] = (fut.date - d.date.min()).dt.days; fut["dow"] = fut.date.dt.dayofweek
    mu = m.predict(fut); sd = np.sqrt(m.scale * mu)
    out.append(fut.assign(city=city, forecast=mu, low=(mu - 1.28 * sd).clip(0), high=mu + 1.28 * sd, model=best, backtest_wape_pct=bt[(bt.city == city) & (bt.model == best)].wape_pct.iloc[0]))
pd.concat(out).drop(columns=["t", "dow"]).to_csv("reports/night_forecast_4w.csv", index=False)
d[["city", "date", "orders"]].to_csv("reports/night_daily_actuals.csv", index=False)
f = pd.concat(out); f["week"] = (f.t - f.t.min()) // 7 + 1
print(f.groupby(["city", "week"]).forecast.sum().unstack().round(0))
