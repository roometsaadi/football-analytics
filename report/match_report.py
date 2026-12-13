"""
Matširaport: üks lehekülg ühe mängu kohta (prototüüp).

Kasutus:  python report/match_report.py              (vaikimisi 3869685, 2022 MM finaal)
          python report/match_report.py 3869685
Eeldus:   python pipeline/sb_load.py <match_id>  on jooksnud (report.* skeem DuckDB-s).

Põhimõtted:
- Iga graafik on eraldi funktsioon, mis joonistab etteantud `ax`-ile ja tagastab
  märkused selle kohta, mida välja jäeti. Sama funktsiooni saab AI-kiht kutsuda üksi.
- Kõik numbrid tulevad DuckDB päringutest. LLM ei arvuta midagi.
- Analüütiku reeglid on koodis (McKay Johnsi kursus, vt projekti dokument):
  penaltid löögikaardilt välja, söötude võrk ainult 1. vahetuseni ja ühendus >= 4 söötu,
  söödud tulemusega 'Unknown' välja, penaltiseeria välja.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from mplsoccer import VerticalPitch  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = Path(os.environ.get("FOOTBALL_DB", ROOT / "football.duckdb"))
OUT_DIR = ROOT / "reports"

# Värvid: kategooriline slot 1 (kodu) ja 2 (võõrsil), valideeritud CVD-ohutuks.
# Tekst kasutab alati tekstivärve, mitte meeskonna värvi.
HOME_COLOR, AWAY_COLOR = "#257de0", "#f47230"
TEXT, TEXT_2, GRID = "#191919", "#666666", "#d9d9d9"
PITCH_KW = dict(pitch_type="skillcorner", pitch_length=105, pitch_width=68,
                line_color="#9a9a9a", linewidth=1, pitch_color="white")

PERIOD_END = {1: 45, 2: 90, 3: 105, 4: 120}
PERIOD_NAME = {1: "1. poolaeg", 2: "2. poolaeg", 3: "Lisaaeg I", 4: "Lisaaeg II"}
MIN_PASSES_LINK = 4

plt.rcParams.update({"font.family": "DejaVu Sans", "text.color": TEXT,
                     "axes.labelcolor": TEXT_2, "xtick.color": TEXT_2, "ytick.color": TEXT_2})


# ------------------------------------------------------------------ abifunktsioonid
def _rows(con, sql, params=None) -> list[dict]:
    cur = con.execute(sql, params or [])
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def fmt_minute(period: int, clock_minute: int) -> str:
    """StatsBombi minut on 0-põhine (22 = 23. minut). Lisaaeg kujul 45+2."""
    m = clock_minute + 1
    end = PERIOD_END.get(period, 120)
    return f"{end}+{m - end}'" if m > end else f"{m}'"


def match_info(con, match_id: int) -> dict:
    return _rows(con, "SELECT * FROM report.matches WHERE match_id = ?", [match_id])[0]


def team_colors(m: dict) -> dict:
    return {m["home_team_id"]: HOME_COLOR, m["away_team_id"]: AWAY_COLOR}


# ------------------------------------------------------------------ 1. löögikaart
def shotmap(ax, con, match_id: int, team_id: int, color: str) -> list[str]:
    """Meeskonna löögid ründepoolel. Ringi suurus = xG, täidetud ring = värav. Penaltid välja."""
    shots = _rows(con, """SELECT * FROM report.shots WHERE match_id = ? AND team_id = ?""",
                  [match_id, team_id])
    pens = [s for s in shots if s["is_penalty"]]
    play = [s for s in shots if not s["is_penalty"]]

    pitch = VerticalPitch(half=True, **PITCH_KW)
    pitch.draw(ax=ax)
    for s in play:  # mitte-väravad enne, et väravad jääksid peale
        if s["is_goal"]:
            continue
        pitch.scatter(s["x"], s["y"], s=60 + 900 * s["xg"], ax=ax,
                      facecolor="white", edgecolor=color, linewidth=1.5, zorder=2)
    for s in play:
        if s["is_goal"]:
            pitch.scatter(s["x"], s["y"], s=60 + 900 * s["xg"], ax=ax,
                          facecolor=color, edgecolor="white", linewidth=2, zorder=3)

    team = _rows(con, "SELECT team FROM report.shots WHERE team_id = ? LIMIT 1", [team_id])
    name = team[0]["team"] if team else ""
    xg = sum(s["xg"] for s in play)
    ax.set_title(f"{name}: löögid (ilma penaltiteta)", loc="left", fontsize=13, fontweight="bold", pad=18)
    ax.text(0.0, 1.0, f"{len(play)} lööki · xG {xg:.2f} · {sum(s['is_goal'] for s in play)} väravat",
            transform=ax.transAxes, fontsize=10, color=TEXT_2, va="bottom", ha="left")

    notes = []
    if pens:
        notes.append(f"{name}: {len(pens)} penaltit löögikaardilt välja jäetud "
                     f"(xG {sum(p['xg'] for p in pens):.2f}, väravaid {sum(p['is_goal'] for p in pens)})")
    return notes


def shotmap_legend(ax):
    handles = [
        Line2D([], [], marker="o", ls="", markersize=9, markerfacecolor="#777", markeredgecolor="white",
               label="Värav"),
        Line2D([], [], marker="o", ls="", markersize=9, markerfacecolor="white", markeredgecolor="#777",
               label="Muu löök"),
        Line2D([], [], marker="o", ls="", markersize=5, markerfacecolor="white", markeredgecolor="#777",
               label="väike xG"),
        Line2D([], [], marker="o", ls="", markersize=14, markerfacecolor="white", markeredgecolor="#777",
               label="suur xG"),
    ]
    ax.legend(handles=handles, loc="center", ncol=4, frameon=False, fontsize=9,
              labelcolor=TEXT_2, handletextpad=0.3, columnspacing=1.2)
    ax.axis("off")


# ------------------------------------------------------------------ 2. xG voog
def xg_flow(ax, con, match_id: int) -> list[str]:
    """Kumulatiivne xG ajas (sh penaltid). Väravad märgitud. Perioodid tegeliku pikkusega."""
    m = match_info(con, match_id)
    colors = team_colors(m)
    bounds = _rows(con, """SELECT period, min(match_minute) AS start, max(match_minute) AS stop
                           FROM report.events WHERE match_id = ? GROUP BY 1 ORDER BY 1""", [match_id])
    end_t = bounds[-1]["stop"]

    ends = []
    for team_id, team in [(m["home_team_id"], m["home_team"]), (m["away_team_id"], m["away_team"])]:
        shots = _rows(con, """SELECT match_minute, xg FROM report.shots
                              WHERE match_id = ? AND team_id = ? ORDER BY match_minute""",
                      [match_id, team_id])
        t, cum = [0.0], [0.0]
        for s in shots:
            t.append(s["match_minute"])
            cum.append(cum[-1] + s["xg"])
        t.append(end_t)
        cum.append(cum[-1])
        ax.step(t, cum, where="post", color=colors[team_id], linewidth=2, label=team)
        ends.append([cum[-1], f"{team} {cum[-1]:.2f}"])
    # lõpusildid ei tohi kattuda: kui väärtused lähedal, lükka lahku
    ends.sort()
    top = max(e[0] for e in ends)
    if len(ends) == 2 and ends[1][0] - ends[0][0] < 0.06 * top:
        ends[0][0] -= 0.04 * top
        ends[1][0] += 0.04 * top
    for yv, txt in ends:
        ax.text(end_t + 1.5, yv, txt, fontsize=9, color=TEXT, va="center", ha="left")

    # väravad: punkt joonel + lühike silt
    last: dict[int, float] = {}
    for g in _rows(con, """
            WITH s AS (SELECT *, sum(xg) OVER (PARTITION BY team_id ORDER BY match_minute, idx) AS cum
                       FROM report.shots WHERE match_id = ?)
            SELECT s.*, p.short_name FROM s LEFT JOIN report.players p
              ON p.match_id = s.match_id AND p.player_id = s.player_id
            WHERE is_goal ORDER BY match_minute""", [match_id]):
        ax.scatter(g["match_minute"], g["cum"], s=40, color=colors[g["team_id"]],
                   edgecolor="white", linewidth=1.5, zorder=3)
        label = (g["short_name"] or "").split()[-1] + " " + fmt_minute(g["period"], g["clock_minute"])
        if g["is_penalty"]:
            label += " (pen)"
        # kodu sildid joone kohal, võõrsil joone all; lähestikku väravad (< 6 min) astmeliselt
        is_home = g["team_id"] == m["home_team_id"]
        prev = last.get(g["team_id"])
        stack = prev is not None and g["match_minute"] - prev < 6
        last[g["team_id"]] = g["match_minute"]
        below = (not is_home) != stack          # lähestikku teine silt teisele poole joont
        dy = -12 if below else 7
        left_side = g["match_minute"] < 25 or (below and g["match_minute"] < end_t - 25)
        ax.annotate(label, (g["match_minute"], g["cum"]), xytext=(6 if left_side else -6, dy),
                    textcoords="offset points", fontsize=8, color=TEXT,
                    ha="left" if left_side else "right", zorder=4,
                    bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.85))

    # perioodide piirid
    ticks, labels = [], []
    for b in bounds:
        if b["period"] > 1:
            ax.axvline(b["start"], color=GRID, linewidth=1, zorder=0)
        ticks.append(b["stop"])
        labels.append(f"{PERIOD_END[b['period']]}'")
        if b["period"] <= 2:
            ax.text((b["start"] + b["stop"]) / 2, 1.0, PERIOD_NAME[b["period"]], fontsize=8,
                    color=TEXT_2, ha="center", va="bottom", transform=ax.get_xaxis_transform())
    if len(bounds) > 2:  # lisaaeg on kitsas -> üks silt mõlema lisaaja kohale
        ax.text((bounds[2]["start"] + bounds[-1]["stop"]) / 2, 1.0, "Lisaaeg", fontsize=8,
                color=TEXT_2, ha="center", va="bottom", transform=ax.get_xaxis_transform())
    ax.set_xticks(ticks, labels)
    ax.tick_params(length=0)
    ax.set_xlim(0, end_t)
    ax.set_ylim(0, None)
    ax.set_ylabel("Kumulatiivne xG")
    ax.grid(axis="y", color=GRID, linewidth=0.6)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.set_title("xG voog: millal võimalused tekkisid", loc="left", fontsize=13,
                 fontweight="bold", pad=18)
    return ["xG voos on penaltid sees (penalti xG ≈ 0,78)."]


# ------------------------------------------------------------------ 3. söötude võrk
def pass_network(ax, con, match_id: int, team_id: int, color: str) -> list[str]:
    """Algkoosseisu söötude võrk kuni meeskonna 1. vahetuseni.
    Sõlm = mängija keskmine asukoht (söötude algus + vastuvõtt), suurus = söötudes osalemine.
    Joon = mängijapaari õnnestunud söödud mõlemas suunas kokku, ainult kui >= MIN_PASSES_LINK."""
    subs = _rows(con, """SELECT match_minute AS t, period AS p, clock_minute AS c
                         FROM report.substitutions WHERE match_id = ? AND team_id = ?
                         ORDER BY match_minute LIMIT 1""", [match_id, team_id])
    sub = subs[0] if subs else {"t": None, "p": None, "c": None}
    cutoff = sub["t"] if sub["t"] is not None else 1e9

    nodes = _rows(con, """
        WITH ok AS (SELECT * FROM report.passes
                    WHERE match_id = ? AND team_id = ? AND completed
                      AND recipient_id IS NOT NULL AND match_minute < ?),
        touches AS (SELECT player_id AS pid, x, y FROM ok
                    UNION ALL SELECT recipient_id, end_x, end_y FROM ok)
        SELECT t.pid, avg(t.x) AS x, avg(t.y) AS y, count(*) AS n, p.jersey_no, p.short_name
        FROM touches t JOIN report.players p ON p.match_id = ? AND p.player_id = t.pid AND p.starting
        GROUP BY ALL""", [match_id, team_id, cutoff, match_id])
    links = _rows(con, """
        SELECT least(player_id, recipient_id) AS a, greatest(player_id, recipient_id) AS b, count(*) AS n
        FROM report.passes
        WHERE match_id = ? AND team_id = ? AND completed AND recipient_id IS NOT NULL AND match_minute < ?
        GROUP BY 1, 2 HAVING count(*) >= ?""", [match_id, team_id, cutoff, MIN_PASSES_LINK])
    total = _rows(con, """SELECT count(*) AS n FROM report.passes WHERE match_id = ? AND team_id = ?
                          AND completed AND match_minute < ?""", [match_id, team_id, cutoff])[0]["n"]

    pitch = VerticalPitch(**PITCH_KW)
    pitch.draw(ax=ax)
    pos = {n["pid"]: n for n in nodes}
    max_link = max((lk["n"] for lk in links), default=1)
    for lk in links:
        if lk["a"] in pos and lk["b"] in pos:
            a, b = pos[lk["a"]], pos[lk["b"]]
            pitch.lines(a["x"], a["y"], b["x"], b["y"], ax=ax, color=color,
                        lw=1 + 6 * lk["n"] / max_link, alpha=0.35 + 0.5 * lk["n"] / max_link, zorder=1)
    max_n = max((n["n"] for n in nodes), default=1)
    for n in nodes:
        pitch.scatter(n["x"], n["y"], s=250 + 650 * n["n"] / max_n, ax=ax, color=color,
                      edgecolor="white", linewidth=2, zorder=2)
        pitch.annotate(str(n["jersey_no"]), (n["x"], n["y"]), ax=ax, ha="center", va="center",
                       fontsize=10, fontweight="bold", color="white", zorder=3)

    name = _rows(con, "SELECT team FROM report.players WHERE team_id = ? LIMIT 1", [team_id])[0]["team"]
    window = (f"kuni 1. vahetuseni ({fmt_minute(sub['p'], sub['c'])})" if sub["t"] is not None
              else "terve mäng")
    ax.set_title(f"{name}: söötude võrk", loc="left", fontsize=13, fontweight="bold", pad=18)
    ax.text(0.0, 1.0, f"{window} · {total} õnnestunud söötu · ründab üles",
            transform=ax.transAxes, fontsize=10, color=TEXT_2, va="bottom", ha="left")
    notes = [f"{name} söötude võrk {window}; jooned ainult paaridel, kes vahetasid ≥ {MIN_PASSES_LINK} söötu."]
    if sub["t"] is not None and sub["t"] < 45:
        notes.append(f"{name}: vahetus juba enne 45. minutit → võrk põhineb lühikesel ajal, tõlgenda ettevaatlikult.")
    return notes


# ------------------------------------------------------------------ 4. statistikatabel
STAT_SQL = """
WITH s AS (SELECT team_id,
                  sum(xg) AS xg, sum(xg) FILTER (WHERE NOT is_penalty) AS xg_np,
                  count(*) AS shots, count(*) FILTER (WHERE on_target) AS on_target
           FROM report.shots WHERE match_id = $m GROUP BY 1),
     p AS (SELECT team_id, count(*) AS passes, avg(completed::INT) * 100 AS pass_pct
           FROM report.passes WHERE match_id = $m GROUP BY 1),
     g AS (SELECT team_id, count(*) AS goals FROM report.goals WHERE match_id = $m GROUP BY 1)
SELECT p.team_id, coalesce(g.goals, 0) AS goals, s.xg, s.xg_np, s.shots, s.on_target,
       p.passes, p.pass_pct
FROM p LEFT JOIN s USING (team_id) LEFT JOIN g USING (team_id)
"""
STAT_ROWS = [("xG", "xg", "{:.2f}"), ("xG ilma penaltiteta", "xg_np", "{:.2f}"),
             ("Löögid", "shots", "{:d}"), ("Löögid raami", "on_target", "{:d}"),
             ("Söödud", "passes", "{:d}"), ("Söötude täpsus", "pass_pct", "{:.0f}%")]


def team_stats(con, match_id: int) -> dict[int, dict]:
    """Meeskondade põhinäitajad. Sama funktsioon sobib AI-kihi tööriistaks."""
    return {r["team_id"]: r for r in _rows(con, STAT_SQL, {"m": match_id})}


def stats_table(ax, con, match_id: int) -> list[str]:
    m = match_info(con, match_id)
    st = team_stats(con, match_id)
    h, a = st[m["home_team_id"]], st[m["away_team_id"]]
    ax.axis("off")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, len(STAT_ROWS) + 1.2)
    y = len(STAT_ROWS) + 0.6
    for x, team, col, ha in [(0.02, m["home_team"], HOME_COLOR, "left"),
                             (0.98, m["away_team"], AWAY_COLOR, "right")]:
        ax.text(x, y, team, ha=ha, va="center", fontsize=12, fontweight="bold")
        ax.plot([x, x + (0.25 if ha == "left" else -0.25)], [y - 0.35] * 2, color=col, lw=4,
                solid_capstyle="round")
    for i, (label, key, fmt) in enumerate(STAT_ROWS):
        y = len(STAT_ROWS) - i - 0.3
        hv, av = h[key] or 0, a[key] or 0
        ax.text(0.5, y, label, ha="center", va="center", fontsize=11, color=TEXT_2)
        ax.text(0.02, y, fmt.format(hv), ha="left", va="center", fontsize=13,
                fontweight="bold" if hv > av else "normal")
        ax.text(0.98, y, fmt.format(av), ha="right", va="center", fontsize=13,
                fontweight="bold" if av > hv else "normal")
        ax.plot([0, 1], [y - 0.5, y - 0.5], color=GRID, lw=0.6)
    return ["Löögid raami = Goal, Saved, Saved To Post. Söötude täpsus: tulemusega 'Unknown' söödud välja."]


# ------------------------------------------------------------------ päis
def header(ax, con, match_id: int):
    m = match_info(con, match_id)
    goals = _rows(con, """SELECT g.*, p.short_name FROM report.goals g LEFT JOIN report.players p
                          ON p.match_id = g.match_id AND p.player_id = (
                             SELECT player_id FROM report.shots s WHERE s.match_id = g.match_id
                             AND s.match_minute = g.match_minute AND s.is_goal LIMIT 1)
                          WHERE g.match_id = ? ORDER BY g.match_minute""", [match_id])
    score = {m["home_team_id"]: 0, m["away_team_id"]: 0}
    scorers = {m["home_team_id"]: [], m["away_team_id"]: []}
    for g in goals:
        score[g["team_id"]] += 1
        who = "omavärav" if g["own_goal"] else (g["short_name"] or g["player"]).split()[-1]
        scorers[g["team_id"]].append(f"{who} {fmt_minute(g['period'], g['clock_minute'])}"
                                     + (" (pen)" if g["is_penalty"] else ""))
    ax.axis("off")
    meta = " · ".join(str(v) for v in [m.get("competition"), m.get("stage"), m.get("date"),
                                       m.get("stadium")] if v)
    ax.text(0.5, 0.95, meta, ha="center", va="top", fontsize=11, color=TEXT_2, transform=ax.transAxes)
    ax.text(0.5, 0.55, f"{score[m['home_team_id']]} – {score[m['away_team_id']]}", ha="center",
            va="center", fontsize=34, fontweight="bold", transform=ax.transAxes)
    for x, tid, team, col, ha in [(0.40, m["home_team_id"], m["home_team"], HOME_COLOR, "right"),
                                  (0.60, m["away_team_id"], m["away_team"], AWAY_COLOR, "left")]:
        ax.text(x, 0.58, team, ha=ha, va="center", fontsize=24, fontweight="bold", transform=ax.transAxes)
        ax.plot([x, x + (-0.12 if ha == "right" else 0.12)], [0.38, 0.38], color=col, lw=5,
                solid_capstyle="round", transform=ax.transAxes)
        ax.text(x, 0.18, ", ".join(scorers[tid]), ha=ha, va="center", fontsize=10, color=TEXT_2,
                transform=ax.transAxes)
    if m.get("periods_played", 2) > 2:
        ax.text(0.5, 0.18, "pärast lisaaega", ha="center", va="center", fontsize=10, color=TEXT_2,
                transform=ax.transAxes)


# ------------------------------------------------------------------ kogu leht
def match_report(match_id: int, out: Path | None = None) -> Path:
    con = duckdb.connect(str(DB_PATH), read_only=True)
    m = match_info(con, match_id)
    cols = team_colors(m)
    home, away = m["home_team_id"], m["away_team_id"]

    fig = plt.figure(figsize=(16, 17), facecolor="white")
    notes: list[str] = ["Penaltiseeria ei ole raportis."]
    header(fig.add_axes([0.03, 0.905, 0.94, 0.085]), con, match_id)
    notes += pass_network(fig.add_axes([0.03, 0.455, 0.30, 0.41]), con, match_id, home, cols[home])
    notes += stats_table(fig.add_axes([0.37, 0.56, 0.26, 0.24]), con, match_id)
    notes += pass_network(fig.add_axes([0.67, 0.455, 0.30, 0.41]), con, match_id, away, cols[away])
    notes += shotmap(fig.add_axes([0.03, 0.15, 0.30, 0.25]), con, match_id, home, cols[home])
    notes += xg_flow(fig.add_axes([0.39, 0.175, 0.20, 0.20]), con, match_id)
    notes += shotmap(fig.add_axes([0.67, 0.15, 0.30, 0.25]), con, match_id, away, cols[away])
    shotmap_legend(fig.add_axes([0.03, 0.125, 0.94, 0.02]))

    foot = fig.add_axes([0.03, 0.01, 0.94, 0.10])
    foot.axis("off")
    foot.text(0, 1, "Mida välja jäeti ja kuidas lugeda", fontsize=10, fontweight="bold", va="top")
    foot.text(0, 0.78, "\n".join(f"• {n}" for n in notes), fontsize=8.5, color=TEXT_2, va="top",
              linespacing=1.5)
    foot.text(1, 0, f"Andmed: {m['source']} (mäng {match_id}) · numbrid arvutatud DuckDB-st",
              fontsize=8, color=TEXT_2, ha="right", va="bottom")

    out = out or OUT_DIR / f"match_report_{match_id}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=150, facecolor="white")
    plt.close(fig)
    con.close()
    return out


if __name__ == "__main__":
    mid = int(sys.argv[1]) if len(sys.argv) > 1 else 3869685
    print(f"Valmis: {match_report(mid)}")
