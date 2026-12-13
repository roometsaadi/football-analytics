"""
Faas 1, samm 2: loe Dynamic Events sisse ja seo trackinguga.

Väljund (Parquet, iga tabel eraldi failis -> samm 4 laeb need DuckDB-sse):
  players.parquet          mängijad ja meeskonnad (match.json)
  tracking_players.parquet 1 rida = 1 mängija 1 kaadris (10 fps), koos is_detected
  tracking_ball.parquet    1 rida = pall 1 kaadris
  events.parquet           SkillCorner Dynamic Events (kõik 322 veergu)

Koordinaadid: meetrid, nullpunkt väljaku keskel, x = pikkus (-52.5..52.5),
y = laius (-34..34). Nii on SkillCorneril endal ja see on jalgpallimõõdikute
jaoks kõige loomulikum (kaugused otse meetrites).

Miks mitte kloppy trackingu jaoks? Kloppy 3.19 ei säilita SkillCorneri
`is_detected` lippu, aga meile on oluline teada, kas asukoht on nähtud või hinnatud.
"""
import json
from pathlib import Path

import polars as pl

MATCH_ID = 1874553
DATA_DIR = Path(__file__).resolve().parents[1] / "data" / str(MATCH_ID)
OUT_DIR = DATA_DIR / "clean"
OUT_DIR.mkdir(exist_ok=True)


def ts_to_seconds(ts: str | None) -> float | None:
    """'01:02:03.40' -> 3723.4"""
    if ts is None:
        return None
    h, m, s = ts.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


# ---------------------------------------------------------------- mängijad
meta = json.loads((DATA_DIR / f"{MATCH_ID}_match.json").read_text())
teams = {
    meta["home_team"]["id"]: ("home", meta["home_team"]["short_name"]),
    meta["away_team"]["id"]: ("away", meta["away_team"]["short_name"]),
}
players = pl.DataFrame(
    [
        {
            "match_id": MATCH_ID,
            "player_id": p["id"],
            "team_id": p["team_id"],
            "team_side": teams[p["team_id"]][0],
            "team_name": teams[p["team_id"]][1],
            "name": p["short_name"],
            "jersey_no": p["number"],
            "position": p["player_role"]["acronym"],
            "position_group": p["player_role"]["position_group"],
            "minutes_played": p["playing_time"]["total"]["minutes_played"]
            if p["playing_time"]["total"]
            else 0.0,
        }
        for p in meta["players"]
    ]
)

# ---------------------------------------------------------------- tracking
player_rows, ball_rows = [], []
with open(DATA_DIR / f"{MATCH_ID}_tracking_extrapolated.jsonl") as f:
    for line in f:
        r = json.loads(line)
        if r["period"] is None or not r["player_data"]:
            continue  # enne avavilet / kordused / lähivõtted -> andmeid pole
        t = ts_to_seconds(r["timestamp"])
        b = r["ball_data"]
        ball_rows.append(
            (r["frame"], r["period"], t, b["x"], b["y"], b["z"], b["is_detected"],
             r["possession"]["group"], r["possession"]["player_id"])
        )
        for p in r["player_data"]:
            player_rows.append(
                (r["frame"], r["period"], t, p["player_id"], p["x"], p["y"], p["is_detected"])
            )

tracking_players = pl.DataFrame(
    player_rows,
    schema=["frame", "period", "t_sec", "player_id", "x", "y", "is_detected"],
    orient="row",
).join(players.select("player_id", "team_id"), on="player_id", how="left")
tracking_players = tracking_players.with_columns(pl.lit(MATCH_ID).alias("match_id"))

tracking_ball = pl.DataFrame(
    ball_rows,
    schema=["frame", "period", "t_sec", "x", "y", "z", "is_detected",
            "possession_group", "possession_player_id"],
    orient="row",
).with_columns(pl.lit(MATCH_ID).alias("match_id"))

# ---------------------------------------------------------------- sündmused
events = pl.read_csv(
    DATA_DIR / f"{MATCH_ID}_dynamic_events.csv", infer_schema_length=10_000
)

# NB! SkillCorner peegeldab sündmuste koordinaadid nii, et ründav meeskond
# ründab ALATI vasakult paremale. Tracking on aga "päris" väljakul.
# Lisame sündmustele trackinguga samas süsteemis koordinaadid (*_pitch),
# muidu ei saa neid kokku panna.
flip = pl.when(pl.col("attacking_side") == "right_to_left").then(-1.0).otherwise(1.0)
events = events.with_columns(
    (pl.col("x_start") * flip).alias("x_start_pitch"),
    (pl.col("y_start") * flip).alias("y_start_pitch"),
    (pl.col("x_end") * flip).alias("x_end_pitch"),
    (pl.col("y_end") * flip).alias("y_end_pitch"),
)

# ---------------------------------------------------------------- kontrollid
unknown_ids = tracking_players.filter(pl.col("team_id").is_null())["player_id"].unique()
assert len(unknown_ids) == 0, f"Trackingus on tundmatuid mängijaid: {unknown_ids}"

ev_frames = set(events["frame_start"].to_list())
tr_frames = set(tracking_ball["frame"].to_list())
missing = len(ev_frames - tr_frames)

# Kas sündmuse x/y klapib sama mängija trackingu asukohaga samal kaadril?
check = (
    events.filter(pl.col("event_type") == "player_possession")
    .select("event_id", "player_id", "frame_start", "x_start_pitch", "y_start_pitch")
    .join(tracking_players, left_on=["player_id", "frame_start"],
          right_on=["player_id", "frame"], how="inner")
    .with_columns(((pl.col("x_start_pitch") - pl.col("x")) ** 2
                   + (pl.col("y_start_pitch") - pl.col("y")) ** 2).sqrt().alias("diff_m"))
)

print(f"Mängijaid: {players.height}")
print(f"Tracking: {tracking_ball.height:,} kaadrit, {tracking_players.height:,} mängija-punkti")
print(f"Sündmusi: {events.height:,}")
print(f"Sündmuste algkaadreid, mida trackingus pole: {missing} / {len(ev_frames)}")
print(f"Sündmuse vs trackingu asukoha erinevus (mediaan): {check['diff_m'].median():.2f} m "
      f"({check.height} pallivaldamist kontrollitud)")

# ---------------------------------------------------------------- salvesta
players.write_parquet(OUT_DIR / "players.parquet")
tracking_players.write_parquet(OUT_DIR / "tracking_players.parquet")
tracking_ball.write_parquet(OUT_DIR / "tracking_ball.parquet")
events.write_parquet(OUT_DIR / "events.parquet")
print(f"\nSalvestatud kausta {OUT_DIR}")

# ---------------------------------------------------------------- näide: väravad
# Värav = pallivaldamine, mis lõppes löögiga ja viis väravani.
goals = (
    events.filter(
        (pl.col("event_type") == "player_possession")
        & (pl.col("end_type") == "shot")
        & (pl.col("lead_to_goal") == True)  # noqa: E712
    )
    .sort("frame_end")
    # Kordusvise (nt löök -> tõrje -> löök) annab ühe rünnaku sees mitu
    # "lead_to_goal" lööki. Värav on rünnaku (phase_index) viimane löök.
    .group_by("phase_index", maintain_order=True).last()
    .select("event_id", "phase_index", "period", "minute_start", "second_start",
            "frame_end", "team_id", "team_shortname", "player_id", "player_name",
            "team_score", "opponent_team_score", "team_in_possession_phase_type")
)
print("\nVäravad (löögi hetk):")
print(goals.select("minute_start", "second_start", "team_shortname", "player_name",
                   "team_in_possession_phase_type", "frame_end"))

# Seos trackinguga: kus olid kõik mängijad löögi hetkel?
print("\nLöögi hetk trackingus:")
for g in goals.iter_rows(named=True):
    snap = tracking_players.filter(pl.col("frame") == g["frame_end"])
    shooter = snap.filter(pl.col("player_id") == g["player_id"])
    defenders = snap.filter(pl.col("team_id") != g["team_id"])
    if shooter.is_empty():
        print(f"  {g['minute_start']}' {g['player_name']}: löögi kaadrit trackingus pole")
        continue
    sx, sy = shooter["x"][0], shooter["y"][0]
    # NB: sorteeri PÄRAST joini - Polarsi join ei säilita järjekorda.
    nearest = (
        defenders.with_columns(
            ((pl.col("x") - sx) ** 2 + (pl.col("y") - sy) ** 2).sqrt().alias("dist"))
        .join(players.select("player_id", "name"), on="player_id")
        .sort("dist")
    )
    within10 = nearest.filter(pl.col("dist") <= 10).height
    print(
        f"  {g['minute_start']:>2}' {g['team_shortname']:<16} {g['player_name']:<14} "
        f"lähim kaitsja {nearest['name'][0]} {nearest['dist'][0]:.1f} m, "
        f"10 m sees {within10} kaitsjat "
        f"| pildil {snap['is_detected'].sum()}/22 mängijat"
    )
