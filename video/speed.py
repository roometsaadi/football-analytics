"""Mängija asukoht meetrites ja kiirus.

    python video/speed.py video/klipid/correa_3005.json [--kaamera auto|kasitsi]

Reeglid: mõõtepunkt tuleb track.py-st (vaikimisi õlajoon 1,45 m kõrgusel),
asukoht silutakse 1 s aknaga (kohalik ruutfunktsioon), tippkiirus = suurim 0,5 s keskmine,
üle 12 m/s = viga (märgitakse hoiatusena, numbreid ei muudeta).

Väljund <töökaust>/:
  asukohad.csv  ühine formaat: clip_id, frame, t, x_px, y_px, x_m, y_m, conf, visible
                (t = sekund täisvideos, x_px/y_px = mõõtepunkt, x_m/y_m silumata)
  kiirus.csv    silutud asukoht ja kiirus igas nähtavas kaadris
  kiirus.json   kokkuvõte mõõtelõigu kohta
"""
import argparse, csv, json
import numpy as np
import common as c

SILUMINE_S = 1.0
TIPP_AKEN_S = (.5, 1.)
MAX_MS = 12.


def loe_rada(fail):
    with open(fail) as fh:
        return [r for r in csv.DictReader(fh)]


def silu(t, X, w):
    """kohalik ruutfunktsioon aknas w sekundit: tagastab silutud asukoha ja kiiruse (m/s)"""
    S = []; V = []
    for a in t:
        m = np.abs(t - a) <= w / 2 + 1e-6
        k = [np.polyfit(t[m] - a, X[m, d], min(2, m.sum() - 1)) for d in (0, 1)]
        S.append([k[0][-1], k[1][-1]]); V.append([k[0][-2], k[1][-2]])
    return np.array(S), np.array(V)


def arvuta(cfg, kam, rada):
    nah = [r for r in rada if r['visible'] == '1']
    k = np.array([int(r['frame']) for r in nah]); t, t_video = c.kaadri_aeg(cfg, k)
    U = np.array([[float(r['mp_x']), float(r['mp_y'])] for r in nah])        # mõõtepunkt (track.py)
    Z = np.array([float(r['mp_z']) for r in nah])
    X = np.array([kam.back(i, u[None], z)[0][:2] for i, u, z in zip(k, U, Z)])
    S, V = silu(t, X, SILUMINE_S)
    ip = lambda q: np.array([np.interp(q, t, S[:, 0]), np.interp(q, t, S[:, 1])])
    a, b = c.moote_loik_klipis(cfg)
    Q = ip(np.arange(a, b + 1e-6, .1)).T
    L = float(np.linalg.norm(np.diff(Q, axis=0), axis=1).sum()); D = float(np.linalg.norm(Q[-1] - Q[0]))
    tipp = lambda w: max((np.linalg.norm(ip(s + w) - ip(s)) / w * 3.6, s + w / 2) for s in np.arange(t[0], t[-1] - w, .033))
    kmh = np.linalg.norm(V, axis=1) * 3.6
    koik = np.array([int(r['frame']) for r in rada]); tk = koik / cfg['fps']
    loigus = (tk >= a - 1e-6) & (tk <= b + 1e-6); nah_loigus = (t >= a - 1e-6) & (t <= b + 1e-6)
    px = np.array([float(r['px']) for r in nah]); conf = np.minimum(1., px / np.median(px))
    hoiatused = []
    if kmh.max() > MAX_MS * 3.6: hoiatused.append(f'silutud kiirus ületab {MAX_MS} m/s (max {kmh.max():.1f} km/h): tõenäoliselt jälgimisviga')
    if nah_loigus.sum() < loigus.sum() * .7: hoiatused.append('mängija on alla 70% lõigust nähtav')
    t05, s05 = tipp(TIPP_AKEN_S[0]); t1, _ = tipp(TIPP_AKEN_S[1])
    kokku = dict(clip_id=cfg['clip_id'], moote_loik_s=cfg['moote_loik_s'],
                 kesk_kmh=round(L / (b - a) * 3.6, 2), tee_m=round(L, 2), otse_m=round(D, 2),
                 tipp_05s_kmh=round(float(t05), 2), tipp_05s_aeg_s=round(float(s05 + t_video[0] - t[0]), 2), tipp_1s_kmh=round(float(t1), 2),
                 nahtavus_pct=round(100 * nah_loigus.sum() / loigus.sum(), 1), kaadreid_nahtav=int(nah_loigus.sum()), kaadreid_loigus=int(loigus.sum()),
                 myra_m=[round(float(v), 3) for v in np.std(X - S, axis=0)], algus_m=Q[0].round(2).tolist(), lopp_m=Q[-1].round(2).tolist(),
                 hoiatused=hoiatused)
    return kokku, dict(k=k, t=t, t_video=t_video, U=U, X=X, S=S, kmh=kmh, conf=conf)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('seadistus'); ap.add_argument('--kaamera', default='auto', choices=['auto', 'kasitsi']); ap.add_argument('--too')
    A = ap.parse_args()
    cfg = c.lae(A.seadistus); w = c.too_kaust(cfg, A.too)
    kam = c.Kaamera.lae(c.kaamera_fail(w, A.kaamera)); rada = loe_rada(w / 'rada.csv')
    kokku, d = arvuta(cfg, kam, rada); kokku['kaamera'] = A.kaamera
    rida = {int(k): j for j, k in enumerate(d['k'])}
    with open(w / 'asukohad.csv', 'w', newline='') as fh:
        wr = csv.writer(fh); wr.writerow(['clip_id', 'frame', 't', 'x_px', 'y_px', 'x_m', 'y_m', 'conf', 'visible'])
        for r in rada:
            i = int(r['frame']); tv = c.kaadri_aeg(cfg, i)[1]
            if i in rida:
                j = rida[i]; wr.writerow([cfg['clip_id'], i, f'{tv:.3f}', *d['U'][j].round(2), *d['X'][j].round(3), round(float(d['conf'][j]), 2), 1])
            else: wr.writerow([cfg['clip_id'], i, f'{tv:.3f}', '', '', '', '', 0, 0])
    with open(w / 'kiirus.csv', 'w', newline='') as fh:
        wr = csv.writer(fh); wr.writerow(['clip_id', 'frame', 't', 'x_m_silutud', 'y_m_silutud', 'kiirus_kmh'])
        for j, i in enumerate(d['k']): wr.writerow([cfg['clip_id'], int(i), f"{d['t_video'][j]:.3f}", *d['S'][j].round(3), round(float(d['kmh'][j]), 2)])
    (w / 'kiirus.json').write_text(json.dumps(kokku, ensure_ascii=False, indent=1))
    print(json.dumps(kokku, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
