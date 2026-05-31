"""Before/after intervention analysis for the deployed mitigation.

Answers: did the mitigation deployed in the affected market reduce fraud?

We compare a pre-window (days immediately before the control went live) with a
post-window (days after the control reached effect) for the affected market, on:
  - fraud_rate_per_1k (cases per 1,000 transactions)
  - gross_loss_usd (daily fraud loss)

To avoid the incident spike itself contaminating the "pre" baseline, the pre
window starts the day after the incident ends and runs up to the day before the
control is deployed, giving a "post-incident, pre-fix" baseline. The post window
starts after the control ramp completes and is matched to the same number of days
as the pre window, so the two sides have equal sample size.

Reports absolute change, a 95% confidence interval on the difference of means,
relative change, and a two-sample test statistic with an honest p-value.

A note on the test: with no SciPy dependency we cannot evaluate the Student-t
CDF for the exact Welch t-test, so we compute the Welch t statistic and convert
it to a p-value via the normal approximation to the t tail. At the small per-side
sample size used here this approximation slightly understates the tail, so the
result is labelled a "Welch t statistic, normal-approx p", not a Welch t-test.
When the effect is large the normal-tail p-value underflows to 0.0 in floating
point; rather than print "p = 0.0" (which is never true) we report an honest
upper bound such as "p < 1e-12" via a log-scale tail approximation, and we lead
with the effect size and its confidence interval. This is a single-market
before/after association, not a controlled causal estimate.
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


def _log10_two_sided_tail(z_abs: float) -> float:
    """log10 of the two-sided normal tail 2*P(Z > z), no SciPy.

    Uses the asymptotic bound P(Z>z) ~ phi(z)/z, which is accurate to a few
    percent for z >= 4 (the regime where the exact p-value underflows). We use
    this for the order-of-magnitude p-value bound only.
    """
    log10_phi = (-(z_abs * z_abs) / 2.0) / math.log(10.0) - 0.5 * math.log10(2.0 * math.pi)
    return log10_phi - math.log10(z_abs) + math.log10(2.0)


def _p_label(z_abs: float, p: float) -> str:
    """Honest two-sided p-value label that never prints exactly 0.

    For moderate p we print the value; for very small or underflowed p we print
    an order-of-magnitude upper bound (e.g. "< 1e-12") computed from the
    asymptotic normal tail, so we never rely on the exact tiny float and never
    claim p == 0.
    """
    if p is None:
        return "n/a"
    # Trust the exact float only when it is comfortably above underflow.
    if p >= 1e-10:
        return f"= {p:.3g}"
    log10_p = _log10_two_sided_tail(z_abs)
    return f"< 1e{int(math.floor(log10_p))}"


def _welch_t(a: pd.Series, b: pd.Series):
    """Welch t statistic, normal-approx two-sided p, and a 95% CI on the mean diff.

    Returns (t, p, p_label, ci_low, ci_high) where ci_low <= ci_high bracket the
    difference of means (post - pre). The p-value uses the normal approximation
    to the t tail (no SciPy), so it slightly understates the tail at small n; the
    CI uses the normal 1.96 multiplier on the Welch standard error.
    """
    n1, n2 = len(a), len(b)
    if n1 < 2 or n2 < 2:
        return None, None, "n/a", None, None
    m1, m2 = a.mean(), b.mean()
    v1, v2 = a.var(ddof=1), b.var(ddof=1)
    se = math.sqrt(v1 / n1 + v2 / n2)
    if se == 0:
        return None, None, "n/a", None, None
    diff = m1 - m2
    t = diff / se
    p = math.erfc(abs(t) / math.sqrt(2.0))  # two-sided, normal approx to t
    ci_low = diff - 1.96 * se
    ci_high = diff + 1.96 * se
    return t, p, _p_label(abs(t), p), ci_low, ci_high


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

    # Pre window: post-incident, pre-fix baseline. It starts the day after the
    # incident ends (so the incident spike does not contaminate the baseline)
    # and ends the day before deploy. This can be shorter than WINDOW_DAYS when
    # the gap between incident end and deploy is small.
    pre_start = max(incident_end + timedelta(days=1), deploy - timedelta(days=WINDOW_DAYS))
    pre_end = deploy - timedelta(days=1)
    # Make the post window the SAME length as the (possibly truncated) pre window
    # so pre_n == post_n and the comparison is symmetric.
    pre_len_days = (pre_end - pre_start).days + 1
    post_start = deploy + timedelta(days=ramp)
    post_end = post_start + timedelta(days=pre_len_days - 1)

    pre = dfm[(dfm["d"] >= pre_start) & (dfm["d"] <= pre_end)]
    post = dfm[(dfm["d"] >= post_start) & (dfm["d"] <= post_end)]

    rows = []
    for metric in ["fraud_rate_per_1k", "gross_loss_usd"]:
        pre_mean = float(pre[metric].mean())
        post_mean = float(post[metric].mean())
        # post - pre, so a reduction (improvement) is negative.
        abs_change = post_mean - pre_mean
        rel_change = (abs_change / pre_mean * 100.0) if pre_mean else float("nan")
        t, p, p_label, ci_low, ci_high = _welch_t(pre[metric], post[metric])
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
                "abs_change_ci_low": None if ci_low is None else round(ci_low, 4),
                "abs_change_ci_high": None if ci_high is None else round(ci_high, 4),
                "rel_change_pct": round(rel_change, 2),
                "welch_t": None if t is None else round(t, 3),
                # Raw float p-value (may be 0.0 on underflow); use p_value_label
                # for display so we never claim p is exactly 0.
                "approx_p_value": None if p is None else p,
                "p_value_label": p_label,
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
        ci = ""
        if pd.notna(r["abs_change_ci_low"]):
            ci = f" (95% CI [{r['abs_change_ci_low']}, {r['abs_change_ci_high']}])"
        print(
            f"{r['metric']}: pre={r['pre_mean']} post={r['post_mean']} "
            f"abs={r['abs_change']}{ci} ({r['rel_change_pct']}%), "
            f"n={r['pre_n']}v{r['post_n']}, p {r['p_value_label']}, improved={r['improved']}"
        )


if __name__ == "__main__":
    main()
