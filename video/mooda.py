"""Üks käsk: video + ajavahemik + klikk mängijal -> kiiruse tabel ja märgistatud klipp.

    python video/mooda.py VIDEO.mp4 --algus 3930.8 --lopp 3935.7 --klikk 63,421

--algus, --lopp  jooksu algus ja lõpp sekundites selles videos (ekraanikella ära kasuta)
--klikk x,y      mängija särgi punkt pikslites kaadris --algus hetkel
                 (puudub -> avaneb aken, kus saad mängijal klõpsata)
--eelvaade       salvestab ainult --algus kaadri pikslite ruudustikuga ja lõpetab

Teeb järjest: kaadrid -> väljaku kalibreerimine (PnLCalib + taustapunktid) -> SAM 3 jälgimine
-> kiirus -> märgistatud klipp. Kõik jääb arvutisse kausta ~/jalgpall-video/work/<id>/.
"""
import argparse, json, pathlib, re, subprocess, sys
import cv2, numpy as np
import common as c

ENNE_S, PARAST_S = 0.5, 1.0   # varu enne ja pärast jooksu (silumine vajab mõlemat)
KOOD = pathlib.Path(__file__).parent


def kaader_ajal(video, t):
    v = cv2.VideoCapture(video); v.set(cv2.CAP_PROP_POS_MSEC, t * 1000); ok, im = v.read()
    if not ok: raise SystemExit(f'Ei saanud videost kaadrit ajal {t} s')
    return im, v.get(cv2.CAP_PROP_FPS)


def ruudustik(im):
    im = im.copy(); h, w = im.shape[:2]
    for x in range(0, w, 50):
        cv2.line(im, (x, 0), (x, h), (255, 255, 255) if x % 100 == 0 else (150, 150, 150), 1)
        if x % 100 == 0: cv2.putText(im, str(x), (x + 2, 12), 0, .35, (255, 255, 0), 1)
    for y in range(0, h, 50):
        cv2.line(im, (0, y), (w, y), (255, 255, 255) if y % 100 == 0 else (150, 150, 150), 1)
        if y % 100 == 0: cv2.putText(im, str(y), (2, y - 2), 0, .35, (255, 255, 0), 1)
    return im


def kusi_klikk(im):
    sk = 2; nait = cv2.resize(im, None, fx=sk, fy=sk, interpolation=cv2.INTER_CUBIC); punkt = []
    def hiir(ev, x, y, *_):
        if ev == cv2.EVENT_LBUTTONDOWN: punkt[:] = [x // sk, y // sk]
    cv2.namedWindow('Klõpsa mängija särgil, siis Enter (Esc = katkesta)'); cv2.setMouseCallback('Klõpsa mängija särgil, siis Enter (Esc = katkesta)', hiir)
    while True:
        k = nait.copy()
        if punkt: cv2.circle(k, (punkt[0] * sk, punkt[1] * sk), 8, (0, 255, 255), 2)
        cv2.imshow('Klõpsa mängija särgil, siis Enter (Esc = katkesta)', k); key = cv2.waitKey(30)
        if key == 27: sys.exit('Katkestatud')
        if key in (13, 10) and punkt: break
    cv2.destroyAllWindows(); return punkt


def kaivita(skript, cfg_fail, *args):
    print(f'\n--- {skript} ---', flush=True)
    subprocess.run([sys.executable, str(KOOD / skript), str(cfg_fail), *args], check=True, cwd=KOOD)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('video'); ap.add_argument('--algus', type=float, required=True); ap.add_argument('--lopp', type=float, required=True)
    ap.add_argument('--klikk', help='x,y pikslites --algus kaadris'); ap.add_argument('--id', help='töökausta nimi (vaikimisi video nimi + algus)')
    ap.add_argument('--seade', default='mps', help='PnLCalibi seade: mps, cpu, cuda:0'); ap.add_argument('--eelvaade', action='store_true')
    A = ap.parse_args()
    video = str(pathlib.Path(A.video).expanduser().resolve())
    if not pathlib.Path(video).exists(): raise SystemExit(f'Videot pole: {video}')
    if A.lopp <= A.algus: raise SystemExit('--lopp peab olema suurem kui --algus')
    cid = A.id or re.sub(r'[^A-Za-z0-9]+', '_', pathlib.Path(video).stem)[:40].strip('_') + f'_{A.algus:.1f}'.replace('.', '_')
    w = c.too_kaust({'clip_id': cid})
    im, fps = kaader_ajal(video, A.algus)
    if A.eelvaade:
        f = w / 'eelvaade.png'; cv2.imwrite(str(f), cv2.resize(ruudustik(im), None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC))
        print('Eelvaade:', f, '(ruudustiku numbrid on pikslid, mida --klikk ootab)'); return
    if A.klikk: x, y = (int(round(float(v))) for v in A.klikk.split(','))
    else: x, y = kusi_klikk(im); print(f'klikk: {x},{y}')
    fps = int(round(fps))
    cfg = dict(clip_id=cid, video=video, klipi_algus_s=0.0, loike_algus_klipis_s=round(A.algus - ENNE_S, 3),
               loike_kestus_s=round(A.lopp - A.algus + ENNE_S + PARAST_S, 3), fps=fps, moote_loik_s=[A.algus, A.lopp],
               klikk=dict(kaader=int(round(ENNE_S * fps)), x=x, y=y), sark=None,
               markus=f'Loodud mooda.py-ga. Käsk: mooda.py {A.video} --algus {A.algus} --lopp {A.lopp} --klikk {x},{y}')
    cfg_fail = w / 'seadistus.json'; cfg_fail.write_text(json.dumps(cfg, ensure_ascii=False, indent=1))
    kaivita('calibrate.py', cfg_fail, '--seade', A.seade)
    kaivita('sam_track.py', cfg_fail)
    kaivita('track.py', cfg_fail, '--meetod', 'sam')
    kaivita('speed.py', cfg_fail)
    kaivita('render.py', cfg_fail)
    r = json.loads((w / 'kiirus.json').read_text())
    print(f"""
================ TULEMUS ================
Lõik            {A.algus} - {A.lopp} s ({A.lopp - A.algus:.1f} s)
Keskmine kiirus {r['kesk_kmh']:.1f} km/h
Läbitud tee     {r['tee_m']:.1f} m (otse {r['otse_m']:.1f} m)
Tippkiirus      {r['tipp_05s_kmh']:.1f} km/h (0,5 s keskmine, ajal {r['tipp_05s_aeg_s']} s)
Nähtav          {r['nahtavus_pct']:.0f}% kaadritest ({r['kaadreid_nahtav']}/{r['kaadreid_loigus']})
Hoiatused       {'; '.join(r['hoiatused']) or 'puuduvad'}
Klipp           {w / (cid + '_kiirus.mp4')}
Tabelid         {w / 'kiirus.csv'}, {w / 'asukohad.csv'}
=========================================
Vaata klipp üle: kast peab kogu aeg olema õigel mängijal.""")


if __name__ == '__main__':
    main()
