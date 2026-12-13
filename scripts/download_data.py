"""
Laadi SkillCorner Open Data mängu failid alla kausta data/<match_id>/.

Tracking-fail on GitHubis Git LFS-is, seega tavaline raw-link annab ainult
133-baidise viite. media.githubusercontent.com annab päris faili.

Kasutus:  python scripts/download_data.py            (vaikimisi 1874553)
          python scripts/download_data.py 2016236
"""
import sys
import urllib.request
from pathlib import Path

MATCH_ID = sys.argv[1] if len(sys.argv) > 1 else "1874553"
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / MATCH_ID
OUT.mkdir(parents=True, exist_ok=True)

RAW = "https://raw.githubusercontent.com/SkillCorner/opendata/master/data/matches"
LFS = "https://media.githubusercontent.com/media/SkillCorner/opendata/master/data/matches"
FILES = ["match.json", "dynamic_events.csv", "phases_of_play.csv", "tracking_extrapolated.jsonl"]

for name in FILES:
    path = f"{MATCH_ID}/{MATCH_ID}_{name}"
    dest = OUT / f"{MATCH_ID}_{name}"
    if dest.exists() and dest.stat().st_size > 1000:
        print(f"olemas: {dest.name}")
        continue
    print(f"laen:   {dest.name} ...", flush=True)
    urllib.request.urlretrieve(f"{RAW}/{path}", dest)
    if dest.read_bytes()[:40].startswith(b"version https://git-lfs"):
        urllib.request.urlretrieve(f"{LFS}/{path}", dest)  # päris fail LFS-ist
    size = dest.stat().st_size
    if size < 1000:
        sys.exit(f"VIGA: {dest.name} on ainult {size} baiti (LFS-viide?)")
    print(f"        {size / 1e6:.1f} MB")
print(f"\nValmis: {OUT}")
