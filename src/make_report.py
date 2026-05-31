"""Stakeholder report generator: weekly markdown summary + dashboard PNG.

Reads the KPI layer, alert log, and intervention analysis, then produces:
  - outputs/dashboard.png   : multi-panel monitoring dashboard
  - outputs/weekly_report.md : executive summary for stakeholders

The report communicates: current-week KPIs and week-over-week movement, the
incident and how fast monitoring caught it (detection latency), the alert
volume, and whether the deployed mitigation reduced fraud (intervention impact).
"""
from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(REPO_ROOT, "outputs")
DATA_DIR = os.path.join(REPO_ROOT, "data")
DB_PATH = os.path.join(DATA_DIR, "fraud_metrics.db")
EVENTS_PATH = os.path.join(DATA_DIR, "events.json")
LATENCY_PATH = os.path.join(DATA_DIR, "alert_latency.json")


def _load():
    conn = sqlite3.connect(DB_PATH)
    try:
        daily = pd.read_sql_query("SELECT * FROM kpi_daily ORDER BY date", conn)
        weekly = pd.read_sql_query("SELECT * FROM kpi_weekly ORDER BY week_start", conn)
        market = pd.read_sql_query("SELECT * FROM kpi_daily_market ORDER BY date, market", conn)
    finally:
        conn.close()
    alerts = pd.read_csv(os.path.join(OUT_DIR, "alerts.csv"))
    intervention = pd.read_csv(os.path.join(OUT_DIR, "intervention_analysis.csv"))
    with open(EVENTS_PATH) as f:
        events = json.load(f)
    with open(LATENCY_PATH) as f:
        latency = json.load(f)
    return daily, weekly, market, alerts, intervention, events, latency


def make_dashboard(daily, market, alerts, events, latency):
    daily = daily.copy()
    daily["dt"] = pd.to_datetime(daily["date"])
    inc = events["incident"]
    mit = events["mitigation"]
    inc_start = pd.to_datetime(inc["start_date"])
    inc_end = pd.to_datetime(inc["end_date"])
    mit_date = pd.to_datetime(mit["deploy_date"])
    inc_market = inc["market"]

    brm = market[market["market"] == inc_market].copy()
    brm["dt"] = pd.to_datetime(brm["date"])

    fig, axes = plt.subplots(2, 2, figsize=(15, 9))
    fig.suptitle(
        "Fraud Monitoring Dashboard (synthetic data), 180-day view",
        fontsize=15,
        fontweight="bold",
    )

    def mark_events(ax):
        ax.axvspan(inc_start, inc_end, color="red", alpha=0.10, label="incident window")
        ax.axvline(mit_date, color="green", linestyle="--", linewidth=1.5, label="mitigation deployed")

    # Panel 1: all-market fraud cases with 3-sigma threshold + anomalies
    ax = axes[0, 0]
    ax.plot(daily["dt"], daily["fraud_cases"], color="#1f77b4", label="fraud cases")
    ax.plot(daily["dt"], daily["cases_threshold"], color="orange", linestyle=":", label="mean + 3 sigma")
    an = daily[daily["cases_anomaly"] == 1]
    ax.scatter(an["dt"], an["fraud_cases"], color="red", zorder=5, s=35, label="anomaly")
    mark_events(ax)
    ax.set_title("All-market daily fraud cases + anomaly flags")
    ax.set_ylabel("cases")
    ax.legend(fontsize=8, loc="upper left")

    # Panel 2: affected-market fraud rate per 1k (the incident is visible here)
    ax = axes[0, 1]
    ax.plot(brm["dt"], brm["fraud_rate_per_1k"], color="#d62728", label=f"{inc_market} fraud rate /1k")
    mark_events(ax)
    ax.set_title(f"{inc_market} fraud rate per 1k transactions")
    ax.set_ylabel("cases / 1k txns")
    ax.legend(fontsize=8, loc="upper left")

    # Panel 3: all-market detection rate and FP rate
    ax = axes[1, 0]
    ax.plot(daily["dt"], daily["detection_rate"], color="#2ca02c", label="detection rate")
    ax.plot(daily["dt"], daily["fp_rate"], color="#9467bd", label="false-positive rate")
    mark_events(ax)
    ax.set_title("All-market detection rate vs false-positive rate")
    ax.set_ylabel("rate")
    ax.legend(fontsize=8, loc="center left")

    # Panel 4: alerts over time by severity
    ax = axes[1, 1]
    if not alerts.empty:
        al = alerts.copy()
        al["dt"] = pd.to_datetime(al["date"])
        colors = {"critical": "#b30000", "high": "#e6550d", "medium": "#fdae6b", "low": "#fee6ce"}
        for sev, gg in al.groupby("severity"):
            counts = gg.groupby("dt").size()
            ax.bar(counts.index, counts.values, color=colors.get(sev, "gray"), label=sev, width=1.2)
    mark_events(ax)
    ax.set_title(f"Alerts fired per day (total {len(alerts)})")
    ax.set_ylabel("alert count")
    ax.legend(fontsize=8, loc="upper left")

    for ax in axes.flat:
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%m-%d"))
        ax.tick_params(axis="x", rotation=45, labelsize=8)

    lat = latency.get("detection_latency_days")
    fig.text(
        0.5,
        0.005,
        f"Incident in {inc_market} on {inc['start_date']} | first alert {latency.get('first_alert_date')} "
        f"| detection latency {lat} day(s) | mitigation deployed {mit['deploy_date']}",
        ha="center",
        fontsize=9,
        color="#444",
    )

    fig.tight_layout(rect=(0, 0.03, 1, 0.96))
    path = os.path.join(OUT_DIR, "dashboard.png")
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return path


def _fmt_pct(x):
    return f"{x:+.1f}%" if pd.notna(x) else "n/a"


def make_markdown(daily, weekly, alerts, intervention, events, latency):
    last = weekly.iloc[-1]
    prev = weekly.iloc[-2] if len(weekly) > 1 else last
    inc = events["incident"]
    mit = events["mitigation"]

    iv_rate = intervention[intervention["metric"] == "fraud_rate_per_1k"].iloc[0]
    iv_loss = intervention[intervention["metric"] == "gross_loss_usd"].iloc[0]

    n_anom = int(daily[["loss_anomaly", "cases_anomaly", "rate_anomaly"]].max(axis=1).sum())
    sev_counts = alerts["severity"].value_counts().to_dict() if not alerts.empty else {}

    lat = latency.get("detection_latency_days")
    generated = datetime.now().strftime("%Y-%m-%d %H:%M")

    L = []
    L.append("# Weekly Fraud Monitoring Report")
    L.append("")
    L.append(f"_Generated {generated}. Synthetic data, portfolio demo._")
    L.append("")
    L.append(f"**Reporting week:** {last['iso_week']} (starting {last['week_start']})")
    L.append("")
    L.append("## 1. Executive summary")
    L.append("")
    L.append(f"- An injected fraud incident hit the **{inc['market']}** market starting "
             f"**{inc['start_date']}** (peak ~{inc['peak_multiplier']}x baseline fraud rate).")
    L.append(f"- Monitoring caught it with a **detection latency of {lat} day(s)** "
             f"(first alert on {latency.get('first_alert_date')}).")
    L.append(f"- A mitigation control was deployed on **{mit['deploy_date']}**. "
             f"Post-deployment, the {inc['market']} fraud rate fell "
             f"**{abs(iv_rate['rel_change_pct']):.1f}%** "
             f"(from {iv_rate['pre_mean']} to {iv_rate['post_mean']} cases/1k) and gross loss fell "
             f"**{abs(iv_loss['rel_change_pct']):.1f}%**.")
    L.append(f"- Total alerts fired across the period: **{len(alerts)}**; "
             f"days with a 3-sigma metric anomaly: **{n_anom}**.")
    L.append("")

    L.append("## 2. Key KPIs (latest week vs prior week)")
    L.append("")
    L.append("| KPI | Latest week | Prior week | WoW |")
    L.append("| --- | ---: | ---: | ---: |")
    L.append(f"| Gross loss (USD) | {last['gross_loss_usd']:,.0f} | {prev['gross_loss_usd']:,.0f} | "
             f"{_fmt_pct(last['loss_wow_pct'])} |")
    L.append(f"| Fraud cases | {int(last['fraud_cases']):,} | {int(prev['fraud_cases']):,} | "
             f"{_fmt_pct(last['cases_wow_pct'])} |")
    L.append(f"| Fraud rate /1k | {last['fraud_rate_per_1k']:.3f} | {prev['fraud_rate_per_1k']:.3f} | "
             f"{last['rate_wow_abs']:+.3f} |")
    L.append(f"| Detection rate | {last['detection_rate']:.3f} | {prev['detection_rate']:.3f} | "
             f"{last['detection_wow_abs']:+.3f} |")
    L.append(f"| Chargebacks | {int(last['chargebacks']):,} | {int(prev['chargebacks']):,} | - |")
    L.append("")

    L.append("## 3. Incident and alerting")
    L.append("")
    L.append(f"- Incident market: **{inc['market']}**, window {inc['start_date']} to {inc['end_date']}.")
    L.append(f"- First alert: **{latency.get('first_alert_date')}** via "
             f"{', '.join(latency.get('first_alert_rules', []))}.")
    L.append(f"- **Detection latency: {lat} day(s).**")
    if sev_counts:
        sev_str = ", ".join(f"{k}: {v}" for k, v in sorted(sev_counts.items()))
        L.append(f"- Alerts by severity: {sev_str}.")
    if not alerts.empty:
        L.append("")
        L.append("Top alerts (first 8 by date):")
        L.append("")
        L.append("| Date | Market | Rule | Severity | Observed | Threshold |")
        L.append("| --- | --- | --- | --- | ---: | ---: |")
        for _, a in alerts.head(8).iterrows():
            thr = "" if pd.isna(a["threshold"]) else f"{a['threshold']:,.2f}"
            L.append(f"| {a['date']} | {a['market']} | {a['rule']} | {a['severity']} | "
                     f"{a['observed']:,.2f} | {thr} |")
    L.append("")

    L.append("## 4. Mitigation impact (before vs after)")
    L.append("")
    L.append(f"Affected market: **{iv_rate['market']}**. "
             f"Pre window {iv_rate['pre_window']}, post window {iv_rate['post_window']}.")
    L.append("")
    L.append("| Metric | Pre mean | Post mean | Change | Approx p |")
    L.append("| --- | ---: | ---: | ---: | ---: |")
    L.append(f"| Fraud rate /1k | {iv_rate['pre_mean']:.3f} | {iv_rate['post_mean']:.3f} | "
             f"{iv_rate['rel_change_pct']:+.1f}% | {iv_rate['approx_p_value']} |")
    L.append(f"| Gross loss (USD) | {iv_loss['pre_mean']:,.0f} | {iv_loss['post_mean']:,.0f} | "
             f"{iv_loss['rel_change_pct']:+.1f}% | {iv_loss['approx_p_value']} |")
    L.append("")
    verdict = "reduced fraud" if bool(iv_rate["improved"]) else "did not reduce fraud"
    L.append(f"**Verdict:** the deployed mitigation **{verdict}** in {iv_rate['market']}.")
    L.append("")

    L.append("## 5. Dashboard")
    L.append("")
    L.append("![Monitoring dashboard](dashboard.png)")
    L.append("")
    L.append("---")
    L.append("")
    L.append("_All figures generated from seeded synthetic data. No real platform data is used._")
    L.append("")

    path = os.path.join(OUT_DIR, "weekly_report.md")
    with open(path, "w") as f:
        f.write("\n".join(L))
    return path


def main() -> None:
    os.makedirs(OUT_DIR, exist_ok=True)
    daily, weekly, market, alerts, intervention, events, latency = _load()
    dash = make_dashboard(daily, market, alerts, events, latency)
    md = make_markdown(daily, weekly, alerts, intervention, events, latency)
    print(f"Wrote dashboard -> {dash}")
    print(f"Wrote weekly report -> {md}")


if __name__ == "__main__":
    main()
