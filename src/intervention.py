"""Before/after intervention analysis for the deployed mitigation.

Answers: did the mitigation deployed in the affected market reduce fraud?

We compare a pre-window (days immediately before the control went live) with a
post-window (days after the control reached effect) for the affected market, on:
  - fraud_rate_per_1k (cases per 1,000 transactions)
  - gross_loss_usd (daily fraud loss)

To avoid the incident spike itself contaminating the "pre" baseline, the pre
window ends at the mitigation deploy date and starts after the incident window,
giving a fair "post-incident, pre-fix" baseline. The post window starts after
the control ramp completes.

Reports absolute change, relative change, and a Welch t-test (computed from
group means/variances, no SciPy dependency) as a lightweight significance signal.
"""
from __future__ import annotations

import json
import math
import os
import sqlite3
from datetime import datetime, timedelta

import pandas as pd

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(REPO_ROOT, "outputs")
DATA_DIR = os.path.join(REPO_ROOT, "data")
DB_PATH = os.path.join(DATA_DIR, "fraud_metrics.db")
EVENTS_PATH = os.path.join(DATA_DIR, "events.json")

WINDOW_DAYS = 14  # length of pre and post comparison windows


def _welch_t(a: pd.Series, b: pd.Series):
    """Welch's t statistic and approximate two-sided p-value (normal approx)."""
    n1, n2 = len(a), len(b)
    if n1 < 2 or n2 < 2:
        return None, None
    m1, m2 = a.mean(), b.mean()
    v1, v2 = a.var(ddof=1), b.var(ddof=1)
    se = math.sqrt(v1 / n1 + v2 / n2)
    if se == 0:
        return None, None
    t = (m1 - m2) / se
    p = math.erfc(abs(t) / math.sqrt(2.0))  # two-sided, normal approx to t
    return t, p


def analyze() -> pd.DataFrame:
    with open(EVENTS_PATH) as f:
        cfg = json.load(f)
    mit = cfg["mitigation"]
    inc = cfg["incident"]
    market = mit["market"]
    deploy = datetime.fromisoformat(mit["deploy_date"]).date()
    ramp = int(mit["ramp_days"])
    incident_end = datetime.fromisoformat(inc["end_date"]).date()

    conn = sqlite3.connect(DB_PATH)
    try:
        dfm = pd.read_sql_query(
            "SELECT * FROM kpi_daily_market WHERE market = ? ORDER BY date",
            conn,
            params=(market,),
        )
    finally:
        conn.close()
    dfm["d"] = pd.to_datetime(dfm["date"]).dt.date

    pre_start = max(incident_end + timedelta(days=1), deploy - timedelta(days=WINDOW_DAYS))
    pre_end = deploy - timedelta(days=1)
    post_start = deploy + timedelta(days=ramp)
    post_end = post_start + timedelta(days=WINDOW_DAYS - 1)

    pre = dfm[(dfm["d"] >= pre_start) & (dfm["d"] <= pre_end)]
    post = dfm[(dfm["d"] >= post_start) & (dfm["d"] <= post_end)]

    rows = []
    for metric in ["fraud_rate_per_1k", "gross_loss_usd"]:
        pre_mean = float(pre[metric].mean())
        post_mean = float(post[metric].mean())
        abs_change = post_mean - pre_mean
        rel_change = (abs_change / pre_mean * 100.0) if pre_mean else float("nan")
        t, p = _welch_t(pre[metric], post[metric])
        rows.append(
            {
                "market": market,
                "metric": metric,
                "pre_window": f"{pre_start.isoformat()}..{pre_end.isoformat()}",
                "post_window": f"{post_start.isoformat()}..{post_end.isoformat()}",
                "pre_n": int(len(pre)),
                "post_n": int(len(post)),
                "pre_mean": round(pre_mean, 4),
                "post_mean": round(post_mean, 4),
                "abs_change": round(abs_change, 4),
                "rel_change_pct": round(rel_change, 2),
                "welch_t": None if t is None else round(t, 3),
                "approx_p_value": None if p is None else round(p, 5),
                "improved": bool(abs_change < 0),
            }
        )

    return pd.DataFrame(rows)


def main() -> None:
    os.makedirs(OUT_DIR, exist_ok=True)
    res = analyze()
    path = os.path.join(OUT_DIR, "intervention_analysis.csv")
    res.to_csv(path, index=False)
    print(f"Wrote intervention analysis -> {path}")
    for _, r in res.iterrows():
        print(
            f"{r['metric']}: pre={r['pre_mean']} post={r['post_mean']} "
            f"({r['rel_change_pct']}%), p~={r['approx_p_value']}, improved={r['improved']}"
        )


if __name__ == "__main__":
    main()
