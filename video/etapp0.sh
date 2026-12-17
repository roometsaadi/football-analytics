#!/bin/bash
# Etapp 0: kordab Correa 30:05 jooksu mõõtmist puhtas kaustas, otsast lõpuni.
# Kasutus: bash video/etapp0.sh [töökaust] [cpu|mps]
# Väljund: <töökaust>/spd.json (käsitsi variant) ja spd_h.json (automaatne variant).
# Töökaust on repo-väline (vaikimisi ~/jalgpall-video/work/etapp0-<aeg>), et kaadrid ei satuks Giti.
set -euo pipefail
B="$HOME/jalgpall-video"; KOOD="$(cd "$(dirname "$0")" && pwd)"
W="${1:-$B/work/etapp0-$(date +%Y%m%d-%H%M%S)}"; DEV="${2:-mps}"
KLIPP="$HOME/Desktop/paide-klipid/correa_3005.mp4"
PY="$B/venv/bin/python"; export PATH="$B/bin:$PATH"
mkdir -p "$W/f"; cp "$KOOD"/*.py "$W/"; cd "$W"
ffmpeg -v error -y -ss 4.3 -i "$KLIPP" -t 6.4 f/%03d.png
[ "$(ls f | wc -l | tr -d ' ')" = 192 ] || { echo "Ootasin 192 kaadrit"; exit 1; }
(cd "$B/PnLCalib" && "$PY" "$W/pnl_test.py" "$W/f" "$W/pnl.pkl" 6 "$DEV") 2>&1 | grep -v -i warning
"$PY" cam.py > cam.log      # käsitsi väljakupunktid -> key.pkl
"$PY" ba.py  > ba.log       # käsitsi variant -> all.pkl
"$PY" trk.py > trk.log      # mängija särgi värvi järgi -> pts.pkl (kasutab all.pkl otsinguala jaoks)
"$PY" hybrid.py | tee hybrid.log   # automaatne variant -> hyb.pkl
"$PY" spd.py > spd.log
"$PY" spd_h.py > spd_h.log
echo "Valmis: $W"
