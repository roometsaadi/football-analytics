#!/usr/bin/env bash
# Ehita kõik nullist: andmed alla -> puhastus -> füüsilised näitajad -> DuckDB.
set -euo pipefail
cd "$(dirname "$0")/.."
python scripts/download_data.py
python pipeline/step1_load.py
python pipeline/step2_events_tracking.py
python pipeline/step3_physical.py
python pipeline/step4_duckdb.py
python pipeline/sb_load.py          # StatsBomb 2022 MM finaal -> report.* (lisab samasse andmebaasi)
python report/match_report.py       # matširaport -> reports/
echo "Valmis: football.duckdb"
