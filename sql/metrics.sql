-- Fraud KPI metric layer (sqlite).
-- Source table `signals` is loaded by src/build_metrics.py from outputs/signals.csv.
-- Columns: date TEXT, market TEXT, transactions INT, fraud_cases INT,
--          gross_loss_usd REAL, detection_rate REAL, fp_rate REAL, chargebacks INT.
--
-- Builds:
--   kpi_daily_market : per-day, per-market rollup (used by alerting + intervention).
--   kpi_daily        : per-day, all-market rollup + trailing 7-day rolling mean/std
--                      (current day excluded) + 3-sigma anomaly flags. A flag is
--                      only allowed once the trailing window has at least
--                      MIN_BASELINE_DAYS (5) observations, so the first days of
--                      the series cannot raise spurious "anomalies" off a 1-2 day
--                      baseline (monitoring warm-up suppression).
--   kpi_weekly       : per-calendar-week rollup (sqlite %W weeks, Monday-based,
--                      NOT strict ISO-8601 weeks) with week-over-week deltas and
--                      a partial-week flag for buckets with fewer than 7 days.

------------------------------------------------------------------------
-- 1. Per-day, per-market base rollup
------------------------------------------------------------------------
DROP TABLE IF EXISTS kpi_daily_market;
CREATE TABLE kpi_daily_market AS
SELECT
    date,
    market,
    SUM(transactions)                                   AS transactions,
    SUM(fraud_cases)                                    AS fraud_cases,
    ROUND(SUM(gross_loss_usd), 2)                       AS gross_loss_usd,
    SUM(chargebacks)                                    AS chargebacks,
    ROUND(SUM(detection_rate * fraud_cases) /
          NULLIF(SUM(fraud_cases), 0), 4)               AS detection_rate,
    ROUND(SUM(fp_rate * transactions) /
          NULLIF(SUM(transactions), 0), 4)              AS fp_rate,
    ROUND(1000.0 * SUM(fraud_cases) /
          NULLIF(SUM(transactions), 0), 4)              AS fraud_rate_per_1k
FROM signals
GROUP BY date, market;

------------------------------------------------------------------------
-- 2. Per-day, all-market rollup
------------------------------------------------------------------------
DROP TABLE IF EXISTS kpi_daily_base;
CREATE TABLE kpi_daily_base AS
SELECT
    date,
    SUM(transactions)                                   AS transactions,
    SUM(fraud_cases)                                    AS fraud_cases,
    ROUND(SUM(gross_loss_usd), 2)                       AS gross_loss_usd,
    SUM(chargebacks)                                    AS chargebacks,
    ROUND(SUM(detection_rate * fraud_cases) /
          NULLIF(SUM(fraud_cases), 0), 4)               AS detection_rate,
    ROUND(SUM(fp_rate * transactions) /
          NULLIF(SUM(transactions), 0), 4)              AS fp_rate,
    ROUND(1000.0 * SUM(fraud_cases) /
          NULLIF(SUM(transactions), 0), 4)              AS fraud_rate_per_1k
FROM signals
GROUP BY date;

------------------------------------------------------------------------
-- 3. Daily KPIs with trailing 7-day rolling mean/std (current day excluded)
--    and 3-sigma anomaly flags on loss, cases, and fraud rate.
--    Rolling std uses the population/sample identity:
--      std = sqrt( E[x^2] - E[x]^2 ) over the trailing window, scaled to ddof=1.
------------------------------------------------------------------------
DROP TABLE IF EXISTS kpi_daily;
CREATE TABLE kpi_daily AS
WITH rolled AS (
    SELECT
        b.*,
        COUNT(*)              OVER w AS n_win,
        AVG(gross_loss_usd)   OVER w AS loss_mean,
        AVG(gross_loss_usd * gross_loss_usd) OVER w AS loss_sq_mean,
        AVG(fraud_cases)      OVER w AS cases_mean,
        AVG(fraud_cases * fraud_cases)       OVER w AS cases_sq_mean,
        AVG(fraud_rate_per_1k) OVER w AS rate_mean,
        AVG(fraud_rate_per_1k * fraud_rate_per_1k) OVER w AS rate_sq_mean
    FROM kpi_daily_base b
    WINDOW w AS (ORDER BY b.date ROWS BETWEEN 7 PRECEDING AND 1 PRECEDING)
),
stats AS (
    SELECT
        *,
        CASE WHEN n_win > 1
             THEN SQRT(MAX(loss_sq_mean - loss_mean * loss_mean, 0.0) * n_win / (n_win - 1))
             ELSE NULL END AS loss_std,
        CASE WHEN n_win > 1
             THEN SQRT(MAX(cases_sq_mean - cases_mean * cases_mean, 0.0) * n_win / (n_win - 1))
             ELSE NULL END AS cases_std,
        CASE WHEN n_win > 1
             THEN SQRT(MAX(rate_sq_mean - rate_mean * rate_mean, 0.0) * n_win / (n_win - 1))
             ELSE NULL END AS rate_std
    FROM rolled
)
SELECT
    date,
    transactions,
    fraud_cases,
    gross_loss_usd,
    chargebacks,
    detection_rate,
    fp_rate,
    fraud_rate_per_1k,
    ROUND(loss_mean, 2)   AS loss_roll_mean,
    ROUND(loss_std, 2)    AS loss_roll_std,
    ROUND(cases_mean, 2)  AS cases_roll_mean,
    ROUND(cases_std, 2)   AS cases_roll_std,
    ROUND(rate_mean, 4)   AS rate_roll_mean,
    ROUND(rate_std, 4)    AS rate_roll_std,
    ROUND(loss_mean  + 3 * loss_std, 2)  AS loss_threshold,
    ROUND(cases_mean + 3 * cases_std, 2) AS cases_threshold,
    ROUND(rate_mean  + 3 * rate_std, 4)  AS rate_threshold,
    -- Warm-up suppression: require at least 5 trailing observations before a
    -- 3-sigma flag is allowed, so the first days of the series do not produce
    -- spurious anomalies off a 1-2 day baseline.
    CASE WHEN n_win >= 5 AND loss_std IS NOT NULL AND gross_loss_usd > loss_mean + 3 * loss_std
         THEN 1 ELSE 0 END AS loss_anomaly,
    CASE WHEN n_win >= 5 AND cases_std IS NOT NULL AND fraud_cases > cases_mean + 3 * cases_std
         THEN 1 ELSE 0 END AS cases_anomaly,
    CASE WHEN n_win >= 5 AND rate_std IS NOT NULL AND fraud_rate_per_1k > rate_mean + 3 * rate_std
         THEN 1 ELSE 0 END AS rate_anomaly
FROM stats
ORDER BY date;

------------------------------------------------------------------------
-- 4. Weekly rollup with week-over-week deltas
------------------------------------------------------------------------
DROP TABLE IF EXISTS kpi_weekly;
CREATE TABLE kpi_weekly AS
WITH weekly AS (
    SELECT
        -- sqlite %W: week of year, Monday-based. This is NOT strict ISO-8601
        -- week numbering (the column was historically named iso_week; the name
        -- is kept for compatibility but the value is a %W calendar week).
        strftime('%Y-W%W', date)                        AS iso_week,
        MIN(date)                                       AS week_start,
        COUNT(DISTINCT date)                            AS days_in_week,
        SUM(transactions)                               AS transactions,
        SUM(fraud_cases)                                AS fraud_cases,
        ROUND(SUM(gross_loss_usd), 2)                   AS gross_loss_usd,
        SUM(chargebacks)                                AS chargebacks,
        ROUND(SUM(detection_rate * fraud_cases) /
              NULLIF(SUM(fraud_cases), 0), 4)           AS detection_rate,
        ROUND(SUM(fp_rate * transactions) /
              NULLIF(SUM(transactions), 0), 4)          AS fp_rate,
        ROUND(1000.0 * SUM(fraud_cases) /
              NULLIF(SUM(transactions), 0), 4)          AS fraud_rate_per_1k
    FROM signals
    GROUP BY iso_week
)
SELECT
    w.*,
    CASE WHEN days_in_week < 7 THEN 1 ELSE 0 END                 AS is_partial_week,
    ROUND(gross_loss_usd - LAG(gross_loss_usd) OVER o, 2)        AS loss_wow_abs,
    ROUND(100.0 * (gross_loss_usd - LAG(gross_loss_usd) OVER o) /
          NULLIF(LAG(gross_loss_usd) OVER o, 0), 1)              AS loss_wow_pct,
    fraud_cases - LAG(fraud_cases) OVER o                        AS cases_wow_abs,
    ROUND(100.0 * (fraud_cases - LAG(fraud_cases) OVER o) /
          NULLIF(LAG(fraud_cases) OVER o, 0), 1)                 AS cases_wow_pct,
    ROUND(fraud_rate_per_1k - LAG(fraud_rate_per_1k) OVER o, 4)  AS rate_wow_abs,
    ROUND(detection_rate - LAG(detection_rate) OVER o, 4)        AS detection_wow_abs
FROM weekly w
WINDOW o AS (ORDER BY week_start)
ORDER BY week_start;
