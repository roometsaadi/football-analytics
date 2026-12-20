"""Ühe mängija rada pikslites, alustades ühest klikist.

    python video/track.py video/klipid/correa_3005.json [--meetod varv|sam] [--kaamera auto|kasitsi]

varv  särgi värvi järgi (seadistusfailist klikk ja värvireegel). Kaamerat kasutatakse ainult
      otsinguala leidmiseks. Mõõtepunkt: särgi ülaserv (õlajoon) 1,45 m kõrgusel.
sam   SAM 3 maskidest (enne: sam_track.py). Kaamerat ega särgi värvi ei kasuta.
      Mõõtepunkt (--sam-punkt): ola = kasti ülaservast 19% allpool, 1,45 m (vaikimisi);
      jalad = kasti alaserv, 0 m; pea = kasti ülaserv, 1,80 m.
      19% = (1,80 - 1,45) / 1,80, eeldusel et mängija on ~1,80 m (oletus, jooksuasend madaldab).
Väljund: <töökaust>/rada.csv (kaader, nähtav, kese, kast, mõõtepunkt mp_x, mp_y, mp_z).
"""
import argparse, csv
import cv2, numpy as np
import common as c

Z_KESE = 1.0        # särgi keskkoha kõrgus maast (m) jälgimise ajal
OTSING_M = 1.0      # otsinguakna poollaius meetrites
MIN_PX = 25         # väikseim särgilaik pikslites
MAX_HYPE_M = 1.2    # suurim lubatud hüpe ennustusest (m)
VOIMENDUS = .7      # kui palju uut mõõtmist usaldada
KIIRUSE_AKEN = 12   # kaadrit (±) kiiruse hindamiseks
KIIRUSE_MIN = 8     # vähemalt nii mitu leitud kaadrit aknas


def sargi_mask(c_, s):
    b, g, r = c_[..., 0], c_[..., 1], c_[..., 2]
    if s["tuup"] == "punane":
        return ((r > s["r_g_kordaja"] * g + s["r_g_lisa"]) & (r > s["r_b_kordaja"] * b) & (r > s["r_min"])).astype(np.uint8)
    raise SystemExit(f"Tundmatu särgi tüüp: {s['tuup']}")


def jalgi(IM, kam, cfg, v0):
    N = len(IM); sark = cfg["sark"]; kl = cfg["klikk"]; k0 = kl["kaader"]

    def seg(i, X):
        u = kam.proj(i, X)[0]; s = kam.px_m(i, X)
        x0, x1, y0, y1 = [int(v) for v in (u[0] - OTSING_M * s, u[0] + OTSING_M * s, u[1] - OTSING_M * s, u[1] + OTSING_M * s)]
        x0, y0 = max(x0, 0), max(y0, 0); cr = IM[i][y0:y1, x0:x1].astype(float)
        if cr.size == 0: return None
        m = sargi_mask(cr, sark)
        n, l, st, ce = cv2.connectedComponentsWithStats(cv2.dilate(m, np.ones((5, 3))))
        if n < 2: return None
        d = [np.hypot(*(ce[k] + [x0, y0] - u)) - 0.03 * st[k, 4] for k in range(1, n)]; k = 1 + int(np.argmin(d))
        yy, xx = np.nonzero((l == k) & (m > 0))
        return np.array([xx.mean() + x0, yy.mean() + y0]), (xx.min() + x0, yy.min() + y0, xx.max() + x0, yy.max() + y0), len(xx)

    pts = {}; box = {}; npx = {}
    X0 = kam.back(k0, [[kl["x"], kl["y"]]], Z_KESE)[0]

    def run(r, X, v):
        X = X.copy(); v = v.copy()
        for i in r:
            s = seg(i, X)
            if s and s[2] > MIN_PX:
                d = kam.back(i, s[0][None], Z_KESE)[0] - X
                if np.linalg.norm(d[:2]) < MAX_HYPE_M: X = X + VOIMENDUS * d; pts[i] = s[0]; box[i] = s[1]; npx[i] = s[2]
            X = X + v
            g = [k for k in pts if abs(k - i) <= KIIRUSE_AKEN]
            if len(g) > KIIRUSE_MIN:
                T = np.array([kam.back(k, pts[k][None], Z_KESE)[0] for k in g])
                v = np.r_[np.polyfit(g, T[:, :2], 1)[0] * np.sign(r[1] - r[0]), 0]
    v0 = np.array([*v0, 0.])
    run(list(range(k0, N)), X0, v0); run(list(range(k0, -1, -1)), X0, -v0)
    return pts, box, npx


def kontrollpilt(IM, kam, pts, box, fail):
    T = []
    for i in range(0, len(IM), 12):
        s = kam.proj(i, kam.back(i, pts[i][None], Z_KESE))[0] if i in pts else (0, 0)
        im = IM[i].copy()
        if i in box: b = box[i]; cv2.rectangle(im, b[:2], b[2:], (255, 0, 255), 1); cv2.circle(im, tuple(int(a) for a in pts[i]), 2, (0, 255, 255), -1)
        x, y = int(s[0]), int(s[1]); q = cv2.copyMakeBorder(im, 80, 80, 80, 80, 0)[y + 10:y + 150, x + 10:x + 150]
        q = cv2.resize(q, (280, 280)); cv2.putText(q, str(i), (5, 20), 0, .6, (255, 255, 255), 1); T.append(q)
    while len(T) % 6: T.append(np.zeros_like(T[0]))
    cv2.imwrite(str(fail), np.vstack([np.hstack(T[k:k + 6]) for k in range(0, len(T), 6)]))


OLA_Z = 1.45
SAM_PUNKT = {'ola': (.19, OLA_Z), 'jalad': (1., 0.), 'pea': (0., 1.80)}
SAM_MIN_OSA = .4    # mask väiksem kui 40% mediaanist -> mängija varjus, kaader välja


def rada_samist(w, punkt):
    with open(w / 'sam_kastid.csv') as fh: K = [r for r in csv.DictReader(fh)]
    med = np.median([float(r['px']) for r in K if float(r['px']) > 0]); osa, z = SAM_PUNKT[punkt]; read = {}
    for r in K:
        px = float(r['px'])
        if px < SAM_MIN_OSA * med: continue
        x0, y0, x1, y1 = (float(r[k]) for k in ('x0', 'y0', 'x1', 'y1'))
        read[int(r['frame'])] = [float(r['cx']), float(r['cy']), x0, y0, x1, y1, px, float(r['cx']), y0 + osa * (y1 - y0), z]
    return read


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('seadistus'); ap.add_argument('--kaamera', default='auto', choices=['auto', 'kasitsi'])
    ap.add_argument('--meetod', default='varv', choices=['varv', 'sam'])
    ap.add_argument('--sam-punkt', default='ola', choices=list(SAM_PUNKT))
    ap.add_argument('--too'); ap.add_argument('--algkiirus', default='0,0', help='esialgne liikumine m/kaader (x,y), vaikimisi 0,0')
    A = ap.parse_args()
    cfg = c.lae(A.seadistus); w = c.too_kaust(cfg, A.too); F = c.kaadrid(cfg, w)
    if A.meetod == 'sam':
        read = rada_samist(w, A.sam_punkt)
    else:
        kam = c.Kaamera.lae(c.kaamera_fail(w, A.kaamera)); IM = [cv2.imread(f) for f in F]
        pts, box, npx = jalgi(IM, kam, cfg, [float(v) for v in A.algkiirus.split(',')])
        read = {i: [*(float(v) for v in pts[i]), *box[i], npx[i], float(pts[i][0]), box[i][1], OLA_Z] for i in pts}
        kontrollpilt(IM, kam, pts, box, w / 'kontroll.jpg')
    with open(w / 'rada.csv', 'w', newline='') as fh:
        wr = csv.writer(fh); wr.writerow(['clip_id', 'frame', 'visible', 'x_px', 'y_px', 'box_x0', 'box_y0', 'box_x1', 'box_y1', 'px', 'mp_x', 'mp_y', 'mp_z'])
        for i in range(len(F)):
            wr.writerow([cfg['clip_id'], i, 1, *read[i]] if i in read else [cfg['clip_id'], i, 0] + [''] * 10)
    print(A.meetod, ': leitud', len(read), '/', len(F), 'kaadris ->', w / 'rada.csv')


if __name__ == '__main__':
    main()
