# 🌙 Zippto Night Owl: are late-night orders making or losing money?

**Losing: −₹21.52 per night order vs +₹97.17 per day order.** The free-delivery offer's lift faded from 37% to 0% in 8 weeks.

- **Live dashboard:** https://zippto-night-owl-dharshu.streamlit.app/
- **Report:** [reports/Zippto_Night_Owl_Report.pdf](reports/Zippto_Night_Owl_Report.pdf)
- **CFO memo (1 page):** [reports/CFO_Memo.pdf](reports/CFO_Memo.pdf)
- **12 answers with queries:** [ANSWERS.md](ANSWERS.md)

## Layout
| Path | What it is |
|---|---|
| `sql/01_clean.sql` | Cleaning pipeline and cost model (DuckDB) |
| `sql/02_questions.sql` | The 12 business questions |
| `sql/03_unit_economics.sql` | Margin by hour band, city, store, group, week |
| `analysis/experiment.py` | Randomisation, effects with CIs, CUPED, novelty, habit |
| `analysis/scenarios.py` | Break-even and decision scenarios |
| `analysis/forecast.py` | 4-week night demand forecast with backtest |
| `analysis/verify.py` | Independent pandas re-computation of the 12 answers |
| `app.py` | Streamlit dashboard with drill-down and "ask the data" |

## Run
```bash
pip install -r requirements-analysis.txt
streamlit run app.py                 # uses the committed app_data/
```
To rebuild from raw data, download the
[dataset](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797833337810-zippto_night_owl_v1.1.zip),
unzip its files into `data/raw/`, then:
```bash
python run_pipeline.py
python analysis/experiment.py && python analysis/scenarios.py && python analysis/forecast.py
python analysis/verify.py && python analysis/build_report.py
```

## Ask the data (optional)
Set `GEMINI_API_KEY` in Streamlit secrets (and `GEMINI_MODEL` to change the model). Queries are read-only.
