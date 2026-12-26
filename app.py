"""Zippto Night Owl dashboard. Run: streamlit run app.py"""
import json, os, pathlib, re, time
import duckdb, pandas as pd, plotly.express as px, requests, streamlit as st

ROOT = pathlib.Path(__file__).parent
st.set_page_config(page_title="Zippto Night Owl", page_icon="🌙", layout="wide")
BLUE, ORANGE = "#2a78d6", "#eb6834"
PERIOD_COLORS = {"Day": BLUE, "Night": ORANGE}

@st.cache_data
def load():
    o = pd.read_parquet(ROOT / "app_data/orders.parquet")
    o["period"] = o.is_night.map({True: "Night", False: "Day"})
    return o

@st.cache_data
def report(name):
    return json.loads((ROOT / f"reports/{name}.json").read_text())

orders = load()

# ---------- filters ----------
st.sidebar.header("Filters")
scope = st.sidebar.radio("Time window", ["Since night launch (28 Sep)", "All 16 weeks"])
base = orders[orders.since_launch] if scope.startswith("Since") else orders
cities = st.sidebar.multiselect("City", sorted(base.city.unique()), placeholder="All cities")
bands = st.sidebar.multiselect("Hour band", sorted(base.hour_band.unique()), placeholder="All hours")
weeks = st.sidebar.slider("Week of dataset", int(base.week_no.min()), int(base.week_no.max()),
                          (int(base.week_no.min()), int(base.week_no.max())), help="Night delivery launched in week 9")
groups = st.sidebar.multiselect("Experiment group", ["control", "free_delivery"], placeholder="Both groups")

f = base[base.week_no.between(*weeks)]
if cities: f = f[f.city.isin(cities)]
if bands: f = f[f.hour_band.isin(bands)]
if groups: f = f[f.experiment_group.isin(groups)]

st.title("🌙 Zippto Night Owl")
st.caption("Are late-night (00:00–04:00 IST) orders making or losing money? Cleaned, delivered orders only.")
if f.empty:
    st.warning("No orders match these filters."); st.stop()

def kpis(df):
    per_cust = df.groupby("customer_id").size()
    c = st.columns(6)
    c[0].metric("Orders", f"{len(df):,}")
    c[1].metric("GMV", f"₹{df.gmv.sum()/1e7:.2f} Cr")
    c[2].metric("AOV", f"₹{df.gmv.mean():,.0f}")
    c[3].metric("Margin / order", f"₹{df.cm.mean():,.2f}")
    c[4].metric("Repeat rate", f"{100*(per_cust >= 2).mean():.1f}%", help="Customers with 2+ orders within the current filter")
    c[5].metric("On-time", f"{100*df.on_time.mean():.1f}%", help="Against each order's own promise: 15 min at night, 10 min in the day")

def summarise(df, by):
    g = df.groupby(by, observed=True)
    return g.agg(orders=("order_id", "size"), gmv=("gmv", "sum"), aov=("gmv", "mean"), margin_per_order=("cm", "mean"),
                 total_margin=("cm", "sum"), on_time_pct=("on_time", "mean")).assign(on_time_pct=lambda x: 100 * x.on_time_pct).reset_index()

def chart(fig, key):
    fig.update_layout(margin=dict(l=8, r=8, t=48, b=8), legend_title_text="", height=340, bargap=0.25)
    st.plotly_chart(fig, key=key)

tab_over, tab_drill, tab_exp, tab_fc, tab_ask = st.tabs(["Overview", "Drill-down", "Experiment", "Night forecast", "Ask the data"])

with tab_over:
    kpis(f)
    if f.is_night.any() and (~f.is_night).any():
        t = summarise(f, "period").set_index("period")
        money = lambda v: f"{'−' if v < 0 else ''}₹{abs(v):.2f}"
        st.info(f"Night: **{money(t.margin_per_order['Night'])}** per order · Day: **{money(t.margin_per_order['Day'])}** per order")
    a, b = st.columns(2)
    with a:
        chart(px.bar(summarise(f, "hour_band"), x="hour_band", y="margin_per_order", title="Margin per order by hour band (₹)",
                     labels={"hour_band": "", "margin_per_order": "₹ per order"}, color_discrete_sequence=[BLUE]).update_xaxes(type="category", categoryorder="category ascending"), "hb")
    with b:
        chart(px.bar(summarise(f, ["city", "period"]), x="city", y="margin_per_order", color="period", barmode="group",
                     color_discrete_map=PERIOD_COLORS, title="Margin per order by city (₹)", labels={"city": "", "margin_per_order": "₹ per order"}), "city")
    w = summarise(f, ["week_no", "period"])
    a, b = st.columns(2)
    for col, metric, title in [(a, "orders", "Weekly orders"), (b, "margin_per_order", "Weekly margin per order (₹)"),
                               (a, "aov", "Weekly AOV (₹)"), (b, "on_time_pct", "Weekly on-time %")]:
        with col:
            chart(px.line(w, x="week_no", y=metric, color="period", markers=True, color_discrete_map=PERIOD_COLORS,
                          title=title, labels={"week_no": "Week", metric: ""}), metric)
    st.subheader("Margin build-up per order (₹)")
    cols = ["gmv", "discount", "net_revenue", "rider_cost", "packaging_cost", "night_store_cost", "cm"]
    st.dataframe(f.groupby("hour_band")[cols].mean().round(2))
    st.caption("Net revenue = 22% × (GMV − discount) + delivery fee. Night store cost = ₹2,300 per night-enabled store per night, spread over that store-night's orders.")

with tab_drill:
    st.markdown("**City → Store → Night/day → Orders**")
    st.dataframe(summarise(f, "city").round(2), hide_index=True)
    city = st.selectbox("1 · Pick a city", sorted(f.city.unique()))
    fc = f[f.city == city]
    stores = summarise(fc, ["store_id", "period"]).round(2)
    chart(px.bar(stores, x="store_id", y="margin_per_order", color="period", barmode="group", color_discrete_map=PERIOD_COLORS,
                 title=f"Margin per order by store, {city} (₹)", labels={"store_id": "", "margin_per_order": "₹ per order"}), "stores")
    store = st.selectbox("2 · Pick a store", sorted(fc.store_id.unique()))
    fs = fc[fc.store_id == store]
    kpis(fs)
    st.dataframe(summarise(fs, ["week_no", "period"]).round(2), hide_index=True)
    st.markdown("**3 · Orders** (latest 500)")
    st.dataframe(fs.sort_values("created_ist", ascending=False).head(500)[
        ["order_id", "created_ist", "period", "experiment_group", "gmv", "discount", "delivery_fee", "net_revenue", "rider_cost",
         "night_store_cost", "cm", "delivered_minutes", "promised_minutes", "refund_amt"]].round({c: 2 for c in ["gmv", "discount", "net_revenue", "night_store_cost", "cm", "refund_amt"]}), hide_index=True)

with tab_exp:
    ex, sc = report("experiment"), report("scenarios")
    st.error("Free delivery lifted night orders 14.9% on average, but the lift fell from 37% in week 1 to 0% in week 8, and each night order earned ₹25 less.")
    wk = pd.DataFrame(ex["weekly"])
    fig = px.line(wk, x="week", y="lift_pct", markers=True, title="Night-order lift from free delivery, by week since launch (%)",
                  labels={"lift_pct": "Lift %", "week": "Week since launch"}, color_discrete_sequence=[BLUE])
    fig.update_traces(error_y=dict(type="data", array=100 * (wk.ci_high - wk["diff"]) / wk.control))
    fig.add_hline(y=0, line_dash="dot")
    chart(fig, "lift")
    st.subheader("Effects (intention-to-treat, 95% CI)")
    st.dataframe(pd.DataFrame(ex["effects"])[["metric", "unit", "control", "free_delivery", "diff", "ci_low", "ci_high", "lift_pct", "p_value", "p_holm"]].round(4), hide_index=True)
    st.subheader("Randomisation checks")
    st.dataframe(pd.DataFrame(ex["balance"]).round(4), hide_index=True)
    st.subheader("Decision scenarios (30 nights, from weeks 13–16)")
    st.dataframe(pd.DataFrame(sc["policies"]).round(0), hide_index=True)
    st.caption("This tab uses the full experiment and is not affected by the sidebar filters. Scenarios assume an arm's behaviour holds when applied to everyone.")

with tab_fc:
    fut = pd.read_csv(ROOT / "reports/night_forecast_4w.csv", parse_dates=["date"])
    act = pd.read_csv(ROOT / "reports/night_daily_actuals.csv", parse_dates=["date"])
    city = st.selectbox("City", sorted(act.city.unique()), key="fc_city")
    a, p = act[act.city == city], fut[fut.city == city]
    d = pd.concat([a.assign(series="Actual").rename(columns={"orders": "value"}), p.assign(series="Forecast").rename(columns={"forecast": "value"})])
    fig = px.line(d, x="date", y="value", color="series", title=f"Night orders per night, {city}", labels={"value": "Orders", "date": ""},
                  color_discrete_map={"Actual": BLUE, "Forecast": ORANGE})
    fig.add_scatter(x=p.date, y=p.high, line=dict(width=0), showlegend=False, hoverinfo="skip")
    fig.add_scatter(x=p.date, y=p.low, line=dict(width=0), fill="tonexty", fillcolor="rgba(235,104,52,.18)", name="80% range")
    chart(fig, "fc")
    st.caption(f"Poisson regression (day of week + trend). Error on the last 14 nights held out: {p.backtest_wape_pct.iloc[0]:.1f}% WAPE. Assumes today's 50/50 fee policy.")

# ---------- ask the data ----------
SCHEMA = """Table orders (one row per cleaned, delivered order):
order_id, customer_id, store_id, rider_id, city ('Bengaluru','Mumbai','Gurugram','Hyderabad'), created_ist TIMESTAMP (IST),
week_no (1-16; night launch in week 9), hr (0-23), hour_band, is_night BOOLEAN (00:00-04:00 IST), since_launch BOOLEAN,
experiment_group ('control','free_delivery'), gmv, discount, delivery_fee, promo_code, promised_minutes, delivered_minutes,
on_time BOOLEAN, refund_amt, net_revenue, rider_cost, packaging_cost, night_store_cost, cm (contribution margin, INR).
Table experiment(customer_id, experiment_group) lists every assigned user, including those with no orders.
Night delivery only exists since launch, so compare night and day with WHERE since_launch.
Net GMV = sum(gmv - refund_amt). Refund rate = sum(refund_amt)/sum(gmv). Per-user experiment metrics must LEFT JOIN from experiment."""

@st.cache_resource
def database():
    con = duckdb.connect()
    for name in ["orders", "experiment"]:
        con.execute(f"CREATE TABLE {name} AS SELECT * FROM read_parquet('{(ROOT / f'app_data/{name}.parquet').as_posix()}')")
    con.execute("SET enable_external_access=false"); con.execute("SET lock_configuration=true")   # no file/network access from SQL
    return con

def run_sql(sql):
    stmts = duckdb.extract_statements(sql)
    if len(stmts) != 1 or stmts[0].type != duckdb.StatementType.SELECT:
        raise ValueError("Only a single SELECT query is allowed.")
    return database().cursor().execute(sql).fetchdf().head(1000)

def secret(name, default=None):
    try: return st.secrets[name]
    except Exception: return os.environ.get(name, default)

def to_sql(question, key):
    """Ask Gemini for SQL. If a model is busy or unavailable, retry and then try a backup model."""
    models = [secret("GEMINI_MODEL", "gemini-3.8-flash"), "gemini-3.6-flash", "gemini-3.5-flash-lite"]
    prompt = f"Write one DuckDB SELECT query answering the question. Return only SQL.\n{SCHEMA}\nQuestion: {question}"
    error = None
    for model in dict.fromkeys(models):
        for attempt in range(2):
            try:
                r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                                  headers={"x-goog-api-key": key}, json={"contents": [{"parts": [{"text": prompt}]}]}, timeout=45)
                r.raise_for_status()
                text = "".join(p.get("text", "") for p in r.json()["candidates"][0]["content"]["parts"])
                return re.sub(r"^```(?:sql)?|```$", "", text.strip(), flags=re.M).strip()
            except requests.Timeout as err:
                error = err; break
            except requests.HTTPError as err:
                error, status = err, err.response.status_code
                if status in (400, 401, 403): raise   # bad key or request: another model will not help
                if status in (404, 429): break
                time.sleep(2)
    raise error

EXAMPLES = {
    "Night vs day margin per order since launch": "SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS period, round(avg(cm),2) AS cm_per_order FROM orders WHERE since_launch GROUP BY 1",
    "Which city loses most per night order?": "SELECT city, round(avg(cm),2) AS cm_per_night_order FROM orders WHERE since_launch AND is_night GROUP BY 1 ORDER BY 2",
    "Net GMV by city since launch": "SELECT city, round(sum(gmv-refund_amt),0) AS net_gmv FROM orders WHERE since_launch GROUP BY 1 ORDER BY 2 DESC",
    "Night orders per assigned user by group": "SELECT experiment_group, round(count(order_id)/count(DISTINCT e.customer_id),4) AS per_user FROM experiment e LEFT JOIN (SELECT order_id, customer_id FROM orders WHERE is_night AND since_launch) o USING (customer_id) GROUP BY experiment_group",
}

with tab_ask:
    key = secret("GEMINI_API_KEY")
    example = st.selectbox("Example questions (work without an API key)", ["—"] + list(EXAMPLES))
    question = st.text_input("Or ask your own", placeholder="e.g. Which store has the worst night on-time rate?", disabled=not key)
    if not key:
        st.caption("Free-text questions need GEMINI_API_KEY in the app secrets.")
    try:
        sql = None
        if key and question:
            if st.session_state.get("q") != question:
                new_sql = to_sql(question, key)   # store only after success, so a failed call can be retried
                st.session_state.q, st.session_state.sql = question, new_sql
            sql = st.session_state.sql
        elif example != "—":
            sql = EXAMPLES[example]
        if sql:
            st.code(sql, language="sql")
            st.dataframe(run_sql(sql), hide_index=True)
            st.caption("AI-written SQL can be wrong: read the query before trusting the number.")
    except requests.HTTPError as err:
        code = err.response.status_code
        if code in (429, 500, 503):
            st.warning(f"The AI service is busy (HTTP {code}). Wait a minute and press Enter again, or pick an example question.")
        else:
            st.error(f"The AI service returned HTTP {code}. Check the API key and model name.")
    except requests.RequestException:
        st.warning("Could not reach the AI service. Try again, or pick an example question.")
    except Exception as err:
        st.error(f"Could not run that: {err}")
