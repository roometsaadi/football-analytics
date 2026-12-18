"""Kaamera asend igas kaadris (pikslid <-> väljaku meetrid).

    python video/calibrate.py video/klipid/correa_3005.json [--meetod auto|kasitsi] [--seade mps|cpu]

auto    PnLCalib igas 6. kaadris -> kõrvale kaadrid, kus kaamera asukoht erineb mediaanist liiga palju
        -> ülejäänud on ankrud, vahed täidab taustapunktide (SIFT) jälgimine. Käsitsi punkte ei kasuta.
kasitsi Käsitsi märgitud väljakupunktid seadistusfailist (ainult võrdluseks, vajab märgistust).

Väljund: <töökaust>/kaamera_<meetod>.npz
"""
import argparse, pathlib, pickle, subprocess, sys
import cv2, numpy as np
from scipy.optimize import least_squares
from scipy.sparse import lil_matrix
import common as c

PNL_SAMM = 6
ANKRU_PIIR_M = (2, 10, 2)   # kaamera asukoha lubatud kõrvalekalle mediaanist (x, y, z)
SIFT_VAHED = (1, 4, 14, 30)


def rots(P):
    return np.stack([c.rot(p[:3]) for p in P])


def pr(R_, f, w, cc):
    cx, cy = cc
    q = np.einsum('nij,nj->ni', R_, w)
    return np.stack([cx + f * q[:, 0] / q[:, 2], cy + f * q[:, 1] / q[:, 2]], 1)


# ---------- taustapunktid ----------
def sift_paarid(F):
    """Taustapunktide paarid kaadrite vahel. Tagastab (a, b, Pp, Q): punkt Pp kaadris a vastab punktile Q kaadris b."""
    I = [cv2.imread(f, 0) for f in F]; N = len(I); h, w = I[0].shape; sx, sy = c.skaala(w, h)
    m = np.full(I[0].shape, 255, np.uint8)
    for y0, y1, x0, x1 in c.YLEKANDE_MASK_854:
        m[round(y0 * sy):round(y1 * sy), round(x0 * sx):round(x1 * sx)] = 0
    s = cv2.SIFT_create(2500, contrastThreshold=0.01); D = [s.detectAndCompute(i, m) for i in I]
    bf = cv2.BFMatcher(); rng = np.random.default_rng(0)
    cw, ch = round(w / 8), round(h / 6)
    pairs = []
    for g in SIFT_VAHED:
        for i in range(0, N - g):
            if g > 4 and i % 3: continue
            j = i + g; mm = [a for a, b in bf.knnMatch(D[i][1], D[j][1], k=2) if a.distance < .7 * b.distance]
            if len(mm) < 30: continue
            p = np.float32([D[i][0][a.queryIdx].pt for a in mm]); q = np.float32([D[j][0][a.trainIdx].pt for a in mm])
            M, inl = cv2.findHomography(p, q, cv2.USAC_MAGSAC, 2., maxIters=5000); k = np.flatnonzero(inl.ravel())
            cell = (p[k, 0] // cw).astype(int) * 10 + (p[k, 1] // ch).astype(int); sel = []   # hajuta üle pildi
            for cc in np.unique(cell): sel += list(rng.permutation(k[cell == cc])[:2])
            if len(sel) > 15: pairs.append((i, j, p[sel], q[sel]))
    a = np.concatenate([np.full(len(p), i) for i, j, p, q in pairs]); b = np.concatenate([np.full(len(p), j) for i, j, p, q in pairs])
    Pp = np.concatenate([p for *_, p, q in pairs]); Q = np.concatenate([q for *_, q in pairs])
    print('taustapunktid:', len(pairs), 'kaadripaari,', len(Pp), 'punkti')
    return a, b, Pp, Q, (w / 2, h / 2), N


def reg_jaak(P, a, b, Pp, Q, cc):
    R = rots(P); f = P[:, 3] * 1000; cx, cy = cc
    d = np.stack([(Pp[:, 0] - cx) / f[a], (Pp[:, 1] - cy) / f[a], np.ones(len(a))], 1)
    w = np.einsum('nji,nj->ni', R[a], d)
    return pr(R[b], f[b], w, cc) - Q


# ---------- automaatne ----------
def pnlcalib(F, w, seade, uuesti):
    out = w / "pnl.pkl"
    if out.exists() and not uuesti:
        print('PnLCalib: kasutan olemasolevat', out)
    else:  # GPL: eraldi protsess, enda kaustast
        kood = pathlib.Path(__file__).parent / "pnl_jooks.py"
        with c.gpu_lukk('PnLCalib') if seade != 'cpu' else c.contextlib.nullcontext():
            subprocess.run([str(c.PYTHON), str(kood), str(w / "f"), str(out), str(PNL_SAMM), seade], cwd=c.PNLCALIB, check=True)
    return pickle.load(open(out, 'rb'))


def auto(F, w, seade, uuesti):
    R = pnlcalib(F, w, seade, uuesti)
    a, b, Pp, Q, cc, N = sift_paarid(F); sx, sy = c.skaala(2 * cc[0], 2 * cc[1])
    idx = [i for i in R if isinstance(i, int) and R[i] is not None]
    cp = np.array([R[i, 'cam']['position_meters'] for i in idx]); md = np.median(cp, axis=0)
    good = [i for i, p in zip(idx, cp) if all(abs(p[k] - md[k]) < ANKRU_PIIR_M[k] for k in range(3))]
    print('ankruid', len(good), '/', len(idx), 'välja jäid', sorted(set(idx) - set(good)))
    U = np.array([[x * sx, y * sy] for x in c.ANKRU_X_854 for y in c.ANKRU_Y_480], float)
    an = []; uo = []; wo = []
    for i in good:
        M = R[i]; H = np.c_[M[:, :2], M[:, 3]]; q = np.linalg.solve(H, np.c_[U, np.ones(len(U))].T).T; q = q[:, :2] / q[:, 2:]
        k = (abs(q[:, 0]) < 55) & (abs(q[:, 1]) < 36)
        an += [i] * k.sum(); uo.append(U[k]); wo.append(np.c_[q[k, 0], -q[k, 1], np.zeros(k.sum())])  # PnLCalibi y on vastupidi
    an = np.array(an); uo = np.concatenate(uo); wo = np.concatenate(wo)
    C0 = np.array([md[0], -md[1], -md[2]]); p0 = []
    for i in good:
        Rm = np.array(R[i, 'cam']['rotation_matrix']) @ np.diag([1, -1, -1]); fw = Rm[2]
        p0.append([np.arctan2(fw[0], fw[1]), -np.arcsin(fw[2]), 0, R[i, 'cam']['x_focal_length'] / 1000])
    p0 = np.array(p0); P0 = np.stack([np.interp(range(N), good, p0[:, k]) for k in range(4)], 1); x0 = np.r_[C0, P0.ravel()]

    def fun(x):
        P = x[3:].reshape(-1, 4); Rr = rots(P); f = P[:, 3] * 1000
        r = reg_jaak(P, a, b, Pp, Q, cc) * .5; g = pr(Rr[an], f[an], wo - x[:3], cc) - uo
        return np.r_[r.ravel(), (g * .5).ravel()]
    S = lil_matrix((2 * len(a) + 2 * len(an), len(x0)), dtype=int)
    for o in (0, 1):
        r = np.arange(len(a)) * 2 + o
        for k in range(4): S[r, 3 + 4 * a + k] = 1; S[r, 3 + 4 * b + k] = 1
        r = 2 * len(a) + np.arange(len(an)) * 2 + o; S[r, :3] = 1
        for k in range(4): S[r, 3 + 4 * an + k] = 1
    o = least_squares(fun, x0, jac_sparsity=S, loss='soft_l1', x_scale='jac', max_nfev=80)
    g = fun(o.x)[2 * len(a):].reshape(-1, 2) * 2
    viga = float(np.median(np.linalg.norm(g, axis=1)))
    print('ankru viga px mediaan', round(viga, 2), 'kaamera', o.x[:3].round(2))
    return c.Kaamera(o.x[:3], 105., 68., o.x[3:].reshape(-1, 4), cc), dict(ankruid=len(good), ankru_viga_px=viga)


# ---------- käsitsi ----------
def kasitsi(F, cfg):
    m = cfg.get("kasitsi") or sys.exit("Seadistusfailis pole käsitsi märgistust ('kasitsi').")
    sk = m["skaala"]; K = {int(k): v for k, v in m["punktid"].items()}
    circ = {int(k): v for k, v in m.get("keskring", {}).items()}; near = {int(k): v for k, v in m.get("lahiaar", {}).items()}
    kf = sorted(K)
    a, b, Pp, Q, cc, N = sift_paarid(F)

    def world(l, L, W):
        A, y = l; return [0. if A == 'M' else L / 2 - A, W / 2 if y == 'W' else y, 0.]

    def keyres(C, L, W, P):
        r = []
        for k in kf:
            p = P[k]; o = np.array([x[:2] for x in K[k]], float) / sk
            r.append((c.proj(C, p, np.array([world(x[2:], L, W) for x in K[k]]), cc) - o).ravel())
            if k in circ:
                X = c.back(C, p, np.array(circ[k], float) / sk, cc); n = np.linalg.norm(X[:, :2], axis=1, keepdims=True)
                r.append((c.proj(C, p, np.c_[X[:, :2] / n * 9.15, 0 * n], cc) - np.array(circ[k]) / sk).ravel())
            if k in near:
                X = c.back(C, p, np.array(near[k], float) / sk, cc); X[:, 1] = -W / 2
                r.append((c.proj(C, p, X, cc) - np.array(near[k]) / sk).ravel())
        return np.concatenate(r)

    # 1) võtmekaadrid
    best = None
    for Y in (-60, -80, -100):
        for f0 in (1., 1.6):
            x0 = [0, Y, 15, 105, 68]
            for k, t in zip(kf, m["pan_algus"]): x0 += [t, .18, 0, f0]
            fk = lambda x: keyres(x[:3], x[3], x[4], {k: x[5 + 4 * i:9 + 4 * i] for i, k in enumerate(kf)})
            s = least_squares(fk, x0, loss='soft_l1', x_scale='jac', max_nfev=3000)
            if best is None or s.cost < best.cost: best = s
    x = best.x; kp = x[5:].reshape(-1, 4)
    # 2) kõik kaadrid: taustapunktid + võtmekaadrid
    P0 = np.stack([np.interp(range(N), kf, kp[:, k]) for k in range(4)], 1); x0 = np.r_[x[:5], P0.ravel()]

    def fun(x):
        P = x[5:].reshape(-1, 4)
        return np.r_[(reg_jaak(P, a, b, Pp, Q, cc) * .5).ravel(), keyres(x[:3], x[3], x[4], P) * 3]
    nk = len(fun(x0)) - 2 * len(a); S = lil_matrix((2 * len(a) + nk, len(x0)), dtype=int)
    for o in (0, 1):
        r = np.arange(len(a)) * 2 + o
        for k in range(4): S[r, 5 + 4 * a + k] = 1; S[r, 5 + 4 * b + k] = 1
    S[2 * len(a):, :5] = 1
    for k in kf: S[2 * len(a):, 5 + 4 * k:9 + 4 * k] = 1
    o = least_squares(fun, x0, jac_sparsity=S, loss='soft_l1', x_scale='jac', max_nfev=60)
    r = fun(o.x); kr = r[2 * len(a):] / 3; rms = float(np.sqrt(np.mean(kr ** 2)))
    print('käsitsi punktide viga px (rms)', round(rms, 2), 'kaamera', o.x[:3].round(2), 'väljak', o.x[3:5].round(2))
    return c.Kaamera(o.x[:3], o.x[3], o.x[4], o.x[5:].reshape(-1, 4), cc), dict(punktide_viga_px=rms)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('seadistus'); ap.add_argument('--meetod', default='auto', choices=['auto', 'kasitsi'])
    ap.add_argument('--seade', default='mps', help='PnLCalibi seade: mps, cpu või cuda:0')
    ap.add_argument('--too', help='töökaust (vaikimisi ~/jalgpall-video/work/<clip_id>)')
    ap.add_argument('--uuesti', action='store_true', help='käivita PnLCalib uuesti ka siis, kui tulemus on olemas')
    A = ap.parse_args()
    cfg = c.lae(A.seadistus); w = c.too_kaust(cfg, A.too); F = c.kaadrid(cfg, w)
    kam, info = auto(F, w, A.seade, A.uuesti) if A.meetod == 'auto' else kasitsi(F, cfg)
    kam.salvesta(c.kaamera_fail(w, A.meetod), **info)
    print('Salvestatud', c.kaamera_fail(w, A.meetod))


if __name__ == '__main__':
    main()
