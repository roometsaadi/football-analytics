"""Märgistatud klipp: kast mängija ümber, viimase 1,5 s rada ja kiirus.

    python video/render.py video/klipid/correa_3005.json [--kaamera auto|kasitsi]

Väljund: <töökaust>/<clip_id>_kiirus.mp4 (jääb arvutisse, Giti ei lähe).
"""
import argparse, csv, subprocess
import cv2, numpy as np
import common as c

LAIUS, KORGUS = 1280, 720


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('seadistus'); ap.add_argument('--kaamera', default='auto', choices=['auto', 'kasitsi']); ap.add_argument('--too')
    A = ap.parse_args()
    cfg = c.lae(A.seadistus); w = c.too_kaust(cfg, A.too); F = c.kaadrid(cfg, w)
    kam = c.Kaamera.lae(c.kaamera_fail(w, A.kaamera))
    with open(w / 'kiirus.csv') as fh: R = list(csv.DictReader(fh))
    k = np.array([int(r['frame']) for r in R]); S = np.array([[float(r['x_m_silutud']), float(r['y_m_silutud'])] for r in R])
    V = np.array([float(r['kiirus_kmh']) for r in R])
    a, b = c.moote_loik_klipis(cfg); fps = cfg['fps']
    h0, w0 = cv2.imread(F[0]).shape[:2]; sk = LAIUS / w0
    out = w / f"{cfg['clip_id']}_kiirus.mp4"
    p = subprocess.Popen([c.ffmpeg(), '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{LAIUS}x{KORGUS}', '-r', str(fps),
                          '-i', '-', '-c:v', 'libx264', '-crf', '18', '-pix_fmt', 'yuv420p', str(out)], stdin=subprocess.PIPE)
    hist = []
    for i, f in enumerate(F):
        im = cv2.resize(cv2.imread(f), (LAIUS, KORGUS), interpolation=cv2.INTER_CUBIC)
        if k[0] <= i <= k[-1]:
            g = np.array([np.interp(i, k, S[:, 0]), np.interp(i, k, S[:, 1]), 0.]); v = float(np.interp(i, k, V)); hist.append(g)
            u = (kam.proj(i, np.array(hist[-45:])) * sk).astype(int); cv2.polylines(im, [u.reshape(-1, 1, 2)], False, (0, 255, 255), 2, cv2.LINE_AA)
            q = (kam.proj(i, np.array([g + [-.6, 0, 0], g + [.6, 0, 1.9]])) * sk).astype(int)
            cv2.rectangle(im, tuple(q[0]), tuple(q[1]), (0, 255, 255), 2)
            y = max(q[1][1] - 12, 30); x = int(np.clip(q[1][0] - 20, 5, LAIUS - 160))
            for col, th in (((0, 0, 0), 5), ((0, 255, 255), 2)): cv2.putText(im, f'{v:.0f} km/h', (x, y), 0, .9, col, th, cv2.LINE_AA)
        mootel = a - 1e-6 <= i / fps <= b + 1e-6
        cv2.putText(im, 'MOOTELOIK' if mootel else '', (20, KORGUS - 20), 0, .7, (0, 255, 255), 2, cv2.LINE_AA)
        p.stdin.write(im.tobytes())
    p.stdin.close(); p.wait()
    print('klipp:', out)


if __name__ == '__main__':
    main()
