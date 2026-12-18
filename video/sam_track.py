"""SAM 3 jälgimine ühest klikist (Hugging Face transformers, Sam3TrackerVideoModel).

    python video/sam_track.py video/klipid/correa_3005.json [--seade mps|cpu] [--tapsus float16|float32|bfloat16]

Klikk (kaader, x, y) tuleb seadistusfailist. Särgi värvi ega kaamerat ei kasuta.
Väljund <töökaust>/:
  sam_maskid.npz  kõigi kaadrite maskid (pakitud bittideks)
  sam_kastid.csv  iga kaadri maski kast, kese ja suurus pikslites
  sam_info.json   ajakulu
Seejärel teeb track.py --meetod sam neist raja (rada.csv).
Vajab: hf auth login + ligipääs facebook/sam3-le. Mudel jääb arvutisse.
"""
import argparse, csv, json, time
import numpy as np, torch
from PIL import Image
import common as c


def jalgi(F, kaader, x, y, seade, dtype=torch.float32):
    from transformers import Sam3TrackerVideoModel, Sam3TrackerVideoProcessor
    fr = [Image.open(p).convert("RGB") for p in F]
    t0 = time.time()
    model = Sam3TrackerVideoModel.from_pretrained("facebook/sam3", dtype=dtype).to(seade).eval()
    proc = Sam3TrackerVideoProcessor.from_pretrained("facebook/sam3")
    s = proc.init_video_session(video=fr, inference_device=seade, video_storage_device="cpu", dtype=dtype)
    proc.add_inputs_to_inference_session(inference_session=s, frame_idx=kaader, obj_ids=1,
                                         input_points=[[[[float(x), float(y)]]]], input_labels=[[[1]]])
    t_lae = time.time() - t0
    maskid = np.zeros((len(F), fr[0].height, fr[0].width), bool); skoor = np.full(len(F), np.nan)
    t1 = time.time(); n = 0
    with torch.inference_mode():
        model(inference_session=s, frame_idx=kaader)
        for tagurpidi in (False, True):
            for o in model.propagate_in_video_iterator(s, start_frame_idx=kaader, reverse=tagurpidi):
                m = proc.post_process_masks([o.pred_masks], original_sizes=[[s.video_height, s.video_width]], binarize=True)[0]
                maskid[o.frame_idx] = np.asarray(m.cpu()).squeeze() > 0; n += 1
                if getattr(o, 'object_score_logits', None) is not None:
                    skoor[o.frame_idx] = float(torch.sigmoid(o.object_score_logits.flatten()[0]).cpu())
                if n % 20 == 0: print(f'  {n} kaadrit, {(time.time() - t1) / n:.2f} s/kaader', flush=True)
    return maskid, skoor, dict(laadimine_s=round(t_lae, 1), s_kaadri_kohta=round((time.time() - t1) / max(n, 1), 2), kaadreid=n, seade=seade, tapsus=str(dtype).split(".")[-1])


def kirjuta_kastid(fail, maskid, skoor):
    with open(fail, 'w', newline='') as fh:
        wr = csv.writer(fh); wr.writerow(['frame', 'x0', 'y0', 'x1', 'y1', 'cx', 'cy', 'px', 'skoor'])
        for i, m in enumerate(maskid):
            yy, xx = np.nonzero(m)
            if len(xx): wr.writerow([i, xx.min(), yy.min(), xx.max(), yy.max(), round(xx.mean(), 3), round(yy.mean(), 3), len(xx), skoor[i]])
            else: wr.writerow([i, '', '', '', '', '', '', 0, skoor[i]])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('seadistus'); ap.add_argument('--too')
    ap.add_argument('--seade', default='mps' if torch.backends.mps.is_available() else 'cpu')
    ap.add_argument('--tapsus', default='float16', choices=['float32', 'bfloat16', 'float16'], help='arvutuse täpsus')
    A = ap.parse_args()
    cfg = c.lae(A.seadistus); w = c.too_kaust(cfg, A.too); F = c.kaadrid(cfg, w); kl = cfg['klikk']
    with c.gpu_lukk('SAM'):
        maskid, skoor, info = jalgi(F, kl['kaader'], kl['x'], kl['y'], A.seade, getattr(torch, A.tapsus))
    np.savez_compressed(w / 'sam_maskid.npz', maskid=np.packbits(maskid, axis=-1), kuju=np.array(maskid.shape), skoor=skoor)
    kirjuta_kastid(w / 'sam_kastid.csv', maskid, skoor)
    (w / 'sam_info.json').write_text(json.dumps(info, ensure_ascii=False, indent=1))
    print('SAM:', info, '| maskiga kaadreid', int(maskid.any(axis=(1, 2)).sum()), '/', len(F))


if __name__ == '__main__':
    main()
