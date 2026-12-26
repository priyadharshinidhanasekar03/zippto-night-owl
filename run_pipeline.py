"""Clean the raw data, answer the 12 questions, write dashboard data. Usage: python run_pipeline.py"""
import json, re, pathlib, duckdb

ROOT = pathlib.Path(__file__).parent
import os; os.chdir(ROOT)
con = duckdb.connect()
con.execute((ROOT / "sql/01_clean.sql").read_text())

def blocks(path, pattern):
    parts = re.split(pattern, (ROOT / path).read_text(), flags=re.M)[1:]
    return {parts[i]: parts[i + 1].split("\n", 1)[1].strip() for i in range(0, len(parts), 2)}

answers = []
for q, sql in blocks("sql/02_questions.sql", r"^-- Q(\d+):").items():
    df = con.execute(sql).df()
    answers.append({"q": int(q), "result": df.to_dict("records"), "sql": sql})
    print(f"\nQ{q}\n{df.to_string(index=False)}")
(ROOT / "reports/answers.json").write_text(json.dumps(answers, indent=1, default=str))

for name, sql in blocks("sql/03_unit_economics.sql", r"^-- name: (\w+)").items():
    df = con.execute(sql).df()
    df.to_csv(ROOT / f"reports/{name}.csv", index=False)
    print(f"\n{name}\n{df.to_string(index=False)}")

print(con.execute("SELECT * FROM cleaning_log ORDER BY step").df().to_string(index=False))
con.execute("COPY cleaning_log TO 'reports/cleaning_log.csv' (HEADER)")
con.execute("COPY (SELECT * FROM orders_clean ORDER BY created_ist) TO 'app_data/orders.parquet' (FORMAT parquet, COMPRESSION zstd)")
con.execute("COPY experiment TO 'app_data/experiment.parquet' (FORMAT parquet)")
con.execute("COPY stores TO 'app_data/stores.parquet' (FORMAT parquet)")
