# PnLCalibi kaadrid ankruteks + taustapunktide registreerimine. Käsitsi märgitud väljakupunkte EI kasuta.
import re
src=open('ba.py').read().split("x=pickle.load(open('key.pkl'")[0];exec(src)
R=pickle.load(open('pnl.pkl','rb'));idx=[i for i in R if isinstance(i,int) and R[i] is not None]
cp=np.array([R[i,'cam']['position_meters'] for i in idx]);md=np.median(cp,axis=0)
good=[i for i,c in zip(idx,cp) if abs(c[0]-md[0])<2 and abs(c[1]-md[1])<10 and abs(c[2]-md[2])<2]
print('ankruid',len(good),'/',len(idx),'välja jäid',sorted(set(idx)-set(good)))
U=np.array([[a,b] for a in(80,250,427,600,780) for b in(260,320,380,450)],float)
an=[];uo=[];wo=[]
for i in good:
    M=R[i];H=np.c_[M[:,:2],M[:,3]];q=np.linalg.solve(H,np.c_[U,np.ones(len(U))].T).T;q=q[:,:2]/q[:,2:]
    k=(abs(q[:,0])<55)&(abs(q[:,1])<36);an+=[i]*k.sum();uo.append(U[k]);wo.append(np.c_[q[k,0],-q[k,1],np.zeros(k.sum())])
an=np.array(an);uo=np.concatenate(uo);wo=np.concatenate(wo)
def rots(P): return np.stack([rot(p[:3]) for p in P])
def pr(R_,f,w): c=np.einsum('nij,nj->ni',R_,w);return np.stack([cx+f*c[:,0]/c[:,2],cy+f*c[:,1]/c[:,2]],1)
C0=np.array([md[0],-md[1],-md[2]]);p0=[]
for i in good:
    Rm=np.array(R[i,'cam']['rotation_matrix'])@np.diag([1,-1,-1]);fw=Rm[2];p0.append([np.arctan2(fw[0],fw[1]),-np.arcsin(fw[2]),0,R[i,'cam']['x_focal_length']/1000])
p0=np.array(p0);P0=np.stack([np.interp(range(N),good,p0[:,c]) for c in range(4)],1);x0=np.r_[C0,P0.ravel()]
def fun(x):
    P=x[3:].reshape(-1,4);Rr=rots(P);f=P[:,3]*1000
    d=np.stack([(Pp[:,0]-cx)/f[a],(Pp[:,1]-cy)/f[a],np.ones(len(a))],1);w=np.einsum('nji,nj->ni',Rr[a],d)
    r=(pr(Rr[b],f[b],w)-Q)*.5;g=pr(Rr[an],f[an],wo-x[:3])-uo
    return np.r_[r.ravel(),(g*.5).ravel()]
S=lil_matrix((2*len(a)+2*len(an),len(x0)),dtype=int)
for o in(0,1):
    r=np.arange(len(a))*2+o
    for c in range(4): S[r,3+4*a+c]=1;S[r,3+4*b+c]=1
    r=2*len(a)+np.arange(len(an))*2+o;S[r,:3]=1
    for c in range(4): S[r,3+4*an+c]=1
o=least_squares(fun,x0,jac_sparsity=S,loss='soft_l1',x_scale='jac',max_nfev=80)
g=fun(o.x)[2*len(a):].reshape(-1,2)*2;print('ankru viga px mediaan',np.median(np.linalg.norm(g,axis=1)).round(2),'kaamera',o.x[:3].round(2))
pickle.dump(np.r_[o.x[:3],105.,68.,o.x[3:]],open('hyb.pkl','wb'))
