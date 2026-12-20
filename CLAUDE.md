# CLAUDE.md

Jalgpallianalüütika: tootjast sõltumatu andmekiht (`raw_<tootja>` → `main` → mõõdikud → AI-kiht).
Faas 1 (SkillCorner → DuckDB → MCP) on `pipeline/`, `ai/`, `scripts/`. Videoosa on `video/`.
Täielik taust ja etapid: `docs/` ja üleandmisdokument HANDOFF.md (Roometi käes).

## Reeglid
1. Suhtle eesti keeles, lihtsalt ja konkreetsete näidetega.
2. Tee **üks etapp korraga**, näita tulemust ja oota kinnitust.
3. LLM ei arvuta numbreid. Iga number tuleb koodist, mida saab uuesti käivitada.
4. **Videot, klippe, kaadreid, SkillCorneri/Wyscouti faile ja mudelifaile ei tohi Giti panna** (vt `.gitignore`).
   Osa mängijaid on alaealised ja jagamise luba on kinnitamata.
5. Video ei lähe arvutist välja (Colab, renditud graafikakaart, pilv) ilma Roometi loata.
6. Ära häälesta meetodit SkillCorneriga klappima. Kui häälestad, kontrolli jooksudel, mida häälestamisel ei kasutatud.
7. Eralda alati: **mõõdetud**, **teise allika väide**, **oletus**.

## Videoosa
- Tööriistad ja PnLCalib: `~/jalgpall-video` (paigaldus `video/paigalda.sh`). PnLCalib on GPL: hoia eraldi, käivita eraldi protsessina.
- Klipid: `~/Desktop/paide-klipid/`. Aeg täisvideos = SkillCorneri `frame / 10`. Ekraanikella ära kasuta.
- Selles Macis pole Homebrew'd: Python 3.12 on `uv`-ga (`~/.local/bin/python3.12`), ffmpeg on `imageio-ffmpeg` paketist, link `~/jalgpall-video/bin/ffmpeg`.
- **Üks käsk (etapp 4):** `~/jalgpall-video/venv/bin/python video/mooda.py VIDEO.mp4 --algus S --lopp S --klikk x,y`
  (`--eelvaade` annab ruudustikuga kaadri kliki leidmiseks; ilma `--klikk`-ita avaneb klõpsamisaken). ~18 min jooksu kohta Macis.
- Mängija tuvastamine SkillCorneri järgi: `video/sc_asukoht.py` (SC sündmuste x/y -> pikslid). SC failid on `~/Downloads/`, mitte Gitis.
- Ahel (klipi seadistus `video/klipid/<clip_id>.json`, väljund `~/jalgpall-video/work/<clip_id>/`, repo-väline):
  `calibrate.py` → `sam_track.py` → `track.py --meetod sam` → `speed.py` → `render.py`; `evaluate.py` võrdleb SkillCorneriga (viited `~/jalgpall-video/andmed/`, mitte Gitis).
- Test (~2 min, puhtas kaustas): `~/jalgpall-video/venv/bin/python -m pytest video/test_moodikud.py -v`
- `video/katse/` on etapi 0 algne katse kood, ainult võrdluseks.
