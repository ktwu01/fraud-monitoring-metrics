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

Two design choices keep this from drowning in false positives, which matters
because detection latency is only meaningful if baseline days do NOT alert:

  1. Sampling-error floor on the band width. The fraud rate and case count are
     counting statistics: their day-to-day binomial sampling error is large
     relative to the trailing rolling std when the underlying rate is stable.
     Using the raw rolling std alone makes the +3 sigma band hug the mean, so
     ordinary sampling noise breaches it on most baseline days. We therefore
     floor the effective sigma for the count-based rules at the expected
     binomial standard error for that day's volume, so the band stays wide
     enough that only a genuine shift breaches it.

  2. Sustained-breach requirement. An alert fires only after MIN_CONSECUTIVE
     consecutive breach days, which is the realistic trigger for an on-call
     monitor and suppresses isolated one-day noise.

Each fired alert is logged with severity. Detection latency is reported as the
number of days between the injected incident start and the first alert that
fires in the affected market.
"""
from __future__ import annotations

import json
import os
import sqlite3

import numpy as np
import pandas as pd

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(REPO_ROOT, "outputs")
DATA_DIR = os.path.join(REPO_ROOT, "data")
DB_PATH = os.path.join(DATA_DIR, "fraud_metrics.db")
EVENTS_PATH = os.path.join(DATA_DIR, "events.json")

ROLL_WINDOW = 28        # trailing days for the alert baseline
SIGMA = 3.0
RATE_ABS_CEILING = 2.5  # absolute fraud-rate-per-1k SLA ceiling
MIN_CONSECUTIVE = 2     # consecutive breach days required to fire an alert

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


def _sustained(breach: pd.Series, min_consecutive: int) -> pd.Series:
    """True on days that are the min_consecutive-th (or later) consecutive breach.

    breach is a boolean Series ordered by date. A run of consecutive True values
    is identified, and the alert is allowed to fire from the min_consecutive-th
    day of the run onward.
    """
    breach = breach.fillna(False).reset_index(drop=True)
    run = breach.groupby((~breach).cumsum()).cumsum()
    return (run >= min_consecutive) & breach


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

        # Binomial sampling-error floor for the count-based rules. The fraud
        # rate per 1k = 1000 * cases / txns; its single-day binomial SE is
        # 1000 * sqrt(p*(1-p)/txns) with p the trailing baseline rate (as a
        # fraction). The case-count SE on the same volume is txns/1000 times
        # that. Floor the effective sigma at this SE so stable-baseline noise
        # stays inside the band.
        p_frac = (rate_m / 1000.0).clip(lower=0.0, upper=1.0)
        txns = g["transactions"].astype(float)
        rate_se_binom = 1000.0 * np.sqrt((p_frac * (1.0 - p_frac)) / txns)
        case_se_binom = rate_se_binom * (txns / 1000.0)
        rate_sigma_eff = np.maximum(rate_s, rate_se_binom)
        case_sigma_eff = np.maximum(case_s, case_se_binom)

        # Per-rule breach masks over the whole market series.
        loss_thr = loss_m + SIGMA * loss_s
        case_thr = case_m + SIGMA * case_sigma_eff
        rate_thr = rate_m + SIGMA * rate_sigma_eff
        det_thr = det_m - SIGMA * det_s

        breaches = {
            "LOSS_SPIKE": (loss_s.notna() & (g["gross_loss_usd"] > loss_thr), g["gross_loss_usd"], loss_thr),
            "CASE_SPIKE": (case_s.notna() & (g["fraud_cases"] > case_thr), g["fraud_cases"], case_thr),
            "RATE_SPIKE": (rate_s.notna() & (g["fraud_rate_per_1k"] > rate_thr), g["fraud_rate_per_1k"], rate_thr),
            "DETECTION_DROP": (det_s.notna() & (g["detection_rate"] < det_thr), g["detection_rate"], det_thr),
            "FRAUD_RATE_ABS": (g["fraud_rate_per_1k"] > RATE_ABS_CEILING,
                               g["fraud_rate_per_1k"],
                               pd.Series(RATE_ABS_CEILING, index=g.index)),
        }

        for rule, (breach, observed, threshold) in breaches.items():
            # Sustained-breach gate. The absolute SLA ceiling fires immediately
            # (a hard limit), the statistical rules require sustained breach.
            if rule == "FRAUD_RATE_ABS":
                fired_mask = breach.fillna(False).reset_index(drop=True)
            else:
                fired_mask = _sustained(breach, MIN_CONSECUTIVE)
            obs = observed.reset_index(drop=True)
            thr = threshold.reset_index(drop=True)
            for i in range(len(g)):
                if bool(fired_mask[i]):
                    t = thr[i]
                    alerts.append(
                        {
                            "date": g["date"].iloc[i],
                            "market": market,
                            "rule": rule,
                            "severity": SEVERITY[rule],
                            "metric": RULE_METRIC[rule],
                            "observed": round(float(obs[i]), 4),
                            "threshold": None if pd.isna(t) else round(float(t), 4),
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
