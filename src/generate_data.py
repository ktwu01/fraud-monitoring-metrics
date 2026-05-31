"""Generate seeded synthetic daily fraud signals across markets.

All data is synthetic (NumPy seeded). No real user/payment data is involved.

Produces a daily, per-market signal table spanning ~180 days containing:
  - transactions  : daily transaction volume (denominator for rates)
  - fraud_cases   : confirmed fraud cases
  - gross_loss_usd: monetary loss from fraud (USD)
  - detection_rate: share of fraud caught by controls (0..1)
  - fp_rate       : false-positive rate of controls (0..1)
  - chargebacks   : chargeback count

Two scripted events are injected for the analysis layers downstream:
  - INCIDENT: a multi-day fraud spike in one market (drives alerting + latency).
  - MITIGATION: a control deployed after detection that dampens the fraud rate
    in the affected market (drives before/after intervention analysis).

The script writes outputs/signals.csv and the event metadata to data/events.json
so the rest of the pipeline shares a single source of truth.
"""
from __future__ import annotations

import json
import os
from datetime import date, timedelta

import numpy as np
import pandas as pd

SEED = 42
N_DAYS = 180
START = date(2025, 11, 1)

MARKETS = ["US", "BR", "ID", "GB", "MX"]

# Per-market baseline behaviour (transactions/day, baseline fraud rate per 1k txns).
MARKET_BASELINE = {
    "US": {"txns": 220_000, "fraud_per_1k": 0.85, "avg_loss": 140.0},
    "BR": {"txns": 130_000, "fraud_per_1k": 1.40, "avg_loss": 95.0},
    "ID": {"txns": 160_000, "fraud_per_1k": 1.10, "avg_loss": 60.0},
    "GB": {"txns": 90_000, "fraud_per_1k": 0.70, "avg_loss": 165.0},
    "MX": {"txns": 110_000, "fraud_per_1k": 1.25, "avg_loss": 80.0},
}

# Injected incident: a fraud spike concentrated in one market.
INCIDENT_MARKET = "BR"
INCIDENT_START_OFFSET = 95   # day index from START
INCIDENT_LENGTH = 8          # days
INCIDENT_MULTIPLIER = 3.6    # fraud-rate multiplier at peak

# Mitigation deployed after the incident is detected.
MITIGATION_OFFSET = 110         # day index from START (control goes live)
MITIGATION_FRAUD_FACTOR = 0.55  # residual fraud rate in affected market post-fix
MITIGATION_RAMP_DAYS = 5        # days for the control to reach full effect

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(REPO_ROOT, "outputs")
DATA_DIR = os.path.join(REPO_ROOT, "data")


def _weekly_seasonality(day_index: int) -> float:
    """Mild weekly cycle: fraud a touch higher on weekends."""
    dow = (START + timedelta(days=day_index)).weekday()  # 0 = Mon
    return 1.0 + (0.10 if dow >= 5 else 0.0)


def generate() -> pd.DataFrame:
    rng = np.random.default_rng(SEED)
    rows = []

    for m in MARKETS:
        base = MARKET_BASELINE[m]
        for d in range(N_DAYS):
            the_date = START + timedelta(days=d)

            # Transaction volume: baseline with slow growth + weekly cycle + noise.
            growth = 1.0 + 0.0008 * d
            txns = base["txns"] * growth * _weekly_seasonality(d)
            txns *= rng.normal(1.0, 0.04)
            txns = max(int(txns), 1)

            # Baseline fraud rate per 1k transactions, with noise.
            fraud_per_1k = base["fraud_per_1k"] * rng.normal(1.0, 0.10)

            # Inject incident spike for the affected market.
            if m == INCIDENT_MARKET:
                if INCIDENT_START_OFFSET <= d < INCIDENT_START_OFFSET + INCIDENT_LENGTH:
                    # triangular ramp up then down across the incident window
                    pos = d - INCIDENT_START_OFFSET
                    half = INCIDENT_LENGTH / 2.0
                    shape = 1.0 - abs(pos - half) / half  # 0..1..0
                    fraud_per_1k *= 1.0 + (INCIDENT_MULTIPLIER - 1.0) * max(shape, 0.0)

                # Apply mitigation effect after deployment (with a ramp).
                if d >= MITIGATION_OFFSET:
                    ramp = min((d - MITIGATION_OFFSET + 1) / MITIGATION_RAMP_DAYS, 1.0)
                    factor = 1.0 - (1.0 - MITIGATION_FRAUD_FACTOR) * ramp
                    fraud_per_1k *= factor

            fraud_per_1k = max(fraud_per_1k, 0.05)
            fraud_cases = int(round(fraud_per_1k * txns / 1000.0))

            # Detection rate: controls catch most fraud; dips during the incident,
            # recovers and improves after mitigation.
            detection_rate = np.clip(rng.normal(0.82, 0.03), 0.5, 0.98)
            if m == INCIDENT_MARKET and INCIDENT_START_OFFSET <= d < INCIDENT_START_OFFSET + INCIDENT_LENGTH:
                detection_rate *= 0.80  # controls overwhelmed during incident
            if m == INCIDENT_MARKET and d >= MITIGATION_OFFSET:
                detection_rate = min(detection_rate * 1.06, 0.98)
            detection_rate = float(np.clip(detection_rate, 0.4, 0.99))

            # False-positive rate: small, ticks up slightly when controls tighten.
            fp_rate = float(np.clip(rng.normal(0.018, 0.004), 0.005, 0.06))
            if m == INCIDENT_MARKET and d >= MITIGATION_OFFSET:
                fp_rate = min(fp_rate * 1.15, 0.06)  # tighter rules -> a few more FPs

            # Chargebacks: roughly tied to undetected fraud.
            undetected = fraud_cases * (1.0 - detection_rate)
            chargebacks = int(round(max(undetected * rng.normal(0.6, 0.1), 0)))

            gross_loss = float(fraud_cases * base["avg_loss"] * rng.normal(1.0, 0.08))

            rows.append(
                {
                    "date": the_date.isoformat(),
                    "market": m,
                    "transactions": txns,
                    "fraud_cases": fraud_cases,
                    "gross_loss_usd": round(gross_loss, 2),
                    "detection_rate": round(detection_rate, 4),
                    "fp_rate": round(fp_rate, 4),
                    "chargebacks": chargebacks,
                }
            )

    df = pd.DataFrame(rows).sort_values(["date", "market"]).reset_index(drop=True)
    return df


def event_config() -> dict:
    return {
        "seed": SEED,
        "n_days": N_DAYS,
        "start_date": START.isoformat(),
        "markets": MARKETS,
        "incident": {
            "market": INCIDENT_MARKET,
            "start_date": (START + timedelta(days=INCIDENT_START_OFFSET)).isoformat(),
            "end_date": (START + timedelta(days=INCIDENT_START_OFFSET + INCIDENT_LENGTH - 1)).isoformat(),
            "length_days": INCIDENT_LENGTH,
            "peak_multiplier": INCIDENT_MULTIPLIER,
        },
        "mitigation": {
            "market": INCIDENT_MARKET,
            "deploy_date": (START + timedelta(days=MITIGATION_OFFSET)).isoformat(),
            "ramp_days": MITIGATION_RAMP_DAYS,
            "target_fraud_factor": MITIGATION_FRAUD_FACTOR,
        },
    }


def main() -> None:
    os.makedirs(OUT_DIR, exist_ok=True)
    os.makedirs(DATA_DIR, exist_ok=True)

    df = generate()
    signals_path = os.path.join(OUT_DIR, "signals.csv")
    df.to_csv(signals_path, index=False)

    cfg = event_config()
    cfg_path = os.path.join(DATA_DIR, "events.json")
    with open(cfg_path, "w") as f:
        json.dump(cfg, f, indent=2)

    print(f"Wrote {len(df):,} rows to {signals_path}")
    print(f"Wrote event config to {cfg_path}")
    print(json.dumps(cfg["incident"], indent=2))
    print(json.dumps(cfg["mitigation"], indent=2))


if __name__ == "__main__":
    main()
