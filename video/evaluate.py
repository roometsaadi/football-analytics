"""Võrdlustabel: meie mõõtmine vs SkillCorner.

    python video/evaluate.py [--viide ~/jalgpall-video/andmed/skillcorner_viited.csv] [--kaamera auto]

Viitefail on repo-väline (SkillCorneri andmed ei käi Giti). Veerud:
    clip_id, jooks, maa_m, speed_avg_kmh
Meie tulemus loetakse failist ~/jalgpall-video/work/<clip_id>/kiirus.json.
NB: SkillCorner on samuti hinnang videost, mitte GPS.
"""
import argparse, csv, json, pathlib
import common as c

VAIKE_VIIDE = c.JUUR / 'andmed' / 'skillcorner_viited.csv'


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--viide', default=str(VAIKE_VIIDE)); ap.add_argument('--too', default=str(c.VAIKE_TOO))
    A = ap.parse_args()
    with open(pathlib.Path(A.viide).expanduser()) as fh: V = list(csv.DictReader(fh))
    read = []; vahed = []
    print(f"{'Jooks':<16}{'meie km/h':>10}{'SC km/h':>9}{'vahe':>7}{'meie m':>8}{'SC m':>7}{'nähtav %':>10}  kaamera")
    for v in V:
        f = pathlib.Path(A.too).expanduser() / v['clip_id'] / 'kiirus.json'
        if not f.exists(): print(f"{v['jooks']:<16}{'– pole mõõdetud –':>30}"); continue
        m = json.loads(f.read_text()); d = m['kesk_kmh'] - float(v['speed_avg_kmh']); vahed.append(abs(d))
        print(f"{v['jooks']:<16}{m['kesk_kmh']:>10.1f}{float(v['speed_avg_kmh']):>9.1f}{d:>+7.1f}{m['tee_m']:>8.1f}{float(v['maa_m']):>7.1f}{m['nahtavus_pct']:>10.0f}  {m.get('kaamera', '?')}")
        for h in m.get('hoiatused', []): print('   hoiatus:', h)
        read.append(dict(clip_id=v['clip_id'], meie=m['kesk_kmh'], sc=float(v['speed_avg_kmh']), vahe=round(d, 2)))
    if vahed:
        k = sum(vahed) / len(vahed)
        otsus = 'edasi' if k <= 1.5 else ('peatu ja otsi põhjus' if k > 2 else 'piiril, vaata üle')
        print(f"\nKeskmine absoluutne erinevus {k:.2f} km/h ({len(vahed)} jooksu) -> {otsus}")


if __name__ == '__main__':
    main()
