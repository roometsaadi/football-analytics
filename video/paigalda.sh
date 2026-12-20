#!/bin/bash
# Paigaldab video-katse tööriistad kausta ~/jalgpall-video. Võib uuesti käivitada.
# SAM 3 allalaadimine: bash paigalda.sh sam   (enne: ~/jalgpall-video/venv/bin/hf auth login)
set -euo pipefail
B="$HOME/jalgpall-video"; mkdir -p "$B"; cd "$B"
if [ "${1:-}" = sam ]; then
  ./venv/bin/python - <<'PY'
from transformers import Sam3TrackerVideoModel,Sam3TrackerVideoProcessor
Sam3TrackerVideoProcessor.from_pretrained("facebook/sam3");Sam3TrackerVideoModel.from_pretrained("facebook/sam3");print("SAM 3 on alla laaditud")
PY
  exit 0
fi
command -v git >/dev/null || { echo "Puudub git: käivita xcode-select --install"; exit 1; }
command -v ffmpeg >/dev/null || { echo "Puudub ffmpeg: brew install ffmpeg"; exit 1; }
PY=""; for p in python3.12 python3.13 python3.11 python3; do command -v $p >/dev/null && $p -c 'import sys;sys.exit(sys.version_info<(3,11))' && PY=$p && break; done
[ -n "$PY" ] || { echo "Vaja on Python 3.11 või uuemat: brew install python@3.12"; exit 1; }
[ -d venv ] || $PY -m venv venv
./venv/bin/pip install -q --upgrade pip
# PnLCalibi enda requirements.txt sisaldab NVIDIA pakette ja Macis ei paigaldu
./venv/bin/pip install -q torch torchvision transformers accelerate opencv-python scipy shapely lsq-ellipse sympy pyyaml tqdm pillow numpy matplotlib
[ -d PnLCalib ] || git clone -q https://github.com/mguti97/PnLCalib.git
git -C PnLCalib checkout -q 42088864170f75ea02e76d20e9a9a1db59edb3e3
sha(){ if command -v shasum >/dev/null; then shasum -a 256 "$1"; else sha256sum "$1"; fi | cut -d' ' -f1; }
get(){ [ -f "PnLCalib/$1" ] && [ "$(sha PnLCalib/$1)" = "$2" ] && return; curl -fL --retry 3 -o "PnLCalib/$1" "https://github.com/mguti97/PnLCalib/releases/download/v1.0.0/$1"; [ "$(sha PnLCalib/$1)" = "$2" ] || { echo "$1 kontrollsumma ei klapi"; exit 1; }; }
get SV_kp 7ea78fa76aaf94976a8eca428d6e3c59697a93430cba1a4603e20284b61f5113
get SV_lines d72f4ed71734a2e3df9fa084f666e9b8adaef21bf69bac8952d6d3f970ff7455
./venv/bin/pip freeze > paigaldatud-versioonid.txt
./venv/bin/python -c "import torch,transformers,cv2;from transformers import Sam3TrackerVideoModel;print('OK torch',torch.__version__,'transformers',transformers.__version__,'opencv',cv2.__version__,'Maci graafika (MPS):',torch.backends.mps.is_available())"
echo "Järgmiseks: $B/venv/bin/hf auth login   ja siis: bash paigalda.sh sam"
