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
- Etapi 0 test (~2 min, kogu ahel puhtas kaustas): `~/jalgpall-video/venv/bin/python -m pytest video/test_etapp0.py -v`
