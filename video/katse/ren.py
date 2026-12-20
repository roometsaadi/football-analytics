from cam import *
import subprocess
F=sorted(glob.glob('f/*.png'));x=pickle.load(open('all.pkl','rb'));P=x[5:].reshape(-1,4);C=x[:3]
pts,box=pickle.load(open('pts.pkl','rb'));t,S,V,X=pickle.load(open('spd.pkl','rb'))['õlajoon']
p=subprocess.Popen('ffmpeg -v error -y -f rawvideo -pix_fmt bgr24 -s 1280x720 -r 30 -i - -c:v libx264 -crf 18 -pix_fmt yuv420p correa_kiirus.mp4'.split(),stdin=subprocess.PIPE)
k=1280/854;hist=[]
for i in range(8,181):
    im=cv2.resize(cv2.imread(F[i]),(1280,720),interpolation=cv2.INTER_CUBIC);s=i/30
    if t[0]<=s<=t[-1]:
        g=np.array([np.interp(s,t,S[:,0]),np.interp(s,t,S[:,1]),0.]);v=float(np.interp(s,t,V))
        hist.append(g)
        u=(proj(C,P[i],np.array(hist[-45:]))*k).astype(int);cv2.polylines(im,[u.reshape(-1,1,2)],False,(0,255,255),2,cv2.LINE_AA)
        a=(proj(C,P[i],np.array([g+[-.6,0,0],g+[.6,0,1.9]]))*k).astype(int)
        cv2.rectangle(im,tuple(a[0]),tuple(a[1]),(0,255,255),2)
        y=max(a[1][1]-12,30);xx=int(np.clip(a[1][0]-20,5,1120))
        cv2.putText(im,f'{v:.0f} km/h',(xx,y),0,.9,(0,0,0),5,cv2.LINE_AA);cv2.putText(im,f'{v:.0f} km/h',(xx,y),0,.9,(0,255,255),2,cv2.LINE_AA)
    p.stdin.write(im.tobytes())
p.stdin.close();p.wait()
