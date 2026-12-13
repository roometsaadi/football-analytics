"""
Faas 1, samm 1: laadi üks SkillCorneri mäng kloppyga sisse.

Mäng: Brisbane Roar 2–3 Adelaide United (A-League, id 1874553)
Andmed: SkillCorner Open Data (github.com/SkillCorner/opendata)

Käivitus:
    pip install kloppy polars pyarrow
    python step1_load_skillcorner.py
"""
import json
from pathlib import Path

import polars as pl
from kloppy import skillcorner

MATCH_ID = 1874553
DATA_DIR = Path(__file__).resolve().parents[1] / "data" / str(MATCH_ID)

# 1) Loe tracking + metaandmed sisse.
#    coordinates="kloppy" = tootjast sõltumatu koordinaatsüsteem (0..1),
#    sample_rate=1/10 jätab alles iga 10. kaadri (10 fps -> 1 kaader/sek), et oleks kiire.
dataset = skillcorner.load(
    meta_data=DATA_DIR / f"{MATCH_ID}_match.json",
    raw_data=DATA_DIR / f"{MATCH_ID}_tracking_extrapolated.jsonl",
    coordinates="kloppy",
    sample_rate=1 / 10,
    include_empty_frames=False,
)

meta = dataset.metadata
home, away = meta.teams
print(f"Mäng: {home.name} vs {away.name}")
print(f"Kaadreid (1/s): {len(dataset.records):,}")
print(f"Kaadrisagedus: {meta.frame_rate} fps")
print(f"Väljak: {meta.pitch_dimensions.pitch_length} x {meta.pitch_dimensions.pitch_width} m")
for p in meta.periods:
    print(f"  Poolaeg {p.id}: {p.start_timestamp} -> {p.end_timestamp}")
for team in meta.teams:
    print(f"\n{team.name} ({len(team.players)} mängijat):")
    for pl_ in team.players:
        print(f"  #{pl_.jersey_no:>2} {pl_.name:<28} {pl_.starting_position or ''}")

# 2) Tee sellest tabel (1 rida = 1 kaader, veerud = palli ja iga mängija x/y).
df = pl.from_pandas(dataset.to_df())
print(f"\nTabel: {df.height:,} rida x {df.width} veergu")
print(df.select(df.columns[:8]).head(5))

# 3) Salvesta Parquet-faili järgmiste sammude jaoks (DuckDB loeb seda otse).
out = DATA_DIR / f"{MATCH_ID}_tracking_1fps.parquet"
df.write_parquet(out)
print(f"\nSalvestatud: {out}")

# 4) Väravad match.json-ist (kontrolliks, et testküsimuse jaoks on andmed olemas)
raw_meta = json.loads((DATA_DIR / f"{MATCH_ID}_match.json").read_text())
print(f"\nLõppseis: {raw_meta['home_team_score']}–{raw_meta['away_team_score']}")
