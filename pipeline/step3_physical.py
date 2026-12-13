"""
Faas 1, samm 3: füüsilised näitajad trackingust (PlayerData/GPS asendaja).

Sisend:  data/<id>/clean/tracking_players.parquet, players.parquet (samm 2)
Väljund: data/<id>/clean/
  tracking_players.parquet   + veerud speed_ms (m/s) ja speed_kmh
  physical_summary.parquet   1 rida = 1 mängija terve mängu kohta
  physical_timeline.parquet  1 rida = 1 mängija × 15-min lõik (väsimuse jaoks)

Kiirustsoonid (levinud GPS-tootjate piirid, km/h):
  kõnd < 7 | sörk 7–15 | jooks 15–20 | kiire jooks (HSR) 20–25 | sprint > 25
Sprint = vähemalt 1 sekund järjest üle 25 km/h.

NB! Telepildi trackingus on ~40% asukohtadest hinnatud (is_detected=false).
Seetõttu näitame iga mängija juures ka, kui suur osa tema jooksust oli
päriselt nähtud. Hinnatud lõikudes on liikumine mudeli poolt "silutud",
mistõttu sprindid ja tippkiirused jäävad sealt pigem alla tegeliku.
"""
from pathlib import Path

import polars as pl

MATCH_ID = 1874553
CLEAN = Path(__file__).resolve().parents[1] / "data" / str(MATCH_ID) / "clean"
FPS = 10
DT = 1 / FPS
SMOOTH = 5            # silumisaken kaadrites (0,5 s) – tracking on mürane
MAX_SPEED_MS = 12.0   # üle 43 km/h = andmeviga, mitte inimene
SPRINT_KMH = 25
SPRINT_MIN_FRAMES = 10  # 1 s

ZONES = [  # (nimi, alates km/h, kuni km/h)
    ("walk", 0, 7), ("jog", 7, 15), ("run", 15, 20), ("hsr", 20, 25), ("sprint", 25, 999),
]

tp = pl.read_parquet(CLEAN / "tracking_players.parquet")
players = pl.read_parquet(CLEAN / "players.parquet")

# ------------------------------------------------ 1) kiirus iga kaadri kohta
tp = (
    tp.sort("player_id", "frame")
    .with_columns(
        # uus "lõik" algab, kui kaader vahele jäi (kordus, lähivõte, vahetus)
        ((pl.col("frame").diff().over("player_id") != 1)
         .fill_null(True).cum_sum().over("player_id")).alias("segment")
    )
    .with_columns(
        # silume asukohad lõigu sees, et müra ei muutuks olematuks jooksuks
        pl.col("x").rolling_mean(SMOOTH, center=True, min_samples=1)
          .over("player_id", "segment").alias("xs"),
        pl.col("y").rolling_mean(SMOOTH, center=True, min_samples=1)
          .over("player_id", "segment").alias("ys"),
    )
    .with_columns(
        ((pl.col("xs").diff() ** 2 + pl.col("ys").diff() ** 2).sqrt()
         .over("player_id", "segment")).alias("step_m")
    )
    .with_columns(
        pl.when(pl.col("step_m") / DT > MAX_SPEED_MS).then(None)
          .otherwise(pl.col("step_m")).alias("step_m")
    )
    .with_columns((pl.col("step_m") / DT).alias("speed_ms"))
    .with_columns((pl.col("speed_ms") * 3.6).alias("speed_kmh"))
)

zone_expr = pl.lit(None, dtype=pl.Utf8)
for name, lo, hi in reversed(ZONES):
    zone_expr = pl.when((pl.col("speed_kmh") >= lo) & (pl.col("speed_kmh") < hi)) \
                  .then(pl.lit(name)).otherwise(zone_expr)
tp = tp.with_columns(zone_expr.alias("speed_zone"))

# ------------------------------------------------ 2) sprindid
# Sprindi-kaadrite järjestikused jadad; arvestame need, mis kestavad >= 1 s.
sprints = (
    tp.with_columns((pl.col("speed_kmh") > SPRINT_KMH).fill_null(False).alias("is_spr"))
    .with_columns(
        (pl.col("is_spr") != pl.col("is_spr").shift(1)).fill_null(True)
        .cum_sum().over("player_id", "segment").alias("run_id")
    )
    .filter(pl.col("is_spr"))
    .group_by("player_id", "segment", "run_id")
    .agg(pl.len().alias("frames"), pl.col("step_m").sum().alias("dist_m"),
         pl.col("speed_kmh").max().alias("max_kmh"),
         pl.col("is_detected").mean().alias("detected_share"))
    .filter(pl.col("frames") >= SPRINT_MIN_FRAMES)
)

# ------------------------------------------------ 3) kokkuvõte mängija kohta
summary = (
    tp.group_by("player_id")
    .agg(
        (pl.len() * DT / 60).alias("minutes_tracked"),
        (pl.col("step_m").sum() / 1000).alias("distance_km"),
        *[pl.col("step_m").filter(pl.col("speed_zone") == z).sum().alias(f"{z}_m")
          for z, _, _ in ZONES],
        pl.col("speed_kmh").quantile(0.995).alias("top_speed_kmh"),  # 99,5% – tipp ilma üksikute veahüpeteta
        (pl.col("step_m").filter(pl.col("is_detected")).sum()
         / pl.col("step_m").sum()).alias("distance_detected_share"),
    )
    .join(sprints.group_by("player_id").agg(pl.len().alias("sprints")),
          on="player_id", how="left")
    .with_columns(
        pl.col("sprints").fill_null(0),
        (pl.col("distance_km") * 1000 / pl.col("minutes_tracked")).alias("m_per_min"),
    )
    .join(players.select("player_id", "name", "team_name", "position", "jersey_no"),
          on="player_id")
    .sort("team_name", "distance_km", descending=[False, True])
)

# ------------------------------------------------ 4) 15-min ajarida (väsimus)
timeline = (
    tp.with_columns(
        # mänguminut: 2. poolaeg algab 45-st, et lõigud oleksid võrreldavad
        (pl.when(pl.col("period") == 1).then(pl.col("t_sec") / 60)
           .otherwise(45 + (pl.col("t_sec") - pl.col("t_sec").filter(pl.col("period") == 2).min()) / 60)
        ).alias("match_minute")
    )
    .with_columns(((pl.col("match_minute") // 15) * 15).cast(pl.Int32).alias("bin_start"))
    .with_columns(pl.col("bin_start").clip(upper_bound=75))  # lisaaeg läheb viimasesse lõiku
    .group_by("player_id", "bin_start")
    .agg(
        (pl.len() * DT / 60).alias("minutes"),
        pl.col("step_m").sum().alias("distance_m"),
        pl.col("step_m").filter(pl.col("speed_kmh") >= 20).sum().alias("hi_m"),  # HSR + sprint
    )
    .with_columns(
        (pl.col("distance_m") / pl.col("minutes")).alias("m_per_min"),
        (pl.col("hi_m") / pl.col("minutes")).alias("hi_m_per_min"),
    )
    .join(players.select("player_id", "name", "team_name"), on="player_id")
    .sort("player_id", "bin_start")
)

# ------------------------------------------------ salvesta
tp.drop("xs", "ys", "segment").write_parquet(CLEAN / "tracking_players.parquet")
summary.write_parquet(CLEAN / "physical_summary.parquet")
timeline.write_parquet(CLEAN / "physical_timeline.parquet")
sprints.write_parquet(CLEAN / "sprints.parquet")

# ------------------------------------------------ väljatrükk
pl.Config.set_tbl_rows(40); pl.Config.set_tbl_width_chars(160); pl.Config.set_fmt_str_lengths(20)
print(summary.select(
    "team_name", "name", "position", pl.col("minutes_tracked").round(0).alias("min"),
    pl.col("distance_km").round(2).alias("km"), pl.col("m_per_min").round(0).alias("m/min"),
    (pl.col("hsr_m") + pl.col("sprint_m")).round(0).alias("HI_m(>20)"),
    "sprints", pl.col("top_speed_kmh").round(1).alias("top_kmh"),
    (pl.col("distance_detected_share") * 100).round(0).alias("nähtud_%"),
))

team_tl = (timeline.join(players.select("player_id", "position"), on="player_id")
           .filter(pl.col("position") != "GK")
           .group_by("team_name", "bin_start")
           .agg(pl.col("m_per_min").mean().round(0).alias("m/min"),
                pl.col("hi_m_per_min").mean().round(1).alias("HI_m/min"))
           .sort("team_name", "bin_start"))
print("\nVäljakumängijate keskmine intensiivsus 15-min lõikudes:")
print(team_tl)
