import numpy as np,cv2,glob,pickle
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation as Ro
from scipy.sparse import lil_matrix
cx,cy=427.,240.
A=16.5
# tähis: ('M',y) keskjoon ; ('P',dx,y) x=L/2-dx ; 'T' kaug-äärejoon y=W/2
K={20:[(1107,457,'M','W'),(1112,601,'M',9.15),(1119,790,'M',-9.15)],
50:[(864,462,'M','W'),(867,587,'M',9.15),(873,751,'M',-9.15)],
80:[(230,592,'M',9.15),(237,741,'M',-9.15)],
110:[(1005,477,A,20.16),(1215,525,A,7.31),(1550,607,A,-7.31),(1345,415,0,'W'),(1580,450,0,20.16),(1617,497,5.5,9.16)],
140:[(523,370,A,20.16),(737,415,A,7.31),(1055,491,A,-7.31),(1453,588,A,-20.16),(1115,383,5.5,9.16),(1580,465,5.5,-9.16),(1428,388,0,3.66),(1628,421,0,-3.66),(850,307,0,'W')],
160:[(415,359,A,20.16),(635,406,A,7.31),(970,483,A,-7.31),(1377,580,A,-20.16),(1030,371,5.5,9.16),(1512,453,5.5,-9.16),(1353,376,0,3.66),(1558,408,0,-3.66),(757,292,0,'W')]}
circ={20:[(441,692)],50:[(281,672),(1461,658)],80:[(767,645)]} # äärmuspunktid: ringil
near={140:[(1330,848),(1700,795),(480,958)],160:[(500,946),(1000,878),(1600,797)]}
kf=sorted(K)
def rot(p): # pan,tilt,roll -> world->cam
    pan,tilt,roll=p
    f=np.array([np.sin(pan)*np.cos(tilt),np.cos(pan)*np.cos(tilt),-np.sin(tilt)])
    r=np.array([np.cos(pan),-np.sin(pan),0]);d=np.cross(f,r)
    R=np.stack([r,d,f]);c,s=np.cos(roll),np.sin(roll)
    return np.array([[c,-s,0],[s,c,0],[0,0,1]])@R
def proj(C,p,X):
    Y=(X-C)@rot(p[:3]).T;return np.c_[cx+p[3]*1000*Y[:,0]/Y[:,2],cy+p[3]*1000*Y[:,1]/Y[:,2]]
def back(C,p,u,z=0.):
    d=np.c_[(u[:,0]-cx)/(p[3]*1000),(u[:,1]-cy)/(p[3]*1000),np.ones(len(u))]@rot(p[:3])
    return C+d*((z-C[2])/d[:,2])[:,None]
def world(l,L,W): 
    a,y=l;return [0. if a=='M' else L/2-a, W/2 if y=='W' else y,0.]
def keyres(C,L,W,P):
    r=[]
    for k in kf:
        p=P[k];o=np.array([x[:2] for x in K[k]],float)/2
        r.append((proj(C,p,np.array([world(x[2:],L,W) for x in K[k]]))-o).ravel())
        if k in circ:
            X=back(C,p,np.array(circ[k],float)/2);n=np.linalg.norm(X[:,:2],axis=1,keepdims=True)
            r.append((proj(C,p,np.c_[X[:,:2]/n*9.15,0*n])-np.array(circ[k])/2).ravel())
        if k in near:
            X=back(C,p,np.array(near[k],float)/2);X[:,1]=-W/2
            r.append((proj(C,p,X)-np.array(near[k])/2).ravel())
    return np.concatenate(r)
if __name__=='__main__':
    best=None
    for Y in(-60,-80,-100):
        for f0 in(1.,1.6):
            x0=[0,Y,15,105,68]
            for k,t in zip(kf,(-.05,0,.15,.35,.5,.52)): x0+=[t,.18,0,f0]
            def fun(x): return keyres(x[:3],x[3],x[4],{k:x[5+4*i:9+4*i] for i,k in enumerate(kf)})
            s=least_squares(fun,x0,loss='soft_l1',x_scale='jac',max_nfev=3000)
            print(Y,f0,round(s.cost,1),np.round(s.x[:5],2))
            if best is None or s.cost<best.cost: best=s
    x=best.x;print('rms px',np.sqrt(np.mean(fun(x)**2)),np.round(fun(x),1));print(np.round(x[5:].reshape(-1,4),3))
    pickle.dump(x,open('key.pkl','wb'))
