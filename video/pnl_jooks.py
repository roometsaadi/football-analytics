# Käivita PnLCalibi kaustast: python pnl_test.py <kaadrite kaust> <väljund.pkl> <samm> <cpu|mps|cuda:0>
import sys,os,glob,time,pickle;sys.path.insert(0,os.getcwd())
import cv2,yaml,torch,numpy as np
import inference as inf
import torchvision.transforms as T
src,out,step,dev=sys.argv[1],sys.argv[2],int(sys.argv[3]),sys.argv[4]
inf.device=torch.device(dev);inf.transform2=T.Resize((540,960))
def load(fn,cfg,w):
    m=fn(yaml.safe_load(open(cfg)));m.load_state_dict(torch.load(w,map_location=dev));return m.to(dev).eval()
kp=load(inf.get_cls_net,'config/hrnetv2_w48.yaml','SV_kp');ln=load(inf.get_cls_net_l,'config/hrnetv2_w48_l.yaml','SV_lines')
F=sorted(glob.glob(src+'/*.png'));R={};t0=time.time();n=0
for i in range(0,len(F),step):
    im=cv2.imread(F[i]);h,w=im.shape[:2];cam=inf.FramebyFrameCalib(iwidth=w,iheight=h,denormalize=True)
    try: p=inf.inference(cam,im,kp,ln,0.3434,0.7867,True)
    except Exception as e: p=None;print(i,'viga',repr(e)[:100])
    R[i]=None if p is None else inf.projection_from_cam_params(p)
    if p: R[i,'cam']=p['cam_params']
    n+=1
print(n,'kaadrit',round((time.time()-t0)/n,2),'s/kaader; lahendatud',sum(R[i] is not None for i in range(0,len(F),step)));pickle.dump(R,open(out,'wb'))
