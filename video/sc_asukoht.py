"""Kanna väljaku punkt (meetrites, nt SkillCorneri x/y) pildile, et leida, kes mängija on.

    python video/sc_asukoht.py video/klipid/diawara_4336.json --t 4745.4 --xy 5.99,-22.13 [--xy ...]

--t   aeg täisvideos (s); lähim kaader valitakse
--xy  väljakupunkt meetrites (x piki väljakut, y risti). SkillCorneri sündmustes: kui
      attacking_side = right_to_left, korruta x ja y -1-ga.
Joonistab väljakujooned (kalibreerimise kontroll) ja punkti 0 m ning 1,45 m kõrgusel.
Väljund: <töökaust>/sc_<t>.png (2x suurendatud) ja punkti pikslid konsoolis.
"""
import argparse
import cv2, numpy as np
import common as c


def jooned(im, kam, i, sk):
    l, w = kam.L / 2, kam.W / 2

    def line(X):
        X = np.array([[*p, 0.] for p in X]); Z = ((X - kam.C) @ c.rot(kam.P[i, :3]).T)[:, 2]; u = kam.proj(i, X) * sk
        for k in range(len(u) - 1):
            if Z[k] > 1 and Z[k + 1] > 1 and abs(u[k:k + 2]).max() < 9000:
                cv2.line(im, tuple(int(v) for v in u[k]), tuple(int(v) for v in u[k + 1]), (255, 0, 255), 1, cv2.LINE_AA)
    seg = lambda p, q: line(np.linspace(p, q, 60))
    seg((0, -w), (0, w)); seg((-l, w), (l, w)); seg((-l, -w), (l, -w)); seg((l, -w), (l, w)); seg((-l, -w), (-l, w))
    for s in (1, -1):
        seg((s * (l - 16.5), -20.16), (s * (l - 16.5), 20.16)); seg((s * (l - 16.5), 20.16), (s * l, 20.16)); seg((s * (l - 16.5), -20.16), (s * l, -20.16))
    t = np.linspace(0, 2 * np.pi, 120); line(np.c_[9.15 * np.cos(t), 9.15 * np.sin(t)])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('seadistus'); ap.add_argument('--t', type=float, required=True)
    ap.add_argument('--xy', action='append', required=True); ap.add_argument('--kaamera', default='auto'); ap.add_argument('--too')
    A = ap.parse_args()
    cfg = c.lae(A.seadistus); w = c.too_kaust(cfg, A.too); F = c.kaadrid(cfg, w)
    kam = c.Kaamera.lae(c.kaamera_fail(w, A.kaamera))
    i = int(round((A.t - cfg['klipi_algus_s'] - cfg['loike_algus_klipis_s']) * cfg['fps']))
    if not 0 <= i < len(F): raise SystemExit(f'Aeg {A.t} jääb klipist välja (kaader {i})')
    sk = 2; im = cv2.resize(cv2.imread(F[i]), None, fx=sk, fy=sk, interpolation=cv2.INTER_CUBIC)
    jooned(im, kam, i, sk)
    for xy in A.xy:
        x, y = (float(v) for v in xy.split(','))
        u0 = kam.proj(i, [x, y, 0.])[0]; u1 = kam.proj(i, [x, y, 1.45])[0]
        print(f'kaader {i}: punkt ({x}, {y}) -> maas {u0.round(1)} px, õlgadel {u1.round(1)} px')
        cv2.line(im, tuple((u0 * sk).astype(int)), tuple((u1 * sk).astype(int)), (0, 255, 255), 2)
        cv2.circle(im, tuple((u0 * sk).astype(int)), 6, (0, 255, 255), 2)
        # 2 m raadius maas (et näha, kui suur ala on SkillCorneri ja meie erinevuse piires)
        t = np.linspace(0, 2 * np.pi, 60); R = kam.proj(i, np.c_[x + 2 * np.cos(t), y + 2 * np.sin(t), 0 * t]) * sk
        cv2.polylines(im, [R.astype(int).reshape(-1, 1, 2)], True, (0, 200, 255), 1, cv2.LINE_AA)
    out = w / f'sc_{A.t}.png'; cv2.imwrite(str(out), im); print('pilt:', out)


if __name__ == '__main__':
    main()
