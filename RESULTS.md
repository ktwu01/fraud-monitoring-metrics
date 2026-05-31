# RESULTS

Real numbers from the latest end-to-end run. All data is seeded synthetic (seed 42); rerunning ./run.sh reproduces these exactly.

## Dataset

- Span: **180 days** starting 2025-11-01, across 5 markets (US, BR, ID, GB, MX).
- Daily all-market KPI rows: **180**; weekly rollup rows: **28**.
- Total fraud cases (period): **142,376**.
- Total gross loss (period): **$14,408,745**.
- Case-weighted mean detection rate: **0.819**.

## Anomaly detection (3-sigma on daily all-market KPIs)

- A daily metric is flagged when it exceeds its trailing rolling mean + 3 sigma (current day excluded, window warmed up to at least 5 days).
- Days flagged with at least one 3-sigma metric anomaly: **13**.
- Case-count anomaly days: **3**; fraud-rate anomaly days: **7**; loss anomaly days: **8**.

## Incident and alerting

- Injected incident: market **BR**, 2026-02-04 to 2026-02-11 (peak ~3.6x baseline rate).
- Total alerts fired: **13**.
- Alerts by rule: FRAUD_RATE_ABS 5, CASE_SPIKE 3, RATE_SPIKE 3, LOSS_SPIKE 2.
- Alerts by severity: high 8, critical 5.
- First sustained alert in BR: **2026-02-06** via CASE_SPIKE, FRAUD_RATE_ABS, RATE_SPIKE.
- **Detection latency: 2 day(s)** from incident start to first sustained alert.
- Alert quality: **zero false-positive alerts in the affected market on baseline (pre-incident) days** (the control band is floored at the binomial sampling error and requires two consecutive breaches).

## Mitigation impact (before vs after)

- Control deployed in **BR** on **2026-02-19** (ramp 5 days).
- Pre window: 2026-02-12..2026-02-18 (n=7); post window: 2026-02-24..2026-03-02 (n=7).
- Fraud rate /1k: **1.444 to 0.775** (**-46.3%**) (abs change -0.6691, 95% CI [+0.5129, +0.8253]); normal-approx p < 1e-17.
- Gross loss (daily mean): **$18,179 to $9,761** (**-46.3%**) (abs change -8,418, 95% CI [+6,058, +10,779]); normal-approx p < 1e-12.
- The p-value uses a normal approximation to the Welch t tail (no SciPy dependency), which slightly understates the tail at this sample size; the effect size and CI are the primary evidence.
- Read: both fraud rate and gross loss fell sharply after the control was deployed, consistent with the mitigation working. This is a single-market before/after association (no control group), not a controlled causal estimate.

## Committed artifacts

- outputs/kpi_daily.csv, outputs/kpi_weekly.csv: KPI rollups + anomaly flags
- outputs/alerts.csv: fired alert log
- outputs/intervention_analysis.csv: pre/post mitigation comparison
- outputs/dashboard.png: monitoring dashboard
- outputs/weekly_report.md: stakeholder weekly report
