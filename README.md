# Fraud Monitoring and Metrics Demo

A synthetic, end-to-end fraud intelligence monitoring system that demonstrates how to
track key fraud KPIs across markets, detect anomalies, fire threshold-based alerts on an
injected incident, measure the before/after change around a deployed mitigation, and
communicate the results to stakeholders in an automated weekly report. The incident and
the mitigation are scripted into the synthetic data by construction, so this shows the
monitoring and reporting workflow rather than a real causal evaluation.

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
     mean + 3 sigma (rolling window excludes the current day). A flag is suppressed until
     the trailing window has at least 5 observations, so the first days of the series cannot
     raise spurious anomalies off a 1-2 day baseline.
   - Weekly buckets use sqlite %W calendar weeks (Monday-based, not strict ISO-8601) and
     carry a partial-week flag; the report discloses when the latest week is partial so its
     week-over-week delta is not misread.

3. Monitoring and alerting simulation (src/run_alerts.py)
   - Per-market threshold rules (loss spike, case spike, rate spike, detection-rate drop,
     absolute rate ceiling) on a trailing-28-day control band.
   - The band width for the count-based rules is floored at the expected binomial sampling
     error for that day's volume, and an alert requires two consecutive breaches. Together
     these keep ordinary day-to-day noise from firing: the monitor produces zero
     false-positive alerts in the affected market on baseline (pre-incident) days.
   - Reports detection latency: days between incident start and the first sustained alert
     (a realistic 2 days in the seeded run, not 0).

4. Before/after intervention analysis (src/intervention.py)
   - Length-matched pre vs post comparison (same number of days each side) of the fraud
     rate (cases per 1k transactions) and gross loss around the mitigation deploy date, for
     the affected market. The pre window starts after the incident ends so the spike does
     not contaminate the baseline.
   - Reports absolute change, a 95% confidence interval on the difference, relative change,
     and a Welch t statistic with a normal-approximation p-value. When the effect is large
     the exact p underflows floating point, so the report prints an honest order-of-magnitude
     bound (e.g. p < 1e-12) instead of p = 0, and leads with the effect size and CI.
   - This is a single-market before/after association, not a controlled causal estimate.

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
