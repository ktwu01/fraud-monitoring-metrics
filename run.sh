#!/usr/bin/env bash
# Run the full fraud monitoring pipeline end to end.
#
# Uses the shared venv python if present, otherwise falls back to python3
# (install deps first with: pip install -r requirements.txt).
set -euo pipefail

cd "$(dirname "$0")"

SHARED_PY="/Users/kw35262/Documents/dev/tiktok-antifraud-demos/.venv-shared/bin/python"
if [ -x "$SHARED_PY" ]; then
  PY="$SHARED_PY"
else
  PY="python3"
fi

echo "Using interpreter: $PY"
echo

echo "[1/6] Generating synthetic fraud signals..."
"$PY" src/generate_data.py

echo
echo "[2/6] Building sqlite KPI metric layer..."
"$PY" src/build_metrics.py

echo
echo "[3/6] Running monitoring and alerting simulation..."
"$PY" src/run_alerts.py

echo
echo "[4/6] Running before/after intervention analysis..."
"$PY" src/intervention.py

echo
echo "[5/6] Generating stakeholder report and dashboard..."
"$PY" src/make_report.py

echo
echo "[6/6] Writing RESULTS.md headline numbers..."
"$PY" src/make_results.py

echo
echo "Done. Committed-ready outputs in outputs/:"
echo "  outputs/kpi_daily.csv"
echo "  outputs/kpi_weekly.csv"
echo "  outputs/alerts.csv"
echo "  outputs/intervention_analysis.csv"
echo "  outputs/dashboard.png"
echo "  outputs/weekly_report.md"
