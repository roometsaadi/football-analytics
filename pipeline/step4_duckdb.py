"""
Faas 1, samm 4: kõik ühte DuckDB andmebaasi.

Ülesehitus (tootjast sõltumatu andmekiht):
  raw_skillcorner.*  tootja andmed muutmata kujul (kui SkillCorner muudab formaati,
                     muutub ainult see skeem ja vaated selle peal)
  main.*             meie oma mudel: matches, teams, players, tracking, possessions,
                     pressing, runs, phases, goals, füüsilised näitajad
                     -> AI-kiht (samm 5) räägib AINULT main-skeemiga

Kõik koordinaadid main-skeemis: meetrid, nullpunkt väljaku keskel,
x = pikkus (-52.5..52.5), y = laius (-34..34), "päris" väljaku suund (nagu trackingus).
Igal tabelil ja olulisel veerul on COMMENT -> LLM saab skeemi ise lugeda.
"""
import json
from pathlib import Path

import duckdb

MATCH_ID = 1874553
ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / str(MATCH_ID)
CLEAN = SRC / "clean"
DB_PATH = ROOT / "football.duckdb"

DB_PATH.unlink(missing_ok=True)
con = duckdb.connect(str(DB_PATH))
P = lambda name: f"'{(CLEAN / name).as_posix()}'"  # noqa: E731

# ------------------------------------------------------------ toorandmed
con.execute("CREATE SCHEMA raw_skillcorner")
con.execute(f"CREATE TABLE raw_skillcorner.dynamic_events AS SELECT * FROM read_parquet({P('events.parquet')})")
con.execute(f"""CREATE TABLE raw_skillcorner.phases_of_play AS
                SELECT * FROM read_csv_auto('{(SRC / f'{MATCH_ID}_phases_of_play.csv').as_posix()}')""")

# ------------------------------------------------------------ mäng, meeskonnad
meta = json.loads((SRC / f"{MATCH_ID}_match.json").read_text())
con.execute("""CREATE TABLE matches (
    match_id BIGINT, kickoff TIMESTAMP, competition VARCHAR,
    home_team_id BIGINT, away_team_id BIGINT, home_score INT, away_score INT,
    home_attacks_p1 VARCHAR, home_attacks_p2 VARCHAR, source VARCHAR)""")
con.execute("INSERT INTO matches VALUES (?,?,?,?,?,?,?,?,?,?)", [
    MATCH_ID, meta["date_time"].replace("Z", ""), meta["competition_edition"]["name"],
    meta["home_team"]["id"], meta["away_team"]["id"],
    meta["home_team_score"], meta["away_team_score"],
    meta["home_team_side"][0], meta["home_team_side"][1], "skillcorner_opendata",
])
con.execute("CREATE TABLE teams (team_id BIGINT, name VARCHAR, short_name VARCHAR, side VARCHAR)")
for side in ("home", "away"):
    t = meta[f"{side}_team"]
    con.execute("INSERT INTO teams VALUES (?,?,?,?)", [t["id"], t["name"], t["short_name"], side])

# ------------------------------------------------------------ eelmiste sammude tabelid
for tbl in ["players", "tracking_players", "tracking_ball",
            "physical_summary", "physical_timeline", "sprints"]:
    con.execute(f"CREATE TABLE {tbl} AS SELECT * FROM read_parquet({P(tbl + '.parquet')})")

# ------------------------------------------------------------ vaated sündmustele
# Ühine osa: aeg, meeskond, mängija, asukoht trackingu koordinaatides.
COMMON = """
    event_id, match_id, period, minute_start AS minute, second_start AS second,
    frame_start, frame_end, duration AS duration_s,
    team_id, player_id, player_name,
    x_start_pitch AS x_start, y_start_pitch AS y_start,
    x_end_pitch AS x_end, y_end_pitch AS y_end, third_start, channel_start,
    phase_index, team_in_possession_phase_type AS phase_type,
    game_state, team_score, opponent_team_score
"""
con.execute(f"""CREATE VIEW possessions AS SELECT {COMMON},
    end_type, pass_outcome, pass_distance, pass_direction,
    player_targeted_name AS pass_target_name,
    overall_pressure_start AS pressure_at_start,
    lead_to_shot, lead_to_goal,
    first_player_possession_in_team_possession AS first_in_team_possession,
    last_player_possession_in_team_possession AS last_in_team_possession
  FROM raw_skillcorner.dynamic_events WHERE event_type = 'player_possession'""")

con.execute(f"""CREATE VIEW pressing AS SELECT {COMMON},
    event_subtype AS press_type,
    player_in_possession_name AS pressed_player_name,
    pressing_chain_end_type
  FROM raw_skillcorner.dynamic_events WHERE event_type = 'on_ball_engagement'""")

con.execute(f"""CREATE VIEW runs AS SELECT {COMMON},
    event_subtype AS run_type,
    player_in_possession_name AS ball_carrier_name
  FROM raw_skillcorner.dynamic_events WHERE event_type = 'off_ball_run'""")

con.execute("""CREATE VIEW phases AS SELECT
    index AS phase_index, match_id, period, minute_start AS minute, second_start AS second,
    frame_start, frame_end, duration AS duration_s,
    team_in_possession_id AS team_id, team_in_possession_phase_type AS phase_type,
    team_out_of_possession_phase_type AS defending_phase_type,
    team_possession_lead_to_shot AS lead_to_shot, team_possession_lead_to_goal AS lead_to_goal,
    team_possession_loss_in_phase AS possession_lost,
    team_in_possession_width_start AS att_width_start, team_in_possession_length_start AS att_length_start,
    team_out_of_possession_width_start AS def_width_start, team_out_of_possession_length_start AS def_length_start,
    team_out_of_possession_width_end AS def_width_end, team_out_of_possession_length_end AS def_length_end
  FROM raw_skillcorner.phases_of_play""")

# Värav = rünnaku (phase_index) viimane löök, mis viis väravani.
con.execute("""CREATE VIEW goals AS
  WITH goal_shots AS (   -- 1) iga rünnaku viimane väravani viinud löök (kordusvise = 1 värav)
    SELECT * FROM possessions
    WHERE end_type = 'shot' AND lead_to_goal
    QUALIFY row_number() OVER (PARTITION BY phase_index ORDER BY frame_end DESC) = 1
  )
  SELECT g.event_id, g.match_id, g.period, g.minute, g.second,   -- 2) alles siis nummerdame
         g.frame_end AS shot_frame, g.phase_index, g.phase_type,
         g.team_id AS scoring_team_id, t1.short_name AS scoring_team,
         t2.team_id AS conceding_team_id, t2.short_name AS conceding_team,
         g.player_id AS scorer_id, g.player_name AS scorer,
         g.x_start, g.y_start,
         row_number() OVER (PARTITION BY g.team_id ORDER BY g.frame_end) AS goal_no_for_team,
         row_number() OVER (PARTITION BY t2.team_id ORDER BY g.frame_end) AS goal_no_conceded
  FROM goal_shots g
  JOIN teams t1 ON t1.team_id = g.team_id
  JOIN teams t2 ON t2.team_id <> g.team_id""")

# Hetktõmmis: kõik mängijad + pall ühel kaadril. Kasutus: SELECT * FROM snapshot(29381)
con.execute("""CREATE MACRO snapshot(f) AS TABLE
  SELECT tp.frame, tp.period, pl.team_name, pl.name, pl.position, pl.jersey_no,
         round(tp.x, 2) AS x, round(tp.y, 2) AS y, round(tp.speed_kmh, 1) AS speed_kmh,
         tp.is_detected, 'player' AS object
  FROM tracking_players tp JOIN players pl USING (player_id) WHERE tp.frame = f
  UNION ALL
  SELECT frame, period, NULL, 'ball', NULL, NULL, round(x, 2), round(y, 2), NULL, is_detected, 'ball'
  FROM tracking_ball WHERE frame = f""")

# ------------------------------------------------------------ kirjeldused (LLM-i jaoks)
COMMENTS = {
    "matches": "Mängud. home_attacks_p1/p2 = kodumeeskonna ründesuund poolajal (left_to_right = ründab +x poole).",
    "teams": "Meeskonnad.",
    "players": "Mängijad: positsioon (acronym), mänguminutid. player_id seob kõiki tabeleid.",
    "tracking_players": "Iga mängija asukoht 10x sekundis (frame). x,y meetrites, keskpunkt (0,0). "
                        "is_detected=false: mängija polnud telepildil, asukoht on mudeli hinnang. "
                        "speed_kmh silutud kiirus, speed_zone walk/jog/run/hsr/sprint.",
    "tracking_ball": "Palli asukoht 10x sekundis. possession_group = home team/away team.",
    "possessions": "Iga pallivaldamine (mängija sai palli -> andis/kaotas/lõi). end_type: pass/shot/possession_loss/clearance. "
                   "phase_type = meeskonna mängufaas (build_up, create, finish, quick_break, transition, set_play...).",
    "pressing": "Kaitsja tegevus pallivaldaja vastu. press_type: pressing, pressure, recovery_press, counter_press, other.",
    "runs": "Pallita jooksud. run_type: run_ahead_of_the_ball, behind, support, overlap, underlap, dropping_off, coming_short, cross_receiver...",
    "phases": "Mängufaasid (rünnakud). def_width/def_length = kaitsva meeskonna laius/pikkus meetrites (kompaktsus).",
    "goals": "Väravad. shot_frame = löögi kaader (kasuta snapshot(shot_frame)). goal_no_conceded = mitmes sissetulnud värav.",
    "physical_summary": "Füüsilised näitajad mängija kohta, arvutatud trackingust (mitte GPS). "
                        "distance_detected_share = osa jooksust, kus mängija oli päriselt pildil. "
                        "NB: trackingus puudub ~24% mänguajast (kordused), seega km on alahinnatud.",
    "physical_timeline": "Füüsilised näitajad 15-min lõikudes (bin_start = lõigu algusminut). hi_m = jooks üle 20 km/h.",
    "sprints": "Iga sprint (>=1 s üle 25 km/h).",
}
for tbl, txt in COMMENTS.items():
    kind = "VIEW" if tbl in {"possessions", "pressing", "runs", "phases", "goals"} else "TABLE"
    con.execute(f"COMMENT ON {kind} {tbl} IS '{txt.replace(chr(39), chr(39) * 2)}'")

# ------------------------------------------------------------ kontroll
print("Tabelid ja vaated:")
print(con.sql("""SELECT schema_name, table_name, estimated_size AS rows FROM duckdb_tables()
                 UNION ALL SELECT schema_name, view_name, NULL FROM duckdb_views() WHERE NOT internal
                 ORDER BY 1, 2"""))

print("Väravad:")
print(con.sql("""SELECT minute, second, scoring_team, scorer, phase_type, conceding_team,
                        goal_no_conceded, shot_frame FROM goals ORDER BY shot_frame"""))

print("Brisbane'i 2. sissetulnud värav, olukord löögi hetkel:")
print(con.sql("""SELECT s.* FROM goals g, snapshot(g.shot_frame) s
                 WHERE g.conceding_team = 'Brisbane FC' AND g.goal_no_conceded = 2
                 ORDER BY s.team_name, s.x DESC"""))

print("Rohkem sprinte teinud mängijad:")
print(con.sql("""SELECT name, team_name, position, sprints, round(distance_km, 2) AS km
                 FROM physical_summary ORDER BY sprints DESC LIMIT 5"""))

con.close()
print(f"\nAndmebaas: {DB_PATH} ({DB_PATH.stat().st_size / 1e6:.1f} MB)")
