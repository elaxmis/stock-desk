#!/bin/bash
# Pipeline: prices -> analysis -> SEC filings -> dashboard. Never sends alerts, never places orders.
set -e
cd "$(dirname "$0")"
PY=${PYTHON:-python}
$PY s1_universe.py
$PY s2_analyze.py
$PY recovery.py || true   # watch table only; a failure never stops the run
$PY s_edgar.py || true
$PY s3_dashboard.py
