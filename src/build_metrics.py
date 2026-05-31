"""Load synthetic signals into sqlite, run the SQL metric layer, export KPI CSVs.

Pipeline:
  1. Read outputs/signals.csv into a sqlite table `signals`.
  2. Execute sql/metrics.sql to build kpi_daily, kpi_weekly, kpi_daily_market.
  3. Export outputs/kpi_daily.csv and outputs/kpi_weekly.csv.

The sqlite DB (data/fraud_metrics.db) is rebuilt each run and is gitignored;
the CSV rollups are the committed deliverables.
"""
from __future__ import annotations

import os
import sqlite3

import pandas as pd

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(REPO_ROOT, "outputs")
DATA_DIR = os.path.join(REPO_ROOT, "data")
SQL_PATH = os.path.join(REPO_ROOT, "sql", "metrics.sql")
DB_PATH = os.path.join(DATA_DIR, "fraud_metrics.db")
SIGNALS_CSV = os.path.join(OUT_DIR, "signals.csv")


def build() -> None:
    os.makedirs(OUT_DIR, exist_ok=True)
    os.makedirs(DATA_DIR, exist_ok=True)

    if not os.path.exists(SIGNALS_CSV):
        raise SystemExit(f"missing {SIGNALS_CSV}; run src/generate_data.py first")

    signals = pd.read_csv(SIGNALS_CSV)

    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)

    conn = sqlite3.connect(DB_PATH)
    try:
        signals.to_sql("signals", conn, index=False, if_exists="replace")
        with open(SQL_PATH) as f:
            conn.executescript(f.read())
        conn.commit()

        kpi_daily = pd.read_sql_query("SELECT * FROM kpi_daily ORDER BY date", conn)
        kpi_weekly = pd.read_sql_query("SELECT * FROM kpi_weekly ORDER BY week_start", conn)
    finally:
        conn.close()

    daily_path = os.path.join(OUT_DIR, "kpi_daily.csv")
    weekly_path = os.path.join(OUT_DIR, "kpi_weekly.csv")
    kpi_daily.to_csv(daily_path, index=False)
    kpi_weekly.to_csv(weekly_path, index=False)

    n_anom = int(
        kpi_daily[["loss_anomaly", "cases_anomaly", "rate_anomaly"]].max(axis=1).sum()
    )
    print(f"Built sqlite metric layer at {DB_PATH}")
    print(f"Wrote {len(kpi_daily)} daily rows -> {daily_path}")
    print(f"Wrote {len(kpi_weekly)} weekly rows -> {weekly_path}")
    print(f"Days with at least one 3-sigma anomaly flag: {n_anom}")


if __name__ == "__main__":
    build()
