"""Monitoring and alerting simulation over the per-market KPI layer.

Runs threshold-based alert rules against per-market daily KPIs and writes an
alert log. Because the injected incident is concentrated in one market, alerts
are evaluated per market (an all-market view dilutes a single-market spike).

Alert rules (per market, per day):
  LOSS_SPIKE     : gross_loss_usd    > trailing(28d) mean + 3 sigma
  CASE_SPIKE     : fraud_cases       > trailing(28d) mean + 3 sigma
  RATE_SPIKE     : fraud_rate_per_1k > trailing(28d) mean + 3 sigma
  DETECTION_DROP : detection_rate    < trailing(28d) mean - 3 sigma
  FRAUD_RATE_ABS : fraud_rate_per_1k > absolute SLA ceiling

Each fired alert is logged with severity. Detection latency is reported as the
number of days between the injected incident start and the first alert that
fires in the affected market.
"""
from __future__ import annotations

import json
import os
import sqlite3

import pandas as pd

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(REPO_ROOT, "outputs")
DATA_DIR = os.path.join(REPO_ROOT, "data")
DB_PATH = os.path.join(DATA_DIR, "fraud_metrics.db")
EVENTS_PATH = os.path.join(DATA_DIR, "events.json")

ROLL_WINDOW = 28        # trailing days for the alert baseline
SIGMA = 3.0
RATE_ABS_CEILING = 2.5  # absolute fraud-rate-per-1k SLA ceiling

SEVERITY = {
    "LOSS_SPIKE": "high",
    "CASE_SPIKE": "high",
    "RATE_SPIKE": "high",
    "DETECTION_DROP": "medium",
    "FRAUD_RATE_ABS": "critical",
}
RULE_METRIC = {
    "LOSS_SPIKE": "gross_loss_usd",
    "CASE_SPIKE": "fraud_cases",
    "RATE_SPIKE": "fraud_rate_per_1k",
    "DETECTION_DROP": "detection_rate",
    "FRAUD_RATE_ABS": "fraud_rate_per_1k",
}


def _trailing_stats(series: pd.Series, window: int):
    """Trailing rolling mean/std excluding the current day."""
    shifted = series.shift(1)
    mean = shifted.rolling(window, min_periods=7).mean()
    std = shifted.rolling(window, min_periods=7).std(ddof=1)
    return mean, std


def evaluate() -> pd.DataFrame:
    conn = sqlite3.connect(DB_PATH)
    try:
        dfm = pd.read_sql_query(
            "SELECT * FROM kpi_daily_market ORDER BY market, date", conn
        )
    finally:
        conn.close()

    alerts = []
    for market, g in dfm.groupby("market"):
        g = g.sort_values("date").reset_index(drop=True)

        loss_m, loss_s = _trailing_stats(g["gross_loss_usd"], ROLL_WINDOW)
        case_m, case_s = _trailing_stats(g["fraud_cases"], ROLL_WINDOW)
        rate_m, rate_s = _trailing_stats(g["fraud_rate_per_1k"], ROLL_WINDOW)
        det_m, det_s = _trailing_stats(g["detection_rate"], ROLL_WINDOW)

        for i in range(len(g)):
            row = g.iloc[i]
            checks = [
                ("LOSS_SPIKE",
                 pd.notna(loss_s[i]) and row["gross_loss_usd"] > loss_m[i] + SIGMA * loss_s[i],
                 row["gross_loss_usd"],
                 None if pd.isna(loss_s[i]) else loss_m[i] + SIGMA * loss_s[i]),
                ("CASE_SPIKE",
                 pd.notna(case_s[i]) and row["fraud_cases"] > case_m[i] + SIGMA * case_s[i],
                 row["fraud_cases"],
                 None if pd.isna(case_s[i]) else case_m[i] + SIGMA * case_s[i]),
                ("RATE_SPIKE",
                 pd.notna(rate_s[i]) and row["fraud_rate_per_1k"] > rate_m[i] + SIGMA * rate_s[i],
                 row["fraud_rate_per_1k"],
                 None if pd.isna(rate_s[i]) else rate_m[i] + SIGMA * rate_s[i]),
                ("DETECTION_DROP",
                 pd.notna(det_s[i]) and row["detection_rate"] < det_m[i] - SIGMA * det_s[i],
                 row["detection_rate"],
                 None if pd.isna(det_s[i]) else det_m[i] - SIGMA * det_s[i]),
                ("FRAUD_RATE_ABS",
                 row["fraud_rate_per_1k"] > RATE_ABS_CEILING,
                 row["fraud_rate_per_1k"],
                 RATE_ABS_CEILING),
            ]
            for rule, fired, observed, threshold in checks:
                if fired:
                    alerts.append(
                        {
                            "date": row["date"],
                            "market": market,
                            "rule": rule,
                            "severity": SEVERITY[rule],
                            "metric": RULE_METRIC[rule],
                            "observed": round(float(observed), 4),
                            "threshold": None if threshold is None else round(float(threshold), 4),
                        }
                    )

    out = pd.DataFrame(alerts)
    if not out.empty:
        out = out.sort_values(["date", "market", "rule"]).reset_index(drop=True)
    return out


def detection_latency(alerts: pd.DataFrame) -> dict:
    with open(EVENTS_PATH) as f:
        cfg = json.load(f)
    inc = cfg["incident"]
    market = inc["market"]
    start = inc["start_date"]

    if alerts.empty:
        in_market = alerts
    else:
        in_market = alerts[(alerts["market"] == market) & (alerts["date"] >= start)]

    if in_market.empty:
        return {
            "incident_market": market,
            "incident_start": start,
            "first_alert_date": None,
            "first_alert_rules": [],
            "detection_latency_days": None,
        }
    first = in_market["date"].min()
    latency = (pd.to_datetime(first) - pd.to_datetime(start)).days
    return {
        "incident_market": market,
        "incident_start": start,
        "first_alert_date": first,
        "first_alert_rules": sorted(in_market[in_market["date"] == first]["rule"].unique().tolist()),
        "detection_latency_days": int(latency),
    }


def main() -> None:
    os.makedirs(OUT_DIR, exist_ok=True)
    alerts = evaluate()
    alerts_path = os.path.join(OUT_DIR, "alerts.csv")
    alerts.to_csv(alerts_path, index=False)

    lat = detection_latency(alerts)
    lat_path = os.path.join(DATA_DIR, "alert_latency.json")
    with open(lat_path, "w") as f:
        json.dump(lat, f, indent=2)

    print(f"Fired {len(alerts)} alerts -> {alerts_path}")
    if not alerts.empty:
        print("Alerts by rule:", json.dumps(alerts["rule"].value_counts().to_dict()))
        print("Alerts by severity:", json.dumps(alerts["severity"].value_counts().to_dict()))
    print("Detection latency:", json.dumps(lat))


if __name__ == "__main__":
    main()
