"""Võrdlustabel: meie mõõtmine vs SkillCorner.

    python video/evaluate.py [--viide ~/jalgpall-video/andmed/skillcorner_viited.csv] [--kaamera auto]

Viitefail on repo-väline (SkillCorneri andmed ei käi Giti). Veerud:
    clip_id, jooks, maa_m, speed_avg_kmh[, kestus_s]
Kui kestus_s on olemas, näidatakse ka SkillCorneri maa ÷ aeg: meie kesk_kmh on samuti tee ÷ aeg.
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
    read = []; vahed = []; vahed2 = []
    print(f"{'Jooks':<16}{'meie km/h':>10}{'SC avg':>8}{'vahe':>7}{'SC m/t':>8}{'vahe':>7}{'meie m':>8}{'SC m':>7}{'nähtav %':>10}")
    for v in V:
        f = pathlib.Path(A.too).expanduser() / v['clip_id'] / 'kiirus.json'
        if not f.exists(): print(f"{v['jooks']:<16}{'– pole mõõdetud –':>30}"); continue
        m = json.loads(f.read_text()); d = m['kesk_kmh'] - float(v['speed_avg_kmh']); vahed.append(abs(d))
        mt = float(v['maa_m']) / float(v['kestus_s']) * 3.6 if v.get('kestus_s') else float('nan'); d2 = m['kesk_kmh'] - mt
        if mt == mt: vahed2.append(abs(d2))
        print(f"{v['jooks']:<16}{m['kesk_kmh']:>10.1f}{float(v['speed_avg_kmh']):>8.1f}{d:>+7.1f}{mt:>8.1f}{d2:>+7.1f}{m['tee_m']:>8.1f}{float(v['maa_m']):>7.1f}{m['nahtavus_pct']:>10.0f}")
        for h in m.get('hoiatused', []): print('   hoiatus:', h)
        read.append(dict(clip_id=v['clip_id'], meie=m['kesk_kmh'], sc=float(v['speed_avg_kmh']), vahe=round(d, 2)))
    if vahed:
        k = sum(vahed) / len(vahed)
        otsus = 'edasi' if k <= 1.5 else ('peatu ja otsi põhjus' if k > 2 else 'piiril, vaata üle')
        print(f"\nKeskmine absoluutne erinevus SC speed_avg-st {k:.2f} km/h ({len(vahed)} jooksu) -> {otsus}")
        if vahed2: print(f"Keskmine absoluutne erinevus SC maa÷ajast {sum(vahed2) / len(vahed2):.2f} km/h")


if __name__ == '__main__':
    main()
