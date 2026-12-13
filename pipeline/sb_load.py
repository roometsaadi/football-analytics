"""
StatsBombi sündmused DuckDB-sse (matširaporti jaoks).

Kasutus:  python pipeline/sb_load.py              (vaikimisi 2022 MM finaal, 3869685)
          python pipeline/sb_load.py 3869685 3869684

Ülesehitus (sama põhimõte nagu SkillCorneril):
  raw_statsbomb.events  tootja sündmused muutmata JSON-ina (üks rida = üks sündmus)
  report.*              meie ühtlustatud kuju, millest matširaport arvutab:
                        report.matches, report.players, report.events
                        + vaated report.shots, report.passes, report.substitutions

Koordinaadid report-skeemis: meetrid, (0,0) väljaku keskel, x -52.5..52.5, y -34..34
(sama mis main-skeemis). Kloppy teisendab StatsBombi 120x80 ruudustiku.
NB: StatsBombis ründab tegutsev meeskond ALATI +x suunas (sama mis SkillCorneri
sündmustes). Raport peegeldab ise, kui kaks meeskonda on samal väljakul.

Mängu uuesti laadimine kustutab ainult selle mängu read -> mitu mängu mahub kõrvuti.
Penaltiseeriat (period 5) ei laadita üldse.
"""
from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

import duckdb
import polars as pl
from kloppy import statsbomb

warnings.filterwarnings("ignore", category=UserWarning)  # StatsBombi litsentsi- ja väljakuhoiatus

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "football.duckdb"
MATCH_IDS = [int(m) for m in sys.argv[1:]] or [3869685]

# Löögi tulemused, mis tähendavad "raami" (StatsBombi definitsioon).
ON_TARGET = {"Goal", "Saved", "Saved To Post"}


def _name(d: dict | None, key: str):
    v = (d or {}).get(key)
    return v.get("name") if isinstance(v, dict) else None


def _match_info(match_id: int) -> dict:
    """Kuupäev, võistlus, staadion StatsBombi mängunimekirjast (sündmustes neid pole).
    Otsib võistlus/hooaja paaridest SB_SEASONS (vaikimisi 2022 MM). Ei leia -> tühi dict."""
    import os
    import urllib.request
    base = "https://raw.githubusercontent.com/statsbomb/open-data/master/data/matches"
    for pair in os.environ.get("SB_SEASONS", "43/106").split(","):
        try:
            for m in json.load(urllib.request.urlopen(f"{base}/{pair}.json", timeout=30)):
                if m["match_id"] == match_id:
                    return m
        except Exception as exc:  # võrguviga ei tohi laadimist katkestada
            print(f"  hoiatus: mängu info {pair} ei laadinud ({exc})")
    return {}


def _nicknames(match_id: int) -> dict:
    """Lühinimed (player_nickname) StatsBombi koosseisufailist. Puudub -> tühi dict."""
    import urllib.request
    url = f"https://raw.githubusercontent.com/statsbomb/open-data/master/data/lineups/{match_id}.json"
    try:
        return {p["player_id"]: p["player_nickname"]
                for t in json.load(urllib.request.urlopen(url, timeout=30)) for p in t["lineup"]
                if p.get("player_nickname")}
    except Exception as exc:
        print(f"  hoiatus: lühinimesid ei laadinud ({exc})")
        return {}


def load_match(match_id: int):
    ds = statsbomb.load_open_data(match_id=match_id, coordinates="skillcorner")
    home, away = ds.metadata.teams

    # Perioodide nihked: iga periood algab eelmise TEGELIKU lõpu pealt,
    # et lisaaeg (45+3) ei kattuks järgmise poolaja algusega.
    periods = [p for p in ds.metadata.periods if p.id <= 4]
    offsets, acc = {}, 0.0
    for p in sorted(periods, key=lambda p: p.id):
        offsets[p.id] = acc
        acc += (p.end_timestamp - p.start_timestamp).total_seconds() / 60

    rows, raw, seen = [], [], set()
    for e in ds.events:
        if e.period.id > 4:
            continue
        # LÕKS: kloppy tuletab ühest StatsBombi sündmusest lisasündmusi (palli väljaminek "out-...",
        # duell "duel-...", pealtpeal "interception-...", vea juures kaart sama id-ga) ja annab neile
        # SAMA toor-JSON-i. Ilma filtrita loetakse löögid/söödud topelt ja asukohaks tuleb lõpp-punkt.
        # Reegel: hoia ainult sündmus, mille id = toor-JSON-i id, ja iga id ainult üks kord.
        if str(e.event_id) != e.raw_event.get("id") or str(e.event_id) in seen:
            continue
        seen.add(str(e.event_id))
        r = e.raw_event
        raw.append({"match_id": match_id, "event_id": str(e.event_id), "raw": json.dumps(r)})
        t_min = e.timestamp.total_seconds() / 60
        shot, pas = r.get("shot", {}), r.get("pass", {})
        end = getattr(e, "receiver_coordinates", None) or getattr(e, "result_coordinates", None)
        rows.append({
            "match_id": match_id,
            "event_id": str(e.event_id),
            "idx": r.get("index"),
            "period": e.period.id,
            "period_minute": t_min,                       # minut perioodi algusest
            "clock_minute": r.get("minute"),              # nagu telepildil (45+2 -> 47)
            "match_minute": offsets[e.period.id] + t_min,  # pidev aeg graafikute jaoks
            "team_id": int(e.team.team_id) if e.team else None,
            "team": e.team.name if e.team else None,
            "player_id": int(e.player.player_id) if e.player else None,
            "player": e.player.name if e.player else None,
            "type": _name(r, "type"),
            "x": e.coordinates.x if e.coordinates else None,
            "y": e.coordinates.y if e.coordinates else None,
            "end_x": end.x if end else None,
            "end_y": end.y if end else None,
            "xg": shot.get("statsbomb_xg"),
            "shot_type": _name(shot, "type"),
            "shot_outcome": _name(shot, "outcome"),
            "pass_outcome": _name(pas, "outcome"),        # NULL = õnnestunud
            "pass_recipient_id": (pas.get("recipient") or {}).get("id"),
            "play_pattern": _name(r, "play_pattern"),
        })

    nick = _nicknames(match_id)
    players = [{
        "match_id": match_id, "team_id": int(t.team_id), "team": t.name,
        "player_id": int(p.player_id), "name": p.name,
        "short_name": nick.get(int(p.player_id)) or p.name,   # "Lionel Messi", mitte täisnimi
        "jersey_no": p.jersey_no, "starting": bool(p.starting),
    } for t in (home, away) for p in t.players]

    info = _match_info(match_id)
    match = {"match_id": match_id, "home_team_id": int(home.team_id), "home_team": home.name,
             "away_team_id": int(away.team_id), "away_team": away.name,
             "date": info.get("match_date"),
             "competition": (info.get("competition") or {}).get("competition_name"),
             "stage": (info.get("competition_stage") or {}).get("name"),
             "stadium": (info.get("stadium") or {}).get("name"),
             "periods_played": max(offsets), "duration_min": round(acc, 1),
             "source": "statsbomb_opendata"}
    return match, players, rows, raw


def main():
    con = duckdb.connect(str(DB_PATH))
    con.execute("CREATE SCHEMA IF NOT EXISTS raw_statsbomb")
    con.execute("CREATE SCHEMA IF NOT EXISTS report")
    con.execute("""CREATE TABLE IF NOT EXISTS raw_statsbomb.events
                   (match_id BIGINT, event_id VARCHAR, raw JSON)""")

    for match_id in MATCH_IDS:
        print(f"laen StatsBombi mängu {match_id} ...", flush=True)
        match, players, rows, raw = load_match(match_id)
        for name, data in [("matches", [match]), ("players", players), ("events", rows)]:
            df = pl.DataFrame(data, infer_schema_length=None)
            con.register("df", df)
            con.execute(f"CREATE TABLE IF NOT EXISTS report.{name} AS SELECT * FROM df LIMIT 0")
            con.execute(f"DELETE FROM report.{name} WHERE match_id = ?", [match_id])
            con.execute(f"INSERT INTO report.{name} BY NAME SELECT * FROM df")
            con.unregister("df")
        con.execute("DELETE FROM raw_statsbomb.events WHERE match_id = ?", [match_id])
        con.register("df", pl.DataFrame(raw))
        con.execute("INSERT INTO raw_statsbomb.events SELECT match_id, event_id, raw::JSON FROM df")
        con.unregister("df")
        print(f"  {match['home_team']} – {match['away_team']}: {len(rows)} sündmust")

    # ----------------------------------------------------------- vaated
    con.execute(f"""CREATE OR REPLACE VIEW report.shots AS
      SELECT match_id, event_id, idx, period, clock_minute, match_minute, team_id, team,
             player_id, player, x, y, coalesce(xg, 0) AS xg, shot_type, shot_outcome,
             shot_type = 'Penalty' AS is_penalty,
             shot_outcome = 'Goal' AS is_goal,
             shot_outcome IN {tuple(ON_TARGET)} AS on_target
      FROM report.events WHERE type = 'Shot'""")

    con.execute("""CREATE OR REPLACE VIEW report.passes AS
      SELECT match_id, event_id, idx, period, match_minute, team_id, team,
             player_id, player, pass_recipient_id AS recipient_id,
             x, y, end_x, end_y, pass_outcome,
             pass_outcome IS NULL AS completed
      FROM report.events
      WHERE type = 'Pass' AND coalesce(pass_outcome, '') <> 'Unknown'""")

    con.execute("""CREATE OR REPLACE VIEW report.substitutions AS
      SELECT match_id, team_id, team, period, match_minute, clock_minute, player AS player_off
      FROM report.events WHERE type = 'Substitution'""")

    # Omaväravad: StatsBombis eraldi sündmus "Own Goal For" (värav läheb sellele meeskonnale).
    con.execute("""CREATE OR REPLACE VIEW report.goals AS
      SELECT match_id, team_id, team, period, clock_minute, match_minute, player,
             is_penalty, FALSE AS own_goal FROM report.shots WHERE is_goal
      UNION ALL
      SELECT match_id, team_id, team, period, clock_minute, match_minute, NULL, FALSE, TRUE
      FROM report.events WHERE type = 'Own Goal For'""")

    comments = {
        "report.events": "StatsBombi sündmused ühtlustatud kujul. Koordinaadid meetrites, (0,0) keskel; "
                         "tegutsev meeskond ründab alati +x suunas. match_minute = pidev aeg (lisaaeg ei kattu).",
        "report.shots": "Löögid. is_penalty, is_goal, on_target (Goal/Saved/Saved To Post). xg = StatsBombi xG.",
        "report.passes": "Söödud (välja arvatud tulemus 'Unknown'). completed = õnnestunud sööt.",
        "report.goals": "Väravad, sh penaltid ja omaväravad (penaltiseeria pole kaasas).",
    }
    for obj, txt in comments.items():
        kind = "TABLE" if obj == "report.events" else "VIEW"
        con.execute(f"COMMENT ON {kind} {obj} IS '{txt.replace(chr(39), chr(39) * 2)}'")

    print(con.sql("""SELECT clock_minute AS minut, team, player, is_penalty AS penalti
                     FROM report.goals ORDER BY match_id, match_minute"""))
    con.close()


if __name__ == "__main__":
    main()
