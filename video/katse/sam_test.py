# KATSETAMATA: SAM 3 ühest klikist (Hugging Face transformers). Vajab: hf auth login + ligipääs facebook/sam3-le.
# python sam_test.py <kaadrite kaust> <algkaader 0-st> <x> <y> <väljund.npz>   nt: f 20 103 415 mask.npz
import sys,glob,time,numpy as np,torch
from PIL import Image
from transformers import Sam3TrackerVideoModel,Sam3TrackerVideoProcessor
src,k,x,y,out=sys.argv[1],int(sys.argv[2]),float(sys.argv[3]),float(sys.argv[4]),sys.argv[5]
dev="mps" if torch.backends.mps.is_available() else "cuda" if torch.cuda.is_available() else "cpu"
fr=[Image.open(p).convert("RGB") for p in sorted(glob.glob(src+"/*.png"))]
model=Sam3TrackerVideoModel.from_pretrained("facebook/sam3",dtype=torch.float32).to(dev).eval()
proc=Sam3TrackerVideoProcessor.from_pretrained("facebook/sam3")
s=proc.init_video_session(video=fr,inference_device=dev,video_storage_device="cpu",dtype=torch.float32)
proc.add_inputs_to_inference_session(inference_session=s,frame_idx=k,obj_ids=1,input_points=[[[[x,y]]]],input_labels=[[[1]]])
res={};t=time.time()
with torch.inference_mode():
    model(inference_session=s,frame_idx=k)
    for rev in(False,True):
        for o in model.propagate_in_video_iterator(s,start_frame_idx=k,reverse=rev):
            m=proc.post_process_masks([o.pred_masks],original_sizes=[[s.video_height,s.video_width]],binarize=True)[0]
            m=np.asarray(m.cpu()).squeeze()>0;yy,xx=np.nonzero(m)
            if len(xx): res[o.frame_idx]=(xx.min(),yy.min(),xx.max(),yy.max(),xx.mean(),yy.mean(),len(xx))
print(dev,len(res),"kaadrit",round((time.time()-t)/max(len(res),1),2),"s/kaader")
np.savez(out,frame=np.array(sorted(res)),box=np.array([res[i] for i in sorted(res)]))
