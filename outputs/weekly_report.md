# Weekly Fraud Monitoring Report

_Generated 2026-05-31 16:28. Synthetic data, portfolio demo._

**Reporting week:** 2026-W17 (starting 2026-04-27) [partial week: 3 of 7 days; WoW not directly comparable]

## 1. Executive summary

- An injected fraud incident hit the **BR** market starting **2026-02-04** (peak ~3.6x baseline fraud rate).
- Monitoring caught it with a **detection latency of 2 day(s)** (first sustained alert on 2026-02-06). No false-positive alerts fired in BR on baseline (pre-incident) days.
- A mitigation control was deployed on **2026-02-19**. In the 7-day window after the control reached effect, the BR fraud rate was **46.3%** lower (from 1.4441 to 0.775 cases/1k) and gross loss **46.3%** lower than the matched pre-deployment window. This is a before/after association on one market, not a controlled causal estimate.
- Total alerts fired across the period: **13**; days with a 3-sigma metric anomaly: **13**.

## 2. Key KPIs (latest week vs prior week)

_Note: the latest week has only 3 of 7 days of data, so the WoW column below compares a partial week against a full week and is not directly comparable._

| KPI | Latest week | Prior week | WoW |
| --- | ---: | ---: | ---: |
| Gross loss (USD) | 235,265 | 565,087 | -58.4% |
| Fraud cases | 2,242 | 5,446 | -58.8% |
| Fraud rate /1k | 0.923 | 0.941 | -0.018 |
| Detection rate | 0.839 | 0.830 | +0.009 |
| Chargebacks | 191 | 551 | - |

## 3. Incident and alerting

- Incident market: **BR**, window 2026-02-04 to 2026-02-11.
- First sustained alert: **2026-02-06** via CASE_SPIKE, FRAUD_RATE_ABS, RATE_SPIKE.
- **Detection latency: 2 day(s)** (an alert requires two consecutive breaches of the control band).
- Alerts by severity: critical: 5, high: 8.

Top alerts (first 8 by date):

| Date | Market | Rule | Severity | Observed | Threshold |
| --- | --- | --- | --- | ---: | ---: |
| 2026-02-06 | BR | CASE_SPIKE | high | 530.00 | 267.19 |
| 2026-02-06 | BR | FRAUD_RATE_ABS | critical | 3.80 | 2.50 |
| 2026-02-06 | BR | RATE_SPIKE | high | 3.80 | 1.88 |
| 2026-02-07 | BR | CASE_SPIKE | high | 599.00 | 409.92 |
| 2026-02-07 | BR | FRAUD_RATE_ABS | critical | 3.84 | 2.50 |
| 2026-02-07 | BR | LOSS_SPIKE | high | 58,953.67 | 38,752.45 |
| 2026-02-07 | BR | RATE_SPIKE | high | 3.84 | 2.93 |
| 2026-02-08 | BR | CASE_SPIKE | high | 646.00 | 522.10 |

## 4. Mitigation impact (before vs after)

Affected market: **BR**. Pre window 2026-02-12..2026-02-18, post window 2026-02-24..2026-03-02.

| Metric | Pre mean | Post mean | Abs change (95% CI) | Change | Normal-approx p |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fraud rate /1k | 1.444 | 0.775 | -0.669 [+0.513, +0.825] | -46.3% | < 1e-17 |
| Gross loss (USD) | 18,179 | 9,761 | -8,418 [+6,058, +10,779] | -46.3% | < 1e-12 |

_Pre and post windows are 7 and 7 days. The p-value uses a normal approximation to the Welch t tail (no SciPy), which slightly understates the tail at this sample size, so the effect size and CI are the primary evidence._

**Read:** The BR fraud rate and gross loss both fell sharply after the control was deployed, consistent with the mitigation working. Because this is a before/after comparison on a single market (no control group), the change is associated with, but not proven to be caused by, the mitigation.

## 5. Dashboard

![Monitoring dashboard](dashboard.png)

---

_All figures generated from seeded synthetic data. No real platform data is used._
