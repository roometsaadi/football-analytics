# Football analytics – faas 1 prototüüp

Tootjast sõltumatu jalgpalliandmete kiht + omad mõõdikud koodina + AI-kiht (Claude MCP kaudu).
Treener küsib tavakeeles („Miks lasime teise värava sisse?“), Claude kutsub tööriistu,
tööriistad arvutavad andmebaasist. **LLM ei arvuta numbreid ise.**

Demoandmed: SkillCorner Open Data, Brisbane Roar 2–3 Adelaide United (A-League, mäng 1874553).

## Ülesehitus

```
SkillCorner (tracking + Dynamic Events)
      │  scripts/download_data.py
      ▼
pipeline/step1–3   puhastus, koordinaatide ühtlustamine, füüsilised näitajad
      │
      ▼
football.duckdb    raw_skillcorner.*  = tootja andmed muutmata
                   main.*             = meie mudel (AI räägib ainult sellega)
      │
      ▼
ai/football_tools.py   jalgpallimõõdikud koodina
ai/mcp_server.py       samad tööriistad Claude'ile (MCP)
```

| Kaust / fail | Mis teeb |
|---|---|
| `scripts/download_data.py` | Laeb mängu failid alla (tracking on Git LFS-is, vt docs) |
| `scripts/build_all.sh` | Ehitab kõik nullist kuni `football.duckdb`-ni |
| `pipeline/step1_load.py` | Kontroll: mäng kloppyga sisse |
| `pipeline/step2_events_tracking.py` | Sündmused + tracking → Parquet; sündmuste koordinaatide peegeldus |
| `pipeline/step3_physical.py` | Kiirused, tsoonid, sprindid, 15-min ajarida |
| `pipeline/step4_duckdb.py` | DuckDB: tabelid, vaated, `snapshot(frame)`, eestikeelsed kirjeldused |
| `ai/football_tools.py` | 8 tööriista (allpool) |
| `ai/mcp_server.py` | MCP-server |
| `pipeline/sb_load.py` | StatsBombi sündmused → `raw_statsbomb.*` + `report.*` |
| `report/match_report.py` | Matširaport ühel lehel (PNG) |
| `docs/faas1-markmed.md` | Lõksud, andmekvaliteet, testküsimuse vastus |

## Käivitamine

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
bash scripts/build_all.sh          # ~1 min, laeb ~95 MB andmeid
```

## Claude Desktopi külge

Settings → Developer → Edit Config → `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "football-analytics": {
      "command": "/TEE/football-analytics/.venv/bin/python",
      "args": ["/TEE/football-analytics/ai/mcp_server.py"]
    }
  }
}
```

Taaskäivita Claude Desktop ja küsi: **„Miks lasi Brisbane sisse teise värava?“**
Võrdle vastust failiga `docs/faas1-markmed.md` (esimene hindamiskomplekti test).

## Tööriistad

| Tööriist | Mida annab |
|---|---|
| `describe_data` | Tabelid, vaated, tähendused |
| `query` | Vaba SELECT (ainult lugemine, max 200 rida) |
| `list_goals` | Väravad |
| `goal_buildup` | Värava eellugu: pallikaotus → löök, sündmused, võtmekaadrid |
| `defensive_shape` | Kaitse kuju: mitu pallist tagapool, liini kõrgus, laius/pikkus |
| `marking` | Iga ründaja lähim kaitsja ja kaugus |
| `recovery_runs` | Tagasijooksud: kaugus oma väravast, kiirused |
| `player_physical` | Mängija füüsilised näitajad |

## Matširaport (StatsBomb)

Üks lehekülg ühe mängu kohta: söötude võrgud, statistikatabel, löögikaardid ja xG voog.
Demo: 2022 MM finaal (StatsBomb Open Data, mäng 3869685).

```bash
python pipeline/sb_load.py 3869685      # sündmused -> raw_statsbomb.* + report.*
python report/match_report.py 3869685   # -> reports/match_report_3869685.png
```

![Matširaport](docs/img/match_report_3869685.png)

- Iga graafik on eraldi funktsioon (`shotmap`, `xg_flow`, `pass_network`, `stats_table`), mis joonistab
  etteantud `ax`-ile ja tagastab märkused selle kohta, mida välja jäeti. Need kuvatakse lehe allservas.
- Analüütiku reeglid koodis: penaltid löögikaardilt välja, söötude võrk kuni 1. vahetuseni ja joon ainult
  ≥ 4 söödu korral, söödud tulemusega `Unknown` välja, penaltiseeria välja.
- `report.*` skeemis mahub mitu mängu kõrvuti (laadimine kustutab ainult sama mängu read).
- Koordinaadid samad mis `main`-skeemis: meetrid, (0,0) keskel.

## Teadaolevad puudused (järgmine versioon)

- `defensive_shape.goal_side_of_ball` mõõdab ainult x-telge → eksitav, kui pall on otsajoone lähedal (tsenderdus).
- Füüsilised näitajad on telepildi trackingust: ~42% asukohtadest hinnatud, ~24% mänguajast puudub.
- Üks mäng korraga (MATCH_ID skriptides kõvasti kirjas).
