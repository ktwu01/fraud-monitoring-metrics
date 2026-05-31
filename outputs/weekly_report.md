# Weekly Fraud Monitoring Report

_Generated 2026-05-31 02:23. Synthetic data, portfolio demo._

**Reporting week:** 2026-W17 (starting 2026-04-27)

## 1. Executive summary

- An injected fraud incident hit the **BR** market starting **2026-02-04** (peak ~3.6x baseline fraud rate).
- Monitoring caught it with a **detection latency of 0 day(s)** (first alert on 2026-02-04).
- A mitigation control was deployed on **2026-02-19**. Post-deployment, the BR fraud rate fell **46.8%** (from 1.4441 to 0.7689 cases/1k) and gross loss fell **43.4%**.
- Total alerts fired across the period: **42**; days with a 3-sigma metric anomaly: **14**.

## 2. Key KPIs (latest week vs prior week)

| KPI | Latest week | Prior week | WoW |
| --- | ---: | ---: | ---: |
| Gross loss (USD) | 235,265 | 565,087 | -58.4% |
| Fraud cases | 2,242 | 5,446 | -58.8% |
| Fraud rate /1k | 0.923 | 0.941 | -0.018 |
| Detection rate | 0.839 | 0.830 | +0.009 |
| Chargebacks | 191 | 551 | - |

## 3. Incident and alerting

- Incident market: **BR**, window 2026-02-04 to 2026-02-11.
- First alert: **2026-02-04** via DETECTION_DROP.
- **Detection latency: 0 day(s).**
- Alerts by severity: critical: 5, high: 35, medium: 2.

Top alerts (first 8 by date):

| Date | Market | Rule | Severity | Observed | Threshold |
| --- | --- | --- | --- | ---: | ---: |
| 2025-11-08 | GB | CASE_SPIKE | high | 77.00 | 76.28 |
| 2025-11-08 | GB | LOSS_SPIKE | high | 13,795.86 | 13,653.13 |
| 2025-11-08 | ID | CASE_SPIKE | high | 207.00 | 195.72 |
| 2025-11-08 | ID | LOSS_SPIKE | high | 12,854.85 | 12,645.43 |
| 2025-11-09 | MX | LOSS_SPIKE | high | 14,888.04 | 14,243.47 |
| 2025-11-20 | BR | CASE_SPIKE | high | 238.00 | 236.39 |
| 2025-11-22 | ID | CASE_SPIKE | high | 248.00 | 227.37 |
| 2025-11-22 | ID | LOSS_SPIKE | high | 16,238.82 | 14,907.96 |

## 4. Mitigation impact (before vs after)

Affected market: **BR**. Pre window 2026-02-12..2026-02-18, post window 2026-02-24..2026-03-09.

| Metric | Pre mean | Post mean | Change | Approx p |
| --- | ---: | ---: | ---: | ---: |
| Fraud rate /1k | 1.444 | 0.769 | -46.8% | 0.0 |
| Gross loss (USD) | 18,179 | 10,298 | -43.4% | 0.0 |

**Verdict:** the deployed mitigation **reduced fraud** in BR.

## 5. Dashboard

![Monitoring dashboard](dashboard.png)

---

_All figures generated from seeded synthetic data. No real platform data is used._
