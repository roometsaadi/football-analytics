# Faas 1 – tehnilised märkmed ja lõksud

Demomäng: SkillCorner Open Data, Brisbane Roar 2–3 Adelaide United (A-League, id 1874553).
Väravad: 5' Jelacic (BRI), 32' Mauk (ADE, kiire vastarünnak), 42' O'Shea (BRI, standard),
45' Clough (ADE, kiire vastarünnak, 2. poolaeg, löögikaader 29381), 61' Goodwin (ADE).
→ Brisbane'i 2. sissetulnud värav = 45' Clough, vastarünnakust (testküsimus samm 5).

## Samm 1 – andmete laadimine
- Tracking-fail on Git LFS-is: `git clone` ja `kloppy.skillcorner.load_open_data()` annavad 133-baidise viite.
  Päris fail: `https://media.githubusercontent.com/media/SkillCorner/opendata/master/data/matches/<id>/<id>_tracking_extrapolated.jsonl`
  (`scripts/download_data.py` teeb seda).
- Tracking 10 fps, väljak 105×68 m.

## Andmekvaliteet (telepildi tracking)
- Keskmiselt 12–13 mängijat 22-st pildil; 58% asukohtadest nähtud, 42% hinnatud (`is_detected=false`).
- Kõiki 22 ei olnud kaadris mitte kunagi. Pall tuvastatud 82% ajast.
- Kordused/lähivõtted → kaadrid tühjad. Trackingus 74 min 97-st (~24% puudu, enamasti seisakud).
- Kloppy 3.19 EI säilita `is_detected` lippu → loeme trackingu toorfailist ise.
- Avatud küsimus (analüütikule): kas SkillCorner töötleb teleülekannet või Veo panoraamvideot?

## Samm 2 – Dynamic Events ↔ tracking
- Seos: sündmuse `frame_start` / `frame_end` = trackingu `frame`. Klapib (pall keskm. 1,2 m pallivaldajast).
- LÕKS: sündmuste x/y on peegeldatud nii, et ründaja ründab alati vasakult paremale.
  Kui `attacking_side == right_to_left`, korruta x ja y −1-ga → `*_pitch` veerud.
- Ühes rünnakus võib olla mitu `lead_to_goal` lööki (kordusvise) → värav = `phase_index` viimane löök.
  Nummerdada alles PÄRAST duplikaatide eemaldamist.
- Koordinaadid: meetrid, nullpunkt keskel (x −52,5..52,5; y −34..34).
- Polars: `join` ei säilita järjekorda → sorteeri pärast joini.

## Samm 3 – füüsilised näitajad trackingust
- Kiirus: asukoht silutud 0,5 s aknaga, >12 m/s = viga. Tsoonid km/h: <7 / 7–15 / 15–20 / 20–25 / >25.
  Sprint = ≥1 s järjest >25 km/h. Tippkiirus = 99,5. protsentiil.
- Silumise tugevus jooksumaad oluliselt ei muuda (1→20 kaadrit: −5%) → müra pole probleem.
- m/min tuleb kõrge (120–145), sest puuduvad ~23 min on enamasti seisakud. Kokku-km alahinnatud.
- Nähtud lõikudes 145 m/min vs hinnatud 108 m/min → sprindid/tippkiirus hinnatud lõikudes pigem alahinnatud.
- Järeldus tootele: trackingust füüsiline = suund ja võrdlus, mitte GPS-i täpsus. PlayerData jääb vajalikuks.

## Samm 4 – DuckDB (football.duckdb)
- `raw_skillcorner.*` = tootja andmed muutmata (dynamic_events, phases_of_play).
- `main.*` = meie tootjast sõltumatu mudel; AI-kiht räägib ainult sellega:
  matches, teams, players, tracking_players, tracking_ball, physical_summary, physical_timeline, sprints
  + vaated possessions, pressing, runs, phases, goals
  + makro `snapshot(frame)` = kõik 22 mängijat + pall ühel kaadril.
- Igal tabelil COMMENT (eesti keeles) → LLM loeb skeemi ise (`duckdb_tables()`, `duckdb_views()`).
- Uus tootja = uus raw_<tootja> skeem + vaated; main-skeem ja AI-kiht ei muutu.

## Samm 5 – AI-kiht (ai/football_tools.py + ai/mcp_server.py)
- MCP-server (mcp 2.x: `from mcp.server import MCPServer`; 1.x tagavara FastMCP). 8 tööriista.
- Serveri juhised: ära arvuta ise, too välja andmekvaliteet, eralda fakt ja tõlgendus.
- LÕKS: "pallist värava pool" x-telje järgi on eksitav, kui pall on otsajoone lähedal (tsenderdus).
  Järgmine versioon: mõõda kaugust väravani, mitte ainult x-telge.

### Testküsimuse vastus (Brisbane'i 2. sissetulnud värav, 45:37)
- Värav 38 s pärast 2. poolaja algust; rünnak 15,8 s, 5 söötu.
- Pallikaotus: O'Shea ebaõnnestunud sööt Waddinghamile keskjoonel, kõrge surve all.
- Kaotuse hetkel kõik 10 Brisbane'i väljakumängijat pallist värava pool, kaitseliin 25 m → arvuline puudus EI olnud põhjus.
- Võtmehetk: Kitto (Adelaide vasakkaitsja) sai palli keskel ilma surveta (lähim Caletti 11,4 m), viis mängu üle Folamile (vaba, 10,5 m).
- Tsenderduse hetkel 10 kaitsjat vs 6 ründajat alal, aga Clough 3,9 m ja Mauk 5,6 m vaba, mõlema lähim kaitsja C. Brown
  (üks kaitsja kahe jooksja vahel). Clough lõi esimese löögi järel kordusvise.
- Brisbane'i kaitseliin jooksis tagasi ~20 m, tipp 18–23 km/h (mitte sprint); keskkaitsjad pildil ainult 37–46% ajast.

## Samm 6 – matširaport (StatsBomb, 2022 MM finaal)
- Plaan McKay Johnsi kursuse Project 1 järgi: söötude võrgud + tabel + löögikaardid + xG voog ühel lehel.
- LÕKS: kloppy tuletab ühest StatsBombi sündmusest lisasündmusi (`out-…` palli väljaminek, `duel-…`,
  `interception-…`, vea juures kaart sama id-ga) ja annab neile SAMA toor-JSON-i. Ilma filtrita oli lööke
  31 asemel 39 ja osa löökide asukohaks tuli värava joon. Reegel: hoia ainult sündmus, mille id = toor-JSON-i id.
  Kontroll StatsBombi toorfaili vastu: 4386 sündmust, löögid 20 + 10, xG 2,76 ja 2,27 → klapib.
- StatsBombi `minute` on 0-põhine (22 = 23. minut). Lisaaeg: 45+2 kuju.
- Pidev aeg (`match_minute`): iga periood algab eelmise TEGELIKU lõpu pealt → lisaaeg ei kattu järgmise poolajaga.
- StatsBombis ründab tegutsev meeskond alati +x suunas (nagu SkillCorneri sündmustes).
- Prantsusmaa 1. vahetus 41' → söötude võrk lühikesest ajast; raport ütleb selle ise välja.
- Kumulatiivse xG voos on penaltid sees, löögikaardil mitte (tabelis mõlemad read).
