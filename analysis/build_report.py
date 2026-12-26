"""Builds reports/Zippto_Night_Owl_Report.pdf, reports/CFO_Memo.pdf and ANSWERS.md from the pipeline outputs."""
import json, os, pathlib
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt, pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph, Preformatted, SimpleDocTemplate, Spacer, Table, TableStyle)
os.chdir(pathlib.Path(__file__).resolve().parents[1])
fd = pathlib.Path(matplotlib.get_data_path()) / "fonts/ttf"
for n, f in [("DV", "DejaVuSans.ttf"), ("DVB", "DejaVuSans-Bold.ttf"), ("DVM", "DejaVuSansMono.ttf")]:
    pdfmetrics.registerFont(TTFont(n, str(fd / f)))
pdfmetrics.registerFontFamily("DV", normal="DV", bold="DVB", italic="DV", boldItalic="DVB")
BODY = ParagraphStyle("b", fontName="DV", fontSize=9.5, leading=13.5, spaceAfter=5)
H1 = ParagraphStyle("h1", parent=BODY, fontName="DVB", fontSize=17, leading=21, spaceAfter=6)
H2 = ParagraphStyle("h2", parent=BODY, fontName="DVB", fontSize=12, leading=16, spaceBefore=8, spaceAfter=4, textColor=colors.HexColor("#1c4f8c"))
SMALL = ParagraphStyle("s", parent=BODY, fontSize=8, leading=10.5, spaceAfter=0)
CODE = ParagraphStyle("c", fontName="DVM", fontSize=6.6, leading=8.2, backColor=colors.HexColor("#f4f4f4"), borderPadding=3, spaceAfter=7, leftIndent=3)
P = lambda t, s=BODY: Paragraph(t, s)
B = lambda items, s=BODY: [Paragraph(t, s, bulletText="•") for t in items]

def table(rows, widths, size=SMALL):
    head = ParagraphStyle("th", parent=size, fontName="DVB")
    t = Table([[Paragraph(str(c), head if i == 0 else size) for c in r] for i, r in enumerate(rows)],
              colWidths=[w * mm for w in widths], repeatRows=1)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8eef7")), ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#c9c9c9")),
                           ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
    return t

def money(v, d=2): return f"{'−' if v < 0 else ''}₹{abs(v):,.{d}f}"
def lakh(v): return f"{'−' if v < 0 else '+'}₹{abs(v)/1e5:.2f} L"
def pv(p): return "<0.001" if p < 0.001 else f"{p:.3f}"
def img(path, w):
    from PIL import Image as I
    a, b = I.open(path).size
    return Image(path, width=w * mm, height=w * mm * b / a)

ex = json.load(open("reports/experiment.json")); sc = json.load(open("reports/scenarios.json")); ans = json.load(open("reports/answers.json"))
R = {a["q"]: a["result"] for a in ans}
hb = pd.read_csv("reports/by_hour_band.csv"); city = pd.read_csv("reports/by_city_period.csv"); ref = pd.read_csv("reports/refund_sensitivity.csv")
log = pd.read_csv("reports/cleaning_log.csv"); fc = pd.read_csv("reports/night_forecast_4w.csv", parse_dates=["date"])
pol = {p["policy"]: p["monthly_cm"] for p in sc["policies"]}; E = {e["metric"]: e for e in ex["effects"]}
csc = pd.DataFrame(sc["city_scenarios"]); fee = csc[csc.policy == "Everyone pays the fee"].set_index("city")

HC = pd.read_parquet("app_data/orders.parquet").query("since_launch").pivot_table(index="hour_band", columns="city", values="cm", aggfunc="mean")
# ---------- figures ----------
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8, "axes.spines.top": False, "axes.spines.right": False})
BLUE, ORANGE = "#2a78d6", "#eb6834"
def save(name): plt.tight_layout(); plt.savefig(f"reports/figs/{name}.png", dpi=220); plt.close()
fig, ax = plt.subplots(figsize=(6.6, 2.4))
ax.bar(hb.hour_band.str.replace(" Night", "\nNight"), hb.cm_per_order, color=[ORANGE if "Night" in h else BLUE for h in hb.hour_band])
for i, v in enumerate(hb.cm_per_order): ax.text(i, v + (3 if v > 0 else -10), money(v, 0), ha="center")
ax.axhline(0, color="#555", lw=.8); ax.set_ylim(-35, 115); ax.set_title("Contribution margin per order by hour band, since launch (₹)"); save("margin_hour")
wk = pd.DataFrame(ex["weekly"])
fig, ax = plt.subplots(figsize=(6.6, 2.4))
ax.errorbar(wk.week, wk.lift_pct, yerr=100 * (wk.ci_high - wk["diff"]) / wk.control, color=BLUE, marker="o", capsize=3)
ax.axhline(0, color="#555", lw=.8, ls=":"); ax.set_title("Night-order lift from free delivery (%, 95% CI)"); ax.set_xlabel("Week since launch"); save("novelty")

# ---------- CFO memo (one page) ----------
status, gate = pol["Status quo: half free, 4 cities"], pol["End waiver, Bengaluru + Mumbai only"]
tot_night = city[city.period == "night"].total_cm.sum()
memo = [
    P("To: CFO, Zippto &nbsp;&nbsp;|&nbsp;&nbsp; Re: Night delivery (00:00–04:00), first 8 weeks", SMALL), Spacer(1, 4),
    P("Night loses money today. Fix it, do not expand it.", H1),
    P("<b>Decision.</b> (1) End free night delivery now. (2) Pause night delivery in Gurugram and Hyderabad. (3) Keep Bengaluru and Mumbai, "
      "with the ₹25 fee, on a 4-week test: each store must average at least 40 orders a night with margin at or above zero, or it closes."),
    P("Three pieces of evidence", H2),
    *B([f"<b>Each night order loses {money(-R[6][0]['cm_per_order'])}</b> (a day order earns {money(R[6][1]['cm_per_order'])}); {money(-tot_night/1e5)} lakh lost in 8 weeks. "
        f"Orders are smaller ({money(R[4][0]['aov'],0)} vs {money(R[4][1]['aov'],0)}), riders cost ₹58 vs about ₹35, and the night store adds ₹70 per order.",
        f"<b>The free-delivery offer does not build a habit.</b> Its lift in night orders was {wk.lift_pct.iloc[0]:.0f}% in week 1 and {abs(wk.lift_pct.iloc[-1]):.0f}% in week 8. "
        f"It did not bring more users into night ordering, it cut margin per night order by ₹25, and night users order no more in the day than others "
        f"({ex['habit']['naive_day_orders_adopters']:.2f} vs {ex['habit']['naive_day_orders_non_adopters']:.2f} day orders each).",
        f"<b>Order density decides it.</b> With the fee, a store needs about 36–38 orders a night to break even. Bengaluru averages {fee.orders_per_store_night['Bengaluru']:.0f}, "
        f"Mumbai {fee.orders_per_store_night['Mumbai']:.0f}, Gurugram {fee.orders_per_store_night['Gurugram']:.0f}, Hyderabad {fee.orders_per_store_night['Hyderabad']:.0f}."]),
    P("What each choice is worth (30 nights, at weeks 13–16 behaviour)", H2),
    table([["Choice", "Night contribution / month", "Versus today"]] + [[p["policy"], lakh(p["monthly_cm"]), lakh(p["vs_status_quo"])] for p in sc["policies"]], [92, 45, 35]),
    Spacer(1, 4),
    P(f"The recommended plan is worth about {money((gate-status)/1e5)} lakh a month against today. Shutting night delivery fully captures "
      f"{money(-status/1e5)} lakh of that; the two good cities add only {money(gate/1e5)} lakh, so keeping them is a bet on growth, not a profit engine."),
    P("Risks and what I would watch", H2),
    *B([f"<b>Thin cushion.</b> Mumbai is only just above break-even ({fee.orders_per_store_night['Mumbai']:.1f} vs {fee.breakeven_orders_per_store_night['Mumbai']:.1f}). Refunds are excluded from the margin above; "
        f"charging them in full moves night from {money(ref.cm_per_order[ref.period=='night'].iloc[0])} to {money(ref.cm_if_full_refund_cost[ref.period=='night'].iloc[0])}.",
        "<b>Pausing two cities</b> may upset customers. The data shows no extra day buying by night users, but closure itself was never tested. "
        "An alternative worth one city's trial: 2 night stores instead of 4, which breaks even only if most demand and delivery times survive the longer distance.",
        "<b>The experiment is 8 weeks</b>, one season, and both groups shared stores and riders. A rollout can behave differently from a 50/50 split.",
        "<b>Service is weaker than it looks.</b> Night is 80% on time against a 15-minute promise; only 28% arrive within 10 minutes (day: 67%)."]),
]
SimpleDocTemplate("reports/CFO_Memo.pdf", pagesize=A4, leftMargin=18*mm, rightMargin=18*mm, topMargin=13*mm, bottomMargin=12*mm, title="Zippto Night Owl: CFO memo").build(memo)

# ---------- report ----------
def show(res):
    return "; ".join(", ".join(f"{k}={v}" for k, v in r.items()) for r in res)
short = {
 1: f"{R[1][0]['delivered_orders']:,}", 2: "<br/>".join(f"{r['rank']}. {r['city']} {money(r['net_gmv'])}" for r in R[2]),
 3: f"{R[3][0]['night_share_pct']}%", 4: f"Night {money(R[4][0]['aov'])}, day {money(R[4][1]['aov'])}",
 5: f"Night {R[5][0]['on_time_pct']}%, day {R[5][1]['on_time_pct']}%", 6: f"Night {money(R[6][0]['cm_per_order'])}, day {money(R[6][1]['cm_per_order'])}",
 7: f"{R[7][0]['city']} ({money(R[7][0]['cm_per_night_order'])})", 8: f"{R[8][0]['night_repeat_pct']}%",
 9: f"Night {R[9][0]['refund_rate_pct']}%, day {R[9][1]['refund_rate_pct']}%", 10: f"{R[10][0]['duplicate_rows_removed']:,}", 11: f"{R[11][0]['utc_rows']:,}",
 12: f"Control {R[12][0]['night_orders_per_user']}, free {R[12][1]['night_orders_per_user']}; lift +{R[12][1]['lift_vs_control_pct']}%"}
names = {1: "Delivered orders, 16 weeks", 2: "Net GMV by city since launch", 3: "Night share of orders", 4: "AOV night / day", 5: "On-time % night / day",
         6: "Contribution margin per order", 7: "Worst city per night order", 8: "Night repeat rate", 9: "Refund rate night / day",
         10: "Duplicate rows removed", 11: "Raw rows in UTC", 12: "Night orders per assigned user"}

story = [P("Zippto Night Owl: are late-night orders making or losing money?", H1),
  P(f"<b>Losing.</b> A night order loses {money(-R[6][0]['cm_per_order'])}; a day order earns {money(R[6][1]['cm_per_order'])}. All four cities are negative at night. "
    "The free-delivery offer raised night orders at first, faded to nothing by week 8 and reduced margin. End the offer, pause Gurugram and Hyderabad, and hold Bengaluru and Mumbai to an order-density test."),
  P("Night = 00:00–04:00 IST. Since launch = on or after 28 Sep 2026 00:00 IST. All figures use cleaned, delivered orders.", SMALL),
  P("M1 · Data quality", H2),
  table([["Issue", "Rows affected", "Fix and why it matters"],
    ["Same order loaded more than once", "3,702 extra rows (3,579 order rows, 123 refund rows). 1,133 are exact copies; 2,569 differ in city spelling and/or app vs legacy_pos timestamp", "Fix time and city first, then keep one row per order_id. A plain exact-match de-dup would miss 2,569."],
    ["UTC and IST mixed", "102,224 raw rows (every legacy_pos row, marked 'Z')", "Add 5h30m. Check: converted legacy_pos hourly shape matches app rows. Left as is, night orders land in the wrong window."],
    ["City spellings", "13 variants for 4 cities (case, trailing space, Bombay, BLR, Gurgaon, Hyd)", "Explicit mapping; checked against each order's store city with zero mismatches."],
    ["Test orders", "917 rows (is_test, ₹1, customer C_TEST_QA)", "Removed."],
    ["Refunds as negative rows", "10,005 unique refunds (10,128 rows before de-dup)", "Id is order_id plus '-R', stamped 6h after the order. Linked to the parent, so night/day follows the order, not the refund time."],
    ["Cancelled orders", f"{log.row_count[3]-log.row_count[4]:,} orders", "Excluded from delivered-order metrics."],
    ["Looks odd, is not an error", "Night promise is 15 min, day is 10", "Kept as defined, but on-time % is not like for like (see M2)."]], [38, 52, 84]),
  Spacer(1, 6), table([["Stage", "Rows"]] + [[r.stage, f"{r.row_count:,}"] for r in log.itertuples()], [120, 54]),
  P("M2 · Unit economics", H2),
  P("Net revenue = 22% × (GMV − discount) + delivery fee. Margin = net revenue − rider cost by hour − ₹7 packaging − night store cost. "
    "Store cost = ₹2,300 × 16 night stores × 56 nights = ₹20.6 lakh, spread over each store-night's orders (all 896 store-nights had orders)."),
  table([["Hour band", "Orders", "GMV", "Discount", "Net rev.", "Rider", "Pack", "Store", "Margin"]] +
        [[r.hour_band, f"{r.orders:,}"] + [f"{x:,.2f}" for x in (r.gmv, r.discount, r.net_revenue, r.rider, r.packaging, r.night_store, r.cm_per_order)] for r in hb.itertuples()],
        [27, 19, 19, 19, 19, 17, 15, 17, 20]),
  Spacer(1, 6), img("reports/figs/margin_hour.png", 170),
  table([["City", "Period", "Orders", "Net rev.", "Rider", "Store", "Margin / order", "Total margin"]] +
        [[r.city, r.period, f"{r.orders:,}", money(r.net_revenue), money(r.rider), money(r.night_store), money(r.cm_per_order), money(r.total_cm, 0)] for r in city.itertuples()],
        [27, 15, 19, 22, 19, 20, 24, 28]),
  Spacer(1, 6), P("<b>Margin per order by hour band and city (₹)</b>", BODY),
  table([["Hour band"] + list(HC.columns)] + [[h] + [f"{v:,.2f}" for v in row] for h, row in HC.iterrows()], [42, 33, 33, 33, 33]),
  Spacer(1, 4),
  P(f"<b>Are night orders margin-positive? No.</b> Before store cost a night order makes ₹48.71, so a store needs about 47 orders a night at today's mix to cover ₹2,300 (about 37 if everyone paid the fee). "
    f"Night on-time of {R[5][0]['on_time_pct']}% beats day only because the promise is looser: within 10 minutes it is 28% at night against 67% in the day."),
  P("M3 · Answer table", H2),
  table([["#", "Question", "Answer"]] + [[q, names[q], short[q]] for q in range(1, 13)], [8, 62, 104]),
  Spacer(1, 4), P("All 12 were re-computed by a separate pandas implementation (analysis/verify.py); all match. Judgment calls: Q2 and Q9 attribute a refund to its parent order; "
    "Q6 and Q7 follow the cost sheet and do not deduct refunds; Q7 charges each city its own stores; Q10 includes duplicated refund rows; Q11 counts raw rows, duplicates included.", SMALL),
  P("M4 · Experiment readout: free delivery vs control", H2),
  P("Unit of analysis is the assigned user (intention-to-treat), including users who never ordered. 95% intervals; Holm-adjusted p-values across eight outcomes. CUPED uses 8 pre-launch weeks to cut noise."),
  P("<b>Randomisation</b>", BODY),
  table([["Check", "Control", "Free", "p"]] + [[b["check"], "–" if b["control"] is None else f"{b['control']:,.2f}", "–" if b["free_delivery"] is None else f"{b['free_delivery']:,.2f}", pv(b["p_value"])] for b in ex["balance"]], [80, 35, 35, 24]),
  P(f"The split and pre-launch behaviour are balanced. Signup age differs by 3 days (p = 0.009, standardised difference 0.03, negligible). Adjusting for it, pre-launch orders and city gives a frequency effect of "
    f"+{ex['adjusted_frequency']['diff']:.3f} night orders per user (95% CI {ex['adjusted_frequency']['ci_low']:.3f} to {ex['adjusted_frequency']['ci_high']:.3f}), essentially unchanged."),
  P("<b>Effects</b>", BODY),
  table([["Outcome", "Control", "Free", "Difference (95% CI)", "p", "Holm p"]] +
        [[e["metric"], f"{e['control']:,.3f}", f"{e['free_delivery']:,.3f}", f"{e['diff']:+.3f}<br/>({e['ci_low']:+.3f}, {e['ci_high']:+.3f})", pv(e["p_value"]), pv(e["p_holm"])] for e in ex["effects"]],
        [62, 22, 22, 38, 15, 15]),
  Spacer(1, 4),
  P("Conversion and AOV did not move. Existing night users ordered more often, at ₹25 less net revenue each. Margin per user across day and night fell ₹6.26; the raw p is 0.02 but it is 0.085 after correction, so treat its size as uncertain. The fall in night margin per user is unambiguous."),
  img("reports/figs/novelty.png", 170),
  P(f"<b>Novelty: yes, strongly.</b> The lift was {ex['halves'][0]['lift_pct']:.0f}% in weeks 1–4 and {ex['halves'][1]['lift_pct']:.0f}% in weeks 5–8 (drop p &lt; 0.001). "
    f"The 14.9% average overstates what would last. By city, lift ranges from {min(c['lift_pct'] for c in ex['by_city']):.0f}% to {max(c['lift_pct'] for c in ex['by_city']):.0f}%; the differences are not significant (p = {ex['city_interaction_p']:.2f})."),
  P("<b>Could the result be wrong?</b> Arms share riders and stores, so one arm's demand can affect the other's service. Users may notice each other's fee. Eight weeks cannot show whether the lift stays at zero. The effect is for this fee (₹25) and season only.", BODY),
  P("M5 · Dashboard", H2), P("Streamlit app (app.py): filters for city, hour band, week and experiment group; drill-down City → Store → Orders. The live link is in the repository README."),
  img("reports/figs/dashboard_overview.png", 150),
  P("Bonus", H2),
  P(f"<b>Do night users order more in the day? No.</b> Since launch, night users placed {ex['habit']['naive_day_orders_adopters']:.2f} day orders against {ex['habit']['naive_day_orders_non_adopters']:.2f} for others. "
    f"Comparing each group's change from before launch gives {ex['habit']['did']['diff']:+.3f} (95% CI {ex['habit']['did']['ci_low']:+.3f} to {ex['habit']['did']['ci_high']:+.3f}). This is observational: users chose to order at night. "
    f"Night repeat of {sc['night_repeat']:.0f}% sounds like a habit, but day repeat is {sc['day_repeat']:.0f}% and only 31–34% of a week's night customers return the next week."),
  P("<b>4-week night demand forecast</b> (orders per week)", BODY)]
fc["week"] = (fc.date - fc.date.min()).dt.days // 7 + 1
piv = fc.pivot_table(index="city", columns="week", values="forecast", aggfunc="sum")
story += [table([["City", "Week 1", "Week 2", "Week 3", "Week 4", "Backtest error"]] +
                [[c] + [f"{v:,.0f}" for v in row] + [f"{fc[fc.city==c].backtest_wape_pct.iloc[0]:.1f}%"] for c, row in piv.iterrows()], [35, 25, 25, 25, 25, 39]),
  Spacer(1, 4), P("Poisson model with day of week and trend; error is WAPE on the last 14 nights held out. It barely beats a flat average (8.0% vs 8.1%), so do not read the slight decline as established. It assumes the current 50/50 fee policy.", SMALL),
  Spacer(1, 4), P("<b>Ask the data:</b> a dashboard tab turns a plain-English question into SQL, shows the query, and runs it read-only."),
  P("M7 · AI judgment", H2),
  P("<b>Where AI helped:</b> Claude (Anthropic) profiled the raw files, wrote the cleaning SQL, analysis code, dashboard and first drafts of this report and memo."),
  P("<b>How it was checked:</b> the 12 answers were re-derived in independent pandas code; UTC conversion was confirmed by matching hourly patterns; city mapping was checked against store city; the dashboard was run with filters and compared with the SQL results. Both implementations were written by AI, so shared assumptions can survive this check."),
  P("<b>Where it was wrong:</b> the first version spread night store cost evenly over every night order. The total was right, but filtering to Hyderabad then showed about −₹22 per night order when its own stores make it −₹52. "
    "It was caught when comparing the dashboard design with the city answer and fixed to the cost sheet's rule: per store-night. A second slip: the hour-band chart read labels such as '04-08' as dates and hid the night bar; a screenshot review caught it."),
  P("Appendix · Queries", H2)]
for a in ans:
    story.append(KeepTogether([P(f"<b>Q{a['q']}. {names[a['q']]}</b>", SMALL), Spacer(1, 3), Preformatted(a["sql"], CODE, maxLineLength=118, newLineChars="")]))
SimpleDocTemplate("reports/Zippto_Night_Owl_Report.pdf", pagesize=A4, leftMargin=18*mm, rightMargin=18*mm, topMargin=15*mm, bottomMargin=15*mm, title="Zippto Night Owl report").build(story)

md = ["# Answer table", "", "Queries run on `orders_clean`, built by [`sql/01_clean.sql`](sql/01_clean.sql).", "", "| # | Question | Answer |", "|---|---|---|"]
md += [f"| {q} | {names[q]} | {short[q]} |" for q in range(1, 13)]
for a in ans: md += ["", f"## Q{a['q']}. {names[a['q']]}", "", "```sql", a["sql"], "```"]
pathlib.Path("ANSWERS.md").write_text("\n".join(md) + "\n")
