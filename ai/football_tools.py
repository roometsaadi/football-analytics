"""
Jalgpallitööriistad AI-kihi jaoks (faas 1, samm 5).

Põhimõte: LLM EI arvuta numbreid ise. Kõik mõõdikud on siin koodina ja
LLM ainult kutsub neid ning tõlgendab tulemust. Kõik funktsioonid tagastavad
JSON-iks sobiva dict'i, et neid saaks pakkuda MCP-tööriistadena.

Koordinaadid: meetrid, (0,0) väljaku keskel, x = pikkus (-52.5..52.5).
Igas vastuses on kaasas andmekvaliteet (mitu mängijat oli päriselt pildil).
"""
from __future__ import annotations

import math
import os
import re
from pathlib import Path

import duckdb

DB_PATH = Path(os.environ.get("FOOTBALL_DB", Path(__file__).resolve().parents[1] / "football.duckdb"))
FPS = 10
HALF_LEN = 52.5
MAX_ROWS = 200


def _con():
    return duckdb.connect(str(DB_PATH), read_only=True)


def _rows(con, sql, params=None):
    cur = con.execute(sql, params or [])
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def _clean(v):
    if isinstance(v, float):
        return None if math.isnan(v) else round(v, 2)
    return v


def _tidy(rows):
    return [{k: _clean(v) for k, v in r.items()} for r in rows]


def _team(con, team: str) -> dict:
    """Leia meeskond nime osa järgi ('brisbane' -> Brisbane FC)."""
    r = _rows(con, "SELECT * FROM teams WHERE lower(name) LIKE ? OR lower(short_name) LIKE ?",
              [f"%{team.lower()}%"] * 2)
    if len(r) != 1:
        raise ValueError(f"Meeskonda '{team}' ei leitud üheselt. Valikud: "
                         f"{[t['short_name'] for t in _rows(con, 'SELECT short_name FROM teams')]}")
    return r[0]


def _attack_dir(con, team_id: int, period: int) -> int:
    """+1 kui meeskond ründab sel poolajal +x suunas, muidu -1."""
    m = _rows(con, "SELECT home_team_id, home_attacks_p1, home_attacks_p2 FROM matches")[0]
    home_dir = 1 if m[f"home_attacks_p{period}"] == "left_to_right" else -1
    return home_dir if team_id == m["home_team_id"] else -home_dir


def _frame_players(con, frame: int):
    return _rows(con, """
        SELECT tp.player_id, p.name, p.position, tp.team_id, tp.x, tp.y, tp.speed_kmh,
               tp.is_detected, tp.period
        FROM tracking_players tp JOIN players p USING (player_id) WHERE tp.frame = ?""", [frame])


def _nearest_frame(con, frame: int) -> int:
    """Kui kaadrit pole (kordus), võta lähim olemasolev."""
    r = _rows(con, "SELECT frame FROM tracking_ball ORDER BY abs(frame - ?) LIMIT 1", [frame])
    return r[0]["frame"]


def _ball(con, frame: int):
    return _rows(con, "SELECT x, y, is_detected FROM tracking_ball WHERE frame = ?", [frame])[0]


# =====================================================================
# 1. Andmete kirjeldus ja vaba päring
# =====================================================================
def describe_data() -> dict:
    """Andmebaasi tabelid, vaated ja nende tähendus (loe see esimesena)."""
    con = _con()
    objs = _rows(con, """
        SELECT table_name AS name, 'table' AS kind, comment FROM duckdb_tables() WHERE schema_name='main'
        UNION ALL
        SELECT view_name, 'view', comment FROM duckdb_views() WHERE schema_name='main' AND NOT internal
        ORDER BY 1""")
    for o in objs:
        o["columns"] = [c["column_name"] for c in _rows(
            con, "SELECT column_name FROM duckdb_columns() WHERE schema_name='main' AND table_name=?",
            [o["name"]])]
    match = _rows(con, """SELECT m.*, h.short_name AS home, a.short_name AS away FROM matches m
                          JOIN teams h ON h.team_id=m.home_team_id JOIN teams a ON a.team_id=m.away_team_id""")
    return {"match": _tidy(match), "objects": objs,
            "notes": ["Kaadrid (frame) on 10 sekundis; frame seob sündmused ja trackingu.",
                      "is_detected=false -> asukoht on hinnang, mängija polnud telepildil.",
                      "Kasuta valmis tööriistu enne vaba SQL-i."]}


def query(sql: str) -> dict:
    """Vaba SELECT-päring main-skeemi vastu (max 200 rida). Ainult lugemine."""
    if not re.match(r"^\s*(select|with)\b", sql, re.I) or ";" in sql.strip().rstrip(";"):
        raise ValueError("Lubatud on ainult üks SELECT/WITH päring.")
    con = _con()
    rows = _rows(con, f"SELECT * FROM ({sql.strip().rstrip(';')}) LIMIT {MAX_ROWS + 1}")
    return {"rows": _tidy(rows[:MAX_ROWS]), "truncated": len(rows) > MAX_ROWS}


# =====================================================================
# 2. Väravad ja nende eellugu
# =====================================================================
def list_goals(team: str | None = None) -> dict:
    """Kõik väravad. team = filtreeri löönud VÕI sisse lasknud meeskonna järgi."""
    con = _con()
    rows = _rows(con, "SELECT * FROM goals ORDER BY shot_frame")
    if team:
        t = _team(con, team)
        rows = [r for r in rows if t["team_id"] in (r["scoring_team_id"], r["conceding_team_id"])]
    return {"goals": _tidy(rows)}


def goal_buildup(conceding_team: str, goal_no_conceded: int) -> dict:
    """
    Värava eellugu: alates hetkest, kui sisse lasknud meeskond palli viimati
    kaotas (või mängu taasalustamisest), kuni löögini.
    Tagastab mängufaasid, olulised sündmused ja võtmekaadrid edasiseks analüüsiks.
    """
    con = _con()
    t = _team(con, conceding_team)
    g = _rows(con, "SELECT * FROM goals WHERE conceding_team_id=? AND goal_no_conceded=?",
              [t["team_id"], goal_no_conceded])
    if not g:
        raise ValueError("Sellist väravat pole.")
    g = g[0]

    # Faasid: värava faas + kuni 4 eelmist sama poolaja faasi
    phases = _rows(con, """
        SELECT p.phase_index, p.period, p.minute, p.second, p.frame_start, p.frame_end, p.duration_s,
               t.short_name AS team_in_possession, p.phase_type, p.defending_phase_type,
               p.possession_lost, p.lead_to_shot
        FROM phases p JOIN teams t USING (team_id)
        WHERE p.period = ? AND p.phase_index BETWEEN ? AND ?
        ORDER BY p.phase_index""", [g["period"], g["phase_index"] - 4, g["phase_index"]])

    # Pallikaotus = viimane sisse lasknud meeskonna faas enne väravafaasi
    lost = [p for p in phases if p["team_in_possession"] == t["short_name"]
            and p["phase_index"] < g["phase_index"]]
    turnover_phase = lost[-1] if lost else None
    start_frame = turnover_phase["frame_start"] if turnover_phase else phases[0]["frame_start"]

    events = _rows(con, """
        SELECT frame_start, frame_end, minute_start AS minute, second_start AS second,
               team_shortname AS team, event_type, event_subtype, player_name,
               x_start_pitch AS x, y_start_pitch AS y, x_end_pitch AS x_end, y_end_pitch AS y_end,
               end_type, pass_outcome, player_targeted_name AS pass_target,
               overall_pressure_start AS pressure_on_ball
        FROM raw_skillcorner.dynamic_events
        WHERE frame_start BETWEEN ? AND ? AND event_type IN ('player_possession','off_ball_run','on_ball_engagement')
        ORDER BY frame_start""", [start_frame, g["shot_frame"]])

    loss = None
    if turnover_phase:
        own = [e for e in events if e["team"] == t["short_name"] and e["event_type"] == "player_possession"]
        if own:
            loss = own[-1]

    goal_phase = [p for p in phases if p["phase_index"] == g["phase_index"]][0]
    key_frames = {
        "turnover": goal_phase["frame_start"],
        "shot": g["shot_frame"],
    }
    passes = [e for e in events if e["team"] == g["scoring_team"] and e["event_type"] == "player_possession"
              and e["frame_start"] >= goal_phase["frame_start"] and e["end_type"] == "pass"]
    if passes:
        key_frames["last_pass"] = passes[-1]["frame_end"]  # viimane sööt enne lööki

    secs_since_period_start = (g["shot_frame"] - _rows(
        con, "SELECT min(frame) f FROM tracking_ball WHERE period=?", [g["period"]])[0]["f"]) / FPS

    return {
        "goal": _tidy([g])[0],
        "seconds_into_period": round(secs_since_period_start, 1),
        "turnover_by": _tidy([loss])[0] if loss else None,
        "attack_duration_s": round((g["shot_frame"] - goal_phase["frame_start"]) / FPS, 1),
        "attacking_passes": len(passes),
        "phases": _tidy(phases),
        "events": _tidy(events),
        "key_frames": key_frames,
    }


# =====================================================================
# 3. Meie jalgpallimõõdikud (kood, mitte LLM)
# =====================================================================
def defensive_shape(frame: int, defending_team: str) -> dict:
    """
    Kaitsva meeskonna kuju ühel hetkel:
    - mitu väljakumängijat on pallist oma värava pool (goal-side) ja mitu ees
    - kaitseliini kõrgus (sügavaim väljakumängija, meetrit oma väravast)
    - kuju laius ja pikkus (kompaktsus)
    - kes on pallile kõige lähemal
    """
    con = _con()
    t = _team(con, defending_team)
    frame = _nearest_frame(con, frame)
    pl_ = _frame_players(con, frame)
    ball = _ball(con, frame)
    period = pl_[0]["period"]
    d = _attack_dir(con, t["team_id"], period)        # kaitsja ründab d suunas
    own_goal_x = -d * HALF_LEN

    def dist_own_goal(x):  # meetrit oma väravajoonest
        return abs(x - own_goal_x)

    defs = [p for p in pl_ if p["team_id"] == t["team_id"] and p["position"] != "GK"]
    behind = [p for p in defs if dist_own_goal(p["x"]) < dist_own_goal(ball["x"])]
    xs = [p["x"] for p in defs]
    ys = [p["y"] for p in defs]
    deepest = min(defs, key=lambda p: dist_own_goal(p["x"]))
    near = sorted(defs, key=lambda p: math.hypot(p["x"] - ball["x"], p["y"] - ball["y"]))[:3]

    return {
        "frame": frame,
        "team": t["short_name"],
        "ball": {"x": round(ball["x"], 1), "y": round(ball["y"], 1),
                 "m_from_defending_goal": round(dist_own_goal(ball["x"]), 1),
                 "is_detected": ball["is_detected"]},
        "outfield_players": len(defs),
        "goal_side_of_ball": len(behind),
        "ahead_of_ball": len(defs) - len(behind),
        "goal_side_players": sorted(p["name"] for p in behind),
        "defensive_line_m_from_goal": round(dist_own_goal(deepest["x"]), 1),
        "deepest_player": deepest["name"],
        "shape_length_m": round(max(xs) - min(xs), 1),
        "shape_width_m": round(max(ys) - min(ys), 1),
        "nearest_to_ball": [{"name": p["name"], "dist_m": round(math.hypot(p["x"] - ball["x"], p["y"] - ball["y"]), 1)}
                            for p in near],
        "data_quality": {"defenders_detected": sum(p["is_detected"] for p in defs), "of": len(defs)},
    }


def marking(frame: int, attacking_team: str, zone_m: float = 30.0) -> dict:
    """
    Katmine: iga ründaja kohta, kes on vastase väravale lähemal kui zone_m meetrit,
    lähim kaitsja ja kaugus. Vaba ründaja = lähim kaitsja > 3 m.
    """
    con = _con()
    t = _team(con, attacking_team)
    frame = _nearest_frame(con, frame)
    pl_ = _frame_players(con, frame)
    period = pl_[0]["period"]
    d = _attack_dir(con, t["team_id"], period)
    goal_x = d * HALF_LEN
    att = [p for p in pl_ if p["team_id"] == t["team_id"] and abs(p["x"] - goal_x) <= zone_m]
    dfs = [p for p in pl_ if p["team_id"] != t["team_id"]]
    out = []
    for a in sorted(att, key=lambda p: abs(p["x"] - goal_x)):
        n = min(dfs, key=lambda q: math.hypot(q["x"] - a["x"], q["y"] - a["y"]))
        dist = math.hypot(n["x"] - a["x"], n["y"] - a["y"])
        out.append({"attacker": a["name"], "m_from_goal": round(math.hypot(a["x"] - goal_x, a["y"]), 1),
                    "speed_kmh": _clean(a["speed_kmh"]),
                    "nearest_defender": n["name"], "defender_dist_m": round(dist, 1),
                    "free": dist > 3, "attacker_detected": a["is_detected"]})
    defenders_in_zone = sum(1 for q in dfs if abs(q["x"] - goal_x) <= zone_m)
    return {"frame": frame, "attackers_in_zone": len(out), "defenders_in_zone": defenders_in_zone,
            "attackers": out}


def recovery_runs(frame_from: int, frame_to: int, defending_team: str) -> dict:
    """
    Tagasijooksud: kuidas kaitsva meeskonna mängijad liikusid ajavahemikus
    (nt pallikaotusest löögini). Iga mängija: kaugus oma väravast alguses/lõpus,
    läbitud maa, keskmine ja tippkiirus, kas oli pallist värava pool alguses/lõpus.
    """
    con = _con()
    t = _team(con, defending_team)
    rows = _rows(con, """
        SELECT tp.frame, tp.player_id, p.name, p.position, tp.x, tp.y, tp.speed_kmh, tp.step_m,
               tp.is_detected, tp.period, b.x AS bx
        FROM tracking_players tp JOIN players p USING (player_id)
        JOIN tracking_ball b ON b.frame = tp.frame
        WHERE tp.team_id = ? AND tp.frame BETWEEN ? AND ?
        ORDER BY tp.player_id, tp.frame""", [t["team_id"], frame_from, frame_to])
    if not rows:
        raise ValueError("Selles vahemikus pole trackingut.")
    d = _attack_dir(con, t["team_id"], rows[0]["period"])
    own = -d * HALF_LEN
    by = {}
    for r in rows:
        by.setdefault(r["player_id"], []).append(r)
    out = []
    for pid, rs in by.items():
        f, l = rs[0], rs[-1]
        sp = [r["speed_kmh"] for r in rs if r["speed_kmh"] is not None]
        out.append({
            "name": f["name"], "position": f["position"],
            "m_from_own_goal_start": round(abs(f["x"] - own), 1),
            "m_from_own_goal_end": round(abs(l["x"] - own), 1),
            "goal_side_start": abs(f["x"] - own) < abs(f["bx"] - own),
            "goal_side_end": abs(l["x"] - own) < abs(l["bx"] - own),
            "distance_m": round(sum(r["step_m"] or 0 for r in rs), 1),
            "avg_speed_kmh": round(sum(sp) / len(sp), 1) if sp else None,
            "max_speed_kmh": round(max(sp), 1) if sp else None,
            "detected_share": round(sum(r["is_detected"] for r in rs) / len(rs), 2),
        })
    out.sort(key=lambda r: r["m_from_own_goal_end"])
    return {"team": t["short_name"], "seconds": round((frame_to - frame_from) / FPS, 1),
            "players": out}


def player_physical(name: str) -> dict:
    """Mängija füüsilised näitajad terve mängu ja 15-min lõikude kaupa (trackingust)."""
    con = _con()
    s = _rows(con, "SELECT * FROM physical_summary WHERE lower(name) LIKE ?", [f"%{name.lower()}%"])
    if not s:
        raise ValueError("Mängijat ei leitud.")
    tl = _rows(con, "SELECT bin_start, minutes, distance_m, hi_m, m_per_min, hi_m_per_min "
                    "FROM physical_timeline WHERE player_id=? ORDER BY bin_start", [s[0]["player_id"]])
    return {"summary": _tidy(s)[0], "timeline_15min": _tidy(tl),
            "note": "Trackingust arvutatud, mitte GPS. ~24% mänguajast puudub (kordused)."}


TOOLS = [describe_data, query, list_goals, goal_buildup, defensive_shape,
         marking, recovery_runs, player_physical]
