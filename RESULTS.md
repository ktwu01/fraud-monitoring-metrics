# RESULTS

Real numbers from the latest end-to-end run. All data is seeded synthetic (seed 42); rerunning ./run.sh reproduces these exactly.

## Dataset

- Span: **180 days** starting 2025-11-01, across 5 markets (US, BR, ID, GB, MX).
- Daily all-market KPI rows: **180**; weekly rollup rows: **28**.
- Total fraud cases (period): **142,376**.
- Total gross loss (period): **$14,408,745**.
- Case-weighted mean detection rate: **0.819**.

## Anomaly detection (3-sigma on daily all-market KPIs)

- Days flagged with at least one 3-sigma metric anomaly: **14**.
- Case-count anomaly days: **3**; fraud-rate anomaly days: **8**; loss anomaly days: **9**.

## Incident and alerting

- Injected incident: market **BR**, 2026-02-04 to 2026-02-11 (peak ~3.6x baseline rate).
- Total alerts fired: **42**.
- Alerts by rule: CASE_SPIKE 14, LOSS_SPIKE 13, RATE_SPIKE 8, FRAUD_RATE_ABS 5, DETECTION_DROP 2.
- Alerts by severity: high 35, critical 5, medium 2.
- First alert in BR: **2026-02-04** via DETECTION_DROP.
- **Detection latency: 0 day(s)** from incident start to first alert.

## Mitigation impact (before vs after)

- Control deployed in **BR** on **2026-02-19** (ramp 5 days).
- Pre window: 2026-02-12..2026-02-18; post window: 2026-02-24..2026-03-09.
- Fraud rate /1k: **1.444 to 0.769** (**-46.8%**, approx p = 0.0).
- Gross loss (daily mean): **$18,179 to $10,298** (**-43.4%**, approx p = 0.0).
- **Verdict: the deployed mitigation reduced fraud.**

## Committed artifacts

- outputs/kpi_daily.csv, outputs/kpi_weekly.csv: KPI rollups + anomaly flags
- outputs/alerts.csv: fired alert log
- outputs/intervention_analysis.csv: pre/post mitigation comparison
- outputs/dashboard.png: monitoring dashboard
- outputs/weekly_report.md: stakeholder weekly report
