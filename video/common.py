"""Ühised abifunktsioonid: klipi seadistus, töökaust, kaadrid, kaameramudel.

Kaameramudel: kaamera seisab paigal (asukoht C meetrites), igas kaadris muutuvad ainult
pan, tilt, roll ja fookuskaugus f (tuhandetes pikslites). Väljaku nullpunkt on keskel,
x piki väljakut, y risti, z üles.
"""
import contextlib, fcntl, glob, json, os, pathlib, shutil, subprocess, time
import numpy as np

JUUR = pathlib.Path.home() / "jalgpall-video"
VAIKE_TOO = JUUR / "work"
PYTHON = JUUR / "venv" / "bin" / "python"
PNLCALIB = JUUR / "PnLCalib"

# Ülekande graafika (tulemus, logo) ja ankrupunktide ruudustik 854x480 pildil; skaleeritakse pildi suuruse järgi
YLEKANDE_MASK_854 = [(0, 50, 0, 300), (0, 80, 735, 854)]   # (y0, y1, x0, x1)
ANKRU_X_854 = (80, 250, 427, 600, 780)
ANKRU_Y_480 = (260, 320, 380, 450)


# ---------- seadistus ja kaustad ----------
def lae(seadistus):
    p = pathlib.Path(seadistus)
    cfg = json.loads(p.read_text())
    cfg["video"] = os.path.expanduser(cfg["video"])
    cfg["_fail"] = str(p.resolve())
    return cfg


def too_kaust(cfg, too=None):
    w = pathlib.Path(too).expanduser() if too else VAIKE_TOO / cfg["clip_id"]
    w.mkdir(parents=True, exist_ok=True)
    return w


def ffmpeg():
    return shutil.which("ffmpeg") or str(JUUR / "bin" / "ffmpeg")


def kaadrid(cfg, w):
    """Lõikab klipist kaadrid kausta <w>/f (kui pole juba olemas) ja tagastab failide nimekirja."""
    f = w / "f"
    oodatud = int(round(cfg["loike_kestus_s"] * cfg["fps"]))
    F = sorted(glob.glob(str(f / "*.png")))
    if len(F) != oodatud:
        if f.exists():
            shutil.rmtree(f)
        f.mkdir(parents=True)
        subprocess.run([ffmpeg(), "-v", "error", "-y", "-ss", str(cfg["loike_algus_klipis_s"]), "-i", cfg["video"],
                        "-t", str(cfg["loike_kestus_s"]), str(f / "%03d.png")], check=True)
        F = sorted(glob.glob(str(f / "*.png")))
    if len(F) != oodatud:
        raise SystemExit(f"Ootasin {oodatud} kaadrit, sain {len(F)}")
    return F


def kaadri_aeg(cfg, kaader):
    """Kaadri aeg klipi lõigu algusest (s) ja täisvideos (s)."""
    t = np.asarray(kaader) / cfg["fps"]
    return t, cfg["klipi_algus_s"] + cfg["loike_algus_klipis_s"] + t


def moote_loik_klipis(cfg):
    a0 = cfg["klipi_algus_s"] + cfg["loike_algus_klipis_s"]
    return tuple(round(s - a0, 6) for s in cfg["moote_loik_s"])


def skaala(w, h):
    return w / 854, h / 480


@contextlib.contextmanager
def gpu_lukk(nimi=''):
    """Üks graafikakaardi töö korraga. Kaks samaaegset SAM-i/PnLCalibi jooksu Maci graafikakaardil
    katkesid veaga 'Impacting Interactivity' (18.12.2026); teine töö ootab järjekorras."""
    VAIKE_TOO.mkdir(parents=True, exist_ok=True)
    fh = open(VAIKE_TOO / '.graafikakaart.lukk', 'w')
    try:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print(f'Graafikakaart on teise mõõtmisega hõivatud, {nimi} ootab järjekorras...', flush=True); t = time.time()
        fcntl.flock(fh, fcntl.LOCK_EX); print(f'...järg käes {time.time() - t:.0f} s pärast', flush=True)
    try:
        yield
    finally:
        fcntl.flock(fh, fcntl.LOCK_UN); fh.close()


# ---------- kaameramudel ----------
def rot(p):  # pan, tilt, roll -> maailm->kaamera
    pan, tilt, roll = p
    f = np.array([np.sin(pan) * np.cos(tilt), np.cos(pan) * np.cos(tilt), -np.sin(tilt)])
    r = np.array([np.cos(pan), -np.sin(pan), 0]); d = np.cross(f, r)
    R = np.stack([r, d, f]); c, s = np.cos(roll), np.sin(roll)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]]) @ R


def proj(C, p, X, cc):
    """meetrid -> pikslid. cc = (cx, cy) pildi kese."""
    cx, cy = cc
    Y = (X - C) @ rot(p[:3]).T
    return np.c_[cx + p[3] * 1000 * Y[:, 0] / Y[:, 2], cy + p[3] * 1000 * Y[:, 1] / Y[:, 2]]


def back(C, p, u, cc, z=0.):
    """pikslid -> meetrid kõrgusel z."""
    cx, cy = cc
    d = np.c_[(u[:, 0] - cx) / (p[3] * 1000), (u[:, 1] - cy) / (p[3] * 1000), np.ones(len(u))] @ rot(p[:3])
    return C + d * ((z - C[2]) / d[:, 2])[:, None]


class Kaamera:
    def __init__(self, C, L, W, P, cc):
        self.C = np.asarray(C, float); self.L = float(L); self.W = float(W)
        self.P = np.asarray(P, float); self.cc = tuple(float(v) for v in cc)

    def proj(self, i, X):
        return proj(self.C, self.P[i], np.atleast_2d(X), self.cc)

    def back(self, i, u, z=0.):
        return back(self.C, self.P[i], np.atleast_2d(np.asarray(u, float)), self.cc, z)

    def px_m(self, i, X):
        """mitu pikslit on üks meeter punktis X"""
        return self.P[i, 3] * 1000 / np.linalg.norm(np.asarray(X) - self.C)

    def salvesta(self, fail, **lisa):
        np.savez(fail, C=self.C, L=self.L, W=self.W, P=self.P, cc=np.array(self.cc), **lisa)

    @classmethod
    def lae(cls, fail):
        d = np.load(fail)
        return cls(d["C"], d["L"], d["W"], d["P"], d["cc"])


def kaamera_fail(w, meetod):
    return w / f"kaamera_{meetod}.npz"
