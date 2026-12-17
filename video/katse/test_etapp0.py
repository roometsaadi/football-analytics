"""Etapp 0 test: automaatne variant peab andma Correa 30:05 jooksule 29,0 ± 0,3 km/h.

Käivitamine (võtab mõne minuti, jooksutab kogu ahela puhtas kaustas):
    ~/jalgpall-video/venv/bin/python -m pytest video/test_etapp0.py -v
Olemasoleva töökausta kontrollimiseks ilma uuesti arvutamata:
    ETAPP0_KAUST=~/jalgpall-video/work/... ~/jalgpall-video/venv/bin/python -m pytest video/test_etapp0.py -v
"""
import json, os, pathlib, subprocess, tempfile
import pytest

KOOD = pathlib.Path(__file__).parent
SIHT, LUBATUD = 29.0, 0.3  # km/h, HANDOFF etapp 0 (käsitsi ja automaatne variant andsid Linuxis 29,0)


@pytest.fixture(scope="module")
def kaust():
    if os.environ.get("ETAPP0_KAUST"):
        return pathlib.Path(os.environ["ETAPP0_KAUST"]).expanduser()
    tool = pathlib.Path.home() / "jalgpall-video" / "work"
    tool.mkdir(parents=True, exist_ok=True)
    w = pathlib.Path(tempfile.mkdtemp(prefix="etapp0-test-", dir=tool))
    subprocess.run(["bash", str(KOOD / "etapp0.sh"), str(w), os.environ.get("ETAPP0_SEADE", "mps")], check=True)
    return w


def loe(kaust, nimi):
    return json.loads((kaust / nimi).read_text())["õlajoon"]


def test_automaatne_variant(kaust):
    r = loe(kaust, "spd_h.json")
    assert abs(r["kesk_kmh"] - SIHT) <= LUBATUD, r


def test_kasitsi_variant(kaust):
    r = loe(kaust, "spd.json")
    assert abs(r["kesk_kmh"] - SIHT) <= LUBATUD, r
