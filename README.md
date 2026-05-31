# Fraud Monitoring and Metrics Demo

A synthetic, end-to-end fraud intelligence monitoring system that demonstrates how to
track key fraud KPIs across markets, detect anomalies, fire threshold-based alerts on a live
incident, measure the impact of a deployed mitigation, and communicate the results to
stakeholders in an automated weekly report.

All data is synthetic and seeded (generated with NumPy). There is no real user, payment,
or platform data anywhere in this repository. It is built for portfolio and educational use.

## Why this exists (mapping to the role)

This demo mirrors the day-to-day work described in a Trust and Safety / anti-fraud
analytics role:

- "Build intelligence monitoring systems to mitigate fraud": src/generate_data.py
  (signal feeds) plus sql/metrics.sql (KPI layer) plus src/run_alerts.py (monitoring loop).
- "Define key performance metrics and build detailed reporting models for effective
  tracking, reporting, and feedback on measures implemented": sql/metrics.sql
  daily/weekly rollups, week-over-week deltas, rolling-sigma anomaly flags, and
  outputs/kpi_daily.csv.
- "Communicate findings and complex results to key stakeholders and manage timeline of
  mitigation projects": src/make_report.py produces outputs/weekly_report.md and
  outputs/dashboard.png; the before/after intervention analysis tracks the mitigation
  timeline.

## What it does

1. Synthetic signal generation (src/generate_data.py)
   - About 180 days of daily fraud signals across multiple markets: fraud cases, gross loss
     (USD), detection rate, false-positive rate, and chargebacks.
   - An injected incident: a multi-day fraud spike in one market.
   - A mitigation intervention point: after the incident is detected, a control is
     deployed and the fraud rate is dampened, so before/after impact can be measured.

2. SQL metric layer (sql/metrics.sql, run via src/build_metrics.py)
   - Daily KPI rollup and ISO-week rollup.
   - Week-over-week deltas on every KPI.
   - Anomaly flags: a daily metric is flagged when it exceeds its trailing rolling
     mean + 3 sigma (rolling window excludes the current day).

3. Monitoring and alerting simulation (src/run_alerts.py)
   - Threshold-based alert rules (loss spike, case spike, detection-rate drop, rate ceiling).
   - Alerts fire on the injected incident; each alert is written to an alert log.
   - Reports detection latency: days between incident start and first alert.

4. Before/after intervention analysis (src/intervention.py)
   - Pre vs post comparison of the fraud rate (cases per 1k transactions) and gross loss
     around the mitigation deployment date, for the affected market.
   - Reports absolute and relative change to answer "did the mitigation work?".

5. Stakeholder report generator (src/make_report.py)
   - Produces outputs/weekly_report.md (executive KPI summary, top alerts, intervention
     impact) and outputs/dashboard.png (multi-panel monitoring dashboard).

## Quick start

Use the shared venv, or install deps with: pip install -r requirements.txt

    ./run.sh

Outputs land in outputs/ and the (gitignored) SQLite DB in data/.

## Committed outputs

- outputs/kpi_daily.csv - daily KPI rollup with anomaly flags
- outputs/kpi_weekly.csv - weekly KPI rollup with week-over-week deltas
- outputs/alerts.csv - fired alert log
- outputs/intervention_analysis.csv - pre/post mitigation comparison
- outputs/dashboard.png - monitoring dashboard
- outputs/weekly_report.md - generated stakeholder report
- RESULTS.md - headline numbers from the latest run

## Repo layout

    src/generate_data.py    synthetic seeded signal feeds + incident + intervention
    src/build_metrics.py    loads signals into sqlite, runs sql/metrics.sql, exports KPI csv
    src/run_alerts.py       threshold + anomaly alerting, detection latency
    src/intervention.py     pre/post mitigation impact analysis
    src/make_report.py      weekly markdown report + dashboard png
    src/make_results.py     writes RESULTS.md headline numbers
    sql/metrics.sql         KPI rollups, WoW deltas, rolling-sigma anomaly flags
    run.sh                  runs the full pipeline

## License

MIT. See LICENSE.
