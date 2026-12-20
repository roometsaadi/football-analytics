"""Correa 30:05 kontrolltest uue koodiga (etapp 1).

Jooksutab calibrate -> track -> speed puhtas kaustas (~2 min, PnLCalib kaasa arvatud):
    ~/jalgpall-video/venv/bin/python -m pytest video/test_moodikud.py -v
Seade: ETAPP_SEADE=cpu (vaikimisi mps).
"""
import csv, json, os, pathlib, subprocess, sys, tempfile
import pytest

KOOD = pathlib.Path(__file__).parent
SEADISTUS = KOOD / 'klipid' / 'correa_3005.json'
SIHT, LUBATUD = 29.0, 0.3   # km/h; mõõdetud etapis 0 Linuxis ja Macis
VEERUD = ['clip_id', 'frame', 't', 'x_px', 'y_px', 'x_m', 'y_m', 'conf', 'visible']


def kaivita(skript, *args):
    subprocess.run([sys.executable, str(KOOD / skript), str(SEADISTUS), *args], check=True, cwd=KOOD)


@pytest.fixture(scope='module')
def too():
    juur = pathlib.Path.home() / 'jalgpall-video' / 'work'; juur.mkdir(parents=True, exist_ok=True)
    w = tempfile.mkdtemp(prefix='test-correa-', dir=juur)
    kaivita('calibrate.py', '--too', w, '--seade', os.environ.get('ETAPP_SEADE', 'mps'))
    kaivita('track.py', '--too', w)
    kaivita('speed.py', '--too', w)
    return pathlib.Path(w)


def test_automaatne_kiirus(too):
    r = json.loads((too / 'kiirus.json').read_text())
    assert abs(r['kesk_kmh'] - SIHT) <= LUBATUD, r
    assert r['hoiatused'] == [], r['hoiatused']


def test_uhine_valjund(too):
    with open(too / 'asukohad.csv') as fh:
        R = list(csv.DictReader(fh))
    assert list(R[0].keys()) == VEERUD
    assert len(R) == 192 and sum(r['visible'] == '1' for r in R) >= 170


def test_kasitsi_variant(too):
    kaivita('calibrate.py', '--too', str(too), '--meetod', 'kasitsi')
    kaivita('speed.py', '--too', str(too), '--kaamera', 'kasitsi')
    r = json.loads((too / 'kiirus.json').read_text())
    assert abs(r['kesk_kmh'] - SIHT) <= LUBATUD, r
