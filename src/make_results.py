"""Generate RESULTS.md with real numbers from the latest pipeline run.

Run after the full pipeline so all CSV/JSON artifacts exist.
"""
from __future__ import annotations

import json
import os

import pandas as pd

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(REPO_ROOT, "outputs")
DATA_DIR = os.path.join(REPO_ROOT, "data")


def main() -> None:
    d = pd.read_csv(os.path.join(OUT_DIR, "kpi_daily.csv"))
    w = pd.read_csv(os.path.join(OUT_DIR, "kpi_weekly.csv"))
    a = pd.read_csv(os.path.join(OUT_DIR, "alerts.csv"))
    iv = pd.read_csv(os.path.join(OUT_DIR, "intervention_analysis.csv"))
    with open(os.path.join(DATA_DIR, "events.json")) as f:
        events = json.load(f)
    with open(os.path.join(DATA_DIR, "alert_latency.json")) as f:
        lat = json.load(f)

    inc = events["incident"]
    mit = events["mitigation"]
    total_loss = float(d["gross_loss_usd"].sum())
    total_cases = int(d["fraud_cases"].sum())
    mean_det = float((d["detection_rate"] * d["fraud_cases"]).sum() / d["fraud_cases"].sum())
    anom_days = int(d[["loss_anomaly", "cases_anomaly", "rate_anomaly"]].max(axis=1).sum())

    by_rule = a["rule"].value_counts().to_dict()
    by_sev = a["severity"].value_counts().to_dict()

    r = iv[iv["metric"] == "fraud_rate_per_1k"].iloc[0]
    l = iv[iv["metric"] == "gross_loss_usd"].iloc[0]

    L = []
    L.append("# RESULTS")
    L.append("")
    L.append("Real numbers from the latest end-to-end run. All data is seeded synthetic "
             "(seed 42); rerunning ./run.sh reproduces these exactly.")
    L.append("")
    L.append("## Dataset")
    L.append("")
    L.append(f"- Span: **{events['n_days']} days** starting {events['start_date']}, "
             f"across {len(events['markets'])} markets ({', '.join(events['markets'])}).")
    L.append(f"- Daily all-market KPI rows: **{len(d)}**; weekly rollup rows: **{len(w)}**.")
    L.append(f"- Total fraud cases (period): **{total_cases:,}**.")
    L.append(f"- Total gross loss (period): **${total_loss:,.0f}**.")
    L.append(f"- Case-weighted mean detection rate: **{mean_det:.3f}**.")
    L.append("")
    L.append("## Anomaly detection (3-sigma on daily all-market KPIs)")
    L.append("")
    L.append(f"- Days flagged with at least one 3-sigma metric anomaly: **{anom_days}**.")
    L.append(f"- Case-count anomaly days: **{int(d['cases_anomaly'].sum())}**; "
             f"fraud-rate anomaly days: **{int(d['rate_anomaly'].sum())}**; "
             f"loss anomaly days: **{int(d['loss_anomaly'].sum())}**.")
    L.append("")
    L.append("## Incident and alerting")
    L.append("")
    L.append(f"- Injected incident: market **{inc['market']}**, "
             f"{inc['start_date']} to {inc['end_date']} (peak ~{inc['peak_multiplier']}x baseline rate).")
    L.append(f"- Total alerts fired: **{len(a)}**.")
    L.append("- Alerts by rule: " + ", ".join(f"{k} {v}" for k, v in by_rule.items()) + ".")
    L.append("- Alerts by severity: " + ", ".join(f"{k} {v}" for k, v in by_sev.items()) + ".")
    L.append(f"- First alert in {inc['market']}: **{lat['first_alert_date']}** "
             f"via {', '.join(lat.get('first_alert_rules', []))}.")
    L.append(f"- **Detection latency: {lat['detection_latency_days']} day(s)** "
             f"from incident start to first alert.")
    L.append("")
    L.append("## Mitigation impact (before vs after)")
    L.append("")
    L.append(f"- Control deployed in **{mit['market']}** on **{mit['deploy_date']}** "
             f"(ramp {mit['ramp_days']} days).")
    L.append(f"- Pre window: {r['pre_window']}; post window: {r['post_window']}.")
    L.append(f"- Fraud rate /1k: **{r['pre_mean']:.3f} to {r['post_mean']:.3f}** "
             f"(**{r['rel_change_pct']:+.1f}%**, approx p = {r['approx_p_value']}).")
    L.append(f"- Gross loss (daily mean): **${l['pre_mean']:,.0f} to ${l['post_mean']:,.0f}** "
             f"(**{l['rel_change_pct']:+.1f}%**, approx p = {l['approx_p_value']}).")
    verdict = "reduced fraud" if bool(r["improved"]) else "did not reduce fraud"
    L.append(f"- **Verdict: the deployed mitigation {verdict}.**")
    L.append("")
    L.append("## Committed artifacts")
    L.append("")
    L.append("- outputs/kpi_daily.csv, outputs/kpi_weekly.csv: KPI rollups + anomaly flags")
    L.append("- outputs/alerts.csv: fired alert log")
    L.append("- outputs/intervention_analysis.csv: pre/post mitigation comparison")
    L.append("- outputs/dashboard.png: monitoring dashboard")
    L.append("- outputs/weekly_report.md: stakeholder weekly report")
    L.append("")

    path = os.path.join(REPO_ROOT, "RESULTS.md")
    with open(path, "w") as f:
        f.write("\n".join(L))
    print(f"Wrote {path}")


if __name__ == "__main__":
    main()
