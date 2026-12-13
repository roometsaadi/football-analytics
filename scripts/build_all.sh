#!/usr/bin/env bash
# Ehita kõik nullist: andmed alla -> puhastus -> füüsilised näitajad -> DuckDB.
set -euo pipefail
cd "$(dirname "$0")/.."
python scripts/download_data.py
python pipeline/step1_load.py
python pipeline/step2_events_tracking.py
python pipeline/step3_physical.py
python pipeline/step4_duckdb.py
echo "Valmis: football.duckdb"
